# Batch of small fixes: refresh lock, seeding that keeps deletions, news clean-up, sorting, counts, YouTube lengths.
import os, sys, json, glob, tempfile, pathlib, subprocess, threading, time
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "server"))
tmp = tempfile.mkdtemp(); os.environ.update(SQLITE_PATH=os.path.join(tmp, "t.db"), SECRET_KEY="k" * 32)
import store, importer, refresher
store.init()

# an existing database (made before the "_seeded" records) where the press issues were deleted on the page: they stay deleted
assert glob.glob(str(ROOT / "data" / "press" / "krishakdoot_*.json"))
store.put("schemes", "s1", {"name": "x"})
code = "import sys; sys.path.insert(0, %r); import app" % str(ROOT / "server")
for _ in (1, 2):   # two deploys
    subprocess.run([sys.executable, "-c", code], check=True, env=dict(os.environ), cwd=str(ROOT / "server"))
assert store.all_docs("press") == [], "deleted press issue came back"
assert store.get("schemes", "s1") and len(store.all_docs("schemes")) == 1   # seed.json not re-imported over an existing desk

# news clean-up: no usable date means keep; a real old date means delete
store.put("news", "n1", {"title": "a", "date": ""}); store.put("news", "n2", {"title": "b", "date": "13 Oct 2026"})
store.put("news", "n3", {"title": "c", "date": "2020-01-01"}); store.put("news", "n4", {"title": "d", "date": "", "added": "2020-01-01"})
importer.import_data({"news": [], "queries": []})
assert {d["id"] for d in store.all_docs("news")} == {"n1", "n2"}
# an import re-tags the stored headlines with the current lists (old "other" items get their topic)
store.put("news", "n5", {"title": "PM Fasal Bima Yojana: MP farmers get crop insurance claims", "date": "", "tag": "other"})
importer.import_data({"news": [{"id": "n6", "title": "MP Board exam pattern changed", "date": ""}], "queries": []})
assert store.get("news", "n5")["tag"] == "scheme" and store.get("news", "n6")["tag"] == "not-farm"
# the same story stored twice (before duplicates were checked) keeps one copy, the newest
store.put("news", "d1", {"title": "सोयाबीन 4000 रु. पर बिका", "date": "", "added": "2026-10-20"})
store.put("news", "d2", {"title": "सोयाबीन ४००० रु. पर बिका!", "date": "", "added": "2026-10-25"})
importer.import_data({"news": [{"id": "n7", "title": "बारिश की चेतावनी", "date": ""}], "queries": []})
assert store.get("news", "d1") is None and store.get("news", "d2") is not None

# sorting: missing values last in both directions, numbers as numbers
for i, v in enumerate([9, 100, None, 10]):
    store.put("s", "d%d" % i, {"v": v} if v is not None else {})
assert [d["data"].get("v") for d in store.all_docs("s", "v", True)] == [100, 10, 9, None]
assert [d["data"].get("v") for d in store.all_docs("s", "v", False)] == [9, 10, 100, None]

# Refresh now: two clicks at the same moment start one run
calls = []
refresher._run = lambda *a: (calls.append(1), time.sleep(0.3), store.delete("_lock", "refresh"))
store.delete("meta", "refresh_run")
res = []
ts = [threading.Thread(target=lambda: res.append(refresher.start())) for _ in range(5)]
[t.start() for t in ts]; [t.join() for t in ts]
assert res.count(True) == 1, res
time.sleep(0.5)
# a long run that is still making progress is not reported as "server restarted"
store.put("meta", "refresh_run", {"state": "running", "t0": time.time() - 40 * 60, "beat": time.time() - 60})
assert refresher.status()["state"] == "running" and refresher.start() is False

# skill clusters: a query listed in two clusters counts once
import skill_clusters, cluster
sk = {"topic": "pm-kisan", "clusters": [{"label_en": "A", "queries": ["पीएम किसान किस्त"]}, {"label_en": "B", "queries": ["पीएम किसान किस्त"]}]}
d = tempfile.mkdtemp(); json.dump(sk, open(os.path.join(d, "pm-kisan.json"), "w", encoding="utf-8"), ensure_ascii=False)
out = skill_clusters.build_clusters([{"topic": "pm-kisan", "items": [{"q": "पीएम किसान किस्त", "src": ["google"], "rank": 1}]}], d)
p = [x for x in out if x["topic"] == "pm-kisan"][0]
assert p["kept"] == 1 and p["dropped"] == 0 and len(p["clusters"]) == 1, p

# YouTube: a 90 s vertical video is a Short; day part of durations counts
import yt_evidence as Y, datetime as dt
assert Y._dur("PT1M30S") == 90 and Y._dur("P1DT2H") == 93600
ev = Y.summarize([{"id": "a", "title": "t", "channel": "c", "views": 100, "likes": 0, "comments": 0, "published": "2026-10-01T00:00:00Z", "seconds": 90}], dt.date(2026, 10, 15))
assert ev["short"]["n"] == 1

# Google Trends was removed: importing a refresh deletes the old stored list and never stores a new one
store.put("meta", "trends", {"items": [{"title": "angel one"}]})
importer.import_data({"news": [], "queries": [], "trends": {"date": "2026-10-16", "items": [{"title": "x"}]}})
assert store.get("meta", "trends") is None
print("fixes ok")
