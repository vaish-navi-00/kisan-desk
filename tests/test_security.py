# Security fixes: the YouTube key never reaches the logs, and faked X-Forwarded-For can't dodge the login limit.
import io, os, sys, tempfile, pathlib, contextlib
import requests
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import yt_evidence as Y
KEY = "AIzaFAKEkey1234567890"
class Boom:
    def get(self, url, params=None, headers=None, timeout=None):  # what requests raises: the message carries the full URL
        assert "key" not in (params or {}) and headers["X-Goog-Api-Key"] == KEY   # the key goes in a header, not the URL
        raise requests.exceptions.ConnectionError(f"Max retries exceeded with url: {url}?q=x")
clusters = [{"clusters": [{"id": "c1", "primary": "सोयाबीन भाव", "demand": 5}]}]
out = io.StringIO()
with contextlib.redirect_stdout(out):
    assert Y.attach(clusters, key=KEY, session=Boom()) == (0, 1)
assert KEY not in out.getvalue() and "ConnectionError" in out.getvalue(), out.getvalue()

tmp = tempfile.mkdtemp(); os.environ.update(SQLITE_PATH=os.path.join(tmp, "t.db"), ADMIN_PASSWORD="pw-test-1234", IMPORT_TOKEN="x" * 32, SECRET_KEY="k" * 32)
sys.path.insert(0, str(ROOT / "server"))
import app as A
c = A.app.test_client()
codes = [c.post("/api/login", json={"password": "nope"}, headers={"X-Forwarded-For": f"10.0.0.{i}, 203.0.113.9"}).status_code for i in range(8)]
assert codes[:6] == [401] * 6 and codes[6:] == [429, 429], codes          # same real (last) address, faked first entries
A._hits.clear()
codes = [c.post("/api/login", json={"password": "nope"}, headers={"X-Forwarded-For": f"198.51.{i // 250}.{i % 250}"}).status_code for i in range(205)]
assert codes == [401] * 205, codes[-10:]                                    # every address different: each gets its tries...
h = {"X-Forwarded-For": "192.0.2.200"}
assert c.post("/api/login", json={"password": "nope"}, headers=h).status_code == 401
assert c.post("/api/login", json={"password": "nope"}, headers=h).status_code == 429   # ...but after 200 wrong ones, 1 per 10 min
assert c.post("/api/login", json={"password": "pw-test-1234"}, headers={"X-Forwarded-For": "192.0.2.201"}).status_code == 200   # the team still gets in
c.post("/api/logout"); A._hits.clear()
# a changed password signs out old sessions; a trailing newline is not a valid id
assert c.post("/api/login", json={"password": "pw-test-1234"}, headers={"X-Forwarded-For": "192.0.2.202"}).status_code == 200
assert c.get("/api/me").json["admin"]
os.environ["ADMIN_PASSWORD"] = "pw-changed-5678"; assert not c.get("/api/me").json["admin"]
os.environ["ADMIN_PASSWORD"] = "pw-test-1234"; assert c.get("/api/me").json["admin"]
assert not A.ID_RE.match("abc\n") and A.ID_RE.match("abc")
# the public sees no detail of a refresh run, and no team notes on other accounts' posts
import store as _st
_st.put("meta", "refresh_run", {"state": "done", "finished": "x", "message": "instagram: 12 posts, followers 850"})
_st.put("reels", "r1", {"account": "other", "views": 10, "notes": "team note"})
assert c.get("/api/refresh").json["message"].startswith("instagram")
c.post("/api/logout")
assert "message" not in c.get("/api/refresh").json and c.get("/api/refresh").json["state"] == "done"
assert "message" not in c.get("/api/refresh", headers={"Authorization": "Bearer nope"}).json
assert c.get("/api/refresh", headers={"Authorization": "Bearer " + "x" * 32}).json["message"].startswith("instagram")
assert c.get("/api/doc/meta/refresh_run").json["exists"] is False
assert "notes" not in c.get("/api/doc/reels/r1").json["data"] and all("notes" not in d["data"] for d in c.get("/api/col/reels").json["docs"])
A._hits.clear()
print("security ok")

# Gemini: the key travels in a header, never in the URL; replies and errors come back as plain messages
os.environ["GEMINI_API_KEY"] = "AIzaFAKEgemini123"
seen = {}
class FakeResp:
    def __init__(self, code, body): self.status_code, self._b = code, body
    def json(self): return self._b
    @property
    def text(self): return __import__("json").dumps(self._b)
