#!/usr/bin/env python3
"""Get Rootha's on-device voice for the APK: python3 tools/fetch_voice.py <out dir> [abi ...]

Piper en_GB-cori-medium, spoken by VoxSherpa's engine-lib (the same pair of libraries Candela ships). Nothing here is
kept in git: each file is downloaded once into .cache/voice/ and must match its SHA-256 below, so a build is the same
everywhere and a changed download stops it.

  <out>/jars/*.jar           engine-lib, sherpa-onnx (Kotlin API), kotlin-stdlib: compiled into the app
  <out>/lib/<abi>/*.so       onnxruntime and sherpa-onnx
  <out>/assets/voice/        the model, its tokens, its card (public domain recordings)
  <out>/assets/espeak-ng-data.zip   pronunciation data, English only (engine-lib unpacks it on the tablet)
"""
import hashlib, io, os, shutil, sys, tarfile, urllib.request, zipfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, ".cache", "voice")
FILES = {
    # sherpa-onnx stays on 1.x: 2.0 removed espeak-ng, which Piper voices need.
    "engine-lib.aar": ("https://jitpack.io/com/github/techempower-org/VoxSherpa-TTS/v2.11.1/VoxSherpa-TTS-v2.11.1.aar",
                       "3d854b25d2b3268c90b593603554b5a409522d8fd84d4a74df2d171107860383"),
    "sherpa-onnx.aar": ("https://github.com/k2-fsa/sherpa-onnx/releases/download/v1.13.4/sherpa-onnx-1.13.4.aar",
                        "03f9c4df965f21c71269365a7951a7f23b5696fddd093fa318c80d65550ab780"),
    "kotlin-stdlib.jar": ("https://repo1.maven.org/maven2/org/jetbrains/kotlin/kotlin-stdlib/1.9.24/kotlin-stdlib-1.9.24.jar",
                          "858b902696da9cf585ab9d98ffc1c2712269828354dfe9107e3711b084a36468"),
    "cori-medium.tar.bz2": ("https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-piper-en_GB-cori-medium.tar.bz2",
                            "49c9a5361bbdd95d7ca9687c4de11e5908481f65e7c7c368960df79949fdac2b"),
}
LIBS = ("libonnxruntime.so", "libsherpa-onnx-jni.so")
MODEL = "vits-piper-en_GB-cori-medium/"

def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()

def get(name):
    url, want = FILES[name]; path = os.path.join(CACHE, name)
    if os.path.exists(path) and sha(path) == want: return path
    os.makedirs(CACHE, exist_ok=True); part = path + ".part"
    for attempt in (1, 2):
        try:
            with urllib.request.urlopen(url, timeout=60) as r, open(part, "wb") as f: shutil.copyfileobj(r, f)
            break
        except OSError as e:
            if attempt == 2: sys.exit(f"can't download {url}: {e}")
    got = sha(part)
    if got != want: sys.exit(f"{name}: SHA-256 is {got}, expected {want}. Not using it.")
    os.replace(part, path); return path

def english(name):
    """The espeak-ng-data files an English voice reads (0.9 MB of 19)."""
    return name in ("phondata", "phonindex", "phontab", "intonations", "en_dict") or name.startswith("lang/gmw/en")

def main():
    if len(sys.argv) < 2: sys.exit(__doc__)
    out, abis = sys.argv[1], sys.argv[2:] or ["arm64-v8a", "armeabi-v7a"]
    for d in ("jars", "assets/voice"): os.makedirs(os.path.join(out, d), exist_ok=True)
    for name in ("engine-lib", "sherpa-onnx"):
        with zipfile.ZipFile(get(name + ".aar")) as z:
            open(os.path.join(out, "jars", name + ".jar"), "wb").write(z.read("classes.jar"))
            if name == "sherpa-onnx":
                for abi in abis:
                    os.makedirs(os.path.join(out, "lib", abi), exist_ok=True)
                    for so in LIBS: open(os.path.join(out, "lib", abi, so), "wb").write(z.read(f"jni/{abi}/{so}"))
    shutil.copy(get("kotlin-stdlib.jar"), os.path.join(out, "jars", "kotlin-stdlib.jar"))
    model = {"en_GB-cori-medium.onnx": "cori-medium.onnx", "tokens.txt": "tokens.txt", "MODEL_CARD": "MODEL_CARD"}
    espeak = io.BytesIO(); n = 0
    with tarfile.open(get("cori-medium.tar.bz2")) as t, zipfile.ZipFile(espeak, "w", zipfile.ZIP_DEFLATED) as z:
        for m in t:
            name = m.name[2:] if m.name.startswith("./") else m.name
            if not m.isfile() or not name.startswith(MODEL): continue
            name = name[len(MODEL):]
            if name in model:
                with open(os.path.join(out, "assets", "voice", model.pop(name)), "wb") as f: shutil.copyfileobj(t.extractfile(m), f)
            elif name.startswith("espeak-ng-data/") and english(name[15:]):
                z.writestr(zipfile.ZipInfo(name[15:]), t.extractfile(m).read(), zipfile.ZIP_DEFLATED); n += 1
    if model or n < 6: sys.exit(f"the voice download is missing {sorted(model) or 'espeak-ng-data'}")
    open(os.path.join(out, "assets", "espeak-ng-data.zip"), "wb").write(espeak.getvalue())
    print(f"voice: cori-medium, espeak-ng-data ({n} English files), native libraries for {' '.join(abis)}")

if __name__ == "__main__": main()
