#!/usr/bin/env python3
"""Fast static checks that catch the bugs this project has actually hit."""
import json, os, re, sys
from collections import Counter
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
app = open(os.path.join(ROOT, "web", "app.html"), encoding="utf-8").read()
magic = open(os.path.join(ROOT, "web", "magic.js"), encoding="utf-8").read()  # built into the same script, so checked as one
src = app.replace("/*__MAGIC__*/", magic)
fails = []
def check(ok, msg):
    print(("  ok   " if ok else "  FAIL ") + msg); ok or fails.append(msg)

ver = open(os.path.join(ROOT, "VERSION")).read().strip()
check(re.fullmatch(r"\d+\.\d+\.\d+", ver) is not None, f"VERSION is semver ({ver})")
cards = json.load(open(os.path.join(ROOT, "web", "cards.json"), encoding="utf-8"))
need = {"name", "full", "say", "g", "u", "r", "p", "t", "artist", "img"}
check(all(need <= set(c) for c in cards), f"cards.json: {len(cards)} cards have all fields")
check(all(c["img"].startswith("data:image/jpeg;base64,") for c in cards), "cards.json: art is embedded")

pack = json.load(open(os.path.join(ROOT, "web", "pack.json"), encoding="utf-8"))
_places = set(re.findall(r'\{ id: "(\w+)"', src[src.index("const PLACES"):src.index("];", src.index("const PLACES"))]))
_slots = {k for f in pack["fills"].values() for k in f} | {"A", "B", "u", "r", "sum"}
_used = {k for s in pack["stories"] for k in re.findall(r"\{(\w+)!?\}", s["title"] + s["body"])}
check(set(pack["fills"]) == _places and len({frozenset(f) for f in pack["fills"].values()}) == 1 and _used <= _slots,
      f"pack.json: {len(pack['stories'])} stories work in all {len(_places)} places")

# An older tablet draws an emoji newer than its Android as an empty box, and a child who can't read has only the picture.
# Android 11 stops at Emoji 13.1, so nothing from Unicode 14, 15 or 16 (🫶, 🫧, 🫥 were in the app).
_new = "[\U0001F6DC-\U0001F6DF\U0001F7F0\U0001F979\U0001F9CC\U0001FA75-\U0001FA77\U0001FA7B\U0001FA7C\U0001FA87-\U0001FA8F\U0001FAA9-\U0001FAAF" \
       "\U0001FAB7-\U0001FABF\U0001FAC3-\U0001FACF\U0001FAD7-\U0001FADF\U0001FAE0-\U0001FAE9\U0001FAF0-\U0001FAF8]"
_boxes = re.findall(_new, src + json.dumps([cards, pack], ensure_ascii=False))
check(not _boxes, "every emoji exists on Android 11" + (f": {_boxes}" if _boxes else ""))

script = src[src.index("<script>\nconst CARDS"):]
names = re.findall(r"^(?:const|let|var|function|class)\s+([A-Za-z_$][\w$]*)", script, re.M)
dupes = [n for n, k in Counter(names).items() if k > 1]
check(not dupes, "no duplicate top-level names" + (f": {dupes}" if dupes else ""))
refs = set(re.findall(r'\$\("([\w-]+)"\)', src)) | set(re.findall(r'getElementById\("([\w-]+)"\)', src))
ids = re.findall(r'\bid="([\w-]+)"', src) + re.findall(r'\.id = "([\w-]+)"', src)
markup_ids = re.findall(r'\bid="([\w-]+)"', src[:src.index("<script>")])
check(not (refs - set(ids)), "every $(\"id\") exists in the HTML" + (f": missing {sorted(refs - set(ids))}" if refs - set(ids) else ""))
dup_ids = [i for i, k in Counter(markup_ids).items() if k > 1]
check(not dup_ids, "element ids are unique" + (f": {dup_ids}" if dup_ids else ""))
gos = set(re.findall(r'data-go="(\w+)"', src)); screens = set(re.findall(r"(\w+):\s*\"[^\"]*\"", src[src.index("const screens"):src.index("};", src.index("const screens"))]))
check(gos <= screens, "every home tile has a screen" + (f": {sorted(gos - screens)}" if gos - screens else ""))
check(all(f'<section id="{g}"' in src for g in gos), "every screen has a <section>")
stored = set(re.findall(r'store\("(luna_\w+)"', script)); loaded = set(re.findall(r'load\("(luna_\w+)"', script))
check(stored <= loaded, "every saved key is loaded back" + (f": {sorted(stored - loaded)}" if stored - loaded else ""))
# CLAUDE.md: new kinds of data go in Backup/Restore. Each saved key is in the backup (and read back on restore), or is
# listed here as per-device/in-the-moment state on purpose. (#36: her best scores had been missed.)
DEVICE_ONLY = {"luna_bubspeed", "luna_clipjobs", "luna_clipsound", "luna_cloud", "luna_cori", "luna_night", "luna_pool", "luna_quiet",
               "luna_rate", "luna_voice2", "luna_voicename"}
