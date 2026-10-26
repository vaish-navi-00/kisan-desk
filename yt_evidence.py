"""YouTube evidence for each search cluster (measured, not guessed).

For the main search of each cluster, fetch the videos Hindi viewers actually get for it in the last N days and
record views, age, length and channel. Then compare Shorts (60 s or less) with longer videos using views per day.
Needs YOUTUBE_API_KEY in the environment (never printed, never saved). Costs about 100 quota units per cluster
(search.list) plus 1 per 50 videos. Output is attached to each cluster as `evidence`. No verdicts are written:
the page shows the numbers and the sample sizes and says when there is too little to compare.
"""
import datetime as dt, os, re, statistics
import requests

API = "https://www.googleapis.com/youtube/v3"


def _dur(iso):
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


# YouTube Shorts can run up to 3 minutes (since October 2024). The API has no "is a Short" flag, so length is the
# closest measure we have: a vertical video up to 3 minutes. A landscape video under 3 minutes is counted here too.
SHORT_MAX = 180


def _med(xs):
    return round(statistics.median(xs), 1) if xs else None


def summarize(videos, today):
    """videos: [{id,title,channel,views,likes,comments,published(ISO),seconds}] -> evidence dict."""
    rows = []
    for v in videos:
        try:
            age = max(1, (today - dt.datetime.fromisoformat(v["published"].replace("Z", "+00:00")).date()).days)
        except Exception:
            continue
        rows.append({**v, "age": age, "vpd": v["views"] / age, "short": 0 < v["seconds"] <= SHORT_MAX})
    sh = [r for r in rows if r["short"]]
    lo = [r for r in rows if not r["short"]]
    top = sorted(rows, key=lambda r: -r["views"])[:3]
    return {"src": "youtube", "date": today.isoformat(), "n": len(rows),
            "med_views": _med([r["views"] for r in rows]), "med_vpd": _med([r["vpd"] for r in rows]),
            "short": {"n": len(sh), "med_vpd": _med([r["vpd"] for r in sh]), "med_views": _med([r["views"] for r in sh])},
            "long": {"n": len(lo), "med_vpd": _med([r["vpd"] for r in lo]), "med_views": _med([r["views"] for r in lo])},
            "top": [{"title": r["title"][:120], "channel": r["channel"][:60], "views": r["views"],
                     "url": "https://www.youtube.com/watch?v=" + r["id"], "short": r["short"]} for r in top]}


def fetch_videos(session, key, query, days=90, per=50):
    after = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    r = session.get(API + "/search", params={"part": "snippet", "q": query, "type": "video", "maxResults": per, "regionCode": "IN",
                                              "relevanceLanguage": "hi", "publishedAfter": after},
                    headers={"X-Goog-Api-Key": key}, timeout=20)   # the key in a header, never in the URL
    if r.status_code != 200:
        raise RuntimeError(f"search {r.status_code}")
    ids = [i["id"]["videoId"] for i in r.json().get("items", []) if i.get("id", {}).get("videoId")]
    if not ids:
        return []
    r = session.get(API + "/videos", params={"part": "snippet,statistics,contentDetails", "id": ",".join(ids)},
                    headers={"X-Goog-Api-Key": key}, timeout=20)
    if r.status_code != 200:
        raise RuntimeError(f"videos {r.status_code}")
    out = []
    for i in r.json().get("items", []):
        st = i.get("statistics", {})
        out.append({"id": i["id"], "title": i["snippet"].get("title", ""), "channel": i["snippet"].get("channelTitle", ""),
                    "published": i["snippet"].get("publishedAt", ""), "views": int(st.get("viewCount", 0)),
                    "likes": int(st.get("likeCount", 0)), "comments": int(st.get("commentCount", 0)),
                    "seconds": _dur(i.get("contentDetails", {}).get("duration"))})
    return out


def attach(clusters, key=None, max_clusters=25, days=90, session=None, today=None):
    """Adds `evidence` to the top clusters by demand. Returns (done, failed)."""
    key = key or os.environ.get("YOUTUBE_API_KEY", "")
    if not key:
        raise SystemExit("YOUTUBE_API_KEY is not set in the environment.")
    session = session or requests.Session()
    today = today or dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).date()   # India date, like refresh.py
    flat = [(p, c) for p in clusters for c in p["clusters"] if c["id"] != "general"]
    flat.sort(key=lambda pc: -pc[1]["demand"])
    done = failed = 0
    for p, c in flat[:max_clusters]:
        try:
            c["evidence"] = summarize(fetch_videos(session, key, c["primary"], days), today)
            done += 1
        except Exception as e:  # never print the key or the URL: requests' errors include the full URL, key and all
            failed += 1
            why = str(e) if isinstance(e, RuntimeError) else type(e).__name__   # our own "search 403" messages are safe
            print(f"  youtube: skipped '{c['primary'][:30]}' ({why.replace(key, '***') if key else why})")
    return done, failed
