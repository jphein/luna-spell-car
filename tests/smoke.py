#!/usr/bin/env python3
"""Browser smoke tests: drives every screen in Chromium, in both the web build (fake claude.ai
runtime) and the Android build (fake AndroidBridge), and fails on any assertion or console error.
Run: make test      Screenshots of failures land in build/test-shots/."""
import asyncio, contextlib, json, os, sys, traceback
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from stack import Stack, TOKEN, FakeAzure, CLIP
from playwright.async_api import async_playwright
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = "file://" + os.path.join(ROOT, "dist", "web", "index.html")
AND = "file://" + os.path.join(ROOT, "android", "assets", "index.html")
SHOTS = os.path.join(ROOT, "build", "test-shots"); os.makedirs(SHOTS, exist_ok=True)

FAKE_CLAUDE = """
window.__saved = [];
const story = "The Purple Parade\\n\\nLuna and her friend walked to the castle. It was sunny.\\n\\nLuna counted one blue and one red mana. Sparkle! The end.";
window.claude = { use: async n => n === 'sample' ? (async (prompt, o) => { window.__prompt = prompt; o && o.onText && o.onText({ text: story.slice(0, 30), delta: '' }); return { text: story, truncated: false }; })
  : n === 'downloads' ? { save: async ({ filename, data }) => { window.__saved.push({ filename, size: data.size || data.length, text: filename.endsWith('.json') ? await data.text() : null }); return { status: 'saved' }; } } : null };
"""
FAKE_ANDROID = """
window.__calls = [];
window.AndroidBridge = {
  ready: () => true,
  voices: () => JSON.stringify([{ name: 'en-us-a', lang: 'en-US', network: false }, { name: 'en-gb-b', lang: 'en-GB', network: false }]),
  speak: (t, id, r, p, v) => { window.__calls.push({ t, id, v }); setTimeout(() => window.__ttsEvent(id, 'start'), 5); setTimeout(() => window.__ttsEvent(id, 'end'), 30); },
  stop: () => window.__calls.push('STOP'), openTtsSettings: () => window.__calls.push('SETTINGS'),
  saveFile: (n, b, m, what) => { window.__calls.push({ saved: n, mime: m, what }); return 'ok'; }
};
"""
# Tests listen to the app through the fake engine, so the recordings are off except in voice_pack_* (its own page).
NO_VOICE_PACK = "Object.defineProperty(window, '__VOICE_PACK__', { value: {}, writable: false });"
SEED_PETS = """localStorage.setItem('luna_pets', JSON.stringify([
 {id:'p1',kind:'unicorn',color:'P',p:4,t:2,power:'sparkle',name:'Princess Starmane',acc:'crown'},
 {id:'p2',kind:'kitty',color:'U',p:2,t:3,power:'fly',name:'Captain Whiskers'}]));"""

LOCAL_ONLY = ("file:", "data:", "blob:", "about:", "http://127.0.0.1:", "http://localhost:", "http://hang.test/")  # hang.test: the dead-network test
results = []
SPOKEN, SPOKEN_LOG = set(), os.environ.get("SPOKEN_LOG")  # SPOKEN_LOG=file: save every line the Android run spoke
ONLY = set(filter(None, os.environ.get("SMOKE_ONLY", "").split(",")))  # e.g. SMOKE_ONLY=home_renders,art_studio
def test(fn):
    results.append(fn); return fn

async def dismiss(pg): await pg.evaluate("celebQueue.length = 0; ['celebrate','viewer','petModal','paint'].forEach(i => document.getElementById(i).classList.add('hidden'))")
async def home(pg):
    # Random events (a natural 20 in Game Night, a surprise sticker) can open a celebration; clear it between tests.
    await dismiss(pg); await pg.evaluate("go('home', true)")

# ---- function sweep helpers: each sweep test plays in its own fresh browser context, so it leaves nothing behind ----
SWEEP = os.path.join(ROOT, "build", "sweep"); os.makedirs(SWEEP, exist_ok=True)
# Game timers at a quarter of their length: a sweep plays dozens of rounds.
FAST = "(() => { const t = window.setTimeout.bind(window), i = window.setInterval.bind(window); window.setTimeout = (f, ms, ...a) => t(f, (ms || 0) / 4, ...a); window.setInterval = (f, ms, ...a) => i(f, (ms || 0) / 4, ...a); })();"

SAVED = "JSON.stringify(Object.fromEntries(Object.keys(localStorage).map(k => [k, localStorage.getItem(k)])))"  # everything the app saved

@contextlib.asynccontextmanager
async def fresh(pg, mode, fast=False, saved=None):
    # saved: a restart. The new app starts with exactly what the old one saved (SAVED, read from its own page), so the
    # test checks what the app stores and restores, not whether Chromium shares storage between pages on a busy CI runner
    # (it hasn't: 12-26 runs 52067808246 and 52072494322 lost a whole session's writes across a reload).
    ctx = await pg.context.browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True)
    try:
        seed = ("if(!sessionStorage.getItem('__restored')){ const s = " + saved + "; for (const k in s) localStorage.setItem(k, s[k]);"
                " sessionStorage.setItem('__restored', '1'); }") if saved else ""
        await ctx.add_init_script("window.__quietCelebrations = true; window.__noDailyHello = true;" + (FAKE_CLAUDE if mode == "web" else FAKE_ANDROID) + seed
                                  + "if(!localStorage.getItem('luna_pets')){" + SEED_PETS + "}" + (FAST if fast else ""))
        p = await ctx.new_page(); errors = []
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.on("dialog", lambda d: errors.append(f"native dialog: {d.message}"))
        p.on("console", lambda m: errors.append(m.text) if m.type == "error" and "ERR_" not in m.text and not m.text.startswith("Failed to load resource") else None)
        await p.goto(WEB if mode == "web" else AND); await p.wait_for_function("document.querySelector('.game-btn') && typeof go === 'function'")
        try: yield p
        except Exception:
            await p.screenshot(path=os.path.join(SHOTS, f"{mode}_sweep.png")); raise
        assert not errors, "console errors: " + " | ".join(errors[:3])
    finally:
        await ctx.close()

async def snap(pg, mode, item):
    if mode == "web": await pg.screenshot(path=os.path.join(SWEEP, item + ".png"))

@test
async def home_renders(pg, mode):
    tiles = await pg.locator(".game-btn:not(.hidden)").count()
    assert tiles >= (11 if mode == "web" else 10), f"only {tiles} tiles"
    assert await pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "home scrolls sideways"

@test
async def sweep_tiles(pg, mode):
    # Every home tile she can see opens its own screen, speaks, and the house button brings her back.
    async with fresh(pg, mode) as pg:
        tiles = await pg.evaluate("[...document.querySelectorAll('.game-btn:not(.hidden)')].map(b => b.dataset.go)")
        for t in tiles:
            await pg.click(f'[data-go="{t}"]')
            assert await pg.evaluate("current") == t and await pg.is_visible(f"#{t}"), f"tile {t} opened {await pg.evaluate('current')}"
            await snap(pg, mode, f"tile-{t}")
            await pg.click("#homeBtn"); assert await pg.evaluate("current") == "home", f"house button didn't leave {t}"
        await pg.click("#starsBtn"); assert await pg.evaluate("current") == "shop", "the star counter didn't open the shop"

@test
async def window_magic(pg, mode):
    await pg.click("[data-go=window]")
    for b in ["#addBlue", "#addRed", "#addPurple"]: await pg.click(b)
    assert await pg.evaluate("pool.U === 2 && pool.R === 2"), "mana pool wrong"
    await pg.locator(".mini.ready").first.click(force=True)
    assert await pg.is_visible("#celebrate"), "no celebration after cast"
    await pg.click("#celOk"); await home(pg)

@test
async def window_magic_rocket(pg, mode):
    # 🚀: Rootha wishes for one card. Fill the circles with exactly its mana, then cast it.
    keep = await pg.evaluate("({ xp, stars, pool: { ...pool }, stats: JSON.stringify(stats), owned: JSON.stringify(owned), week: JSON.stringify(week), cast: JSON.stringify(cast) })")
    counts = "[+document.getElementById('blueCount').textContent, +document.getElementById('redCount').textContent]"
    try:
        await pg.evaluate("delete stats.big; pool.U = 3; pool.R = 1; window.__said = []; window.__say = say; say = (t, f) => { __said.push(String(t)); __say(t, f); }; true")
        await pg.click("[data-go=window]")
        assert "tap the rocket" in await pg.evaluate("__said.at(-1)"), "no rocket invite"
        assert await pg.evaluate(counts) == [3, 1], "saved mana not shown on opening"
        await pg.click("#rocketBtn")
        line = await pg.evaluate("__said.at(-1)")
        assert line.startswith("Rocket!") and "tap the rocket" not in line, f"rocket prompt: {line!r}"
        assert await pg.evaluate(counts) == [0, 0], "the wish should start empty"
        assert not await pg.is_visible("#shelf"), "shelf shows during a wish"
        assert await pg.locator("#wishBox .mini").count() == 1
        # a card with blue, red and any-color mana
        await pg.evaluate("wish = { name: 'Prismari Command', U: 0, R: 0 }; renderShelf()")
        c = await pg.evaluate("(c => ({ u: c.u, r: c.r, g: c.g, total: total(c) }))(wishCard())")
        assert await pg.locator("#wishBox .slot").count() == c["total"], "one circle per mana"
        card = pg.locator("#wishBox .mini")
        await card.click(force=True)
        assert not await pg.is_visible("#celebrate") and "needs" in await pg.evaluate("__said.at(-1)"), "cast before the circles were full"
        for _ in range(c["total"] - c["r"]): await pg.click("#addBlue")
        await pg.click("#addBlue")  # no room: the rest has to be red
        assert await pg.evaluate("[wish.U, wish.R]") == [c["total"] - c["r"], 0], "too much mana was taken, or some was lost"
        assert "try again" in (await pg.evaluate("__said.at(-1)")).lower()
        for _ in range(c["r"]): await pg.click("#addRed")
        assert await pg.locator("#wishBox .slot.full").count() == c["total"]
        assert await pg.locator("#wishBox .mini.ready").count() == 1, "the full wish card doesn't glow"
        w0 = await pg.evaluate("(stats.rocket || {}).window || 0")
        await card.click(force=True)
        assert await pg.is_visible("#celebrate"), "no celebration after cast"
        assert await pg.evaluate("stats.rocket.window") == w0 + 1, "no rocket win"
        assert await pg.evaluate("wish.name !== 'Prismari Command' && wish.U + wish.R === 0"), "no new wish"
        await dismiss(pg)
        await pg.click("#addPurple"); await pg.click("#resetPool")
        assert await pg.evaluate("wish.U + wish.R") == 0
        assert await pg.evaluate("[pool.U, pool.R]") == [3, 1], "the wish used up her saved mana"
        assert await pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        await pg.click("#rocketBtn")
        assert await pg.evaluate(counts) == [3, 1] and await pg.is_visible("#shelf"), "rocket off should be as before"
        assert await pg.locator("#wishBox .mini").count() == 0
    finally:
        await pg.evaluate("""k => { say = window.__say || say; xp = k.xp; stars = k.stars; pool.U = k.pool.U; pool.R = k.pool.R; stats = JSON.parse(k.stats); owned = JSON.parse(k.owned); week = JSON.parse(k.week);
          Object.keys(cast).forEach(n => delete cast[n]); Object.assign(cast, JSON.parse(k.cast));
          [['luna_xp', xp], ['luna_stars', stars], ['luna_stats', stats], ['luna_owned', owned], ['luna_week', week], ['luna_cast', cast]].forEach(([n, v]) => store(n, v)); renderPool(); renderStars(); }""", keep)
        await home(pg)

@test
async def window_magic_dragon(pg, mode):
    # 🐉: Rootha wishes for two cards. Fill the circles for both (9 mana at most), then cast them together.
    keep = await pg.evaluate("({ xp, stars, pool: { ...pool }, stats: JSON.stringify(stats), owned: JSON.stringify(owned), week: JSON.stringify(week), cast: JSON.stringify(cast) })")
    try:
        await pg.evaluate("delete stats.big; delete stats.dragon; stats.rocket = { window: 3 }; pool.U = 3; pool.R = 1; window.__said = []; window.__say = say; say = (t, f) => { __said.push(String(t)); __say(t, f); }; true")
        await pg.click("[data-go=window]"); await pg.click("#rocketBtn")
        assert "tap the dragon" in await pg.evaluate("__said.at(-1)"), "no dragon invite"
        await pg.click("#rocketBtn")
        line = await pg.evaluate("__said.at(-1)")
        assert line.startswith("Dragon level!") and " and " in line, f"dragon prompt: {line!r}"
        for _ in range(30):
            assert await pg.evaluate("(wish = null, renderShelf(), wishCards().length === 2 && wish.name !== wish.more && total(wishCard()) <= 9)"), "not two wishes of 9 mana at most"
        # the biggest two-card wish (9 circles) must fit a phone: every circle on screen, no sideways scroll
        await pg.evaluate("wish = { name: 'Goldspan Dragon', more: 'Rootha', U: 0, R: 0 }; renderShelf()")
        for w in (390, 360):
            await pg.set_viewport_size({"width": w, "height": 844})
            r = await pg.evaluate("""[...document.querySelectorAll('#wishBox .slot')].map(s => s.getBoundingClientRect())
                .reduce((a, b) => [a[0] + 1, Math.min(a[1], b.left), Math.max(a[2], b.right)], [0, 1e9, -1e9])""")
            assert r[0] >= 8 and r[1] >= 0 and r[2] <= w and await pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), f"wish circles off screen at {w}px: {r}"
        await pg.set_viewport_size({"width": 400, "height": 860})
        await pg.evaluate("wish = { name: 'Rootha', more: 'Faerie Mastermind', U: 0, R: 0 }; renderShelf()")
        c = await pg.evaluate("(c => ({ u: c.u, r: c.r, total: total(c) }))(wishCard())")
        assert await pg.locator("#wishBox .mini").count() == 2 and await pg.locator("#wishBox .slot").count() == c["total"]
        assert await pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        for _ in range(c["total"] - c["r"]): await pg.click("#addBlue")
        await pg.click("#addBlue")
        assert await pg.evaluate("[wish.U, wish.R]") == [c["total"] - c["r"], 0]
        for _ in range(c["r"]): await pg.click("#addRed")
        d0 = await pg.evaluate("(stats.dwins || {}).window || 0")
        await pg.locator("#wishBox .mini").nth(1).click(force=True)
        assert await pg.is_visible("#celebrate"), "no celebration after casting both"
        assert await pg.evaluate("stats.dwins.window") == d0 + 1
        assert await pg.evaluate("cast['Rootha'] > 0 && cast['Faerie Mastermind'] > 0"), "both casts weren't recorded"
        assert await pg.evaluate("wish.U + wish.R === 0 && wishCards().length === 2"), "no new pair"
        assert await pg.evaluate("[pool.U, pool.R]") == [3, 1], "the wish used up her saved mana"
        await dismiss(pg); await pg.click("#rocketBtn")
        assert await pg.locator("#wishBox .mini").count() == 0 and await pg.is_visible("#shelf"), "off should be as before"
    finally:
        await pg.evaluate("""k => { say = window.__say || say; wish = null; xp = k.xp; stars = k.stars; pool.U = k.pool.U; pool.R = k.pool.R; stats = JSON.parse(k.stats); owned = JSON.parse(k.owned); week = JSON.parse(k.week);
          Object.keys(cast).forEach(n => delete cast[n]); Object.assign(cast, JSON.parse(k.cast));
          [['luna_xp', xp], ['luna_stars', stars], ['luna_stats', stats], ['luna_owned', owned], ['luna_week', week], ['luna_cast', cast]].forEach(([n, v]) => store(n, v)); renderPool(); renderStars(); }""", keep)
        await home(pg)

@test
async def window_magic_dragon_creature_gone(pg, mode):
    # Half of a two-card wish can be her own creature. When she says goodbye to it (or it gets a new name), a new wish comes:
    # the old circles would hold more mana than the one card left needs, and nothing could ever be cast.
    keep = await pg.evaluate("JSON.stringify([stats, pets])")
    try:
        await pg.evaluate("""stats.big = { window: true }; stats.dragon = { window: true }; stats.rocket = { window: 3 }; window.__said = []; window.__say = say; say = (t, f) => { __said.push(String(t)); __say(t, f); };
          pets = [{ id: 'qa', kind: 'unicorn', color: 'P', p: 2, t: 2, power: 'sparkle', name: 'Zuzu', acc: 'crown' }]; true""")
        for gone in ("pets = []", "pets[0].name = 'Lulu'"):
            await pg.evaluate("pets = [{ id: 'qa', kind: 'unicorn', color: 'P', p: 2, t: 2, power: 'sparkle', name: 'Zuzu', acc: 'crown' }]; go('window', true)")
            await pg.evaluate("wish = { name: CARDS.find(c => total(c) === 3).name, more: allCards().find(c => c.pet).name, U: 0, R: 0 }; renderWish()")
            need = await pg.evaluate("(c => [c.u, total(c) - c.u])(wishCard())")
            for _ in range(need[0]): await pg.click("#addBlue")
            for _ in range(need[1]): await pg.click("#addRed")
            assert await pg.evaluate("wishFull()"), "the wish should be full now"
            await pg.evaluate(f"go('home', true); {gone}; true"); await pg.click("[data-go=window]")
            assert await pg.evaluate("wishCards().length === 2 && !wish.U && !wish.R"), f"no new wish after {gone}: {await pg.inner_text('#winHint')}"
            line = await pg.evaluate("__said.at(-1)"); assert "Zuzu" not in line and "Together they need" in line, line
    finally:
        await pg.evaluate("""k => { say = window.__say || say; wish = null; const [st, ps] = JSON.parse(k); pets = ps;
            Object.keys(stats).forEach(i => delete stats[i]); Object.assign(stats, st); store('luna_stats', stats); }""", keep)
        await home(pg)

@test
async def make_creature_with_drawing(pg, mode):
    n0 = await pg.evaluate("pets.length")
    await pg.click("[data-go=maker]"); await pg.click("#kindRow .pick >> nth=1"); await pg.click("[data-st=p][data-d='1']")
    await pg.click("#artDraw"); box = await pg.locator("#pCanvas").bounding_box()
    await pg.mouse.move(box["x"] + 30, box["y"] + 30); await pg.mouse.down(); await pg.mouse.move(box["x"] + 200, box["y"] + 120, steps=8); await pg.mouse.up()
    await pg.click("#pDone"); assert await pg.evaluate("!!draft.art"), "drawing not attached"
    await pg.click("#savePet"); await pg.click("#celOk")
    assert await pg.evaluate("pets.length") == n0 + 1, "creature not saved"
    assert await pg.evaluate("pets[pets.length-1].art.startsWith('data:image/jpeg')"), "art not saved"
    await home(pg)

@test
async def count_the_mana(pg, mode):
    await pg.click("[data-go=count]")
    total = await pg.evaluate("total(cCur)")
    for b in await pg.query_selector_all("#cCost button"): await b.click()
    assert await pg.inner_text("#cRun") == str(total), "tap-to-count total wrong"
    await pg.locator("#cAns .ans", has_text=str(total)).first.click()
    assert await pg.is_visible("#cNext"), "right answer not accepted"
    await home(pg)

@test
async def count_the_mana_rocket(pg, mode):
    # 🚀 "You have 2. It costs 5. How many more?": one circle per mana of the cost, hers filled, the missing ones empty.
    await home(pg)
    keep = await pg.evaluate("JSON.stringify([stats, owned, stars, xp, week])")
    try:
        await pg.evaluate("window.__said = []; window.__say = say; say = (t, f) => { __said.push(t); __say(t, f); }; delete stats.big")
        await pg.click("[data-go=count]")
        assert "tap the rocket" in await pg.evaluate("__said.at(-1)"), "no rocket invite when opened"
        await pg.click("#rocketBtn")
        for _ in range(6):
            said = await pg.evaluate("__said.at(-1)")
            assert said.startswith("Rocket!") and "How many more" in said and "tap the rocket" not in said, f"odd rocket prompt: {said}"
            t, have = await pg.evaluate("[total(cCur), cHave]")
            assert 1 <= have < t, f"nothing to work out: have {have} of {t}"
            assert await pg.locator("#cCost .mslot.full").count() == have and await pg.locator("#cCost button.mslot").count() == t - have, "circles don't show have and missing"
            assert await pg.locator("#cAns .ans").count() == 3
            if _ < 5: await pg.click("#cQ"); await pg.evaluate("newCount()")
        for b in await pg.query_selector_all("#cCost button.mslot"):
            box = await b.bounding_box(); assert box["width"] >= 52 and box["height"] >= 52, "circle too small to tap"
            await b.click(); await b.click()
        assert await pg.inner_text("#cRun") == str(t - have), "counting the empty circles is wrong"
        s0 = await pg.evaluate("stars")
        await pg.locator(f"#cAns .ans:not(:text-is('{t - have}'))").first.click()
        assert await pg.evaluate("stars") == s0 and not await pg.is_visible("#cNext"), "a wrong answer was accepted or cost something"
        assert "try again" in (await pg.evaluate("__said.at(-1)")).lower()
        await pg.locator(f"#cAns .ans:text-is('{t - have}')").click()
        assert await pg.is_visible("#cNext") and f"{have} + {t - have} = {t}" in await pg.inner_text("#cExplain")
        assert await pg.evaluate("stats.rocket.count") == json.loads(keep)[0].get("rocket", {}).get("count", 0) + 1, "not a rocket win"
        assert await pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "scrolls sideways"
        await dismiss(pg); await pg.click("#rocketBtn")
        assert await pg.locator("#cCost .mslot").count() == 0 and "in all" in await pg.inner_text("#cQ"), "rocket off didn't restore the old game"
    finally:
        await pg.evaluate("""k => { const [st, ow, s, x, wk] = JSON.parse(k); if (window.__say) say = window.__say;
            Object.keys(stats).forEach(i => delete stats[i]); Object.assign(stats, st); store('luna_stats', stats);
            Object.keys(owned).forEach(i => delete owned[i]); Object.assign(owned, ow); store('luna_owned', owned);
            Object.assign(week, wk); store('luna_week', week);
            stars = s; xp = x; store('luna_stars', s); store('luna_xp', x); renderStars(); renderBrushes(); renderAccRow(); }""", keep)
        await home(pg)

@test
async def count_the_mana_dragon(pg, mode):
    # 🐉: taking away. "You have 7. It costs 4. How many are left?" Tap circles to spend them, then count the rest.
    keep = await pg.evaluate("({ xp, stars, stats: JSON.stringify(stats), owned: JSON.stringify(owned), week: JSON.stringify(week) })")
    try:
        await pg.evaluate("delete stats.big; delete stats.dragon; stats.rocket = { count: 3 }; window.__said = []; window.__say = say; say = (t, f) => { __said.push(String(t)); __say(t, f); }; true")
        await pg.click("[data-go=count]"); await pg.click("#rocketBtn")
        await pg.evaluate("newCount(true)")
        assert "tap the dragon" in await pg.evaluate("__said.at(-1)"), "no dragon invite"
        await pg.click("#rocketBtn")
        for _ in range(30):
            assert await pg.evaluate("(newCount(), cHave > total(cCur) && cHave <= 9 && total(cCur) >= 2)"), "odd numbers"
        t, have = await pg.evaluate("[total(cCur), cHave]")
        line = await pg.evaluate("__said.at(-1)")
        assert line.startswith("Dragon level!") and "left" in line, line
        assert await pg.locator("#cCost .mslot").count() == have, "A: one circle per mana she has"
        for i in range(have): await pg.locator("#cCost .mslot").nth(i).click()
        assert await pg.locator("#cCost .mslot.spent").count() == t, "spent the wrong number"
        assert await pg.inner_text("#cRun") in (str(have - t), "?"), "B: leftover count"
        wrong = await pg.evaluate("[...document.querySelectorAll('#cAns .ans')].map(b => +b.textContent).find(n => n !== cHave - total(cCur))")
        s0 = await pg.evaluate("stars")
        await pg.click(f"#cAns .ans >> text='{wrong}'")
        assert await pg.evaluate("stars") == s0 and "try again" in (await pg.evaluate("__said.at(-1)")).lower(), "F: wrong answer"
        await pg.click(f"#cAns .ans >> text='{have - t}'")
        assert await pg.inner_text("#cExplain") == f"{have} - {t} = {have - t}", "C: explain"
        assert await pg.evaluate("stats.dwins.count") == 1, "D: dragon win"
        assert await pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "E: sideways"
    finally:
        await pg.evaluate("""k => { say = window.__say || say; xp = k.xp; stars = k.stars; stats = JSON.parse(k.stats); owned = JSON.parse(k.owned); week = JSON.parse(k.week);
          [['luna_xp', xp], ['luna_stars', stars], ['luna_stats', stats], ['luna_owned', owned], ['luna_week', week]].forEach(([n, v]) => store(n, v)); renderStars(); }""", keep)
        await home(pg)

@test
async def who_wins(pg, mode):
    await pg.click("[data-go=battle]")
    truth = await pg.evaluate("bAtk.p >= bDef.t")
    await pg.click(f"#battle .yesno .ans[data-yes='{1 if truth else 0}']")
    assert await pg.is_visible("#bNext"), "correct battle answer not accepted"
    await home(pg)

@test
async def who_wins_rocket(pg, mode):
    # 🚀 Two friends attack together: add both powers (up to 10) and compare with the toughness.
    await home(pg)
    keep = await pg.evaluate("JSON.stringify([stats, owned, stars, xp, week])")
    try:
        await pg.evaluate("window.__said = []; window.__say = say; say = (t, f) => { __said.push(t); __say(t, f); }; delete stats.big")
        await pg.click("[data-go=battle]")
        assert "tap the rocket" in await pg.evaluate("__said.at(-1)"), "no rocket invite when opened"
        assert not await pg.is_visible("#bF2"), "second attacker shown with the rocket off"
        await pg.click("#rocketBtn")
        said = await pg.evaluate("__said.at(-1)")
        assert said.startswith("Rocket!") and "together" in said and "tap the rocket" not in said, f"odd rocket prompt: {said}"
        seen = set()
        for _ in range(30):
            a, b, t, ok = await pg.evaluate("[bAtk.p, bAtk2.p, bDef.t, new Set([bAtk.name, bAtk2.name, bDef.name]).size === 3]")
            assert ok and a > 0 and b > 0 and a + b <= 10, f"bad battle {a}+{b} vs {t}"
            seen.add(a + b >= t); await pg.evaluate("newBattle()")
        assert seen == {True, False}, f"the answer is always the same: {seen}"
        assert await pg.is_visible("#bF2") and await pg.is_visible("#bA2")
        a, b, t = await pg.evaluate("[bAtk.p, bAtk2.p, bDef.t]"); truth = a + b >= t
        assert await pg.locator("#bAd .dot").count() == a and await pg.locator("#bA2d .dot").count() == b
        s0 = await pg.evaluate("stars")
        await pg.click(f"#battle .yesno .ans[data-yes='{0 if truth else 1}']")
        assert await pg.evaluate("stars") == s0 and not await pg.is_visible("#bNext"), "a wrong answer was accepted or cost something"
        assert "try again" in (await pg.evaluate("__said.at(-1)")).lower()
        await pg.click(f"#battle .yesno .ans[data-yes='{1 if truth else 0}']")
        assert await pg.is_visible("#bNext") and f"{a} + {b} = {a + b}" in await pg.inner_text("#bExplain")
        assert await pg.evaluate("stats.rocket.battle") == json.loads(keep)[0].get("rocket", {}).get("battle", 0) + 1, "not a rocket win"
        await pg.set_viewport_size({"width": 360, "height": 800})
        assert await pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "scrolls sideways at 360"
        await dismiss(pg); await pg.click("#rocketBtn")
        assert not await pg.is_visible("#bF2") and "attacks!" in await pg.inner_text("#bQ"), "rocket off didn't restore the old game"
    finally:
        await pg.set_viewport_size({"width": 400, "height": 860})
        await pg.evaluate("""k => { const [st, ow, s, x, wk] = JSON.parse(k); if (window.__say) say = window.__say;
            Object.keys(stats).forEach(i => delete stats[i]); Object.assign(stats, st); store('luna_stats', stats);
            Object.keys(owned).forEach(i => delete owned[i]); Object.assign(owned, ow); store('luna_owned', owned);
            Object.assign(week, wk); store('luna_week', week);
            stars = s; xp = x; store('luna_stars', s); store('luna_xp', x); renderStars(); renderBrushes(); renderAccRow(); }""", keep)
        await home(pg)


@test
async def who_wins_dragon(pg, mode):
    # 🐉 One friend is short: pick the helper (of two) whose power makes enough.
    await home(pg)
    keep = await pg.evaluate("JSON.stringify([stats, owned, stars, xp, week])")
    last = lambda: pg.evaluate("__said.at(-1)")
    try:
        await pg.evaluate("""window.__said = []; window.__say = say; say = (t, f) => { __said.push(String(t)); __say(t, f); };
            window.__qc = queueCelebrate; queueCelebrate = () => {}; delete stats.big; delete stats.dragon; delete stats.dwins;
            stats.rocket = { ...stats.rocket, battle: 3 }; true""")
        await pg.click("[data-go=battle]")
        await dismiss(pg); await pg.click("#rocketBtn")
        assert "tap the dragon" in await last(), f"no dragon invite: {await last()}"
        await dismiss(pg); await pg.click("#rocketBtn")
        line = await last()
        assert await pg.evaluate("dragonOn('battle') && rocketOn('battle')") and line.startswith("Dragon") and "tap the" not in line.split("!")[0], f"dragon intro: {line!r}"
        assert await pg.locator("#bHelp button").count() == 2 and not await pg.is_visible("#battle .yesno"), "no two helpers to pick from"
        read = "({ a: bAtk.p, t: bDef.t, h: bHelpers.map(c => c.p), names: new Set([bAtk.name, bDef.name, ...bHelpers.map(c => c.name)]).size })"
        sides = set()
        for _ in range(30):
            r = await pg.evaluate(read)
            ok = [r["a"] + h >= r["t"] for h in r["h"]]
            assert r["names"] == 4 and r["a"] < r["t"] and sorted(ok) == [False, True] and min(r["h"]) > 0, f"bad battle: {r}"
            sides.add(ok.index(True)); await pg.evaluate("newBattle()")
        assert sides == {0, 1}, "the right helper is always on the same side"
        r = await pg.evaluate(read); right = [r["a"] + h >= r["t"] for h in r["h"]].index(True)
        assert await pg.locator(f"#bHelp button >> nth={right} >> .dot").count() == r["h"][right], "dots don't show the power"
        box = await pg.locator("#bHelp button >> nth=0").bounding_box(); assert box["height"] >= 52
        s0 = await pg.evaluate("stars")
        await pg.click(f"#bHelp button >> nth={1 - right}")
        assert await pg.evaluate("stars") == s0 and not await pg.is_visible("#bNext") and "try again" in (await last()).lower(), "wrong helper cost something or counted"
        await pg.click(f"#bHelp button >> nth={right}")
        assert await pg.is_visible("#bNext") and f"{r['a']} + {r['h'][right]} = {r['a'] + r['h'][right]}" in await pg.inner_text("#bExplain")
        assert await pg.is_visible("#bA2") and await pg.evaluate("stats.dwins.battle") == 1, "no dragon win"
        await pg.set_viewport_size({"width": 360, "height": 800})
        assert await pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "scrolls sideways at 360"
        await pg.set_viewport_size({"width": 400, "height": 860})
        await dismiss(pg); await pg.click("#rocketBtn")
        assert await pg.is_visible("#battle .yesno") and not await pg.is_visible("#bHelp"), "dragon off didn't restore the old game"
    finally:
        await pg.evaluate("""k => { const [st, ow, s, x, wk] = JSON.parse(k); say = window.__say || say; queueCelebrate = window.__qc || queueCelebrate;
            Object.keys(stats).forEach(i => delete stats[i]); Object.assign(stats, st); store('luna_stats', stats);
            Object.keys(owned).forEach(i => delete owned[i]); Object.assign(owned, ow); store('luna_owned', owned);
            Object.assign(week, wk); store('luna_week', week);
            stars = s; xp = x; store('luna_stars', s); store('luna_xp', x); renderStars(); renderBrushes(); renderAccRow(); }""", keep)
        await home(pg)

@test
async def dragon_party(pg, mode):
    # Spend all the mana: invite creature friends until their costs add up to exactly the number.
    await home(pg)
    keep = await pg.evaluate("JSON.stringify([stats, owned, stars, xp, week, seenGames])")
    try:
        await pg.evaluate("window.__said = []; window.__say = say; say = (t, f) => { __said.push(t); __say(t, f); }; delete stats.gxp; delete seenGames.party; renderNewTags()")
        assert await pg.is_visible("[data-go=party] .newtag"), "new game has no NEW tag"
        assert await pg.evaluate("PICKS[10] === 'school' && PICKS[11] === 'studio' && PICKS.indexOf('party') > 11"), "stored pick indices moved"
        await pg.click("[data-go=party]")
        need = await pg.evaluate("party.need"); said = await pg.evaluate("__said.at(-1)")
        assert need == 5 and "You have 5 mana" in said, f"odd first party: {need} {said}"
        assert await pg.locator("#ptMana i").count() == 5
        for _ in range(30):
            assert await pg.evaluate("(function any(i, left){ return left === 0 || (i < party.hand.length && (any(i + 1, left) || any(i + 1, left - total(party.hand[i])))); })(0, party.need)"), "a party nobody can finish"
            await pg.evaluate("newParty()")
        # over is gently refused, and a friend can be sent home again
        await pg.evaluate("stats.gxp = {party: 0}; newParty(); party.hand = ['Rootha', 'Muddle', 'Faerie Mastermind', 'Prismari Pianist'].map(n => CARDS.find(c => c.name === n)); renderParty()")
        s0 = await pg.evaluate("stars"); g = lambda i: pg.click(f"#ptHand button >> nth={i}")
        await g(0); assert await pg.locator("#ptMana i.got").count() == 4
        await g(1)
        assert await pg.locator("#ptMana i.got").count() == 4 and await pg.evaluate("stars") == s0, "too much mana was accepted"
        assert "too much" in (await pg.evaluate("__said.at(-1)")).lower()
        await g(0); assert await pg.locator("#ptMana i.got").count() == 0, "couldn't send a friend home"
        await g(2); await g(3)
        assert await pg.evaluate("stars") == s0 + 1 and await pg.is_visible("#ptNext"), "exactly 5 didn't start the party"
        await g(2); assert await pg.locator("#ptMana i.got").count() == 5, "the party changed after it started"
        assert await pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "scrolls sideways"
        await dismiss(pg); await pg.click("#ptNext")
        assert await pg.locator("#ptMana i.got").count() == 0 and not await pg.is_visible("#ptNext")
        await pg.evaluate("stats.gxp = {party: 100}; newParty()")
        assert await pg.evaluate("party.need") == 9, "the party doesn't grow with the level"
    finally:
        await pg.evaluate("""k => { const [st, ow, s, x, wk, seen] = JSON.parse(k); if (window.__say) say = window.__say;
            Object.keys(stats).forEach(i => delete stats[i]); Object.assign(stats, st); store('luna_stats', stats);
            Object.keys(owned).forEach(i => delete owned[i]); Object.assign(owned, ow); store('luna_owned', owned);
            Object.keys(seenGames).forEach(i => delete seenGames[i]); Object.assign(seenGames, seen); store('luna_seen', seenGames); renderNewTags();
            Object.assign(week, wk); store('luna_week', week);
            stars = s; xp = x; store('luna_stars', s); store('luna_xp', x); renderStars(); renderBrushes(); renderAccRow(); }""", keep)
        await home(pg)

@test
async def memory_match(pg, mode):
    await pg.click("[data-go=memory]")
    order = await pg.evaluate("mem.map(m => m.k)")
    seen = {}
    for i, k in enumerate(order): seen.setdefault(k, []).append(i)
    for a, b in seen.values():
        await pg.click(f"#memGrid .mcard >> nth={a}"); await pg.click(f"#memGrid .mcard >> nth={b}"); await pg.wait_for_timeout(520)
    assert await pg.evaluate("mem.every(m => m.done)"), "pairs not all matched"
    await pg.wait_for_timeout(600); await pg.click("#celOk"); await home(pg)

@test
async def memory_match_rocket(pg, mode):
    # 🚀: pair each card with its mana symbols; every cost on the board is different.
    keep = await pg.evaluate("({ xp, stars, stats: JSON.stringify(stats), owned: JSON.stringify(owned), week: JSON.stringify(week) })")
    try:
        await pg.evaluate("delete stats.big; window.__said = []; window.__say = say; say = (t, f) => { __said.push(String(t)); __say(t, f); }; true")
        await pg.click("[data-go=memory]")
        assert "tap the rocket" in (await pg.evaluate("__said.at(-1)")), "no rocket invite"
        await pg.click("#rocketBtn")
        line = await pg.evaluate("__said.at(-1)")
        assert line.startswith("Rocket!") and "tap the rocket" not in line, f"rocket prompt: {line!r}"
        board = await pg.evaluate("mem.map(m => ({ k: m.k, cost: !!m.cost, own: [m.c.g, m.c.u, m.c.r].join('-') }))")
        keys = {m["k"] for m in board}
        assert len(keys) * 2 == len(board) >= 12, f"costs not unique on the board: {sorted(m['k'] for m in board)}"
        for k in keys:
            pair = [m for m in board if m["k"] == k]
            assert sorted(m["cost"] for m in pair) == [False, True], f"{k}: not one picture and one cost"
            assert all(m["own"] == k for m in pair), f"{k}: symbols don't match the card"
        cards = pg.locator("#memGrid .mcard")
        for i, m in enumerate(board):
            face = cards.nth(i).locator(".f")
            assert await face.locator(".sym").count() > 0, "a face shows no mana symbols"
            assert await face.locator("img").count() == (0 if m["cost"] else 1)
        w0 = await pg.evaluate("(stats.rocket || {}).memory || 0")
        order = {}
        for i, m in enumerate(board): order.setdefault(m["k"], []).append(i)
        (a, _), (b, _) = list(order.values())[:2]
        await cards.nth(a).click(); await cards.nth(b).click(); await pg.wait_for_timeout(1200)
        assert not await pg.evaluate("mem.some(m => m.done)"), "different costs matched"
        for a, b in order.values():
            await cards.nth(a).click(); await cards.nth(b).click(); await pg.wait_for_timeout(520)
        assert await pg.evaluate("mem.every(m => m.done)"), "pairs not all matched"
        assert await pg.evaluate("stats.rocket.memory") == w0 + 1, "one board is one rocket win"
        await pg.wait_for_timeout(600); await dismiss(pg)
        await pg.click("#rocketBtn")
        assert not await pg.evaluate("mem.some(m => m.cost)"), "rocket off still shows symbol cards"
        assert await pg.locator("#memGrid .mcard .f .sym").count() == 0
    finally:
        await pg.evaluate("""k => { say = window.__say || say; xp = k.xp; stars = k.stars; stats = JSON.parse(k.stats); owned = JSON.parse(k.owned); week = JSON.parse(k.week);
          [['luna_xp', xp], ['luna_stars', stars], ['luna_stats', stats], ['luna_owned', owned], ['luna_week', week]].forEach(([n, v]) => store(n, v)); renderStars(); }""", keep)
        await home(pg)

@test
async def even_grids(pg, mode):
    # No lonely tile on its own row: Magic Fog's four choices and Memory Match's sixteen cards fill whole rows.
    await home(pg)
    keep = await pg.evaluate("JSON.stringify(stats)")
    grid = """sel => { const c = [...document.querySelectorAll(sel)], rows = {}; c.forEach(e => rows[e.offsetTop] = (rows[e.offsetTop] || 0) + 1);
        const out = c.filter(e => { const b = e.getBoundingClientRect(); return [...e.querySelectorAll('.msyms .sym, .mcost')].some(s => { const r = s.getBoundingClientRect(); return r.top < b.top - 1 || r.bottom > b.bottom + 1 || r.left < b.left - 1 || r.right > b.right + 1; }); }).length;
        return { n: c.length, rows: Object.values(rows), min: Math.min(...c.map(e => e.offsetWidth)), out, wide: document.documentElement.scrollWidth > innerWidth + 1 }; }"""
    async def even(sel, n, where):
        r = await pg.evaluate(grid, sel)
        assert r["n"] == n and len(set(r["rows"])) == 1 and r["min"] >= 52 and not r["out"] and not r["wide"], f"{where}: {r}"
    try:
        for w in (360, 400, 1280):
            await pg.set_viewport_size({"width": w, "height": 800})
            await pg.evaluate("go('home', true); stats.big = {}; stats.gxp = { fog: 25, memory: 25 }; go('fog', true)")
            await even("#fogOpts button", 4, f"Magic Fog {w}")
            await pg.evaluate("go('memory', true)"); await even("#memGrid .mcard", 16, f"Memory {w}")
            await pg.evaluate("go('home', true); stats.big = { memory: true }; go('memory', true)")
            n = await pg.evaluate("mem.length")  # the rocket board has as many pairs as there are different costs
            r = await pg.evaluate(grid, "#memGrid .mcard"); assert not r["out"] and r["min"] >= 52 and not r["wide"], f"Memory rocket {w}: {r}"
    finally:
        await pg.set_viewport_size({"width": 400, "height": 860})
        await pg.evaluate("k => { stats = JSON.parse(k); store('luna_stats', stats); }", keep)

@test
async def memory_match_dragon(pg, mode):
    # 🐉: two cards match when their costs make 7 (2 and 5, or 3 and 4).
    await home(pg)  # the test before it (even_grids) may leave another screen open
    keep = await pg.evaluate("({ xp, stars, stats: JSON.stringify(stats), owned: JSON.stringify(owned), week: JSON.stringify(week) })")
    try:
        await pg.evaluate("delete stats.big; delete stats.dragon; stats.rocket = { memory: 3 }; window.__said = []; window.__say = say; say = (t, f) => { __said.push(String(t)); __say(t, f); }; true")
        await pg.click("[data-go=memory]"); await pg.click("#rocketBtn")
        assert "tap the dragon" in await pg.evaluate("__said.at(-1)"), "no dragon invite"
        await pg.click("#rocketBtn")
        line = await pg.evaluate("__said.at(-1)")
        assert line.startswith("Dragon level!") and "seven" in line, line
        for _ in range(30):
            assert await pg.evaluate("(newMemory(), mem.length === 12 && mem.filter(m => [2, 5].includes(total(m.c))).length % 2 === 0 && [[2, 5], [3, 4]].every(([a, b]) => mem.filter(m => total(m.c) === a).length === mem.filter(m => total(m.c) === b).length))"), "a board that can't be finished"
        assert "●●●●●●●" in await pg.inner_text("#memLeft"), "no seven dots"
        assert await pg.locator("#memGrid .mcost").count() == 12
        a, bad, b = await pg.evaluate("[0, mem.findIndex((m, i) => i > 0 && total(m.c) + total(mem[0].c) !== 7), mem.findIndex(m => total(m.c) + total(mem[0].c) === 7)]")
        cards = pg.locator("#memGrid .mcard")
        await cards.nth(a).click(); await cards.nth(bad).click(); await pg.wait_for_timeout(1400)
        assert await pg.evaluate("!mem.some(m => m.done)") and "try again" in (await pg.evaluate("__said.at(-1)")).lower(), "a wrong sum was accepted"
        await cards.nth(a).click(); await cards.nth(b).click(); await pg.wait_for_timeout(700)
        assert await pg.evaluate("mem.filter(m => m.done).length") == 2 and "make seven" in await pg.evaluate("__said.at(-1)"), "a pair that makes 7 didn't match"
        assert await pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    finally:
        await pg.evaluate("""k => { say = window.__say || say; xp = k.xp; stars = k.stars; stats = JSON.parse(k.stats); owned = JSON.parse(k.owned); week = JSON.parse(k.week);
          [['luna_xp', xp], ['luna_stars', stars], ['luna_stats', stats], ['luna_owned', owned], ['luna_week', week]].forEach(([n, v]) => store(n, v)); memRound++; renderStars(); }""", keep)
        await home(pg)

@test
async def mana_bubbles(pg, mode):
    await pg.click("[data-go=bubbles]")
    for _ in range(80):
        if await pg.evaluate("bb.slots.every(s => s.full)"): break
        await pg.evaluate("""(() => { const need = bb.slots.filter(s => !s.full);
          const b = [...document.querySelectorAll('.bub:not(.popped)')].find(x => need.some(s => s.k === 'N' || x.classList.contains(s.k)));
          if (b) b.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true })); })()""")
        await pg.wait_for_timeout(200)
    assert await pg.evaluate("bb.slots.every(s => s.full)"), "bubble cost never filled"
    await pg.click("#celOk"); await home(pg)
    assert await pg.evaluate("bb.timer === null"), "bubble timer still running after leaving"

@test
async def mana_bubbles_rocket(pg, mode):
    # 🚀 Fill the circles in order: only the glowing circle's color counts.
    await home(pg)
    keep = await pg.evaluate("JSON.stringify([stats, owned, stars, xp, week])")
    tap = "k => { const b = document.createElement('button'); $('bubField').appendChild(b); popBubble(b, k); }"
    try:
        await pg.evaluate("window.__said = []; window.__say = say; say = (t, f) => { __said.push(t); __say(t, f); }; delete stats.big")
        await pg.click("[data-go=bubbles]")
        assert "tap the rocket" in await pg.evaluate("__said.at(-1)"), "no rocket invite when opened"
        assert await pg.locator("#bbSlots .slot.glow").count() == 0
        await pg.click("#rocketBtn")
        said = await pg.evaluate("__said.at(-1)")
        assert said.startswith("Rocket!") and "glowing" in said and "tap the rocket" not in said, f"odd rocket prompt: {said}"
        for _ in range(20):
            if await pg.evaluate("bb.slots.length >= 3 && bb.slots[0].k !== 'N'"): break
            await pg.evaluate("newBubbles()")
        first = await pg.evaluate("bb.slots[0].k"); other = "R" if first == "U" else "U"
        assert await pg.evaluate("[...$('bbSlots').children].findIndex(x => x.classList.contains('glow'))") == 0, "first circle not glowing"
        await pg.evaluate(tap, other)
        assert await pg.evaluate("bb.slots.every(s => !s.full)"), "the wrong color filled a circle"
        assert "try again" in (await pg.evaluate("__said.at(-1)")).lower()
        await pg.evaluate(tap, first)
        assert await pg.evaluate("bb.slots[0].full && [...$('bbSlots').children].findIndex(x => x.classList.contains('glow')) === 1"), "glow didn't move on"
        while await pg.evaluate("bb.on"):
            await pg.evaluate(tap, await pg.evaluate("(k => k === 'N' ? 'U' : k)(bb.slots.find(s => !s.full).k)"))
        assert await pg.is_visible("#celebrate"), "spell not cast"
        assert await pg.evaluate("stats.rocket.bubbles") == json.loads(keep)[0].get("rocket", {}).get("bubbles", 0) + 1, "not a rocket win"
        await dismiss(pg); await pg.click("#rocketBtn")
        assert await pg.locator("#bbSlots .slot.glow").count() == 0, "rocket off didn't restore the old game"
    finally:
        await pg.evaluate("""k => { const [st, ow, s, x, wk] = JSON.parse(k); if (window.__say) say = window.__say;
            Object.keys(stats).forEach(i => delete stats[i]); Object.assign(stats, st); store('luna_stats', stats);
            Object.keys(owned).forEach(i => delete owned[i]); Object.assign(owned, ow); store('luna_owned', owned);
            Object.assign(week, wk); store('luna_week', week);
            stars = s; xp = x; store('luna_stars', s); store('luna_xp', x); renderStars(); renderBrushes(); renderAccRow(); }""", keep)
        await home(pg)


@test
async def mana_bubbles_dragon_colors_wait_for_rootha(pg, mode):
    # 🐉 the colors stay until Rootha has said them all, however slow the voice; if her line is cut off, they still hide.
    await home(pg); keep = await pg.evaluate("JSON.stringify([stats, stars, xp, week, cast])")
    shown = "[...$('bbSlots').children].some(x => x.textContent !== '?')"
    try:
        await pg.evaluate("window.__say = say; say = (t, f) => { window.__end = f; }; window.__qc = queueCelebrate; queueCelebrate = () => {}; delete stats.big; delete stats.dragon; stats.rocket = { ...stats.rocket, bubbles: 3 }; true")
        await pg.click("[data-go=bubbles]")
        for _ in range(2): await dismiss(pg); await pg.click("#rocketBtn")
        assert await pg.evaluate("dragonOn('bubbles')"), "not the dragon level"
        await pg.evaluate("bbPeekMs = 200; newBubbles()"); await pg.wait_for_timeout(700)
        assert await pg.evaluate(shown), "the colors hid while Rootha was still saying them"
        await pg.evaluate("__end()"); assert not await pg.evaluate(shown), "the colors didn't hide when she finished"
        await pg.evaluate("newBubbles(); __end()"); assert await pg.evaluate(shown), "a quick voice hid the colors at once"
        await pg.wait_for_timeout(500); assert not await pg.evaluate(shown), "the colors didn't hide after a quick voice"
        await pg.evaluate("bbCutMs = 300; $('bbSlots').click()"); assert await pg.evaluate(shown), "no peek"
        await pg.wait_for_timeout(1000); assert not await pg.evaluate(shown), "her line was cut off and the colors never hid"
    finally:
        await pg.evaluate("s => { say = __say; queueCelebrate = __qc; bbPeekMs = 0; stopBubbles(); [stats, stars, xp, week, cast] = JSON.parse(s); }", keep); await home(pg)

@test
async def mana_bubbles_dragon(pg, mode):
    # 🐉 See the color recipe, then it hides: pop from memory, tap the circles to peek.
    await home(pg)
    keep = await pg.evaluate("JSON.stringify([stats, owned, stars, xp, week, cast])")
    last = lambda: pg.evaluate("__said.at(-1)")
    try:
        await pg.evaluate("""window.__said = []; window.__say = say; say = (t, f) => { __said.push(String(t)); __say(t, f); };
            window.__qc = queueCelebrate; queueCelebrate = () => {}; delete stats.big; delete stats.dragon; delete stats.dwins;
            stats.rocket = { ...stats.rocket, bubbles: 3 }; true""")
        await pg.click("[data-go=bubbles]")
        await dismiss(pg); await pg.click("#rocketBtn")
        assert "tap the dragon" in await last(), f"no dragon invite: {await last()}"
        await dismiss(pg); await pg.click("#rocketBtn")
        line = await last()
        assert await pg.evaluate("dragonOn('bubbles') && rocketOn('bubbles')") and line.startswith("Dragon") and "tap the" not in line.split("!")[0], f"dragon intro: {line!r}"
        await pg.evaluate("bbPeekMs = 700; newBubbles()")
        for _ in range(20):
            if await pg.evaluate("bb.slots.length >= 3 && bb.slots[0].k !== 'N'"): break
            await pg.evaluate("newBubbles()")
        colored = "[...$('bbSlots').children].filter(x => x.classList.contains('U') || x.classList.contains('R')).length"
        order = await pg.evaluate("bb.slots.map(s => ({ U: 'blue', R: 'red', N: 'any color' })[s.k]).join(', then ')")
        assert await pg.evaluate(colored) > 0 and f"First {order}." in await last(), f"the recipe isn't shown and said: {await last()}"
        await pg.wait_for_function(f"{colored} === 0", timeout=5000)
        assert await pg.evaluate("[...$('bbSlots').children].every(x => x.textContent === '?')"), "the recipe didn't hide"
        box = await pg.locator("#bbSlots").bounding_box(); assert box["height"] >= 52, f"too small to tap to peek: {box}"
        await pg.click("#bbSlots"); assert await pg.evaluate(colored) > 0, "no peek"
        await pg.wait_for_function(f"{colored} === 0", timeout=5000)
        tap = "k => { const b = document.createElement('button'); $('bubField').appendChild(b); popBubble(b, k); }"
        first = await pg.evaluate("bb.slots[0].k")
        await pg.evaluate("bb.nagAt = 0"); await pg.evaluate(tap, "R" if first == "U" else "U")
        nag = (await last()).lower()
        assert "try again" in nag and "blue" not in nag and "red" not in nag, f"the nag gives the color away: {nag}"
        await pg.evaluate("__said.length = 0"); await pg.evaluate(tap, first)
        assert await pg.evaluate("bb.slots[0].full") and not await pg.evaluate("__said.some(t => t.startsWith('Now '))"), "the next color was told"
        while await pg.evaluate("bb.on"):
            await pg.evaluate(tap, await pg.evaluate("(k => k === 'N' ? 'U' : k)(bb.slots.find(s => !s.full).k)"))
        assert await pg.evaluate("stats.dwins.bubbles") == 1, "no dragon win"
        await dismiss(pg); await pg.click("#rocketBtn")
        assert await pg.evaluate("[...$('bbSlots').children].every(x => x.textContent !== '?')"), "dragon off didn't restore the old game"
    finally:
        await pg.evaluate("""k => { const [st, ow, s, x, wk, extra] = JSON.parse(k); say = window.__say || say; queueCelebrate = window.__qc || queueCelebrate; bbPeekMs = 0;
            Object.keys(stats).forEach(i => delete stats[i]); Object.assign(stats, st); store('luna_stats', stats);
            Object.keys(owned).forEach(i => delete owned[i]); Object.assign(owned, ow); store('luna_owned', owned);
            Object.assign(week, wk); store('luna_week', week); Object.keys(cast).forEach(n => delete cast[n]); Object.assign(cast, extra); store('luna_cast', cast);
            stars = s; xp = x; store('luna_stars', s); store('luna_xp', x); renderStars(); renderBrushes(); renderAccRow(); }""", keep)
        await home(pg)

@test
async def mana_circles_one_row(pg, mode):
    # The circles she counts stay in one row on a small phone, even for the biggest spell (7) and the biggest party (9).
    await home(pg)
    keep = await pg.evaluate("JSON.stringify([stats, pets])")
    row = """sel => { const c = [...document.querySelectorAll(sel)];
        return { n: c.length, rows: new Set(c.map(e => e.offsetTop)).size, min: Math.min(...c.map(e => e.offsetWidth)), round: c.every(e => Math.abs(e.offsetWidth - e.offsetHeight) <= 1),
                 fits: c.every(e => e.getBoundingClientRect().right <= innerWidth) && document.documentElement.scrollWidth <= innerWidth + 1 }; }"""
    async def one_row(sel, n, where):
        r = await pg.evaluate(row, sel)
        assert r["n"] == n and r["rows"] == 1 and r["min"] >= 24 and r["round"] and r["fits"], f"{where}: {r}"
    try:
        await pg.set_viewport_size({"width": 360, "height": 800})
        await pg.evaluate("stats.big = {}; stats.gxp = {}; pets = pets.concat([{ id: 'big7', kind: 'unicorn', color: 'P', p: 9, t: 9, power: 'fly', acc: 'none', name: 'Big Seven' }]); go('bubbles', true)")
        await pg.evaluate("bb.slots = ['U', 'R', 'N', 'N', 'N', 'N', 'N'].map(k => ({ k })); renderSlots()")
        await one_row("#bbSlots .slot", 7, "Mana Bubbles")
        await pg.evaluate("go('home', true); stats.big = { window: true }; go('window', true); wish = { name: 'Big Seven', U: 0, R: 0 }; renderShelf()")
        await one_row("#wishBox .slot", 7, "Rootha's wish")
        await pg.evaluate("go('home', true); stats.gxp = { party: 100 }; go('party', true)")
        await one_row("#ptMana i", 9, "Dragon Party")
    finally:
        await pg.set_viewport_size({"width": 400, "height": 860})
        await pg.evaluate("k => { const [st, pt] = JSON.parse(k); stats = st; pets = pt; wish = null; store('luna_stats', stats); store('luna_pets', pets); }", keep)
        await home(pg)

@test
async def rootha_says(pg, mode):
    await pg.click("[data-go=says]"); await pg.click("#saysPlay"); await pg.wait_for_timeout(3500)
    txt = await pg.inner_text("#saysCmd")
    assert "Listen to Rootha" not in txt, "Rootha Says never advanced"
    await home(pg); assert await pg.evaluate("!saysOn"), "Rootha Says kept running"

@test
async def rootha_says_rocket(pg, mode):
    # 🚀 Rocket: two moves in a row, in order.
    keep = await pg.evaluate("JSON.stringify(stats.big || null)")
    try:
        await pg.evaluate("delete stats.big; window.__say = say; window.__said = []; say = (t, cb) => { __said.push(t); __say(t, cb); }; true")
        await pg.click("[data-go=says]")
        assert "tap the rocket" in await pg.evaluate("__said.at(-1)"), "intro doesn't invite her to the rocket"
        await pg.click("#rocketBtn")
        intro = await pg.evaluate("__said.at(-1)")
        assert intro.startswith("Rocket!") and "Two moves" in intro, f"rocket intro doesn't say what to do: {intro}"
        await pg.click("#saysPlay")
        await pg.wait_for_function("__said.some(t => t.includes(', then ') && !t.startsWith('Rocket'))", timeout=8000)
        spoken = await pg.evaluate("__said.find(t => t.includes(', then ') && !t.startsWith('Rocket'))")
        moves = await pg.evaluate("t => MOVES.filter(m => t.includes(m[1])).sort((a, b) => t.indexOf(a[1]) - t.indexOf(b[1])).map(m => m[0])", spoken)
        assert len(moves) == 2 and "irst " in spoken, f"not two moves in order: {spoken}"
        assert await pg.locator("#saysCmd .emo").inner_text() == " ➡️ ".join(moves), "the pictures don't show the two moves in order"
        assert await pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "two moves scroll sideways"
        await pg.click("#rocketBtn")
        assert await pg.evaluate("!saysOn") and await pg.inner_text("#saysPlay") == "Start ▶", "turning the rocket off didn't start the game afresh"
        assert "➡️" not in await pg.inner_text("#saysCmd"), "the old two moves stayed on screen"
        await pg.evaluate("__said.length = 0"); await pg.click("#saysPlay")
        await pg.wait_for_function("document.querySelector('#saysCmd .emo').textContent !== '🗣️'", timeout=8000)
        assert await pg.evaluate("__said.every(t => !t.includes(', then '))"), "two moves with the rocket off"
    finally:
        await pg.evaluate(f"(() => {{ say = window.__say || say; stats.big = {keep} || {{}}; store('luna_stats', stats); }})()")
        await home(pg)


@test
async def rootha_says_dragon(pg, mode):
    # 🐉 Three moves in a row.
    await home(pg)
    keep = await pg.evaluate("JSON.stringify([stats, owned, stars, xp, week])")
    last = lambda: pg.evaluate("__said.at(-1)")
    try:
        await pg.evaluate("""window.__said = []; window.__say = say; say = (t, f) => { __said.push(String(t)); __say(t, f); };
            window.__qc = queueCelebrate; queueCelebrate = () => {}; delete stats.big; delete stats.dragon; delete stats.dwins;
            stats.rocket = { ...stats.rocket, says: 3 }; true""")
        await pg.click("[data-go=says]")
        await dismiss(pg); await pg.click("#rocketBtn")
        assert "tap the dragon" in await last(), f"no dragon invite: {await last()}"
        await dismiss(pg); await pg.click("#rocketBtn")
        line = await last()
        assert await pg.evaluate("dragonOn('says') && rocketOn('says')") and line.startswith("Dragon") and "tap the" not in line.split("!")[0], f"dragon intro: {line!r}"
        assert "Three moves" in line, line
        await pg.evaluate("__said.length = 0"); await pg.click("#saysPlay")
        await pg.wait_for_function("__said.some(t => t.includes(', then '))", timeout=8000)
        spoken = await pg.evaluate("__said.find(t => t.includes(', then '))")
        moves = await pg.evaluate("t => MOVES.filter(m => t.includes(m[1])).sort((a, b) => t.indexOf(a[1]) - t.indexOf(b[1])).map(m => m[0])", spoken)
        assert len(moves) == 3 and "irst " in spoken, f"not three moves in order: {spoken}"
        assert await pg.locator("#saysCmd .emo").inner_text() == " ➡️ ".join(moves), "the pictures don't show the three moves in order"
        await pg.set_viewport_size({"width": 360, "height": 800})
        assert await pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "three moves scroll sideways"
        await pg.set_viewport_size({"width": 400, "height": 860})
        await dismiss(pg); await pg.click("#rocketBtn")
        assert await pg.evaluate("!saysOn") and "➡️" not in await pg.inner_text("#saysCmd"), "dragon off didn't start the game afresh"
    finally:
        await pg.evaluate("""k => { const [st, ow, s, x, wk] = JSON.parse(k); say = window.__say || say; queueCelebrate = window.__qc || queueCelebrate;
            Object.keys(stats).forEach(i => delete stats[i]); Object.assign(stats, st); store('luna_stats', stats);
            Object.keys(owned).forEach(i => delete owned[i]); Object.assign(owned, ow); store('luna_owned', owned);
            Object.assign(week, wk); store('luna_week', week);
            stars = s; xp = x; store('luna_stars', s); store('luna_xp', x); renderStars(); renderBrushes(); renderAccRow(); }""", keep)
        await home(pg)

@test
async def story_time(pg, mode):
    if mode != "web": return
    await pg.click("[data-go=story]")
    assert await pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "story picker scrolls sideways"
    await pg.click("#storyGo"); await pg.wait_for_timeout(500)
    assert await pg.inner_text("#storyTitle") == "The Purple Parade", "story not shown"
    assert "Characters:" in await pg.evaluate("window.__prompt"), "story prompt missing characters"
    await home(pg)

@test
async def art_studio(pg, mode):
    await pg.click("[data-go=studio]"); n0 = await pg.evaluate("drawings.length")
    await pg.click("#stNew"); box = await pg.locator("#pCanvas").bounding_box()
    await pg.mouse.move(box["x"] + 50, box["y"] + 50); await pg.mouse.down(); await pg.mouse.move(box["x"] + 150, box["y"] + 150, steps=6); await pg.mouse.up()
    await pg.click("#pDone"); await pg.click("#celOk")
    assert await pg.evaluate("drawings.length") == n0 + 1, "drawing not saved to gallery"
    assert await pg.locator("#stGallery .bk").count() == n0 + 1, "gallery not updated"
    await home(pg)

@test
async def coloring_pages(pg, mode):
    # Art Studio coloring pages: pick a line drawing, 🪣 fill stops at the lines, and the saved painting keeps the lines.
    await pg.click("[data-go=studio]"); n0 = await pg.evaluate("drawings.length")
    await pg.click("#stColor"); pages = pg.locator("#stPages button")
    assert await pages.count() >= 6, "not enough coloring pages"
    bb = await pages.first.bounding_box(); assert bb["height"] >= 52 and bb["width"] >= 52, f"page button too small ({bb})"
    await pages.nth(0).click()
    assert await pg.is_visible("#paint") and await pg.is_visible("#pLines"), "coloring page didn't open with its lines"
    await pg.click("[data-tool=fill]"); await pg.click("#pColors .sw >> nth=4")
    box = await pg.locator("#pCanvas").bounding_box()
    await pg.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] * 400 / 720)
    px_ = "(x, y) => Array.from(pc.getContext('2d').getImageData(x, y, 1, 1).data)"
    assert await pg.evaluate(f"({px_})(480, 400)") == [239, 90, 49, 255], "fill didn't color the shape"
    assert (await pg.evaluate(f"({px_})(20, 20)"))[3] == 0, "fill leaked past the lines"
    await pg.click("#pDone"); await pg.click("#celOk")
    assert await pg.evaluate("drawings.length") == n0 + 1, "colored page not saved"
    dark = await pg.evaluate("""new Promise(r => { const im = new Image(); im.onload = () => { const c = document.createElement('canvas'); c.width = 640; c.height = 480;
        const x = c.getContext('2d'); x.drawImage(im, 0, 0); const d = x.getImageData(320, 267, 1, 200).data; let n = 0;
        for (let i = 0; i < d.length; i += 4) if (d[i] < 90 && d[i + 1] < 90 && d[i + 2] < 90) n++; r(n); }; im.src = drawings[drawings.length - 1].img; })""")
    assert dark > 0, "saved painting lost the coloring page lines"
    await pg.click("#stNew")
    assert not await pg.is_visible("#pLines"), "lines stayed on a blank painting"
    await pg.click("#pCancel"); await home(pg)

@test
async def creature_coloring(pg, mode):
    # A creature she drew becomes a coloring page: its edges turn into lines the 🪣 fill stops at.
    await pg.evaluate("""(() => { const c = document.createElement('canvas'); c.width = 480; c.height = 360; const x = c.getContext('2d');
        x.fillStyle = '#fff'; x.fillRect(0, 0, 480, 360); x.fillStyle = '#7C4DFF'; x.beginPath(); x.arc(240, 180, 120, 0, 7); x.fill();
        const n = document.createElement('canvas'); n.width = 480; n.height = 360; const nx = n.getContext('2d');
        for (let i = 0; i < 4000; i++){ nx.fillStyle = `hsl(${i * 37 % 360},80%,${30 + i % 40}%)`; nx.fillRect(i * 13 % 480, i * 7 % 360, 9, 9); }
        const pet = (id, name, art) => ({ id, kind: pets[0] ? pets[0].kind : KINDS[0].id, color: 'U', p: 1, t: 1, power: '', acc: 'none', name, art });
        pets = pets.concat([pet('colorme', 'Puffball', c.toDataURL('image/jpeg', 0.72)), pet('busy', 'Confetti', n.toDataURL('image/jpeg', 0.72))]);
        store('luna_pets', pets); })(); true""")
    await pg.click("[data-go=studio]"); await pg.click("#stColor")
    mine = pg.locator("#stPages button[aria-label=Puffball]")
    assert await mine.count() == 1, "her drawn creature isn't a coloring page"
    await pg.wait_for_function("document.querySelector('#stPages button[aria-label=Puffball] img').complete && document.querySelector('#stPages button[aria-label=Puffball] img').naturalWidth > 0")
    await pg.wait_for_function("!document.querySelector('#stPages button[aria-label=Confetti]')")  # too busy to color: left out
    await mine.click()
    assert "Puffball" in await pg.inner_text("#pTitle"), "title doesn't name her creature"
    await pg.wait_for_function("pWall && pWall.some(v => v)")
    box = await pg.locator("#pCanvas").bounding_box()
    await pg.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    px_ = "(x, y) => Array.from(pc.getContext('2d').getImageData(x, y, 1, 1).data)"
    assert (await pg.evaluate(f"({px_})(480, 360)"))[3] == 255, "fill didn't color inside her creature"
    assert (await pg.evaluate(f"({px_})(20, 20)"))[3] == 0, "fill leaked past her creature's outline"
    await pg.click("#pCancel"); await pg.click("#askNo")
    assert not await pg.is_visible("#paint"), "cancel didn't close the coloring page"
    await pg.evaluate("pets = pets.filter(p => !['colorme', 'busy'].includes(p.id)); store('luna_pets', pets); true"); await home(pg)

@test
async def game_night(pg, mode):
    await pg.click("[data-go=night]")
    if await pg.is_visible("#ntStart"): await pg.click("#ntStart")
    l0 = await pg.evaluate("night.players[0].life")
    await pg.click("#ntBoard .nt-p >> nth=0 >> .tap >> nth=0"); await pg.click("#ntBoard .nt-p >> nth=0 >> .five button >> nth=1")
    assert await pg.evaluate("night.players[0].life") == l0 + 4, "life math wrong"
    await pg.click("[data-roll='20']"); assert "🎲" in await pg.inner_text("#ntRoll")
    await dismiss(pg)  # a natural 20 (1 in 20) finds the "Lucky twenty" secret and opens a celebration
    await home(pg)

@test
async def game_night_quiet_after_leaving(pg, mode):
    # The life total is said 1.3 s after the last tap. Once she has left Game Night it must not talk over the next game.
    keep = await pg.evaluate("[JSON.stringify(night), localStorage.getItem('luna_night')]")
    try:
        await pg.evaluate("window.__said = []; window.__say = say; say = (t, f) => { __said.push(String(t)); __say(t, f); }; true")
        await pg.click("[data-go=night]")
        if await pg.is_visible("#ntStart"): await pg.click("#ntStart")
        plus = pg.locator("#ntBoard .nt-p >> nth=0 >> .tap >> nth=1")
        line = "(n => `${night.players[0].name}, ${night.players[0].life}.`)()"
        await plus.click(); await pg.wait_for_function(f"__said.includes({line})", timeout=5000)  # still there: it is said
        await plus.click(); await home(pg)
        late = await pg.evaluate(line); await pg.wait_for_timeout(1800)
        assert late not in await pg.evaluate("__said"), f"Game Night still talks after she left: {late}"
        await pg.evaluate("go('night')"); assert await pg.inner_text("#ntBoard .nt-p >> nth=0 >> .delta") == "", "the +1 is still on the board"
    finally:
        await pg.evaluate("k => { say = window.__say || say; const o = JSON.parse(k[0]); Object.keys(night).forEach(i => delete night[i]); Object.assign(night, o); if (k[1] === null) localStorage.removeItem('luna_night'); else localStorage.setItem('luna_night', k[1]); }", keep)
        await home(pg)

@test
async def spell_words(pg, mode):
    # First reading: a picture and a spoken word, tap letter tiles to spell it. Level 1 shows faint letters to match.
    keep = await pg.evaluate("JSON.stringify([stats.gxp || null, stars, xp])")
    async def said(): return await pg.evaluate("__said.at(-1)")
    async def ghosts(): return await pg.locator("#wSlots .wslot .ghost").count()
    async def wrong():  # a tile whose letter isn't the next one
        i = await pg.evaluate("[...document.querySelectorAll('#wTiles .wtile')].findIndex(b => !b.disabled && b.dataset.c !== wd.word[wd.pos])")
        if i >= 0: await pg.locator("#wTiles .wtile").nth(i).click()
        return i >= 0
    async def spell():
        for c in await pg.evaluate("wd.word.slice(wd.pos)"): await pg.locator(f'#wTiles .wtile[data-c="{c}"]:not([disabled])').first.click()
    async def level(xp):
        await pg.evaluate(f"go('home', true); stats.gxp = {{ words: {xp} }}; celebQueue.length = 0; go('words')")
    try:
        # pickDay stores an index into PICKS, so a new game may only be added after the old entries
        assert await pg.evaluate("PICKS.indexOf('school') === 10 && PICKS.indexOf('studio') === 11 && PICKS.indexOf('words') > 11"), "stored picks would change meaning"
        await pg.evaluate("delete stats.gxp; window.__say = say; window.__said = []; say = (t, f) => { __said.push(t); __say(t, f); }; true")
        await pg.click("[data-go=words]")
        word = await pg.evaluate("wd.word")
        assert len(word) == 3 and word in (await said()).lower(), f"the word isn't spoken: {await said()}"
        assert await ghosts() == 3, "level 1 should show faint letters to match"
        for sel in ("#wPic", "#wTiles .wtile"):
            bb = await pg.locator(sel).first.bounding_box(); assert bb["height"] >= 52 and bb["width"] >= 52, f"{sel} too small ({bb})"
        assert await wrong() and "try again" in (await said()).lower(), "a wrong letter doesn't say try again"
        assert await pg.evaluate("wd.pos") == 0, "a wrong letter was placed"
        s0 = await pg.evaluate("stars"); await spell()
        assert await pg.evaluate("stars") > s0, "no star for spelling the word"
        assert word in (await said()).lower() and await pg.is_visible("#wNext"), "finished word isn't read out with a Next button"
        await dismiss(pg); await pg.click("#wNext")
        assert await pg.evaluate("wd.word") != word and await pg.evaluate("wd.pos") == 0, "Next didn't bring a new word"
        await level(10)
        assert await ghosts() == 0, "level 2 still shows the letters"
        for _ in range(2): assert await wrong(), "no wrong tile to tap"
        assert await ghosts() == 1, "two misses should bring a faint hint, so she is never stuck"
        await level(50)
        assert await pg.evaluate("wd.word.length") == 4, "level 4 should use longer words"
        assert await pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "words screen scrolls sideways"
    finally:
        await pg.evaluate(f"(() => {{ const [gxp, s, x] = {keep}; say = window.__say || say; celebQueue.length = 0; stats.gxp = gxp || {{}}; stars = s; xp = x; store('luna_stats', stats); store('luna_stars', s); store('luna_xp', x); renderStars(); }})()")
        await home(pg)

@test
async def spell_words_dragon(pg, mode):
    # 🐉: spell a four-letter word by ear, a dragon hides the picture; two misses bring the picture and a faint letter.
    keep = await pg.evaluate("JSON.stringify([stats, owned, stars, xp])")
    try:
        await pg.evaluate("delete stats.dragon; delete stats.gxp; window.__said = []; window.__say = say; say = (t, f) => { __said.push(String(t)); __say(t, f); }; true")
        await pg.evaluate("go('words', true)")
        assert not await pg.is_visible("#rocketBtn"), "a button before it's earned"
        await pg.evaluate("stats.gxp = { words: 10 }; go('words', true)")
        assert await pg.inner_text("#rocketBtn") == "🐉" and "tap the dragon" in await pg.evaluate("__said.at(-1)")
        await pg.click("#rocketBtn")
        line = await pg.evaluate("__said.at(-1)")
        assert line.startswith("Dragon level!") and await pg.evaluate("wd.word in WORDS4"), line
        assert await pg.inner_text("#wPic") == "🐉" and await pg.locator("#wSlots .ghost").count() == 0, "the answer is showing"
        assert "dragon" in await pg.inner_text("#wHint"), "the hint still talks about a picture"
        for _ in range(2):
            i = await pg.evaluate("[...document.querySelectorAll('#wTiles .wtile')].findIndex(b => b.dataset.c !== wd.word[0])")
            await pg.locator("#wTiles .wtile").nth(i).click()
        assert await pg.evaluate("document.getElementById('wPic').textContent === WORDS4[wd.word]") and await pg.locator("#wSlots .ghost").count() == 1, "no help after two misses"
        for _ in range(4):
            i = await pg.evaluate("[...document.querySelectorAll('#wTiles .wtile')].findIndex(b => !b.disabled && b.dataset.c === wd.word[wd.pos])")
            await pg.locator("#wTiles .wtile").nth(i).click()
        assert await pg.evaluate("stats.dwins && stats.dwins.words") == 1, "no dragon win"
    finally:
        await pg.evaluate("""k => { const [st, ow, s, x] = JSON.parse(k); say = window.__say || say; celebQueue.length = 0;
            Object.keys(stats).forEach(i => delete stats[i]); Object.assign(stats, st); store('luna_stats', stats);
            Object.keys(owned).forEach(i => delete owned[i]); Object.assign(owned, ow); store('luna_owned', owned);
            stars = s; xp = x; store('luna_stars', s); store('luna_xp', x); renderStars(); }""", keep)
        await home(pg)

@test
async def spellbook_print_and_backup(pg, mode):
    await pg.click("[data-go=book]"); await pg.wait_for_timeout(200)
    await pg.click("#printBtn"); await pg.wait_for_timeout(2500)
    await pg.click("#bkSave"); await pg.wait_for_timeout(400)
    if mode == "web":
        names = [s["filename"] for s in await pg.evaluate("window.__saved")]
    else:
        names = [c["saved"] for c in await pg.evaluate("window.__calls") if isinstance(c, dict) and "saved" in c]
    assert any(n.endswith(".pdf") for n in names), f"no PDF saved ({names})"
    assert any(n.endswith(".json") for n in names), f"no backup saved ({names})"
    await home(pg)

@test
async def sweep_book(pg, mode):
    # My Spellbook: a cast card opens big, an uncast one gives a hint; a creature can be heard, changed, and put in a story.
    async with fresh(pg, mode) as pg:
        await pg.evaluate("cast['Goldspan Dragon'] = 2; go('book', true); window.__said = []; const s = say; say = (t, f) => { __said.push(String(t)); s(t, f); }; true")
        await pg.click("#cardBook .bk.locked >> nth=0"); assert "unlock" in await pg.evaluate("__said.at(-1)"), "no hint for a locked card"
        await pg.click("#cardBook .bk:not(.locked) >> nth=0"); assert await pg.is_visible("#viewer"), "a cast card didn't open"
        await snap(pg, mode, "book-card"); await pg.click("#vClose")
        for i in range(await pg.locator("#secrets button").count()):
            await pg.click(f"#secrets button >> nth={i}"); assert "hint" in await pg.evaluate("__said.at(-1)"), "a secret button gave no hint"
        await pg.click("#petBook .bk >> nth=0"); assert await pg.is_visible("#petModal"), "creature card didn't open"
        await snap(pg, mode, "book-creature")
        await pg.click("#pmSay"); assert "Power" in await pg.evaluate("__said.at(-1)"), "creature not read aloud"
        await pg.click("#pmClose"); assert not await pg.is_visible("#petModal")
        await pg.click("#petBook .bk >> nth=0"); n = await pg.evaluate("pets.length"); old = await pg.evaluate("modalPet.p")
        await pg.click("#pmEdit"); assert await pg.evaluate("current") == "maker" and await pg.is_visible("#cancelEdit"), "Change didn't open the maker"
        await pg.click("[data-st=p][data-d='1']"); await pg.click("#savePet"); await pg.click("#celOk")
        assert await pg.evaluate("pets.length") == n and await pg.evaluate("Math.max(...pets.map(p => p.p))") >= old + 1, "the change wasn't saved"
        if mode == "android": return  # Story needs the Spell Car server there (cloud_story covers it)
        await pg.evaluate("go('book', true)"); await pg.click("#petBook .bk >> nth=0"); await pg.click("#pmStory")
        assert await pg.evaluate("current === 'story' && storyWho[0].startsWith('pet:')"), "Story didn't open with her creature"
        await snap(pg, mode, "book-story")

@test
async def back_button(pg, mode):
    await pg.click("[data-go=memory]")
    assert await pg.evaluate("window.__back()") == "stay" and await pg.evaluate("current") == "home"
    assert await pg.evaluate("window.__back()") == "exit"

@test
async def android_tts_bridge(pg, mode):
    if mode != "android": return
    await pg.evaluate("window.__ttsReady && window.__ttsReady()")
    await pg.click(".grownup summary"); await pg.select_option("#voiceSel", "en-gb-b"); await pg.click("#voiceTest")
    spoken = [c for c in await pg.evaluate("window.__calls") if isinstance(c, dict) and "t" in c]
    assert spoken and spoken[-1]["v"] == "en-gb-b", "voice choice not passed to native TTS"
    assert await pg.evaluate("document.fonts.check('700 20px Fredoka')"), "bundled font not loaded"

@test
async def bubbles_speed(pg, mode):
    await pg.click("[data-go=bubbles]")
    await pg.click("[data-bspeed=slow]")
    assert await pg.evaluate("load('luna_bubspeed', 'normal')") == "slow", "speed not saved"
    await pg.wait_for_timeout(1300)
    ds = await pg.evaluate("[...document.querySelectorAll('.bub')].map(b => parseFloat(b.style.getPropertyValue('--d')))")
    assert ds and min(ds) >= 9, f"slow bubbles too fast: {ds}"
    await pg.click("[data-bspeed=normal]"); await home(pg)

@test
async def quiet_car_mode(pg, mode):
    await pg.evaluate("document.querySelector('.grownup').open = true")
    await pg.click("[data-quiet='1']")
    n0 = await pg.evaluate("tonesPlayed"); await pg.evaluate("chime(); boop(); plink('U')")
    assert await pg.evaluate("tonesPlayed") == n0, "chimes played in quiet car mode"
    await pg.click("[data-quiet='0']"); await pg.evaluate("chime()")
    assert await pg.evaluate("tonesPlayed") > n0, "chimes not restored"

@test
async def game_night_turns(pg, mode):
    await pg.click("[data-go=night]")
    if await pg.is_visible("#ntStart"): await pg.click("#ntStart")
    await pg.click("#ntNextTurn"); t1 = await pg.evaluate("night.turn")
    name = await pg.evaluate("night.players[night.turn].name")
    assert name in await pg.inner_text("#ntBanner"), "banner doesn't name the player"
    w = await pg.evaluate("[document.getElementById('ntWho').offsetWidth, document.getElementById('ntBanner').offsetWidth]")
    assert w[0] > w[1] * 0.8, f"turn banner text is squashed ({w})"
    assert await pg.locator(".nt-p.turn").count() == 1, "current player not highlighted"
    s0 = await pg.evaluate("night.step"); await pg.click("#ntNextStep")
    assert await pg.evaluate("night.step") == s0 + 1, "step didn't advance"
    await pg.click("#ntNextTurn")
    assert await pg.evaluate("night.turn") != t1 and await pg.evaluate("night.step") == 0, "turn didn't pass"
    await home(pg)

@test
async def game_night_steps(pg, mode):
    # The turn helper works without reading: big picture step buttons, tap one to hear it, the banner wears the
    # player's colour, "Next turn" glows on Done, and with "Face each other" the banner turns toward whoever is playing.
    await pg.evaluate("night.players = null; night.count = 2; night.flip = false; saveNight(); window.__said = []; window.__say = say; say = (t, f) => { __said.push(t); __say(t, f); }; true")
    await pg.click("[data-go=night]"); await pg.click("#ntStart"); await pg.click("#ntNextTurn")
    steps = pg.locator("#ntSteps button")
    assert await steps.count() == 6, "turn steps aren't buttons"
    for i in range(6):
        bb = await steps.nth(i).bounding_box()
        assert bb["height"] >= 52 and bb["width"] >= 52, f"step {i} is too small to tap ({bb})"
        assert (await steps.nth(i).inner_text()).strip()[0] not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ", f"step {i} has no picture"
    await pg.wait_for_timeout(400)  # the banner colour fades in
    who = await pg.evaluate("(() => { const c = document.createElement('i'); c.style.color = NT_COLORS[night.turn]; document.body.appendChild(c); const want = getComputedStyle(c).color; c.remove(); return [getComputedStyle(document.getElementById('ntWho')).backgroundColor, want]; })()")
    assert who[0] == who[1], f"banner isn't in the player's colour ({who})"
    await steps.nth(4).click()
    assert await pg.evaluate("night.step") == 4, "tapping a step didn't jump to it"
    assert "Attack" in (await pg.evaluate("__said"))[-1], "tapped step wasn't read aloud"
    assert await pg.locator("#ntSteps button.now").count() == 1 and "now" in (await steps.nth(4).get_attribute("class")), "tapped step not lit"
    assert not await pg.evaluate("ntNextTurn.classList.contains('go')"), "Next turn glows too early"
    await pg.click("#ntNextStep")
    assert await pg.evaluate("ntNextTurn.classList.contains('go')"), "Next turn doesn't glow on Done"
    await pg.click("#ntFlip")
    for _ in range(2):
        t = await pg.evaluate("night.turn")
        assert await pg.evaluate("ntBanner.classList.contains('flip')") == (t == 0), f"banner doesn't face player {t}"
        await pg.click("#ntNextTurn", force=True)  # it pulses while glowing, so it never "settles"
    assert not await pg.evaluate("ntNextTurn.classList.contains('go')"), "glow stuck after the turn passed"
    await pg.click("#ntFlip"); await pg.evaluate("say = __say; true")
    await home(pg)

@test
async def sweep_night(pg, mode):
    # Game Night for four at Commander life: names, dice, coin, who goes first, running out of life, and it survives a restart.
    async with fresh(pg, mode) as pg:
        await pg.click("[data-go=night]"); await pg.click("#ntCount button >> nth=2"); await pg.click("#ntLife button >> nth=1")
        await pg.fill("#ntNames input >> nth=2", "Nana"); await pg.click("#ntStart")
        assert await pg.evaluate("night.players.map(p => p.life).join()") == "40,40,40,40" and await pg.evaluate("night.players[2].name") == "Nana"
        await pg.click('[data-roll="6"]'); assert "🎲" in await pg.inner_text("#ntRoll")
        await pg.click("#ntCoin"); assert "🪙" in await pg.inner_text("#ntRoll")
        await pg.click("#ntFirst"); await pg.wait_for_function("night.turn != null", timeout=8000)
        assert "goes first" in await pg.inner_text("#ntRoll") or "👑" in await pg.inner_text("#ntRoll"), "no first player"
        for _ in range(8): await pg.click("#ntBoard .nt-p >> nth=1 >> .five button >> nth=0")
        assert await pg.evaluate("night.players[1].life") == 0 and "💤" in await pg.inner_text("#ntBoard .nt-p >> nth=1"), "out of life not shown"
        for _ in range(4):
            await pg.click("#ntNextTurn", force=True); assert await pg.evaluate("night.turn") != 1, "a player who is out still got a turn"
        await snap(pg, mode, "night-four")
        saved = await pg.evaluate(SAVED)
    async with fresh(pg, mode, saved=saved) as pg:  # a restart
        await pg.click("[data-go=night]"); assert await pg.is_visible("#ntGame") and await pg.evaluate("night.players && night.players[2].name") == "Nana", f"game lost after a restart: {await pg.evaluate('[JSON.stringify(night), localStorage.getItem(\"luna_night\"), current]')}"

@test
async def level_up(pg, mode):
    await pg.evaluate("window.__quietCelebrations = false; xp = 14; stars = 0; addStar()")
    await pg.wait_for_function("!document.getElementById('celebrate').classList.contains('hidden')", timeout=3000)
    assert "Level 2" in await pg.inner_text("#celTitle"), "no level-up celebration"
    assert await pg.evaluate("stars") == 6 and await pg.evaluate("xp") == 15, "level-up bonus wrong"
    assert "Spark Student" in await pg.inner_text("#lvlLine"), "home level line not updated"
    await pg.evaluate("window.__quietCelebrations = true"); await dismiss(pg)

@test
async def sweep_ladder(pg, mode):
    # All ten wizard levels and all sixteen stickers, one star at a time.
    async with fresh(pg, mode) as pg:
        got = await pg.evaluate("""(() => { window.__quietCelebrations = false; const out = [], real = queueCelebrate;
            queueCelebrate = o => out.push(o.title); xp = 0; stars = 0; while (xp < LEVELS[LEVELS.length - 1][0]) addStar(1); queueCelebrate = real; return out; })()""")
        ups = [t for t in got if t.startswith("Level ")]
        assert [int(t.split()[1].rstrip(":")) for t in ups] == list(range(2, 11)), f"level celebrations: {ups}"
        assert got.count("New sticker!") >= 16, "stickers missing"
        assert "top level" in await pg.evaluate("go('home', true); $('lvlLine').textContent"), "the top level isn't shown"
        await snap(pg, mode, "reward-top-level")
        await pg.evaluate("go('book', true)")
        assert await pg.locator("#stickers .stk:not(.empty)").count() == await pg.evaluate("Math.floor(xp / 10)") and await pg.evaluate("scEarned()") == 16, "not every sticker earned"
        await snap(pg, mode, "reward-stickers")

@test
async def star_shop(pg, mode):
    await pg.evaluate("stars = 100; xp = Math.max(xp, 100); renderStars()")
    await pg.click("[data-go=maker]")
    assert await pg.locator('#kindRow .pick.locked[data-k="fox"]').count() == 1, "fox should start locked"
    await pg.evaluate("go('shop', true)")
    await pg.click('[data-item="kind:fox"] button'); assert await pg.evaluate("!owned['kind:fox']"), "one tap shouldn't buy"
    await pg.click('[data-item="kind:fox"] button', force=True)
    assert await pg.evaluate("!!owned['kind:fox'] && stars === 85"), "fox not bought"
    await dismiss(pg)
    await pg.click('[data-item="theme:rainbow"] button'); await pg.click('[data-item="theme:rainbow"] button', force=True); await dismiss(pg)
    assert await pg.evaluate("document.body.classList.contains('theme-rainbow')"), "theme not applied"
    await pg.click('[data-item="theme:night"] button')
    assert await pg.evaluate("!document.body.classList.contains('theme-rainbow')"), "couldn't switch back to night"
    await pg.click('[data-item="brush:unicorn"] button'); await pg.click('[data-item="brush:unicorn"] button', force=True); await dismiss(pg)
    lv = await pg.evaluate("levelFor(xp)")
    await pg.evaluate("go('maker', true)")
    assert await pg.locator('#kindRow .pick.locked[data-k="fox"]').count() == 0, "fox still locked after buying"
    assert await pg.evaluate("levelFor(xp)") == lv, "shopping changed the level"
    assert await pg.locator('.tool[data-tool="emo:🦄"]').count() == 1, "unicorn stamp missing from Art Studio"
    await home(pg)

@test
async def sweep_shop(pg, mode):
    # Buy every item in the Star Shop with two taps, then use it where she would.
    async with fresh(pg, mode) as pg:
        await pg.evaluate("stars = 2000; renderStars(); go('shop', true)")
        items = await pg.evaluate("SHOP.filter(i => i.price > 0 && !shopHidden(i)).map(i => ({ id: i.id, price: i.price }))")
        assert len(items) >= 20, f"the shop looks short: {len(items)}"
        for it in items:
            btn = f'[data-item="{it["id"]}"] button'
            s0 = await pg.evaluate("stars")
            await pg.click(btn); await pg.click(btn, force=True)
            assert await pg.evaluate("i => !!owned[i]", it["id"]) and await pg.evaluate("stars") == s0 - it["price"], f"{it['id']} not bought"
            assert await pg.is_visible("#celebrate"), f"no celebration for {it['id']}"
            await pg.click("#celOk")
        await snap(pg, mode, "shop-all-bought")
        for k in [i["id"][5:] for i in items if i["id"].startswith("kind:")]:
            await pg.evaluate("go('maker', true)"); await pg.click(f'#kindRow [data-k="{k}"]')
            n = await pg.evaluate("pets.length"); await pg.click("#savePet"); await pg.click("#celOk")
            assert await pg.evaluate("pets.length") == n + 1 and await pg.evaluate("pets[pets.length - 1].kind") == k, f"couldn't make a {k}"
        for a in [i["id"][4:] for i in items if i["id"].startswith("acc:")]:
            await pg.evaluate("go('maker', true)"); plain = await pg.evaluate("petImg({ ...draft, acc: 'none' })")
            await pg.click(f'#accRow [data-a="{a}"]')
            assert await pg.evaluate("draft.acc") == a and await pg.evaluate("petImg(draft)") != plain, f"accessory {a} doesn't show"
        await snap(pg, mode, "shop-accessory")
        await pg.evaluate("go('studio', true)"); await pg.click("#stNew")
        for t in ("gold", "emo:🦄", "emo:⭐"):
            await pg.evaluate("px.clearRect(0, 0, pc.width, pc.height); true")
            await pg.click(f'[data-tool="{t}"]'); await stroke(pg)
            assert await pg.evaluate("px.getImageData(0, 0, pc.width, pc.height).data.some(v => v)"), f"{t} doesn't paint"
        await snap(pg, mode, "shop-brushes")
        await pg.evaluate("$('paint').classList.add('hidden'); go('shop', true)")
        for th in [i["id"] for i in items if i["id"].startswith("theme:")]:
            await pg.click(f'[data-item="{th}"] button')
            assert await pg.evaluate("t => theme === t.slice(6) && document.body.classList.contains('theme-' + theme)", th), f"{th} didn't apply"
            await snap(pg, mode, "theme-" + th[6:])
        saved, want = await pg.evaluate(SAVED), await pg.evaluate("theme")
    async with fresh(pg, mode, saved=saved) as pg:  # a restart
        assert await pg.evaluate("l => l.every(i => owned[i.id])", items) and await pg.evaluate("t => theme === t && document.body.classList.contains('theme-' + t)", want), \
            "purchases lost after a restart: " + str(await pg.evaluate("""l => ({ missing: l.filter(i => !owned[i.id]).map(i => i.id), theme, cls: document.body.className,
                saved: Object.keys(localStorage) })""", items)) + f" (theme before: {want!r})"

@test
async def secrets(pg, mode):
    await home(pg)
    for _ in range(7): await pg.click("#roothaImg")
    assert await pg.evaluate("!!eggs.rootha"), "Rootha secret not found"; await dismiss(pg)
    for _ in range(5): await pg.click("#titleSpark")
    assert await pg.evaluate("!!eggs.shower"), "star shower secret not found"; await dismiss(pg)
    await pg.click("[data-go=window]")
    for b in ["#addBlue", "#addRed", "#addBlue", "#addRed", "#addPurple"]: await pg.click(b)
    assert await pg.evaluate("!!eggs.spell"), "secret spell not found"; await dismiss(pg)
    await pg.evaluate("go('night', true)")
    if await pg.is_visible("#ntStart"): await pg.click("#ntStart")
    await pg.evaluate("window.__r = Math.random; Math.random = () => 0.999")
    await pg.click("[data-roll='20']"); await pg.evaluate("Math.random = window.__r")
    assert await pg.evaluate("!!eggs.nat20"), "natural twenty secret not found"; await dismiss(pg)
    await pg.evaluate("go('maker', true); draft.name = 'Luna Moonbeam'; draft.p = 9; draft.t = 9; draft.custom = true; renderMaker()")
    await pg.click("#savePet"); await pg.wait_for_timeout(1500); await dismiss(pg)
    assert await pg.evaluate("!!eggs.luna && !!eggs.mega"), "creature secrets not found"
    await pg.evaluate("go('book', true)")
    assert f"6 of {await pg.evaluate('EGGS.length')}" in await pg.inner_text("#eggCount"), "spellbook secret count wrong"
    await home(pg)

@test
async def spell_echo(pg, mode):
    s0 = await pg.evaluate("stars")
    await pg.click("[data-go=echo]"); await pg.click("#echoGo")
    for n in (1, 2, 3):
        await pg.wait_for_function(f"echo.on && !echo.busy && echo.seq.length === {n}", timeout=12000)
        for k in await pg.evaluate("echo.seq"): await pg.click(f'[data-pad="{k}"]')
    await pg.wait_for_function("echo.seq.length === 4 && !echo.busy", timeout=12000)
    assert await pg.evaluate("stars") >= s0 + 1, "no star after round 3"
    for _ in range(2):
        wrong = await pg.evaluate("['U','R','P','G'].find(k => k !== echo.seq[echo.pos])")
        await pg.click(f'[data-pad="{wrong}"]')
        await pg.wait_for_timeout(200)
        if await pg.evaluate("echo.on"): await pg.wait_for_function("!echo.busy", timeout=12000)
    assert await pg.evaluate("!echo.on") and await pg.is_visible("#echoGo"), "game didn't end after two misses"
    await dismiss(pg); await home(pg)

@test
async def spell_echo_rocket(pg, mode):
    # 🚀 Rocket: copy the colors backwards, starting with two.
    keep = await pg.evaluate("JSON.stringify([stats.big || null, stats.rocket || null, stats.gxp || null, owned, stars, xp, echo.best])")
    try:
        await pg.evaluate("delete stats.big; delete stats.rocket; window.__say = say; window.__said = []; say = (t, cb) => { __said.push(t); __say(t, cb); }; true")
        await pg.click("[data-go=echo]")
        assert "tap the rocket" in await pg.evaluate("__said.at(-1)"), "intro doesn't invite her to the rocket"
        await pg.click("#rocketBtn")
        assert (await pg.evaluate("__said.at(-1)")).startswith("Rocket!") and "backwards" in await pg.evaluate("__said.at(-1)"), "rocket intro doesn't say what to do"
        # switching away and back while a start is pending must not leave a second round running
        await pg.click("#echoGo"); await pg.click("#rocketBtn"); await pg.click("#rocketBtn"); await pg.click("#echoGo")
        await pg.wait_for_timeout(2000)
        await pg.wait_for_function("echo.on && !echo.busy && echo.seq.length === 2", timeout=12000)
        await pg.evaluate("echo.seq = ['U', 'R']")
        await pg.click('[data-pad="U"]')
        assert await pg.evaluate("echo.misses") == 1, "copying forwards was accepted with the rocket on"
        await pg.wait_for_function("!echo.busy", timeout=12000)
        for k in ("R", "U"): await pg.click(f'[data-pad="{k}"]')
        assert await pg.evaluate("stats.rocket && stats.rocket.echo") == 1, "no rocket win for copying backwards"
        await pg.wait_for_function("echo.seq.length === 3 && !echo.busy", timeout=12000)
        await pg.evaluate("celebQueue.length = 0")
        await pg.click("#rocketBtn")
        assert await pg.evaluate("!echo.on && !echo.seq.length") and await pg.is_visible("#echoGo"), "turning the rocket off didn't start the game afresh"
    finally:
        await pg.evaluate(f"""(() => {{ const [big, rk, gxp, o, s, x, b] = {keep}; say = window.__say || say; celebQueue.length = 0;
            stats.big = big || {{}}; stats.rocket = rk || {{}}; stats.gxp = gxp || {{}}; owned = o; stars = s; xp = x; echo.best = b;
            store('luna_stats', stats); store('luna_owned', owned); store('luna_stars', stars); store('luna_xp', xp); store('luna_echo_best', b); renderStars(); }})()""")
        await home(pg)

@test
async def spell_echo_dragon(pg, mode):
    # 🐉: backwards, and leave out the gold ones. Starts with three colors, one of them gold.
    keep = await pg.evaluate("JSON.stringify([stats, owned, stars, xp, echo.best, week])")
    try:
        await pg.evaluate("delete stats.big; delete stats.dragon; stats.rocket = { echo: 3 }; window.__say = say; window.__said = []; say = (t, cb) => { __said.push(String(t)); __say(t, cb); }; true")
        await pg.click("[data-go=echo]"); await pg.click("#rocketBtn")
        assert "tap the dragon" in await pg.evaluate("__said.at(-1)"), "no dragon invite"
        assert await pg.locator('[data-pad="G"].skip').count() == 0
        await pg.click("#rocketBtn")
        line = await pg.evaluate("__said.at(-1)")
        assert line.startswith("Dragon level!") and "gold" in line, line
        assert await pg.locator('[data-pad="G"].skip').count() == 1, "gold isn't marked"
        await pg.click("#echoGo")
        await pg.wait_for_function("echo.on && !echo.busy && echo.seq.length === 3", timeout=15000)
        assert await pg.evaluate("echo.seq.includes('G') && echo.seq.some(k => k !== 'G')"), "nothing to skip, or nothing to tap"
        await pg.evaluate("echo.seq = ['U', 'G', 'R']")
        await pg.click('[data-pad="R"]'); await pg.click('[data-pad="G"]')
        assert await pg.evaluate("echo.misses") == 1, "gold was accepted"
        line = await pg.evaluate("__said.at(-1)"); assert "try again" in line.lower() and "skip the gold" in line, f"nobody tells her why gold is wrong: {line}"
        await pg.wait_for_function("!echo.busy", timeout=12000)
        for k in ("R", "U"): await pg.click(f'[data-pad="{k}"]')
        assert await pg.evaluate("stats.dwins && stats.dwins.echo") == 1, "skipping gold backwards didn't win"
    finally:
        await pg.evaluate("""k => { const [st, ow, s, x, b, wk] = JSON.parse(k); say = window.__say || say; echoStop(); celebQueue.length = 0;
            Object.keys(stats).forEach(i => delete stats[i]); Object.assign(stats, st); store('luna_stats', stats);
            Object.keys(owned).forEach(i => delete owned[i]); Object.assign(owned, ow); store('luna_owned', owned); Object.assign(week, wk); store('luna_week', week);
            stars = s; xp = x; echo.best = b; store('luna_stars', s); store('luna_xp', x); store('luna_echo_best', b); renderStars(); }""", keep)
        await home(pg)

@test
async def echo_early_taps(pg, mode):
    # A pad tapped after Start but before the first colors play just lights up: it's never a mistake, at any level.
    await home(pg)
    keep = await pg.evaluate("JSON.stringify([stats, stars, xp])")
    try:
        for xp0 in (0, 100):
            await pg.evaluate(f"go('home', true); stats.big = {{}}; stats.gxp = {{ echo: {xp0} }}; go('echo', true)")
            # all in one go, so the taps land inside the start delay however slow the machine is
            await pg.evaluate("$('echoGo').click(); for (const b of [...document.querySelectorAll('[data-pad]')].slice(0, 2)) b.click(); true")
            got =await pg.evaluate("[echo.on, echo.misses, echo.pos]")
            assert got == [True, 0, 0], f"level xp {xp0}: an early tap was counted [on, misses, pos] = {got}"
            await pg.wait_for_function("echo.on && !echo.busy && echo.seq.length > 0 && echo.pos === 0", timeout=20000)
    finally:
        await pg.evaluate("k => { const [st, s, x] = JSON.parse(k); echoStop(); stats = st; stars = s; xp = x; store('luna_stats', st); store('luna_stars', s); store('luna_xp', x); renderStars(); }", keep)
        await home(pg)

@test
async def faerie_pop(pg, mode):
    s0 = await pg.evaluate("stars")
    await pg.click("[data-go=pop]"); await pg.evaluate("pop.dur = 3000"); await pg.click("#popGo")
    for _ in range(30):
        if not await pg.evaluate("pop.on") and await pg.evaluate("pop.end > 0") and _ > 2: break
        await pg.evaluate("Object.keys(pop.up).forEach(i => popHit(+i))"); await pg.wait_for_timeout(150)
    await pg.wait_for_function("!pop.on", timeout=6000)
    assert await pg.evaluate("stars") >= s0 + 1, "no stars from Faerie Pop"
    assert await pg.is_visible("#celebrate"), "no end-of-round celebration"
    await dismiss(pg); await home(pg)

@test
async def faerie_pop_rocket(pg, mode):
    # 🚀 Catch only the color Rootha calls (blue or red); the call changes halfway. The other color costs nothing.
    await home(pg)
    keep = await pg.evaluate("JSON.stringify([stats, owned, stars, xp, week, pop.best])")
    show = "want => { for (let n = 0; n < 200; n++){ popShow(); const i = Object.keys(pop.up).find(k => (pop.up[k].color === pop.call) === want); if (i !== undefined) return +i; Object.keys(pop.up).forEach(k => { clearTimeout(pop.up[k].t); popHide(+k); }); } return -1; }"
    try:
        await pg.evaluate("window.__said = []; window.__say = say; say = (t, f) => { __said.push(t); __say(t, f); }; delete stats.big")
        await pg.click("[data-go=pop]")
        assert "tap the rocket" in await pg.evaluate("__said.at(-1)"), "no rocket invite when opened"
        assert not await pg.is_visible("#popCall")
        await pg.click("#rocketBtn")
        said = await pg.evaluate("__said.at(-1)")
        assert said.startswith("Rocket!") and "color" in said and "tap the rocket" not in said, f"odd rocket prompt: {said}"
        await pg.click("#popGo"); await pg.evaluate("clearTimeout(pop.timer); pop.timer = setTimeout(() => {}, 0)")
        first = await pg.evaluate("pop.call"); word = {"U": "blue", "R": "red"}[first]
        said = await pg.evaluate("__said.at(-1)")
        assert said.startswith("Rocket!") and word in said, f"the color isn't called: {said}"
        assert word in (await pg.inner_text("#popCall")).lower()
        box = await pg.locator("#popCall").bounding_box(); assert box["height"] >= 52
        await pg.wait_for_timeout(900); await pg.evaluate("popStop(); pop.on = true")
        i = await pg.evaluate(show, False); await pg.evaluate("i => popHit(i)", i)
        assert await pg.evaluate("pop.score") == 0 and "try again" in (await pg.evaluate("__said.at(-1)")).lower(), "the other color counted"
        await pg.evaluate("Object.keys(pop.up).forEach(k => { clearTimeout(pop.up[k].t); popHide(+k); })")
        i = await pg.evaluate(show, True); await pg.evaluate("i => popHit(i)", i)
        assert await pg.evaluate("pop.score") == 1, "the called color didn't count"
        await pg.evaluate("popStop(); $('popGo').click()")
        first = await pg.evaluate("pop.call"); await pg.evaluate("pop.end = Date.now() + pop.dur / 2 - 100")
        await pg.wait_for_function(f"pop.call !== '{first}'", timeout=3000)
        said = await pg.evaluate("__said.at(-1)")
        assert said.startswith("Switch!") and {"U": "red", "R": "blue"}[first] in said, f"the switch isn't called: {said}"
        await pg.evaluate("pop.end = Date.now()"); await pg.wait_for_function("!pop.on", timeout=5000)
        assert await pg.evaluate("stats.rocket.pop") == json.loads(keep)[0].get("rocket", {}).get("pop", 0) + 1, "not a rocket win"
        await dismiss(pg); await pg.click("#rocketBtn")
        assert not await pg.is_visible("#popCall"), "rocket off didn't restore the old game"
    finally:
        await pg.evaluate("""k => { const [st, ow, s, x, wk, best] = JSON.parse(k); if (window.__say) say = window.__say; popStop();
            pop.best = best; store('luna_pop_best', best);
            Object.keys(stats).forEach(i => delete stats[i]); Object.assign(stats, st); store('luna_stats', stats);
            Object.keys(owned).forEach(i => delete owned[i]); Object.assign(owned, ow); store('luna_owned', owned);
            Object.assign(week, wk); store('luna_week', week);
            stars = s; xp = x; store('luna_stars', s); store('luna_xp', x); renderStars(); renderBrushes(); renderAccRow(); }""", keep)
        await home(pg)

@test
async def faerie_pop_color_marker(pg, mode):
    # 🚀 The faerie emoji wears red in every hole, so her color must be on the faerie herself: a ring and a 🔵/🔴 badge.
    await home(pg)
    keep = await pg.evaluate("JSON.stringify(stats)")
    read = """(() => { popStop(); pop.on = true; for (let n = 0; n < 6; n++) popShow();
        const out = Object.keys(pop.up).map(i => { const m = $('popGrid').children[i].querySelector('.popwho [data-c]');
          return { want: pop.up[i].color, got: m && m.dataset.c, badge: m ? m.querySelector('i').textContent : '', ring: m ? getComputedStyle(m).borderTopColor : '',
                   w: m ? m.offsetWidth / $('popGrid').children[i].offsetWidth : 0 }; });
        popStop(); return out; })()"""
    try:
        await pg.evaluate("stats.big = {pop: true}; go('pop', true)")
        ring = {"U": "rgb(21, 101, 192)", "R": "rgb(198, 47, 18)"}; badge = {"U": "🔵", "R": "🔴"}
        for f in await pg.evaluate(read):
            assert f["got"] == f["want"] and f["badge"] == badge[f["want"]] and f["ring"] == ring[f["want"]], f"faerie's color isn't marked: {f}"
            assert f["w"] > 0.7, f"marker too small: {f}"
        await pg.evaluate("stats.big = {}; go('pop', true)")
        assert all(f["got"] is None for f in await pg.evaluate(read)), "rocket off shows a color marker"
    finally:
        await pg.evaluate("k => { popStop(); Object.keys(stats).forEach(i => delete stats[i]); Object.assign(stats, JSON.parse(k)); store('luna_stats', stats); }", keep)
        await home(pg)

@test
async def faerie_pop_wrong_tap_leaves(pg, mode):
    # A faerie of the wrong color still flies away by itself after a tap. If it stayed, wrong taps would fill all nine pools
    # and no new faerie could come. 🚀 and 🐉.
    keep = await pg.evaluate("JSON.stringify(stats)")
    try:
        for dragon in (False, True):
            await pg.evaluate("d => { stats.big = { pop: true }; stats.dragon = { pop: d }; stats.rocket = { pop: 3 }; go('pop', true); }", dragon)
            await pg.click("#popGo"); await pg.evaluate("clearTimeout(pop.timer); popStop(); pop.on = true")
            n = await pg.evaluate("""(() => { for (let n = 0; n < 60; n++) popShow(); window.__hit = [];
                Object.keys(pop.up).forEach(k => { if ((pop.up[k].color === pop.call) === pop.dg){ __hit.push(pop.up[k]); popHit(+k); popHit(+k); } }); return __hit.length; })()""")
            assert n and await pg.evaluate("pop.score") == 0, "no wrong color to tap"
            await pg.wait_for_timeout(1900); left = await pg.evaluate("Object.values(pop.up).filter(u => __hit.includes(u)).length")
            assert left == 0, f"{left} faeries stay forever after a wrong tap (dragon {dragon})"
            await pg.evaluate("popStop()")
    finally:
        await pg.evaluate("k => { popStop(); Object.keys(stats).forEach(i => delete stats[i]); Object.assign(stats, JSON.parse(k)); store('luna_stats', stats); }", keep)
        await home(pg)

@test
async def faerie_pop_dragon(pg, mode):
    # 🐉: a purple faerie joins, and Rootha calls the one color to leave alone. It changes halfway.
    await home(pg)
    keep = await pg.evaluate("JSON.stringify([stats, owned, stars, xp, week, pop.best])")
    clear = "Object.keys(pop.up).forEach(k => { clearTimeout(pop.up[k].t); popHide(+k); })"
    show = "want => { for (let n = 0; n < 300; n++){ popShow(); const i = Object.keys(pop.up).find(k => pop.up[k].color === want); if (i !== undefined) return +i; " + clear + "; } return -1; }"
    try:
        await pg.evaluate("window.__said = []; window.__say = say; say = (t, f) => { __said.push(String(t)); __say(t, f); }; delete stats.big; delete stats.dragon; stats.rocket = { pop: 3 }")
        await pg.click("[data-go=pop]"); await pg.click("#rocketBtn")
        assert "tap the dragon" in await pg.evaluate("__said.at(-1)"), "no dragon invite"
        await pg.click("#rocketBtn")
        line = await pg.evaluate("__said.at(-1)")
        assert line.startswith("Dragon level!") and "leave alone" in line, line
        await pg.click("#popGo"); await pg.evaluate("clearTimeout(pop.timer); pop.timer = setTimeout(() => {}, 0)")
        names = {"U": "blue", "R": "red", "P": "purple"}
        banned = await pg.evaluate("pop.call")
        assert f"not {names[banned]}" in await pg.evaluate("__said.at(-1)"), "the color to leave alone isn't spoken"
        assert f"not {names[banned]}" in (await pg.inner_text("#popCall")).lower() and "🚫" in await pg.inner_text("#popCall")
        await pg.evaluate("popStop(); pop.on = true")
        i = await pg.evaluate(show, banned); await pg.evaluate("i => popHit(i)", i)
        assert await pg.evaluate("pop.score") == 0 and "try again" in (await pg.evaluate("__said.at(-1)")).lower(), "the banned color counted"
        for n, other in enumerate([c for c in "URP" if c != banned], 1):
            await pg.evaluate(clear)
            i = await pg.evaluate(show, other)
            badge = await pg.evaluate("i => $('popGrid').children[i].querySelector('.popwho [data-c] i').textContent", i)
            assert badge == {"U": "🔵", "R": "🔴", "P": "💜"}[other], f"{other} faerie isn't marked: {badge}"
            await pg.evaluate("i => popHit(i)", i)
            assert await pg.evaluate("pop.score") == n, f"{other} should count"
        await pg.evaluate("popStop(); $('popGo').click()")
        first = await pg.evaluate("pop.call"); await pg.evaluate("pop.end = Date.now() + pop.dur / 2 - 100")
        await pg.wait_for_function(f"pop.call !== '{first}'", timeout=3000)
        said = await pg.evaluate("__said.at(-1)")
        assert said.startswith("Switch!") and "not " + names[await pg.evaluate("pop.call")] in said, said
        await pg.evaluate("pop.end = Date.now()"); await pg.wait_for_function("!pop.on", timeout=5000)
        assert await pg.evaluate("stats.dwins.pop") == 1
        await dismiss(pg)
        await pg.set_viewport_size({"width": 360, "height": 800})
        assert await pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "scrolls sideways at 360"
        await pg.click("#rocketBtn")
        assert not await pg.is_visible("#popCall"), "off should be as before"
    finally:
        await pg.set_viewport_size({"width": 400, "height": 860})
        await pg.evaluate("""k => { const [st, ow, s, x, wk, best] = JSON.parse(k); if (window.__say) say = window.__say; popStop(); celebQueue.length = 0;
            pop.best = best; store('luna_pop_best', best);
            Object.keys(stats).forEach(i => delete stats[i]); Object.assign(stats, st); store('luna_stats', stats);
            Object.keys(owned).forEach(i => delete owned[i]); Object.assign(owned, ow); store('luna_owned', owned); Object.assign(week, wk); store('luna_week', week);
            stars = s; xp = x; store('luna_stars', s); store('luna_xp', x); renderStars(); }""", keep)
        await home(pg)

@test
async def magic_fog(pg, mode):
    s0 = await pg.evaluate("stars")
    await pg.click("[data-go=fog]")
    assert "blur" in await pg.evaluate("document.getElementById('fogImg').style.filter"), "picture isn't foggy"
    await pg.evaluate("[...document.querySelectorAll('#fogOpts button')].find(b => b.dataset.name === fog.card.name).click()")
    assert await pg.is_visible("#fogNext") and await pg.evaluate("stars") > s0, "right answer not rewarded"
    await home(pg)

FOG_KEEP = "({ xp, stars, stats: JSON.stringify(stats), owned: JSON.stringify(owned) })"
FOG_RESTORE = """k => { say = window.__say || say; xp = k.xp; stars = k.stars; stats = JSON.parse(k.stats); owned = JSON.parse(k.owned);
  [['luna_xp', xp], ['luna_stars', stars], ['luna_stats', stats], ['luna_owned', owned]].forEach(([n, v]) => store(n, v)); renderStars(); }"""
FOG_RIGHT = "[...document.querySelectorAll('#fogOpts button')].find(b => b.dataset.name === fog.card.name).click()"

@test
async def magic_fog_fast_guess(pg, mode):
    # A guess while the fog is still thick is worth two stars and counts toward the Fog Star treasure.
    keep = await pg.evaluate(FOG_KEEP)
    try:
        await pg.click("[data-go=fog]")
        n0 = await pg.evaluate("stats.fogStreak || 0")
        await pg.evaluate(FOG_RIGHT)
        assert "+2 stars" in await pg.inner_text("#fogExplain"), "a fast guess only earned one star"
        assert await pg.evaluate("stats.fogStreak") == n0 + 1, "a fast guess didn't count toward Fog Star"
        await dismiss(pg); await pg.click("#fogNext")
        await pg.evaluate("fog.level = FOG_STEPS.length - 1")
        await pg.evaluate(FOG_RIGHT)
        assert "+2 stars" not in await pg.inner_text("#fogExplain"), "a slow guess earned two stars"
    finally:
        await pg.evaluate(FOG_RESTORE, keep)
        await home(pg)

@test
async def magic_fog_rocket(pg, mode):
    # 🚀: only a zoomed-in peek of the picture, slowly zooming out.
    keep = await pg.evaluate(FOG_KEEP)
    zoom = "(m => m === 'none' ? 1 : new DOMMatrix(m).a)(getComputedStyle(document.getElementById('fogImg')).transform)"
    try:
        await pg.evaluate("delete stats.big; window.__said = []; window.__say = say; say = (t, f) => { __said.push(String(t)); __say(t, f); }; true")
        await pg.click("[data-go=fog]")
        assert "tap the rocket" in await pg.evaluate("__said.at(-1)"), "no rocket invite"
        await pg.click("#rocketBtn")
        line = await pg.evaluate("__said.at(-1)")
        assert line.startswith("Rocket!") and "tap the rocket" not in line, f"rocket prompt: {line!r}"
        assert await pg.evaluate(zoom) >= 3.5, "not zoomed in"
        assert await pg.evaluate("document.getElementById('fogImg').style.filter") in ("", "none"), "the peek is blurred too"
        assert await pg.evaluate("(r => r.width <= innerWidth)(document.querySelector('.fogpic').getBoundingClientRect()) && getComputedStyle(document.querySelector('.fogpic')).overflow === 'hidden'")
        a = await pg.evaluate("document.getElementById('fogImg').style.transform")
        await pg.wait_for_function("a => document.getElementById('fogImg').style.transform !== a", arg=a, timeout=5000)
        w0 = await pg.evaluate("(stats.rocket || {}).fog || 0")
        await pg.evaluate(FOG_RIGHT)
        await pg.wait_for_function(f"{zoom} === 1", timeout=5000)
        assert await pg.evaluate("stats.rocket.fog") == w0 + 1, "no rocket win"
        await dismiss(pg); await pg.click("#rocketBtn")
        assert "blur" in await pg.evaluate("document.getElementById('fogImg').style.filter"), "rocket off should be foggy again"
        assert await pg.evaluate(zoom) == 1, "rocket off still zoomed"
    finally:
        await pg.evaluate(FOG_RESTORE, keep)
        await home(pg)

@test
async def magic_fog_dragon(pg, mode):
    # 🐉 The tiny peek is upside down, with four pictures to choose from.
    await home(pg)
    keep = await pg.evaluate("JSON.stringify([stats, owned, stars, xp, week])")
    last = lambda: pg.evaluate("__said.at(-1)")
    try:
        await pg.evaluate("""window.__said = []; window.__say = say; say = (t, f) => { __said.push(String(t)); __say(t, f); };
            window.__qc = queueCelebrate; queueCelebrate = () => {}; delete stats.big; delete stats.dragon; delete stats.dwins;
            stats.rocket = { ...stats.rocket, fog: 3 }; true""")
        await pg.click("[data-go=fog]")
        await dismiss(pg); await pg.click("#rocketBtn")
        assert "tap the dragon" in await last(), f"no dragon invite: {await last()}"
        await dismiss(pg); await pg.click("#rocketBtn")
        line = await last()
        assert await pg.evaluate("dragonOn('fog') && rocketOn('fog')") and line.startswith("Dragon") and "tap the" not in line.split("!")[0], f"dragon intro: {line!r}"
        flip = "(m => m === 'none' ? 1 : new DOMMatrix(m).a)(getComputedStyle(document.querySelector('.fogpic')).transform)"
        assert await pg.evaluate(flip) < -0.99, "the peek isn't upside down"
        assert await pg.locator("#fogOpts button").count() == 4, "not four pictures"
        assert await pg.evaluate("$('fogImg').style.transform.startsWith('scale(4.5')"), "lost the rocket's tiny piece"
        boxes = await pg.evaluate("[...$('fogOpts').children].map(b => b.getBoundingClientRect().width)")
        assert min(boxes) >= 52 and await pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), boxes
        await pg.evaluate(FOG_RIGHT)
        await pg.wait_for_function(f"{flip} === 1", timeout=5000)
        assert await pg.evaluate("stats.dwins.fog") == 1, "no dragon win"
        await dismiss(pg); await pg.click("#rocketBtn")
        assert await pg.evaluate(flip) == 1 and await pg.locator("#fogOpts button").count() < 4 + (await pg.evaluate("gameLevel('fog') >= 3")), "normal game changed"
    finally:
        await pg.evaluate("""k => { const [st, ow, s, x, wk] = JSON.parse(k); say = window.__say || say; queueCelebrate = window.__qc || queueCelebrate;
            Object.keys(stats).forEach(i => delete stats[i]); Object.assign(stats, st); store('luna_stats', stats);
            Object.keys(owned).forEach(i => delete owned[i]); Object.assign(owned, ow); store('luna_owned', owned);
            Object.assign(week, wk); store('luna_week', week);
            stars = s; xp = x; store('luna_stars', s); store('luna_xp', x); renderStars(); renderBrushes(); renderAccRow(); }""", keep)
        await home(pg)



async def solve_page(pg):
    kind = await pg.evaluate("lsn.l.pages[lsn.i].t")
    if kind == "quiz": await pg.click("#lOpts .lopt[data-ok='1']")
    elif kind == "hot":
        for k in (await pg.get_attribute("#lHot", "data-order")).split(","): await pg.click(f'#lHot [data-spot="{k}"]')
    elif kind == "pay":
        n = await pg.locator("#lLands .land").count()
        for i in range(n):
            if await pg.locator("#lNext").count(): break
            await pg.click(f"#lLands .land >> nth={i}")
    elif kind == "order":
        n = await pg.locator("#lOrd button").count()
        for r in range(n): await pg.click(f'#lOrd button[data-rank="{r}"]')
    await pg.click("#lNext")

@test
async def magic_school(pg, mode):
    s0 = await pg.evaluate("stars")
    await pg.click("[data-go=school]")
    assert await pg.locator("#lessonList .ltile:not(.bonus)").count() == 12, "should have 12 lessons"
    assert await pg.locator("#lessonList .ltile.upnext").count() == 1, "next lesson not highlighted"
    # a wrong answer shakes and doesn't advance
    await pg.click('[data-lesson="colors"]', force=True)
    for _ in range(4): await solve_page(pg)
    wrong = pg.locator("#lOpts .lopt:not([data-ok])").first
    await wrong.click(); assert await pg.locator("#lNext").count() == 0, "wrong answer advanced the lesson"
    await solve_page(pg); await dismiss(pg)
    assert await pg.evaluate("!!stats.lessons.colors"), "lesson 1 not recorded"
    for lid in await pg.evaluate("CORE.map(l => l.id).filter(id => id !== 'colors')"):
        await pg.evaluate("go('school', true)"); await pg.click(f'[data-lesson="{lid}"]', force=True)
        for _ in range(await pg.evaluate("lsn.l.pages.length")): await solve_page(pg)
        await dismiss(pg)
    assert await pg.evaluate("Object.keys(stats.lessons).length") == 12, "not all lessons recorded"
    assert await pg.evaluate("stats.perfectTurn") == 1, "perfect practice turn not recorded"
    assert await pg.evaluate("stars") >= s0 + 36, "lessons should give 3 stars each"
    await pg.evaluate("go('school', true)"); assert await pg.is_visible("#diplomaBtn"), "diploma button missing"
    await pg.wait_for_timeout(200); await pg.evaluate("checkTreasures()")
    assert await pg.evaluate("!!treasures.scholar && !!treasures.turn"), "school treasures not awarded"
    await pg.click("#diplomaBtn"); await pg.wait_for_selector("#celImg:not(.hidden)", timeout=5000)
    await pg.click("#celPrint"); await pg.wait_for_timeout(2500)
    if mode == "web": names = [s["filename"] for s in await pg.evaluate("window.__saved")]
    else: names = [c["saved"] for c in await pg.evaluate("window.__calls") if isinstance(c, dict) and "saved" in c]
    assert any("Diploma" in n for n in names), f"diploma PDF not saved ({names})"
    await dismiss(pg); await home(pg)

@test
async def practice_turn_2(pg, mode):
    # A harder bonus turn (Goldspan Dragon, Treasure, blocking). It glows once school is done but never hides the diploma.
    await pg.evaluate("go('school', true)")
    tile = '[data-lesson="practice2"]'
    assert await pg.locator(tile + ".bonus").count() == 1, "no bonus Practice Turn 2 tile"
    if not await pg.evaluate("!!stats.lessons.practice2"):
        assert await pg.locator(tile + ".upnext").count() == 1, "bonus lesson should glow after the twelve"
    assert await pg.is_visible("#diplomaBtn"), "a bonus lesson hid the diploma"
    s0 = await pg.evaluate("stars"); first = await pg.evaluate("!stats.lessons.practice2")
    await pg.click(tile, force=True)
    kinds = await pg.evaluate("lsn.l.pages.map(p => p.t)"); text = await pg.evaluate("JSON.stringify(lsn.l.pages)")
    assert "pay" in kinds and kinds.count("quiz") >= 8, f"Practice Turn 2 too thin: {kinds}"
    for word in ("Goldspan Dragon", "Treasure", "block", "tapped"): assert word in text, f"Practice Turn 2 never mentions {word}"
    wrong = None
    for i in range(len(kinds)):
        if kinds[i] == "quiz" and wrong is None:
            wrong = pg.locator("#lOpts .lopt:not([data-ok])").first; await wrong.click()
            assert await pg.locator("#lNext").count() == 0, "wrong answer advanced the lesson"
        await solve_page(pg)
    await dismiss(pg)
    assert await pg.evaluate("!!stats.lessons.practice2"), "Practice Turn 2 not recorded"
    if first: assert await pg.evaluate("stars") >= s0 + 3, "no stars for the bonus lesson"
    await pg.evaluate("go('school', true)"); assert await pg.is_visible("#diplomaBtn"), "diploma gone after the bonus"
    await home(pg)

@test
async def listen_mode(pg, mode):
    # Eyes-closed car mode: lessons are read aloud, info pages turn by themselves, answers are two big colored halves.
    await pg.evaluate("go('school', true)"); await pg.click("#listenBtn")
    assert await pg.evaluate("listenMode") and await pg.is_visible("#lessonList .ltile.listen"), "listen mode didn't switch on"
    s0 = await pg.evaluate("stars")
    await pg.click('[data-lesson="zones"]', force=True)
    assert await pg.evaluate("lsn.listen && lsn.lp.every(p => p.t === 'info' || p.t === 'quiz')"), "listen mode kept tap-only pages"
    await pg.wait_for_function("lsn && lsn.lp[lsn.i].t === 'quiz'", timeout=15000)  # info pages turned by themselves
    halves = pg.locator("#lPage .lhalf"); assert await halves.count() == 2, "quiz should be two big halves"
    box = await halves.first.bounding_box(); vp = pg.viewport_size
    assert box["height"] >= vp["height"] * 0.4 and box["width"] >= vp["width"] * 0.4, f"halves too small: {box}"
    if mode == "android":
        spoken = [c["t"] for c in await pg.evaluate("window.__calls") if isinstance(c, dict) and "t" in c]
        assert "Tap blue" in spoken[-1] and "red" in spoken[-1], f"answers not read aloud: {spoken[-1:]}"
    i0 = await pg.evaluate("lsn.i"); await pg.click("#lPage .lhalf:not([data-ok])"); await pg.wait_for_timeout(300)
    assert await pg.evaluate("lsn.i") == i0, "a wrong half advanced the lesson"
    while await pg.evaluate("current === 'lesson'"):
        await pg.wait_for_function("current !== 'lesson' || (lsn.lp[lsn.i].t === 'quiz' && !lsn.answered)", timeout=15000)
        if await pg.evaluate("current === 'lesson'"): await pg.click("#lPage .lhalf[data-ok]")
    assert await pg.is_visible("#celebrate") and await pg.evaluate("stars") >= s0 + 1, "no celebration/star after listening"
    await dismiss(pg)
    # leaving in the middle never lets a late voice callback turn pages on a hidden screen
    await pg.evaluate("go('school', true)"); await pg.click('[data-lesson="colors"]', force=True); await home(pg)
    i0 = await pg.evaluate("lsn.i"); await pg.wait_for_timeout(2500)
    assert await pg.evaluate("current") == "home" and await pg.evaluate("lsn.i") == i0, "listen lesson kept going after leaving"
    await pg.evaluate("listenMode = false"); await home(pg)

@test
async def practice_turn_3(pg, mode):
    # A second bonus turn: Dad attacks and Luna chooses blockers (best blocker, flyers, taking damage, double block).
    await pg.evaluate("go('school', true)"); tile = '[data-lesson="practice3"]'
    assert await pg.locator(tile + ".bonus").count() == 1, "no bonus Practice Turn 3 tile"
    s0 = await pg.evaluate("stars"); first = await pg.evaluate("!stats.lessons.practice3")
    await pg.click(tile, force=True)
    kinds = await pg.evaluate("lsn.l.pages.map(p => p.t)"); text = await pg.evaluate("JSON.stringify(lsn.l.pages)")
    assert kinds.count("quiz") >= 7, f"Practice Turn 3 too thin: {kinds}"
    for word in ("block", "flying", "double block", "life"): assert word in text, f"Practice Turn 3 never mentions {word}"
    for _ in kinds: await solve_page(pg)
    await dismiss(pg)
    assert await pg.evaluate("!!stats.lessons.practice3"), "Practice Turn 3 not recorded"
    if first: assert await pg.evaluate("stars") >= s0 + 3, "no stars for the bonus lesson"
    await pg.evaluate("go('school', true)"); assert await pg.is_visible("#diplomaBtn"), "a bonus lesson hid the diploma"
    await home(pg)

@test
async def practice_turn_5(pg, mode):
    # The turn after Dragon Day: a spell before combat wakes Rootha's trick, the Dragon and the Elemental fly in together,
    # and on Dad's turn Rootha (who stayed home) blocks. Playable by tapping, and eyes-closed in listen mode.
    await pg.evaluate("go('school', true)"); tile = '[data-lesson="practice5"]'
    assert await pg.locator(tile + ".bonus").count() == 1, "no bonus Practice Turn 5 tile"
    s0 = await pg.evaluate("stars"); first = await pg.evaluate("!stats.lessons.practice5")
    await pg.click(tile, force=True)
    kinds = await pg.evaluate("lsn.l.pages.map(p => p.t)"); text = await pg.evaluate("JSON.stringify(lsn.l.pages)")
    assert kinds.count("quiz") >= 7 and "pay" in kinds, f"Practice Turn 5 too thin: {kinds}"
    for word in ("before combat", "Elemental", "Goldspan Dragon", "flying", "block", "tapped", "life"):
        assert word in text, f"Practice Turn 5 never mentions {word}"
    for _ in kinds: await solve_page(pg)
    await dismiss(pg)
    assert await pg.evaluate("!!stats.lessons.practice5"), "Practice Turn 5 not recorded"
    if first: assert await pg.evaluate("stars") >= s0 + 3, "no stars for the bonus lesson"
    await pg.evaluate("go('school', true); listenMode = true; renderSchool()"); await pg.click(tile, force=True)
    assert await pg.evaluate("lsn.lp.every(p => p.t === 'info' || p.t === 'quiz')"), "listen mode kept a tap-only page"
    while await pg.evaluate("current === 'lesson'"):
        await pg.wait_for_function("current !== 'lesson' || (lsn.lp[lsn.i].t === 'quiz' && !lsn.answered)", timeout=15000)
        if await pg.evaluate("current === 'lesson'"):
            assert await pg.locator("#lPage .lhalf").count() == 2; await pg.click("#lPage .lhalf[data-ok]")
    await dismiss(pg); await pg.evaluate("listenMode = false"); await home(pg)

@test
async def listen_mode_all_pages(pg, mode):
    # Eyes-closed mode keeps every lesson whole: tap-only pages become spoken two-choice questions.
    await pg.evaluate("go('school', true); listenMode = true; renderSchool()")
    await pg.click('[data-lesson="parts"]', force=True)
    qs = await pg.evaluate("lsn.lp.filter(p => p.t === 'quiz').map(p => p.q)")
    assert sum("Where is" in q for q in qs) == 6, f"card-part spots not turned into questions: {qs}"
    await pg.evaluate("go('school', true)"); await pg.click('[data-lesson="mana"]', force=True)
    qs = await pg.evaluate("lsn.lp.filter(p => p.t === 'quiz').map(p => p.q)")
    assert any("Goldspan Dragon cost in all" in q for q in qs), f"paying pages not turned into questions: {qs}"
    await pg.evaluate("go('school', true)"); s0 = await pg.evaluate("stars")
    await pg.click('[data-lesson="turn"]', force=True)
    assert await pg.evaluate("lsn.lp.length") >= 8, "turn order not turned into a question per step"
    while await pg.evaluate("current === 'lesson'"):
        await pg.wait_for_function("current !== 'lesson' || (lsn.lp[lsn.i].t === 'quiz' && !lsn.answered)", timeout=15000)
        if await pg.evaluate("current === 'lesson'"):
            assert await pg.locator("#lPage .lhalf").count() == 2; await pg.click("#lPage .lhalf[data-ok]")
    assert await pg.evaluate("stars") >= s0 + 1, "no star after listening to the whole turn lesson"
    await dismiss(pg); await pg.evaluate("listenMode = false"); await home(pg)

@test
async def sweep_listen(pg, mode):
    # Eyes-closed mode, every page of every lesson (bonus ones too): it renders, and a question has two halves with one right.
    async with fresh(pg, mode) as pg:
        bad = await pg.evaluate("""(() => { const out = []; listenMode = true;
            for (const l of LESSONS){ startLesson(l.id); if (!lsn.lp.length) out.push(l.id + ': empty');
              lsn.lp.forEach((p, i) => { lsn.i = i; renderListenPage();
                if (p.t === 'quiz' ? !(document.querySelectorAll('#lPage .lhalf').length === 2 && document.querySelectorAll('#lPage .lhalf[data-ok]').length === 1) : !document.querySelector('#lText')) out.push(`${l.id} page ${i}`); }); }
            return out; })()""")
        assert not bad, f"eyes-closed pages broken: {bad}"
        await snap(pg, mode, "school-listen")

@test
async def star_map_treasures(pg, mode):
    await pg.evaluate("setStat('battleStreak', 10); setStat('countStreak', 9); setStat('bubbleCasts', 10); checkTreasures()")
    assert await pg.evaluate("!!treasures.battle && !!treasures.bubble && !treasures.count"), "treasure thresholds wrong"
    await pg.evaluate("go('stars', true)")
    assert await pg.locator("#skySvg svg [data-star]").count() == 12, "sky should have 12 stars"
    assert "of 12" in await pg.inner_text("#skyCap"), "star count caption missing"
    assert "9 of 10" in await pg.inner_text("#tGrid"), "progress for unfinished treasure missing"
    # the full constellation unlocks the Starlight theme
    await pg.evaluate("TREASURES.forEach(t => { if (t.id !== 'painter') treasures[t.id] = 1; }); setStat('paintings', 8); checkTreasures()")
    assert await pg.evaluate("!!owned['theme:starlight']"), "Starlight theme not unlocked"
    await pg.evaluate("go('shop', true)"); assert await pg.locator('[data-item="theme:starlight"]').count() == 1, "Starlight not shown in shop"
    await dismiss(pg); await home(pg)

@test
async def sweep_treasures(pg, mode):
    # Each Star Map treasure, earned by doing the last step the way she would (progress seeded one short).
    async with fresh(pg, mode, fast=True) as pg:
        async def earned(t):
            await pg.wait_for_function(f"!!treasures.{t}", timeout=5000)
            await dismiss(pg); await pg.evaluate("go('stars', true)"); await snap(pg, mode, "treasure-" + t)
        right = "[...document.querySelectorAll('#cAns .ans')].find(b => +b.textContent === total(cCur)).click()"
        await pg.evaluate("stats.countStreak = 9; go('count', true)"); await pg.evaluate(right); await earned("count")
        await pg.evaluate("stats.battleStreak = 9; go('battle', true)")
        await pg.evaluate("document.querySelector(`#battle .yesno .ans[data-yes='${bAtk.p + (bTwist ? 2 : 0) >= bDef.t ? 1 : 0}']`).click()"); await earned("battle")
        await pg.evaluate("stats.fogStreak = 4; go('fog', true)"); await pg.evaluate(FOG_RIGHT); await earned("fog")
        await pg.evaluate("stats.bubbleCasts = 9; go('bubbles', true)")
        await pg.evaluate("(() => { let n = 0; while (bb.on && n++ < 300){ const need = bb.slots.find(s => !s.full); const b = [...document.querySelectorAll('.bub:not(.popped)')].find(x => need.k === 'N' || x.classList.contains(need.k));"
                          " if (!b){ $('bubField').innerHTML = ''; spawnBubble(); continue; } b.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true })); } })()"); await earned("bubble")
        await pg.evaluate("stats.petsMade = 9; go('maker', true)"); await pg.click("#savePet"); await earned("keeper")
        await pg.evaluate("stats.paintings = 7; go('studio', true)"); await pg.click("#stNew"); await stroke(pg); await pg.click("#pDone"); await earned("painter")
        await pg.evaluate("go('echo', true)"); await pg.click("#echoGo")
        await pg.wait_for_function("echo.on && !echo.busy && echo.seq.length === 1")
        await pg.evaluate("echo.seq = 'URPGURPG'.split(''); echo.pos = 0")
        for k in "URPGURPG": await pg.click(f'[data-pad="{k}"]')
        await earned("echo")
        await pg.evaluate("go('pop', true)"); await pg.click("#popGo"); await pg.evaluate("pop.score = 25; pop.end = Date.now()"); await earned("faerie")
        await pg.evaluate("CARDS.forEach(c => cast[c.name] = 1); delete cast['Goldspan Dragon']; pool.U = 7; pool.R = 7; go('window', true)")
        await pg.click('#shelf .mini[aria-label^="Goldspan Dragon"]', force=True); await earned("collector")
        await pg.evaluate("EGGS.forEach(e => { if (e.id !== 'rootha') eggs[e.id] = 1; }); delete eggs.rootha; store('luna_eggs', eggs); go('home', true)")
        for _ in range(7): await pg.click("#roothaImg", force=True)
        await earned("secrets")

async def fresh_backup(pg):
    # Tap Save and wait for THIS backup to land (a fixed sleep read a stale one when familiar was busy).
    n = await pg.evaluate("window.__saved.filter(s => s.filename.endsWith('.json')).length")
    await pg.click("#bkSave")
    await pg.wait_for_function(f"window.__saved.filter(s => s.filename.endsWith('.json')).length > {n}", timeout=10000)
    return json.loads([s for s in await pg.evaluate("window.__saved") if s["filename"].endswith(".json")][-1]["text"])

@test
async def backup_has_progress(pg, mode):
    if mode != "web": return
    await pg.evaluate("go('book', true)"); d = await fresh_backup(pg)
    assert d["v"] == 4 and d["xp"] >= 15 and d["owned"].get("kind:fox") and d["eggs"].get("rootha"), "backup is missing levels, purchases, or secrets"
    done = await pg.evaluate("Object.keys(stats.lessons)")
    assert len(done) >= 12 and set(d["stats"]["lessons"]) == set(done) and d["treasures"].get("scholar"), "backup is missing Magic School or Star Map progress"
    await home(pg)

@test
async def backup_keeps_best_scores(pg, mode):
    # Her Spell Echo and Faerie Pop records ("Best: 7", and the Star Map's Echo/Faerie Star progress) survive Backup/Restore.
    if mode != "web": return
    keep = await pg.evaluate("[echo.best, pop.best]")
    try:
        await pg.evaluate("echo.best = 7; store('luna_echo_best', 7); pop.best = 21; store('luna_pop_best', 21); go('book', true)")
        d = await fresh_backup(pg)
        assert d.get("echoBest") == 7 and d.get("popBest") == 21, f"backup is missing her best scores: {d.get('echoBest')}, {d.get('popBest')}"
        restore = lambda b: pg.set_input_files("#bkFile", files=[{"name": "b.json", "mimeType": "application/json", "buffer": json.dumps(b).encode()}])
        await pg.evaluate("echo.best = 0; store('luna_echo_best', 0); pop.best = 0; store('luna_pop_best', 0)")  # a new tablet
        await restore(d); await pg.wait_for_function("echo.best === 7 && pop.best === 21", timeout=5000)
        assert await pg.evaluate("[load('luna_echo_best', 0), load('luna_pop_best', 0)]") == [7, 21], "restored best scores weren't saved"
        await pg.evaluate("go('echo', true)"); assert "Best: 7" in await pg.inner_text("#echoBest"), "Spell Echo doesn't show the restored best"
        await restore({**d, "echoBest": 3, "popBest": "lots"}); await pg.wait_for_timeout(400)
        assert await pg.evaluate("[echo.best, pop.best]") == [7, 21], "a restore lowered a best score or took junk"
    finally:
        await pg.evaluate(f"echo.best = {keep[0]}; store('luna_echo_best', {keep[0]}); pop.best = {keep[1]}; store('luna_pop_best', {keep[1]})")
        await home(pg)

@test
async def restore_brings_back_theme(pg, mode):
    # On a new tablet, Restore brings back the colors she picked (if she owns them), but never overrides a theme already
    # chosen on this tablet.
    if mode != "web": return
    keep = await pg.evaluate("[theme, owned['theme:ocean'] || 0]")
    try:
        await pg.evaluate("owned['theme:ocean'] = 1; store('luna_owned', owned); theme = 'ocean'; store('luna_theme', theme); go('book', true)")
        d = await fresh_backup(pg); assert d.get("theme") == "ocean", "backup is missing her theme"
        restore = lambda b: pg.set_input_files("#bkFile", files=[{"name": "b.json", "mimeType": "application/json", "buffer": json.dumps(b).encode()}])
        await pg.evaluate("theme = 'night'; store('luna_theme', theme); applyTheme()")  # a new tablet
        await restore(d); await pg.wait_for_function("theme === 'ocean'", timeout=5000)
        assert await pg.evaluate("load('luna_theme') === 'ocean' && document.body.classList.contains('theme-ocean')"), "restored theme not saved or shown"
        await pg.evaluate("owned['theme:candy'] = 1; theme = 'candy'; store('luna_theme', theme); applyTheme()")  # chosen here already
        await restore(d); await pg.wait_for_timeout(400)
        assert await pg.evaluate("theme") == "candy", "restore overrode a theme picked on this tablet"
        await pg.evaluate("theme = 'night'; applyTheme()"); await restore({**d, "theme": "nope"}); await pg.wait_for_timeout(400)
        assert await pg.evaluate("theme") == "night", "restore took a theme that doesn't exist"
    finally:
        await pg.evaluate(f"theme = {json.dumps(keep[0])}; store('luna_theme', theme); applyTheme(); delete owned['theme:candy'];"
                          f" if (!{keep[1]}) delete owned['theme:ocean']; store('luna_owned', owned)")
        await home(pg)

@test
async def new_tags_clear(pg, mode):
    # "NEW" on a home tile goes away once Luna has opened that game, and stays gone (it's saved and backed up).
    tag = "[data-go=stars] .newtag"
    await pg.evaluate("delete seenGames.stars; store('luna_seen', seenGames); renderNewTags()")
    assert await pg.is_visible(tag), "NEW tag missing on a game she hasn't opened"
    await pg.click("[data-go=stars]"); await home(pg)
    assert not await pg.is_visible(tag) and await pg.evaluate("!!load('luna_seen', {}).stars"), "NEW tag didn't clear after a visit"
    if mode == "web":
        await pg.evaluate("go('book', true)"); d = await fresh_backup(pg)
        assert d.get("seen", {}).get("stars"), "backup is missing which games she's seen"
        await home(pg)

@test
async def gentle_feedback(pg, mode):
    # Little moments that used to be silent or confusing.
    await pg.click("[data-go=memory]")
    order = await pg.evaluate("mem.map(m => m.k)"); b = next(i for i, k in enumerate(order) if k != order[0])
    n0 = await pg.evaluate("tonesPlayed")
    await pg.click("#memGrid .mcard >> nth=0"); await pg.click(f"#memGrid .mcard >> nth={b}"); await pg.wait_for_timeout(500)
    assert await pg.evaluate("tonesPlayed") >= n0 + 3, "no sound when two cards don't match"
    if mode == "android":
        spoken = [c["t"] for c in await pg.evaluate("window.__calls") if isinstance(c, dict) and "t" in c]
        assert "try again" in spoken[-1].lower(), f"mismatch not spoken: {spoken[-1:]}"
    await home(pg)
    await pg.click("[data-go=echo]")
    assert "Spell Echo" not in await pg.inner_text("#echoRound"), "Spell Echo name shown twice"
    await home(pg)
    keep = await pg.evaluate("drawings"); await pg.evaluate("drawings = []")
    try:
        await pg.click("[data-go=studio]"); assert await pg.is_visible("#stGallery .empty-note"), "empty Art Studio has no friendly note"
    finally:
        await pg.evaluate("d => { drawings = d; }", keep)
    await home(pg)

@test
async def home_layout(pg, mode):
    # Landscape tablets get three columns of games; an odd tile out never sits alone in half a row.
    tiles = ".games .game-btn:not(.hidden):not(.wide)"
    try:
        await pg.set_viewport_size({"width": 1280, "height": 800}); await home(pg); await pg.wait_for_timeout(100)
        xs = await pg.evaluate(f"[...new Set([...document.querySelectorAll('{tiles}')].map(b => Math.round(b.getBoundingClientRect().x)))].length")
        assert xs == 3, f"landscape home should have 3 columns, has {xs}"
        await pg.set_viewport_size({"width": 800, "height": 1280}); await home(pg); await pg.wait_for_timeout(100)
        gw = await pg.evaluate("document.querySelector('.games').getBoundingClientRect().width")
        widths = await pg.evaluate(f"[...document.querySelectorAll('{tiles}')].map(b => b.getBoundingClientRect().width)")
        if len(widths) % 2: assert widths[-1] > gw * 0.9, f"orphan tile in portrait ({len(widths)} tiles, last {widths[-1]:.0f}px of {gw:.0f}px)"
        else: assert all(w < gw * 0.6 for w in widths), "a tile spans the row when the count is even"
        await pg.evaluate("$('storyTile').classList.toggle('hidden'); updateHomeGrid()")  # the other parity
        widths = await pg.evaluate(f"[...document.querySelectorAll('{tiles}')].map(b => b.getBoundingClientRect().width)")
        if len(widths) % 2: assert widths[-1] > gw * 0.9, "orphan tile after the story tile changed"
        else: assert all(w < gw * 0.6 for w in widths), "a tile stayed full-width after the count became even"
        await pg.evaluate("$('storyTile').classList.toggle('hidden'); updateHomeGrid()")
    finally:
        await pg.set_viewport_size({"width": 400, "height": 860}); await home(pg)
    assert await pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "home scrolls sideways on a phone"

async def drag(pg, frm, x, y):
    b = await frm.bounding_box()
    await pg.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2); await pg.mouse.down()
    await pg.mouse.move(x, y, steps=8); await pg.mouse.up(); await pg.wait_for_timeout(100)

@test
async def sticker_scene(pg, mode):
    # Earned stickers go onto a scene (tap or drag), can be moved or dragged off, persist per scene, and back up.
    await pg.evaluate("window.__xp0 = xp; xp = Math.max(xp, 40); store('luna_scene', { bg: 'castle', items: {} }); scene = load('luna_scene'); true")
    await pg.evaluate("go('book', true)"); await pg.click("#scOpen")
    assert await pg.is_visible("#scene"), "sticker scene didn't open"
    tray = pg.locator("#scTray button")
    assert await tray.count() == await pg.evaluate("Math.min(Math.floor(xp / 10), STICKERS.length)"), "tray isn't the earned stickers"
    bb = await tray.first.bounding_box(); assert bb["height"] >= 52 and bb["width"] >= 52, f"tray sticker too small ({bb})"
    await tray.nth(0).click()
    assert await pg.evaluate("scene.items.castle.length") == 1 and await pg.locator("#scStage .sc-st").count() == 1, "tapping a sticker didn't place it"
    st = await pg.locator("#scStage").bounding_box()
    await drag(pg, tray.nth(1), st["x"] + st["width"] * 0.3, st["y"] + st["height"] * 0.4)
    it = await pg.evaluate("scene.items.castle[1]")
    assert it and abs(it["x"] - 0.3) < 0.05 and abs(it["y"] - 0.4) < 0.05, f"drag didn't drop where the finger let go ({it})"
    assert it["s"] == await pg.evaluate("STICKERS[1]"), "wrong sticker dropped"
    await drag(pg, pg.locator("#scStage .sc-st").nth(1), st["x"] + st["width"] * 0.7, st["y"] + st["height"] * 0.6)
    it = await pg.evaluate("scene.items.castle[1]")
    assert abs(it["x"] - 0.7) < 0.05 and abs(it["y"] - 0.6) < 0.05, f"placed sticker didn't move ({it})"
    assert len(await pg.evaluate("load('luna_scene').items.castle")) == 2, "placements not saved"
    await pg.click("[data-scene=sky]")
    assert await pg.locator("#scStage .sc-st").count() == 0 and await pg.evaluate("load('luna_scene').bg") == "sky", "sky scene didn't switch"
    await pg.click("[data-scene=castle]"); assert await pg.locator("#scStage .sc-st").count() == 2, "castle stickers lost after switching"
    await drag(pg, pg.locator("#scStage .sc-st").first, st["x"] + st["width"] / 2, st["y"] + st["height"] + 140)
    assert await pg.evaluate("scene.items.castle.length") == 1, "dragging a sticker off didn't remove it"
    assert await pg.evaluate("window.__back()") == "stay" and await pg.is_visible("#book"), "Back from the scene should go to My Spellbook"
    if mode == "web":
        d = await fresh_backup(pg)
        assert len(d["scene"]["items"]["castle"]) == 1, "backup is missing the sticker scene"
        # restoring adds the backup's stickers to the scene without erasing what's there; junk is dropped
        d["scene"]["items"] = {"castle": [{"id": "r1", "s": "🦄", "x": 0.5, "y": 0.5}, {"id": "bad", "s": "<b>", "x": 0.1, "y": 0.1}],
                               "meadow": [{"id": "r2", "s": "🌈", "x": 9, "y": -3}]}
        await pg.set_input_files("#bkFile", files=[{"name": "b.json", "mimeType": "application/json", "buffer": json.dumps(d).encode()}])
        await pg.wait_for_function("(load('luna_scene').items.meadow || []).length > 0", timeout=10000)  # restore is async (FileReader)
        sc = await pg.evaluate("load('luna_scene')")
        assert len(sc["items"]["castle"]) == 2 and not any(i["s"] == "<b>" for i in sc["items"]["castle"]), f"restore didn't merge the scene ({sc})"
        assert sc["items"]["meadow"][0]["x"] == 1 and sc["items"]["meadow"][0]["y"] == 0, "restored positions not kept on the picture"
    await pg.evaluate("xp = __xp0; true"); await home(pg)

@test
async def treasure_catch(pg, mode):
    # Goldspan Dragon drops treasure; slide the basket to catch it. 30-second rounds, no penalties.
    await pg.click("[data-go=catch]"); s0 = await pg.evaluate("stars")
    await pg.click("#catchGo"); assert await pg.evaluate("tc.on"), "round didn't start"
    f = await pg.locator("#catchField").bounding_box()
    await pg.mouse.click(f["x"] + f["width"] * 0.2, f["y"] + f["height"] * 0.9)
    assert abs(await pg.evaluate("tc.x") - 0.2) < 0.05, "basket didn't follow the finger"
    b = await pg.locator("#catchBasket").bounding_box(); assert b["width"] >= 100, f"basket too small to catch in a bumpy car ({b['width']:.0f}px)"
    n = await pg.evaluate("tc.score")
    await pg.evaluate("catchSpawn(); const it = tc.items[tc.items.length - 1]; it.x = tc.x; it.y = 0.8; catchAdvance(0.2)")
    assert await pg.evaluate("tc.score") > n, "treasure over the basket wasn't caught"
    m = await pg.evaluate("tc.score")
    await pg.evaluate("catchSpawn(); const it = tc.items[tc.items.length - 1]; it.x = tc.x > 0.5 ? 0.1 : 0.9; it.y = 0.8; catchAdvance(0.2)")
    assert await pg.evaluate("tc.score") == m, "treasure far from the basket was caught"
    await pg.evaluate("tc.end = Date.now()"); await pg.wait_for_function("!tc.on", timeout=5000)
    assert await pg.evaluate("stars") > s0 and await pg.evaluate("stats.catchBest") >= m, "no stars or best score after the round"
    assert await pg.is_visible("#catchGo"), "no Play again button"
    await dismiss(pg)
    await pg.click("#catchGo"); await home(pg)
    assert not await pg.evaluate("tc.on") and await pg.locator("#catchField .tcoin").count() == 0, "round kept running after leaving"
    await pg.click("[data-go=catch]"); assert await pg.is_visible("#catchGo"), "no Start button after leaving mid-round and coming back"
    await home(pg)

@test
async def treasure_catch_rocket(pg, mode):
    # 🚀 Fill the chest with exactly the number asked (coins worth 1, 2, 3). Too many starts a fresh chest. No clock.
    await home(pg)
    keep = await pg.evaluate("JSON.stringify([stats, owned, stars, xp, week])")
    drop = "v => { catchSpawn(v); const it = tc.items[tc.items.length - 1]; it.x = tc.x; it.y = 0.8; catchAdvance(0.2); }"
    try:
        await pg.evaluate("window.__said = []; window.__say = say; say = (t, f) => { __said.push(t); __say(t, f); }; delete stats.big")
        await pg.click("[data-go=catch]")
        assert "tap the rocket" in await pg.evaluate("__said.at(-1)"), "no rocket invite when opened"
        await pg.click("#rocketBtn")
        said = await pg.evaluate("__said.at(-1)")
        assert said.startswith("Rocket!") and "exactly" in said and "tap the rocket" not in said, f"odd rocket prompt: {said}"
        await pg.click("#catchGo")
        need = await pg.evaluate("tc.need"); said = await pg.evaluate("__said.at(-1)")
        assert 4 <= need <= 10 and said.startswith("Rocket!") and f"exactly {need}" in said, f"the number isn't spoken: {said}"
        assert not await pg.is_visible("#catch .poptime"), "a clock is showing"
        assert await pg.locator("#catchPips i").count() == need
        await pg.evaluate("tc.end = 0; tc.spawnIn = 1e9"); await pg.wait_for_timeout(300)
        assert await pg.evaluate("tc.on"), "the rocket round ran out of time"
        vals = await pg.evaluate("(() => { const out = []; for (let i = 0; i < 40; i++){ catchSpawn(); const it = tc.items.pop(); out.push([it.pts, it.el.querySelector('b').textContent]); it.el.remove(); } return out; })()")
        assert {v for v, _ in vals} == {1, 2, 3} and all(str(v) == t for v, t in vals), "coins don't show their worth"
        await pg.evaluate(drop, 1)
        assert await pg.evaluate("tc.sum") == 1 and await pg.locator("#catchPips i.got").count() == 1, "coin not counted"
        s0 = await pg.evaluate("stars")
        await pg.evaluate("tc.sum = tc.need - 1"); await pg.evaluate(drop, 3)
        assert await pg.evaluate("tc.sum === 0 && tc.chests === 0 && tc.on") and await pg.evaluate("stars") == s0, "too many didn't just start a fresh chest"
        assert "fresh chest" in await pg.evaluate("__said.at(-1)")
        for chest in (1, 2, 3):
            while await pg.evaluate("tc.chests") < chest:
                await pg.evaluate(drop, await pg.evaluate("Math.min(3, tc.need - tc.sum)"))
        assert not await pg.evaluate("tc.on") and await pg.is_visible("#catchGo"), "three chests didn't end the round"
        assert await pg.evaluate("stars") >= s0 + 3
        assert await pg.evaluate("stats.rocket.catch") == json.loads(keep)[0].get("rocket", {}).get("catch", 0) + 3, "chests aren't rocket wins"
        await dismiss(pg)
        await pg.set_viewport_size({"width": 360, "height": 800})
        assert await pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "scrolls sideways at 360"
        await pg.click("#rocketBtn")  # her three chests earned the 🐉, so that comes next, and then off
        assert await pg.evaluate("dragonOn('catch')"), "three rocket chests didn't earn the dragon"
        await pg.click("#rocketBtn"); await pg.click("#catchGo")
        assert await pg.is_visible("#catch .poptime") and await pg.locator("#catchPips i").count() == 0, "rocket off didn't restore the old game"
    finally:
        await pg.set_viewport_size({"width": 400, "height": 860})
        await pg.evaluate("""k => { const [st, ow, s, x, wk] = JSON.parse(k); if (window.__say) say = window.__say;
            Object.keys(stats).forEach(i => delete stats[i]); Object.assign(stats, st); store('luna_stats', stats);
            Object.keys(owned).forEach(i => delete owned[i]); Object.assign(owned, ow); store('luna_owned', owned);
            Object.assign(week, wk); store('luna_week', week);
            stars = s; xp = x; store('luna_stars', s); store('luna_xp', x); renderStars(); renderBrushes(); renderAccRow(); }""", keep)
        await home(pg)

@test
async def treasure_catch_dragon(pg, mode):
    # 🐉 Make ten: every chest holds 10 and starts partly full; coins 1-5. Too many goes back to where it started.
    await home(pg)
    keep = await pg.evaluate("JSON.stringify([stats, owned, stars, xp, week])")
    drop = "v => { catchSpawn(v); const it = tc.items[tc.items.length - 1]; it.x = tc.x; it.y = 0.8; catchAdvance(0.2); }"
    try:
        await pg.evaluate("window.__said = []; window.__say = say; say = (t, f) => { __said.push(String(t)); __say(t, f); }; delete stats.big; delete stats.dragon; stats.rocket = { catch: 3 }")
        await pg.click("[data-go=catch]"); await pg.click("#rocketBtn")
        assert "tap the dragon" in await pg.evaluate("__said.at(-1)"), "no dragon invite"
        await pg.click("#rocketBtn")
        line = await pg.evaluate("__said.at(-1)")
        assert line.startswith("Dragon level!") and "ten" in line, line
        for _ in range(20):
            assert await pg.evaluate("(newChests(), tc.need === 10 && tc.sum === tc.start && tc.start >= 2 && tc.start <= 7)"), "odd chest"
        await pg.evaluate("newChests(); renderCatchTop()")
        await pg.click("#catchGo"); await pg.evaluate("tc.spawnIn = 1e9")
        start = await pg.evaluate("tc.start")
        assert f"already has {start}" in await pg.evaluate("__said.at(-1)"), "the start isn't spoken"
        assert await pg.locator("#catchPips i").count() == 10 and await pg.locator("#catchPips i.got").count() == start
        vals = await pg.evaluate("(() => { const out = []; for (let i = 0; i < 80; i++){ catchSpawn(); const it = tc.items.pop(); out.push(it.pts); it.el.remove(); } return out; })()")
        assert set(vals) == {1, 2, 3, 4, 5}, f"coin values {set(vals)}"
        s0 = await pg.evaluate("stars")
        await pg.evaluate("tc.sum = 9"); await pg.evaluate(drop, 5)
        assert await pg.evaluate("tc.sum === tc.start && tc.chests === 0") and await pg.evaluate("stars") == s0, "something was lost"
        assert "back to" in await pg.evaluate("__said.at(-1)") and await pg.locator("#catchPips.back").count() == 1, "not spoken or not shown gently"
        for chest in (1, 2, 3):
            while await pg.evaluate("tc.chests") < chest:
                await pg.evaluate(drop, await pg.evaluate("Math.min(5, tc.need - tc.sum)"))
        assert await pg.evaluate("!tc.on && stats.dwins.catch === 3")
        await dismiss(pg)
        await pg.set_viewport_size({"width": 360, "height": 800})
        assert await pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "scrolls sideways at 360"
        await pg.click("#rocketBtn")
        assert await pg.evaluate("tc.start === 0 && tc.sum === 0") and await pg.locator("#catchPips i").count() == 0, "off should be as before"
    finally:
        await pg.set_viewport_size({"width": 400, "height": 860})
        await pg.evaluate("""k => { const [st, ow, s, x, wk] = JSON.parse(k); if (window.__say) say = window.__say; catchStop(); celebQueue.length = 0;
            Object.keys(stats).forEach(i => delete stats[i]); Object.assign(stats, st); store('luna_stats', stats);
            Object.keys(owned).forEach(i => delete owned[i]); Object.assign(owned, ow); store('luna_owned', owned); Object.assign(week, wk); store('luna_week', week);
            stars = s; xp = x; store('luna_stars', s); store('luna_xp', x); renderStars(); }""", keep)
        await home(pg)

@test
async def daily_hello(pg, mode):
    # The first open each day: Rootha says hello for the time of day, with a small gift. Never twice a day, no streaks.
    # one star short of a sticker, so the gift also earns one: the hello must still come first
    await pg.evaluate("setStat('lastHello', 0); xp = Math.floor(xp / 10) * 10 + 9; window.__quietCelebrations = false; celebQueue.length = 0")
    try:
        s0 = await pg.evaluate("stars"); await pg.evaluate("dailyHello()")
        await pg.wait_for_selector("#celebrate:not(.hidden)", timeout=4000)
        title = await pg.inner_text("#celTitle")
        assert "Luna" in title and any(w in title for w in ("morning", "afternoon", "evening", "Hello")), f"odd greeting: {title}"
        assert await pg.evaluate("stars") == s0 + 2, "no daily gift"
        assert await pg.evaluate("stats.lastHello") == await pg.evaluate("todayNum()"), "today not remembered"
        await pg.click("#celOk"); await pg.wait_for_selector("#celebrate:not(.hidden)", timeout=4000)
        assert "sticker" in (await pg.inner_text("#celTitle")).lower(), "the sticker the gift earned wasn't celebrated after the hello"
        await dismiss(pg); await pg.evaluate("dailyHello()"); await pg.wait_for_timeout(1200)
        assert not await pg.is_visible("#celebrate") and await pg.evaluate("stars") == s0 + 2, "daily gift given twice in one day"
        for h, word in ((8, "morning"), (14, "afternoon"), (19, "evening")):
            assert word in await pg.evaluate(f"helloFor({h}).title"), f"wrong greeting at {h}:00"
    finally:
        await pg.evaluate("window.__quietCelebrations = true")
    await dismiss(pg); await home(pg)

@test
async def todays_pick(pg, mode):
    # "Rootha's pick": one gentle suggestion on home, the game she plays least, fixed for the day. The first star she
    # earns in it today brings two bonus stars; nothing is lost if she ignores it (no streaks).
    games = await pg.evaluate("Object.keys(GAME_NAMES)")
    keep = await pg.evaluate("JSON.stringify({ xp, stars, plays: Object.fromEntries(Object.keys(GAME_NAMES).map(g => [g, stats['play_' + g]])) })")
    plays = "; ".join(f"stats.play_{g} = {0 if g == 'memory' else 5}" for g in games)
    # a day when the pick is a game, not Magic School (todays_pick_school covers those days)
    await pg.evaluate("(() => { const t0 = todayNum(); for (let d = t0; ; d++) if (seeded('pickschool' + d)() >= 1 / 3 && seeded('pickstudio' + d)() >= 1 / 4){ window.__today = d; break; } })()")
    await pg.evaluate(f"{plays}; stats.pickDay = 0; stats.pickDone = 0; store('luna_stats', stats); go('home', true)")
    assert await pg.evaluate("todayPick()") == "memory", "the pick isn't the least-played game"
    assert await pg.is_visible('[data-go="memory"] .picktag'), "no Rootha's pick tag on the least-played game"
    assert await pg.locator(".picktag:visible").count() == 1, "more than one pick on home"
    await pg.evaluate("window.__said = []; window.__say = say; say = (t, f) => { __said.push(t); __say(t, f); }; go('home')")
    assert "Memory Match" in " ".join(await pg.evaluate("__said")), "home doesn't say today's pick out loud"
    await pg.evaluate("stats.play_memory = 50; go('home', true)")
    assert await pg.evaluate("todayPick()") == "memory", "the pick changed during the day"
    await pg.evaluate("window.__quietCelebrations = false; celebQueue.length = 0")
    try:
        await pg.evaluate("go('count', true)"); s0 = await pg.evaluate("stars"); await pg.evaluate("addStar(1)")
        assert await pg.evaluate("stars") == s0 + 1, "a star in another game paid the pick bonus"
        await pg.evaluate("go('memory', true)"); s0 = await pg.evaluate("stars"); await pg.evaluate("addStar(1)")
        assert await pg.evaluate("stars") == s0 + 3, "no pick bonus for the first star in today's pick"
        await pg.wait_for_selector("#celebrate:not(.hidden)", timeout=4000)
        assert "pick" in (await pg.inner_text("#celTitle")).lower(), "the pick bonus wasn't celebrated"
        await dismiss(pg); s0 = await pg.evaluate("stars"); await pg.evaluate("addStar(1)")
        assert await pg.evaluate("stars") == s0 + 1, "pick bonus paid twice in one day"
    finally:
        # put back the stars and play counts, so later tests' sticker and level-up timing doesn't shift
        await pg.evaluate(f"say = __say; delete window.__today; window.__quietCelebrations = true; const k = {keep}; xp = k.xp; stars = k.stars; "
                          "Object.entries(k.plays).forEach(([g, n]) => { if (n == null) delete stats['play_' + g]; else stats['play_' + g] = n; }); "
                          "store('luna_xp', xp); store('luna_stars', stars); store('luna_stats', stats); renderStars()")
    await home(pg)
    assert not await pg.is_visible('[data-go="memory"] .picktag'), "the pick tag stays after she played it"

@test
async def todays_pick_school(pg, mode):
    # Rootha's pick, part 2: on some days (while a Magic School lesson is left) the pick is Magic School; finishing a new
    # lesson that day brings the two bonus stars. Once every lesson is done, the pick is always a game.
    keep = await pg.evaluate("JSON.stringify({ xp, stars, lessons: stats.lessons, pickDay: stats.pickDay || 0, pickDone: stats.pickDone || 0 })")
    try:
        day = await pg.evaluate("""(() => { const t0 = todayNum(); for (let d = t0; d < t0 + 60; d++) if (seeded('pickschool' + d)() < 1 / 3) return d; })()""")
        lid = await pg.evaluate("CORE[CORE.length - 1].id")
        await pg.evaluate(f"window.__today = {day}; delete stats.lessons['{lid}']; stats.pickDay = 0; stats.pickDone = 0; go('home', true)")
        assert await pg.evaluate("todayPick()") == "school", "no Magic School pick on a school day with a lesson left"
        assert await pg.is_visible('[data-go="school"] .picktag'), "no Rootha's pick tag on Magic School"
        await pg.evaluate("window.__s = []; window.__keepSay = say; say = t => __s.push(String(t)); go('home')")
        assert "Magic School" in " ".join(await pg.evaluate("__s")), "home doesn't say the Magic School pick"
        await pg.evaluate("say = __keepSay; true")  # (a bare function result would be called)
        s0 = await pg.evaluate("stars"); await pg.evaluate(f"startLesson('{lid}'); finishLesson()")
        assert await pg.evaluate("stars") == s0 + 5, "finishing a new lesson on a school-pick day didn't add the two bonus stars"
        await dismiss(pg)
        days = await pg.evaluate(f"""(() => {{ CORE.forEach(l => stats.lessons[l.id] = stats.lessons[l.id] || 1); const out = []; for (let d = {day}; d < {day} + 30; d++){{ window.__today = d; stats.pickDay = 0;
                                     stats.pickDone = 0; out.push(todayPick()); }} return out; }})()""")
        assert "school" not in days, "Magic School was picked after every lesson was done"
    finally:
        await pg.evaluate(f"delete window.__today; const k = {keep}; xp = k.xp; stars = k.stars; stats.lessons = k.lessons;"
                          " stats.pickDay = k.pickDay; stats.pickDone = k.pickDone; store('luna_xp', xp); store('luna_stars', stars);"
                          " store('luna_stats', stats); renderStars()")
        await home(pg)

@test
async def todays_pick_studio(pg, mode):
    # Rootha's pick, part 3: on some days (when she has a creature) the pick is Art Studio, to color one of her creatures;
    # her first new painting that day brings the two bonus stars. With no creatures, Art Studio is never the pick.
    keep = await pg.evaluate("JSON.stringify({ xp, stars, lessons: stats.lessons, pickDay: stats.pickDay || 0, pickDone: stats.pickDone || 0, pets })")
    try:
        await pg.evaluate("CORE.forEach(l => stats.lessons[l.id] = stats.lessons[l.id] || 1); if (!pets.length) pets.push({ id: 'pk', kind: 'unicorn', color: 'P', p: 1, t: 1, power: 'fly', name: 'Pick' })")
        day = await pg.evaluate("(() => { const t0 = todayNum(); for (let d = t0; d < t0 + 90; d++) if (seeded('pickstudio' + d)() < 1 / 4) return d; })()")
        await pg.evaluate(f"window.__today = {day}; stats.pickDay = 0; stats.pickDone = 0; go('home', true)")
        assert await pg.evaluate("todayPick()") == "studio", "no Art Studio pick on a studio day"
        assert await pg.is_visible('[data-go="studio"] .picktag'), "no Rootha's pick tag on Art Studio"
        await pg.evaluate("window.__s = []; window.__keepSay = say; say = t => __s.push(String(t)); go('home')")
        said = " ".join(await pg.evaluate("__s")); await pg.evaluate("say = __keepSay; true")
        assert "Art Studio" in said and "creature" in said, f"home doesn't say the Art Studio pick: {said}"
        await pg.evaluate("go('count', true)"); s0 = await pg.evaluate("stars"); await pg.evaluate("addStar(1)")
        assert await pg.evaluate("stars") == s0 + 1, "a star elsewhere paid the Art Studio pick bonus"
        await pg.evaluate("go('studio', true)"); s0 = await pg.evaluate("stars"); await pg.evaluate("addStar(1)")
        assert await pg.evaluate("stars") == s0 + 3, "a new painting on a studio-pick day didn't add the two bonus stars"
        picks = await pg.evaluate(f"""(() => {{ pets = []; const out = []; for (let d = {day}; d < {day} + 40; d++){{ window.__today = d; stats.pickDay = 0;
                                      stats.pickDone = 0; out.push(todayPick()); }} return out; }})()""")
        assert "studio" not in picks, "Art Studio was picked with no creatures to color"
    finally:
        await pg.evaluate(f"delete window.__today; const k = {keep}; xp = k.xp; stars = k.stars; stats.lessons = k.lessons; pets = k.pets;"
                          " stats.pickDay = k.pickDay; stats.pickDone = k.pickDone; store('luna_xp', xp); store('luna_stars', stars);"
                          " store('luna_stats', stats); renderStars()")
        await home(pg)

@test
async def weekly_challenge(pg, mode):
    # One goal per week (rotating) with a special sticker; progress shows on home and is read aloud.
    await pg.evaluate("window.__chalIdx = CHALLENGES.findIndex(c => c.id === 'casts'); store('luna_week', null); week = loadWeek(); delete badges[weekNo()]; store('luna_badges', badges); go('home', true)")
    assert "Window Magic" in await pg.inner_text("#chalCard"), "home doesn't show this week's challenge"
    s0 = await pg.evaluate("stars")
    await pg.evaluate("chal('faeries', 50)"); assert await pg.evaluate("week.n") == 0, "another game's progress counted"
    for _ in range(4): await pg.evaluate("chal('casts')")
    assert await pg.evaluate("week.n") == 4 and not await pg.evaluate("!!badges[weekNo()]"), "finished too early"
    assert "4" in await pg.inner_text("#chalCard"), "progress not shown on home"
    if mode == "android":
        await pg.click("#chalCard")
        spoken = [c["t"] for c in await pg.evaluate("window.__calls") if isinstance(c, dict) and "t" in c]
        assert "challenge" in spoken[-1].lower() and "4" in spoken[-1], f"challenge not read aloud: {spoken[-1:]}"
    await pg.evaluate("chal('casts')")
    assert await pg.evaluate("badges[weekNo()] && badges[weekNo()].s === CHALLENGES[__chalIdx].sticker"), "no special sticker"
    assert await pg.evaluate("stars") >= s0 + 5, "no bonus stars"
    assert await pg.locator("#chalCard.done").count() == 1, "home card doesn't show it's done"
    s1 = await pg.evaluate("stars"); await pg.evaluate("chal('casts')"); assert await pg.evaluate("stars") == s1, "rewarded twice"
    await pg.evaluate("go('book', true)")
    assert await pg.evaluate("CHALLENGES[__chalIdx].sticker") in await pg.inner_text("#badges"), "challenge sticker not in My Spellbook"
    if mode == "web":
        await pg.evaluate("go('book', true)"); d = await fresh_backup(pg)
        assert d.get("badges", {}).get(str(await pg.evaluate("weekNo()"))) and d.get("week"), "backup is missing challenge stickers or progress"
    # a real game feeds it: Count the Mana
    await pg.evaluate("window.__chalIdx = CHALLENGES.findIndex(c => c.id === 'count'); store('luna_week', null); week = loadWeek(); delete badges[weekNo()]")
    await pg.evaluate("go('count', true)")
    await pg.evaluate("[...document.querySelectorAll('#cAns .ans')].find(b => +b.textContent === total(cCur)).click()")
    assert await pg.evaluate("week.n") == 1, "Count the Mana didn't count toward the challenge"
    await pg.evaluate("delete window.__chalIdx; week = loadWeek(); go('home', true)")

@test
async def secret_garden(pg, mode):
    # Three more secrets live inside games; finding every secret opens the hidden Secret Garden colors.
    await pg.click("[data-go=pop]"); await pg.click("#popGo")
    await pg.evaluate("for (let k = 0; k < 3; k++){ pop.up[0] = { who: POP_WHO.find(w => w[1] === 0), t: 0 }; popHit(0); }")
    assert await pg.evaluate("pop.on"), "waking the owl stopped the game"
    await pg.evaluate("pop.end = Date.now()"); await pg.wait_for_function("!pop.on", timeout=5000)
    await pg.wait_for_function("!!eggs.owl", timeout=3000)  # recorded just after the round's own celebration
    await dismiss(pg); await home(pg)
    await pg.click("[data-go=catch]"); await pg.click("#catchGo")
    await pg.evaluate("for (let k = 0; k < 3; k++){ const el = document.createElement('div'); catchGot({ el, pts: 3 }); }")
    assert await pg.evaluate("tc.on"), "a gem secret interrupted the round"
    await pg.evaluate("tc.end = Date.now()"); await pg.wait_for_function("!tc.on", timeout=5000)
    await pg.wait_for_function("!!eggs.gems", timeout=3000)  # recorded just after the round's own celebration
    await dismiss(pg); await home(pg)
    # with every other secret already found, the last one opens the garden
    await pg.evaluate("EGGS.forEach(e => { if (e.id !== 'ears' && !eggs[e.id]) eggs[e.id] = 1; }); delete eggs.ears; delete owned['theme:garden']; store('luna_eggs', eggs)")
    assert await pg.evaluate("shopHidden(SHOP.find(i => i.id === 'theme:garden'))"), "garden visible before it's unlocked"
    await pg.evaluate("go('school', true); listenMode = true; renderSchool()"); await pg.click('[data-lesson="win"]', force=True)
    while await pg.evaluate("current === 'lesson'"):
        await pg.wait_for_function("current !== 'lesson' || (lsn.lp[lsn.i].t === 'quiz' && !lsn.answered)", timeout=15000)
        if await pg.evaluate("current === 'lesson'"): await pg.click("#lPage .lhalf[data-ok]")
    await pg.wait_for_function("!!eggs.ears", timeout=3000)
    assert await pg.evaluate("!!owned['theme:garden']"), "finding every secret didn't open the Secret Garden"
    await dismiss(pg); await pg.evaluate("listenMode = false; go('shop', true)")
    await pg.click('[data-item="theme:garden"] button')
    assert await pg.evaluate("theme") == "garden" and await pg.evaluate("document.body.classList.contains('theme-garden')"), "garden colors don't apply"
    await pg.click('[data-item="theme:night"] button'); await home(pg)

FCP_NOTICE = ("Luna's Spell Car is unofficial Fan Content permitted under the Fan Content Policy. Not approved/endorsed by Wizards. "
              "Portions of the materials used are property of Wizards of the Coast. ©Wizards of the Coast LLC.")

@test
async def fan_content_notice(pg, mode):
    # Wizards' Fan Content Policy notice, word for word, in the app's grown-ups panel and the README.
    await pg.evaluate("document.querySelector('.grownup').open = true")
    assert (await pg.inner_text("#fcpNotice")).strip() == FCP_NOTICE, "Fan Content notice missing or changed in the app"
    assert FCP_NOTICE in open(os.path.join(ROOT, "README.md"), encoding="utf-8").read(), "Fan Content notice missing from README"
    await pg.evaluate("document.querySelector('.grownup').open = false")

@test
async def creature_backgrounds(pg, mode):
    # Make a Creature: pick where it lives (the magic picture's background), plus the mermaid in the Star Shop.
    await pg.click("[data-go=maker]")
    assert await pg.locator("#bgRow .pick").count() >= 5, "no background choices"
    plain = await pg.evaluate("petImg({ ...draft, bg: 'sparkle' })")
    await pg.click('#bgRow [data-bg="space"]')
    assert await pg.evaluate("draft.bg") == "space" and await pg.evaluate("petImg(draft)") != plain, "background didn't change the picture"
    assert await pg.evaluate("petImg({ kind: draft.kind, color: draft.color, acc: draft.acc }) === petImg({ kind: draft.kind, color: draft.color, acc: draft.acc, bg: 'sparkle' })"), "old creatures' pictures changed"
    assert await pg.locator('#kindRow [data-k="mermaid"].locked').count() == 1 or await pg.evaluate("isOwned('kind:mermaid')"), "mermaid should be a Star Shop creature"
    await pg.evaluate("owned['kind:mermaid'] = 1; renderKindRow()"); await pg.click('#kindRow [data-k="mermaid"]')
    n0 = await pg.evaluate("pets.length"); await pg.click("#savePet"); await dismiss(pg)
    p = await pg.evaluate("pets[pets.length - 1]")
    assert pets_ok(p), f"saved creature lost its kind or background: {p}"
    if mode == "web":
        await pg.evaluate("go('book', true)"); d = await fresh_backup(pg)
        d["pets"] = [dict(p, id="bg1"), dict(p, id="bg2", bg="<script>")]
        await pg.set_input_files("#bkFile", files=[{"name": "b.json", "mimeType": "application/json", "buffer": json.dumps(d).encode()}])
        await pg.wait_for_function("pets.some(x => x.id === 'bg2')", timeout=5000)
        got = await pg.evaluate("[pets.find(x => x.id === 'bg1').bg, pets.find(x => x.id === 'bg2').bg]")
        assert got[0] == "space" and got[1] in (None, "sparkle"), f"restore didn't keep/clean backgrounds: {got}"
        await pg.evaluate("pets = pets.filter(x => !['bg1', 'bg2'].includes(x.id)); store('luna_pets', pets)")
    await pg.evaluate("pets = pets.filter(x => x.id !== %s); store('luna_pets', pets)" % json.dumps(p["id"]))
    await home(pg)

def pets_ok(p): return p and p.get("kind") == "mermaid" and p.get("bg") == "space"

@test
async def parent_stats(pg, mode):
    # For grown-ups: which games she plays and how her first-try accuracy is going. On the device only.
    f0 = await pg.evaluate("stats.play_fog || 0")
    for _ in range(2): await pg.click("[data-go=fog]"); await home(pg)
    assert await pg.evaluate("stats.play_fog") == f0 + 2, "game plays not counted"
    await pg.click("[data-go=count]")
    t0, r0 = await pg.evaluate("[stats.countTries || 0, stats.countFirst || 0]")
    await pg.evaluate("[...document.querySelectorAll('#cAns .ans')].find(b => +b.textContent === total(cCur)).click()")
    await pg.click("#cNext")
    await pg.evaluate("[...document.querySelectorAll('#cAns .ans')].find(b => +b.textContent !== total(cCur)).click()")
    await pg.evaluate("[...document.querySelectorAll('#cAns .ans')].find(b => +b.textContent === total(cCur)).click()")
    assert await pg.evaluate("[stats.countTries, stats.countFirst]") == [t0 + 2, r0 + 1], "first-try accuracy counted wrong"
    await home(pg)
    await pg.evaluate("document.querySelector('.grownup').open = true"); await pg.wait_for_timeout(100)
    txt = await pg.inner_text("#parentStats")
    assert "Magic Fog" in txt and "%" in txt and "first try" in txt, f"grown-up stats missing: {txt[:200]}"
    await pg.evaluate("document.querySelector('.grownup').open = false")

@test
async def parent_stats_game_levels(pg, mode):
    # For grown-ups: each mini game's level (1 to 5), so a parent can see which games have got trickier. Unplayed games stay out.
    keep = await pg.evaluate("JSON.stringify(stats.gxp || {})")
    try:
        await pg.evaluate("stats.gxp = { echo: 30, pop: 12, fog: 0 }; store('luna_stats', stats)")
        await pg.evaluate("document.querySelector('.grownup').open = true"); await pg.wait_for_timeout(100)
        line = await pg.evaluate("[...document.querySelectorAll('#parentStats div')].map(d => d.textContent).find(t => t.startsWith('Game levels')) || ''")
        assert line == "Game levels (1 to 5): Spell Echo 3, Faerie Pop 2", f"game levels line wrong: {line!r}"
        await pg.evaluate("document.querySelector('.grownup').open = false; stats.gxp = {}; store('luna_stats', stats)")
        await pg.evaluate("document.querySelector('.grownup').open = true"); await pg.wait_for_timeout(100)
        assert "Game levels (1 to 5): none yet" in await pg.inner_text("#parentStats"), "no-games case missing"
    finally:
        await pg.evaluate("stats.gxp = JSON.parse(%s); store('luna_stats', stats); document.querySelector('.grownup').open = false" % json.dumps(keep))

@test
async def older_webview_layout(pg, mode):
    """A tablet that never updated its WebView (before Chrome 87/88/111) has no inset, aspect-ratio or color-mix.
    The page is served with those three renamed to something no browser knows, so it lays out the way it does there."""
    old = await pg.context.new_page()
    try:
        async def serve(route):
            html = open((WEB if mode == "web" else AND)[7:], encoding="utf-8").read()
            for a in ("inset:", "aspect-ratio:", "color-mix("): html = html.replace(a, "x-" + a)
            await route.fulfill(body=html, content_type="text/html; charset=utf-8")
        await old.route("**/index.html", serve)
        await old.goto(WEB if mode == "web" else AND); await old.wait_for_timeout(500); await dismiss(old)
        assert not await old.evaluate("CSS.supports('x-inset:0')"), "the pretend old WebView isn't old"
        see = lambda bg: f"getComputedStyle(document.querySelector('{bg}')).backgroundImage + getComputedStyle(document.querySelector('{bg}')).backgroundColor"
        for sel in (".game-btn", ".celebrate .box"):
            assert await old.evaluate(see(sel)) != "nonergba(0, 0, 0, 0)", f"{sel} has no background"
        # the prize covers the screen, wherever the page is, and Yay! can be touched
        await old.evaluate("showCelebrate({ title: 'Yay!', sub: 'You did it', emo: '⭐' })")
        assert await old.evaluate("""() => { const c = document.getElementById('celebrate').getBoundingClientRect(), b = document.getElementById('celOk').getBoundingClientRect();
          return c.top === 0 && Math.round(c.height) === innerHeight && document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2)?.id === 'celOk'; }"""), "Yay! is off the screen"
        await dismiss(old)
        # cards, pools and pads keep their shape and can be told apart
        async def shape(sel, ratio):
            r = await old.evaluate("s => [...document.querySelectorAll(s)].map(e => { const b = e.getBoundingClientRect(); return [b.x, b.y, b.width, b.height]; })", sel)
            assert len(r) > 1, f"no {sel}"
            for x, y, w, h in r: assert w > 40 and abs(w - ratio * h) < .06 * w, f"{sel} is {w:.0f} by {h:.0f}"
            assert len({(round(x), round(y)) for x, y, w, h in r}) == len(r), f"{sel} pile up"
        for game, sel, ratio in (("memory", ".mcard", 3 / 4), ("memory", ".mcard .b", 3 / 4), ("pop", ".hole", 1), ("echo", ".pad", 1)):
            await old.evaluate("g => { go('home', true); go(g); }", game); await old.wait_for_timeout(150)
            await shape(sel, ratio)
        await old.evaluate("go('home', true); document.getElementById('paint').classList.remove('hidden')")
        assert await old.evaluate("""() => { const p = document.getElementById('paint').getBoundingClientRect(), w = document.querySelector('.canvaswrap').getBoundingClientRect(), c = document.getElementById('pCanvas').getBoundingClientRect();
          return p.top === 0 && Math.abs(w.width / w.height - 4 / 3) < .05 && Math.abs(c.height - w.height) < 2; }"""), "the drawing paper lost its shape"
        await old.evaluate("document.getElementById('paint').classList.add('hidden')")
        # mana circles are circles, even where a narrow screen lets them shrink
        await old.evaluate("""document.body.insertAdjacentHTML('beforeend', '<div id="tSlots" class="slots"><span class="slot"></span></div>')""")
        w, h = await old.evaluate("(() => { const b = document.querySelector('#tSlots .slot').getBoundingClientRect(); return [b.width, b.height]; })()")
        assert h > 30 and abs(w - h) < 2, f"a mana circle is {w:.0f} by {h:.0f}"
    finally: await old.close()

@test
async def movie_night(pg, mode):
    # My Spellbook → Movie night: every magic movie she has, back to back, then "The end".
    keep = await pg.evaluate("[...clipKeys]")
    try:
        await pg.evaluate("clipKeys.clear(); go('book', true)")
        assert not await pg.is_visible("#theaterBtn"), "Movie night shown with no movies"
        await pg.evaluate("""(async () => { for (const n of ['Stormcatch Mentor', 'Faerie Mastermind']){ cast[n] = cast[n] || 1;
            const c = CARDS.find(x => x.name === n), k = clipKeyFor(c); await clipDB.put(k, new Blob(['not a real clip'], { type: 'video/mp4' })); clipKeys.add(k); }
            store('luna_cast', cast); go('book', true); })()""")
        assert await pg.is_visible("#theaterBtn"), "no Movie night button"
        names = await pg.evaluate("theaterList().map(c => c.name)")
        assert names[:2] == ["Stormcatch Mentor", "Faerie Mastermind"] or set(names) >= {"Stormcatch Mentor", "Faerie Mastermind"}, f"playlist wrong: {names}"
        await pg.click("#theaterBtn"); assert await pg.is_visible("#theater"), "theater didn't open"
        assert await pg.inner_text("#thName") == names[0], "first movie not showing"
        await pg.click("#thNext"); assert await pg.inner_text("#thName") == names[1], "Next didn't move on"
        # a clip that can't play moves on by itself instead of getting stuck
        await pg.evaluate("theaterAt(theater.list.length - 1)"); await pg.wait_for_function("document.getElementById('thName').textContent.includes('The end')", timeout=6000)
        assert await pg.evaluate("window.__back()") == "stay" and not await pg.is_visible("#theater"), "Back didn't close Movie night"
    finally:
        await pg.evaluate("""async ks => { for (const k of [...clipKeys]) if (!ks.includes(k)) await clipDB.del(k);
            clipKeys.clear(); ks.forEach(k => clipKeys.add(k)); }""", keep)
    await home(pg)

@test
async def kid_tap_targets(pg, mode):
    # Every button Luna taps is at least 52px both ways, on every screen. Grown-up controls are exempt: the grown-ups
    # panel, Backup/Restore, and Game Night (a table tool for the adults).
    small = await pg.evaluate("""(() => { const out = [];
      for (const s of Object.keys(screens)){
        if (s === 'night') continue;
        go(s, true);
        document.querySelectorAll('button, .lopt').forEach(e => {
          if (e.offsetParent === null || e.closest('.grownup') || ['bkSave', 'bkLoad'].includes(e.id)) return;
          const r = e.getBoundingClientRect();
          if (r.width && r.height && (r.width < 52 || r.height < 52)) out.push(`${s}: ${e.id || e.className || e.tagName} "${e.textContent.trim().slice(0, 20)}" ${Math.round(r.width)}x${Math.round(r.height)}`);
        });
      }
      return [...new Set(out)]; })()""")
    # and in the dialogs she opens on top of a screen, which are hidden while the screens are measured
    small += await pg.evaluate("""(() => { const out = [], open = { petModal: () => openPet(pets[0]), viewer: () => { openViewer(CARDS[0]); ['vPlay', 'vMake'].forEach(i => $(i).classList.remove('hidden')); },
        paint: () => $('paint').classList.remove('hidden'), theater: () => $('theater').classList.remove('hidden'),
        storyBox: () => { go('story', true); $('storyBox').classList.remove('hidden'); },  // read again, stop, new story
        lHot: () => { startLesson('parts'); lsn.i = lsn.l.pages.findIndex(p => p.t === 'hot'); renderLessonPage(); },  // find the part
        lOrd: () => { startLesson('turn'); lsn.i = lsn.l.pages.findIndex(p => p.t === 'order'); renderLessonPage(); } };  // put the turn in order
      for (const [id, show] of Object.entries(open)){
        go('book', true); show();
        $(id).querySelectorAll('button').forEach(e => {
          const w = e.offsetWidth, h = e.offsetHeight;  // layout size: the box pops in with a scale animation
          if (w && h && (w < 52 || h < 52)) out.push(`${id}: ${e.id || e.dataset.spot || e.className || e.tagName} "${e.textContent.trim().slice(0, 20)}" ${w}x${h}`);
        });
        $(id).classList.add('hidden');
      }
      magicGen++; $('vMedia').innerHTML = ''; viewerCard = null; go('home', true); stopSpeech(); return [...new Set(out)]; })()""")
    await home(pg)
    assert not small, f"tap targets under 52px: {small}"

@test
async def accent_button_contrast(pg, mode):
    # White text on the green, blue and red buttons (Start/Stop, the right answer, Coloring page, Done, ✓) stays readable
    # (at least 4.5:1) in dark mode too, where the plain accent colors turn light.
    try:
        for scheme in ("light", "dark"):
            await pg.emulate_media(color_scheme=scheme)
            bad = await pg.evaluate("""() => {
              const lum = c => { const m = c.match(/[\\d.]+/g).map(Number), f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
                                 return 0.2126 * f(m[0]) + 0.7152 * f(m[1]) + 0.0722 * f(m[2]); };
              const box = document.createElement('div'); box.style.cssText = 'position:fixed;left:-9999px';
              box.innerHTML = '<button class="bigplay">a</button><button class="bigplay stop">a</button><button class="ans right">1</button>'
                + '<div class="paint"><div class="pbar2"><button class="done">a</button></div></div><div class="orderdone"><span>a</span></div><div class="ltile done">a</div>';
              document.body.appendChild(box);
              const els = [...box.querySelectorAll('button, .orderdone span')].map(e => [e.className || e.parentElement.className, getComputedStyle(e)])
                .concat([['stColor', getComputedStyle($('stColor'))], ['ltile ✓', getComputedStyle(box.querySelector('.ltile'), '::after')]]);
              const out = {};
              for (const [n, cs] of els){ const a = lum(cs.color), b = lum(cs.backgroundColor), r = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
                if (r < 4.5) out[n] = Math.round(r * 100) / 100; }
              box.remove(); return out; }""")
            assert not bad, f"{scheme}: white text on accent buttons is hard to read: {bad}"
    finally:
        await pg.emulate_media(color_scheme="light")

@test
async def every_screen_speaks(pg, mode):
    # Luna can't read yet: every screen says out loud what it is and what to do when she opens it.
    try:
        silent = await pg.evaluate("""(() => { window.__keepSay = say; let said = []; say = (t, f) => { said.push(String(t)); };
          const out = [];
          for (const s of Object.keys(screens)){ if (s === 'lesson' || s === 'home') continue; go('home', true); said = []; go(s); if (!said.length) out.push(s); }
          go('book'); window.__bookSaid = said.join(' ');
          return out; })()""")
        assert not silent, f"these screens open without a word: {silent}"
        assert "sticker" in (await pg.evaluate("__bookSaid")).lower(), "My Spellbook doesn't mention her stickers"
    finally:
        await pg.evaluate("say = window.__keepSay; delete window.__keepSay"); await home(pg)

@test
async def reduced_motion_calm(pg, mode):
    # With "reduce motion" on, nothing decorative loops forever (pulses, glows, twinkles), on any screen or mid-play state.
    try:
        await pg.emulate_media(reduced_motion="reduce")
        loops = await pg.evaluate("""(() => { const out = new Set(), scan = s => document.getAnimations().forEach(a => {
              if (a.playState === 'running' && a.effect.getTiming().iterations === Infinity){ const t = a.effect.target;
                out.add(`${s}: ${a.animationName} on ${t.id || t.className}${a.effect.pseudoElement || ''}`); } });
          for (const s of Object.keys(screens)){ if (s === 'lesson') continue; go(s, true); scan(s); }
          const flip = (el, cls, s) => { el.classList.add(cls); scan(s); el.classList.remove(cls); };
          go('shop', true); flip(document.querySelector('.shopitem button'), 'armed', 'shop armed');
          go('night', true); $('ntSetup').classList.add('hidden'); $('ntGame').classList.remove('hidden');
          flip($('ntNextTurn'), 'go', 'night turn'); $('ntGame').classList.add('hidden'); $('ntSetup').classList.remove('hidden');
          go('maker', true); flip(document.querySelector('.preview-wrap'), 'painting', 'maker painting');
          $('celebrate').classList.remove('hidden'); $('celEmo').classList.remove('hidden');
          flip(document.querySelector('#celebrate .box'), 'treasure', 'treasure'); $('celEmo').classList.add('hidden'); $('celebrate').classList.add('hidden');
          return [...out]; })()""")
        assert not loops, f"still looping with reduce motion on: {loops}"
    finally:
        await pg.emulate_media(reduced_motion="no-preference")
        await home(pg)

@test
async def level_line_contrast(pg, mode):
    # The home "Level 6 · Rainbow Wizard" line is readable (at least 4.5:1 on the page) in every theme, light and dark.
    try:
        for scheme in ("light", "dark"):
            await pg.emulate_media(color_scheme=scheme)
            bad = await pg.evaluate("""() => {
              const rgb = c => { const m = c.match(/[\\d.]+/g).map(Number); return c.startsWith('color(') ? m.map(v => v * 255) : m; };
              const lum = c => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
                                 return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
              const keep = theme, out = {}; go('home', true);
              for (const t of Object.keys(THEMES)){ theme = t; applyTheme();
                const a = lum(rgb(getComputedStyle($('lvlLine')).color)), b = lum(rgb(getComputedStyle(document.body).backgroundColor));
                const r = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05); if (r < 4.5) out[t] = Math.round(r * 100) / 100; }
              theme = keep; applyTheme(); return out; }""")
            assert not bad, f"{scheme}: the level line is hard to read in {bad}"
    finally:
        await pg.emulate_media(color_scheme="light")

@test
async def button_contrast(pg, mode):
    # White text on filled buttons stays readable (at least 4.5:1) in every app theme, light and dark.
    try:
        for scheme in ("light", "dark"):
            await pg.emulate_media(color_scheme=scheme)
            r = await pg.evaluate("""() => {
              const lum = c => { const m = c.match(/[\\d.]+/g).map(Number), f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
                                 return 0.2126 * f(m[0]) + 0.7152 * f(m[1]) + 0.0722 * f(m[2]); };
              const keep = theme, probe = document.createElement('div'); probe.style.background = 'var(--btn)'; document.body.appendChild(probe);
              const out = {};
              for (const t of Object.keys(THEMES)){ theme = t; applyTheme(); const c = getComputedStyle(probe).backgroundColor;
                out[t] = /rgba\\(.*,\\s*0\\)$/.test(c) || c === 'transparent' ? 0 : 1.05 / (lum(c) + 0.05); }
              theme = keep; applyTheme(); probe.remove(); return out; }""")
            bad = {t: round(v, 2) for t, v in r.items() if v < 4.5}
            assert not bad, f"{scheme}: white text on buttons is hard to read in {bad}"
    finally:
        await pg.emulate_media(color_scheme="light")

@test
async def plane_adventure_theme(pg, mode):
    # Plane adventure colors for a flight: sky/clouds decor, a window-seat scene on Window Magic, and a boarding-pass
    # reward card. Visual only: free to pick, no gameplay change, readable in light and dark.
    try:
        await pg.evaluate("go('shop', true)")
        await pg.click('[data-item="theme:plane"] button')
        assert await pg.evaluate("theme === 'plane' && document.body.classList.contains('theme-plane')"), "plane theme not applied"
        assert await pg.locator("#planeDecor svg").count() >= 1, "no sky/clouds decor with the plane theme"
        await pg.evaluate("go('window', true)")
        assert await pg.locator("#seatScene svg").is_visible(), "no window-seat scene on Window Magic"
        box = await pg.locator("#seatScene").bounding_box()
        assert box and box["height"] <= 150, f"window-seat scene is too tall ({box}), it would push the game down"
        await pg.evaluate("showCelebrate({ emo: '✈️', title: 'Boarding pass!', sub: 'Luna, gate A1', spoken: 'Your boarding pass!', boarding: { name: 'Luna', from: 'Home', to: 'Adventure', gate: 'A1', seat: '1A' } })")
        bp = pg.locator("#celebrate .box.boarding svg")
        assert await bp.count() == 1, "no boarding-pass card"
        txt = await bp.inner_text() if False else await pg.evaluate("document.querySelector('#celebrate .box.boarding svg').textContent")
        assert "Luna" in txt and "A1" in txt and "1A" in txt, f"boarding pass is missing her details: {txt!r}"
        r = await pg.evaluate("(() => { const b = document.querySelector('#celebrate .box').getBoundingClientRect(); return [b.left, b.right, innerWidth]; })()")
        assert r[0] >= 0 and r[1] <= r[2], f"boarding pass overflows the screen {r}"
        await dismiss(pg)
        await pg.evaluate("go('home', true)")
        assert await pg.locator("#seatScene").count() == 0 or not await pg.locator("#seatScene").is_visible(), "window-seat scene shows outside Window Magic"
        await pg.evaluate("theme = 'night'; applyTheme(); go('window', true)")
        assert not await pg.locator("#seatScene").is_visible(), "window-seat scene shows without the plane theme"
        assert await pg.locator("#planeDecor").count() == 0, "plane decor left behind after switching theme"
    finally:
        await pg.evaluate("theme = 'night'; store('luna_theme', theme); applyTheme(); go('home', true)")

@test
async def pegasus(pg, mode):
    # Pegasus: a Star Shop creature drawn as a horse with real feathered wings (no pegasus emoji on older tablets).
    k = await pg.evaluate("KINDS.find(k => k.id === 'pegasus')")
    assert k and k.get("shop") and k.get("wings"), f"no winged pegasus in the shop: {k}"
    white = """(p => { const d = petArt(p).getContext('2d').getImageData(200, 10, 200, 150).data; let n = 0;
               for (let i = 0; i < d.length; i += 4) if (d[i] > 235 && d[i + 1] > 235 && d[i + 2] > 235) n++; return n; })"""
    with_wings = await pg.evaluate(f"{white}({{ kind: 'pegasus', color: 'P', acc: 'none', bg: 'space' }})")
    without = await pg.evaluate(f"(() => {{ const k = KINDS.find(k => k.id === 'pegasus'); k.wings = false; for (const c in artCache) delete artCache[c];"
                                f" const n = {white}({{ kind: 'pegasus', color: 'P', acc: 'none', bg: 'space' }}); k.wings = true; for (const c in artCache) delete artCache[c]; return n; }})()")
    assert with_wings - without > 1500, f"wings not drawn (white px {with_wings} vs {without})"
    await pg.click("[data-go=maker]")
    assert await pg.locator('#kindRow [data-k="pegasus"] svg').count() == 1, "picker has no pegasus icon"
    await home(pg)

@test
async def restore_rejects_html_ids(pg, mode):
    # A crafted backup file can't inject markup through creature or painting ids (they reach the gallery's HTML).
    if mode != "web": return
    await pg.evaluate("go('book', true)"); d = await fresh_backup(pg)
    bad = '"><img src=x onerror="window.__xss=1">'
    img = await pg.evaluate("(() => { const c = document.createElement('canvas'); c.width = 8; c.height = 6; return c.toDataURL('image/jpeg', .8); })()")
    d["drawings"] = [{"id": bad, "img": img, "at": 1}]
    d["pets"] = [{"id": bad + "p", "kind": "unicorn", "color": "P", "p": 1, "t": 1, "power": "fly", "name": "Safe"}]
    await pg.set_input_files("#bkFile", files=[{"name": "b.json", "mimeType": "application/json", "buffer": json.dumps(d).encode()}])
    await pg.wait_for_function("drawings.some(x => x.img.length < 2000) && pets.some(x => x.name === 'Safe')", timeout=5000)
    await pg.evaluate("cloudCaps = { video: true }; go('studio', true)"); await pg.wait_for_timeout(300)
    assert not await pg.evaluate("window.__xss"), "markup in a restored id ran script"
    # and the gallery itself never builds markup from an id (even one that skipped restore's checks)
    await pg.evaluate("i => { drawings.push({ id: i, img: drawings[0].img, at: 1 }); renderStudio(); }", bad + "2"); await pg.wait_for_timeout(200)
    assert not await pg.evaluate("window.__xss"), "the gallery built markup from a painting id"
    await pg.evaluate("i => { drawings = drawings.filter(x => x.id !== i); }", bad + "2")
    ids = await pg.evaluate("drawings.concat(pets).map(x => x.id)")
    assert all(__import__("re").fullmatch(r"[A-Za-z0-9_-]{1,40}", i) for i in ids), f"unsafe ids kept: {ids[-3:]}"
    await pg.evaluate("cloudCaps = null; drawings = drawings.filter(x => x.img.length >= 2000); store('luna_drawings', drawings); pets = pets.filter(x => x.name !== 'Safe'); store('luna_pets', pets)")
    await home(pg)

@test
async def restore_rejects_bad_images(pg, mode):
    # Images in a backup must be real base64 data URLs: a quote can't break out of an <img src="..."> anywhere.
    if mode != "web": return
    await pg.evaluate("go('book', true)"); d = await fresh_backup(pg)
    bad = 'data:image/png;base64,AA" onerror="window.__xss2=1'
    d["drawings"] = [{"id": "badimg1", "img": bad, "at": 1}]
    d["pets"] = [{"id": "badpet1", "kind": "unicorn", "color": "P", "p": 1, "t": 1, "power": "fly", "name": "Sneaky", "art": bad}]
    await pg.set_input_files("#bkFile", files=[{"name": "b.json", "mimeType": "application/json", "buffer": json.dumps(d).encode()}])
    await pg.wait_for_timeout(600)
    assert not await pg.evaluate("drawings.some(x => x.id === 'badimg1') || pets.some(x => x.id === 'badpet1')"), "restore kept a quote-breaking image"
    # even data that skipped restore's checks never reaches markup as a raw src
    await pg.evaluate("""b => { drawings.push({ id: 'badimg2', img: b, at: 1 }); pets.push({ id: 'badpet2', kind: 'unicorn', color: 'P', p: 1, t: 1, power: 'fly', name: 'Sneaky2', art: b });
        cloudCaps = { video: true }; renderBook(); go('studio', true); go('window', true); }""", bad)
    await pg.wait_for_timeout(300)
    assert not await pg.evaluate("window.__xss2"), "a bad image src ran script"
    await pg.evaluate("drawings = drawings.filter(x => x.id !== 'badimg2'); pets = pets.filter(x => x.id !== 'badpet2'); cloudCaps = null")
    await home(pg)

@test
async def more_scenes(pg, mode):
    # Sticker scene part 2: beach, space, and under-the-sea pictures, each keeping its own stickers (and in backups).
    await pg.evaluate("window.__xp0 = xp; xp = Math.max(xp, 40); go('book', true)"); await pg.click("#scOpen")
    castle_bg = await pg.evaluate("getComputedStyle(document.getElementById('scStage')).backgroundImage")
    seen = set()
    for k in ("beach", "space", "sea"):
        await pg.click(f"[data-scene={k}]")
        assert await pg.evaluate("scene.bg") == k and await pg.get_attribute("#scStage", "data-bg") == k, f"{k} scene didn't open"
        bg = await pg.evaluate("getComputedStyle(document.getElementById('scStage')).backgroundImage")
        assert bg != castle_bg and bg not in seen, f"{k} has no picture of its own"; seen.add(bg)
        assert await pg.locator("#scStage .sc-deco").count() >= 3, f"{k} has no decorations"
    await pg.click("#scTray button >> nth=0")
    assert await pg.evaluate("scene.items.sea.length") >= 1, "sticker not placed in the sea"
    if mode == "web":
        await pg.evaluate("go('book', true)"); d = await fresh_backup(pg)
        assert d["scene"]["items"].get("sea"), "backup is missing the sea stickers"
    await pg.evaluate("scene.items.sea = []; scene.bg = 'castle'; saveScene(); xp = __xp0"); await home(pg)

@test
async def save_names_what_it_saved(pg, mode):
    # On the tablet, the "saved to Downloads" note and the open-it chooser name what was saved:
    # the creature cards, the diploma, the sticker scene or the backup (not "Cards" for all of them).
    if mode != "android": return
    got = await pg.evaluate("""async () => { const out = {};
      for (const f of ["Lunas_Creature_Cards.pdf", "Lunas_Magic_School_Diploma.pdf", "Lunas_Sticker_Scene.pdf", "luna-spellbook-2026-12-29.json"]){
        const n0 = __calls.length; await downloadsCap.save({ filename: f, data: new Blob(["x"]) });
        const c = __calls.slice(n0).find(c => c && c.saved === f); out[f] = c ? c.what : "not saved"; }
      return out; }""")
    assert got == {"Lunas_Creature_Cards.pdf": "Cards", "Lunas_Magic_School_Diploma.pdf": "Diploma",
                   "Lunas_Sticker_Scene.pdf": "Sticker scene", "luna-spellbook-2026-12-29.json": "Backup"}, got

@test
async def print_scene(pg, mode):
    # "Print my scene": the sticker picture (background, decorations, her stickers) as a PDF for the fridge.
    await pg.evaluate("window.__xp0 = xp; xp = Math.max(xp, 40); scene.bg = 'beach'; scene.items.beach = []; saveScene(); go('book', true)")
    await pg.click("#scOpen")
    assert not await pg.is_visible("#scPrint"), "Print shown for an empty picture"
    await pg.click("#scTray button >> nth=0"); await pg.click("#scTray button >> nth=1")
    assert await pg.is_visible("#scPrint"), "no Print my scene button"
    plain = await pg.evaluate("(() => { const keep = scene.items.beach; scene.items.beach = []; const a = sceneCanvas().toDataURL(); scene.items.beach = keep; return a; })()")
    assert plain != await pg.evaluate("sceneCanvas().toDataURL()"), "stickers not drawn in the printed picture"
    assert await pg.evaluate("(() => { const c = sceneCanvas(); return c.width > c.height; })()"), "print should be landscape"
    await pg.click("#scPrint"); await pg.wait_for_timeout(2500)
    if mode == "web": names = [x["filename"] for x in await pg.evaluate("window.__saved")]
    else: names = [c["saved"] for c in await pg.evaluate("window.__calls") if isinstance(c, dict) and "saved" in c]
    assert any("Sticker_Scene" in n and n.endswith(".pdf") for n in names), f"scene PDF not saved ({names[-3:]})"
    await pg.evaluate("scene.items.beach = []; scene.bg = 'castle'; saveScene(); xp = __xp0"); await home(pg)

@test
async def sticker_sizes(pg, mode):
    # Tap a sticker on the picture to make it bigger (normal → bigger → biggest → normal). Saved, printed, and backed up.
    await pg.evaluate("window.__xp0 = xp; xp = Math.max(xp, 40); scene.bg = 'meadow'; scene.items.meadow = []; saveScene(); go('book', true)")
    await pg.click("#scOpen"); await pg.click("#scTray button >> nth=0")
    st = pg.locator("#scStage .sc-st").first
    size = lambda: pg.evaluate("parseFloat(getComputedStyle(document.querySelector('#scStage .sc-st')).fontSize)")
    small = await size(); plain = await pg.evaluate("sceneCanvas().toDataURL()")
    await st.click(); assert await size() > small * 1.3 and await pg.evaluate("scene.items.meadow[0].z") == 1.5, "tap didn't make it bigger"
    assert await pg.evaluate("sceneCanvas().toDataURL()") != plain, "the print ignores sticker size"
    await pg.locator("#scStage .sc-st").first.click(); assert await pg.evaluate("scene.items.meadow[0].z") == 2, "second tap didn't make it biggest"
    await pg.locator("#scStage .sc-st").first.click(); assert not await pg.evaluate("scene.items.meadow[0].z > 1"), "third tap didn't go back to normal"
    assert abs(await size() - small) < 1, "size didn't come back"
    await pg.locator("#scStage .sc-st").first.click()
    assert await pg.evaluate("load('luna_scene').items.meadow[0].z") == 1.5, "size not saved"
    if mode == "web":
        await pg.evaluate("go('book', true)"); d = await fresh_backup(pg)
        d["scene"]["items"]["meadow"] = [{"id": "big1", "s": d["scene"]["items"]["meadow"][0]["s"], "x": .5, "y": .5, "z": 2},
                                         {"id": "bad z", "s": d["scene"]["items"]["meadow"][0]["s"], "x": .3, "y": .3, "z": 99}]
        await pg.evaluate("scene.items.meadow = []; saveScene()")
        await pg.set_input_files("#bkFile", files=[{"name": "b.json", "mimeType": "application/json", "buffer": json.dumps(d).encode()}])
        await pg.wait_for_function("scene.items.meadow.length === 2", timeout=5000)
        got = await pg.evaluate("scene.items.meadow.map(i => [i.id, i.z || 1])")
        assert got[0] == ["big1", 2] and got[1][1] == 1 and got[1][0] != "bad z", f"restore didn't keep/clean sizes and ids: {got}"
    await pg.evaluate("scene.items.meadow = []; scene.bg = 'castle'; saveScene(); xp = __xp0"); await home(pg)

@test
async def bucket_bridges_gaps(pg, mode):
    # Kids' drawings rarely close: the 🪣 bucket bridges small gaps in her lines, fills right up to them, and big openings still let paint through.
    async def ring(gap_deg):
        return await pg.evaluate("""g => { pWall = null; px.fillStyle = '#fff'; px.fillRect(0, 0, pc.width, pc.height);
            px.strokeStyle = '#1E1033'; px.lineWidth = 8; px.beginPath(); px.arc(480, 360, 200, (g / 2) * Math.PI / 180, (360 - g / 2) * Math.PI / 180); px.stroke();
            floodFill(480, 360, '#FF0000'); const at = (x, y) => Array.from(px.getImageData(x, y, 1, 1).data.slice(0, 3));
            return { outside: at(900, 360), far: at(40, 40), nearLine: at(480 - 193, 360) }; }""", gap_deg)
    await pg.click("[data-go=studio]"); await pg.click("#stNew")
    small = await ring(2)  # about 7 px gap at the right edge
    assert small["outside"] == [255, 255, 255] and small["far"] == [255, 255, 255], f"paint leaked through a small gap: {small}"
    assert small["nearLine"] == [255, 0, 0], f"pale gap left next to the line: {small}"
    big = await ring(18)  # about 63 px opening
    assert big["far"] == [255, 0, 0], f"a big opening should let paint through: {big}"
    await pg.evaluate("px.clearRect(0, 0, pc.width, pc.height); pUndoStack = []"); await pg.click("#pCancel"); await home(pg)

@test
async def bonus_lessons(pg, mode):
    for lid in await pg.evaluate("LESSONS.filter(l => l.bonus).map(l => l.id)"):
        await pg.evaluate("go('school', true)"); await pg.click(f'[data-lesson="{lid}"]', force=True)
        for _ in range(await pg.evaluate("lsn.l.pages.length")): await solve_page(pg)
        await dismiss(pg)
        assert await pg.evaluate(f"!!stats.lessons['{lid}']"), f"bonus lesson {lid} not recorded"
    assert await pg.evaluate("LESSONS.some(l => l.id === 'practice4') && LESSONS.some(l => l.id === 'instants')"), "new bonus lessons missing"
    await home(pg)

@test
async def game_levels_and_trophies(pg, mode):
    await pg.evaluate("window.__quietCelebrations = false; stats.gxp = { pop: 9 }; go('pop', true); stars = 0; addStar(1)")
    await pg.wait_for_function("!document.getElementById('celebrate').classList.contains('hidden')", timeout=4000)
    assert "Faerie Pop: level 2" in await pg.inner_text("#celTitle"), "no game level-up celebration"
    assert await pg.evaluate("gameLevel('pop')") == 2 and await pg.evaluate("stars") == 4, "game level or bonus stars wrong"
    await pg.evaluate("window.__quietCelebrations = true"); await dismiss(pg)
    await pg.evaluate("go('lesson', true); addStar(1)")  # lessons don't count toward any game
    assert await pg.evaluate("Object.keys(stats.gxp).join()") == "pop", "stars outside games leaked into a game level"
    await pg.evaluate("stats.gxp = { fog: 30, echo: 100 }; go('stars', true)")
    txt = await pg.inner_text("#gGrid")
    assert "Spell Echo" in txt and "top level" in txt and "Level 3" in txt, "trophy grid wrong"
    await pg.evaluate("go('fog', true)"); assert await pg.locator("#fogOpts button").count() == 4, "Magic Fog level 3 should offer 4 choices"
    await pg.evaluate("stats.gxp = {}; go('fog', true)"); assert await pg.locator("#fogOpts button").count() == 3, "Magic Fog level 1 should offer 3 choices"
    await home(pg)

async def win_round(pg, g, rk):
    """Play one winning round of game g the way she would, on the screen that is already open."""
    if g == "window":
        if rk:
            c = await pg.evaluate("(c => ({ u: c.u, r: c.r, g: c.g }))(wishCard())")
            for _ in range(c["u"]): await pg.click("#addBlue")
            for _ in range(c["r"] + c["g"]): await pg.click("#addRed")
            await pg.click("#wishBox .mini", force=True)
        else:
            for _ in range(3): await pg.click("#addPurple")
            await pg.click("#shelf .mini.ready >> nth=0", force=True)
    elif g == "bubbles":
        await pg.evaluate("(() => { let n = 0; while (bb.on && n++ < 300){ const need = bb.slots.find(s => !s.full); const b = [...document.querySelectorAll('.bub:not(.popped)')].find(x => need.k === 'N' || x.classList.contains(need.k));"
                          " if (!b){ $('bubField').innerHTML = ''; spawnBubble(); continue; } b.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true })); } })()")
    elif g == "memory":
        pairs = {}
        for i, k in enumerate(await pg.evaluate("mem.map(m => m.k)")): pairs.setdefault(k, []).append(i)
        for a, b in pairs.values():
            await pg.click(f"#memGrid .mcard >> nth={a}"); await pg.click(f"#memGrid .mcard >> nth={b}")
            await pg.wait_for_function(f"mem[{a}].done && !memLock", timeout=4000)
        await pg.wait_for_selector("#celebrate:not(.hidden)", timeout=5000)
    elif g == "count":
        await pg.evaluate("[...document.querySelectorAll('#cAns .ans')].find(b => +b.textContent === total(cCur) - cHave).click()")
    elif g == "battle":
        await pg.evaluate("document.querySelector(`#battle .yesno .ans[data-yes='${bAtk.p + (bAtk2 ? bAtk2.p : 0) + (bTwist ? 2 : 0) >= bDef.t ? 1 : 0}']`).click()")
    elif g == "says":
        # every move is a real "Rootha says" that earns its star
        await pg.evaluate("window.__r = Math.random; let k = 0; Math.random = () => (++k * 0.047) % 0.3; true")
        s0 = await pg.evaluate("stars"); await pg.click("#saysPlay")
        await pg.wait_for_function(f"stars > {s0}", timeout=15000)
        await pg.evaluate("Math.random = __r; true"); await pg.click("#saysPlay")
    elif g == "echo":
        s0 = await pg.evaluate("stars"); await pg.click("#echoGo")
        for _ in range(6):
            await pg.wait_for_function("echo.on && !echo.busy && echo.pos === 0 && $('echoHint').textContent.includes('Your turn')", timeout=20000)  # not the start delay
            seq = await pg.evaluate("echo.back ? echo.seq.slice().reverse() : echo.seq.slice()")
            for k in seq: await pg.click(f'[data-pad="{k}"]')
            if await pg.evaluate("stars") > s0: break
    elif g == "pop":
        await pg.click("#popGo")
        await pg.evaluate("(() => { for (let n = 0; n < 300; n++){ popShow(); const i = Object.keys(pop.up).find(k => pop.up[k].who[1] === 1 && (!pop.rk || pop.up[k].color === pop.call)); if (i !== undefined){ popHit(+i); return; }"
                          " Object.keys(pop.up).forEach(k => { clearTimeout(pop.up[k].t); popHide(+k); }); } })()")
        assert await pg.evaluate("pop.score") >= 1, "no faerie caught"
        await pg.evaluate("pop.end = Date.now()"); await pg.wait_for_function("!pop.on", timeout=5000)
    elif g == "fog":
        await pg.evaluate(FOG_RIGHT)
    elif g == "catch":
        await pg.click("#catchGo")
        drop = "v => { catchSpawn(v); const it = tc.items[tc.items.length - 1]; it.x = tc.x; it.y = 0.8; catchAdvance(0.2); }"
        if rk:
            while await pg.evaluate("tc.chests") < 1: await pg.evaluate(drop, await pg.evaluate("Math.min(3, tc.need - tc.sum)"))
        else:
            await pg.evaluate(drop, 1); await pg.evaluate("tc.end = Date.now()"); await pg.wait_for_function("!tc.on", timeout=5000)
    elif g == "party":
        idx = await pg.evaluate("(function f(i, left){ if (left === 0) return []; if (i >= party.hand.length) return null; const a = f(i + 1, left - total(party.hand[i])); return a ? [i, ...a] : f(i + 1, left); })(0, party.need)")
        for i in idx: await pg.click(f"#ptHand button >> nth={i}")
    elif g == "words":
        for c in await pg.evaluate("wd.word"): await pg.locator(f'#wTiles .wtile[data-c="{c}"]:not([disabled])').first.click()

ROCKET_GAMES = ["window", "bubbles", "memory", "count", "battle", "says", "echo", "pop", "fog", "catch"]

async def sweep_games(pg, mode, games):
    for g in games:
        for level, xp0 in ((1, 0), (2, 9), (3, 24), (4, 49), (5, 99), (5, 150)):  # each win carries her over the next step
            await dismiss(pg); await pg.evaluate(f"go('home', true); stats.gxp = {{ {g}: {xp0} }}; stats.big = {{}}; go('{g}', true)")
            s0 = await pg.evaluate("stars")
            await win_round(pg, g, False)
            assert await pg.evaluate("stars") > s0 and await pg.evaluate(f"gameXP('{g}')") > xp0, f"{g} level {level}: no star for winning"
            assert await pg.evaluate(f"gameLevel('{g}')") >= level, f"{g}: level {level} not reached"
            if xp0 == 150: await snap(pg, mode, f"level5-{g}")
            await dismiss(pg)
        if g in ROCKET_GAMES:
            await dismiss(pg); await pg.evaluate(f"go('home', true); stats.gxp = {{ {g}: 150 }}; stats.big = {{ {g}: true }}; stats.rocket = {{}}; go('{g}', true)")
            await win_round(pg, g, True)
            assert await pg.evaluate(f"stats.rocket.{g} >= 1"), f"{g}: no rocket win at level 5"
            await snap(pg, mode, f"rocket5-{g}")
            await dismiss(pg)

@test
async def sweep_levels_cards(pg, mode):
    async with fresh(pg, mode, fast=True) as pg:
        await sweep_games(pg, mode, ["window", "bubbles", "memory", "count", "battle", "party"])

@test
async def sweep_levels_play(pg, mode):
    async with fresh(pg, mode, fast=True) as pg:
        await sweep_games(pg, mode, ["says", "echo", "pop", "fog", "catch", "words"])

@test
async def celebrations_wait_for_the_round(pg, mode):
    # A level-up earned mid-round must not cover Spell Echo's next pattern or talk over Rootha Says.
    shown = "!document.getElementById('celebrate').classList.contains('hidden')"
    keep = await pg.evaluate("[xp, stars]")  # a fixed star count, so no sticker or level of its own lands in the middle
    try:
        await pg.evaluate("xp = 42; stars = 42")
        await pg.evaluate("window.__quietCelebrations = false; celebQueue.length = 0; stats.gxp = { echo: 9 }; echo.best = 99")
        await pg.click("[data-go=echo]"); await pg.click("#echoGo")
        for n in (1, 2, 3):
            await pg.wait_for_function(f"echo.on && !echo.busy && echo.seq.length === {n}", timeout=12000)
            for k in await pg.evaluate("echo.seq"): await pg.click(f'[data-pad="{k}"]')
        assert await pg.evaluate("gameLevel('echo')") == 2, "round 3's star didn't reach Spell Echo level 2"
        await pg.wait_for_timeout(1600)  # the queue used to open the overlay after 900 ms, over round 4's pattern
        assert await pg.evaluate("echo.on") and not await pg.evaluate(shown), "a celebration covered Spell Echo mid-game"
        await pg.wait_for_function("!echo.busy", timeout=12000)
        for _ in range(2):
            wrong = await pg.evaluate("['U','R','P','G'].find(k => k !== echo.seq[echo.pos])")
            await pg.click(f'[data-pad="{wrong}"]'); await pg.wait_for_timeout(200)
            if await pg.evaluate("echo.on"): await pg.wait_for_function("!echo.busy", timeout=12000)
        await pg.wait_for_function(shown, timeout=4000)
        assert "Spell Echo: level 2" in await pg.inner_text("#celTitle"), "the level-up never came after the game"
        await pg.click("#celOk")
        await pg.evaluate("stats.gxp = { says: 9 }; go('says', true)"); await pg.click("#saysPlay")
        await pg.evaluate("addStar(1)")  # a star for a right move, mid-game
        await pg.wait_for_timeout(1600)
        assert await pg.evaluate("saysOn") and not await pg.evaluate(shown), "a celebration interrupted Rootha Says"
        await pg.click("#saysPlay"); await pg.wait_for_function(shown, timeout=4000)
        assert "Rootha Says: level 2" in await pg.inner_text("#celTitle"), "Rootha Says level-up lost"
    finally:
        await pg.evaluate("k => { [xp, stars] = k; store('luna_xp', xp); store('luna_stars', stars); renderStars(); }", keep)
        await pg.evaluate("window.__quietCelebrations = true; stats.gxp = {}; echo.best = load('luna_echo_best', 0)"); await dismiss(pg); await home(pg)

@test
async def game_difficulty(pg, mode):
    await pg.evaluate("stats.gxp = { memory: 25, count: 25, battle: 25 }")
    await pg.click("[data-go=memory]"); assert await pg.locator("#memGrid .mcard").count() == 16, "Memory level 3 should have 8 pairs"
    await pg.evaluate("stats.gxp = {}; go('memory', true)"); assert await pg.locator("#memGrid .mcard").count() == 12, "Memory level 1 should have 6 pairs"
    await pg.evaluate("stats.gxp = { count: 25 }; go('count', true)")
    await pg.click("#cCost button >> nth=0"); assert await pg.inner_text("#cRun") == "?", "Count level 3 should hide the running total"
    # Who Wins twist: Prismari Command's 2 damage adds to the attacker's power
    await pg.evaluate("stats.gxp = { battle: 25 }; go('battle', true)")
    ok = await pg.evaluate("""(() => { for (let i = 0; i < 60; i++){ newBattle(); if (bTwist) break; }
      if (!bTwist) return 'no twist in 60 tries';
      const want = bAtk.p + 2 >= bDef.t;
      document.querySelector(`#battle .yesno .ans[data-yes="${want ? 1 : 0}"]`).click();
      return document.getElementById('bNext').classList.contains('hidden') ? 'right answer rejected' : (document.getElementById('bExplain').textContent.includes('2 + ') ? 'ok' : 'no sum shown'); })()""")
    assert ok == "ok", f"battle twist: {ok}"
    await pg.evaluate("stats.gxp = {}"); await home(pg)

STACK = None

async def stroke(pg):
    box = await pg.locator("#pCanvas").bounding_box()
    await pg.mouse.move(box["x"] + 60, box["y"] + 60); await pg.mouse.down(); await pg.mouse.move(box["x"] + 160, box["y"] + 140, steps=6); await pg.mouse.up()

@test
async def kid_friendly_asks(pg, mode):
    # Questions are a big spoken pop-up with picture buttons (never a browser dialog), and art is never lost by accident.
    await pg.click("[data-go=book]"); keep = await pg.evaluate("pets[pets.length - 1]"); n0 = await pg.evaluate("pets.length")
    await pg.click("#petBook .bk >> nth=0"); await pg.click("#pmDel")
    assert await pg.is_visible("#ask"), "removing a creature didn't ask"
    if mode == "android":
        spoken = [c["t"] for c in await pg.evaluate("window.__calls") if isinstance(c, dict) and "t" in c]
        assert spoken and keep["name"] in spoken[-1], f"question not read aloud: {spoken[-1:]}"
    await pg.wait_for_timeout(450)  # let the pop-in animation finish before measuring
    assert (await pg.locator("#askYes").bounding_box())["height"] >= 72, "answer buttons too small"
    await pg.click("#askNo"); assert await pg.evaluate("pets.length") == n0 and not await pg.is_visible("#ask"), "No removed it"
    await pg.click("#pmDel"); await pg.click("#askYes")
    assert await pg.evaluate("pets.length") == n0 - 1, "Yes didn't remove it"
    await pg.evaluate("p => { pets = pets.concat([p]); store('luna_pets', pets); }", keep); await home(pg)

    await pg.click("[data-go=studio]"); d0 = await pg.evaluate("drawings.length")
    await pg.click("#stNew"); await pg.click("#pCancel")
    assert not await pg.is_visible("#paint") and not await pg.is_visible("#ask"), "an empty page shouldn't ask"
    await pg.click("#stNew"); await stroke(pg)
    assert await pg.evaluate("window.__back()") == "stay" and await pg.is_visible("#paint"), "Back threw the painting away"
    assert await pg.is_visible("#ask"), "Back didn't ask about the painting"
    assert await pg.evaluate("window.__back()") == "stay" and await pg.is_visible("#paint") and not await pg.is_visible("#ask"), "Back on the question should just close it"
    await pg.click("#pClear"); assert await pg.is_visible("#ask"); await pg.click("#askNo")
    assert await pg.evaluate("px.getImageData(0, 0, pc.width, pc.height).data.some(v => v)"), "Keep drawing wiped the page"
    await pg.click("#pCancel"); await pg.click("#askYes"); await pg.click("#celOk")
    assert await pg.evaluate("drawings.length") == d0 + 1, "Keep it didn't save the painting"
    await pg.click("#stNew"); await stroke(pg); await pg.click("#pCancel"); await pg.click("#askNo")
    assert not await pg.is_visible("#paint") and await pg.evaluate("drawings.length") == d0 + 1, "Throw away saved it anyway"
    await pg.click("#stGallery .bk >> nth=0 >> .del"); await pg.click("#askYes")
    assert await pg.evaluate("drawings.length") == d0, "painting not removed"
    await home(pg)

    await pg.click("[data-go=night]")
    if await pg.is_visible("#ntStart"): await pg.click("#ntStart")
    await pg.click("#ntNew"); await pg.click("#askNo"); assert await pg.is_visible("#ntGame"), "Keep playing ended the game"
    await pg.click("#ntNew"); await pg.click("#askYes"); assert await pg.is_visible("#ntSetup"), "New game didn't reset"
    await home(pg)

@test
async def tablet_size_games(pg, mode):
    # On the tablet the games fill the screen (big targets for a bumpy car), and in landscape Start stays on screen.
    async def size(sel): b = await pg.locator(sel).first.bounding_box(); return b["width"], b["y"] + b["height"]
    try:
        await pg.set_viewport_size({"width": 800, "height": 1280})
        await pg.click("[data-go=echo]"); w, _ = await size(".pad"); assert w >= 300, f"Spell Echo pads only {w:.0f}px"
        await home(pg); await pg.click("[data-go=pop]"); w, _ = await size(".hole"); assert w >= 200, f"Faerie Pop pools only {w:.0f}px"
        await home(pg); await pg.click("[data-go=says]"); w, _ = await size("#saysFace"); assert w >= 240, f"Rootha only {w:.0f}px"
        await home(pg); await pg.click("[data-go=bubbles]"); await pg.wait_for_timeout(300)
        w, _ = await size(".bub"); assert w >= 100, f"bubbles only {w:.0f}px"
        h = (await pg.locator("#bubField").bounding_box())["height"]; assert h >= 600, f"bubble field only {h:.0f}px tall"
        await home(pg)
        await pg.set_viewport_size({"width": 1280, "height": 800})
        for game, btn in (("echo", "#echoGo"), ("pop", "#popGo")):
            await pg.click(f"[data-go={game}]"); _, bottom = await size(btn)
            assert bottom <= 800, f"{game}: Start is below the screen in landscape ({bottom:.0f}px)"
            await home(pg)
        await pg.click("[data-go=says]"); _, bottom = await size("#saysPlay"); assert bottom <= 800, f"says: Start below the screen ({bottom:.0f}px)"
        await home(pg)
    finally:
        await pg.set_viewport_size({"width": 400, "height": 860})
    await pg.click("[data-go=echo]"); w, _ = await size(".pad")
    assert w <= 200 and await pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "phone layout broke"
    await home(pg)

@test
async def small_phone_top_bar(pg, mode):
    # On a small phone (360px) the top bar fits on every screen: the ⭐ button and its level badge aren't pushed off the edge.
    try:
        await pg.set_viewport_size({"width": 360, "height": 640})
        # Big numbers (888 stars, Lv 12) make the ⭐ button its widest.
        off = await pg.evaluate("""(() => { const keep = [$('starCount').textContent, $('lvlBadge').textContent], out = [], fits = s => {
            if (document.documentElement.scrollWidth > innerWidth + 1) out.push(`${s}: page ${document.documentElement.scrollWidth}px wide`);
            document.querySelectorAll('.top > *').forEach(e => { const r = e.getBoundingClientRect();
              if (r.width && r.right > innerWidth + 1) out.push(`${s}: ${e.id} ends at ${Math.round(r.right)}px`); });
            const t = $('screenTitle').firstChild, rg = document.createRange(); let i = 0;  // no word split across two lines
            if (t) for (const w of t.textContent.split(' ')){ rg.setStart(t, i); rg.setEnd(t, i + w.length); i += w.length + 1;
              if (new Set([...rg.getClientRects()].map(q => Math.round(q.top))).size > 1) out.push(`${s}: "${w}" split across lines`); } };
          $('starCount').textContent = '888'; $('lvlBadge').textContent = 'Lv 12';
          for (const s of Object.keys(screens)){ if (s === 'lesson') continue; go(s, true); fits(s); }
          const longest = LESSONS.reduce((a, l) => l.title.length > a.title.length ? l : a);
          startLesson(longest.id); fits('lesson ' + longest.id);
          [$('starCount').textContent, $('lvlBadge').textContent] = keep;
          return [...new Set(out)]; })()""")
        assert not off, f"top bar doesn't fit at 360px: {off}"
    finally:
        await pg.set_viewport_size({"width": 400, "height": 860})
        await home(pg)

@test
async def cloud_connect(pg, mode):
    if mode != "android": return
    await pg.evaluate("document.querySelector('.grownup').open = true")
    assert await pg.is_visible("#cloudSet"), "server settings hidden on Android"
    await pg.fill("#cloudUrl", STACK.url); await pg.fill("#cloudToken", "wrong-token"); await pg.click("#cloudConnect")
    await pg.wait_for_function("document.getElementById('cloudStatus').textContent.includes('token')", timeout=5000)
    await pg.fill("#cloudToken", TOKEN); await pg.click("#cloudConnect")
    await pg.wait_for_function("document.getElementById('cloudStatus').textContent.includes('Connected')", timeout=5000)
    assert await pg.is_visible("#storyTile"), "Story Time tile not shown after connecting"

@test
async def cloud_story(pg, mode):
    if mode != "android": return
    await pg.click("[data-go=story]"); await pg.click("#storyGo")
    await pg.wait_for_function("document.getElementById('storyTitle').textContent === 'The Sparkle Parade'", timeout=8000)
    await home(pg)

@test
async def cloud_ai_picture(pg, mode):
    if mode != "android": return
    await pg.click("[data-go=maker]"); assert await pg.is_visible("#artAI"), "AI picture button missing"
    await pg.click("#artAI"); await pg.wait_for_function("draft.artBy === 'ai' && draft.art.startsWith('data:image/jpeg')", timeout=8000)
    await home(pg)

@test
async def cloud_magic_words(pg, mode):
    if mode != "android": return
    await pg.click("[data-go=maker]"); await pg.evaluate("draft = newDraft(); renderMaker()")
    assert await pg.is_visible("#wordBox"), "magic words missing when AI pictures are on"
    for w in ["fluffy", "rainbow", "sleepy", "silly"]: await pg.click(f'#wordRow [data-w="{w}"]')
    assert await pg.evaluate("draft.words.join(',')") == "fluffy,rainbow,sleepy", "should keep at most three magic words"
    await pg.click('#wordRow [data-w="sleepy"]'); assert await pg.evaluate("draft.words.length") == 2, "tapping a word again should remove it"
    await pg.click('#sceneRow [data-bg="space"]')
    await pg.click("#artAI"); await pg.wait_for_function("draft.artBy === 'ai'", timeout=8000)
    from stack import FakeAzure
    gen = json.loads([b for p, b in FakeAzure.seen if "/images/generations" in p][-1])["prompt"]
    assert "fluffy" in gen and "rainbow" in gen and "outer space" in gen and "sleepy" not in gen, f"prompt missed her words: {gen[:160]}"
    await home(pg)

@test
async def cloud_drawing_magic(pg, mode):
    if mode != "android": return
    await pg.click("[data-go=maker]"); await pg.evaluate("draft = newDraft(); renderMaker()")
    assert not await pg.is_visible("#artRemix"), "repaint shown before there is a drawing"
    await pg.evaluate("draft.art = document.createElement('canvas').toDataURL('image/jpeg', .8); draft.artBy = 'draw'; renderMaker()")
    assert await pg.is_visible("#artRemix"), "Make my drawing magic missing"
    mine = await pg.evaluate("draft.art")
    await pg.click("#artRemix"); await pg.wait_for_function("draft.artBy === 'remix'", timeout=8000)
    assert await pg.is_visible("#artUndo"), "no way back to her own drawing"
    await pg.click("#artUndo"); assert await pg.evaluate("draft.art") == mine and await pg.evaluate("draft.artBy") == "draw", "undo didn't restore her drawing"
    await home(pg)

@test
async def remixed_creature_keeps_her_drawing(pg, mode):
    # After saving a "made magic" creature, editing it still offers ↩️ My drawing; restore checks the kept drawing.
    if mode == "android":
        await pg.click("[data-go=maker]")
        await pg.evaluate("draft = newDraft(); draft.name = 'Remix Test'; draft.art = document.createElement('canvas').toDataURL('image/jpeg', .8); draft.artBy = 'draw'; renderMaker()")
        mine = await pg.evaluate("draft.art")
        await pg.click("#artRemix"); await pg.wait_for_function("draft.artBy === 'remix'", timeout=8000)
        await pg.click("#savePet"); await dismiss(pg)
        await pg.evaluate("modalPet = pets.find(p => p.name === 'Remix Test'); $('pmEdit').click()")
        assert await pg.is_visible("#artUndo"), "her drawing is gone after saving the magic version"
        await pg.click("#artUndo"); assert await pg.evaluate("draft.art") == mine, "↩️ didn't bring back her own drawing"
        # an AI picture stays an AI picture after saving: no "make my drawing magic" on it
        await pg.evaluate("draft.artBy = 'ai'; delete draft.artOrig; $('savePet').click()"); await dismiss(pg)
        await pg.evaluate("modalPet = pets.find(p => p.name === 'Remix Test'); $('pmEdit').click()")
        assert not await pg.is_visible("#artRemix"), "an AI picture was offered as her drawing to repaint"
        await pg.evaluate("editId = null; pets = pets.filter(p => p.name !== 'Remix Test'); store('luna_pets', pets)"); await home(pg)
    if mode == "web":
        await pg.evaluate("go('book', true)"); d = await fresh_backup(pg)
        img = await pg.evaluate("document.createElement('canvas').toDataURL('image/jpeg', .8)")
        base = {"kind": "unicorn", "color": "P", "p": 1, "t": 1, "power": "fly"}
        d["pets"] = [dict(base, id="rmx1", name="Kept", art=img, artBy="remix", artOrig=img),
                     dict(base, id="rmx2", name="Odd", art=img, artBy="remix", artOrig='data:image/png;base64,AA" onerror="x', ),
                     dict(base, id="rmx3", name="Weird", art=img, artBy="<b>")]
        await pg.set_input_files("#bkFile", files=[{"name": "b.json", "mimeType": "application/json", "buffer": json.dumps(d).encode()}])
        await pg.wait_for_function("pets.some(p => p.name === 'Weird')", timeout=5000)
        got = await pg.evaluate("Object.fromEntries(pets.filter(p => p.id.startsWith('rmx')).map(p => [p.name, [p.artBy || '', !!p.artOrig]]))")
        assert got == {"Kept": ["remix", True], "Odd": ["", False], "Weird": ["", False]}, f"restore kept bad art fields: {got}"
        await pg.evaluate("pets = pets.filter(p => !p.id.startsWith('rmx')); store('luna_pets', pets)"); await home(pg)

@test
async def creature_keeps_magic_words(pg, mode):
    # Her magic words are saved with the creature (and checked on restore), so editing it to repaint keeps them.
    if mode == "android":
        await pg.click("[data-go=maker]"); await pg.evaluate("draft = newDraft(); draft.name = 'Word Test'; renderMaker()")
        for w in ["fluffy", "sleepy"]: await pg.click(f'#wordRow [data-w="{w}"]')
        await pg.click("#savePet"); await dismiss(pg)
        await pg.evaluate("modalPet = pets.find(p => p.name === 'Word Test'); $('pmEdit').click()")
        on = await pg.evaluate("[...document.querySelectorAll('#wordRow .pick.on')].map(b => b.dataset.w).join()")
        assert on == "fluffy,sleepy", f"her magic words were lost on save: {on!r}"
        await pg.evaluate("editId = null; pets = pets.filter(p => p.name !== 'Word Test'); store('luna_pets', pets)"); await home(pg)
    if mode == "web":
        await pg.evaluate("go('book', true)"); d = await fresh_backup(pg)
        d["pets"] = [{"id": "wrd1", "kind": "unicorn", "color": "P", "p": 1, "t": 1, "power": "fly", "name": "Wordy",
                      "words": ["fluffy", "<b>", "fluffy", "tiny", "giant", "happy"]},
                     {"id": "wrd2", "kind": "unicorn", "color": "P", "p": 1, "t": 1, "power": "fly", "name": "Wordless", "words": "fluffy"}]
        await pg.set_input_files("#bkFile", files=[{"name": "b.json", "mimeType": "application/json", "buffer": json.dumps(d).encode()}])
        await pg.wait_for_function("pets.some(p => p.name === 'Wordless')", timeout=5000)
        got = await pg.evaluate("Object.fromEntries(pets.filter(p => p.id.startsWith('wrd')).map(p => [p.name, (p.words || []).join()]))")
        assert got == {"Wordy": "fluffy,tiny,giant", "Wordless": ""}, f"restore kept bad magic words: {got}"
        await pg.evaluate("pets = pets.filter(p => !p.id.startsWith('wrd')); store('luna_pets', pets)"); await home(pg)

@test
async def cloud_painting_magic(pg, mode):
    if mode != "android": return
    await pg.evaluate("drawings.push({ id: 'p-test', img: document.createElement('canvas').toDataURL('image/jpeg', .8), at: Date.now() }); store('luna_drawings', drawings)")
    n = await pg.evaluate("drawings.length")
    await pg.evaluate("go('studio', true)")
    await pg.click('[data-magic="p-test"]')
    await pg.wait_for_function(f"drawings.length === {n + 1}", timeout=8000)
    assert await pg.evaluate("drawings[drawings.length - 1].magic === 'p-test'"), "magic painting not linked to the original"
    assert await pg.evaluate("drawings.some(d => d.id === 'p-test')"), "the original painting must be kept"
    await dismiss(pg); await home(pg)

@test
async def cloud_voice(pg, mode):
    if mode != "android": return
    n0 = len([x for x in FakeAzure.seen if "cognitive" in x[0]])
    await pg.evaluate("document.querySelector('.grownup').open = true")
    await pg.click("[data-cv=all]"); await pg.evaluate("say('Hello from the cloud')"); await pg.wait_for_timeout(1500)
    assert len([x for x in FakeAzure.seen if "cognitive" in x[0]]) > n0, "cloud voice never requested"
    await pg.click("[data-cv=off]"); calls0 = await pg.evaluate("window.__calls.length")
    await pg.evaluate("say('Back to the tablet voice')"); await pg.wait_for_timeout(200)
    assert await pg.evaluate(f"window.__calls.slice({calls0}).some(c => c && c.t === 'Back to the tablet voice')"), "tablet voice not used when cloud voice is off"

@test
async def voice_cache(pg, mode):
    # Cloud-voice phrases she has heard are kept on the tablet, so they still play when the car loses signal.
    if mode != "android": return
    tts = lambda: len([x for x in FakeAzure.seen if "cognitive" in x[0]])
    await pg.evaluate("document.querySelector('.grownup').open = true"); await pg.click("[data-cv=all]")
    n0 = tts(); await pg.evaluate("ttsCache.clear(); say('Sparkle sparkle, cache me!')")
    for _ in range(40):  # evaluate() awaits the IndexedDB promise (wait_for_function would not)
        if await pg.evaluate("voiceDB.get(voiceKey('Sparkle sparkle, cache me!')).then(v => !!(v && v.blob))"): break
        await pg.wait_for_timeout(200)
    else: raise AssertionError("phrase never stored on the tablet")
    assert tts() > n0, "phrase never fetched from the server"
    await pg.wait_for_timeout(500); n1 = tts()
    real = await pg.evaluate("cloud.url")
    try:
        await pg.evaluate("cloud.url = 'http://127.0.0.1:9'; ttsCache.clear()")  # the car lost signal
        calls0 = await pg.evaluate("window.__calls.length")
        await pg.evaluate("say('Sparkle sparkle, cache me!')"); await pg.wait_for_timeout(1200)
        fell_back = await pg.evaluate(f"window.__calls.slice({calls0}).some(c => c && c.t === 'Sparkle sparkle, cache me!')")
        assert not fell_back, "cached phrase fell back to the tablet voice while offline"
        assert tts() == n1, "cached phrase went to the server instead of the tablet's store"
        await pg.evaluate("say('A brand new phrase')"); await pg.wait_for_timeout(1500)
        assert await pg.evaluate(f"window.__calls.slice({calls0}).some(c => c && c.t === 'A brand new phrase')"), "uncached phrase didn't fall back to the tablet voice"
        # the store keeps only the newest clips
        left = await pg.evaluate("""(async () => { const b = new Blob(['x']);
          await voiceDB.put('old-1', { blob: b, at: 1 }); await voiceDB.put('old-2', { blob: b, at: 2 });
          const n = (await voiceDB.keys()).length; await trimVoices(n - 2); return voiceDB.keys(); })()""")
        assert "old-1" not in left and "old-2" not in left and await pg.evaluate("voiceKey('Sparkle sparkle, cache me!')") in left, f"trim removed the wrong clips: {left}"
    finally:
        await pg.evaluate("u => { cloud.url = u; }", real); await pg.click("[data-cv=off]")
    await home(pg)

@test
async def window_wish_holds_prize(pg, mode):
    # A prize card waits while Luna is filling Rootha's wish, so it can't swallow a mana tap (dragon QA 12-27).
    hidden = "document.getElementById('celebrate').classList.contains('hidden')"
    was = await pg.evaluate("!!(stats.big || {}).window")
    try:
        await pg.evaluate("stats.big = { ...stats.big, window: true }; wish = null; go('window', true); addMana(wishCard().u ? 'U' : 'R')")
        await pg.evaluate("window.__quietCelebrations = false; celebQueue.length = 0; queueCelebrate({ emo: '🏅', title: 'Later', sub: 'x', spoken: 'x' })")
        await pg.wait_for_timeout(2000)
        assert await pg.evaluate(hidden), "a prize card opened in the middle of a wish"
        await pg.click("#resetPool")  # no wish under way: the card may come
        await pg.wait_for_function("!" + hidden, timeout=4000)
    finally:
        await pg.evaluate(f"window.__quietCelebrations = true; stats.big = {{ ...stats.big, window: {str(was).lower()} }}; wish = null")
    await home(pg)

@test
async def magic_movies(pg, mode):
    if mode != "android": return
    await pg.evaluate("clipPollMs = 300")
    starts0 = len([x for x in FakeAzure.seen if "predictLongRunning" in x[0]])
    await pg.evaluate("openViewer(CARDS.find(c => c.name === 'Goldspan Dragon'))")
    assert await pg.is_visible("#vMake"), "Make it move button missing"
    await pg.click("#vMake")
    await pg.wait_for_function("clipKeys.has('card:Goldspan Dragon')", timeout=40000)  # the fake Veo job can lag under load
    sent = json.loads([x for x in FakeAzure.seen if "predictLongRunning" in x[0]][-1][1])
    assert sent["instances"][0]["image"]["inlineData"]["mimeType"] == "image/jpeg", "frame not sent as JPEG"
    await pg.wait_for_selector("#vMedia video", timeout=5000)
    await pg.wait_for_function("document.querySelector('#vMedia video').currentTime > 0", timeout=5000)
    assert await pg.evaluate("document.querySelector('#vMedia video').playbackRate") == 0.8, "clip not stretched to 10s"
    await pg.click("#vClose")
    # casting a card that has a movie plays it in the celebration
    await pg.evaluate("showCelebrate({ img: CARDS[0].img, clip: 'card:Goldspan Dragon', title: 'You cast Goldspan Dragon!' })")
    await pg.wait_for_selector("#celMedia video", timeout=5000); await pg.click("#celOk")
    # a fresh device (cleared clip store) gets the clip back without a new paid job
    await pg.evaluate("clipDB.del('card:Goldspan Dragon').then(() => clipKeys.delete('card:Goldspan Dragon'))")
    got = await pg.evaluate("syncClips()")
    assert got >= 1 and await pg.evaluate("clipKeys.has('card:Goldspan Dragon')"), "sync didn't restore the clip"
    assert len([x for x in FakeAzure.seen if "predictLongRunning" in x[0]]) == starts0 + 1, "sync started a new paid job"
    await home(pg)


@test
async def video_down_keeps_made_movies(pg, mode):
    # /health says the video service is down: the server still hands out movies it already made, and grown-ups see why.
    if mode != "android": return
    keep = await pg.evaluate("window.__caps = cloudCaps; JSON.stringify(cloudCaps)")
    try:
        await pg.evaluate("cloudCaps = { ...cloudCaps, video: false, down: { video: 'not found (404)' } }; refreshCloudUI()")
        assert "magic movies: not found (404)" in await pg.text_content("#cloudStatus"), await pg.text_content("#cloudStatus")
        await pg.evaluate("clipDB.del('card:Goldspan Dragon').then(() => clipKeys.delete('card:Goldspan Dragon'))")
        assert await pg.evaluate("syncClips()") >= 1, "a movie the server already made didn't come back"
    finally:
        await pg.evaluate("k => { cloudCaps = JSON.parse(k); refreshCloudUI(); }", keep)
        await home(pg)


@test
async def movie_night_plays(pg, mode):
    # With a real clip (made by the fake Veo in magic_movies), Movie night plays it to the end and then moves on.
    if mode != "android": return
    await pg.evaluate("CARDS.forEach(c => { if (clipKeys.has(clipKeyFor(c))) cast[c.name] = cast[c.name] || 1; }); go('book', true)")
    lst = await pg.evaluate("theaterList().map(c => c.name)")
    assert lst, "no real clip to play"
    await pg.evaluate("""theater.list = theaterList().slice(0, 1); $('theater').classList.remove('hidden'); window.__ended = false; theaterAt(0);
        const iv = setInterval(() => { const v = document.querySelector('#thMedia video'); if (v){ v.addEventListener('ended', () => { window.__ended = true; }); clearInterval(iv); } }, 20);""")
    await pg.wait_for_function("document.getElementById('thName').textContent.includes('The end')", timeout=12000)
    assert await pg.evaluate("window.__ended"), "Movie night moved on without the clip playing to the end"
    await pg.click("#thStop"); await home(pg)


@test
async def rootha_movies_shelf(pg, mode):
    # Rootha's shorts: the family's own movies come from the server, stay on the device, and play with sound at normal speed.
    if mode == "web":
        await pg.evaluate("go('book', true)"); assert not await pg.is_visible("#shortsSec"), "Rootha's movies shown with no server"
        return await home(pg)
    await pg.evaluate("go('book', true); syncShorts()")
    await pg.wait_for_function("document.querySelectorAll('#shortRow .short').length === 2", timeout=15000)
    names = await pg.evaluate("[...document.querySelectorAll('#shortRow .short > span')].map(t => t.firstChild.textContent.trim())")  # the title, not its NEW tag
    assert names == ["Rootha's big movie", "Hello  b from /b  Rootha"], f"shelf shows the wrong movies: {names}"
    box = await pg.locator("#shortRow .short").first.bounding_box(); assert box["height"] >= 52 and box["width"] >= 120, f"movie tile too small: {box}"
    await pg.evaluate("""window.__ended = false; const iv = setInterval(() => { const v = document.querySelector('#thMedia video');
        if (v){ window.__vid = { muted: v.muted, rate: v.playbackRate }; v.addEventListener('ended', () => { window.__ended = true; }); clearInterval(iv); } }, 20);""")
    await pg.click('#shortRow [data-short="film"]'); assert await pg.is_visible("#theater"), "tapping a movie didn't open the theater"
    await pg.wait_for_function("document.getElementById('thName').textContent.includes('The end')", timeout=15000)
    vid = await pg.evaluate("window.__vid")
    assert vid and vid["muted"] is False and vid["rate"] == 1, f"Rootha's voice must play with sound at normal speed: {vid}"
    assert await pg.evaluate("window.__ended"), "the movie didn't play to the end"
    await pg.click("#thStop")
    # a restart, then a sync with the server, then offline after another restart: the movies are still on the device
    await pg.evaluate("shortsIndex = []; shortHave.clear(); loadShorts().then(syncShorts)")
    await pg.wait_for_function("!shortsBusy && document.querySelectorAll('#shortRow .short').length === 2", timeout=15000); await pg.wait_for_timeout(300)
    await pg.evaluate("window.__url = cloud.url; cloud.url = 'http://127.0.0.1:9'; cloudCaps = null; shortsIndex = []; shortHave.clear(); renderShorts()")
    assert not await pg.is_visible("#shortsSec"), "renderShorts didn't reset"
    await pg.evaluate("loadShorts()"); await pg.wait_for_function("document.querySelectorAll('#shortRow .short').length === 2", timeout=5000)
    await pg.evaluate("cloud.url = window.__url; cloudConnect(true)"); await home(pg)

@test
async def new_movie_badge(pg, mode):
    # A gold 🎬 NEW on My Spellbook (and on the movie) until she watches it; watched ones are kept in backups.
    if mode == "web":
        await pg.evaluate("go('book', true)"); d = await fresh_backup(pg)
        d["seen"] = {"short:film": 1, "short:../x": 1, "short:<b>": 1}
        await pg.set_input_files("#bkFile", files=[{"name": "b.json", "mimeType": "application/json", "buffer": json.dumps(d).encode()}])
        await pg.wait_for_function("!!seenGames['short:film']", timeout=5000)
        assert not await pg.evaluate("Object.keys(seenGames).some(k => k.startsWith('short:') && k !== 'short:film')"), "restore kept a bad movie id"
        await pg.evaluate("delete seenGames['short:film']; store('luna_seen', seenGames)"); return await home(pg)
    await pg.evaluate("Object.keys(seenGames).filter(k => k.startsWith('short:')).forEach(k => delete seenGames[k]); store('luna_seen', seenGames); syncShorts()")
    await pg.wait_for_function("document.querySelectorAll('#shortRow .short').length === 2 && !shortsBusy", timeout=15000)
    await home(pg); assert await pg.is_visible("#movieTag"), "no NEW on My Spellbook for new movies"
    await pg.evaluate("go('book', true)")
    assert await pg.locator('#shortRow [data-short="hello"] .newtag').count() == 1, "an unwatched movie has no NEW"
    await pg.click('#shortRow [data-short="hello"]'); await pg.click("#thStop")
    assert await pg.locator('#shortRow [data-short="hello"] .newtag').count() == 0, "NEW stayed on a watched movie"
    await home(pg); assert await pg.is_visible("#movieTag"), "NEW on My Spellbook went away with a movie still unwatched"
    await pg.evaluate("go('book', true)"); await pg.click('#shortRow [data-short="film"]'); await pg.click("#thStop")
    await home(pg); assert not await pg.is_visible("#movieTag"), "NEW stayed on My Spellbook after every movie was watched"
    assert await pg.evaluate("!!load('luna_seen', {})['short:film']"), "watched movies weren't saved"

@test
async def painting_movies(pg, mode):
    # Art Studio paintings can become magic movies too (fake Veo), and join Movie night.
    if mode != "android": return
    await pg.evaluate("clipPollMs = 300")
    pid = await pg.evaluate("""(() => { const cv = document.createElement('canvas'); cv.width = 640; cv.height = 480; const x = cv.getContext('2d');
        x.fillStyle = '#fff'; x.fillRect(0, 0, 640, 480); x.fillStyle = '#C77DFF'; x.beginPath(); x.arc(320, 240, 120, 0, 7); x.fill();
        const d = { id: 'pm' + Date.now().toString(36), img: cv.toDataURL('image/jpeg', 0.8), at: Date.now() };
        drawings = drawings.concat([d]); store('luna_drawings', drawings); return d.id; })()""")
    await pg.click("[data-go=studio]")
    btn = pg.locator(f'#stGallery [data-movie="{pid}"]')
    assert await btn.count() == 1, "no movie button on the painting"
    await btn.click(); assert await pg.is_visible("#vMake"), "Make it move missing for a painting"
    n0 = len([x for x in FakeAzure.seen if "predictLongRunning" in x[0]])
    await pg.click("#vMake")
    key = await pg.evaluate(f"clipKeyFor(paintingCard(drawings.find(d => d.id === '{pid}')))")
    assert key.startswith("painting:"), key
    await pg.wait_for_function(f"clipKeys.has({json.dumps(key)})", timeout=15000)
    sent = json.loads([x for x in FakeAzure.seen if "predictLongRunning" in x[0]][-1][1])
    assert len([x for x in FakeAzure.seen if "predictLongRunning" in x[0]]) == n0 + 1 and "painting" in sent["instances"][0]["prompt"], "painting prompt not sent"
    await pg.click("#vClose")
    assert key in await pg.evaluate("theaterList().map(clipKeyFor)"), "painting movie not in Movie night"
    await pg.click(f'#stGallery .bk:has([data-movie="{pid}"]) .del'); await pg.click("#askYes")
    assert not await pg.evaluate(f"clipKeys.has({json.dumps(key)})"), "removing the painting left its movie behind"
    await home(pg)


@test
async def movie_magic_server_down(pg, mode):
    # The server can't make a movie (dead provider, lost network, failed job): the app makes its own, and never says "didn't work".
    if mode != "android": return
    keep = await pg.evaluate("JSON.stringify([cloud, clipJobs])")
    starts = lambda: len([x for x in FakeAzure.seen if "predictLongRunning" in x[0]])
    movie = "#viewer .magicmovie"
    try:
        await pg.evaluate("""([url, token]) => { window.__said = []; window.__say = say; say = (t, f) => { __said.push(String(t)); __say(t, f); };
            cloud.url = url; cloud.token = token; return cloudConnect(true); }""", [STACK.url, TOKEN])
        FakeAzure.veo_down = True
        await pg.evaluate("openViewer(CARDS.find(c => c.name === 'Prismari Command'))")
        await pg.click("#vMake")
        await pg.wait_for_selector(movie, timeout=15000)
        said = await pg.evaluate("__said.join(' | ')")
        assert "didn't work" not in said and "is moving" in said, said
        await pg.click("#vClose")
        # one dead answer is enough: no more paid tries this session
        n = starts()
        await pg.evaluate("openViewer(CARDS.find(c => c.name === 'Renegade Bull'))")
        await pg.click("#vMake"); await pg.wait_for_selector(movie, timeout=5000)
        assert starts() == n, "asked the dead video service again"
        await pg.click("#vClose")
        # a job that comes back failed, and a poll the server can't answer, both end in our own movie
        for answer in ({"status": 200, "body": '{"status":"failed","error":"filtered"}'}, {"status": 502, "body": '{"error":"bad gateway"}'}):
            await pg.unroute("**/animate/*")
            def answering(a):
                async def fake(route): await route.fulfill(content_type="application/json", headers={"Access-Control-Allow-Origin": "*"}, **a)
                return fake
            await pg.route("**/animate/*", answering(answer))
            await pg.evaluate("""videoDown = false; magicOnly.clear(); clipPollMs = 300; __said.length = 0;
                clipJobs[clipKeyFor(CARDS.find(c => c.name === 'Renegade Bull'))] = { id: 'x', at: Date.now() }; openViewer(CARDS.find(c => c.name === 'Renegade Bull')); kickClips()""")
            await pg.wait_for_selector(movie, timeout=8000)
            said = await pg.evaluate("__said.join(' | ')")
            assert "didn't work" not in said and "is moving" in said, said
            await pg.click("#vClose")
    finally:
        FakeAzure.veo_down = False
        await pg.unroute("**/animate/*")
        await pg.evaluate("""k => { say = window.__say || say; const [c, j] = JSON.parse(k); Object.assign(cloud, c); Object.keys(clipJobs).forEach(x => delete clipJobs[x]); Object.assign(clipJobs, j);
            store('luna_clipjobs', clipJobs); videoDown = false; magicOnly.clear(); cloudCaps = null; refreshCloudUI(); }""", keep)
        await home(pg)


@test
async def movie_magic_offline(pg, mode):
    # No server at all (in the car): a creature's 🎬 and any card's "Make it move" play a movie made on the tablet.
    await home(pg)
    keep = await pg.evaluate("JSON.stringify(cloudCaps)")
    try:
        await pg.evaluate("window.__said = []; window.__say = say; say = (t, f) => { __said.push(String(t)); __say(t, f); }; cloudCaps = null; videoDown = false; Object.keys(alive).forEach(k => delete alive[k]); magicMs = 1200; refreshCloudUI()")
        await pg.click("[data-go=book]")
        await pg.click("#petBook .bk >> nth=0")
        assert await pg.is_visible("#pmMovie"), "no 🎬 button without a server"
        await pg.click("#pmMovie")
        await pg.wait_for_selector("#viewer .magicmovie", timeout=3000)
        assert "is moving" in await pg.evaluate("__said.join(' | ')")
        assert await pg.locator("#viewer .magicmovie canvas").count() == 1, "nothing is moving"
        assert await pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        # it ends, and she can watch it again with one big tap
        await pg.wait_for_selector("#vPlay:not(.hidden)", timeout=5000)
        box = await pg.locator("#vPlay").bounding_box(); assert box["height"] >= 40, box
        await pg.click("#vPlay"); await pg.wait_for_selector("#viewer .magicmovie", timeout=1000)
        await pg.click("#vClose")
        await pg.evaluate("openViewer(CARDS.find(c => c.name === 'Renegade Bull'))")
        assert await pg.is_visible("#vMake"), "Make it move missing without a server"
        await pg.click("#vMake"); await pg.wait_for_selector("#viewer .magicmovie", timeout=3000)
        await pg.click("#vClose")
        assert await pg.locator("#viewer .magicmovie").count() == 0, "the movie stayed after Close"
    finally:
        await pg.evaluate("k => { say = window.__say || say; magicMs = 9000; cloudCaps = JSON.parse(k); refreshCloudUI(); }", keep)
        await home(pg)


@test
async def generated_icons(pg, mode):
    # Home tiles, the title bar, and the weekly challenge show drawn SVG badges, not emoji (older tablets lack some emoji).
    await home(pg)
    bad = await pg.evaluate("""[...document.querySelectorAll('.game-btn:not(.hidden)')].filter(b => {
        const ico = b.querySelector('.ico'), svg = ico && ico.querySelector('svg.gico');
        return !svg || [...ico.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()) || ico.offsetWidth < 40; }).map(b => b.dataset.go)""")
    assert not bad, f"tiles without a drawn badge: {bad}"
    ids = await pg.evaluate("[...document.querySelectorAll('[id]')].map(e => e.id).filter((x, i, a) => a.indexOf(x) !== i)")
    assert not ids, f"duplicate ids (badge gradients would collide): {ids[:5]}"
    missing = await pg.evaluate("[...document.querySelectorAll('svg.gico [fill^=\"url(#\"]')].map(e => e.getAttribute('fill').slice(5, -1)).filter(id => !document.getElementById(id))")
    assert not missing, f"badge fills point at missing gradients: {missing[:3]}"
    assert await pg.evaluate("!!document.querySelector('#chalEmo svg') || document.getElementById('chalCard').classList.contains('done')"), "weekly challenge has no badge"
    label = await pg.get_attribute("#voiceBtn", "aria-label")
    assert await pg.locator("#voiceBtn svg").count() == 1 and await pg.locator("#homeBtn svg").count() == 1, "top bar icons not drawn"
    await pg.click("#voiceBtn"); assert await pg.get_attribute("#voiceBtn", "aria-label") != label and await pg.locator("#voiceBtn svg").count() == 1, "voice icon did not switch"
    await pg.click("#voiceBtn"); assert await pg.get_attribute("#voiceBtn", "aria-label") == label, "voice did not switch back"
    await pg.evaluate("go('memory', true)")
    assert await pg.locator("#screenIco svg.gico").count() == 1, "game screen title has no badge"
    await home(pg)
    assert await pg.evaluate("document.getElementById('screenIco').innerHTML === ''"), "home title bar kept a game badge"

@test
async def rocket_core_and_reward_ladder(pg, mode):
    # The 🚀 level: the button shows only on games that registered one, she chooses it, wins add up to rewards that
    # are never taken away, and Backup/Restore keeps them (and the per-game levels, which Restore used to drop).
    await home(pg)
    keep = await pg.evaluate("JSON.stringify([stats.big || null, stats.rocket || null, stats.gxp || null, owned, stars, xp])")
    try:
        await pg.evaluate("window.__real = ROCKET.count;window.__r = 0; ROCKET.count = { restart(){ window.__r++ } }; delete stats.big; delete stats.rocket; delete owned['brush:planet']")
        await pg.evaluate("go('studio', true)"); assert not await pg.is_visible("#rocketBtn"), "rocket shown on a screen without a rocket level"
        await pg.evaluate("go('count', true)"); assert await pg.is_visible("#rocketBtn"), "no rocket button"
        assert await pg.evaluate("!rocketOn('count')"), "the rocket should start off"
        h = await pg.evaluate("document.getElementById('screenTitle').offsetHeight")
        assert h < 40, f"the rocket button squeezes the game's name onto {h}px of lines"
        await pg.click("#rocketBtn")
        assert await pg.evaluate("rocketOn('count') && window.__r === 1"), "tapping the rocket didn't switch it on and restart the game"
        assert await pg.get_attribute("#rocketBtn", "aria-pressed") == "true"
        await pg.evaluate("renderShop()"); assert await pg.locator('[data-item="brush:planet"]').count() == 0, "reward visible before it's earned"
        await pg.evaluate("for (let i = 0; i < 5; i++) addStar(1)")
        assert await pg.evaluate("stats.rocket.count === 5 && rocketWins() === 5 && !!owned['brush:planet']"), "5 rocket wins didn't earn the planet stamp"
        await pg.evaluate("go('studio', true)"); assert await pg.locator('.tool[data-tool="emo:🪐"]').count() == 1, "planet stamp not in Art Studio"
        await pg.evaluate("go('stars', true)")
        assert await pg.locator("#rGrid .tcard").count() == 6 and await pg.locator("#rGrid .tcard.got").count() == 2, "ladder not drawn"
        assert "🚀" in await pg.inner_text('#gGrid [data-game="count"]'), "no rocket badge on the trophy"
        await pg.evaluate("for (let i = 0; i < 45; i++) rocketWin('count')")
        assert await pg.evaluate("['theme:galaxy','acc:rocket','brush:comet'].every(k => owned[k])"), "upper rewards missing"
        await pg.evaluate("go('count', true)"); await pg.click("#rocketBtn")
        if await pg.evaluate("dragonOpen('count')"):  # 50 rocket wins earned Count's 🐉 level: the button goes 🚀 → 🐉 → off
            assert await pg.evaluate("dragonOn('count')"), "an earned dragon level was skipped"
            await pg.click("#rocketBtn")
        assert await pg.evaluate("!rocketOn('count')"), "second tap didn't switch it off"
        n = await pg.evaluate("rocketWins()"); await pg.evaluate("addStar(1)")
        assert await pg.evaluate("rocketWins()") == n, "a star without the rocket counted as a rocket win"
        if mode == "web":
            await pg.evaluate("stats.gxp = {count: 30}; store('luna_stats', stats); go('book', true)")
            d = await fresh_backup(pg)
            await pg.evaluate("delete stats.gxp; delete stats.rocket; store('luna_stats', stats)")
            await pg.set_input_files("#bkFile", files=[{"name": "b.json", "mimeType": "application/json", "buffer": json.dumps(d).encode()}])
            await pg.wait_for_function("stats.gxp && stats.gxp.count === 30 && stats.rocket && stats.rocket.count === 50", timeout=5000)
    finally:
        await pg.evaluate("""k => { const [big, rk, gxp, ow, s, x] = JSON.parse(k); ROCKET.count = window.__real; if (!window.__real) delete ROCKET.count;
            stats.big = big || {}; stats.rocket = rk || {}; stats.gxp = gxp || {}; store('luna_stats', stats);
            Object.keys(owned).forEach(i => delete owned[i]); Object.assign(owned, ow); store('luna_owned', owned);
            stars = s; xp = x; store('luna_stars', s); store('luna_xp', x); renderStars(); renderBrushes(); renderAccRow(); }""", keep)
        await home(pg)

@test
async def voice_never_hangs_on_plane_wifi(pg, mode):
    # In-flight Wi-Fi accepts a request and never answers. Rootha still has to talk: the device voice takes over in
    # seconds, and the next lines don't wait at all. (The old code waited 60 s in silence, for every line.)
    if mode != "android": return
    await home(pg)
    held = []
    async def never(route): held.append(route)
    await pg.route("http://hang.test/**", never)
    try:
        await pg.evaluate("window.__cl = JSON.stringify(cloud); cloud.url = 'http://hang.test'; cloud.voiceMode = 'all'; cloudCaps = { tts: true }; ttsCache.clear(); say('Up in the clouds'); true")
        try: await pg.wait_for_function("window.__calls.some(c => c.t === 'Up in the clouds')", timeout=8000)
        except Exception: raise AssertionError("silent for 8 s while the network hangs")
        await pg.wait_for_timeout(300)
        assert await pg.evaluate("window.__calls.filter(c => c.t === 'Up in the clouds').length") == 1, "the line was spoken twice"
        await pg.evaluate("say('Look, a rainbow')")
        try: await pg.wait_for_function("window.__calls.some(c => c.t === 'Look, a rainbow')", timeout=1000)
        except Exception: raise AssertionError("the next line waited for the dead network again")
    finally:
        await pg.evaluate("stopSpeech(); cloud = JSON.parse(window.__cl); cloudCaps = null; voiceDownUntil = 0; ttsCache.clear(); refreshCloudUI()")
        for r in held:
            try: await r.abort()
            except Exception: pass  # the app gave up on it already
        await pg.unroute("http://hang.test/**"); await home(pg)

@test
async def cori_is_rootha_s_voice(pg, mode):
    # The tablet build carries its own voice (Piper, Cori). It is used from the first start, also when an older version
    # had saved one of the tablet's voices; a voice a grown-up picks after that is kept; and the slow first line on an
    # old tablet is never cut off or talked over.
    if mode != "android": return
    await home(pg)
    keep = await pg.evaluate("JSON.stringify([voicePref, load('luna_cori', false), cloud])")
    last = "window.__calls.filter(c => c.t).at(-1)"
    try:
        await pg.evaluate("""window.__bv = AndroidBridge.voices; window.__bs = AndroidBridge.speak;
          AndroidBridge.voices = () => JSON.stringify([{ name: 'piper-x', lang: 'en-GB', network: false, builtin: true, label: 'Cori' }].concat(JSON.parse(window.__bv())));
          voicePref = 'en-us-a'; store('luna_cori', false); window.__ttsReady(); say('Hello from Cori')""")
        assert await pg.evaluate(last + ".v") == "piper-x", "the built-in voice isn't used"
        assert await pg.evaluate("[...document.getElementById('voiceSel').options].some(o => o.textContent === 'Cori')"), "Cori isn't in the voice list"
        # stories: the server's voice only when a grown-up asked for it everywhere
        assert await pg.evaluate("cloudCaps = { tts: true }, cloud.voiceMode = 'stories', useCloudVoice('long')") is False, "stories leave the built-in voice for the server"
        assert await pg.evaluate("cloud.voiceMode = 'all', useCloudVoice('long')") is True
        await pg.evaluate("cloudCaps = null")
        # a grown-up's later choice wins, also after the list is read again
        await pg.select_option("#voiceSel", "en-gb-b", force=True)
        await pg.evaluate("window.__ttsReady(); say('Picked')")
        assert await pg.evaluate(last + ".v") == "en-gb-b", "her grown-up's choice was overruled"
        # a line that takes 5 s to start is not given up on, and the wait counts from when it starts
        await pg.select_option("#voiceSel", "piper-x", force=True)
        await pg.evaluate("""AndroidBridge.speak = (t, id) => { window.__calls.push({ t, id }); setTimeout(() => window.__ttsEvent(id, 'start'), 4500); setTimeout(() => window.__ttsEvent(id, 'end'), 5500); };
          window.__t0 = performance.now(); window.__took = 0; say('Slow start', () => { window.__took = performance.now() - window.__t0; })""")
        await pg.wait_for_function("window.__took > 0", timeout=9000)
        assert await pg.evaluate("window.__took") > 5400, "the app moved on before Rootha had finished"
        # Piper drops out: the tablet's voice takes over
        await pg.evaluate("AndroidBridge.speak = window.__bs; AndroidBridge.voices = window.__bv; window.__ttsReady(); say('Still talking')")
        assert await pg.evaluate(last + ".v") in ("en-us-a", "en-gb-b"), "no fallback voice"
    finally:
        await pg.evaluate("""k => { const [v, c, cl] = JSON.parse(k); AndroidBridge.speak = window.__bs; AndroidBridge.voices = window.__bv; stopSpeech();
          voicePref = v; store('luna_voicename', v); store('luna_cori', c); cloud = cl; cloudCaps = null; window.__ttsReady(); refreshCloudUI(); }""", keep)
        await home(pg)

@test
async def dragon_voice_lines_are_recorded(pg, mode):
    """Plays all 12 Dragon level games with the card friends, many rounds each, right and wrong: every line has a recording."""
    if mode != "android": return
    sys.path.insert(0, os.path.join(ROOT, "tools")); import voice_lines
    ctx = await pg.context.browser.new_context(viewport={"width": 400, "height": 860})
    try:
        await ctx.add_init_script(FAKE_ANDROID + "window.__quietCelebrations = true; window.__noDailyHello = true;")
        p = await ctx.new_page(); await p.goto(AND); await p.wait_for_timeout(500)
        said = await p.evaluate("""async rounds => {
          const out = {}, took = {}, nap = ms => new Promise(r => setTimeout(r, ms)), times = (n, f) => { for (let i = 0; i < n; i++) f(i); }, tap = q => document.querySelector(q).click();
          const star = addStar; addStar = n => { stars = xp = 0; star(n); };  // hundreds of wins in a row: no child has 2000 stars
          let g = ""; const hear = t => { if (t) out[g].add(String(t)); };
          say = hear; showCelebrate = o => hear(o.spoken); queueCelebrate = o => hear(o.spoken); pets.length = 0;
          const all = Object.keys(DRAGON), big = Object.keys(ROCKET);
          const open = (id, on) => { stats.rocket = Object.fromEntries(big.map(k => [k, 3])); stats.gxp = Object.fromEntries(all.map(k => [k, 10]));
            stats.big = Object.fromEntries(big.map(k => [k, true])); stats.dragon = on ? Object.fromEntries(all.map(k => [k, true])) : {}; go(id, true); };
          const play = {
            window(){ times(40 * rounds, () => { wish = null; openWindow(); times(12, () => { if (Math.random() < .3 || wishFull()) castWish(); else addWishMana(rnd(["U", "R", "P"])); }); }); },
            count(){ times(25 * rounds, () => { newCount(); sayCountRocket(); document.querySelectorAll("#cCost .mslot").forEach(b => b.click());
              const n = cHave - total(cCur), a = [...document.querySelectorAll("#cAns .ans")]; a.find(b => +b.textContent !== n).click(); a.find(b => +b.textContent === n).click(); }); },
            party(){ times(30 * rounds, () => { newParty(); times(8, () => rnd([...document.querySelectorAll("#ptHand button")]).click()); }); },
            battle(){ times(40 * rounds, () => { newBattle(); document.querySelectorAll("#bHelp button").forEach(b => b.click()); }); },
            says(){ saysIntro(); times(60 * rounds, () => { saysOn = true; saysRound(); stopSays(); }); },
            words(){ times(12 * rounds, () => { newWord(); $("wPic").onclick(); times(2, () => wordTap([...document.querySelectorAll("#wTiles .wtile")].find(b => b.dataset.c !== wd.word[0])));
              while (wd.pos < wd.word.length) wordTap([...document.querySelectorAll("#wTiles .wtile")].find(b => !b.disabled && b.dataset.c === wd.word[wd.pos])); }); },
            async memory(){ const cost = i => total(mem[i].c); let i = 0;
              for (const bad of [1, 2]){ const j = mem.findIndex((m, k) => k && cost(k) + cost(0) !== 7); flipMem(0); flipMem(j); await nap(1150); }
              while ((i = mem.findIndex(m => !m.done)) >= 0){ flipMem(i); flipMem(mem.findIndex((m, k) => k !== i && !m.done && cost(k) + cost(i) === 7)); await nap(480); } await nap(550); },
            echo(){ for (const seq of ["UG", "GRU", "PGUR", "UGRPG"]) { tap("#echoGo"); echo.seq = [...seq]; echo.busy = false; echoWant().forEach(k => tap(`[data-pad="${k}"]`)); echoStop(); echoPlay(); }
              tap("#echoGo"); times(2, () => { echo.seq = ["U", "G"]; echo.pos = 0; echo.busy = false; tap('[data-pad="G"]'); }); echoStop(); echoOpen(); },
            pop(){ times(8 * rounds, () => { tap("#popGo"); $("popCall").onclick(); times(6, () => { popShow(); Object.keys(pop.up).forEach(k => popHit(+k)); }); popEnd(); }); },
            async popSwitch(){ g = "pop"; for (let i = 0; i < 6; i++){ tap("#popGo"); pop.end = Date.now() + pop.dur / 2 - 1; await nap(130); popStop(); } },
            fog(){ times(15 * rounds, () => { newFog(); fog.t0 = 0; const b = [...document.querySelectorAll("#fogOpts button")]; b.forEach(x => x.click()); }); },
            catch(){ times(12 * rounds, () => { openCatch(); tap("#catchGo"); while (tc.chests < 3) chestGot(1 + Math.floor(Math.random() * 5)); catchEnd(); }); },
            bubbles(){ times(25 * rounds, () => { newBubbles(); bb.on = true; $("bbSlots").onclick(); const pop1 = k => { const b = document.createElement("button"); $("bubField").appendChild(b); popBubble(b, k); };
              times(30, () => { bb.nagAt = 0; pop1(rnd(["U", "R"])); }); }); },
          };
          for (const id of Object.keys(play)){
            if (id !== "popSwitch"){ g = id; out[g] = new Set(); open(id, false); if (id !== "words" && id !== "party") ROCKET[id].restart(); open(id, true); DRAGON[id].restart(); if (!dragonOn(id)) throw new Error(id + " is not at Dragon level"); }
            const t0 = performance.now(); await play[id](); took[id] = Math.round(performance.now() - t0);
          }
          g = "prizes"; out[g] = new Set(); times(50, () => { dragonWin("count"); }); DRAGON_LADDER.forEach(r => [r.at - 1, r.at].forEach(n => { renderLadder($("dGrid"), DRAGON_LADDER, n, "", "at the Dragon level"); document.querySelectorAll("#dGrid .tcard").forEach(b => b.click()); }));
          open("count", false); stats.rocket.count = 2; addStar(); console.debug("TOOK " + JSON.stringify(took));
          return Object.fromEntries(Object.entries(out).map(([k, v]) => [k, [...v]])); }""", int(os.environ.get("DRAGON_ROUNDS", 1)))  # DRAGON_ROUNDS=10: a long look
        clips = await p.evaluate("(window.__VOICE_PACK__ || {}).clips || {}")
        assert len(said) == 13 and all(len(v) >= 5 for v in said.values()), {k: len(v) for k, v in said.items()}
        if os.environ.get("DRAGON_LINES"): json.dump(said, open(os.environ["DRAGON_LINES"], "w", encoding="utf-8"), ensure_ascii=False, indent=0)
        def gaps(t): return [x for s in voice_lines.sentences(t) for x in ([s] if s in clips else voice_lines.pieces(s)) if x not in clips]
        missing = {g: sorted({x for t in v for x in gaps(t)}) for g, v in said.items()}
        missing = {g: v for g, v in missing.items() if v}
        assert not missing, "no recording for " + "; ".join(f"{g}: {len(v)}, e.g. {v[:4]}" for g, v in missing.items()) + ". See Voice pack in DEVELOPMENT.md"
    finally:
        await ctx.close()

@test
async def voice_pack_speaks_recorded_lines(pg, mode):
    """A line plays its recordings when all its sentences have one; anything else goes to the tablet's voice."""
    if mode != "android": return
    ctx = await pg.context.browser.new_context()
    try:
        await ctx.add_init_script(FAKE_ANDROID + "window.__noDailyHello = true;" + """window.__audio = [];
          const play = HTMLMediaElement.prototype.play;
          HTMLMediaElement.prototype.play = function(){ window.__audio.push(this); return window.__noAudio ? Promise.reject(new Error('no audio')) : play.call(this); };""")
        p = await ctx.new_page(); await p.goto(AND); await p.wait_for_timeout(500)
        # speak a line through the shim; report what played, what the engine was given, and the events
        speak = lambda t: p.evaluate("""async t => { __audio.length = 0; __calls.length = 0; const ev = [];
            const u = new SpeechSynthesisUtterance(t); u.onstart = () => ev.push('start');
            await new Promise(r => { u.onend = u.onerror = () => { ev.push('end'); r(); }; speechSynthesis.speak(u); setTimeout(r, 15000); });
            return { files: __audio.map(a => a.src.split('/').slice(-2).join('/')), heard: __audio.reduce((n, a) => n + a.currentTime, 0),
                     engine: __calls.filter(c => c.t).map(c => c.t), ev }; }""", t)
        await p.evaluate("speechSynthesis.cancel()")
        clips = await p.evaluate("(window.__VOICE_PACK__ || {}).clips || {}")

        unknown = "Zorblax likes pickles."
        r = await speak(unknown)
        assert r["engine"] == [unknown] and not r["files"] and r["ev"] == ["start", "end"], f"a line with no recording must fall through: {r}"

        r = await speak("Hooray! You used all 5 mana.  It's a dragon party!")  # three sentences, and a stray double space
        want = ["voice/" + clips[k] for k in ["Hooray!", "You used all 5 mana.", "It's a dragon party!"]] if clips else ["(no pack)"]
        assert r["files"] == want and not r["engine"] and r["ev"] == ["start", "end"], f"recorded line: {r}, wanted {want}"
        assert r["heard"] > 1.5, f"the recordings did not really play: {r}"

        r = await speak("cloud, star, moon.")  # a list in any order is put together from its words
        want = ["voice/" + clips.get(k, "?") for k in ["cloud,", "star,", "moon."]]
        assert r["files"] == want and not r["engine"], f"a list from its pieces: {r}, wanted {want}"

        r = await speak("Hooray! " + unknown)
        assert r["engine"] == ["Hooray! " + unknown] and not r["files"], f"one voice per line, so one missing sentence sends all of it: {r}"

        await p.evaluate("window.__noAudio = true"); r = await speak("Hooray! It's a dragon party!"); await p.evaluate("window.__noAudio = false")
        assert r["engine"] == ["Hooray! It's a dragon party!"] and r["ev"] == ["start", "end"], f"a recording that won't play must fall through: {r}"

        r = await p.evaluate("""async () => { __audio.length = 0; __calls.length = 0; let ended = false;
            const u = new SpeechSynthesisUtterance("Hooray! It's a dragon party!"); u.onend = () => { ended = true; };
            speechSynthesis.speak(u); await new Promise(r => setTimeout(r, 200)); speechSynthesis.cancel(); await new Promise(r => setTimeout(r, 1500));
            return { ended, played: __audio.length, paused: __audio.every(a => a.paused), engine: __calls.filter(c => c.t).length }; }""")
        assert r == {"ended": False, "played": 1, "paused": True, "engine": 0}, f"stopping must silence a recorded line: {r}"

        # the recordings are one voice in the settings: a grown-up's pick of a tablet voice wins, and can be undone
        pick = lambda v: p.evaluate("v => { const s = document.getElementById('voiceSel'); s.value = v; s.onchange({ target: s }); speechSynthesis.cancel(); return s.value; }", v)
        said = lambda: p.evaluate("""async () => { __audio.length = 0; __calls.length = 0; say("It's a dragon party!"); await new Promise(r => setTimeout(r, 300));
            const r = { played: __audio.length, engine: __calls.filter(c => c.t).map(c => c.v) }; stopSpeech(); return r; }""")
        assert await said() == {"played": 1, "engine": []}, f"the recordings are the voice to start with: {await said()}"
        assert await pick("en-gb-b") == "en-gb-b"; r = await said()
        assert r == {"played": 0, "engine": ["en-gb-b"]}, f"a tablet voice picked in settings must be used: {r}"
        assert await pick("en_GB-cori-high") == "en_GB-cori-high"; r = await said()
        assert r == {"played": 1, "engine": []}, f"picking Rootha's voice brings the recordings back: {r}"
        await p.evaluate("localStorage.removeItem('luna_cori'); localStorage.setItem('luna_voicename', '\"en-gb-b\"')")
        await p.reload(); await p.wait_for_timeout(500); r = await said()
        assert r == {"played": 1, "engine": []}, f"a voice saved before the app had recordings must not switch them off: {r}"

        # a built-in story about two card friends is read aloud from recordings, title to last line
        told = await p.evaluate("""() => { const st = tellStory(PACK.stories[0], 'plane', ['Rootha', 'Muddle']);
            showStory(st.title, st.body); return [st.title, ...[...document.querySelectorAll('#storyText .s')].map(e => e.textContent)]; }""")
        sys.path.insert(0, os.path.join(ROOT, "tools")); import voice_lines
        # and Sky Trip: many random puzzles of every kind and level, day and night, with every wrong answer
        told += await p.evaluate("""() => { const out = []; for (let n = 0; n < 40; n++) for (const k of TRIP_KINDS) for (const lv of [1, 3, 5]) for (const night of [false, true]){
            const q = tripPuzzle(k, lv, night); out.push(q.say, q.why || '', q.then || ''); if (k !== 'most') q.opts.forEach(o => out.push(`Not ${o.label}.`)); } return out; }""")
        gaps = sorted({x for t in told for s in voice_lines.sentences(t) for x in ([s] if s in clips else voice_lines.pieces(s)) if x not in clips})
        assert len(told) > 5 and not gaps, f"{len(gaps)} story or Sky Trip lines with no recording: {gaps[:12]}"
        lines = await p.evaluate(open(os.path.join(ROOT, "tools", "voice_lines.js"), encoding="utf-8").read())
        need = voice_lines.all_sentences(voice_lines.source_lines() | set(lines))
        missing = [x for x in need if x not in clips]
        # some slack, so a change to the words doesn't have to re-record the pack in the same commit
        assert len(missing) <= len(need) * 0.05, f"{len(missing)} of {len(need)} sentences have no recording, e.g. {missing[:3]}: see Voice pack in DEVELOPMENT.md"
    finally:
        await ctx.close()

NO_SERVER = "window.__caps = cloudCaps; cloudCaps = null; videoDown = false; magicOnly.clear(); Object.keys(magicDown).forEach(k => delete magicDown[k]); refreshCloudUI();"
BACK_ONLINE = "cloudCaps = window.__caps; videoDown = false; magicOnly.clear(); Object.keys(magicDown).forEach(k => delete magicDown[k]); refreshCloudUI();"

@test
async def offline_movies(pg, mode):
    # No server at all (the plane): "Make it move" makes a living picture on the tablet, for cards, creatures and paintings.
    keep = await pg.evaluate("JSON.stringify([alive, drawings, cast])")
    try:
        await pg.evaluate(NO_SERVER + "Object.keys(alive).forEach(k => delete alive[k]); window.__said = []; window.__say = say; say = (t, f) => { __said.push(String(t)); __say(t, f); }; magicMs = 1500; true")
        await pg.evaluate("""drawings = [{ id: 'alv1', at: 1, img: (() => { const c = document.createElement('canvas'); c.width = 320; c.height = 240; const x = c.getContext('2d'); x.fillStyle = '#fff'; x.fillRect(0, 0, 320, 240); x.fillStyle = '#E03'; x.fillRect(90, 60, 120, 120); return c.toDataURL('image/jpeg', .8); })() }]""")
        frame = "(() => { const c = document.querySelector('#vMedia canvas'); return c.toDataURL('image/jpeg', .5); })()"
        for who in ["CARDS.find(c => c.name === 'Goldspan Dragon')", "petToCard(pets[0])", "paintingCard(drawings[0])"]:
            fresh = await pg.evaluate(f"!clipKeys.has(clipKeyFor({who}))")
            if not fresh: continue  # android already has a real clip of this card from the server tests
            await pg.evaluate(f"openViewer({who})")
            assert await pg.is_visible("#vMake"), f"no Make it move for {who}"
            await pg.click("#vMake"); await pg.wait_for_selector("#vMedia canvas", timeout=4000)
            a = await pg.evaluate(frame)  # a moving picture soon shows a different frame; a still one never does
            await pg.wait_for_function(f"a => {frame} !== a", arg=a, timeout=4000)
            assert await pg.evaluate(f"!!alive[clipKeyFor({who})]"), "not remembered"
            await pg.wait_for_selector("#vPlay:not(.hidden)", timeout=6000); assert not await pg.is_visible("#vMake"), "offers a server that isn't there"
            await pg.click("#vClose"); assert await pg.locator("#vMedia canvas").count() == 0, "still animating after Close"
        assert not [t for t in await pg.evaluate("__said") if "didn't work" in t], "a failure message with no server"
        await pg.evaluate("openPet(pets[0])"); assert await pg.is_visible("#pmMovie"), "no movie button on a creature"; await pg.click("#pmClose")
        await pg.evaluate("go('studio', true)"); assert await pg.locator('[data-movie="alv1"]').count() == 1, "no movie button on a painting"
        # they join Movie night, which plays each one to its end and finishes by itself
        await pg.evaluate("go('book', true)"); assert await pg.is_visible("#theaterBtn"), "no Movie night"
        await pg.evaluate("theater.list = [petToCard(pets[0])]; $('theater').classList.remove('hidden'); theaterAt(0)")
        await pg.wait_for_selector("#thMedia canvas", timeout=4000)
        await pg.wait_for_function("document.getElementById('thName').textContent.includes('The end')", timeout=8000)
        await pg.click("#thStop")
        # reduce motion: still a movie that ends, without the bouncing
        await pg.emulate_media(reduced_motion="reduce")
        await pg.evaluate("window.__done = false; openViewer(petToCard(pets[0])); setTimeout(() => document.querySelector('#vMedia canvas').addEventListener('ended', () => { __done = true; }), 200); true")
        await pg.wait_for_function("window.__done", timeout=6000); await pg.click("#vClose")
        if mode == "web":  # her living pictures are in the backup; unknown keys are not restored
            await pg.evaluate("go('book', true)"); d = await fresh_backup(pg)
            assert d["alive"], "not in the backup"
            d["alive"]["<b>"] = 1; await pg.evaluate("Object.keys(alive).forEach(k => delete alive[k])")
            await pg.set_input_files("#bkFile", files=[{"name": "b.json", "mimeType": "application/json", "buffer": json.dumps(d).encode()}])
            await pg.wait_for_function("Object.keys(alive).length > 0", timeout=5000)
            assert not await pg.evaluate("'<b>' in alive"), "restore kept a bad key"
    finally:
        await pg.emulate_media(reduced_motion="no-preference")
        await pg.evaluate("""k => { const [al, dr, ca] = JSON.parse(k); say = window.__say || say; magicMs = 9000; closeTheater(); Object.keys(alive).forEach(i => delete alive[i]); Object.assign(alive, al); store('luna_alive', alive);
            drawings = dr; store('luna_drawings', drawings); Object.keys(cast).forEach(i => delete cast[i]); Object.assign(cast, ca); store('luna_cast', cast); """ + BACK_ONLINE + "}", keep)
        await home(pg)

@test
async def offline_pictures(pg, mode):
    # No server: the magic picture follows her words and scene, a new one each tap; the paintbrush has four styles in turn.
    keep = await pg.evaluate("JSON.stringify(drawings)")
    try:
        await pg.evaluate(NO_SERVER); await pg.click("[data-go=maker]"); await pg.evaluate("draft = newDraft(); renderMaker()")
        assert await pg.is_visible("#artAI") and await pg.is_visible("#wordBox"), "magic picture or its words missing with no server"
        await pg.click('#wordRow [data-w="rainbow"]'); await pg.click('#sceneRow [data-bg="space"]')
        await pg.click("#artAI"); await pg.wait_for_function("draft.artBy === 'ai' && !aiBusy", timeout=8000)
        one = await pg.evaluate("draft.art"); assert await pg.evaluate("isImgData(draft.art)"), "not a picture"
        await pg.click("#artAI"); await pg.wait_for_function("o => draft.art !== o && !aiBusy", arg=one, timeout=8000)
        # every magic word changes the picture (same seed, with and without the word)
        same = await pg.evaluate("""MAGIC_WORDS.map(w => w[0]).filter(w => { const d = { kind: 'kitty', color: 'P', acc: 'none' };
            return paintMagic(d, 5).toDataURL() === paintMagic({ ...d, words: [w] }, 5).toDataURL(); })""")
        assert not same, f"these words change nothing: {same}"
        await pg.evaluate("""(() => { const c = document.createElement('canvas'); c.width = 480; c.height = 360; const x = c.getContext('2d'); x.fillStyle = '#fff'; x.fillRect(0, 0, 480, 360);
            x.strokeStyle = '#70C'; x.lineWidth = 20; x.beginPath(); x.arc(240, 180, 90, 0, 7); x.stroke(); draft.art = c.toDataURL('image/jpeg', .8); draft.artBy = 'draw'; delete draft.artOrig; renderMaker(); })()""")
        mine, looks = await pg.evaluate("draft.art"), set()
        for _ in range(4):
            assert await pg.is_visible("#artRemix"), "no more styles to try"
            was = await pg.evaluate("draft.art"); await pg.click("#artRemix")
            await pg.wait_for_function("o => draft.artBy === 'remix' && draft.art !== o && !aiBusy", arg=was, timeout=8000); looks.add(await pg.evaluate("draft.art"))
        assert len(looks) == 4, "the four styles aren't different"
        await pg.click("#artUndo"); assert await pg.evaluate("draft.art") == mine, "her own drawing wasn't kept"
        await pg.evaluate("m => { drawings = [{ id: 'off1', img: m, at: 1 }]; go('studio', true); }", mine)
        await pg.click('[data-magic="off1"]'); await pg.wait_for_function("drawings.length === 2 && drawings[1].magic === 'off1'", timeout=8000)
        assert await pg.evaluate("drawings[0].img") == mine, "the painting itself changed"
    finally:
        await dismiss(pg); await pg.evaluate("k => { drawings = JSON.parse(k); store('luna_drawings', drawings); " + BACK_ONLINE + "}", keep); await home(pg)

@test
async def offline_stories(pg, mode):
    # No server and no claude.ai: Story Time tells a story from the pack about the friends and the place she picked.
    keep = await pg.evaluate("JSON.stringify(stories)")
    try:
        await pg.evaluate(NO_SERVER + "window.__sample = sampleCap; sampleCap = null"); await home(pg)
        assert await pg.is_visible("#storyTile"), "Story Time hidden with no server"
        await pg.click("[data-go=story]"); await pg.locator("#storyWhere .pick", has_text="Airplane").click()
        who = await pg.evaluate("whoOptions().find(o => o.key === storyWho[0]).name")
        n = await pg.evaluate("stories.length"); titles = []
        for _ in range(8):
            await pg.click("#storyGo"); await pg.wait_for_function("document.querySelectorAll('#storyText .s').length > 5", timeout=4000)
            titles.append(await pg.inner_text("#storyTitle")); body = await pg.inner_text("#storyText")
            assert who in body and "Luna" in body and "airplane" in body, f"not her story: {body[:200]}"
            await pg.click("#storyNew")
        assert len(set(titles)) == 8, f"stories repeat before every plot is told: {titles}"
        assert await pg.evaluate("stories.length") == min(20, n + 8), "not kept in her story list"
        # every plot in every place reads cleanly: all blanks filled, right sum, a comfortable length
        bad = await pg.evaluate("""PACK.stories.flatMap(s => PLACES.map(p => { const t = tellStory(s, p.id, ['Princess Starmane', 'Muddle']), w = t.body.split(/\\s+/).length;
            return /[{}]|undefined/.test(t.title + t.body) || w < 90 || w > 200 || !/\\b(blue)\\b/.test(t.body) ? s.id + '/' + p.id + ' ' + w : ''; })).filter(Boolean)""")
        assert not bad, f"stories with problems: {bad}"
    finally:
        await pg.evaluate("k => { stopStory(); sampleCap = window.__sample; stories = JSON.parse(k); store('luna_stories', stories); " + BACK_ONLINE + "}", keep); await home(pg)

@test
async def server_down_still_magic(pg, mode):
    # /health says a feature is on, but the service behind it is dead (Azure off): she still gets her magic, never "didn't work".
    keep = await pg.evaluate("JSON.stringify([stories, alive, cloud.url])")
    try:
        await pg.evaluate("window.__caps = cloudCaps; window.__sample = sampleCap; sampleCap = null; cloud.url = 'http://127.0.0.1:9'; cloudCaps = { story: true, image: true, remix: true, video: true, voices: [] }; refreshCloudUI(); window.__said = []; window.__say = say; say = (t, f) => { __said.push(String(t)); __say(t, f); }; true")
        await pg.click("[data-go=story]"); await pg.locator("#storyWhere .pick", has_text="Castle").click(); await pg.click("#storyGo")
        await pg.wait_for_function("document.querySelectorAll('#storyText .s').length > 5", timeout=8000); await home(pg)
        await pg.click("[data-go=maker]"); await pg.evaluate("draft = newDraft(); renderMaker()")
        await pg.click("#artAI"); await pg.wait_for_function("draft.artBy === 'ai' && !aiBusy", timeout=8000)
        await pg.evaluate("draft.artBy = 'draw'; renderMaker()"); await pg.click("#artRemix"); await pg.wait_for_function("draft.artBy === 'remix' && !aiBusy", timeout=8000)
        await pg.evaluate("openViewer(petToCard(pets[1]))"); await pg.click("#vMake"); await pg.wait_for_selector("#vMedia canvas", timeout=4000)
        await pg.wait_for_function("videoDown", timeout=8000)
        assert await pg.locator("#vMedia canvas").count() == 1, "the living picture went away when the server failed"
        assert not await pg.is_visible("#vMake"), "still offers a server that is down"
        await pg.click("#vClose")
        said = await pg.evaluate("__said"); assert not [t for t in said if "didn't work" in t or "lost on the way" in t], f"she heard a failure: {said}"
        assert await pg.evaluate("videoDown && ['story', 'image', 'remix'].every(k => magicDown[k])"), "would ask the dead server again"
    finally:
        await dismiss(pg)
        await pg.evaluate("""k => { stopStory(); const [st, al, u] = JSON.parse(k); say = window.__say || say; sampleCap = window.__sample; cloud.url = u; stories = st; store('luna_stories', stories);
            Object.keys(alive).forEach(i => delete alive[i]); Object.assign(alive, al); store('luna_alive', alive); """ + BACK_ONLINE + "}", keep); await home(pg)

@test
async def bundled_movies(pg, mode):
    # A family build carries Rootha's movies inside the APK: on the shelf with no server, NEW until watched, and played to the end.
    if mode != "android": return
    with open(os.path.join(ROOT, "android", "assets", "smoke-short.mp4"), "wb") as f: f.write(CLIP)
    try:
        await pg.evaluate(NO_SERVER + "window.__idx = shortsIndex; shortsIndex = []; bundledShorts = [{ id: 'smoke-short', title: 'Hello Luna' }]; window.__dir = SHORT_DIR; SHORT_DIR = ''; go('book', true); renderShorts()")
        assert await pg.locator("#shortRow .short").count() == 1 and await pg.is_visible("#shortsSec"), "bundled movie not on the shelf"
        await pg.evaluate("window.__ended = false; const iv = setInterval(() => { const v = document.querySelector('#thMedia video'); if (v){ v.addEventListener('ended', () => { window.__ended = true; }); clearInterval(iv); } }, 20); true")
        await pg.click('#shortRow [data-short="smoke-short"]')
        await pg.wait_for_function("document.getElementById('thName').textContent.includes('The end')", timeout=15000)
        assert await pg.evaluate("window.__ended"), "the bundled movie didn't play"
        await pg.click("#thStop")
        # the server knows the same movie: shown once
        await pg.evaluate("shortsIndex = [{ id: 'smoke-short', title: 'Hello Luna' }]; shortHave.add('v:smoke-short'); renderShorts()")
        assert await pg.locator("#shortRow .short").count() == 1, "shown twice"
    finally:
        os.remove(os.path.join(ROOT, "android", "assets", "smoke-short.mp4"))
        await pg.evaluate("shortHave.delete('v:smoke-short'); bundledShorts = []; SHORT_DIR = window.__dir; shortsIndex = window.__idx; delete seenGames['short:smoke-short']; store('luna_seen', seenGames); renderShorts(); " + BACK_ONLINE); await home(pg)

TRIP_KEEP = "JSON.stringify([sky, eggs, stats, stars, xp, owned, drawings, theme, week])"
TRIP_BACK = """k => { say = window.__say || say; const [sk, eg, st, a, b, ow, dr, th, wk] = JSON.parse(k);
    const put = (o, v, key) => { Object.keys(o).forEach(i => delete o[i]); Object.assign(o, v); store(key, o); };
    put(sky, sk, 'luna_sky'); put(eggs, eg, 'luna_eggs'); put(stats, st, 'luna_stats'); put(owned, ow, 'luna_owned'); put(week, wk, 'luna_week');
    stars = a; xp = b; store('luna_stars', a); store('luna_xp', b); drawings = dr; store('luna_drawings', dr); theme = th; store('luna_theme', th); applyTheme(); renderStars(); renderAccRow(); renderSecrets(); }"""
HEAR = "window.__said = []; window.__say = window.__say || say; say = (t, f) => { __said.push(String(t)); __say(t, f); };"

async def fly(pg, clouds=6):
    """Answers every puzzle of a flight with real taps, the first one wrong once; returns the kinds of puzzle seen."""
    kinds = []
    for i in range(clouds):
        if await pg.is_visible("#tpReady"): await pg.click("#tpReady")
        q = await pg.evaluate("({ kind: trip.q.kind, right: trip.q.right, n: trip.q.opts.length, friends: Object.keys(sky.f).length, stars })"); kinds.append(q["kind"])
        if i == 0:
            await pg.click(f"#tpAns .ans >> nth={(q['right'] + 1) % q['n']}")
            assert await pg.evaluate("stars") == q["stars"] and not await pg.is_visible("#tpNext"), "a wrong answer counted"
            assert "try again" in (await pg.evaluate("__said.at(-1)")).lower(), "no gentle try again"
        await pg.click(f"#tpAns .ans >> nth={q['right']}")
        assert await pg.evaluate("stars") > q["stars"], "no star for the right answer"
        assert await pg.evaluate("Object.keys(sky.f).length") == min(24, q["friends"] + 1), "no new sky friend"
        assert await pg.is_visible("#tpNext"), "no way to fly on"
        await pg.click("#tpNext")
    return kinds

@test
async def sky_trip(pg, mode):
    # ✈️ Six clouds, six kinds of puzzle, a new sky friend at each, and a landing party. Then the secret moon and its Night Flight.
    keep = await pg.evaluate(TRIP_KEEP)
    try:
        await pg.evaluate(HEAR + "trip.i = 0; sky.f = {}; sky.n = 0; sky.m = 0; delete eggs.moon; delete eggs.roll; delete (stats.gxp || {}).trip; true"); await home(pg)
        await pg.click("[data-go=trip]")
        said = await pg.evaluate("__said.at(-1)"); assert "Captain Luna" in said and await pg.evaluate("trip.q.say") in said, f"the flight opens without its puzzle: {said}"
        assert await pg.locator("#tpAlbum button").count() == 24 and not await pg.is_visible("#tpMoon"), "album or moon wrong at the start"
        assert await pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "scrolls sideways"
        kinds = await fly(pg); assert len(set(kinds)) == 6, f"a flight should have six kinds of puzzle: {kinds}"
        assert await pg.is_visible("#celebrate") and await pg.evaluate("$('celImg').src.startsWith('data:image/jpeg')"), "no landing party postcard"
        assert await pg.evaluate("drawings.at(-1).img === $('celImg').src"), "the first postcard isn't in Art Studio"
        await dismiss(pg)
        assert "6 of 24" in await pg.inner_text("#tpCount")
        assert await pg.is_visible("#tpMoon"), "no secret moon after the first landing"
        await pg.click("#tpMoon"); assert await pg.evaluate("!!eggs.moon && trip.night"), "the moon didn't open the Night Flight"; await dismiss(pg)
        await fly(pg); assert await pg.evaluate("sky.m === 1 && Object.keys(sky.f).length === 13"), "Night Flight should end with an extra friend"
        await dismiss(pg)
        for _ in range(5): await pg.click("#tpPlane")
        assert await pg.evaluate("!!eggs.roll"), "barrel roll secret not found"
    finally:
        await dismiss(pg); await pg.evaluate(TRIP_BACK, keep); await home(pg)

@test
async def sky_trip_boarding_and_pause(pg, mode):
    # Every flight starts with a boarding pass, and going Home in the middle never loses the flight.
    keep = await pg.evaluate(TRIP_KEEP)
    try:
        await pg.evaluate(HEAR + "sky.f = {}; sky.n = 2; sky.m = 0; trip.i = 0; window.__quietCelebrations = false; true"); await home(pg)
        await pg.click("[data-go=trip]")
        txt = await pg.evaluate("document.querySelector('#celebrate .box.boarding svg').textContent"); assert "Luna" in txt and "A3" in txt, f"no boarding pass: {txt}"
        await pg.click("#celOk"); assert await pg.evaluate("trip.q.say") in await pg.evaluate("__said.at(-1)"), "the first puzzle isn't read out after the pass"
        await pg.evaluate("window.__quietCelebrations = true")
        if await pg.is_visible("#tpReady"): await pg.click("#tpReady")
        await pg.click(f"#tpAns .ans >> nth={await pg.evaluate('trip.q.right')}"); await pg.click("#tpNext"); q = await pg.evaluate("trip.q.say")
        await home(pg); await pg.click("[data-go=trip]")
        assert await pg.evaluate("trip.i === 1") and await pg.evaluate("trip.q.say") == q, "going Home lost the flight"
        assert q in await pg.evaluate("__said.at(-1)"), "the puzzle isn't read again on coming back"
        assert not await pg.is_visible("#celebrate"), "a second boarding pass in the middle of a flight"
    finally:
        await pg.evaluate("window.__quietCelebrations = true; trip.i = 0; trip.q = null; true"); await dismiss(pg); await pg.evaluate(TRIP_BACK, keep); await home(pg)

@test
async def sky_trip_puzzles(pg, mode):
    # 900 puzzles at every level: one right answer, no doubles, all of it said out loud, and the sums really add up.
    if mode != "web": return
    bad = await pg.evaluate("""(() => { const out = [], seen = new Set();
      for (let lv = 1; lv <= 5; lv++) for (const night of [false, true]) for (const kind of TRIP_KINDS) for (let i = 0; i < 15; i++){
        const q = tripPuzzle(kind, lv, night), labels = q.opts.map(o => o.label), where = `${kind} ${lv} ${night}`; seen.add(q.say);
        if (new Set(labels).size !== labels.length || labels.length < 3 || labels.some(l => !l)) out.push(where + ' choices ' + labels);
        if (!(q.right >= 0 && q.right < labels.length)) out.push(where + ' right');
        if (!q.say || /undefined|NaN/.test(q.say + q.show + JSON.stringify(q.opts))) out.push(where + ' text ' + q.say);
        if (kind === 'sum'){ const n = q.say.match(/\\d+/g).map(Number), want = /fly away/.test(q.say) ? n[0] + n[1] - n[2] : n[0] + n[1];
          if (+labels[q.right] !== want || want < 0 || want > 20) out.push(where + ' sum ' + q.say + labels[q.right]); }
        if (kind === 'most'){ const v = q.opts.map(o => +o.label), best = /fewest/.test(q.say) ? Math.min(...v) : Math.max(...v);
          if (v[q.right] !== best || q.opts.some((o, j) => (o.e.match(/<i>/g) || []).length !== v[j])) out.push(where + ' most ' + v); }
        if (kind === 'next'){ const s = q.seq.concat(labels[q.right]); if (![2, 3, 4].some(p => s.length > p + 1 && s.every((x, j) => j < p || x === s[j - p]))) out.push(where + ' pattern ' + s); }
      } if (seen.size < 150) out.push('too few different puzzles: ' + seen.size); return [...new Set(out)].slice(0, 8); })()""")
    assert not bad, f"bad puzzles: {bad}"
    # The biggest night sum, 11 and 11 with the smallest number flying away: the draw comes up too rarely to wait for it.
    top = await pg.evaluate("""(() => { const real = Math.random, draws = [.5, .999, .999, 0]; Math.random = () => draws.length ? draws.shift() : real();
      try { const q = tripPuzzle("sum", 5, true); return { say: q.say, right: +q.opts[q.right].label }; } finally { Math.random = real; } })()""")
    assert top["say"].startswith("11 ") and "and 11 more" in top["say"] and top["right"] <= 20, f"a sum past 20: {top}"

@test
async def sky_trip_prizes_and_backup(pg, mode):
    keep = await pg.evaluate(TRIP_KEEP)
    try:
        await pg.evaluate("sky.f = {}; delete owned['acc:plane']; delete owned['theme:sky']; go('trip', true); for (let i = 0; i < 7; i++) skyFriend(); true")
        assert not await pg.evaluate("!!owned['acc:plane']"), "prize too early"
        await pg.evaluate("skyFriend()"); assert await pg.evaluate("!!owned['acc:plane'] && !owned['theme:sky']"), "8 friends: no airplane for creatures"
        await pg.evaluate("for (let i = 0; i < 8; i++) skyFriend()"); assert await pg.evaluate("!!owned['theme:sky']"), "16 friends: no Sky colors"
        await pg.evaluate("for (let i = 0; i < 12; i++) skyFriend()"); assert await pg.evaluate("Object.keys(sky.f).length") == 24, "more friends than there are"
        if mode == "web":
            await pg.evaluate("sky.n = 4; store('luna_sky', sky); go('book', true)"); d = await fresh_backup(pg)
            d["sky"]["f"]["<b>"] = 1; await pg.evaluate("sky.f = {}; sky.n = 1; true")
            await pg.set_input_files("#bkFile", files=[{"name": "b.json", "mimeType": "application/json", "buffer": json.dumps(d).encode()}])
            await pg.wait_for_function("Object.keys(sky.f).length > 0", timeout=5000)
            assert await pg.evaluate("Object.keys(sky.f).length === 24 && sky.n === 4 && !sky.f['<b>']"), "sky friends not restored cleanly"
    finally:
        await dismiss(pg); await pg.evaluate(TRIP_BACK, keep); await home(pg)

@test
async def home_flyby(pg, mode):
    # A little plane crosses the top of the home screen now and then. Catching it is a secret; missing it costs nothing.
    keep = await pg.evaluate(TRIP_KEEP)
    try:
        await home(pg); await pg.evaluate(HEAR + "delete eggs.plane; flyby()")
        box = await pg.locator("#flyby").bounding_box(); assert box and box["width"] >= 52 and box["height"] >= 52, f"plane too small to catch: {box}"
        await pg.evaluate("flyby()"); assert await pg.locator("#flyby").count() == 1, "two planes at once"
        await pg.locator("#flyby").dispatch_event("click"); assert await pg.evaluate("!!eggs.plane"), "catching the plane isn't a secret"
        assert await pg.locator("#flyby").count() == 0; await dismiss(pg)
        await pg.evaluate("flyby(); go('count', true)"); assert await pg.locator("#flyby").count() == 0, "the plane followed her into a game"
        await pg.evaluate("flyby()"); assert await pg.locator("#flyby").count() == 0, "a plane over a game"
    finally:
        await dismiss(pg); await pg.evaluate(TRIP_BACK, keep); await home(pg)

@test
async def dragon_tier_core(pg, mode):
    # 🐉 Dragon level: earned above 🚀 (three rocket wins in that game, or level 2 for Dragon Party), chosen with the
    # same top-bar button, with its own wins and prizes. Dragon Party is the first game that has one.
    await home(pg)
    keep = await pg.evaluate("JSON.stringify([stats, owned, stars, xp, week, seenGames])")
    lit = "[document.getElementById('rocketBtn').textContent, rocketOn('count'), dragonOn('count')]"
    async def tap():
        await dismiss(pg); await pg.click("#rocketBtn")
    try:
        await pg.evaluate("""window.__said = []; window.__say = say; say = (t, f) => { __said.push(String(t)); __say(t, f); };
            window.__q = []; window.__qc = queueCelebrate; queueCelebrate = c => { __q.push(c.title); };
            window.__real = [ROCKET.count, DRAGON.count]; window.__r = 0; ROCKET.count = { restart(){ window.__r++ } }; DRAGON.count = { restart(){} };
            ['gxp', 'rocket', 'big', 'dragon', 'dwins'].forEach(k => delete stats[k]); delete owned['brush:pheart']""")
        await pg.evaluate("go('count', true)")
        await tap(); assert await pg.evaluate(lit) == ["🚀", True, False]
        await tap(); assert await pg.evaluate(lit) == ["🚀", False, False], "an unearned dragon showed up"
        await tap(); await pg.evaluate("addStar(1); addStar(1)")
        assert await pg.evaluate("!dragonOpen('count')"), "open too early"
        await pg.evaluate("addStar(1)")
        assert await pg.evaluate("dragonOpen('count') && __q.filter(t => t.startsWith('Dragon level')).length === 1"), "3 rocket wins didn't open it, once"
        assert "more" in await pg.get_attribute("#rocketBtn", "class"), "no sign that the dragon is waiting"
        n = await pg.evaluate("__r"); await tap()
        assert await pg.evaluate(lit) == ["🐉", True, True] and await pg.evaluate("__r") == n + 1, "second tap didn't bring the dragon"
        await pg.set_viewport_size({"width": 360, "height": 780})
        assert await pg.evaluate("document.getElementById('screenTitle').offsetHeight < 40 && document.documentElement.scrollWidth <= innerWidth + 1"), "header breaks at 360px"
        await pg.set_viewport_size({"width": 400, "height": 860})
        await pg.evaluate("addStar(1)")
        assert await pg.evaluate("stats.dwins.count === 1 && stats.rocket.count === 4"), "a dragon star counts as both wins"
        await tap(); assert await pg.evaluate(lit) == ["🚀", False, False], "third tap didn't go back to normal"
        # Dragon Party: no button until level 2, then the dragon alone
        await pg.evaluate("go('party', true)")
        assert not await pg.is_visible("#rocketBtn"), "Dragon Party shows a button before it's earned"
        await pg.evaluate("stats.gxp.party = 10; go('party', true)")
        assert await pg.is_visible("#rocketBtn") and await pg.inner_text("#rocketBtn") == "🐉"
        assert "tap the dragon" in await pg.evaluate("__said.at(-1)"), "no dragon invite"
        await tap()
        line = await pg.evaluate("__said.at(-1)")
        assert await pg.evaluate("dragonOn('party') && (party.need === 8 || party.need === 9)") and "exactly three friends" in line, line
        for _ in range(30):
            assert await pg.evaluate("party.hand.some((a, i) => party.hand.some((b, j) => j > i && party.hand.some((c, k) => k > j && total(a) + total(b) + total(c) === party.need)))"), "nobody can finish this party"
            await pg.evaluate("newParty()")
        await pg.evaluate("party.need = 9; party.hand = ['Rootha', 'Goldspan Dragon', 'Faerie Mastermind', 'Prismari Pianist'].map(n => CARDS.find(c => c.name === n)); renderParty()")
        costs = await pg.evaluate("party.hand.map(total)")
        assert costs[:2] == [4, 5] and sorted(costs[2:]) == [2, 3], f"test hand changed: {costs}"
        s0 = await pg.evaluate("stars"); g = lambda i: pg.click(f"#ptHand button >> nth={i}")
        await g(0); await g(1)
        assert await pg.evaluate("stars") == s0 and not await pg.is_visible("#ptNext"), "two friends finished a three-friend party"
        assert "three friends" in await pg.evaluate("__said.at(-1)")
        await g(1); await g(2); await g(3)
        assert await pg.locator("#ptSeats i.got").count() == 3 and await pg.evaluate("stars") == s0 + 1, "4 + 2 + 3 didn't start the party"
        assert await pg.evaluate("stats.dwins.party === 1 && !(stats.rocket.party)")
        # prizes, Star Map, trophy, and Backup/Restore
        await pg.evaluate("for (let i = 0; i < 3; i++) dragonWin('party')")
        assert await pg.evaluate("dragonWins() === 5 && !!owned['brush:pheart'] && !owned['theme:amethyst']")
        await pg.evaluate("for (let i = 0; i < 45; i++) dragonWin('party')")
        assert await pg.evaluate("['theme:amethyst', 'acc:dragon', 'brush:dragon'].every(k => owned[k])"), "upper prizes missing"
        await dismiss(pg); await pg.evaluate("go('studio', true)")
        assert await pg.locator('.tool[data-tool="emo:💜"], .tool[data-tool="emo:🐉"]').count() == 2, "stamps not in Art Studio"
        await pg.evaluate("go('stars', true)")
        assert await pg.locator("#dGrid .tcard.got").count() == 6, "dragon ladder not drawn"
        assert "🐉" in await pg.inner_text('#gGrid [data-game="party"]'), "no dragon on the trophy"
        if mode == "web":
            await pg.evaluate("store('luna_stats', stats); go('book', true)")
            d = await fresh_backup(pg)
            await pg.evaluate("delete stats.dwins; store('luna_stats', stats)")
            await pg.set_input_files("#bkFile", files=[{"name": "b.json", "mimeType": "application/json", "buffer": json.dumps(d).encode()}])
            await pg.wait_for_function("stats.dwins && stats.dwins.party === 49 && stats.dwins.count === 1", timeout=5000)
    finally:
        await pg.set_viewport_size({"width": 400, "height": 860})
        await pg.evaluate("""k => { const [st, ow, s, x, wk, seen] = JSON.parse(k); if (window.__say) say = window.__say;
            if (window.__qc) queueCelebrate = window.__qc;
            if (window.__real){ const [r, d] = window.__real; if (r) ROCKET.count = r; else delete ROCKET.count; if (d) DRAGON.count = d; else delete DRAGON.count; }
            Object.keys(stats).forEach(i => delete stats[i]); Object.assign(stats, st); store('luna_stats', stats);
            Object.keys(owned).forEach(i => delete owned[i]); Object.assign(owned, ow); store('luna_owned', owned);
            Object.keys(seenGames).forEach(i => delete seenGames[i]); Object.assign(seenGames, seen); store('luna_seen', seenGames); renderNewTags();
            Object.assign(week, wk); store('luna_week', week);
            stars = s; xp = x; store('luna_stars', s); store('luna_xp', x); renderStars(); renderBrushes(); renderAccRow(); }""", keep)
        await home(pg)

@test
async def sweep_prizes(pg, mode):
    # The rocket ladder's prizes, earned by fifty rocket wins and then actually used.
    async with fresh(pg, mode) as pg:
        await pg.evaluate("stats.big = { count: true }; go('count', true); for (let i = 0; i < 50; i++) addStar(1)")
        assert await pg.evaluate("['brush:planet','theme:galaxy','acc:rocket','brush:comet'].every(k => owned[k]) && rocketWins() === 50"), "prizes not earned"
        await pg.evaluate("go('maker', true)"); plain = await pg.evaluate("petImg({ ...draft, acc: 'none' })")
        await pg.click('#accRow [data-a="rocket"]'); assert await pg.evaluate("petImg(draft)") != plain, "rocket accessory doesn't show"
        await snap(pg, mode, "prize-rocket-creature")
        await pg.evaluate("go('studio', true)"); await pg.click("#stNew")
        for t in ("emo:🪐", "emo:🌠"):
            await pg.evaluate("px.clearRect(0, 0, pc.width, pc.height); true"); await pg.click(f'[data-tool="{t}"]'); await stroke(pg)
            assert await pg.evaluate("px.getImageData(0, 0, pc.width, pc.height).data.some(v => v)"), f"{t} doesn't paint"
        await snap(pg, mode, "prize-stamps")
        await pg.evaluate("$('paint').classList.add('hidden'); go('shop', true)"); await pg.click('[data-item="theme:galaxy"] button')
        assert await pg.evaluate("document.body.classList.contains('theme-galaxy')"), "galaxy colors don't apply"
        await snap(pg, mode, "prize-galaxy")
        await pg.evaluate("go('stars', true)"); assert await pg.locator("#rGrid .tcard.got").count() == 6, "ladder not full"
        await snap(pg, mode, "prize-ladder")

async def run_mode(browser, mode):
    ctx = await browser.new_context(viewport={"width": 400, "height": 860}, has_touch=True)
    await ctx.add_init_script("window.__quietCelebrations = true; window.__noDailyHello = true;" + (FAKE_CLAUDE if mode == "web" else FAKE_ANDROID + NO_VOICE_PACK) + "if(!localStorage.getItem('luna_pets')){" + SEED_PETS + "}")
    pg = await ctx.new_page(); errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    if SPOKEN_LOG and mode == "android":
        await ctx.add_init_script("{ const f = AndroidBridge.speak; AndroidBridge.speak = (t, ...a) => { console.debug('SPOKE ' + t); return f(t, ...a); }; }")
        pg.on("console", lambda m: SPOKEN.add(m.text[6:]) if m.text.startswith("SPOKE ") else None)
    # A young child can't read a browser dialog: any confirm()/alert() a test reaches is a failure.
    pg.on("dialog", lambda d: (errors.append(f"native {d.type} dialog: {d.message}"), asyncio.ensure_future(d.dismiss())))
    pg.on("console", lambda m: errors.append(m.text) if m.type == "error" and "fonts.g" not in m.text and "ERR_" not in m.text and not m.text.startswith("Failed to load resource") else None)
    # Offline first: across every game below, the tablet build may only touch its own files and the Spell Car server
    # (here: the fake one on this machine). One request to anywhere else is a failure, whatever the game does with it.
    if mode == "android":
        pg.on("request", lambda r: errors.append(f"left the tablet: {r.url[:120]}") if not r.url.startswith(LOCAL_ONLY) else None)
    await pg.goto(WEB if mode == "web" else AND); await pg.wait_for_timeout(700)
    fails = 0
    for fn in results:
        if ONLY and fn.__name__ not in ONLY: continue
        name = f"{mode}:{fn.__name__}"
        try:
            await fn(pg, mode)
            if errors: raise AssertionError("console errors: " + " | ".join(errors[:3]))
            print(f"  ok   {name}")
        except Exception as e:
            fails += 1; print(f"  FAIL {name}: {e}")
            await pg.screenshot(path=os.path.join(SHOTS, name.replace(":", "_") + ".png"), full_page=True)
            if not isinstance(e, AssertionError): traceback.print_exc()
            errors.clear()
            try: await pg.evaluate("document.querySelectorAll('.celebrate,.pmodal,.paint').forEach(x => x.classList.add('hidden')); go('home', true)")
            except Exception: pass
    await ctx.close(); return fails

async def main():
    global STACK
    STACK = Stack()
    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--disable-audio-output"])  # play recordings on a clock, not on this machine's sound card
        modes = [m for m in os.environ.get("SMOKE_MODES", "web,android").split(",") if m]  # e.g. SMOKE_MODES=android
        fails = 0
        for m in modes: fails += await run_mode(b, m)
        await b.close()
    STACK.close()
    if SPOKEN_LOG: json.dump(sorted(SPOKEN), open(SPOKEN_LOG, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print("\n" + ("All smoke tests passed." if not fails else f"{fails} smoke test(s) failed. Screenshots in build/test-shots/"))
    sys.exit(1 if fails else 0)

asyncio.run(main())
