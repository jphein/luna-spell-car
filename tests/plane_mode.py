#!/usr/bin/env python3
"""Plane-mode smoke test: the real APK on a real Android (emulator or tablet) in airplane mode.
  make plane                              builds a debuggable x86_64 APK, then runs this
  python3 tests/plane_mode.py [apk]

Needs adb and one connected device; with none, it starts the AVD named in $PLANE_AVD (default luna-plane).
THE APP IS UNINSTALLED FIRST, so never run it on Luna's tablet: it refuses anything but an emulator unless PLANE_WIPE=1.
It drives the app through the WebView's DevTools socket and reads the voice's own log lines. DevTools is open for debuggable
builds, and for any app on a userdebug Android: a release APK (ARM only) runs on the Android 11 google_apis x86_64 image."""
import base64, hashlib, json, os, re, socket, struct, subprocess, sys, time, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SDK = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT") or os.path.expanduser("~/android-sdk")
ADB = os.path.join(SDK, "platform-tools", "adb")
APK = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "build", "luna-spell-car.apk")
PKG, PORT = "com.jphein.lunaspellcar", 9333
fails = []

def check(ok, msg):
    print(("  ok   " if ok else "  FAIL ") + msg, flush=True)
    if not ok: fails.append(msg)
def adb(*a, timeout=60, ok=True):
    r = subprocess.run([ADB, *a], capture_output=True, text=True, timeout=timeout)
    if ok and r.returncode: sys.exit(f"adb {' '.join(a)}: {r.stdout}{r.stderr}")
    return r.stdout.strip()
def sh(cmd, **k): return adb("shell", cmd, **k)
def until(fn, seconds, every=0.3):
    end = time.time() + seconds
    while time.time() < end:
        v = fn()
        if v: return v
        time.sleep(every)
    return None

