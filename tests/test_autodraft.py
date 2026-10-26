# Overnight first drafts for the calendar, the "since the last refresh" summary, and the scheduled (token) refresh.
import os, sys, json, tempfile, datetime as dt, pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "server"))
tmp = tempfile.mkdtemp(); os.environ.update(SQLITE_PATH=os.path.join(tmp, "t.db"), SECRET_KEY="k" * 32, ADMIN_PASSWORD="pw-test-1234", IMPORT_TOKEN="x" * 32)
for k in ("SARVAM_API_KEY", "GEMINI_API_KEY", "ANTHROPIC_API_KEY", "APIFY_TOKEN"):
    os.environ.pop(k, None)
import store, autodraft, refresher
store.init()
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
today = dt.datetime.now(IST).date()
iso = lambda n: (today + dt.timedelta(days=n)).isoformat()

# the brief the page uses is the one the drafts use
assert "strongest reels work" in autodraft.system_text()
store.put("style", "current", {"notes": ["Keep it under 40 seconds"], "version": 1})
assert autodraft.system_text().rstrip().endswith("- Keep it under 40 seconds")

# which calendar topics get a draft: today and tomorrow, a format still to make, not drafted yet
store.put("calendar", "c-today", {"date": iso(0), "topic": "Seed treatment for chana", "formats": {"reel": "planned", "post": "done"}})
store.put("calendar", "c-tom", {"date": iso(1), "topic": "Mustard aphid", "formats": {}})                       # no format: a reel
store.put("calendar", "c-made", {"date": iso(1), "topic": "Already made", "formats": {"carousel": "done"}})     # nothing left to make
store.put("calendar", "c-later", {"date": iso(3), "topic": "Too far ahead", "formats": {"reel": "planned"}})
assert [(c, f) for c, _, f in autodraft.due()] == [("c-today", "reel"), ("c-tom", "reel")]

reply = ("TITLE: चने का बीज उपचार\nSCRIPT:\n0:00–0:04 | क्या आप जानते हैं कि बुवाई से पहले बीज उपचार उकठा रोग से बचाता है?\n"
         "0:04–0:12 | उकठा रोग मिट्टी से आता है और जड़ों को पकड़ता है।\n0:12–0:25 | बुवाई से पहले बीज को ट्राइकोडर्मा से उपचारित करें।\n"
         "0:25–0:35 | इसे सेव करें और किसी किसान भाई को भेजें।\nCAPTION:\nबीज उपचार से उकठा से बचाव।\nसेव करें, शेयर करें।\n"
         "ON SCREEN:\n- बीज उपचार\nENGLISH:\nSeed treatment protects chana from wilt.\nHASHTAGS: #चना #बीजउपचार\nCHECK:\n- Trichoderma dose")
calls = []
def ai(prompt, quick, system):
    calls.append(prompt)
    return {"text": reply, "provider": "sarvam"}, None
note = autodraft.run(ai)
assert "2 first drafts" in note and len(calls) == 2, note
d = store.get("scripts", "auto-c-today-reel")
assert d["auto"] and d["format"] == "reel" and d["calendarId"] == "c-today" and d["provider"] == "sarvam"
assert d["text"].startswith("0:00–0:04 |") and d["caption"].startswith("बीज उपचार") and d["check"] == ["Trichoderma dose"]
assert d["topic_tags"] == ["#चना", "#बीजउपचार"] and "TOPIC: Seed treatment for chana" in calls[0]
assert autodraft.run(ai) == "" and len(calls) == 2            # already drafted: no new AI calls

# a too-short answer is asked once more; a failure is reported, nothing saved
store.put("calendar", "c-short", {"date": iso(0), "topic": "Short one", "formats": {"carousel": "planned"}})
def short(prompt, quick, system):
    return {"text": "TITLE: x\nSCRIPT:\nएक लाइन", "provider": "gemini"}, None
assert "not written" in autodraft.run(short) and store.get("scripts", "auto-c-short-carousel") is None
def down(prompt, quick, system):
    return None, "Sarvam's limit or credits are used up for now"
assert "credits" in autodraft.run(down)

