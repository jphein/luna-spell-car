#!/usr/bin/env python3
"""One line on whether the Spell Car server's providers work, from its /health. Exit 0 ok, 1 warn, 2 fail.

    python3 tools/provider_check.py --url https://spellcar.<subdomain>.workers.dev

The app token is read from worker/.secrets (or --secrets) and is only ever sent as the request header."""
import argparse, json, os, sys, urllib.error, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAMES = (("story", "stories"), ("image", "pictures"), ("remix", "paintbrush"), ("tts", "voices"), ("video", "magic movies"))
CODES = {"ok": 0, "warn": 1, "fail": 2}

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a): return None   # never carry the token to another address

def token_from(path):
    with open(path, encoding="utf-8") as f:
        for line in f:
            k, sep, v = line.strip().partition("=")
            if sep and k.strip() == "SPELLCAR_TOKEN": return v.strip().strip('"').strip("'")
    return ""

def check(url, secrets):
    try: token = token_from(secrets)
    except OSError: return "fail", "cannot read the secrets file"
    if not token: return "fail", "no SPELLCAR_TOKEN in the secrets file"
    if not url.startswith(("http://", "https://")): return "fail", "the url must start with http:// or https://"
    req = urllib.request.Request(url.rstrip("/") + "/health", headers={"Authorization": "Bearer " + token, "User-Agent": "spellcar-check/1"})
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=30) as r: health = json.load(r)
    except urllib.error.HTTPError as e: return "fail", "the server refused the token" if e.code == 401 else f"the server answered {e.code}"
    except Exception: return "fail", "cannot reach the server"
    if not isinstance(health, dict) or "down" not in health: return "warn", "this server is too old to report provider health"
    up = [n for k, n in NAMES if health.get(k)]
    down = [f"{n} ({health['down'][k]})" for k, n in NAMES if k in health["down"]]
    # off with no probe failure: its key is missing on the server (a lost secret reads the same), so it is never "ok"
    # remix is also off when the image model can't repaint (a server-side flag): not a missing key while pictures work
    unset = [n for k, n in NAMES if not health.get(k) and k not in health["down"] and not (k == "remix" and health.get("image"))]
    status = "fail" if down and not up else "warn" if down or unset or not up else "ok"
    return status, f"{', '.join(up) or 'nothing up'}, down: {', '.join(down) or 'none'}" + (f", not configured: {', '.join(unset)}" if unset else "")

def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--url", required=True, help="the Spell Car server's address")
    ap.add_argument("--secrets", default=os.path.join(ROOT, "worker", ".secrets"), help="file holding SPELLCAR_TOKEN=")
    a = ap.parse_args()
    status, detail = check(a.url, a.secrets)
    print(f"CHECK spellcar-providers {status} · {detail} · next hourly, owner luna-spellcar")
    return CODES[status]

if __name__ == "__main__":
    sys.exit(main())