class Page:
    """Just enough of the DevTools protocol to run JavaScript in the app's WebView."""
    def __init__(self):
        pid = until(lambda: sh(f"pidof {PKG}", ok=False), 20) or sys.exit("the app isn't running")
        adb("forward", f"tcp:{PORT}", f"localabstract:webview_devtools_remote_{pid.split()[0]}")
        def find():
            try: return [p for p in json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json", timeout=5)) if "index.html" in p["url"]]
            except OSError: return None
        pages = until(find, 40) or sys.exit("no DevTools socket: is this APK debuggable? (make plane builds one)")
        path = "/" + pages[0]["webSocketDebuggerUrl"].split("/", 3)[3]
        self.s = socket.create_connection(("127.0.0.1", PORT), timeout=90); self.n = 0; self.buf = b""; self.events = []
        self.s.sendall((f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{PORT}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                        f"Sec-WebSocket-Key: {base64.b64encode(os.urandom(16)).decode()}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        while b"\r\n\r\n" not in self.buf: self.buf += self.s.recv(4096)
        head, self.buf = self.buf.split(b"\r\n\r\n", 1); assert b" 101 " in head, head
        for d in ("Runtime", "Network"): self.call(d + ".enable")
        until(lambda: self.js("typeof screens === 'object' && document.readyState === 'complete'"), 30)
    def _take(self, n):
        while len(self.buf) < n:
            b = self.s.recv(65536)
            if not b: sys.exit("the app closed the DevTools connection (did it crash?)")
            self.buf += b
        out, self.buf = self.buf[:n], self.buf[n:]; return out
    def _read(self):
        data = b""
        while True:
            a, b = self._take(2); n = b & 127
            if n == 126: n = struct.unpack(">H", self._take(2))[0]
            elif n == 127: n = struct.unpack(">Q", self._take(8))[0]
            part = self._take(n)
            if a & 15 in (0, 1):
                data += part
                if a & 128: return json.loads(data)
    def call(self, method, **params):
        self.n += 1; me = self.n; raw = json.dumps({"id": me, "method": method, "params": params}).encode(); mask = os.urandom(4)
        size = bytes([128 | len(raw)]) if len(raw) < 126 else b"\xfe" + struct.pack(">H", len(raw))
        self.s.sendall(b"\x81" + size + mask + bytes(c ^ mask[i % 4] for i, c in enumerate(raw)))
        while True:
            m = self._read()
            if m.get("id") == me: return m.get("result", m)
            self.events.append(m)
    def js(self, code):
        r = self.call("Runtime.evaluate", expression=code, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in r: raise AssertionError(json.dumps(r["exceptionDetails"])[:400])
        return r.get("result", {}).get("value")
    def speak(self, text):
        return self.js("""new Promise(res => { stopSpeech(); const t0 = performance.now(), ms = () => Math.round(performance.now() - t0), u = new SpeechSynthesisUtterance(%s); let s = -1;
          u.rate = 0.92; u.voice = voice; u.onstart = () => { s = ms(); }; u.onerror = () => res({ error: true, start: s, end: s });
          u.onend = () => res({ start: s, end: ms() }); speechSynthesis.speak(u); setTimeout(() => res({ timeout: true, start: s, end: s }), 60000); })""" % json.dumps(text))

def piper(page): return page.js("!!voice && voice.name.startsWith('piper-')")
def private(cmd):
    """Runs a command in the app's own folder: as the app in a debuggable build, else as root (userdebug images only)."""
    if "uid=" in sh(f"run-as {PKG} id", ok=False): return sh(f"run-as {PKG} sh -c '{cmd}'", ok=False)
    adb("root", ok=False); adb("wait-for-device")
    return sh(f"cd /data/data/{PKG} && {cmd}", ok=False)
def fast(log):
    m = re.search(r"speed make_ms=(\d+) audio_ms=(\d+)", log); return bool(m) and int(m[1]) <= 3 * int(m[2])
def voice_log(): return sh("logcat -d -v raw -s LunaVoice:*")
def start(): sh(f"am start -W -n {PKG}/.MainActivity"); return Page()
def online(): return "yes" in sh("(ping -c 1 -W 3 1.1.1.1 >/dev/null 2>&1 || toybox nc -w 3 1.1.1.1 443 </dev/null >/dev/null 2>&1) && echo yes", ok=False)

def device():
    if not re.search(r"\tdevice\b", adb("devices")):
        subprocess.Popen([os.path.join(SDK, "emulator", "emulator"), "-avd", os.environ.get("PLANE_AVD", "luna-plane"), "-no-window", "-no-snapshot",
                          "-no-boot-anim", "-gpu", "swiftshader_indirect"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        adb("wait-for-device", timeout=240)
    until(lambda: sh("getprop sys.boot_completed", ok=False) == "1", 300, 2) or sys.exit("the device didn't boot")
    if sh("getprop ro.kernel.qemu") != "1" and sh("getprop ro.boot.qemu") != "1" and os.environ.get("PLANE_WIPE") != "1":
        sys.exit("this is a real tablet: the test uninstalls the app, and Luna's saved things with it. PLANE_WIPE=1 if that's all right.")
    print(f"device: {sh('getprop ro.product.model')} · Android {sh('getprop ro.build.version.release')} · {sh('getprop ro.product.cpu.abi')} · "
          f"{sh('nproc')} cores · APK {os.path.getsize(APK) / 1e6:.1f} MB, sha256 {hashlib.sha256(open(APK, 'rb').read()).hexdigest()}")

def main():
    device(); before = sh("settings get global airplane_mode_on")
    try:
        sh("cmd connectivity airplane-mode disable"); was = until(online, 40, 2)
        sh("cmd connectivity airplane-mode enable"); sh("svc wifi disable", ok=False); time.sleep(3)
        if was: check(not online(), "airplane mode cuts the network (it answered before)")
        else: check(False, "no control: the network never answered, so airplane mode proves nothing here")
        adb("uninstall", PKG, ok=False); adb("install", APK, timeout=300); sh("logcat -G 16M", ok=False); sh("logcat -c")
        page = start()
        print(f"       installed as {sh(f'dumpsys package {PKG} | grep -m1 primaryCpuAbi')} · {sh(f'dumpsys package {PKG} | grep -m1 versionName')}")
        check(piper(page), "the built-in voice is chosen on the first start")

        r = page.speak("Zorblax likes pickles. He keeps them in a purple hat. The hat can sing!")
        check(r["end"] - r["start"] > 1500, f"Rootha speaks with no internet (first line, the voice still loading): {r}")
        # A phone's ARM code on an x86_64 emulator is translated and about 20 times too slow: there the app must notice, and
        # leave Cori out. Anywhere else she has to be fast enough.
        until(lambda: "not loaded" in voice_log() or fast(voice_log()) or voice_log().count("speed make_ms") > 1, 300, 1); time.sleep(1); log = voice_log()
        print(f"       {re.findall(r'(?:loaded|speed|not loaded).*', log)}")
        slow = sh(f"dumpsys package {PKG} | grep -m1 primaryCpuAbi").split("=")[-1] != sh("getprop ro.product.cpu.abi")
        check("loaded unpack_ms" in log and min([int(m) for m in re.findall(r"audio_ms=(\d+)", log)] or [0]) > 1000, "the built-in voice loads and makes a whole sentence")
        if slow: check("too slow" in log and not piper(page), "translated ARM code: the app sees Cori is too slow and uses the tablet's voice")
        else: check("too slow" not in log and piper(page), "Cori is fast enough to be the voice")
        r = page.speak("Zorblax lost his hat. A kind cloud gave it back! He danced until bedtime.")
        check(r["end"] - r["start"] > 1500 and r["start"] < 5000, f"three sentences she makes up herself: {r}")
        new = page.speak("You have three blue mana and two red mana.")
        check(new["end"] - new["start"] > 1200, f"a new line: {new}")
        r = page.speak("You have three blue mana and two red mana.")
        check(r["end"] - r["start"] > 1200 and r["start"] <= max(250, new["start"]), f"the same line again: {r}")
        if page.js("!!Object.keys((window.__VOICE_PACK__ || {}).clips || {}).length"):  # recorded lines play as sound files, not through Piper
            page.js("""window.__played = []; { const p = HTMLMediaElement.prototype.play; HTMLMediaElement.prototype.play = function () { __played.push(this); return p.call(this); }; } true""")
            lines = len(voice_log().splitlines()); r = page.speak("Hooray! It's a dragon party!")
            heard = page.js("__played.map(a => Math.round(a.currentTime * 1000))")
            check(len(heard) == 2 and min(heard) > 200 and len(voice_log().splitlines()) == lines, f"a recorded line plays its recordings (ms heard {heard}): {r}")
        log = voice_log(); made = [tuple(map(int, m)) for m in re.findall(r"sentence chars=(\d+) make_ms=(\d+) audio_ms=(\d+) peak=(\d+)", log)]
        if not slow: check(len(made) >= 4 and all(m[3] > 2000 for m in made), f"the sound isn't silent (peaks {[m[3] for m in made]})")
        if fails: print("       the voice's log:\n" + "\n".join("         " + l for l in log.splitlines()[-25:]))
        if made: print(f"       {sum(m[1] for m in made) / sum(m[2] for m in made):.2f} s of work per second of speech")
        check(page.js("""new Promise(res => { const mk = t => { const u = new SpeechSynthesisUtterance(t); u.voice = voice; return u; }; let ended = false;
            const u = mk('This is a long line that should stop when she taps something else on the screen.'); u.onend = () => { ended = true; };
            u.onstart = () => setTimeout(() => { speechSynthesis.cancel(); const v = mk('Okay!'); v.onend = () => res(!ended); speechSynthesis.speak(v); }, 300);
            speechSynthesis.speak(u); setTimeout(() => res(false), 40000); })"""), "a tap stops the old line, and the new one is spoken")
        check(page.speak("🦄✨").get("timeout") is None, "a line of only pictures ends instead of hanging")

        page.js("""window.__err = []; addEventListener('error', e => __err.push(e.message)); addEventListener('unhandledrejection', e => __err.push(String(e.reason && e.reason.message || e.reason)));
          window.__said = 0; { const s = say; say = (t, f) => { __said++; s(t, f); }; } true""")
        ids = [i for i in page.js("Object.keys(screens)") if i not in ("home", "lesson")]; quiet = []
        for i in ids:
            page.js(f"go('home', true); window.__said = 0; go({json.dumps(i)}); true"); time.sleep(0.25)
            if not page.js(f"__said > 0 && !document.getElementById({json.dumps(i)}).classList.contains('hidden')"): quiet.append(i)
        check(not quiet, f"all {len(ids)} screens open and talk" + (f": not {quiet}" if quiet else ""))
        rockets = page.js("Object.keys(ROCKET)"); off = []
        for g in rockets:
            page.js(f"go({json.dumps(g)}, true); if (!rocketOn({json.dumps(g)})) $('rocketBtn').click(); true"); time.sleep(0.2)
            if not page.js(f"rocketOn({json.dumps(g)})"): off.append(g)
        check(not off, f"all {len(rockets)} rocket levels start" + (f": not {off}" if off else ""))
        # Dragon levels: earned first (three rocket wins, or level 2), then opened with her own button and won once, prize and all.
        dragons = page.js("typeof DRAGON === 'object' ? Object.keys(DRAGON) : []"); off = []
        for g in dragons:
            page.js(f"""(g => {{ stats.rocket = stats.rocket || {{}}; stats.rocket[g] = 3; stats.gxp = stats.gxp || {{}}; stats.gxp[g] = 10; go(g, true); __said = 0;
              for (let i = 0; i < 3 && !dragonOn(g); i++) $('rocketBtn').click(); }})({json.dumps(g)}); true"""); time.sleep(1)
            if not page.js(f"(g => {{ const on = dragonOn(g) && __said > 0, n = dragonWins(); addStar(); return on && dragonWins() === n + 1; }})({json.dumps(g)})"): off.append(g)
        check(dragons and not off, f"all {len(dragons)} dragon levels start, talk and can be won: {' '.join(dragons)}" + (f": not {off}" if off else ""))
        check(page.js("__err.length") == 0, f"no errors in any game {page.js('__err')}")
        page.js("go('home', true)")
        check(page.js("loadScript('vendor/jspdf.umd.min.js').then(() => !!(window.jspdf && window.jspdf.jsPDF))"), "printing loads from the APK")
        pic = page.js("""new Promise(res => { const p = window.__PICTURE_PACK__ || []; if (!p.length) return res('no pack listed');
          const i = new Image(); i.onload = () => res(i.naturalWidth + 'x' + i.naturalHeight); i.onerror = () => res('failed: ' + p[0].file);
          i.src = 'pack/' + p[0].file; setTimeout(() => res('timeout'), 10000); })""")
        check(pic == "480x360", f"a picture from the offline pack loads from the APK with no internet ({pic})")
        page.js("1"); urls = [e["params"]["request"]["url"] for e in page.events if e.get("method") == "Network.requestWillBeSent"]
        away = [u for u in urls if not u.startswith(("file:", "data:", "blob:"))]
        check(not away and any("jspdf" in u for u in urls), f"nothing tried to leave the tablet ({len(urls)} requests seen)" + (f": {away[:3]}" if away else ""))

        # A native crash while loading takes the app with it. After three of those it must stop trying.
        sh(f"am force-stop {PKG}"); prefs = private("cat shared_prefs/voice.xml")
        check('name="strikes" value="0"' in prefs, "a good load leaves no strikes")
        bad = base64.b64encode(prefs.replace('name="strikes" value="0"', 'name="strikes" value="3"').encode()).decode()
        private(f"echo {bad} | base64 -d > shared_prefs/voice.xml"); sh("logcat -c")
        page = start(); time.sleep(1)
        check("usable=false" in voice_log() and not piper(page), "after three crashed loads the app starts without the built-in voice")
        check(page.js("new Promise(res => { say('Hello', () => res(true)); setTimeout(() => res(false), 15000); })"), "and the game goes on with the tablet's voice (or without one)")
        crashes = sh("logcat -d -b crash", ok=False)
        check(PKG not in crashes, "no crash in the log" + (f": {crashes[-600:]}" if PKG in crashes else ""))
    finally:
        sh("cmd connectivity airplane-mode " + ("enable" if before == "1" else "disable"), ok=False); sh("svc wifi enable", ok=False)
        adb("forward", "--remove", f"tcp:{PORT}", ok=False)
    print("\n" + ("Plane mode: all good." if not fails else f"Plane mode: {len(fails)} check(s) failed.")); sys.exit(1 if fails else 0)

if __name__ == "__main__": main()
