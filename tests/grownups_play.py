#!/usr/bin/env python3
"""The grown-ups' part of the app, by touch, in airplane mode, on the APK. Throwaway QA for row 6c3c15a6.
Print my creatures and Print my scene must leave real PDFs in Downloads; Save a backup must leave a Spellbook backup there;
Restore a backup goes through Android's own file picker (driven by uiautomator) and must bring a lost creature home."""
import json, os, re, sys, time
sys.path.insert(0, os.path.join(os.getcwd(), "tests"))
import dragon_play as D
import movie_play as M
import plane_mode as P
from plane_mode import check, until

js, tap, shot, hidden, J = D.js, D.tap, D.shot, M.hidden, D.J
D.SETTLE = True
DL = "/sdcard/Download"
SEED = """(() => { pets = pets.filter(p => p.id !== 'qa1'); pets.push({ id: 'qa1', kind: 'unicorn', color: 'P', p: 1, t: 1, power: 'fly', name: 'Sparkle' }); store('luna_pets', pets);
  scene = { bg: 'castle', items: { castle: [{ s: '🦄', x: .4, y: .5 }, { s: '⭐', x: .7, y: .3 }] } }; saveScene(); renderBook(); return true; })()"""

def ls(): return P.sh(f"ls {DL}", ok=False)

def pdf(name, secs=40):
    if not until(lambda: name in ls(), secs, 1): raise AssertionError(f"no {name} in Downloads: {ls()!r}")
    time.sleep(1.5); head = P.sh(f"head -c 4 {DL}/{name}", ok=False); size = int(P.sh(f"stat -c %s {DL}/{name}", ok=False).strip() or 0)
    if head != "%PDF" or size < 20000: raise AssertionError(f"{name} isn't a real PDF (starts {head!r}, {size} bytes)")
    print(f"       {name}: {size} bytes in Downloads", flush=True)

def back_to_app():
    """Saving a PDF opens Android's 'open it with' chooser over the app; Back closes it, like a grown-up would."""
    for _ in range(3):
        time.sleep(1.5)
        if P.PKG in P.sh("dumpsys window | grep -m1 mCurrentFocus", ok=False): return
        P.sh("input keyevent 4")
    raise AssertionError(f"didn't come back to the app: {P.sh('dumpsys window | grep -m1 mCurrentFocus', ok=False).strip()}")

def print_cards():
    P.sh(f"rm -f {DL}/Lunas_Creature_Cards*.pdf", ok=False)
    M.go_home_tile("book"); tap("$('printBtn')", "Print my creatures")
    pdf("Lunas_Creature_Cards.pdf"); back_to_app()
    if not until(lambda: js("__lines.some(t => /cards are ready/.test(t))"), 10): raise AssertionError("Rootha didn't say the cards are ready")

def print_scene():
    P.sh(f"rm -f {DL}/Lunas_Sticker_Scene*.pdf", ok=False)
    M.go_home_tile("book"); tap("$('scOpen')", "My sticker scene")
    if not until(lambda: js("current") == "scene", 4): raise AssertionError("the sticker scene didn't open")
    tap("$('scPrint')", "Print my scene"); pdf("Lunas_Sticker_Scene.pdf"); back_to_app()

def backup():
    P.sh(f"rm -f {DL}/luna-spellbook-*.json", ok=False)
    M.go_home_tile("book"); tap("$('bkSave')", "Save a backup")
    if not until(lambda: re.search(r"luna-spellbook-[\d-]+\.json", ls()), 20, 1): raise AssertionError(f"no backup in Downloads: {ls()!r}")
    name = re.search(r"luna-spellbook-[\d-]+\.json", ls()).group(0); time.sleep(1)
    d = json.loads(P.sh(f"cat {DL}/{name}", ok=False))
    if d.get("app") != "luna-spell-car" or not any(p.get("id") == "qa1" for p in d.get("pets", [])): raise AssertionError(f"{name} isn't her Spellbook (app={d.get('app')}, {len(d.get('pets', []))} creatures)")
    if not until(lambda: js("__lines.some(t => /Backup saved/.test(t))"), 6): raise AssertionError("Rootha didn't say the backup is saved")
    print(f"       {name}: {len(d['pets'])} creatures, {len(d.get('drawings', []))} paintings", flush=True)
    return name

def ui():
    P.sh("uiautomator dump /sdcard/ui.xml", ok=False, timeout=30); return P.sh("cat /sdcard/ui.xml", ok=False)

def ui_tap(xml, pattern, k=0):
    """Taps the node whose text matches; k varies the touch (tap at the text, a 150 ms press, a tap on the row's icon)."""
    for m in re.finditer(r'<node [^>]*>', xml):
        n = m.group(0); t = re.search(r' text="([^"]*)"', n); b = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', n)
        if t and b and re.search(pattern, t.group(1)):
            x1, y1, x2, y2 = map(int, b.groups()); x, y = (x1 + x2) // 2, (y1 + y2) // 2
            how = ("tap", "press", "icon")[k % 3]
            if how == "tap": P.sh(f"input tap {x} {y}")
            elif how == "press": P.sh(f"input touchscreen swipe {x} {y} {x} {y} 150")
            else: P.sh(f"input tap 48 {y}")
            return f"{t.group(1)} ({how} at {x},{y}; node {n[:160]})" if k < 3 else f"{t.group(1)} ({how})"
    return None

