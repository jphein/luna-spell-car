#!/usr/bin/env python3
"""Build tests: the family's private movies go into the tablet build only when asked for, and never by default."""
import json, os, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def build(out, **env):
    e = {k: v for k, v in os.environ.items() if k != "SPELLCAR_APK_SHORTS"}
    return subprocess.run([sys.executable, os.path.join(ROOT, "web", "build.py")], env={**e, "SPELLCAR_OUT": out, **env}, capture_output=True, text=True)
def page(out): return open(os.path.join(out, "android", "assets", "index.html"), encoding="utf-8").read()
fails = 0
def ok(c, m):
    global fails; print(("  ok   " if c else "  FAIL ") + m); fails += not c
with tempfile.TemporaryDirectory() as t:
    src, a, b, c = (os.path.join(t, n) for n in ("shorts", "a", "b", "c")); os.mkdir(src)
    json.dump([{"id": "film", "title": "Rootha's </script> movie"}, {"id": "../bad", "title": "x"}, {"id": "gone", "title": "x"}], open(os.path.join(src, "index.json"), "w"))
    for n in ("film.mp4", "film.jpg", "secret.txt"): open(os.path.join(src, n), "wb").write(b"x")
    r = build(a); ok(r.returncode == 0, "plain build works " + r.stderr[-300:])
    if not r.returncode:
        ok("__BUNDLED_SHORTS = [" not in page(a) and not os.path.exists(os.path.join(a, "android/assets/shorts")), "a plain build carries no family movies")
        pics = json.load(open(os.path.join(ROOT, "web", "pack", "pictures.json"), encoding="utf-8"))
        ok(all(os.path.isfile(os.path.join(a, "android/assets/pack", p["file"])) for p in pics) and len(pics) > 100,
           f"the picture pack is in the tablet build ({len(pics)} pictures)")
        ok("window.__PICTURE_PACK__ = [" in page(a) and "__PICTURE_PACK__" not in open(os.path.join(a, "dist/web/index.html"), encoding="utf-8").read(),
           "the tablet page lists the pack; the web build does not")
    r = build(b, SPELLCAR_APK_SHORTS=src); ok(r.returncode == 0, "family build works " + r.stderr[-300:])
    if not r.returncode:
        d = os.path.join(b, "android/assets/shorts")
        ok(sorted(os.listdir(d)) == ["film.jpg", "film.mp4"] if os.path.isdir(d) else False, "only the listed movies and posters are copied")
        ok("__BUNDLED_SHORTS = [" in page(b) and "Rootha's </script>" not in page(b), "listed in the page, safely escaped")
        ok("__BUNDLED_SHORTS = [" not in open(os.path.join(b, "dist/web/index.html"), encoding="utf-8").read(), "never in the web build")
        ok("PRIVATE" in r.stdout, "says the build is private")
    ok(build(c, SPELLCAR_APK_SHORTS=os.path.join(t, "nope")).returncode != 0, "a wrong folder stops the build instead of shipping without movies")
print("\n" + ("All build tests passed." if not fails else f"{fails} build test(s) failed.")); sys.exit(1 if fails else 0)
