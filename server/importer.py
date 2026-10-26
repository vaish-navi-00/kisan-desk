"""Turns a refresh_*.json (or a krishakdoot_*.json / jagat headline file) into stored documents.
Mirrors the checks the page's own importer does, so the server can import without anyone opening the page."""
import os, re, sys, unicodedata, datetime as dt
import store
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from newstags import tag_of, news_key
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))

def _title_key(t):
    return " ".join(unicodedata.normalize("NFC", str(t or "")).split())


def S(v, n):
    return v[:n] if isinstance(v, str) else ""

def N(v):
    try:
        x = float(v)
        return int(x) if x == int(x) else x
    except Exception:
        return 0

def A(v):
    return [str(x) for x in v] if isinstance(v, list) else []

def url(u):
    return u if isinstance(u, str) and re.match(r"^https?://[^\s]+$", u) else ""

def ev(e):
    if not isinstance(e, dict) or e.get("src") != "youtube":
        return None
    def g(x):
        x = x or {}
        return {"n": N(x.get("n")), "med_vpd": None if x.get("med_vpd") is None else N(x["med_vpd"]), "med_views": None if x.get("med_views") is None else N(x["med_views"])}
    return {"src": "youtube", "date": S(e.get("date"), 10), "n": N(e.get("n")), "med_views": None if e.get("med_views") is None else N(e["med_views"]),
            "med_vpd": None if e.get("med_vpd") is None else N(e["med_vpd"]), "short": g(e.get("short")), "long": g(e.get("long")),
            "top": [{"title": S(t.get("title"), 120), "channel": S(t.get("channel"), 60), "views": N(t.get("views")), "url": url(t.get("url")), "short": bool(t.get("short"))} for t in (e.get("top") or [])[:3] if isinstance(t, dict)]}

def snapshot_of(posts, followers, today, source):
    start = (dt.date.fromisoformat(today) - dt.timedelta(days=29)).isoformat()
    W = [p for p in posts if start <= str(p.get("postedAt", ""))[:10] <= today]
    n = len(W)
    def avg(a): return sum(a) / len(a) if a else None
    likes = avg([N(p.get("likes")) for p in W]); com = avg([N(p.get("comments")) for p in W])
    views = [N(p.get("views")) for p in W if N(p.get("views")) > 0]; reach = [N(p.get("reach")) for p in W if N(p.get("reach")) > 0]
    d = {"date": today, "followers": followers, "posts30": n, "avgLikes": likes, "avgComments": com, "avgViews": avg(views), "viewsN": len(views),
         "avgReach": avg(reach), "reachN": len(reach), "er": ((likes + com) / followers) if n and followers and followers > 0 else None, "source": source}
    return {k: v for k, v in d.items() if v is not None}

