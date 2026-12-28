#!/usr/bin/env python3
"""Movie Magic by touch, in airplane mode, on the APK. Throwaway QA for row 6c3c15a6 (JP 12-26 17:09: "Movie Magic didn't work").
With no server the tablet makes its own magic movie. This plays every way in, by real touches through luna-offline's
tap helpers (tests/dragon_play.py): a deck card's "Make it move", a creature's 🎬, a painting's 🎬, Movie night to its end,
and again after a restart. A movie passes when its picture changes, it ends by itself, and "Watch it move" comes back.
The save is seeded (one creature, one painting, one cast card); everything after that is a tap. QA_LOCAL as in dragon_play."""
import os, subprocess, sys, time
sys.path.insert(0, os.path.join(os.getcwd(), "tests"))
import dragon_play as D
import plane_mode as P
from plane_mode import check, until

js, tap, shot = D.js, lambda what, name: D.tap(what, name, cards=True), D.shot
CARD = "Goldspan Dragon"
SEED = """(() => { pets = pets.filter(p => p.id !== 'qa1'); pets.push({ id: 'qa1', kind: 'unicorn', color: 'P', p: 1, t: 1, power: 'fly', name: 'Sparkle' }); store('luna_pets', pets);
  const c = document.createElement('canvas'); c.width = 320; c.height = 240; const x = c.getContext('2d'); x.fillStyle = '#fff'; x.fillRect(0, 0, 320, 240);
  x.strokeStyle = '#70C'; x.lineWidth = 16; x.beginPath(); x.arc(160, 120, 70, 0, 7); x.stroke(); x.fillStyle = '#E03'; x.fillRect(120, 90, 80, 60);
  drawings = drawings.filter(d => d.id !== 'qa1'); drawings.push({ id: 'qa1', img: c.toDataURL('image/jpeg', .8), at: Date.now() }); store('luna_drawings', drawings);
  cast[%s] = 1; store('luna_cast', cast); Object.keys(alive).forEach(k => delete alive[k]); store('luna_alive', alive); return true; })()""" % D.J(CARD)
FRAME = "(() => { const c = document.querySelector('%s canvas'); return c ? c.toDataURL('image/jpeg', .5) : null; })()"
hidden = lambda i: js(f"$('{i}').classList.contains('hidden')")

def moving(where, what):
    """The movie is on screen, its picture changes, and it is not the card's still image."""
    if not until(lambda: js(FRAME % where), 6): raise AssertionError(f"{what}: no movie appeared")
    a = js(FRAME % where); time.sleep(1.2); b = js(FRAME % where)
    if not b or a == b: raise AssertionError(f"{what}: the picture doesn't move")
    shot(f"movie-{what.split()[0]}")

def watch(what):
    """A viewer movie: it moves, ends by itself, and offers to play again (with no server, never "Make it move")."""
    moving("#vMedia", what)
    if not until(lambda: not hidden("vPlay"), 15): raise AssertionError(f"{what}: didn't end by itself in 15 s")
    if not hidden("vMake"): raise AssertionError(f"{what}: offers a server that isn't there")

def close_viewer():
    tap("$('vClose')", "Close"); until(lambda: hidden("viewer"), 3)
    if js("document.querySelectorAll('#vMedia canvas').length"): raise AssertionError("still playing after Close")

def go_home_tile(g):
    D.home(); tap(f"document.querySelector('[data-go={g}]')", f"the {g} tile")
    if not until(lambda: js("current") == g, 5): raise AssertionError(f"the {g} tile didn't open it")

def card():
    go_home_tile("book")
    i = js(f"CARDS.findIndex(c => c.name === {D.J(CARD)})")
    tap(f"$('cardBook').children[{i}]", "the card"); until(lambda: not hidden("viewer"), 3)
    if hidden("vMake"): raise AssertionError("no Make it move on a card with no movie yet")
    tap("$('vMake')", "Make it move"); watch("card")
    tap("$('vPlay')", "Watch it move"); moving("#vMedia", "card again"); close_viewer()
    if not js(f"!!alive[clipKeyFor(CARDS.find(c => c.name === {D.J(CARD)}))]"): raise AssertionError("not remembered")

def creature():
    go_home_tile("book")
    i = js("pets.slice().reverse().findIndex(p => p.id === 'qa1')")
    tap(f"$('petBook').children[{i}]", "the creature"); until(lambda: not hidden("petModal"), 3)
    tap("$('pmMovie')", "the creature's 🎬"); until(lambda: not hidden("viewer"), 3); watch("creature"); close_viewer()

def painting():
    go_home_tile("studio")
    tap("document.querySelector('[data-movie=qa1]')", "the painting's 🎬"); until(lambda: not hidden("viewer"), 3); watch("painting"); close_viewer()

def movie_night():
    go_home_tile("book")
    n = js("theaterList().length")
    if n < 3: raise AssertionError(f"Movie night has {n} movies, not the 3 she made")
    tap("$('theaterBtn')", "Movie night")
    moving("#thMedia", "movie-night")
    secs = n * (js("magicMs") / 1000 + 4) + 10
    if not until(lambda: "The end" in js("$('thName').textContent"), secs): raise AssertionError(f"didn't reach The end in {secs:.0f} s (at {js('theater.i')} of {n})")
    shot("movie-night-end"); tap("$('thStop')", "Stop"); until(lambda: hidden("theater"), 3)

