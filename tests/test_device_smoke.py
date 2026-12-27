#!/usr/bin/env python3
"""Tests for tests/device_smoke.sh against a fake adb: a tiny pretend phone that installs, folds, taps, scrolls, crashes.
No phone or Android SDK needed.   Run: python3 tests/test_device_smoke.py"""
import json, os, subprocess, sys, tempfile, unittest, zipfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
SMOKE = os.path.join(HERE, "device_smoke.sh")

HTML = """<div class="games">
<button class="game-btn" data-go="window"><div class="ico"></div><b>Window Magic</b><span>Spot colors</span></button>
<button class="game-btn hidden" data-go="story" id="storyTile"><b>Story Time</b><span>Stories</span></button>
<button class="game-btn" data-go="catch"><b>Treasure Catch <span class="newtag">NEW</span></b><span>Catch!</span></button>
<button class="game-btn wide" data-go="book"><div><b>My Spellbook <span class="movietag hidden">NEW</span></b><span>Stickers</span></div></button>
</div><script>
const screens = { home: "", lesson: "", window: "Window Magic", story: "Story Time", catch: "Treasure Catch", book: "My Spellbook" };
</script>"""

# The pretend phone. State is a JSON file; every call is appended to calls.log. "My Spellbook" is below the fold.
FAKE_ADB = r'''#!/usr/bin/env python3
import json, os, re, sys
D = os.path.dirname(os.path.abspath(__file__)); P = os.path.join(D, "state.json"); S = json.load(open(P)); PKG = "com.jphein.lunaspellcar"
a = sys.argv[1:]; open(os.path.join(D, "calls.log"), "a").write(json.dumps(a) + "\n")
def done(out="", rc=0):
    json.dump(S, open(P, "w")); sys.stdout.buffer.write(out.encode("latin-1", "replace")); sys.stdout.flush(); sys.exit(rc)
assert a[:2] == ["-s", "fake:5555"], a
a = a[2:]
if a == ["get-state"]: done("device\n") if S["online"] else done("error: device not found\n", 1)
cmd = " ".join(a[1:]).replace("-T ", "", 1) if a[0] == "shell" else " ".join(a[1:])
TILES = [("Window Magic", 0, 300), ("Treasure Catch", 0, 900), ("My Spellbook", 1, 600)]
if "screencap" in cmd:
    S["caps"] += 1
    if S["caps"] == S["steal_shot"]: S["front"] = "com.android.chrome"
    done("\x89PNG fake " + S["front"] + " " + S["screen"])
if "pm install" in cmd or "package install" in cmd:
    n = int(re.search(r"-S (\d+)", cmd).group(1)); assert len(sys.stdin.buffer.read()) == n
    if S["install"] == "ok": S["installed"] = True; done("Success\n")
    done("Failure [" + S["install"] + "]\n", 1)
out = []
for c in [c.strip() for c in cmd.split(";") if c.strip()]:
    if c.startswith("cmd device_state state"):
        w = c.split()[3:]
        if w == ["reset"]: S["override"] = None
        elif w and w[0].isdigit(): S["override"] = int(w[0])
        else:
            n = S["override"] if S["override"] is not None else S["fold"]
            out.append("Committed state: DeviceState{identifier=%d, name='%s', app_accessible=%s}" % (n, "OPEN" if n else "CLOSE", "true" if n else "false"))
    elif c.startswith("cmd device_state print-states"):
        out.append("  DeviceState{identifier=0, name='CLOSE', app_accessible=false},\n  DeviceState{identifier=3, name='OPEN', app_accessible=true},")
    elif c.startswith("dumpsys power"): out.append("  mWakefulness=" + ("Awake" if S["awake"] else "Dozing"))
    elif c.startswith("dumpsys window"):
        out.append("    isKeyguardShowing=%s" % ("true" if S["locked"] else "false"))
        out.append("  mCurrentFocus=null\n  mCurrentFocus=Window{1 u0 %s/x.Main}" % S["front"] if S["awake"] else "  mCurrentFocus=null")
    elif "KEYCODE_WAKEUP" in c: S["awake"] = True
    elif "KEYCODE_SLEEP" in c: S["awake"] = False
    elif c.startswith("am force-stop"): S["pid"] = 0; S["front"] = "launcher"
    elif c.startswith("am start"):
        S["pid"] = 100; S["front"] = PKG; S["screen"] = "home"; S["scroll"] = 0; S["modal"] = True; out.append("Status: ok")
    elif c.startswith("pidof"): out.append(str(S["pid"]) if S["pid"] else "")
    elif c.startswith("wm size"): out.append("Physical size: 1080x2640")
    elif c.startswith("date"): out.append("12-26 18:00:00.000")
    elif c.startswith("dumpsys package"): out.append("    versionName=9.9.9")
    elif c.startswith("dumpsys SurfaceFlinger"): out.append("Display 77 (HWC display 0): port=1\nDisplay 78 (HWC display 1): port=2")
    elif c.startswith("dumpsys display"): out.append("")
    elif c.startswith("input swipe"):
        y1, y2 = int(c.split()[3]), int(c.split()[5]); S["scroll"] = 1 if y1 > y2 else 0
    elif "KEYCODE_BACK" in c:
        if S["modal"]: S["modal"] = False
        elif S["screen"] == "home": S["front"] = "launcher"
        else: S["screen"] = "home"; S["scroll"] = 0
    elif c.startswith("input tap"):
        x, y = map(int, c.split()[2:4])
        if S["screen"] == "home" and not S["modal"]:
            for t, page, ty in TILES:
                if page == S["scroll"] and abs(ty - y) < 50:
                    S["screen"] = S["opens"].get(t, t)
                    if S["crash_on"] == t: S["log"].append(S["crash"]); S["pid"] = S["crash_pid"]
                    if S["steal_on"] == t: S["front"] = "com.android.chrome"
    elif c.startswith("uiautomator dump"):
        n = []
        if S["front"] != PKG: n.append(("android.widget.EditText", "private message", 50))
        elif S["blank_dumps"] > 0: S["blank_dumps"] -= 1
        elif S["screen"] == "home":
            if S["scroll"] == 0: n.append(("android.widget.TextView", "Pick a magic game!", 200))
            n += [("android.widget.Button", t + " some words", y) for t, p, y in TILES if p == S["scroll"] and t not in S["missing"]]
            if S["modal"]: n = [("android.widget.Button", "Yay!", 1500)]
        else: n.append(("android.widget.TextView", S["screen"], 100))
        out.append("<?xml version='1.0' encoding='UTF-8'?><hierarchy rotation=\"0\">" + "".join(
            '<node text="%s" content-desc="" class="%s" package="%s" bounds="[100,%d][500,%d]"/>' % (t, k, S["front"], y - 40, y + 40) for k, t, y in n) + "</hierarchy>")
    elif c.startswith("echo"): out.append(c[5:])
    elif c.startswith("logcat"): out.append("\n".join(S["log"]))
    elif c.startswith(("sleep", "rm ", "cat ", "input keyevent")): pass
    else: sys.stderr.write("fake adb: unknown: " + c + "\n"); done(rc=99)
done("\n".join(out) + "\n")
'''