def import_data(d):
    """Returns a short summary dict. Raises ValueError on a file that is not ours."""
    if not isinstance(d, dict):
        raise ValueError("not an object")
    if d.get("source") == "krishakdoot" and isinstance(d.get("items"), list):
        d = {"news": [], "queries": [], "press": [d]}
    if not isinstance(d.get("news"), list) or not isinstance(d.get("queries"), list):
        raise ValueError("not a refresh file")
    cnt = {"news": 0, "queries": 0, "clusters": 0, "press": 0, "posts": 0}
    # A headline already stored keeps its id, so changing how refresh.py makes ids never shows a story twice.
    have = {_title_key(x["data"].get("title")): x["id"] for x in store.all_docs("news", None, False, 5000)} if d["news"] else {}
    for n in d["news"][:200]:
        if not isinstance(n, dict) or not n.get("title") or not re.match(r"^[\w-]{1,60}$", str(n.get("id", ""))):
            continue
        store.put("news", have.get(_title_key(S(n["title"], 300)), str(n["id"])), {"title": S(n["title"], 300), "source": S(n.get("source"), 80), "date": S(n.get("date"), 10), "tag": S(n.get("tag"), 20), "url": url(n.get("url")), "added": S(n.get("added"), 10)}); cnt["news"] += 1
    for q in d["queries"][:20]:
        if not isinstance(q, dict) or not re.match(r"^[\w-]{1,40}$", str(q.get("topic", ""))) or not isinstance(q.get("items"), list):
            continue
        doc = {"topic": q["topic"], "seeds": [S(s, 80) for s in A(q.get("seeds"))[:20]], "updated": S(q.get("updated"), 10), "items": q["items"][:220]}
        f = q.get("from")
        if isinstance(f, dict):   # where the discovered searches started from, shown on the Searches tab
            doc["from"] = {k: [S(x, 80) for x in A(f.get(k))[:10]] for k in ("roots", "news", "last_run")}
        store.put("queries", q["topic"], doc); cnt["queries"] += 1
    for pl in (d.get("clusters") if isinstance(d.get("clusters"), list) else [])[:20]:
        if not isinstance(pl, dict) or not re.match(r"^[\w-]{1,40}$", str(pl.get("topic", ""))) or not isinstance(pl.get("clusters"), list):
            continue
        cl = []
        for c in pl["clusters"][:20]:
            if not isinstance(c, dict):
                continue
            cl.append({"id": S(c.get("id"), 40), "label_en": S(c.get("label_en"), 80), "label_hi": S(c.get("label_hi"), 80), "intent": S(c.get("intent"), 30), "funnel": S(c.get("funnel"), 10),
                       "evidence": ev(c.get("evidence")), "primary": S(c.get("primary"), 200), "support": [s[:200] for s in A(c.get("support"))[:12]],
                       "n": N(c.get("n")), "both": N(c.get("both")), "demand": N(c.get("demand")), "demand100": N(c.get("demand100"))})
        store.put("clusters", pl["topic"], {"topic": pl["topic"], "label_en": S(pl.get("label_en"), 80), "label_hi": S(pl.get("label_hi"), 80), "updated": S(pl.get("updated"), 10), "kept": N(pl.get("kept")), "dropped": N(pl.get("dropped")), "clusters": cl}); cnt["clusters"] += 1
    if "news" in d and store.get("meta", "trends") is not None:
        store.delete("meta", "trends")   # the Google Trends feed was removed (its "MP" list was all-India); old files' trends are ignored
    sp = d.get("serp")
    if isinstance(sp, dict) and isinstance(sp.get("items"), list):
        store.put("meta", "serp", {"date": S(sp.get("date"), 10), "gl": S(sp.get("gl"), 4), "hl": S(sp.get("hl"), 4), "device": S(sp.get("device"), 12), "items": [
            {"q": S(i.get("q"), 160), "topic": S(i.get("topic"), 40), "organic": [{"title": S(o.get("title"), 200), "url": url(o.get("url")), "domain": S(o.get("domain"), 80)} for o in (i.get("organic") or [])[:5] if isinstance(o, dict)],
             "paa": [S(x, 200) for x in (i.get("paa") or [])[:6] if x], "related": [S(x, 120) for x in (i.get("related") or [])[:6] if x], "videos": N(i.get("videos"))}
            for i in sp["items"][:60] if isinstance(i, dict) and isinstance(i.get("q"), str)]})
    for pi in (d.get("press") if isinstance(d.get("press"), list) else [])[:10]:
        if not isinstance(pi, dict) or not re.match(r"^\d{4}-\d{2}-\d{2}$", str(pi.get("issue_date", ""))) or not isinstance(pi.get("items"), list):
            continue
        its = []
        for i in pi["items"][:80]:
            if not isinstance(i, dict) or not isinstance(i.get("headline"), str):
                continue
            its.append({"id": S(i.get("id"), 40), "page": N(i.get("page")), "section": S(i.get("section"), 30), "type": i.get("type") if i.get("type") in ("news", "advisory", "editorial", "event", "advertorial", "ad") else "news",
                        "headline": S(i["headline"], 200), "summary": S(i.get("summary"), 400), "topics": [t[:30] for t in A(i.get("topics"))[:8]], "mp": bool(i.get("mp")), "place": S(i.get("place"), 40),
                        "confidence": i.get("confidence") if i.get("confidence") in ("high", "medium", "low") else "medium"})
        store.put("press", pi["issue_date"], {"source": "krishakdoot", "issue_date": pi["issue_date"], "period": S(pi.get("period"), 40), "pages": N(pi.get("pages")), "pdf": url(pi.get("pdf")), "page_url": url(pi.get("page_url")),
                                              "pdf_sha": S(pi.get("pdf_sha"), 64), "ad_pages": [N(x) for x in (pi.get("ad_pages") or [])[:16]], "sponsored_pages": [N(x) for x in (pi.get("sponsored_pages") or [])[:16]], "note": S(pi.get("note"), 400), "items": its}); cnt["press"] += 1
    own = d.get("own")
    if isinstance(own, dict) and isinstance(own.get("posts"), list):
        valid = []
        for r in own["posts"][:200]:
            if not isinstance(r, dict) or not re.match(r"^ig-\d{5,30}$", str(r.get("id", ""))):
                continue
            body = {k: v for k, v in r.items() if k != "id"}
            body["url"] = url(body.get("url")); body["own"] = True; body["source"] = "api"
            store.put("reels", r["id"], body, merge=True); valid.append(r); cnt["posts"] += 1
        a = own.get("account") if isinstance(own.get("account"), dict) else {}
        fetched = S(a.get("fetched") or d.get("date"), 10)
        store.put("meta", "own", {"fetched": fetched, "account": {"username": S(a.get("username"), 40), "followers": N(a.get("followers")), "mediaCount": N(a.get("mediaCount")), "type": S(a.get("type"), 30), "reach28": a.get("reach28") if isinstance(a.get("reach28"), dict) else None,
                                  "follows28": None if a.get("follows28") is None else N(a.get("follows28")), "cities": a.get("cities")[:10] if isinstance(a.get("cities"), list) else []}, "notes": [S(s, 200) for s in A(own.get("notes"))[:10]]})
        if a.get("followers") is not None and re.match(r"^\d{4}-\d{2}-\d{2}$", fetched):
            store.put("snapshots", fetched, snapshot_of(valid, N(a.get("followers")), fetched, "ig-api"))
    cut = (dt.datetime.now(IST).date() - dt.timedelta(days=75)).isoformat()      # keep the news list from growing forever
    for n in store.all_docs("news", None, False, 5000):
        when = next((str(v) for v in (n["data"].get("date"), n["data"].get("added")) if re.match(r"^\d{4}-\d{2}-\d{2}$", str(v or ""))), "")
        if when and when < cut:   # no usable date: keep it (an empty date used to count as older than everything)
            store.delete("news", n["id"])
    if d["news"]:   # topic tags follow the current lists (newstags.py), for old headlines too; one copy per story
        seen = {}
        for n in sorted(store.all_docs("news", None, False, 5000), key=lambda x: str(x["data"].get("added") or ""), reverse=True):
            k = news_key(n["data"].get("title", ""))
            if k and k in seen:
                store.delete("news", n["id"]); continue
            seen[k] = n["id"]
            t = tag_of(n["data"].get("title", ""))
            if n["data"].get("tag") != t:
                store.put("news", n["id"], dict(n["data"], tag=t))
    r = d.get("run")
    if isinstance(r, dict):
        store.put("meta", "run", {"at": S(r.get("at"), 10), "status": S(r.get("status"), 20), "notes": S(r.get("notes"), 300)})
    return cnt
