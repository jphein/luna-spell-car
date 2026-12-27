#!/usr/bin/env python3
"""Record the offline voice pack: every sentence from tools/voice_lines.py, in one Piper voice, as small Ogg Opus files.

    python3 web/build.py && python3 tools/build_voice_pack.py --wyoming HOST:PORT     a Wyoming Piper server
    python3 web/build.py && python3 tools/build_voice_pack.py --model en_GB-cori-high.onnx     local, needs piper-tts

Also needs Playwright (see voice_lines.py) and `opusenc` (opus-tools). Writes web/voice/index.json:
{"voice": "en_GB-cori-high", "clips": {"<sentence>": "<hash>.ogg"}}, and the recordings in web/voice/<first two
characters of the hash>.zip, which web/build.py unpacks. (Thousands of loose files are too many for GitHub to list in a PR.)
Only new sentences are recorded; recordings no sentence uses any more are deleted.
"""
import argparse, hashlib, io, json, os, re, socket, subprocess, sys, wave, zipfile
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import voice_lines  # noqa: E402

PACK = os.path.join(voice_lines.ROOT, "web", "voice")
OUT = os.path.join(voice_lines.ROOT, "build", "voice")  # loose recordings while working; not in git
INDEX = os.path.join(PACK, "index.json")
VOICE = "en_GB-cori-high"
KBPS = "16"


def speakable(text):
    """What Piper is asked to read, where the written form reads badly: 1/1 is "one one" at a Magic table, and the app
    spells the letter A as "ay" (letterSay), which this voice says as "eye"."""
    text = re.sub(r"\bay\b", "A", text)
    text = re.sub(r"\+(\d)/\+(\d)", r"plus \1, plus \2", text)
    return re.sub(r"(\d+)/(\d+)", r"\1 \2", text)


def filename(sentence):
    """Covers the voice and the text Piper read, so changing either makes a new recording."""
    return hashlib.sha1(f"{VOICE}|{KBPS}|{speakable(sentence)}".encode()).hexdigest()[:12] + ".ogg"


def archives():
    return sorted(f for f in os.listdir(PACK) if f.endswith(".zip")) if os.path.isdir(PACK) else []


def store(names):
    """Write the archives; the same recordings always give the same bytes, so only changed archives show up in git."""
    os.makedirs(PACK, exist_ok=True)
    for f in archives():
        os.remove(os.path.join(PACK, f))
    for n in sorted(names):
        with zipfile.ZipFile(os.path.join(PACK, n[:2] + ".zip"), "a", zipfile.ZIP_STORED) as z, open(os.path.join(OUT, n), "rb") as f:
            z.writestr(zipfile.ZipInfo(n), f.read())


def wyoming(address):
    host, port = address.rsplit(":", 1)

    def synth(text):
        with socket.create_connection((host, int(port)), timeout=60) as s, s.makefile("rwb") as f:
            f.write((json.dumps({"type": "synthesize", "data": {"text": text, "voice": {"name": VOICE}}}) + "\n").encode())
            f.flush()
            fmt, pcm = None, b""
            while True:
                line = f.readline()
                if not line:
                    raise EOFError(f"server closed the connection on {text!r}")
                head = json.loads(line)
                data = head.get("data") or {}
                if head.get("data_length"):
                    data.update(json.loads(f.read(head["data_length"])))
                payload = f.read(head["payload_length"]) if head.get("payload_length") else b""
                if head["type"] == "audio-start":
                    fmt = data
                elif head["type"] == "audio-chunk":
                    pcm += payload
                elif head["type"] == "audio-stop":
                    break
                elif head["type"] == "error":
                    raise RuntimeError(f"{data} on {text!r}")
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(fmt["channels"]); w.setsampwidth(fmt["width"]); w.setframerate(fmt["rate"])
            w.writeframes(pcm)
        return buf.getvalue()
    return synth


def local(model):
    from piper import PiperVoice
    voice = PiperVoice.load(model)

    def synth(text):
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            voice.synthesize_wav(text, w)
        return buf.getvalue()
    return synth


def main():
    ap = argparse.ArgumentParser()
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--wyoming", metavar="HOST:PORT")
    src.add_argument("--model", metavar="ONNX")
    a = ap.parse_args()
    if a.model and os.path.basename(a.model) != VOICE + ".onnx":
        sys.exit(f"the pack is {VOICE}; got {a.model}")
    synth = wyoming(a.wyoming) if a.wyoming else local(a.model)

    os.makedirs(OUT, exist_ok=True)
    for f in archives():
        with zipfile.ZipFile(os.path.join(PACK, f)) as z:
            z.extractall(OUT)
    clips = {s: filename(s) for s in voice_lines.enumerate_sentences()}
    todo = {f: s for s, f in clips.items() if not os.path.exists(os.path.join(OUT, f))}

    def record(item):
        name, sentence = item
        path = os.path.join(OUT, name)
        subprocess.run(["opusenc", "--quiet", "--speech", "--bitrate", KBPS, "--discard-comments", "-", path + ".part"],
                       input=synth(speakable(sentence)), check=True)
        os.replace(path + ".part", path)

    with ThreadPoolExecutor(2 if a.wyoming else 1) as pool:
        for n, _ in enumerate(pool.map(record, todo.items()), 1):
            if n % 250 == 0:
                print(f"  {n}/{len(todo)}", flush=True)

    keep = set(clips.values())
    stale = [f for f in os.listdir(OUT) if f not in keep]
    for f in stale:
        os.remove(os.path.join(OUT, f))
    store(keep)
    with open(INDEX, "w", encoding="utf-8") as f:
        json.dump({"voice": VOICE, "clips": clips}, f, ensure_ascii=False, indent=0, sort_keys=True)
        f.write("\n")
    size = sum(os.path.getsize(os.path.join(OUT, f)) for f in set(clips.values()))
    print(f"{len(clips)} sentences, {len(todo)} recorded, {len(stale)} removed, {size / 1e6:.1f} MB of audio")


if __name__ == "__main__":
    main()
