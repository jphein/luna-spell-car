#!/usr/bin/env python3
"""List every sentence Luna's Spell Car speaks, so tools/build_voice_pack.py can record them.

    python3 tools/voice_lines.py            one sentence per line, with a summary on stderr
    python3 tools/voice_lines.py --json     the same as a JSON array

Two sources, both read from the app itself:
  * plain strings passed to say(), `spoken:` and friends, found in web/app.html and web/magic.js;
  * lines with a value in them ("You have 5 mana."), built by tools/voice_lines.js inside the running app from its own
    tables (cards, lessons, shop, treasures ...). Needs `python web/build.py` first, and Playwright.

The pack stores sentences, not whole lines: "Hooray! You used all 5 mana." is two recordings. web/tts-shim.js splits
the same way, plays a line only when every sentence of it is recorded, and otherwise gives the whole line to the
tablet's own voice. sentences() here and split() in the shim must stay the same rule.
"""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = "file://" + os.path.join(ROOT, "android", "assets", "index.html")


def sentences(text):
    """Split after . ! or ? when white space follows; white space runs count as one space."""
    t = re.sub(r"\s+", " ", text).strip()
    return [s for s in re.sub(r"([.!?]) ", "\\1\n", t).split("\n") if re.search(r"\w", s)]


def pieces(sentence):
    """A list that isn't recorded whole is played piece by piece: "cloud," "star," "moon." (parts() in the shim)."""
    return sentence.replace(", ", ",\n").split("\n")


def _string_end(s, i):
    """Index just past the string that opens at s[i]; a template's ${...} may hold strings of its own."""
    q, j = s[i], i + 1
    while j < len(s):
        if s[j] == "\\":
            j += 2
        elif q == "`" and s.startswith("${", j):
            depth, j = 1, j + 2
            while j < len(s) and depth:
                if s[j] in "\"'`":
                    j = _string_end(s, j)
                    continue
                depth += {"{": 1, "}": -1}.get(s[j], 0)
                j += 1
        elif s[j] == q:
            return j + 1
        else:
            j += 1
    return j


def _literals(s, i):
    """Every string in the expression that starts at s[i], up to its closing bracket or a top-level comma or semicolon."""
    out, depth = [], 0
    while i < len(s):
        ch = s[i]
        if ch in "\"'`":
            j = _string_end(s, i)
            out.append(s[i:j])
            i = j
            continue
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            if depth == 0:
                break
            depth -= 1
        elif ch in ",;" and depth == 0:
            break
        i += 1
    return out


def literal_lines(app):
    lines = set()
    for m in re.finditer(r"(?<![\w.$])(?:say\(|spoken: |const msg = )", app):
        for lit in _literals(app, m.end()):
            if lit[0] == "`" and "${" in lit:
                continue  # voice_lines.js builds these
            text = re.sub(r"\\(.)", r"\1", lit[1:-1])
            # speech starts with a capital and ends a sentence; "studio" or "askQ" in the same expression is code
            if re.match(r"[A-Z]", text) and re.search(r"[.!?]\s*$", text):
                lines.add(text)
    return lines


def source_lines():
    return literal_lines("\n".join(open(os.path.join(ROOT, "web", f), encoding="utf-8").read() for f in ("app.html", "magic.js")))


def app_lines():
    """Lines built from the app's tables, by running voice_lines.js in a fresh copy of the app."""
    js = open(os.path.join(ROOT, "tools", "voice_lines.js"), encoding="utf-8").read()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.goto(PAGE)
        pg.wait_for_timeout(500)
        out = pg.evaluate(js)
        b.close()
    return out


def all_sentences(lines):
    return sorted({s for line in lines for s in sentences(line)})


def enumerate_sentences():
    return all_sentences(source_lines() | set(app_lines()))


if __name__ == "__main__":
    out = enumerate_sentences()
    if "--json" in sys.argv:
        json.dump(out, sys.stdout, ensure_ascii=False, indent=0)
    else:
        print("\n".join(out))
        print(f"{len(out)} sentences, {sum(map(len, out))} characters", file=sys.stderr)
