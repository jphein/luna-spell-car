#!/usr/bin/env python3
"""Real-device smoke test (run it through tests/device_smoke.sh).

Installs the APK, opens the app, waits, then opens every tile on the home screen, checks that the right screen came up,
and takes a screenshot of each. The tiles come from the APK itself and are found by their label, so a moved or new tile
needs no change here. Fails on any FATAL EXCEPTION or ANR in the phone's log, an uncaught JavaScript error in the app,
the app dying, a missing tile, or a tile that opens the wrong screen.

What it does to the phone: installs over the old version (never uninstalls, so saved data stays), opens each game once
(which counts as a play and clears its NEW tag), and closes the app at the end. A folded phone is told to act open and
is set back afterwards. If another app is in front it stops at once and keeps no screenshot of it.

Exit: 0 pass, 1 the app failed, 2 bad arguments or phone unreachable, 3 phone locked or in use (try again)."""
import argparse, io, os, re, shlex, shutil, signal, subprocess, sys, tempfile, time, zipfile
import xml.etree.ElementTree as ET

PKG = "com.jphein.lunaspellcar"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME_TEXT = "Pick a magic game!"
CLOSE_TEXT = "Yay!"  # the button on a celebration that covers the screen


class AppFailed(Exception): pass
class Setup(Exception): pass
class Busy(Exception): pass