START = dict(online=True, install="ok", installed=False, fold=3, override=None, awake=True, locked=False, front="com.sec.launcher",
             screen="home", scroll=0, modal=False, pid=0, crash_on=None, crash="", crash_pid=100, steal_on=None, opens={}, missing=[],
             blank_dumps=1, log=[], caps=0, steal_shot=0)
FATAL = ("12-26 18:00:05.000  100  100 E AndroidRuntime: FATAL EXCEPTION: main\n"
         "12-26 18:00:05.000  100  100 E AndroidRuntime: Process: com.jphein.lunaspellcar, PID: 100")
ANR = "12-26 18:00:05.000  900  950 E ActivityManager: ANR in com.jphein.lunaspellcar (com.jphein.lunaspellcar/.MainActivity)"
JS = '12-26 18:00:05.000  100  100 I chromium: [INFO:CONSOLE(1700)] "Uncaught TypeError: x is null", source: file:///android_asset/index.html (1700)'


def run(args=(), **state):
    with tempfile.TemporaryDirectory() as d:
        adb = os.path.join(d, "adb"); out = os.path.join(d, "shots"); apk = os.path.join(d, "app.apk")
        with open(adb, "w") as f: f.write(FAKE_ADB)
        os.chmod(adb, 0o755)
        with open(os.path.join(d, "state.json"), "w") as f: json.dump({**START, **state}, f)
        with zipfile.ZipFile(apk, "w") as z: z.writestr("assets/index.html", HTML)
        r = subprocess.run(["bash", SMOKE, "--wait", "0", "--settle", "0", "--out", out, *args, apk, "fake:5555"], text=True,
                           capture_output=True, timeout=90, env={**os.environ, "ADB": adb, "ADB_SSH": ""})
        r.state = json.load(open(os.path.join(d, "state.json")))
        p = os.path.join(d, "calls.log"); r.calls = open(p).read() if os.path.exists(p) else ""
        r.shots = {f.rsplit(".", 1)[0]: open(os.path.join(out, f), "rb").read() for f in sorted(os.listdir(out))} if os.path.isdir(out) else {}
        r.all = r.stdout + r.stderr
        return r