_bk = re.search(r'\$\("bkSave"\)\.onclick[\s\S]*?JSON\.stringify\(\{(.*?)\}\)', script).group(1)
_fields = set(re.findall(r"(?:^|,)\s*(\w+)", _bk))
_restore = script[script.index('$("bkFile").onchange'):]
_camel = lambda k: re.sub(r"_(\w)", lambda m: m.group(1).upper(), k[5:])
_missing = sorted(k for k in stored - DEVICE_ONLY if _camel(k) not in _fields or not re.search(r'd\.%s\b|"%s"' % ((_camel(k),) * 2), _restore))
check(not _missing, "every saved key is in Backup and Restore, or listed as device-only" + (f": {_missing}" if _missing else ""))
css = re.sub(r"/\*.*?\*/", "", src[src.index("<style>"):src.index("</style>")], flags=re.S)  # comments aren't selectors ("CLAUDE.md", "4.5:1")
standalone = set(re.findall(r"(?:^|[},])\s*\.([\w-]+)\s*(?=[{:,])", css, re.M))
nested = re.findall(r"\.([\w-]+)[^{},]*?\s\.([\w-]+)\b[^{]*\{", css)
ALLOWED = {("grownup", "summary"), ("pbar", "i")}
clash = sorted({f".{par} .{child}" for par, child in nested if child in standalone and child != par
                and not re.search(r"\.%s\.%s|\.%s\b" % (par, child, child + "-"), css) and (par, child) not in ALLOWED})
NESTED_OK = {".wordbox .pick",".celebrate .box", ".pmodal .box", ".mana-btn .count", ".mini .cost", ".petcard .bar", ".petcard .cost", ".shopitem .emo",
             ".shop-head .big", ".bk .nm", ".stage h2", ".mcard .f", ".mcard .b", ".game-btn .ico", ".hole .popwho", ".celebrate .bigemo",
             # deliberate size/spacing tweaks of the same component inside a container (and a theme's own look for a component):
             ".wordbox .pick", ".theme-plane .game-btn", ".pmodal .petcard", ".pmodal .rowbtns", ".slot .sym", ".voiceset .rowbtns", ".yesno .ans"}
clash = [x for x in clash if x not in NESTED_OK]
# compound selectors like .tile.next pick up every rule of a standalone .next (e.g. white text on a white tile)
compound = re.findall(r"\.([\w-]+)\.([\w-]+)", css)
COMPOUND_OK = {("mana-btn", "blue"), ("mana-btn", "red"), ("mana-btn", "purple")}
cclash = sorted({f".{a_}.{b_}" for a_, b_ in compound if b_ in standalone and (a_, b_) not in COMPOUND_OK})
check(not cclash, "no state class reuses a standalone component name (e.g. .tile.next)" + (f": {cclash}" if cclash else ""))
check(not clash, "no CSS class is styled both on its own and as a nested class (style clashes)" + (f": {clash}" if clash else ""))
native = [l.strip()[:60] for l in script.splitlines() if re.search(r"\b(confirm|alert|prompt)\(", l) and "grown-ups only" not in l]
check(not native, "no browser dialogs in Luna's games (use ask())" + (f": {native}" if native else ""))
check("background:var(--violet);color:#fff" not in css, "filled buttons use --btn (readable with white text in every theme), not --violet")
check(src.count("__CARDS__") == 1 and src.count("__PACK__") == 1 and "__VERSION__" in src, "build placeholders present")
# Released CHANGELOG sections never change: `merge=union` once slid a lane's Unreleased line into 1.8.0 during a rebase.
import subprocess
def _git(*a): return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, check=True).stdout
def _released(t): i = t.find("\n## ", t.find("## Unreleased") + 1); return t[i:] if i >= 0 else ""
try: _tag = _git("describe", "--tags", "--abbrev=0").strip(); _old = _released(_git("show", f"{_tag}:CHANGELOG.md"))
except Exception: _tag = None  # shallow CI checkout has no tags
if _tag:
    _cur = _released(open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8").read())
    check(_cur.endswith(_old), f"released CHANGELOG sections unchanged since {_tag} (new notes go under ## Unreleased)")
_smoke = open(os.path.join(ROOT, "tests", "smoke.py"), encoding="utf-8").read()
_undecorated = re.findall(r"(?<!@test\n)^async def (\w+)\(pg, mode\)", _smoke, re.M)  # a lost @test silently stops a test
check(not _undecorated, "every smoke test has @test" + (f": {_undecorated}" if _undecorated else ""))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import build_voice_pack, zipfile  # noqa: E402
vdir = os.path.join(ROOT, "web", "voice")
vpack = json.load(open(os.path.join(vdir, "index.json"), encoding="utf-8"))
check(vpack["voice"] == "en_GB-cori-high", f"voice pack is one voice ({vpack['voice']})")
clips, on_disk = set(vpack["clips"].values()), {n for f in build_voice_pack.archives() for n in zipfile.ZipFile(os.path.join(vdir, f)).namelist()}
check(clips == on_disk, f"voice pack: {len(clips)} recordings match the index" + (f": {len(clips - on_disk)} missing, {len(on_disk - clips)} unused" if clips != on_disk else ""))
stale = sorted(s for s, f in vpack["clips"].items() if f != build_voice_pack.filename(s))
check(not stale, "voice pack: every recording was made with the current voice and reading rules" + (f": {len(stale)} stale, e.g. {stale[:3]}" if stale else ""))
check(app.count("/*__MAGIC__*/") == 1 and "</script" not in magic, "magic.js is built in")
check(len(app) < 400_000, f"app.html source size {len(app)//1024} KB")
check(len(magic) < 60_000, f"magic.js source size {len(magic)//1024} KB")
print("\n" + ("All checks passed." if not fails else f"{len(fails)} check(s) failed.")); sys.exit(1 if fails else 0)