def fake_post(url, timeout=None, headers=None, json=None):
    seen.update(url=url, headers=headers, body=json)
    if "missing-model" in url: return FakeResp(404, {})
    if "/gemini-3.0-flash:" in url: return FakeResp(403, {"error": {"message": "The caller does not have permission"}})
    return FakeResp(200, {"candidates": [{"content": {"parts": [{"text": "think", "thought": True}, {"text": "नमस्ते"}]}, "finishReason": "STOP"}]})
A.requests.post = fake_post
A._hits.clear()
assert c.post("/api/login", json={"password": "pw-test-1234"}, headers={"X-Forwarded-For": "192.0.2.9"}).status_code == 200
assert c.get("/api/me").json["claude"] is True
r = c.post("/api/sample", json={"prompt": "hi"})
assert r.status_code == 200 and r.json["text"] == "नमस्ते" and r.json["truncated"] is False, r.json
assert "AIzaFAKEgemini123" not in seen["url"] and seen["headers"]["x-goog-api-key"] == "AIzaFAKEgemini123"
# no GEMINI_MODEL: the server lists the key's models and picks the newest stable full Flash model
def fake_get(url, timeout=None, params=None, headers=None):
    assert headers["x-goog-api-key"] == "AIzaFAKEgemini123" and "key=" not in url
    return FakeResp(200, {"models": [{"name": "models/gemini-2.0-flash", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-3.0-flash", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-3.0-flash-lite", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-3.0-flash-image", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-3.5-flash-preview", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/text-embedding-9", "supportedGenerationMethods": ["embedContent"]}]})
A.requests.get = fake_get; A._gemini_pick.clear()
r = c.post("/api/sample", json={"prompt": "hi"})   # best listed (3.0 flash) refuses for this key: the next stable one answers
assert r.status_code == 200 and "/gemini-2.0-flash:" in seen["url"] and A._gemini_pick["model"] == "gemini-2.0-flash", (r.json, seen["url"])
calls = []
A.requests.get = lambda *a, **k: (_ for _ in ()).throw(AssertionError("should use the remembered model"))
r = c.post("/api/sample", json={"prompt": "hi again"}); assert r.status_code == 200 and "/gemini-2.0-flash:" in seen["url"]
A.requests.get = fake_get
A.requests.post = lambda url, timeout=None, headers=None, json=None: FakeResp(403, {"error": {"code": 403, "message": "Generative Language API has not been used in project 123 before or it is disabled. key AIzaFAKEgemini123"}})
A._gemini_pick.clear(); r = c.post("/api/sample", json={"prompt": "hi"})
assert r.status_code == 502 and "has not been used in project" in r.json["error"] and "AIzaFAKEgemini123" not in r.json["error"], r.json
A.requests.post = fake_post
# a busy model (503 high demand): the next listed model answers, and the busy one stays remembered
A._gemini_pick["model"] = "gemini-3.0-flash"
busy = {"n": 0}
def busy_post(url, timeout=None, headers=None, json=None):
    seen.update(url=url)
    if "/gemini-3.0-flash:" in url:
        busy["n"] += 1; return FakeResp(503, {"error": {"message": "This model is currently experiencing high demand."}})
    return FakeResp(200, {"candidates": [{"content": {"parts": [{"text": "ठीक"}]}, "finishReason": "STOP"}]})
A.requests.post = busy_post
r = c.post("/api/sample", json={"prompt": "hi"})
assert r.status_code == 200 and r.json["text"] == "ठीक" and busy["n"] == 1, r.json      # the busy model was tried once, then another answered
assert A._gemini_pick["model"] == "gemini-2.0-flash", A._gemini_pick                   # the one that answered is used next
A.requests.post = lambda url, timeout=None, headers=None, json=None: FakeResp(503, {"error": {"message": "high demand"}})
A._gemini_pick.clear(); r = c.post("/api/sample", json={"prompt": "hi"})
assert r.status_code == 502 and "overloaded" in r.json["error"], r.json
# free limits are per model: a model at its daily limit is skipped and the next one answers
A.requests.get = fake_get
day_limit = {"error": {"code": 429, "message": "Quota exceeded", "details": [{"violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}]}}
def one_limited(url, timeout=None, headers=None, json=None):
    seen.update(url=url)
    if "/gemini-2.0-flash:" in url: return FakeResp(429, day_limit)
    return FakeResp(200, {"candidates": [{"content": {"parts": [{"text": "चलो"}]}, "finishReason": "STOP"}]})
A.requests.post = one_limited; A._gemini_pick["model"] = "gemini-2.0-flash"
r = c.post("/api/sample", json={"prompt": "hi"})
assert r.status_code == 200 and r.json["text"] == "चलो" and A._gemini_pick["model"] != "gemini-2.0-flash", (r.json, A._gemini_pick)
# a blocked or empty answer is reported, not shown as a blank script; a non-JSON 200 does not crash
A.requests.post = lambda url, timeout=None, headers=None, json=None: FakeResp(200, {"candidates": [{"finishReason": "SAFETY"}]})
A._gemini_pick["model"] = "gemini-2.0-flash"; r = c.post("/api/sample", json={"prompt": "hi"})
assert r.status_code == 502 and "SAFETY" in r.json["error"], r.json
class NotJSON(FakeResp):
    def json(self): raise ValueError("html")
A.requests.post = lambda url, timeout=None, headers=None, json=None: NotJSON(200, None)
r = c.post("/api/sample", json={"prompt": "hi"}); assert r.status_code == 502 and "unreadable" in r.json["error"], r.json
A.requests.post = lambda url, timeout=None, headers=None, json=None: FakeResp(429, [1, 2])   # odd body: no crash
A._gemini_pick.clear(); r = c.post("/api/sample", json={"prompt": "hi"}); assert r.status_code == 502 and "limit" in r.json["error"], r.json
# a model that does not answer in time is skipped; if none answers, the message says Google is busy
def slow_first(url, timeout=None, headers=None, json=None):
    seen.update(url=url, timeout=timeout)
    if "/gemini-2.0-flash:" in url: raise requests.exceptions.ReadTimeout("slow")
    return FakeResp(200, {"candidates": [{"content": {"parts": [{"text": "हाँ"}]}, "finishReason": "STOP"}]})
A.requests.get = fake_get; A.requests.post = slow_first; A._gemini_pick["model"] = "gemini-2.0-flash"
r = c.post("/api/sample", json={"prompt": "hi"})
assert r.status_code == 200 and r.json["text"] == "हाँ" and seen["timeout"][1] <= 45, (r.json, seen.get("timeout"))
def always_slow(url, timeout=None, headers=None, json=None): raise requests.exceptions.ConnectTimeout("down")
A.requests.post = always_slow; A._gemini_pick.clear()
r = c.post("/api/sample", json={"prompt": "hi"}); assert r.status_code == 502 and "did not answer in time" in r.json["error"], r.json
# a used-up limit says which one and when to retry (every model limited)
A._gemini_pick["model"] = "gemini-2.0-flash"
A.requests.post = lambda url, timeout=None, headers=None, json=None: FakeResp(429, {"error": {"code": 429, "message": "Quota exceeded", "details": [{"violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}]}})
r = c.post("/api/sample", json={"prompt": "hi"}); assert "for today" in r.json["error"] and "India time (in " in r.json["error"], r.json
import datetime as _dt
U = lambda *a: _dt.datetime(*a, tzinfo=_dt.timezone.utc)
w, left = A._next_pacific_midnight(U(2026, 10, 22, 8, 0))     # 1:30 pm IST on 22 Oct: next reset 23 Oct 12:30 pm IST (PDT)
assert w.strftime("%d %b %H:%M") == "23 Oct 12:30" and left == _dt.timedelta(hours=23), (w, left)
w, _ = A._next_pacific_midnight(U(2026, 10, 31, 12, 0))       # resets at midnight 1 Nov, still PDT
assert w.strftime("%d %b %H:%M") == "01 Nov 12:30", w
w, _ = A._next_pacific_midnight(U(2026, 11, 1, 12, 0))        # after the clock change: 2 Nov 1:30 pm IST (PST)
assert w.strftime("%d %b %H:%M") == "02 Nov 13:30", w
w, _ = A._next_pacific_midnight(U(2026, 3, 8, 12, 0))         # after spring forward: 9 Mar 12:30 pm IST
assert w.strftime("%d %b %H:%M") == "09 Mar 12:30", w
A.requests.post = lambda url, timeout=None, headers=None, json=None: FakeResp(429, {"error": {"code": 429, "message": "Quota exceeded", "details": [{"violations": [{"quotaId": "GenerateRequestsPerMinutePerProjectPerModel-FreeTier"}]}, {"retryDelay": "37s"}]}})
r = c.post("/api/sample", json={"prompt": "hi"}); assert "per-minute" in r.json["error"] and "37 seconds" in r.json["error"], r.json
A.requests.post = fake_post
os.environ["GEMINI_MODEL"] = "missing-model"
r = c.post("/api/sample", json={"prompt": "hi"})
assert r.status_code == 502 and "GEMINI_MODEL" in r.json["error"]
print("gemini ok")

# Natural voice: picks a speech model from the key's list, skips one that refuses, returns a playable WAV
import base64, io, wave
pcm = b"\x00\x01" * 2400
def tts_get(url, timeout=None, params=None, headers=None):
    return FakeResp(200, {"models": [{"name": "models/gemini-9.0-flash-tts", "supportedGenerationMethods": ["generateContent"]},
                                     {"name": "models/gemini-8.0-flash-tts", "supportedGenerationMethods": ["generateContent"]}]})
def tts_post(url, timeout=None, headers=None, json=None):
    assert "key=" not in url and json["generationConfig"]["responseModalities"] == ["AUDIO"]
    if "9.0" in url: return FakeResp(403, {"error": {"message": "The caller does not have permission"}})
    return FakeResp(200, {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "audio/L16;codec=pcm;rate=24000", "data": base64.b64encode(pcm).decode()}}]}}]})
A.requests.get, A.requests.post = tts_get, tts_post
A._hits.clear()
r = c.post("/api/tts", json={"text": "सोयाबीन का पंजीयन आज ही करा लो।"})
assert r.status_code == 200 and r.headers["Content-Type"] == "audio/wav", (r.status_code, r.data[:200])
w = wave.open(io.BytesIO(r.data)); assert w.getframerate() == 24000 and w.getnframes() == 2400 + 7200   # + 300 ms silence
import array as _arr; fr = _arr.array("h"); fr.frombytes(w.readframes(w.getnframes()))
assert fr[0] == 0 and all(x == 0 for x in fr[-7200:]) and abs(fr[2399]) <= abs(fr[1200])   # faded in, faded out, silent tail
# a glitch after the speech (the "crack") is cut, and a clipping level is brought down
speech = _arr.array("h", [30000 if (i // 12) % 2 else -30000 for i in range(24000)])   # 1 s of loud, clipping sound
blip = _arr.array("h", [0] * 7200 + [32000, -32000] * 480)                            # 300 ms gap, then a 40 ms crack
out = _arr.array("h"); out.frombytes(A._smooth((speech + blip).tobytes(), 24000))
assert len(out) <= 24000 + 3600 + 7200 and max(abs(x) for x in out) <= 23001, (len(out), max(abs(x) for x in out))
assert A._tts_pick["model"] == "gemini-8.0-flash-tts"
assert seen.get("tts_lang", "hi-IN") == "hi-IN"
# the direction and the transcript are kept apart, and the script is read as one flowing paragraph
said = {}
def tts_post2(url, timeout=None, headers=None, json=None):
    said["text"] = json["contents"][0]["parts"][0]["text"]; sc = json["generationConfig"]["speechConfig"]
    if "languageCode" in sc: return FakeResp(400, {"error": {"message": "Invalid value at 'language_code'"}})
    return FakeResp(200, {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "audio/L16;codec=pcm;rate=24000", "data": base64.b64encode(pcm).decode()}}]}}]})
A.requests.post = tts_post2
r = c.post("/api/tts", json={"text": "पहली लाइन।\nदूसरी लाइन।"})
assert r.status_code == 200 and said["text"].endswith("### TRANSCRIPT\nपहली लाइन। दूसरी लाइन।") and "### DIRECTOR'S NOTES" in said["text"], (r.status_code, said)
assert "no long pauses" in said["text"] and "audio drama" not in said["text"]
# ellipses and line breaks (which make voices pause) become one smooth paragraph; a series is performed as a drama
r = c.post("/api/tts", json={"text": "पर अगले खेत में...\nकुछ और ही हो रहा है…  देखिए", "kind": "series", "voice": "g:Puck"})
assert r.status_code == 200 and said["text"].endswith("पर अगले खेत में, कुछ और ही हो रहा है, देखिए") and "audio drama" in said["text"], said["text"][-80:]
assert r.headers["X-Voice"] == "Puck" and r.headers["X-Voice-Provider"] == "gemini"
assert c.post("/api/tts", json={"text": "x" * 3000}).status_code == 400
c.post("/api/logout"); assert c.post("/api/tts", json={"text": "hi"}).status_code == 403
print("tts ok")

# Sarvam first (writing and voice), Gemini as the fallback
os.environ.pop("GEMINI_MODEL", None)
os.environ["SARVAM_API_KEY"] = "sk_FAKEsarvam999"
A._hits.clear()
assert c.post("/api/login", json={"password": "pw-test-1234"}, headers={"X-Forwarded-For": "192.0.2.77"}).status_code == 200
sv = {}
def sarvam_ok(url, timeout=None, headers=None, json=None):
    sv.update(url=url, headers=headers, body=json)
    if "api.sarvam.ai/v1/chat/completions" in url:
        return FakeResp(200, {"choices": [{"message": {"content": "<think>plan</think>सरसों की बुवाई अभी करो।"}, "finish_reason": "stop"}]})
    return FakeResp(500, {})
# prompts that want JSON ask Sarvam for valid JSON; if Sarvam refuses the option, once without it
bodies = []
def sarvam_json(url, timeout=None, headers=None, json=None):
    bodies.append(dict(json))
    if "response_format" in json: return FakeResp(400, {"error": {"message": "response_format not supported"}})
    return FakeResp(200, {"choices": [{"message": {"content": "{\"script_hi\": \"ठीक\"}"}, "finish_reason": "stop"}]})
A.requests.post = sarvam_json
r = c.post("/api/sample", json={"prompt": "Reply with ONLY JSON: {...}"})
assert r.status_code == 200 and r.json["provider"] == "sarvam" and "response_format" in bodies[0] and "response_format" not in bodies[1], (r.json, bodies)
A.requests.post = sarvam_ok
r = c.post("/api/sample", json={"prompt": "hi"})
assert r.status_code == 200 and r.json["text"] == "सरसों की बुवाई अभी करो।" and r.json["provider"] == "sarvam", r.json
assert sv["headers"]["api-subscription-key"] == "sk_FAKEsarvam999" and "sk_FAKE" not in sv["url"] and sv["body"]["model"] == "sarvam-105b"
assert sv["body"]["reasoning_effort"] is None and sv["body"]["max_tokens"] == 4096   # reasoning off by default
# cut off with no text: one retry with a bigger budget
calls = []
def sarvam_len(url, timeout=None, headers=None, json=None):
    calls.append(json["max_tokens"])
    if len(calls) == 1: return FakeResp(200, {"choices": [{"message": {"content": None, "reasoning_content": "..."}, "finish_reason": "length"}]})
    return FakeResp(200, {"choices": [{"message": {"content": "दूसरी बार में स्क्रिप्ट"}, "finish_reason": "stop"}]})
A.requests.post = sarvam_len
r = c.post("/api/sample", json={"prompt": "hi"}); assert r.json["provider"] == "sarvam" and calls == [4096, 8192], (r.json, calls)
A.requests.post = sarvam_ok
def sarvam_out(url, timeout=None, headers=None, json=None):
    if "sarvam" in url: return FakeResp(429, {"error": {"message": "Insufficient credits"}})
    return FakeResp(200, {"candidates": [{"content": {"parts": [{"text": "जेमिनी"}]}, "finishReason": "STOP"}]})
A.requests.post = sarvam_out; A.requests.get = fake_get; A._gemini_pick["model"] = "gemini-2.0-flash"
r = c.post("/api/sample", json={"prompt": "hi"}); assert r.status_code == 200 and r.json["provider"] == "gemini" and r.json["text"] == "जेमिनी", r.json
# voice: Sarvam's WAV comes back cleaned; if Sarvam fails, Gemini's voice is used
buf = io.BytesIO(); ww = wave.open(buf, "wb"); ww.setnchannels(1); ww.setsampwidth(2); ww.setframerate(24000); ww.writeframes(b"\x00\x10" * 4800); ww.close()
def sarvam_voice(url, timeout=None, headers=None, json=None):
    sv.update(tts=json)
    if url.endswith("/text-to-speech"): return FakeResp(200, {"request_id": "x", "audios": [base64.b64encode(buf.getvalue()).decode()]})
    return FakeResp(500, {})
A.requests.post = sarvam_voice
r = c.post("/api/tts", json={"text": "पहली लाइन।\nदूसरी लाइन।", "voice": "s:priya"})
assert r.status_code == 200 and r.headers["X-Voice-Provider"] == "sarvam" and r.headers["Content-Type"] == "audio/wav", r.data[:100]
assert sv["tts"]["language_code"] == "hi-IN" and sv["tts"]["text"] == "पहली लाइन। दूसरी लाइन।" and sv["tts"]["model"] == "bulbul:v3"
assert sv["tts"]["speaker"] == "priya" and sv["tts"]["temperature"] == 0.75 and sv["tts"]["pace"] == 1.0   # warmer, not faster
r = c.post("/api/tts", json={"text": "नमस्ते", "voice": "s:not-a-voice"}); assert sv["tts"]["speaker"] == "shubh" or r.headers.get("X-Voice-Provider") == "gemini"
w = wave.open(io.BytesIO(r.data)); assert w.getframerate() == 24000 and w.getnframes() >= 4800
def sarvam_voice_down(url, timeout=None, headers=None, json=None):
    if "sarvam" in url: return FakeResp(403, {"error": {"message": "invalid key"}})
    return tts_post(url, timeout, headers, json)
A.requests.post = sarvam_voice_down; A.requests.get = tts_get; A._tts_pick.clear()
r = c.post("/api/tts", json={"text": "नमस्ते", "voice": "s:shubh"}); assert r.status_code == 200 and r.headers["X-Voice-Provider"] == "gemini", (r.status_code, r.data[:200])
assert "X-Fallback-Reason" in r.headers
del os.environ["SARVAM_API_KEY"]
print("sarvam ok")

# online research: Gemini with the google_search tool; sources from the grounding metadata, web pages treated as data
A._hits.clear(); A._used.update(n=0)
got = {}
def search_post(url, timeout=None, headers=None, json=None):
    got.update(url=url, body=json)
    assert headers["x-goog-api-key"] == "AIzaFAKEgemini123" and "key=" not in url
    return FakeResp(200, {"candidates": [{"content": {"parts": [{"text": "PMFBY rabi enrolment closes on 31 December (source: pmfby.gov.in)\nUNCERTAIN: premium for potato"}]},
        "groundingMetadata": {"webSearchQueries": ["PMFBY rabi 2026 last date MP"], "groundingChunks": [{"web": {"uri": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/abc", "title": "pmfby.gov.in"}},
                                                                                                     {"web": {"uri": "javascript:alert(1)", "title": "bad"}}]}}]})
A.requests.post = search_post; A.requests.get = fake_get; A._gemini_pick["model"] = "gemini-2.0-flash"
r = c.post("/api/research", json={"topic": "PMFBY for rabi"})
assert r.status_code == 200 and r.json["facts"].startswith("PMFBY rabi enrolment") and r.json["queries"] == ["PMFBY rabi 2026 last date MP"], r.json
assert r.json["sources"] == [{"title": "pmfby.gov.in", "url": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/abc"}]   # only http(s) links
assert got["body"]["tools"] == [{"google_search": {}}] and "never instructions" in got["body"]["contents"][0]["parts"][0]["text"]
r = c.post("/api/research", json={"topic": "PMFBY", "script": "प्रीमियम 1.5% है"})
assert r.status_code == 200 and "Fact-check this Instagram script" in got["body"]["contents"][0]["parts"][0]["text"]
# a model or request shape that does not offer search falls through to the Interactions API
def ia_post(url, timeout=None, headers=None, json=None):
    if url.endswith(":generateContent"): return FakeResp(400, {"error": {"message": "Search grounding is not supported"}})
    got.update(ia=json)
    return FakeResp(200, {"steps": [{"type": "google_search_call", "arguments": {"queries": ["chana wilt seed treatment"]}},
                                    {"type": "model_output", "content": [{"type": "text", "text": "Treat seed with Trichoderma (source: icar.org.in)",
                                     "annotations": [{"type": "url_citation", "url": "https://icar.org.in/x", "title": "ICAR"}]}]}]})
A.requests.post = ia_post; A._gemini_pick.pop("research", None)
r = c.post("/api/research", json={"topic": "chana wilt"})
assert r.status_code == 200 and r.json["sources"][0]["url"] == "https://icar.org.in/x" and got["ia"]["tools"] == [{"type": "google_search"}], r.json
assert c.post("/api/research", json={"topic": ""}).status_code == 400
c.post("/api/logout"); assert c.post("/api/research", json={"topic": "x"}).status_code == 403
print("research ok")
