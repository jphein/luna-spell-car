#!/usr/bin/env python3
"""Magic School, the diploma, the Star Shop and the Star Map, by touch, in airplane mode, on the APK.
Throwaway QA for row 6c3c15a6 ("make all functions work"). Every lesson is played page by page the way she would
(info, quiz, find-the-part, pay the mana, put the turn in order), one lesson with eyes closed (blue half / red half),
then the diploma and its Print button, which must leave a real PDF in Downloads. Same tap rules as tests/dragon_play.py."""
import os, sys, time
sys.path.insert(0, os.path.join(os.getcwd(), "tests"))
import dragon_play as D
import movie_play as M
import plane_mode as P
from plane_mode import check, until

js, tap, shot, hidden, J = D.js, D.tap, D.shot, M.hidden, D.J
D.SETTLE = True  # wait for queued prize cards before each tap, as she would see them
PDF = "Lunas_Magic_School_Diploma.pdf"
SEED = """(() => { stats.lessons = {}; store('luna_stats', stats); listenMode = false;
  stars = 30; store('luna_stars', stars); ['brush:gold', 'theme:candy'].forEach(k => delete owned[k]); store('luna_owned', owned);
  return true; })()"""

def turn_page(name):
    i, lid = js("lsn.i"), js("lsn.l.id")
    tap("$('lNext')", name)
    if not until(lambda: js(f"current === 'school' || lsn.l.id !== {J(lid)} || lsn.i !== {i}"), 5): raise AssertionError(f"{lid} page {i + 1}: {name} didn't turn the page")

def play_page():
    pg = js("(() => { const p = lsn.l.pages[lsn.i]; return { t: p.t, n: lsn.i + 1, id: lsn.l.id, spots: p.spots ? p.spots.map(s => s.k) : null, items: p.items ? p.items.length : 0 }; })()")
    where = f"{pg['id']} page {pg['n']} ({pg['t']})"
    if pg["t"] == "quiz":
        tap("document.querySelector('#lOpts [data-ok]')", f"the right answer on {where}")
    elif pg["t"] == "hot":
        for k in pg["spots"]: tap(f"document.querySelector('#lHot [data-spot={J(k)}]')", f"the {k} on {where}")
    elif pg["t"] == "pay":
        for _ in range(8):
            if js("!!$('lNext')"): break
            tap("document.querySelector('#lLands .land:not(.tapped)')", f"a land on {where}")
    elif pg["t"] == "order":
        for r in range(pg["items"]): tap(f"document.querySelector('#lOrd [data-rank=\"{r}\"]')", f"step {r + 1} on {where}")
    if not until(lambda: js("!!$('lNext')"), 3): raise AssertionError(f"{where}: no Next button after the right taps")
    turn_page(f"Next on {where}")

def lesson(lid):
    opened = lambda: until(lambda: js(f"current === 'lesson' && lsn.l.id === {J(lid)}"), 4)
    tap(f"document.querySelector('#lessonList [data-lesson={J(lid)}]')", f"the {lid} lesson")
    if not opened():  # a queued prize card can open just as the tile is tapped: she closes it and taps again
        if js("!$('celebrate').classList.contains('hidden')"): D.note(f"school: a prize card opened over the {lid} tap; tapped again")
        tap(f"document.querySelector('#lessonList [data-lesson={J(lid)}]')", f"the {lid} lesson again")
        if not opened(): raise AssertionError(f"the {lid} tile didn't open the lesson")
    for _ in range(40):
        if js("current") == "school": break
        play_page()
    if not js(f"!!stats.lessons[{J(lid)}]"): raise AssertionError(f"{lid} finished but isn't marked done")
    D.clear_cards()

def school():
    M.go_home_tile("school")
    ids = js("LESSONS.map(l => l.id)"); core = js("CORE.map(l => l.id)")
    if not hidden("diplomaBtn"): raise AssertionError("the diploma shows before any lesson is done")
    for lid in core:
        if not js(f"!!document.querySelector('#lessonList [data-lesson={J(lid)}].upnext')"): raise AssertionError(f"{lid} isn't the glowing one when its turn comes")
        lesson(lid)
    for lid in ids:
        if lid not in core: lesson(lid)
    shot("school-all-done")
    if hidden("diplomaBtn"): raise AssertionError("all twelve done and no diploma button")
    got = js("Object.keys(stats.lessons).length")
    if got != len(ids): raise AssertionError(f"{got} of {len(ids)} lessons marked done")
    print(f"       {len(ids)} lessons by touch ({len(core)} core)", flush=True)