def restore(name):
    js("pets = pets.filter(p => p.id !== 'qa1'); store('luna_pets', pets); renderBook(); true")  # Sparkle is lost, as on a new tablet
    M.go_home_tile("book"); tap("$('bkLoad')", "Restore a backup")
    steps = []
    for k in range(10):
        time.sleep(2.5)
        focus = P.sh("dumpsys window | grep -m1 mCurrentFocus", ok=False).strip()
        if P.PKG in focus and js("pets.some(p => p.id === 'qa1')"): break
        xml = ui(); open(f"build/qa-shots/ui-{k}.xml", "w").write(xml); print(f"       picker {k}: {focus}", flush=True)
        if k >= 1 and name in xml:  # Android 11's picker ignores injected taps (run 52328705422): focus the file's row with the keyboard and press Enter
            ty = int(re.search(r'text="' + re.escape(name) + r'"[^>]*bounds="\[\d+,(\d+)\]', xml).group(1)); keys = []
            for _ in range(14):
                f = re.search(r'<node [^>]*focused="true"[^>]*bounds="\[\d+,(\d+)\]\[\d+,(\d+)\]"', ui())
                if f and int(f.group(1)) <= ty <= int(f.group(2)) and "item_root" in f.group(0): break
                key = "61" if not keys else "20"; P.sh(f"input keyevent {key}"); keys.append(key); time.sleep(0.4)
            else: steps.append(f"keyboard: never focused the file row ({keys})"); continue
            P.sh("input keyevent 66"); steps.append(f"keyboard: {len(keys)} keys to focus the file row, then Enter"); continue
        got = ui_tap(xml, re.escape(name), k) or ui_tap(xml, r"^(Files|Documents|Downloads|Download)$") or (ui_tap(xml, r"^(Just once|JUST ONCE)$"))
        if not got:
            P.sh("input tap 60 140"); got = "the ☰ menu"  # DocumentsUI's roots drawer, top left
        steps.append(got)
    if not until(lambda: js("pets.some(p => p.id === 'qa1')"), 8): shot("restore-FAIL"); raise AssertionError(f"Sparkle didn't come home; picker steps: {steps}")
    if not until(lambda: js("__lines.some(t => /Restored! 1 creature came home/.test(t))"), 6): raise AssertionError(f"no 'Restored!' line: {js('__lines.slice(-3)')}")
    print(f"       picker steps: {steps}", flush=True); shot("restored")

def main():
    P.device(); P.sh("cmd connectivity airplane-mode disable"); was = until(P.online, 60, 2)
    P.sh("cmd connectivity airplane-mode enable"); P.sh("svc wifi disable", ok=False); time.sleep(3)
    check(bool(was) and not P.online(), "airplane mode is on and cuts the network (it answered before)")
    P.adb("uninstall", P.PKG, ok=False); P.adb("install", P.APK, timeout=300); P.sh("logcat -G 16M", ok=False); P.sh("logcat -c")
    M.stream_log()
    D.open_page(); D.calibrate(); D.clear_cards()
    check(js(SEED), "seeded: one creature, a sticker scene with two stickers")
    name = None
    for f in (print_cards, print_scene, backup, restore):
        t = time.time(); print(f"       start {f.__name__} at {time.strftime('%H:%M:%S')}", flush=True)
        try:
            if f is restore:
                if not name: raise AssertionError("no backup to restore")
                f(name)
            else:
                r = f(); name = r or name
            check(True, f"{f.__name__.replace('_', ' ')}: works by touch ({time.time() - t:.0f} s)")
        except AssertionError as e: shot(f"{f.__name__}-FAIL"); check(False, f"{f.__name__}: {e}")
    bad = js("__lines.filter(t => /didn't work|didn't save|try again later|went wrong|not a Spellbook/i.test(t))")
    check(not bad, f"no failure line spoken {bad or ''}")
    check(js("__err.length") == 0, f"no errors {js('__err')}")
    urls = [e["params"]["request"]["url"] for e in D.page.events if e.get("method") == "Network.requestWillBeSent"]
    away = [u for u in urls if not u.startswith(("file:", "data:", "blob:"))]; check(not away, f"nothing tried to leave the tablet ({len(urls)} requests seen) {away[:3] or ''}")
    check(not P.online(), "the network is still cut at the end"); crashes = P.sh("logcat -d -b crash", ok=False); check(P.PKG not in crashes, "no crash in the log")
    print("\n" + ("Grown-ups QA: all good." if not P.fails else f"Grown-ups QA: {len(P.fails)} check(s) failed.")); sys.exit(1 if P.fails else 0)

if __name__ == "__main__": main()
