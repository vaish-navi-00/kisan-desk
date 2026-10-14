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
assert len(c.get("/api/col/press").json["docs"]) == 1                          # weekly issue loaded on first start
r = c.post("/api/import", json=press, headers=H); assert r.json["imported"]["press"] == 1
ex2 = dict(ex, own={"posts": [{"id": "ig-1000001", "postedAt": "2026-10-10", "likes": 20, "comments": 2, "views": 400, "reach": 300, "caption": "x"}],
                    "account": {"username": "ours", "followers": 850, "fetched": "2026-10-13", "reach28": {"follower": 1, "non_follower": 1}}})
assert c.post("/api/import", json=ex2, headers=H).status_code == 200
assert c.post("/api/import", json={"x": 1}, headers=H).status_code == 400
# public view hides private data
assert len(c.get("/api/col/news").json["docs"]) == 60
assert len(c.get("/api/col/schemes").json["docs"]) == 2 and len(c.get("/api/col/ideas").json["docs"]) == 3 + sum(len(json.load(open(f, encoding="utf-8"))["ideas"]) for f in (ROOT / "data" / "ideas").glob("ideas_*.json"))   # seeded on first start, plus data/ideas
assert c.get("/api/col/snapshots").json["docs"] == []
assert c.get("/api/doc/meta/own").json["exists"] is False
assert all(not d["data"].get("own") for d in c.get("/api/col/reels").json["docs"])
assert len(c.get("/api/col/press").json["docs"]) == 1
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
d2 = tempfile.mkdtemp(); json.dump(dict(press, issue_date="2026-10-20", period="2026-10-20"), open(os.path.join(d2, "krishakdoot_2026-10-20.json"), "w", encoding="utf-8"))
A.seed_press(d2); assert {d["id"] for d in c.get("/api/col/press").json["docs"]} == {"2026-10-13", "2026-10-20"}
# ideas committed to data/ideas are added; an idea already on the desk keeps its status
d3 = tempfile.mkdtemp(); json.dump({"ideas": {"a1": {"hook": "x", "status": "draft"}, "2026-10-14-new": {"hook": "y", "status": "draft", "date": "2026-10-14"}}}, open(os.path.join(d3, "ideas_2026-10-14.json"), "w", encoding="utf-8"))
A.seed_ideas(d3); assert c.get("/api/doc/ideas/a1").json["data"]["status"] == "used" and c.get("/api/doc/ideas/2026-10-14-new").json["exists"]
print("server tests ok")