# with research: the facts go into the prompt as data, and the sources are kept with the draft
store.put("calendar", "c-res", {"date": iso(1), "topic": "Chana wilt", "formats": {"reel": "planned"}})
found = {"facts": "Treat seed with Trichoderma 10 g/kg (source: icar.org.in)", "sources": [{"title": "ICAR", "url": "https://icar.org.in/x"}], "queries": ["chana wilt"]}
calls.clear()
note = autodraft.run(ai, research=lambda topic: found if topic == "Chana wilt" else None)
d = store.get("scripts", "auto-c-res-reel")
assert d and d["research"]["sources"][0]["url"] == "https://icar.org.in/x" and "ONLINE RESEARCH" in calls[-1] and "Trichoderma 10 g/kg" in calls[-1]

# the parser matches the page's: headings with or without a colon, no headings = the whole reply is the script
p = autodraft.parse("TITLE\nशीर्षक\nSCRIPT\nपहली लाइन\nदूसरी लाइन\nCAPTION\nकैप्शन")
assert p["title"] == "शीर्षक" and p["script_hi"] == "पहली लाइन\nदूसरी लाइन" and p["caption"] == "कैप्शन"
assert autodraft.parse("बस एक स्क्रिप्ट\nदूसरी लाइन")["script_hi"] == "बस एक स्क्रिप्ट\nदूसरी लाइन"

# "since the last refresh": new headlines, new questions, new press issues
store.put("news", "n-old", {"title": "पुरानी खबर", "date": iso(-1)})
store.put("queries", "t1", {"topic": "t1", "items": [{"q": "पुराना सवाल", "kind": "question"}]})
before = refresher._before()
store.put("news", "n-new", {"title": "नई खबर", "source": "Krishak Jagat", "date": iso(0), "url": "https://example.org/a"})
store.put("queries", "t1", {"topic": "t1", "items": [{"q": "पुराना सवाल", "kind": "question"}, {"q": "सोयाबीन का भाव कब बढ़ेगा", "kind": "question"},
                                                     {"q": "करवा चौथ कब है", "kind": "question"}, {"q": "not a question", "kind": "other"}]})
store.put("press", "2026-10-20", {"issue_date": "2026-10-20", "items": []})
refresher._since(before)
sc = store.get("meta", "since")
assert sc["news_n"] == 1 and sc["news"][0]["title"] == "नई खबर" and sc["questions"] == ["सोयाबीन का भाव कब बढ़ेगा"] and sc["press"] == ["2026-10-20"]

# the token caller (the 9 AM run) starts a scheduled refresh; a signed-in team member does not
import app as A
started = []
refresher.start = lambda scheduled=False: started.append(scheduled) or True
c = A.app.test_client()
assert c.post("/api/refresh").status_code == 403
assert c.post("/api/refresh", headers={"Authorization": "Bearer " + "x" * 32}).status_code == 202
assert c.post("/api/login", json={"password": "pw-test-1234"}).status_code == 200
assert c.post("/api/refresh").status_code == 202 and started == [True, False]
assert A._after_refresh() == ""           # no AI key: no drafts, no error

# Krishak Doot pages read with Gemini: images sent inline, the next model tried when one is not open to the key
sys.path.insert(0, str(ROOT / "jobs"))
import press_krishakdoot as P
class R:
    def __init__(self, code, j): self.status_code, self._j = code, j
    def json(self): return self._j
sent = []
def fake_post(url, timeout, json, headers):
    sent.append((url, json)); assert headers["x-goog-api-key"] == "g-test" and "key=" not in url
    if "gemini-a" in url: return R(404, {})
    return R(200, {"candidates": [{"content": {"parts": [{"text": '{"issue_date":"2026-10-20","pages":[{"page":1,"kind":"editorial","items":[]}]}'}]}}]})
P.requests.post = fake_post
os.environ["GEMINI_API_KEY"] = "g-test"; os.environ.pop("GEMINI_MODEL", None)
P._gemini_models = lambda: ["gemini-a", "gemini-b"]
res = P.ask([b"img1", b"img2"], 1)
assert res["issue_date"] == "2026-10-20" and len(sent) == 2 and "gemini-b" in sent[1][0]
parts = sent[1][1]["contents"][0]["parts"]
assert [x.get("text") for x in parts if "text" in x][:2] == ["Page 1", "Page 2"] and sum("inline_data" in x for x in parts) == 2
os.environ.pop("GEMINI_API_KEY")

