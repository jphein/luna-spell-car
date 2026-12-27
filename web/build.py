#!/usr/bin/env python3
"""Build Luna's Spell Car.
  dist/web/index.html          single-file page (Google Fonts + CDN jsPDF) for claude.ai or any web host
  android/assets/index.html    offline Android build (bundled font, local jsPDF, native TTS shim)
"""
import json, os, re, shutil, zipfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W = os.path.join(ROOT, "web")
OUT = os.environ.get("SPELLCAR_OUT") or ROOT  # tests build into a temp folder
src = open(os.path.join(W, "app.html"), encoding="utf-8").read()
cards = json.load(open(os.path.join(W, "cards.json"), encoding="utf-8"))
pack = json.load(open(os.path.join(W, "pack.json"), encoding="utf-8"))
version = open(os.path.join(ROOT, "VERSION")).read().strip()
src = src.replace("/*__MAGIC__*/", open(os.path.join(W, "magic.js"), encoding="utf-8").read())
src = src.replace("__CARDS__", json.dumps(cards)).replace("__PACK__", json.dumps(pack)).replace("__VERSION__", version)

web = src.replace("<!--SHIM-->", "")
os.makedirs(os.path.join(OUT, "dist", "web"), exist_ok=True)
open(os.path.join(OUT, "dist", "web", "index.html"), "w", encoding="utf-8").write(web)

fonts = """<style>@font-face{font-family:"Fredoka";src:url("fonts/Fredoka-Variable.ttf") format("truetype");font-weight:300 700;font-display:block}</style>"""
android = re.sub(r"<!--FONTS-->.*?<!--/FONTS-->", fonts, src, flags=re.S)
shim = open(os.path.join(W, "tts-shim.js"), encoding="utf-8").read()
VOICE = os.path.join(W, "voice")  # recorded lines, see tools/build_voice_pack.py
vpack = open(os.path.join(VOICE, "index.json"), encoding="utf-8").read() if os.path.exists(os.path.join(VOICE, "index.json")) else "{}"
PICS = os.path.join(W, "pack")  # offline picture pack (pictures.json + webp), copied to android/assets/pack below
pics = json.load(open(os.path.join(PICS, "pictures.json"), encoding="utf-8")) if os.path.exists(os.path.join(PICS, "pictures.json")) else []
android = android.replace("<!--SHIM-->", "<script>window.__PICTURE_PACK__ = " + json.dumps(pics).replace("<", "\\u003c") + ";</script>\n<!--SHIM-->")
android = android.replace("<!--SHIM-->", "<script>window.__VOICE_PACK__ = " + json.dumps(json.loads(vpack), ensure_ascii=False, separators=(",", ":"))
                          + ";</script>\n<script>\n" + shim + "\n</script>")
# Optional: preconnect the tablet build to a Spell Car server (address + narrow app token only; never Azure/Google keys).
pre_url, pre_tok = os.environ.get("SPELLCAR_URL", "").strip(), os.environ.get("SPELLCAR_APP_TOKEN", "").strip()
if pre_url and pre_tok:
    android = android.replace("<script>\nconst CARDS", "<script>window.__SPELLCAR_DEFAULT = " + json.dumps({"url": pre_url, "token": pre_tok}) + ";</script>\n<script>\nconst CARDS", 1)
    print("android build preconnected to", pre_url)
# The family's own movies, only on request: SPELLCAR_APK_SHORTS=<folder with index.json and <id>.mp4/.jpg>, like the server's SHORTS_DIR.
# They are private and this repo's builds are public: CI never sets it, and an APK built with it must not be published.
shorts, SH = [], os.environ.get("SPELLCAR_APK_SHORTS", "").strip()
if SH:
    for it in json.load(open(os.path.join(SH, "index.json"), encoding="utf-8")):
        i = str(it.get("id", ""))
        if re.fullmatch(r"[a-z0-9-]{1,32}", i) and os.path.isfile(os.path.join(SH, i + ".mp4")):
            shorts.append({"id": i, "title": str(it.get("title", ""))[:40], "poster": os.path.isfile(os.path.join(SH, i + ".jpg"))})
    if not shorts: raise SystemExit(f"SPELLCAR_APK_SHORTS: no movies listed in {SH}/index.json")
    android = android.replace("<script>\nconst CARDS", "<script>window.__BUNDLED_SHORTS = " + json.dumps(shorts).replace("<", "\\u003c") + ";</script>\n<script>\nconst CARDS", 1)
A = os.path.join(OUT, "android", "assets")
shutil.rmtree(A, ignore_errors=True)
os.makedirs(os.path.join(A, "fonts")); os.makedirs(os.path.join(A, "vendor"))
open(os.path.join(A, "index.html"), "w", encoding="utf-8").write(android)
shutil.copy(os.path.join(W, "fonts", "Fredoka-Variable.ttf"), os.path.join(A, "fonts"))
shutil.copy(os.path.join(W, "fonts", "OFL.txt"), os.path.join(A, "fonts"))  # the font license travels with the font
shutil.copy(os.path.join(W, "vendor", "jspdf.umd.min.js"), os.path.join(A, "vendor"))
if os.path.isdir(VOICE):
    for f in sorted(os.listdir(VOICE)):
        if f.endswith(".zip"):
            with zipfile.ZipFile(os.path.join(VOICE, f)) as z: z.extractall(os.path.join(A, "voice"))
if pics:
    os.makedirs(os.path.join(A, "pack"))
    for p in pics: shutil.copy(os.path.join(PICS, os.path.basename(p["file"])), os.path.join(A, "pack"))
if shorts:
    os.makedirs(os.path.join(A, "shorts"))
    for s in shorts:
        for ext in ["mp4"] + ["jpg"] * s["poster"]: shutil.copy(os.path.join(SH, f"{s['id']}.{ext}"), os.path.join(A, "shorts"))
    print(f"PRIVATE build: {len(shorts)} family movie(s) inside. Don't publish this APK.")
print(f"built v{version}: dist/web/index.html and android/assets/")
