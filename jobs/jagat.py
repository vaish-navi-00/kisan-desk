#!/usr/bin/env python3
"""Headlines from Krishak Jagat's public category pages (no article text), written as a small refresh-style file.
Polite: identifies itself, 2 seconds between requests, first page of each category only, obeys robots.txt for the paths it reads.
Keeps items that name Madhya Pradesh (site tag or place words) and every 'Government Schemes' item.
Usage: python3 jobs/jagat.py --out out/jagat.json"""
import argparse, datetime as dt, hashlib, html, json, re, sys, time, os, urllib.robotparser
import requests
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
BASE = "https://www.krishakjagat.org"
CATS = [("news", "state"), ("government-schemes", "scheme"), ("crop-cultivation", "other"), ("national-news", "other"), ("farming-solution", "other"), ("animal-husbandry", "other")]
UA = "KisanDeskBot/1.0 (agri content research; headlines only)"
from refresh import is_mp, tag_of  # whole-word place and topic matching, shared with the news feed

def parse(page_html, cat):
    out = []
    for m in re.finditer(r"<article\b.*?</article>", page_html, re.S):
        a = m.group(0)
        pid = re.search(r'id="post-(\d+)"', a); link = re.search(r'<h2 class="cm-entry-title">\s*<a href="([^"]+)"[^>]*>\s*(.*?)\s*</a>', a, re.S)
        dtm = re.search(r'<time[^>]*datetime="(\d{4}-\d{2}-\d{2})', a); cls = re.search(r'<article[^>]*class="([^"]*)"', a)
        if not (pid and link and dtm):
            continue
        title = html.unescape(re.sub(r"<[^>]+>", "", link.group(2))).strip()
        tags = (cls.group(1) if cls else "")
        mp = "tag-madhya-pradesh" in tags or is_mp(title)
        out.append(dict(pid=pid.group(1), url=link.group(1), title=" ".join(title.split()), date=dtm.group(1), mp=mp, cat=cat))
    return out

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); a = ap.parse_args()
    rp = urllib.robotparser.RobotFileParser(BASE + "/robots.txt")
    try: rp.set_url(BASE + "/robots.txt"); rp.read()
    except Exception as e:   # can't check the rules: stop, rather than report "robots.txt disallows" and an empty list
        print("robots.txt could not be read (%s); Krishak Jagat skipped" % type(e).__name__); sys.exit(2)
    items, today = [], dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).date().isoformat()  # India date, like refresh.py
    for slug, default_tag in CATS:
        url = f"{BASE}/category/{slug}/"
        if not rp.can_fetch(UA, url):
            print("robots.txt disallows", url); continue
        try:
            r = requests.get(url, headers={"User-Agent": UA}, timeout=25)
            if r.status_code != 200: print("skip", slug, r.status_code); continue
            got = parse(r.text, slug); print(slug, len(got), "articles"); items += got
        except requests.RequestException as e:
            print("skip", slug, type(e).__name__)
        time.sleep(2)
    news, seen = [], set()
    for it in items:
        if it["pid"] in seen or not (it["mp"] or it["cat"] == "government-schemes"):
            continue
        seen.add(it["pid"]); tag = tag_of(it["title"])
        news.append({"id": "kj-" + it["pid"], "title": it["title"], "source": "Krishak Jagat", "date": it["date"], "tag": tag, "url": it["url"], "added": today})
    news.sort(key=lambda n: n["date"], reverse=True)
    json.dump({"date": today, "news": news[:80], "queries": []}, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("kept", len(news[:80]), "headlines")

if __name__ == "__main__":
    main()
