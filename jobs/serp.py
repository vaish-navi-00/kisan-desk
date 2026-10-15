#!/usr/bin/env python3
"""What Google shows (India, Hindi, mobile) for the top searched questions: the first sites and "People also ask".
Uses Apify's Google Search Results Scraper (apify/google-search-scraper), because Google does not allow direct scraping.
Picks the 2 strongest questions per topic (suggested by both Google and YouTube, best autocomplete rank), at most 20.
Costs about $0.0045 per question on Apify's free plan (one results page each); a cap of $0.50 per run is sent with the request.
Needs APIFY_TOKEN in the environment (never printed or saved). Writes a refresh-style file the importer reads (meta/serp).
Usage: python3 jobs/serp.py --queries queries.json --out serp.json"""
import argparse, datetime as dt, json, os, sys, urllib.parse
import requests

ACTOR = "https://api.apify.com/v2/acts/apify~google-search-scraper/run-sync-get-dataset-items"
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
PER_TOPIC, MAX_Q = 2, 20


def pick(query_docs):
    """[(question, topic)] - the strongest questions per topic; the 'discovered' group is not a topic, so it is left out."""
    out = []
    for d in query_docs:
        if d.get("topic") == "discovered":
            continue
        qs = [i for i in d.get("items", []) if i.get("kind") == "question" and len(i.get("src", [])) > 1]
        qs.sort(key=lambda i: (i.get("rank", 9), -i.get("days", 0)))
        out += [(i["q"], d["topic"]) for i in qs[:PER_TOPIC]]
    return out[:MAX_Q]


def domain(u):
    host = urllib.parse.urlparse(u or "").netloc.lower()
    return host[4:] if host.startswith("www.") else host


def shape(items, topic_of):
    """Apify dataset items -> the meta/serp document the page shows."""
    out = []
    for it in items:
        if it.get("#error"):
            continue
        q = (it.get("searchQuery") or {}).get("term", "")
        org = [o for o in it.get("organicResults") or [] if o.get("url")]
        out.append({"q": q, "topic": topic_of.get(q, ""),
                    "organic": [{"title": o.get("title", ""), "url": o["url"], "domain": domain(o["url"])} for o in org[:5]],
                    "paa": [p["question"] for p in it.get("peopleAlsoAsk") or [] if p.get("question")][:6],
                    "related": [r.get("title", "") for r in it.get("relatedQueries") or [] if r.get("title")][:6],
                    "videos": sum(1 for o in org if domain(o["url"]) in ("youtube.com", "m.youtube.com"))})
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--queries", required=True); ap.add_argument("--out", required=True); a = ap.parse_args()
    token = os.environ.get("APIFY_TOKEN", "")
    if not token:
        sys.exit("APIFY_TOKEN is not set; skipping Google results")
    chosen = pick(json.load(open(a.queries, encoding="utf-8")))
    if not chosen:
        sys.exit("no searched questions to look up yet")
    body = {"queries": "\n".join(q for q, _ in chosen), "maxPagesPerQuery": 1, "countryCode": "in", "languageCode": "hi",
            "mobileResults": True, "saveHtmlToKeyValueStore": False}
    r = requests.post(ACTOR, params={"timeout": 280, "maxTotalChargeUsd": 0.5}, json=body, timeout=300,
                      headers={"Authorization": "Bearer " + token})
    if r.status_code not in (200, 201):
        sys.exit("Apify returned HTTP %d" % r.status_code)   # the body can echo request details, so it is not printed
    items = shape(r.json(), dict(chosen))
    today = dt.datetime.now(IST).date().isoformat()
    json.dump({"date": today, "news": [], "queries": [], "serp": {"date": today, "gl": "in", "hl": "hi", "device": "mobile", "items": items}},
              open(a.out, "w", encoding="utf-8"), ensure_ascii=False)
    print("google results:", len(items), "of", len(chosen), "questions")


if __name__ == "__main__":
    main()
