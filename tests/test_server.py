import os, sys, json, tempfile, pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent
tmp = tempfile.mkdtemp(); os.environ.update(SQLITE_PATH=os.path.join(tmp, "t.db"), ADMIN_PASSWORD="pw-test-1234", IMPORT_TOKEN="x" * 32, SECRET_KEY="k" * 32)
sys.path.insert(0, str(ROOT / "server"))
import app as A
c = A.app.test_client()
H = {"Authorization": "Bearer " + "x" * 32}
ex = json.load(open(ROOT / "examples" / "refresh_2026-10-13.json", encoding="utf-8"))
press = json.load(open(ROOT / "data" / "press" / "krishakdoot_2026-10-13.json", encoding="utf-8"))
assert c.post("/api/import", json=ex).status_code == 403                      # no token
r = c.post("/api/import", json=ex, headers=H); assert r.status_code == 200, r.data; print("import", r.json["imported"])
NPRESS = len(list((ROOT / "data" / "press").glob("krishakdoot_*.json")))
assert len(c.get("/api/col/press").json["docs"]) == NPRESS                     # weekly issues in data/press loaded on first start
r = c.post("/api/import", json=press, headers=H); assert r.json["imported"]["press"] == 1
ex2 = dict(ex, own={"posts": [{"id": "ig-1000001", "postedAt": "2026-10-10", "likes": 20, "comments": 2, "views": 400, "reach": 300, "caption": "x"}],
                    "account": {"username": "ours", "followers": 850, "fetched": "2026-10-13", "reach28": {"follower": 1, "non_follower": 1}}})
assert c.post("/api/import", json=ex2, headers=H).status_code == 200
assert c.post("/api/import", json={"x": 1}, headers=H).status_code == 400
# public view hides private data
assert len(c.get("/api/col/news").json["docs"]) == 60
assert len(c.get("/api/col/schemes").json["docs"]) == 2 and len(c.get("/api/col/ideas").json["docs"]) == 3 + sum(len(json.load(open(f, encoding="utf-8"))["ideas"]) for f in (ROOT / "data" / "ideas").glob("ideas_*.json"))   # seeded on first start, plus data/ideas
assert c.get("/api/col/snapshots").json["docs"] == []
import store as _st
_st.put("feedback", "f1", {"text": "x", "status": "new"}); _st.put("style", "current", {"notes": ["n"], "version": 1})
assert c.get("/api/col/feedback").json["docs"] == [] and c.get("/api/col/style").json["docs"] == []   # team-only
assert c.get("/api/doc/style/current").json["exists"] is False
assert c.get("/api/doc/meta/own").json["exists"] is False
assert all(not d["data"].get("own") for d in c.get("/api/col/reels").json["docs"])
assert len(c.get("/api/col/press").json["docs"]) == NPRESS
assert c.put("/api/doc/news/zz", json={"title": "x"}).status_code == 403           # public cannot write
assert c.post("/api/sample", json={"prompt": "hi"}).status_code == 403
assert c.get("/api/prev").status_code == 403 and len(c.get("/api/prev", headers=H).json["queries"]) == 10
# login
assert c.post("/api/login", json={"password": "bad"}).status_code == 401
assert c.post("/api/login", json={"password": "pw-test-1234"}).status_code == 200
assert c.get("/api/me").json["admin"] is True
assert len(c.get("/api/col/snapshots").json["docs"]) == 1 and c.get("/api/doc/meta/own").json["exists"]
assert c.put("/api/doc/ideas/a1", json={"status": "new"}).status_code == 200
assert c.patch("/api/doc/ideas/a1", json={"status": "used"}).status_code == 200 and c.get("/api/doc/ideas/a1").json["data"]["status"] == "used"
i = c.post("/api/col/reels", json={"account": "@a", "views": 5}).json["id"]; assert c.delete("/api/doc/reels/" + i).status_code == 200
assert c.put("/api/doc/evil/x", json={}).status_code == 404 and c.put("/api/doc/news/../x", json={}).status_code in (404, 308)
assert c.post("/api/sample", json={"prompt": "hi"}).status_code == 503              # no API key set here
# a run interrupted by a restart must not leave the Refresh button stuck
import store, refresher, time as _t
store.put("meta", "refresh_run", {"state": "running", "t0": _t.time() - 3 * 3600, "started": "x", "message": "Collecting"})
assert c.get("/api/refresh").json["state"] == "error"
# a newer issue committed to data/press is loaded on the next start; issues already stored are left alone
before = {d["id"] for d in c.get("/api/col/press").json["docs"]}
d2 = tempfile.mkdtemp(); json.dump(dict(press, issue_date="2026-11-03", period="2026-11-03"), open(os.path.join(d2, "krishakdoot_2026-11-03.json"), "w", encoding="utf-8"))
A.seed_press(d2); assert {d["id"] for d in c.get("/api/col/press").json["docs"]} == before | {"2026-11-03"}
# scheme updates in data/schemes are merged once; a changed entry is applied again, other fields stay
assert c.get("/api/doc/schemes/bhavantar-soybean-2026").json["data"]["deadline"] == "2026-10-24"   # from data/schemes
d4 = tempfile.mkdtemp(); f4 = os.path.join(d4, "schemes_2026-11-01.json")
json.dump({"schemes": {"bhavantar-soybean-2026": {"deadline": "2026-10-31"}}}, open(f4, "w", encoding="utf-8"))
A.seed_schemes(d4); sd = c.get("/api/doc/schemes/bhavantar-soybean-2026").json["data"]
assert sd["deadline"] == "2026-10-31" and sd["name"] == "भावांतर योजना (सोयाबीन) 2026"
c.patch("/api/doc/schemes/bhavantar-soybean-2026", json={"deadline": "2026-12-01"}); A.seed_schemes(d4)
assert c.get("/api/doc/schemes/bhavantar-soybean-2026").json["data"]["deadline"] == "2026-12-01"   # already applied: not re-applied
json.dump({"schemes": {"bhavantar-soybean-2026": {"deadline": "2026-11-05"}}}, open(f4, "w", encoding="utf-8")); A.seed_schemes(d4)
assert c.get("/api/doc/schemes/bhavantar-soybean-2026").json["data"]["deadline"] == "2026-11-05"   # changed entry: applied
# ideas committed to data/ideas are added; an idea already on the desk keeps its status
d3 = tempfile.mkdtemp(); json.dump({"ideas": {"a1": {"hook": "x", "status": "draft"}, "2026-10-14-new": {"hook": "y", "status": "draft", "date": "2026-10-14"}}}, open(os.path.join(d3, "ideas_2026-10-14.json"), "w", encoding="utf-8"))
A.seed_ideas(d3); assert c.get("/api/doc/ideas/a1").json["data"]["status"] == "used" and c.get("/api/doc/ideas/2026-10-14-new").json["exists"]
print("server tests ok")
