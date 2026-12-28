#!/usr/bin/env python3
"""Plays every dragon level with real touches, in airplane mode, on the APK at the tested head. Throwaway QA for #65.
Games are opened from the home tiles. On a device every tap is Android's own `input tap`, aimed ahead of a moving bubble by the measured delay.
Every tap must hit its target on screen, uncovered. QA_LOCAL=<index.html> runs it in desktop Chromium, to test this script."""
import base64, json, os, re, subprocess, sys, time
sys.path.insert(0, os.path.join(os.getcwd(), "tests"))
import plane_mode as P
from plane_mode import check, until
LOCAL, SHOTS = os.environ.get("QA_LOCAL"), "build/qa-shots"; os.makedirs(SHOTS, exist_ok=True)
J, GAMES = json.dumps, "party window count battle memory words fog echo bubbles pop catch says".split()
notes, taps = [], {"android": 0, "devtools": 0}; ox = oy = lag = 0; dpr = 1; page = None
def note(m):
    if m not in notes: notes.append(m); print("  NOTE " + m, flush=True)
def js(c): return page.js(c)

def touch(x, y):
    if not LOCAL and dpr is not None: return press(x, y)
    if LOCAL: time.sleep(float(os.environ.get("QA_FAKELAG", 0)))
    page.call("Input.dispatchTouchEvent", type="touchStart", touchPoints=[{"x": x, "y": y}])
    page.call("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[]); taps["devtools"] += 1
def press(x, y):
    if LOCAL or dpr is None: return touch(x, y)
    P.sh(f"input tap {round((x + ox) * dpr)} {round((y + oy) * dpr)}"); taps["android"] += 1
WHERE = """(() => { const e = %s; if (!e) return null; const see = () => { const b = e.getBoundingClientRect(); return b.top >= 0 && b.bottom <= innerHeight + 1 && b.left >= -1 && b.right <= innerWidth + 1; };
  const first = see(); if (!first) e.scrollIntoView({ block: 'center' }); const b = e.getBoundingClientRect(), x = b.left + b.width / 2, y = b.top + b.height / 2, h = document.elementFromPoint(x, y);
  return { x, y, w: Math.round(b.width), h: Math.round(b.height), first, on: x > 0 && y > 0 && x < innerWidth && y < innerHeight, hit: !!h && e.contains(h), over: h ? (h.id || h.className || h.tagName) + '' : 'nothing' }; })()"""
def tap(what, name, cards=True):
    """One tap where a finger would land. Raises if the target is off the screen or covered."""
    for n in range(3):
        if cards: clear_cards()
        r = js(WHERE % what)
        if r and not r["first"]: time.sleep(0.5); r = js(WHERE % what)
        if r and r["on"] and r["hit"]: break
        time.sleep(0.7)
    if not r: raise AssertionError(f"{name}: not there")
    if not (r["on"] and r["hit"]): raise AssertionError(f"{name}: {'covered by ' + r['over'] if r['on'] else 'off the screen'} ({r['w']}x{r['h']} at {r['x']:.0f},{r['y']:.0f})")
    if min(r["w"], r["h"]) < 52: note(f"{js('current')}: {name.split(' #')[0]} is {r['w']}x{r['h']}, under 52")
    sure_press(r["x"], r["y"], name); time.sleep(0.12)
cards_seen, cards_bad = [], []
def clear_cards():
    """Closes prize cards with their own button, like she would."""
    for _ in range(8):
        if js("$('celebrate').classList.contains('hidden')"):
            if not SETTLE or js("celebQueue.length") == 0 or not until(lambda: js("!$('celebrate').classList.contains('hidden')"), 1.5, 0.05): return
        time.sleep(0.5); title = js("$('celebrate').querySelector('h2').textContent"); r = js(WHERE % "$('celOk')")
        if title not in cards_seen: cards_seen.append(title); shot(f"card-{len(cards_seen)}")
        if r["on"] and r["hit"]: sure_press(r["x"], r["y"], "Yay on " + title)
        else:
            cards_bad.append(f"{js('current')}: '{title}' button at {r['x']:.0f},{r['y']:.0f}"); js("$('celOk').click()")  # noted as a failure below; go on with the rest
        until(lambda: js("$('celebrate').classList.contains('hidden')"), 4)
    raise AssertionError("the prize card doesn't close")
def shot(name):
    if LOCAL: data = base64.b64decode(page.call("Page.captureScreenshot", format="png")["data"])
    else: data = subprocess.run([P.ADB, "exec-out", "screencap", "-p"], capture_output=True, timeout=60).stdout
    open(f"{SHOTS}/{name}.png", "wb").write(data)
def wins(g): return js(f"((stats.dwins || {{}})[{J(g)}] || 0)")
def won(g, n, secs=8): return until(lambda: wins(g) >= n, secs)

def party():
    ids = js("(h => { for (let a = 0; a < h.length; a++) for (let b = a + 1; b < h.length; b++) for (let c = b + 1; c < h.length; c++) if (total(h[a]) + total(h[b]) + total(h[c]) === party.need) return [a, b, c]; })(party.hand)")
    for i in ids: tap(f"$('ptHand').children[{i}]", f"friend #{i}")
def window():
    u, r = js("(c => [c.u + c.g, c.r])(wishCard())")
    for k, b in enumerate(["addBlue"] * u + ["addRed"] * r):
        had = js("wish.U + wish.R"); js("__tl.length = 0; true"); tap(f"$('{b}')", f"mana {k}"); time.sleep(0.15)
        if js("wish.U + wish.R") != had + 1: print(f"  NOTE mana {k} didn't count, had {had}: {js('JSON.stringify(__tl)')}", flush=True)
    tap("document.querySelector('#wishBox .mini.ready')", "a card to cast")
def count():
    have, t = js("[cHave, total(cCur)]")
    for i in range(have): tap(f"$('cCost').children[{i}]", f"circle #{i}")
    seen = js("$('cCost').querySelectorAll('.counted').length")
    if seen != have - t: raise AssertionError(f"counted {seen}, {have} - {t} should be left")
    tap(f"[...$('cAns').children].find(b => +b.textContent === {seen})", "the answer")
def battle(): tap("$('bHelp').children[bHelpers.findIndex(h => bAtk.p + h.p >= bDef.t)]", "the helper")
def memory():
    while not js("mem.every(m => m.done)"):
        until(lambda: not js("memLock"), 5)
        a, b = js("(i => [i, mem.findIndex((m, j) => j !== i && !m.done && total(m.c) + total(mem[i].c) === 7)])(mem.findIndex(m => !m.done))")
        n = js("mem.filter(m => m.done).length"); tap(f"$('memGrid').children[{a}]", f"card #{a}"); tap(f"$('memGrid').children[{b}]", f"card #{b}")
        if not until(lambda: js("mem.filter(m => m.done).length") == n + 2, 6): raise AssertionError("a pair that makes seven didn't match")
def words():
    for i in range(js("wd.word.length")): tap("[...$('wTiles').children].find(b => !b.disabled && b.dataset.c === wd.word[wd.pos])", f"letter #{i}")
def fog(): tap("[...$('fogOpts').children].find(b => b.dataset.name === fog.card.name)", "the picture")
def echo():
    if not js("echo.on"): tap("$('echoGo')", "start")
    if not until(lambda: js("echo.on && !echo.busy"), 40): raise AssertionError("the colors never finished")
    for i, k in enumerate(js("echoWant()")): tap(f"document.querySelector('[data-pad={k}]')", f"pad #{i}")
BUBLOG = """(() => { if (window.__bub) return true; window.__bub = []; window.__aim = null;
  $('bubField').addEventListener('pointerdown', e => { if (!bb.on) return; const b = e.target.closest('.bub'), n = bb.slots.find(s => !s.full), full = bb.slots.filter(s => s.full).length, a = window.__aim; window.__aim = null;
    const popped = !!b && b.classList.contains('popped'), kind = !b ? 'empty' : popped ? 'already popped' : n && (n.k === 'N' || b.classList.contains(n.k)) ? 'right' : 'wrong color';
    const row = { kind, wait: a ? Math.round(performance.now() - a) : null, took: null }; __bub.push(row);
    const slots = bb.slots; setTimeout(() => { row.took = slots.filter(s => s.full).length === full + 1; }, 0); }, true); return true; })()"""
def bubbles():
    """Says where every tap landed. A tap on a right bubble that doesn't fill a circle is the app's fault; a miss is this script's aim."""
    global lag
    js(BUBLOG); n0 = js("__bub.length"); t0 = time.time(); end = t0 + (120 if OLD_AIM else 300)
    while js("bb.on") and time.time() < end:
        r = js("""(() => { const n = bb.slots.find(s => !s.full); if (!n) return null; for (const b of $('bubField').children){ if (b.classList.contains('popped') || !(n.k === 'N' || b.classList.contains(n.k))) continue;
          const c = b.getBoundingClientRect(), x = c.left + c.width / 2, y = c.top + c.height / 2, h = document.elementFromPoint(x, y); if (!(h && b.contains(h))) continue; const t = performance.now();
          return new Promise(ok => setTimeout(() => { const e = b.getBoundingClientRect(), f = $('bubField').getBoundingClientRect(), now = performance.now(), to = e.top + e.height / 2 + (e.top - c.top) / (%s) * %d; if (!(to > f.top + 20)) return ok(null); window.__aim = now; ok([x, to]); }, 80)); } return null; })()""" % ("80" if OLD_AIM else "now - t", lag * 1000))
        if r:
            touch(*r)
            if not OLD_AIM:  # aim the next one by how long the last ones really took
                w = [x for x in js("__bub.slice(-5).map(r => r.wait)") if x]
                if w: lag = sorted(w)[len(w) // 2] / 1000
        time.sleep(0.15)
    time.sleep(0.2); rows = js(f"__bub.slice({n0})"); k = {}
    for q in rows: k[q["kind"]] = k.get(q["kind"], 0) + 1
    w = sorted(q["wait"] for q in rows if q["wait"]); dead = [q for q in rows if q["kind"] == "right" and not q["took"]]
    print(f"       bubble taps in {time.time() - t0:.0f} s: {k}; right ones that filled a circle: {sum(1 for q in rows if q['kind'] == 'right' and q['took'])}; real delay {w[0] if w else 0}/{w[len(w) // 2] if w else 0}/{w[-1] if w else 0} ms, aimed for {lag * 1000:.0f}", flush=True)
    if dead: raise AssertionError(f"THE APP ignored {len(dead)} taps on a right bubble")
def pop():
    tap("$('popGo')", "start"); until(lambda: js("pop.on"), 5); mid = 0
    while js("pop.on"):
        r = js("""(() => { for (const i in pop.up){ const h = $('popGrid').children[i]; if (pop.up[i].color === pop.call || h.classList.contains('got')) continue; const c = h.getBoundingClientRect(), x = c.left + c.width / 2, y = c.top + c.height / 2, e = document.elementFromPoint(x, y);
          return e && h.contains(e) ? [x, y] : ['covered or off the screen', i, Math.round(c.width), Math.round(c.height)]; } return null; })()""")
        if r and len(r) == 4: raise AssertionError(f"a faerie pool: {r}")
        if r: touch(*r)
        if not mid and js("pop.score") > 2: mid = 1; shot("pop-playing")
        time.sleep(0.1)
    s = js("pop.score"); print(f"       faeries caught: {s}")
    if s < 5: raise AssertionError(f"only {s} faeries could be caught in 30 seconds")
def catch():
    tap("$('catchGo')", "start"); until(lambda: js("tc.on"), 5); end = time.time() + 240; mid = 0
    while js("tc.on") and time.time() < end:
        r = js("""(() => { const f = $('catchField').getBoundingClientRect(), reach = $('catchBasket').offsetWidth * 0.6 / f.width, room = tc.need - tc.sum, near = tc.items.filter(i => i.y > 0.6 && i.y < 0.98), bad = near.filter(i => i.pts > room);
          const good = near.filter(i => i.pts <= room && i.y > 0.68 && !near.some(o => o !== i && Math.abs(o.x - i.x) < reach * 1.1)).sort((a, b) => b.y - a.y)[0];
          let x = good ? good.x : 0, best = -1; if (!good) for (let t = 0.08; t <= 0.92; t += 0.04){ const d = Math.min(1, ...near.map(i => Math.abs(i.x - t))); if (d > best){ best = d; x = t; } }
          return [f.left + x * f.width, f.top + f.height * 0.88]; })()""")
        touch(*r)
        if not mid and js("tc.sum") > js("tc.start"): mid = 1; shot("catch-playing")
        time.sleep(0.05)
    if js("tc.on"): raise AssertionError("the chests weren't full after 4 minutes")
def says():
    tap("$('saysPlay')", "start"); n = wins("says")
    if not until(lambda: "➡️" in js("$('saysCmd').textContent"), 60): raise AssertionError("no moves")
    shot("says-playing")
    if not won("says", n + 1, 600): raise AssertionError("no star in ten minutes")
    tap("$('saysPlay')", "stop")
NEXT = {"party": "ptNext", "count": "cNext", "battle": "bNext", "words": "wNext", "fog": "fogNext", "memory": "memAgain", "bubbles": "bbNext"}
WANT = {"pop": 1, "catch": 3, "says": 1}

SETUP = """window.__err = window.__err || []; addEventListener('error', e => __err.push(e.message)); addEventListener('unhandledrejection', e => __err.push(String(e.reason && e.reason.message || e.reason)));
  window.__lines = []; { const s = say; say = (t, f) => { __lines.push(String(t)); s(t, f); }; } window.__downs = 0; window.__tl = []; ['pointerdown','pointerup','pointercancel','click'].forEach(k => addEventListener(k, e => { __tl.push([k, Math.round(performance.now()), e.target.closest('#celebrate') ? 'CARD ' + $('celTitle').textContent : (e.target.closest('button') || e.target).id || e.target.tagName]); }, true)); new MutationObserver(() => __tl.push([$('celebrate').classList.contains('hidden') ? 'card-closed' : 'card-opened', Math.round(performance.now()), $('celTitle').textContent])).observe($('celebrate'), { attributes: true, attributeFilter: ['class'] }); addEventListener('pointerdown', e => { window.__down = [e.clientX, e.clientY]; window.__downs++; const c = e.target.closest && e.target.closest('#celebrate'); window.__on = c ? 'PRIZE CARD ' + $('celTitle').textContent : (e.target.closest('button') || e.target).id || e.target.className || e.target.tagName; }, true); true"""
def up(): return P.sh("cat /proc/uptime").split()[0]
def sure_press(x, y, name):
    """Press, then make sure the page felt it. A lost tap is reported, never repeated."""
    if LOCAL or dpr is None: return press(x, y)
    n = js("__downs"); t = time.time(); press(x, y)
    if until(lambda: js("__downs") > n, 3, 0.05):
        on = js("String(window.__on)")
        if on.startswith('PRIZE') and not name.startswith('Yay'): caught.append(name); print(f"  NOTE the tap for '{name}' was caught by: {on}", flush=True)
        if time.time() - t > 1: note(f"slow tap: {name} took {time.time() - t:.1f} s to reach the page (uptime {up()})")
    else: lost.append(name); shot(f"LOST-{len(lost)}"); note(f"LOST tap: {name} at {x:.0f},{y:.0f}, uptime {up()}, focus: {P.sh('dumpsys window | grep mCurrentFocus', ok=False).strip()}")
lost, caught = [], []
SETTLE = os.environ.get('QA_SETTLE') == '1'
OLD_AIM = os.environ.get('QA_AIM') == 'old'
def freezes():
    ev = P.sh("logcat -d -b events,system -v threadtime", ok=False); return [l for l in ev.splitlines() if "am_anr" in l or "ANR in" in l]
def evidence():
    for b in ("main,system,crash", "events"): open(f"{SHOTS}/log-{b.split(',')[0]}.txt", "w").write(P.sh(f"logcat -d -b {b} -v threadtime", ok=False))
    if os.environ.get("QA_ROOT") != "1": return
    P.adb("root", ok=False); time.sleep(3); P.adb("wait-for-device", ok=False); P.adb("pull", "/data/anr", SHOTS + "/anr", ok=False)
def calibrate():
    """Where the page sits on the glass: tap once with Android, see where the page felt it."""
    global ox, oy, dpr, lag
    if LOCAL: return
    dpr = js("devicePixelRatio"); w, h = map(int, re.findall(r"(\d+)x(\d+)", P.sh("wm size"))[-1])
    js("window.__down = null; document.body.insertAdjacentHTML('beforeend', '<div id=qaCover style=\"position:fixed;top:0;left:0;width:100vw;height:100vh;z-index:99999\"></div>'); true")
    P.sh(f"input tap {w // 2} {h // 2}"); d = until(lambda: js("window.__down"), 10); js("document.getElementById('qaCover').remove(); true")
    if not d: dpr = None; note("Android's own taps never reached the page; DevTools touches used instead"); return
    ox, oy = w // 2 / dpr - d[0], h // 2 / dpr - d[1]
    t = time.time(); [P.sh("input tap 1 1") for _ in range(4)]; lag = (time.time() - t) / 4 * 0.85; print(f"       a tap lands after about {lag * 1000:.0f} ms")
    print(f"       screen {w}x{h}, page {js('innerWidth')}x{js('innerHeight')} at {dpr}x, offset {ox:.1f},{oy:.1f}")
def stuck():
    print("  FAIL STUCK: Android didn't report the app open in 45 s", flush=True); shot("STUCK"); pid = P.sh(f"pidof {P.PKG}", ok=False)
    print(f"       pid {pid or 'none'}; {P.sh('dumpsys window | grep -E mCurrentFocus', ok=False)}")
    for n, c in {"activity": "dumpsys activity activities", "log-main": "logcat -d -b main,system,crash -v threadtime", "log-events": "logcat -d -b events -v threadtime", "top": "top -b -n 1 -m 15", "stacks": f"su 0 debuggerd -b {pid}", "stacks-java": f"su 0 debuggerd -j {pid}"}.items():
        try: open(f"{SHOTS}/STUCK-{n}.txt", "w").write(P.sh(c, ok=False, timeout=40))
        except subprocess.TimeoutExpired: print(f"       {n}: no answer in 40 s")
    time.sleep(5); shot("STUCK-later"); sys.exit(7)
def open_page():
    global page
    if LOCAL: page = P.Page()
    else:
        try: t = time.time(); out = P.sh(f"am start -W -n {P.PKG}/.MainActivity", timeout=45); print(f"       opened in {time.time() - t:.1f} s {' '.join(re.findall(r'(?:LaunchState|TotalTime): .+', out))}")
        except subprocess.TimeoutExpired: stuck()
        page = P.Page()
    print("       " + js("navigator.userAgent")); js(SETUP); time.sleep(3)
def home():
    clear_cards()
    if not LOCAL and js("current") != "home": 
        for _ in range(4):  # Back closes a prize card first, then goes home
            P.sh("input keyevent 4")
            if until(lambda: js("current") == "home", 2): break
    if js("current") != "home":
        if not LOCAL: note(f"{js('current')}: Back didn't go home")
        js("go('home', true); true")

def play(g):
    home(); tap(f"document.querySelector('.game-btn[data-go={g}]')", "the home tile")
    if not until(lambda: js("current") == g, 5): raise AssertionError("the tile didn't open it")
    clear_cards(); js("__lines.length = 0; true")
    for _ in range(3):
        if js(f"dragonOn({J(g)})"): break
        tap("$('rocketBtn')", "the dragon button")
    if not until(lambda: js(f"dragonOn({J(g)}) && __lines.some(t => t.startsWith('Dragon'))"), 5): raise AssertionError(f"the dragon level didn't start and talk: {js('__lines.slice(-2)')}")
    time.sleep(1); shot(f"{g}-open"); wide = js("document.documentElement.scrollWidth - innerWidth")
    if wide > 1: note(f"{g}: {wide} px too wide")
    n0 = wins(g)
    if g in WANT:
        globals()[g]()
        if not won(g, n0 + WANT[g]): raise AssertionError(f"finished, but {wins(g) - n0} dragon wins instead of {WANT[g]}")
    else:
        for r in (1, 2):
            globals()[g]()
            if not won(g, n0 + r): raise AssertionError(f"solved round {r}, but {wins(g) - n0} dragon wins")
            time.sleep(0.6)
            if r == 1:
                clear_cards(); shot(f"{g}-won")
                if g in NEXT: tap(f"$('{NEXT[g]}')", "next")
    time.sleep(1.2); clear_cards(); return wins(g) - n0

def main():
    if not LOCAL:
        P.device(); P.sh("cmd connectivity airplane-mode disable"); was = until(P.online, 60, 2)
        P.sh("cmd connectivity airplane-mode enable"); P.sh("svc wifi disable", ok=False); time.sleep(3)
        check(bool(was) and not P.online(), "airplane mode is on and cuts the network (it answered before)")
        P.sh(f"am force-stop {P.PKG}", ok=False); time.sleep(2); P.adb("uninstall", P.PKG, ok=False); time.sleep(3)  # else Android's clean-up of the old copy kills the new one
        P.adb("install", P.APK, timeout=300); P.sh("logcat -G 16M", ok=False); P.sh("logcat -c")
    open_page(); calibrate(); clear_cards()
    have = js("Object.keys(DRAGON)"); check(sorted(have) == sorted(GAMES) or os.environ.get("QA_LEVELS") == str(len(have)), f"{len(have)} dragon levels in this build")
    js("""stats.rocket = Object.fromEntries(Object.keys(ROCKET).map(g => [g, 3])); stats.gxp = Object.assign(stats.gxp || {}, { party: 10, words: 10 }); store('luna_stats', stats); true""")  # already earned
    done, only = {}, os.environ.get("QA_ONLY", "").split()
    for g in only or GAMES:
        t = time.time()
        try: done[g] = play(g); check(True, f"{g}: {done[g]} dragon win{'s' if done[g] > 1 else ''} by touch, {time.time() - t:.0f} s")
        except TimeoutError: shot(f"{g}-FROZEN"); check(False, f"{g}: the page stopped answering for 90 s"); print('Dragon QA: stopped.'); sys.exit(1)
        except AssertionError as e: shot(f"{g}-FAIL"); check(False, f"{g}: {e}")
        js("['celebrate','viewer','petModal','paint'].forEach(i => $(i).classList.add('hidden')); celebQueue.length = 0; true") if g not in done else None
    check(not cards_bad, f"all {len(cards_seen)} kinds of prize card can be closed with their own button" + (f": NOT {len(cards_bad)}: {cards_bad[:4]}" if cards_bad else ""))
    check(js("__err.length") == 0, f"no errors {js('__err')}")
    urls = [e["params"]["request"]["url"] for e in page.events if e.get("method") == "Network.requestWillBeSent"]
    away = [u for u in urls if not u.startswith(("file:", "data:", "blob:"))]; check(not away, f"nothing tried to leave the tablet ({len(urls)} requests seen) {away[:3] or ''}")
    if not LOCAL:
        total = js("dragonWins()"); home(); shot("home-end"); time.sleep(2); P.sh(f"am force-stop {P.PKG}"); open_page()
        check(js("dragonWins()") == total and total > 0, f"all {total} dragon wins are still there after a restart")
        check(not P.online(), "the network is still cut at the end"); crashes = P.sh("logcat -d -b crash", ok=False); check(P.PKG not in crashes, "no crash in the log")
        fr = freezes(); check(not fr, f"Android never called the app frozen {fr[:4] or chr(32)}"); check(not lost, f"every tap reached the page {lost or chr(32)}"); evidence()
        print(f"       taps caught by a prize card: {len(caught)}")
    print(f"       taps: {taps['android']} by Android, {taps['devtools']} through DevTools; cards: {cards_seen}")
    print("\n" + ("Dragon QA: all good." if not P.fails else f"Dragon QA: {len(P.fails)} check(s) failed.")); sys.exit(1 if P.fails else 0)

if LOCAL:
    P.sh = lambda *a, **k: "1"; P.adb = lambda *a, **k: ""
if __name__ == "__main__": main()