def after_restart():
    go_home_tile("book")
    i = js(f"CARDS.findIndex(c => c.name === {D.J(CARD)})")
    if not js(f"!!$('cardBook').children[{i}].querySelector('.mv')"): raise AssertionError("the card lost its 🎬 mark")
    tap(f"$('cardBook').children[{i}]", "the card"); until(lambda: not hidden("viewer"), 3); watch("card after restart"); close_viewer()

BACK_WAIT = float(os.environ.get("QA_BACKWAIT") or 2)
SPY = """(() => { if (window.__spied) return true; window.__spied = true; window.__backs = []; const ob = window.__back;
  window.__back = () => { const was = current, r = ob(); __backs.push([Math.round(performance.now()), was, r]); return r; }; return true; })()"""
def logged_home():
    """dragon_play's home, with every Back press written down: when, from where, and what the page answered."""
    D.clear_cards(); js(SPY)
    for k in range(4):
        if js("current") == "home": break
        t = time.time(); print(f"       Back {k + 1} at {time.strftime('%H:%M:%S')} from {js('current')}", flush=True)
        P.sh("input keyevent 4")
        try:
            ok = until(lambda: js("current") == "home", BACK_WAIT)
            print(f"         after {time.time() - t:.1f} s: current={js('current')} backs={js('__backs')}", flush=True)
        except SystemExit:
            print(f"         the page went away {time.time() - t:.1f} s after Back {k + 1}; app pid: {P.sh(f'pidof {P.PKG}', ok=False, timeout=20)!r}", flush=True); raise
        if ok: break
    if js("current") != "home": D.note(f"{js('current')}: Back didn't go home"); js("go('home', true); true")
if not D.LOCAL and not os.environ.get("QA_NOBACK"): D.home = logged_home

if os.environ.get("QA_NOBACK"):  # go home by script, not the Back key; QA_NOBACK=speak goes home the way Back does (Rootha talks)
    def _home():
        D.clear_cards(); js("go('home'); true" if os.environ["QA_NOBACK"] == "speak" else "go('home', true); true")
    D.home = _home
STREAM = None
def stream_log():
    """The device's log, written as it happens, so it survives the device going quiet."""
    global STREAM
    os.makedirs("build/qa-shots", exist_ok=True)
    STREAM = subprocess.Popen([P.ADB, "logcat", "-v", "time", "-b", "main,system,crash,events"], stdout=open("build/qa-shots/logcat-stream.txt", "w"), stderr=subprocess.STDOUT)

def main():
    if not D.LOCAL:
        P.device(); P.sh("cmd connectivity airplane-mode disable"); was = until(P.online, 60, 2)
        P.sh("cmd connectivity airplane-mode enable"); P.sh("svc wifi disable", ok=False); time.sleep(3)
        check(bool(was) and not P.online(), "airplane mode is on and cuts the network (it answered before)")
        P.adb("uninstall", P.PKG, ok=False); P.adb("install", P.APK, timeout=300); P.sh("logcat -G 16M", ok=False); P.sh("logcat -c"); stream_log()
    D.open_page(); D.calibrate(); D.clear_cards()
    check(js(SEED), "seeded: one creature, one painting, one cast card, no movies yet")
    check(not js("canServerMovie()"), "no server for movies, so the tablet makes its own")
    for f in (card, creature, painting, movie_night):
        t = time.time(); print(f"       start {f.__name__} at {time.strftime('%H:%M:%S')}", flush=True)
        try: f(); check(True, f"{f.__name__.replace('_', ' ')}: plays by touch, moves, ends by itself ({time.time() - t:.0f} s)")
        except AssertionError as e: shot(f"{f.__name__}-FAIL"); check(False, f"{f.__name__}: {e}"); js("closeTheater(); $('vClose').click(); $('petModal').classList.add('hidden'); true")
    if not D.LOCAL:
        D.home(); P.sh(f"am force-stop {P.PKG}"); D.open_page()
        try: after_restart(); check(True, "after a restart the card still has its movie and plays it by touch")
        except AssertionError as e: shot("restart-FAIL"); check(False, f"after restart: {e}")
    bad = js("__lines.filter(t => /didn't work|try again later/i.test(t))")
    check(not bad, f"no failure line spoken {bad or ''}")
    check(js("__err.length") == 0, f"no errors {js('__err')}")
    urls = [e["params"]["request"]["url"] for e in D.page.events if e.get("method") == "Network.requestWillBeSent"]
    away = [u for u in urls if not u.startswith(("file:", "data:", "blob:"))]; check(not away, f"nothing tried to leave the tablet ({len(urls)} requests seen) {away[:3] or ''}")
    if not D.LOCAL:
        check(not P.online(), "the network is still cut at the end"); crashes = P.sh("logcat -d -b crash", ok=False); check(P.PKG not in crashes, "no crash in the log")
    print("       said: " + " | ".join(js("__lines.slice(-6)")))
    print(f"       taps: {D.taps['android']} by Android, {D.taps['devtools']} through DevTools")
    print("\n" + ("Movie QA: all good." if not P.fails else f"Movie QA: {len(P.fails)} check(s) failed.")); sys.exit(1 if P.fails else 0)

if __name__ == "__main__": main()