CASES = {
    "good": {}, "fatal": dict(crash_on="Treasure Catch", crash=FATAL, crash_pid=0), "anr": dict(crash_on="Treasure Catch", crash=ANR),
    "js": dict(crash_on="Treasure Catch", crash=JS), "died": dict(crash_on="Treasure Catch", crash="", crash_pid=0),
    "sig": dict(install="INSTALL_FAILED_UPDATE_INCOMPATIBLE: signatures do not match"), "offline": dict(online=False),
    "busy": dict(front="com.android.chrome"), "steal": dict(steal_on="Treasure Catch"), "locked": dict(locked=True), "steal_shot": dict(steal_shot=2),
    "folded": dict(fold=0, awake=False), "missing": dict(missing=["My Spellbook"]), "wrong": dict(opens={"Window Magic": "Star Map"}),
    "folded_fatal": dict(fold=0, awake=False, crash_on="Window Magic", crash=FATAL, crash_pid=0),
}


class DeviceSmoke(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with ThreadPoolExecutor(4) as ex:
            cls.r = dict(zip(CASES, ex.map(lambda k: run(**CASES[k]), CASES)))
            cls.r["takeover"] = run(["--take-over"], front="com.android.chrome")

    def fails(self, name, *words, rc=1):
        r = self.r[name]; self.assertEqual(r.returncode, rc, r.all)
        for w in words: self.assertIn(w, r.all)
        return r

    def test_good_run_opens_every_visible_tile(self):
        r = self.r["good"]; self.assertEqual(r.returncode, 0, r.all)
        self.assertEqual(list(r.shots), ["00-home", "01-window", "03-catch", "04-book"])
        self.assertIn(b"Treasure Catch", r.shots["03-catch"])
        self.assertIn("Story Time", r.all)  # a hidden tile is named as skipped, not silently dropped
        self.assertIn("PASS", r.all)

    def test_fatal_exception_fails_and_names_the_screen(self): self.fails("fatal", "FATAL EXCEPTION", "Treasure Catch", "com.jphein.lunaspellcar")
    def test_anr_fails(self): self.fails("anr", "ANR in", "Treasure Catch")
    def test_uncaught_javascript_error_fails(self): self.fails("js", "Uncaught TypeError")
    def test_app_that_dies_quietly_fails(self): self.fails("died", "Treasure Catch")
    def test_missing_tile_fails(self): self.fails("missing", "My Spellbook")
    def test_tile_that_opens_the_wrong_screen_fails(self): self.fails("wrong", "Window Magic")
    def test_offline_phone(self): self.fails("offline", rc=2)

    def test_signature_mismatch_never_uninstalls(self):
        r = self.fails("sig", "INSTALL_FAILED_UPDATE_INCOMPATIBLE", rc=1)
        self.assertFalse(r.shots); self.assertNotIn("pm clear", r.calls)
        for r in self.r.values(): self.assertNotIn("uninstall", r.calls)

    def test_phone_in_use_is_left_alone(self):
        r = self.fails("busy", "com.android.chrome", rc=3)
        for w in ("install", "input", "am start"): self.assertNotIn(w, r.calls)

    def test_take_over_overrides_the_in_use_check(self): self.assertEqual(self.r["takeover"].returncode, 0, self.r["takeover"].all)

    def test_another_app_in_front_is_never_kept_in_a_screenshot(self):
        r = self.fails("steal", "com.android.chrome", rc=3)
        for name, png in r.shots.items(): self.assertNotIn(b"chrome", png, name)
        self.assertNotIn("private message", r.all)
        self.assertEqual(r.state["front"], "com.android.chrome")  # and it stopped touching the phone

    def test_app_that_jumps_in_during_the_capture_is_not_kept(self):
        r = self.fails("steal_shot", "not kept", rc=3); self.assertEqual(list(r.shots), ["00-home"])

    def test_locked_phone(self): self.fails("locked", "unlock", rc=3)

    def test_folded_phone_is_opened_and_put_back(self):
        for name, rc in (("folded", 0), ("folded_fatal", 1)):
            r = self.r[name]; self.assertEqual(r.returncode, rc, r.all)
            self.assertIn('state 3', r.calls); self.assertIsNone(r.state["override"], name); self.assertFalse(r.state["awake"], name)


if __name__ == "__main__":
    unittest.main(warnings="ignore")