def eyes_closed():
    M.go_home_tile("school")
    lid = js("LESSONS.map(l => [l.id, l.pages.flatMap(listenPages).length]).sort((a, b) => a[1] - b[1])[0][0]")
    tap("$('listenBtn')", "Listen with eyes closed")
    if not js("listenMode"): raise AssertionError("the eyes-closed button didn't turn it on")
    tap(f"document.querySelector('#lessonList [data-lesson={J(lid)}]')", f"the {lid} lesson (eyes closed)")
    end = time.time() + 150
    while time.time() < end and js("current") == "lesson":
        if js("!!document.querySelector('#lOpts .lhalf[data-ok]') && !lsn.answered"):
            i = js("lsn.i"); tap("document.querySelector('#lOpts .lhalf[data-ok]')", f"the right half on {lid} page {i + 1}", cards=False)
            until(lambda: js(f"current !== 'lesson' || lsn.i !== {i}"), 20)
        else: time.sleep(0.5)  # an info page turns by itself once Rootha has read it
    if js("current") == "lesson": raise AssertionError(f"stuck on {lid} page {js('lsn.i') + 1} of {js('lsn.lp.length')} with eyes closed")
    D.clear_cards()
    if not any("listening" in t for t in D.cards_seen): raise AssertionError(f"no 'Great listening' card; cards seen: {D.cards_seen}")
    tap("$('listenBtn')", "eyes-closed off")
    if js("listenMode"): raise AssertionError("eyes-closed mode didn't turn off")

def diploma():
    M.go_home_tile("school")
    if not D.LOCAL: P.sh(f"rm -f /sdcard/Download/Lunas_Magic_School_Diploma*.pdf", ok=False)
    tap("$('diplomaBtn')", "Get my diploma", cards=False)
    if not until(lambda: js("!$('celebrate').classList.contains('hidden') && /Apprentice/.test($('celebrate').querySelector('h2').textContent)"), 10): raise AssertionError("no diploma card")
    if not until(lambda: js("!!$('celebrate').querySelector('img[src^=\"data:image/jpeg\"]')"), 5): raise AssertionError("the diploma card has no picture")
    time.sleep(0.6); shot("diploma")
    if D.LOCAL: D.clear_cards(); return
    if not js("!!$('celPrint')"): raise AssertionError("no Print button on the tablet")
    tap("$('celPrint')", "Print", cards=False)
    if not until(lambda: PDF in P.sh("ls /sdcard/Download", ok=False), 30, 1): raise AssertionError(f"no {PDF} in Downloads: {P.sh('ls /sdcard/Download', ok=False)!r}")
    head = P.sh(f"head -c 4 /sdcard/Download/{PDF}", ok=False); size = P.sh(f"stat -c %s /sdcard/Download/{PDF}", ok=False).strip()
    if head != "%PDF" or int(size or 0) < 20000: raise AssertionError(f"Downloads has {PDF} but it isn't a real PDF (starts {head!r}, {size} bytes)")
    if not until(lambda: js("__lines.some(t => /diploma is ready/.test(t))"), 10): raise AssertionError("Rootha didn't say the diploma is ready")
    time.sleep(2); D.shot("diploma-after-print")
    focus = P.sh("dumpsys window | grep -m1 mCurrentFocus", ok=False)
    if P.PKG not in focus: P.sh("input keyevent 4"); time.sleep(1.5)  # the open-it chooser sits over the app; Back closes it
    if P.PKG not in P.sh("dumpsys window | grep -m1 mCurrentFocus", ok=False): raise AssertionError(f"didn't come back to the app after Print: {focus.strip()}")
    D.clear_cards(); print(f"       {PDF}: {size} bytes in Downloads", flush=True)

