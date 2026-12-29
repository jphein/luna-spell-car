#!/usr/bin/env python3
"""The tablet's own magic, by touch, in airplane mode, on the APK. Throwaway QA for row 6c3c15a6 ("make all functions work").
Story Time from the pack, the magic picture in Make a Creature, a painting made magic in Art Studio, and a whole Sky Trip
(six clouds and the landing). Same tap rules as tests/dragon_play.py; seeded like tests/movie_play.py. QA_LOCAL as there."""
import os, sys, time
sys.path.insert(0, os.path.join(os.getcwd(), "tests"))
import dragon_play as D
import movie_play as M
import plane_mode as P
from plane_mode import check, until

js, tap, shot, hidden = D.js, M.tap, D.shot, M.hidden

def story():
    M.go_home_tile("story")
    tap("[...document.querySelectorAll('#storyWhere .pick')].find(b => /Airplane/.test(b.textContent))", "Airplane")
    titles = []
    for n in range(2):
        tap("$('storyGo')" if n == 0 else "$('storyNew')", "Tell a story" if n == 0 else "a new story")
        if n == 1: tap("$('storyGo')", "Tell a story")
        if not until(lambda: js("document.querySelectorAll('#storyText .s').length > 5"), 8): raise AssertionError("no story appeared")
        title, body = js("$('storyTitle').textContent"), js("$('storyText').textContent")
        if "Luna" not in body or "airplane" not in body: raise AssertionError(f"not her story: {body[:120]}")
        titles.append(title); shot(f"story-{n + 1}")
        if not until(lambda: js("reading && !!document.querySelector('#storyText .s.reading')"), 20): raise AssertionError("the story isn't read aloud (no sentence lit up in 20 s)")
    if titles[0] == titles[1]: raise AssertionError(f"the same story twice: {titles}")
    js("stopStory(); true")

def picture():
    M.go_home_tile("maker")
    for sel, name in (("#wordRow [data-w=rainbow]", "the word rainbow"), ("#sceneRow [data-bg=space]", "the space scene")):
        tap(f"document.querySelector('{sel}')", name)
    seen = set()
    for n in range(2):
        tap("$('artAI')", "Magic picture")
        if not until(lambda: js("draft.artBy === 'ai' && !aiBusy && isImgData(draft.art)"), 15): raise AssertionError("no magic picture")
        seen.add(js("draft.art.length + ':' + draft.art.slice(-40)")); shot(f"picture-{n + 1}")
    if len(seen) < 2: raise AssertionError("the same picture twice")

def painting_magic():
    M.go_home_tile("studio"); n = js("drawings.length")
    tap("document.querySelector('[data-magic=qa1]')", "the painting's 🌟")
    if not until(lambda: js(f"drawings.length === {n + 1} && drawings[drawings.length - 1].magic === 'qa1'"), 20): raise AssertionError("no magic painting")
    D.clear_cards(); shot("painting-magic")

def sky_trip():
    js("sky.f = {}; sky.n = 0; sky.m = 0; trip.q = null; trip.i = 0; saveSky(); true")
    M.go_home_tile("trip"); D.clear_cards()  # the boarding pass
    for cloud in range(6):
        if not until(lambda: js(f"current === 'trip' && trip.i === {cloud} && !trip.done && !!trip.q"), 8): raise AssertionError(f"cloud {cloud + 1} never came: i={js('trip.i')} done={js('trip.done')}")
        D.clear_cards()  # a prize card (a new sky friend milestone) can open between clouds
        if not hidden("tpReady"): tap("$('tpReady')", "Ready"); until(lambda: js("$('tpAns').children.length > 0"), 4)
        r = js("trip.q.right"); tap(f"$('tpAns').children[{r}]", f"the right answer at cloud {cloud + 1}")
        if not until(lambda: js(f"trip.i === {cloud + 1} && trip.done"), 4): raise AssertionError(f"cloud {cloud + 1}: the right answer didn't count")
        time.sleep(0.7)  # a child's pace; two touches 0.1 s apart read as a double tap
        tap("$('tpNext')", "Fly on" if cloud < 5 else "Land the plane")
    if not until(lambda: js("sky.n") == 1, 6): raise AssertionError(f"didn't land: trip.i={js('trip.i')} done={js('trip.done')} next={js('$(`tpNext`).textContent')!r} hidden={hidden('tpNext')}")
    if until(lambda: not hidden("celebrate"), 6): shot("sky-landing")
    D.clear_cards()
    if not any("landing" in t for t in D.cards_seen): raise AssertionError(f"no landing party card; cards seen: {D.cards_seen}")
    got = js("Object.keys(sky.f).length")
    if got != 6 or js("sky.n") != 1: raise AssertionError(f"{got} sky friends and {js('sky.n')} landings, not 6 and 1")

def main():
    if not D.LOCAL:
        P.device(); P.sh("cmd connectivity airplane-mode disable"); was = until(P.online, 60, 2)
        P.sh("cmd connectivity airplane-mode enable"); P.sh("svc wifi disable", ok=False); time.sleep(3)
        check(bool(was) and not P.online(), "airplane mode is on and cuts the network (it answered before)")
        P.adb("uninstall", P.PKG, ok=False); P.adb("install", P.APK, timeout=300); P.sh("logcat -G 16M", ok=False); P.sh("logcat -c")
    D.open_page(); D.calibrate(); D.clear_cards()
    check(js(M.SEED), "seeded: one creature, one painting")
    if os.environ.get("QA_SILENT"): check(js("voiceOn = false; quietCar = true; stopSpeech(); true"), "silent control: voice off, quiet car on (no audio at all)")
    for f in (story, picture, painting_magic, sky_trip):
        t = time.time(); print(f"       start {f.__name__} at {time.strftime('%H:%M:%S')}", flush=True)
        try: f(); check(True, f"{f.__name__.replace('_', ' ')}: works by touch ({time.time() - t:.0f} s)")
        except AssertionError as e: shot(f"{f.__name__}-FAIL"); check(False, f"{f.__name__}: {e}")
    bad = js("__lines.filter(t => /didn't work|try again later|went wrong/i.test(t))")
    check(not bad, f"no failure line spoken {bad or ''}")
    check(js("__err.length") == 0, f"no errors {js('__err')}")
    urls = [e["params"]["request"]["url"] for e in D.page.events if e.get("method") == "Network.requestWillBeSent"]
    away = [u for u in urls if not u.startswith(("file:", "data:", "blob:"))]; check(not away, f"nothing tried to leave the tablet ({len(urls)} requests seen) {away[:3] or ''}")
    if not D.LOCAL:
        check(not P.online(), "the network is still cut at the end"); crashes = P.sh("logcat -d -b crash", ok=False); check(P.PKG not in crashes, "no crash in the log")
    print(f"       taps: {D.taps['android']} by Android, {D.taps['devtools']} through DevTools; cards: {D.cards_seen}")
    print("\n" + ("Function QA: all good." if not P.fails else f"Function QA: {len(P.fails)} check(s) failed.")); sys.exit(1 if P.fails else 0)

if __name__ == "__main__": main()