class Phone:
    def __init__(self, serial, host):
        self.serial, self.host, self.tmp = serial, host, tempfile.mkdtemp(prefix="device-smoke-")
        self.ssh = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "-o", "ControlMaster=auto",
                    "-o", f"ControlPath={self.tmp}/c", "-o", "ControlPersist=60"]

    def adb(self, *args, stdin=None, timeout=40):
        cmd = [os.environ.get("ADB") or "adb", "-s", self.serial, *args]
        if self.host: cmd = [*self.ssh, self.host, shlex.join(cmd)]
        try:
            return subprocess.run(cmd, stdin=stdin or subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise Setup(f"the phone did not answer within {timeout} s")
        except OSError as e:
            raise Setup(str(e))

    def sh(self, *commands, timeout=40):
        return self.adb("shell", "; ".join(commands), timeout=timeout).stdout.decode("utf-8", "replace")

    def close(self):
        if self.host: subprocess.run([*self.ssh, "-O", "exit", self.host], capture_output=True)
        shutil.rmtree(self.tmp, ignore_errors=True)


def tiles_in(apk):
    """[(id, label, screen title, hidden)] in home-screen order, read from the page inside the APK."""
    try:
        with zipfile.ZipFile(apk) as z: html = z.read("assets/index.html").decode("utf-8")
    except (OSError, KeyError, zipfile.BadZipFile) as e:
        raise Setup(f"cannot read the app page from {apk}: {e}")
    titles = dict(re.findall(r'(\w+):\s*"([^"]*)"', re.search(r"const screens = \{(.*?)\}", html, re.S).group(1)))
    out = []
    for cls, attrs, body in re.findall(r'<button class="(game-btn[^"]*)"([^>]*)>(.*?)</button>', html, re.S):
        go, label = re.search(r'data-go="(\w+)"', attrs), re.search(r"<b>\s*([^<]+)", body)
        if go and label: out.append((go.group(1), label.group(1).strip(), titles.get(go.group(1), ""), "hidden" in cls.split()))
    if not out: raise Setup("found no game tiles in the APK's page")
    return out


class Look:
    """One look at the phone: which app is in front, what is on screen, and any crash so far."""
    def __init__(self, raw):
        front, _, rest = raw.partition("@@XML"); xml, _, rest = rest.partition("@@LOG"); log, _, pid = rest.partition("@@PID")
        self.front, self.pid, self.nodes, self.view = focused(front), pid.strip(), [], None
        try: tree = ET.fromstring(xml[xml.index("<hierarchy"):xml.rindex(">") + 1])
        except (ValueError, ET.ParseError): tree = None
        for n in tree.iter("node") if tree is not None else ():
            if n.get("package") != PKG: continue  # never read what another app shows
            box = tuple(map(int, re.findall(r"-?\d+", n.get("bounds", "")))); text = (n.get("text") or n.get("content-desc") or "").strip()
            if len(box) != 4: continue
            if n.get("class", "").endswith("WebView"): self.view = self.view or box
            if text: self.nodes.append((text, n.get("class", ""), box))
        lines = log.splitlines(); self.crash = None
        for i, l in enumerate(lines):
            if "FATAL EXCEPTION" in l or "ANR in" in l or "Fatal signal" in l or (re.search(r'CONSOLE.*"Uncaught ', l) and "android_asset" in l):
                self.crash = "\n".join(lines[i:i + 12]); break

    def has(self, text): return any(t == text for t, _, _ in self.nodes)
    def tile(self, label):
        for t, cls, (x1, y1, x2, y2) in self.nodes:
            if cls.endswith("Button") and t.startswith(label) and y2 - y1 >= 40: return (x1 + x2) // 2, (y1 + y2) // 2


def focused(text):
    """The package in front, or '' when nothing is (screen off, or between windows)."""
    m = re.findall(r"mCurrentFocus=Window\{\S+ \S+ ([^}]+)\}", text)
    return ("" if not m else PKG if any(PKG in w for w in m) else m[-1].split("/")[0])


class Smoke:
    def __init__(self, a, phone):
        self.a, self.p, self.pid, self.shots, self.view = a, phone, None, 0, None
        self.override = self.asleep = self.started = False; self.display = ""; self.bad = []

    def look(self, *first):
        raw = self.p.sh(*first, "dumpsys window | grep mCurrentFocus", "echo @@XML",
                        "uiautomator dump /data/local/tmp/smoke.xml >/dev/null 2>&1 && cat /data/local/tmp/smoke.xml", "rm -f /data/local/tmp/smoke.xml",
                        "echo; echo @@LOG", f"logcat -d -b main,system,crash -v threadtime -T '{self.since}' -s AndroidRuntime:E ActivityManager:E libc:F chromium:I",
                        "echo @@PID", f"pidof {PKG}")
        l = Look(raw)
        if l.crash: raise AppFailed(l.crash)
        if self.pid and l.pid != self.pid: raise AppFailed("the app stopped or restarted by itself (no crash line in the log)")
        if l.front not in ("", PKG): raise Busy(f"{l.front} came to the front: someone is using the phone")
        self.view = l.view or self.view
        return l

    def shot(self, name):
        front = lambda: focused(self.p.sh("dumpsys window | grep mCurrentFocus"))
        before = front(); png = self.p.adb("exec-out", "screencap " + self.display + "-p").stdout; after = front()
        if before != PKG or after != PKG: raise Busy(f"{(after if before == PKG else before) or 'another window'} was in front: screenshot not kept")
        if not png.startswith(b"\x89PNG"): raise Setup("the phone returned no screenshot")
        path = os.path.join(self.a.out, name)
        try:  # smaller, and without the status bar (the phone owner's notifications); needs Pillow
            from PIL import Image
            im = Image.open(io.BytesIO(png)).convert("RGB")
            if self.view: im = im.crop((max(0, self.view[0]), max(0, self.view[1]), min(im.width, self.view[2]), min(im.height, self.view[3])))
            im.thumbnail((540, 1400)); im.save(path + ".jpg", quality=82)
        except Exception:
            with open(path + ".png", "wb") as f: f.write(png)
        self.shots += 1

    def pause(self): return f"sleep {self.a.settle}"
    def swipe(self, up=True):
        x1, y1, x2, y2 = self.view or (0, 0, self.w, self.h); x, h = (x1 + x2) // 2, y2 - y1; lo, hi = y1 + h * 3 // 10, y1 + h * 7 // 10
        return f"input swipe {x} {hi if up else lo} {x} {lo if up else hi} 900"

    def home(self, pages=0):
        """Back to the top of the home screen, closing whatever covers it."""
        for _ in range(10):
            l = self.look(self.pause())
            if l.has(CLOSE_TEXT): self.p.sh("input keyevent KEYCODE_BACK"); continue
            if l.has(HOME_TEXT): return l
            if any(l.tile(t[1]) for t in self.tiles): self.p.sh(*[self.swipe(False)] * (pages + 1))
            elif l.nodes: self.p.sh("input keyevent KEYCODE_BACK")  # an empty look: the page is not readable yet, so wait
        raise AppFailed("could not get to the home screen")

    def prepare(self):
        a = self.a; r = self.p.adb("get-state", timeout=20)
        if r.stdout.strip() != b"device": raise Setup(f"phone {a.serial} is not reachable: {(r.stderr or r.stdout).decode('utf-8', 'replace').strip()}")
        s = self.p.sh("dumpsys power | grep mWakefulness=", "dumpsys window | grep -E 'mCurrentFocus|isKeyguardShowing'", "cmd device_state state 2>/dev/null", "wm size")
        self.asleep = "mWakefulness=Awake" not in s; front = focused(s)
        if not a.take_over and not self.asleep and front and front != PKG and "launcher" not in front:
            raise Busy(f"{front} is open on the phone: someone may be using it (--take-over runs anyway)")
        self.w, self.h = map(int, re.search(r"size: (\d+)x(\d+)", s).groups())
        fold = re.search(r"Committed state: .*?app_accessible=(\w+)", s)
        if fold and fold.group(1) == "false":
            m = re.search(r"identifier=(\d+), name='OPEN[^']*'", self.p.sh("cmd device_state print-states"))
            if not m: raise Busy("the phone is folded: open it")
            self.override = True; self.p.sh(f"cmd device_state state {m.group(1)}", "sleep 1" if a.settle else "sleep 0"); print("  folded: acting open for this run")
        self.p.sh("input keyevent KEYCODE_WAKEUP")
        if "isKeyguardShowing=true" in self.p.sh("dumpsys window | grep isKeyguardShowing"): raise Busy("the phone is locked: unlock it")
        ids = re.findall(r"^Display (\d+) ", self.p.sh("dumpsys SurfaceFlinger --display-id"), re.M)
        self.display = f"-d {ids[0]} " if len(ids) > 1 else ""

    def install(self):
        with open(self.a.apk, "rb") as f:  # streamed, so the APK need not be copied to the machine that runs adb
            r = self.p.adb("shell", "-T", f"cmd package install -r -S {os.path.getsize(self.a.apk)}", stdin=f, timeout=120)
        out = (r.stdout + r.stderr).decode("utf-8", "replace").strip()
        if "Success" not in out: raise AppFailed(f"install failed: {out}\n(not uninstalling the old version: that would erase saved data)")
        v = re.search(r"versionName=(\S+)", self.p.sh(f"dumpsys package {PKG} | grep versionName"))
        print(f"  ok   installed {v.group(1) if v else '?'}")

    def launch(self):
        self.since = self.p.sh("date '+%m-%d %H:%M:%S.000'").strip(); self.started = True
        out = self.p.sh(f"am force-stop {PKG}", f"am start -W -n {PKG}/.MainActivity")
        if "Status: ok" not in out: raise AppFailed("the app did not start: " + out.strip())
        time.sleep(self.a.wait)
        self.pid = self.p.sh(f"pidof {PKG}").strip() or None
        self.look()
        if not self.pid: raise AppFailed("the app is not running after launch")
        self.shot("00-home"); print("  ok   home screen")

    def find_tiles(self):
        l, where = self.home(), {}
        for page in range(15):
            for go, label, *_ in self.tiles:
                at = l.tile(label); v = self.view or (0, 0, self.w, self.h)
                if go not in where and at and v[1] + (v[3] - v[1]) * .08 < at[1] < v[3] - (v[3] - v[1]) * .06: where[go] = (page, *at)
            if all(t[0] in where or t[3] for t in self.tiles): break
            before = l.nodes; l = self.look(self.swipe(), self.pause())
            if l.nodes == before: break
        self.p.sh(*[self.swipe(False)] * (page + 1)); self.home(); return where

    def open(self, where, title, first):
        page, x, y = where
        go = [*([] if first else ["input keyevent KEYCODE_BACK", self.pause()]), *[self.swipe()] * page, *([self.pause()] if page else []), f"input tap {x} {y}", self.pause()]
        l = self.look(*go)
        for _ in range(3):
            if l.has(title): return True
            l = self.look(self.pause())
        return False

    def run(self):
        self.tiles = tiles_in(self.a.apk); os.makedirs(self.a.out, exist_ok=True)
        self.prepare(); self.install()
        for f in os.listdir(self.a.out):  # last run's screenshots
            if re.fullmatch(r"\d\d-\w+\.(png|jpg)", f): os.remove(os.path.join(self.a.out, f))
        now = "launch"
        try:
            self.launch(); now = "home screen"; where = self.find_tiles(); at_home = True
            for i, (go, label, title, hidden) in enumerate(self.tiles, 1):
                now = label
                if go not in where:
                    if hidden: print(f"  skip {label}: hidden in this build until it is switched on")
                    else: self.bad.append(f"{label}: no such tile on the home screen"); print(f"  FAIL {label}: tile not found")
                    continue
                ok = self.open(where[go], title, at_home)
                if not ok: self.home(where[go][0]); ok = self.open(where[go], title, True)  # once more, from a clean start
                self.shot(f"{i:02d}-{go}"); at_home = False
                if not ok: self.bad.append(f"{label}: did not open \"{title}\"")
                print(f"  {'ok  ' if ok else 'FAIL'} {label}")
        except AppFailed as e:
            raise AppFailed(f"{now}: {e}")

    def restore(self, busy):
        todo = []
        if self.started and not busy: todo.append(f"am force-stop {PKG}")
        if self.override: todo.append("cmd device_state state reset")
        if self.asleep and not busy: todo.append("input keyevent KEYCODE_SLEEP")
        if todo: self.p.sh(*todo)


def main():
    ap = argparse.ArgumentParser(prog="tests/device_smoke.sh", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("apk"); ap.add_argument("serial", help="adb target, e.g. 10.0.11.116:5555")
    ap.add_argument("--ssh", default=os.environ.get("ADB_SSH", ""), metavar="HOST", help="run adb on this machine over ssh")
    ap.add_argument("--out", default=os.path.join(ROOT, "docs", "screenshots", "device"), help="screenshot folder")
    ap.add_argument("--wait", type=float, default=10, help="seconds to wait after launch")
    ap.add_argument("--settle", type=float, default=1, help="seconds to wait after each tap")
    ap.add_argument("--take-over", action="store_true", help="run even if another app is open on the phone")
    a = ap.parse_args(); signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    phone = Phone(a.serial, a.ssh); s = Smoke(a, phone); t = time.time(); rc, busy = 0, False
    try:
        s.run()
        if s.bad: rc = 1; print("FAIL\n  " + "\n  ".join(s.bad))
        else: print(f"PASS: {s.shots} screens, no crash, {time.time() - t:.0f} s. Screenshots in {a.out}; look at them before committing (the repo is public).")
    except AppFailed as e: rc = 1; print(f"FAIL {e}")
    except Setup as e: rc = 2; print(f"STOP {e}")
    except Busy as e: rc, busy = 3, True; print(f"STOP {e}")
    finally:
        try: s.restore(busy)
        except Setup as e: print(f"could not put the phone back as it was: {e}")
        phone.close()
    return rc


if __name__ == "__main__":
    sys.exit(main())