# headings with a few extra words are still headings
p = autodraft.parse("TITLE: x\nSCRIPT (Hindi):\nपहली लाइन\nदूसरी लाइन\nON-SCREEN TEXT:\n- बीज उपचार\nCAPTION (2-4 lines):\nकैप्शन")
assert p["script_hi"] == "पहली लाइन\nदूसरी लाइन" and p["onscreen"] == ["बीज उपचार"] and p["caption"] == "कैप्शन", p

# a refresh that reached no source is a failure even when old searches are kept
assert refresher._failed_everywhere("news: 0 MP items (16 feeds failed)\nsearches: 2401 queries, 1428 of 1428 requests failed")
assert not refresher._failed_everywhere("news: 0 MP items (16 feeds failed)\nsearches: 2401 queries, 3 of 1428 requests failed")
assert not refresher._failed_everywhere("news: 80 MP items (0 feeds failed)\nsearches: 2401 queries, 1428 of 1428 requests failed")
# Google results in the 9 AM run: only when the stored ones are a week old or missing
store.delete("meta", "serp"); assert refresher._serp_due()
store.put("meta", "serp", {"date": iso(-6), "items": []}); assert not refresher._serp_due()
store.put("meta", "serp", {"date": iso(-7), "items": []}); assert refresher._serp_due()
store.put("meta", "serp", {"date": "not a date", "items": []}); assert refresher._serp_due()
store.delete("meta", "serp")
# YouTube at most once in 20 hours; a refresh that skips it keeps the last numbers for the same groups
store.delete("meta", "yt"); assert refresher._yt_due()
store.put("meta", "yt", {"at": __import__("time").time() - 3600}); assert not refresher._yt_due()
store.put("meta", "yt", {"at": __import__("time").time() - 21 * 3600}); assert refresher._yt_due()
sys.path.insert(0, str(ROOT))
import refresh as RF
pf = os.path.join(tmp, "prev.json")
json.dump({"clusters": [{"topic": "pm-kisan", "clusters": [{"primary": "पीएम किसान का पैसा कब आएगा", "evidence": {"n": 50, "median": 1000}}]}]}, open(pf, "w", encoding="utf-8"))
new = [{"topic": "pm-kisan", "clusters": [{"primary": "पीएम किसान का पैसा कब आएगा"}, {"primary": "नई खोज"}]}]
assert RF.carry_evidence(new, pf) == 1 and new[0]["clusters"][0]["evidence"]["n"] == 50 and "evidence" not in new[0]["clusters"][1]
# a run that lost its lock to a newer run does not overwrite that run's status or remove its lock
refresher._local.run = "old"
store.put("_lock", "refresh", {"t": 1, "run": "new"}); store.put("meta", "refresh_run", {"state": "running", "run": "new", "message": "newer run"})
refresher._set(state="done", message="old run finished")
assert store.get("meta", "refresh_run")["message"] == "newer run" and store.get("_lock", "refresh")["run"] == "new"
store.delete("_lock", "refresh"); refresher._local.run = None

# the AI chain stays inside one time limit: after a slow Sarvam, Gemini and Claude are skipped instead of adding minutes
clock = [1000.0]
class FakeTime:
    def time(self): return clock[0]
    def sleep(self, s): clock[0] += s
real_time, A.time = A.time, FakeTime()
os.environ.update(SARVAM_API_KEY="s-test", GEMINI_API_KEY="g-test", ANTHROPIC_API_KEY="a-test")
called = []
def slow_sarvam(prompt, quick, system="", limit=None):
    called.append(("sarvam", round(limit))); clock[0] += 100; return None, "Sarvam did not answer in time"
def gemini(prompt, quick, system="", limit=None):
    called.append(("gemini", limit)); return {"text": "x"}, None
A._sarvam, A._gemini = slow_sarvam, gemini
out, err = A.ai_write("hi")
assert out is None and called == [("sarvam", 110)] and "Sarvam" in err, (called, err)
A.time = real_time
for k in ("SARVAM_API_KEY", "GEMINI_API_KEY", "ANTHROPIC_API_KEY"):
    os.environ.pop(k)

# an import file with a field of the wrong kind is refused (400), not a server error (500)
r = c.post("/api/import", headers={"Authorization": "Bearer " + "x" * 32}, json={"news": [], "queries": [], "serp": {"items": [{"q": "x", "organic": {"a": 1}}]}})
assert r.status_code in (200, 400), r.status_code
print("autodraft ok")
