#!/usr/bin/env python3
"""Builds server/static/index.html from dist/page.html (the page) + shim.js (database and sign-in over HTTP)."""
import os, shutil
here = os.path.dirname(os.path.abspath(__file__))
page = open(os.path.join(here, "..", "dist", "page.html"), encoding="utf-8").read()
page = page.replace("Run <code>refresh.py</code> on your computer, then drop the JSON file here. It updates news, searches and (if you used <code>--ig</code>) our Instagram numbers.",
                    "Team members can press Refresh now to collect fresh news, searches and YouTube numbers (takes a few minutes). It also runs by itself every morning at 9:00 India time.")
ROW = '<div class="row"><input type="file" id="imp-file" accept=".json,application/json" aria-label="Refresh file"><button class="btn primary" id="btn-imp" type="button" disabled>Import</button><span class="note" id="imp-status" role="status"></span></div>'
assert ROW in page, "import row not found"
page = page.replace(ROW, '<div class="row"><button class="btn primary" id="btn-refresh" type="button">Refresh now</button><span class="note" id="refresh-status" role="status"></span></div><div hidden>' + ROW + '</div>')
SWAPS = [
 ("from measured YouTube views when you run <code>refresh.py --yt</code>, and from posts you log", "from measured YouTube views collected by Refresh now, and from posts you log"),
 ("Collected with <code>refresh.py --serp</code>.", "Collected when Refresh now runs: Google India, Hindi, mobile, about 20 questions (needs an Apify token on the server)."),
 ("(or import a refresh made with --ig)", "(Refresh now also adds them when an Instagram token is set on the server)"),
 ("Run refresh.py with --ig and import the file under Research, News & schemes. Posts you log", "Instagram numbers appear once an Instagram token is set on the server. Posts you log"),
 ("Run refresh.py with --ig and import the file.", "Needs the Instagram token set on the server."),
 ("Run refresh.py --yt (needs a YouTube API key) and import the file.", "Refresh now adds this once a YouTube API key is set on the server."),
 ("Import a krishakdoot_*.json file under Research, News & schemes.", "Ask Claude Code to read the newest Krishak Doot issue; it appears after the next deploy."),
 ("Import a refresh file under Research, News & schemes.", "Refresh now fills this in."),
 ("Import a refresh file first.", "Refresh now fills this in."),
 ("Import a refresh file.", "Refresh now fills this in."),
]
for a, b in SWAPS:
    if "'" in b:   # these texts land inside JavaScript strings: a bare apostrophe breaks the whole page script
        raise SystemExit("apostrophe in hosted-text swap: " + b[:60])
    if a not in page:
        raise SystemExit("hosted-text swap not found: " + a[:60])
    page = page.replace(a, b)
import hashlib
# version stamp: a changed shim.js gets a new URL, so a browser never pairs a new page with a cached old shim
SHIM_V = hashlib.sha1(open(os.path.join(here, "shim.js"), "rb").read()).hexdigest()[:10]
html = ('<!doctype html><html lang="hi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta name="robots" content="noindex"><title>Kisan Desk</title><script src="/shim.js?v=' + SHIM_V + '"></script></head><body>' + page + '</body></html>')
out = os.path.join(here, "static"); os.makedirs(out, exist_ok=True)
open(os.path.join(out, "index.html"), "w", encoding="utf-8").write(html)
shutil.copy(os.path.join(here, "shim.js"), os.path.join(out, "shim.js"))
print("built", len(html), "bytes")