def shop():
    js("stars = 30; store('luna_stars', stars); renderStars(); true")
    t0 = js("theme"); M.go_home_tile("shop")
    if js("$('shopStars').textContent") != "30": raise AssertionError(f"the shop shows {js('$(`shopStars`).textContent')} stars, not 30")
    gold = "document.querySelector('[data-item=\"brush:gold\"] button')"
    tap(gold, "Gold glitter crayon ⭐ 12")
    if js("shopArmed") != "brush:gold" or "again" not in js(f"{gold}.textContent"): raise AssertionError(f"one tap didn't ask to tap again: {js(gold + '.textContent')!r}")
    tap(gold, "Tap again!", cards=False)
    if not js("!!owned['brush:gold']") or js("stars") != 18: raise AssertionError(f"not bought: owned={js('!!owned[`brush:gold`]')} stars={js('stars')}")
    D.clear_cards()
    if not any("Gold glitter" in t for t in D.cards_seen): raise AssertionError(f"no 'You got it' card; cards seen: {D.cards_seen}")
    if js(f"{gold}.textContent") != "Yours ✓": raise AssertionError(f"bought crayon says {js(gold + '.textContent')!r}")
    tap("document.querySelector('[data-item=\"theme:candy\"] button')", "Candy colors ⭐ 25 with only 18")
    if js("!!owned['theme:candy'] || stars !== 18") or not js("/need 7 more/.test(__lines[__lines.length - 1] || '')"): raise AssertionError(f"too few stars wasn't handled kindly: {js('__lines.slice(-1)')}")
    tap("document.querySelector('[data-item=\"theme:plane\"] button')", "Airplane colors (free) Use")
    if js("theme") != "plane": raise AssertionError(f"Use didn't switch the colors: theme={js('theme')}")
    shot("shop-plane-theme")
    js(f"theme = {J(t0)}; store('luna_theme', theme); applyTheme(); true")
    M.go_home_tile("studio"); tap("$('stNew')", "New painting")
    if not until(lambda: js("!$('paint').classList.contains('hidden')"), 4): raise AssertionError("the drawing pad didn't open")
    tap("document.querySelector('#paint .tool.shopbrush[data-tool=gold]')", "the bought gold crayon in Art Studio", cards=False)
    if not until(lambda: js("/Gold glitter/.test(__lines[__lines.length - 1] || '')"), 3): raise AssertionError("the gold crayon didn't answer")
    shot("studio-gold"); js("$('pCancel').click(); true")

def star_map():
    M.go_home_tile("stars")
    n = js("TREASURES.length")
    if js("document.querySelectorAll('#tGrid .tcard').length") != n: raise AssertionError("the treasure list is short")
    if not js("$('dGrid').children.length && $('rGrid').children.length && $('gGrid').children.length"): raise AssertionError("a prize shelf is empty")
    before = js("__lines.length"); tap("document.querySelector('#tGrid .tcard')", "the first treasure")
    if not until(lambda: js(f"__lines.length > {before} && /clue|found it/.test(__lines[__lines.length - 1])"), 4): raise AssertionError(f"the treasure said nothing helpful: {js('__lines.slice(-1)')}")
    before = js("__lines.length"); tap("document.querySelector('#skySvg [data-star]')", "a star in the sky")
    if not until(lambda: js(f"__lines.length > {before} && /hiding|found it/.test(__lines[__lines.length - 1])"), 4): raise AssertionError(f"the star said nothing: {js('__lines.slice(-1)')}")
    shot("star-map")

def main():
    if not D.LOCAL:
        P.device(); P.sh("cmd connectivity airplane-mode disable"); was = until(P.online, 60, 2)
        P.sh("cmd connectivity airplane-mode enable"); P.sh("svc wifi disable", ok=False); time.sleep(3)
        check(bool(was) and not P.online(), "airplane mode is on and cuts the network (it answered before)")
        P.adb("uninstall", P.PKG, ok=False); P.adb("install", P.APK, timeout=300); P.sh("logcat -G 16M", ok=False); P.sh("logcat -c")
        M.stream_log()
    D.open_page(); D.calibrate(); D.clear_cards()
    check(js(SEED), "seeded: no lessons done, 30 stars, no gold crayon")
    for f in (school, eyes_closed, diploma, shop, star_map):
        t = time.time(); print(f"       start {f.__name__} at {time.strftime('%H:%M:%S')}", flush=True)
        try: f(); check(True, f"{f.__name__.replace('_', ' ')}: works by touch ({time.time() - t:.0f} s)")
        except AssertionError as e: shot(f"{f.__name__}-FAIL"); check(False, f"{f.__name__}: {e}")
    bad = js("__lines.filter(t => /didn't work|didn't save|try again later|went wrong/i.test(t))")
    check(not bad, f"no failure line spoken {bad or ''}")
    check(js("__err.length") == 0, f"no errors {js('__err')}")
    urls = [e["params"]["request"]["url"] for e in D.page.events if e.get("method") == "Network.requestWillBeSent"]
    away = [u for u in urls if not u.startswith(("file:", "data:", "blob:"))]; check(not away, f"nothing tried to leave the tablet ({len(urls)} requests seen) {away[:3] or ''}")
    if not D.LOCAL:
        check(not P.online(), "the network is still cut at the end"); crashes = P.sh("logcat -d -b crash", ok=False); check(P.PKG not in crashes, "no crash in the log")
    print(f"       taps: {D.taps['android']} by Android, {D.taps['devtools']} through DevTools; cards: {D.cards_seen}")
    print("\n" + ("School QA: all good." if not P.fails else f"School QA: {len(P.fails)} check(s) failed.")); sys.exit(1 if P.fails else 0)

if __name__ == "__main__": main()
