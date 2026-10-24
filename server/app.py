"""Kisan Desk server: serves the page, a small JSON document API, a daily-refresh import endpoint and the Claude proxy.

Environment (set on the host, never in files):
  DATABASE_URL     Postgres URL (Neon/Supabase free tier). Falls back to a local SQLite file for testing only.
  SECRET_KEY       long random string, signs the sign-in cookie
  ADMIN_PASSWORD   team password for sign-in (writes, private numbers, Claude buttons)
  IMPORT_TOKEN     long random string, used by the scheduled refresh to post data
  ANTHROPIC_API_KEY  optional; enables the Claude buttons for signed-in team members
  CLAUDE_MODEL / CLAUDE_MODEL_QUICK  optional model ids
"""
import base64, glob, hashlib, hmac, io, json, os, re, sys, time, wave, collections, datetime as dt
import requests
from flask import Flask, jsonify, request, session, send_from_directory, abort, make_response
import store, importer, refresher, calendar_xlsx, autodraft

HERE = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__, static_folder=None)
app.secret_key = os.environ.get("SECRET_KEY") or os.urandom(32)
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=bool(os.environ.get("RENDER") or os.environ.get("FORCE_HTTPS")),
                  MAX_CONTENT_LENGTH=4 * 1024 * 1024, PERMANENT_SESSION_LIFETIME=60 * 60 * 24 * 14)
store.init()

def _log(what, e):
    print("seed: %s skipped (%s: %s)" % (what, type(e).__name__, str(e)[:120]), file=sys.stderr)

# Decided before any seeding below adds data: an existing database (made before the "_seeded" records) vs a new one.
EXISTING_DB = bool(store.all_docs("ideas", None, False, 1) or store.all_docs("schemes", None, False, 1))

def seed_once():
    """First start only: copy the schemes, ideas and logged posts that were saved before the move to this server.
    Marked done in the database, so emptying those collections later never brings the old seed back."""
    path = os.path.join(HERE, "seed.json")
    if store.get("_seeded", "once"):
        return
    if os.path.exists(path) and not store.all_docs("schemes", None, False, 1) and not store.all_docs("ideas", None, False, 1):
        try:  # two workers can seed at the same moment; if one loses the race, the other already did the job
            for coll, docs in json.load(open(path, encoding="utf-8")).items():
                for id, d in docs.items():
                    if coll in COLLS and ID_RE.match(id) and isinstance(d, dict):
                        store.put(coll, id, d)
        except Exception as e:
            _log("seed.json", e)
    store.put("_seeded", "once", {"at": time.time()})

COLLS = {"news", "schemes", "ideas", "reels", "queries", "clusters", "snapshots", "press", "meta", "scripts", "feedback", "style", "calendar", "series"}
# hidden from the public: snapshots, the team's scripts, remembered feedback and the learned style notes
PRIVATE_COLLS = {"snapshots", "scripts", "feedback", "style", "calendar", "series"}
PRIVATE_DOCS = {("meta", "own")}       # hidden from the public
ID_RE = re.compile(r"^[\w.-]{1,100}$")
seed_once()

def _seeded(kind, keys):
    """File entries loaded on an earlier start, so an item deleted on the page is not loaded again on the next deploy.
    On a database that existed before these records, everything in the files counts as loaded (an item missing there
    was deleted on the page); on a new database nothing does."""
    doc = store.get("_seeded", kind)
    if doc is None:
        doc = {"keys": sorted(keys) if EXISTING_DB else []}
        store.put("_seeded", kind, doc)
    return set(doc["keys"])

def _mark(kind, keys):
    doc = store.get("_seeded", kind) or {"keys": []}
    new = sorted(set(doc["keys"]) | set(keys))
    if new != doc["keys"]:
        store.put("_seeded", kind, {"keys": new})

def seed_press(folder=os.path.join(HERE, "..", "data", "press")):
    """Loads each weekly issue kept in data/press that was not loaded before. Issues read in Claude Code are committed
    there, so a push (and Render's redeploy) is all it takes to add one, with no API key on the server."""
    paths = sorted(glob.glob(os.path.join(folder, "krishakdoot_*.json")))
    done, loaded = _seeded("press", [os.path.basename(p) for p in paths]), []
    for path in paths:
        name = os.path.basename(path)
        if name in done:
            continue
        try:
            doc = json.load(open(path, encoding="utf-8"))
            if store.get("press", str(doc.get("issue_date", ""))) is None:
                importer.import_data(doc)
            loaded.append(name)
        except Exception as e:
            _log(name, e)
    _mark("press", loaded)
seed_press()


def seed_schemes(folder=os.path.join(HERE, "..", "data", "schemes")):
    """Scheme updates written in Claude Code (data/schemes/schemes_<date>.json, {"schemes": {id: fields}}), e.g. a
    deadline extension found in an official notice. The page cannot edit schemes, so these files are the record: each
    entry is merged into the stored scheme once (recognised by its content), and a later file or a changed entry wins."""
    doc = store.get("_seeded", "schemes") or {"keys": []}
    done, loaded = set(doc.get("keys", [])), []
    for path in sorted(glob.glob(os.path.join(folder, "schemes_*.json"))):
        try:
            entries = json.load(open(path, encoding="utf-8")).get("schemes", {})
        except Exception as e:
            _log(os.path.basename(path), e)
            continue
        for id, d in entries.items():
            if not (ID_RE.match(id) and isinstance(d, dict)):
                continue
            key = "%s:%s:%s" % (os.path.basename(path), id, hashlib.sha1(json.dumps(d, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12])
            if key in done:
                continue
            if store.get("schemes", id) is None and not d.get("name"):   # an update for a scheme this desk does not have
                continue
            store.put("schemes", id, d, merge=True)
            loaded.append(key)
    if loaded:
        store.put("_seeded", "schemes", {"keys": sorted(done | set(loaded))})
seed_schemes()

def seed_calendar(folder=os.path.join(HERE, "..", "data", "calendar")):
    """Calendar entries committed in data/calendar (read from the team's Excel file). Each entry is added once; an entry
    the team changed or deleted on the page stays that way on the next deploy."""
    entries = []
    for path in sorted(glob.glob(os.path.join(folder, "calendar_*.json"))):
        try:
            entries += [e for e in json.load(open(path, encoding="utf-8")).get("entries", [])
                        if isinstance(e, dict) and e.get("date") and e.get("topic")]
        except Exception as e:
            _log(os.path.basename(path), e)
    ids = [calendar_xlsx.entry_id(e["date"], e["topic"]) for e in entries]
    done = set((store.get("_seeded", "calendar") or {"keys": []})["keys"])   # new kind: nothing counts as loaded yet
    for id, e in zip(ids, entries):
        if id not in done and store.get("calendar", id) is None:
            store.put("calendar", id, e)
    _mark("calendar", ids)
seed_calendar()

_hits = collections.defaultdict(list)
def limited(key, n, per):
    now = time.time(); h = [t for t in _hits[key] if now - t < per]; _hits[key] = h
    if len(_hits) > 5000:   # forget idle keys so made-up addresses can't grow this forever
        for k in [k for k, v in _hits.items() if not v or now - v[-1] > 3600]:
            del _hits[k]
    if len(h) >= n:
        return True
    h.append(now); return False

def ip():
    # Render's proxy appends the caller's real address as the LAST entry; earlier entries are whatever the caller sent.
    hops = [p.strip() for p in request.headers.get("X-Forwarded-For", "").split(",") if p.strip()]
    return hops[-1] if hops else (request.remote_addr or "")

def is_admin():
    return bool(session.get("admin"))

def need_admin():
    if not is_admin():
        abort(make_response(jsonify(error="sign-in required"), 403))

def clean_doc(coll, id, data):
    if not isinstance(data, dict):
        abort(make_response(jsonify(error="object expected"), 400))
    if len(json.dumps(data, ensure_ascii=False)) > 250_000:
        abort(make_response(jsonify(error="too large"), 413))
    return data

@app.after_request
def headers(r):
    r.headers["X-Content-Type-Options"] = "nosniff"; r.headers["Referrer-Policy"] = "same-origin"; r.headers["X-Frame-Options"] = "SAMEORIGIN"
    if request.path.startswith("/api/"):
        r.headers["Cache-Control"] = "no-store"
    return r

@app.get("/")
def index():
    # always revalidated: after an update every browser gets the new page at once (the version-stamped shim.js may be cached)
    r = send_from_directory(os.path.join(HERE, "static"), "index.html", max_age=0)
    r.headers["Cache-Control"] = "no-cache, must-revalidate"
    return r

@app.get("/shim.js")
def shim():
    return send_from_directory(os.path.join(HERE, "static"), "shim.js", max_age=86400)   # its URL changes with its content

@app.get("/favicon.ico")
def favicon():
    return "", 204

@app.get("/healthz")
def healthz():
    return "ok"

@app.get("/api/me")
def me():
    return jsonify(admin=is_admin(), claude=bool(_ai_provider()) and is_admin())

@app.post("/api/login")
def login():
    # per address, plus a cap for everyone together so rotating or faked addresses can't brute-force the password
    if limited("login:" + ip(), 6, 300) or limited("login:all", 40, 3600):
        return jsonify(error="too many tries, wait a few minutes"), 429
    pw = os.environ.get("ADMIN_PASSWORD", "")
    given = (request.get_json(silent=True) or {}).get("password", "")
    if pw and isinstance(given, str) and hmac.compare_digest(given.encode(), pw.encode()):
        session.permanent = True; session["admin"] = True
        return jsonify(ok=True)
    return jsonify(error="wrong password"), 401

@app.post("/api/logout")
def logout():
    session.clear(); return jsonify(ok=True)

def visible(coll, id, data):
    if is_admin():
        return True
    if coll in PRIVATE_COLLS or (coll, id) in PRIVATE_DOCS:
        return False
    if coll == "reels" and data.get("own"):
        return False
    return True

@app.get("/api/col/<coll>")
def list_col(coll):
    if coll not in COLLS:
        abort(404)
    order = request.args.get("orderBy"); order = order if order and re.match(r"^\w{1,30}$", order) else None
    try:
        limit = max(1, min(int(request.args.get("limit", 500)), 500))
    except ValueError:
        limit = 500
    docs = [d for d in store.all_docs(coll, order, request.args.get("dir") == "desc", 1000) if visible(coll, d["id"], d["data"])][:limit]
    return jsonify(docs=docs)

@app.get("/api/doc/<coll>/<id>")
def get_doc(coll, id):
    if coll not in COLLS or not ID_RE.match(id):
        abort(404)
    d = store.get(coll, id)
    if d is None or not visible(coll, id, d):
        return jsonify(exists=False, data=None)
    return jsonify(exists=True, data=d)

@app.put("/api/doc/<coll>/<id>")
def set_doc(coll, id):
    need_admin()
    if coll not in COLLS or not ID_RE.match(id):
        abort(404)
    store.put(coll, id, clean_doc(coll, id, request.get_json(silent=True))); return jsonify(ok=True)

@app.patch("/api/doc/<coll>/<id>")
def update_doc(coll, id):
    need_admin()
    if coll not in COLLS or not ID_RE.match(id):
        abort(404)
    if store.get(coll, id) is None:
        return jsonify(error="not found"), 404
    store.put(coll, id, clean_doc(coll, id, request.get_json(silent=True)), merge=True); return jsonify(ok=True)

@app.delete("/api/doc/<coll>/<id>")
def del_doc(coll, id):
    need_admin()
    if coll not in COLLS or not ID_RE.match(id):
        abort(404)
    store.delete(coll, id); return jsonify(ok=True)

@app.post("/api/col/<coll>")
def add_doc(coll):
    need_admin()
    if coll not in COLLS:
        abort(404)
    id = store.new_id(); store.put(coll, id, clean_doc(coll, id, request.get_json(silent=True))); return jsonify(id=id)

def token_ok():
    tok = os.environ.get("IMPORT_TOKEN", "")
    got = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    return bool(tok) and len(tok) >= 20 and hmac.compare_digest(got.encode(), tok.encode())

@app.post("/api/import")
def do_import():
    if not token_ok() and not is_admin():
        return jsonify(error="not allowed"), 403
    try:
        res = importer.import_data(request.get_json(silent=True))
    except ValueError as e:
        return jsonify(error=str(e)), 400
    return jsonify(ok=True, imported=res)

@app.post("/api/calendar/parse")
def calendar_parse():
    """Reads an uploaded .xlsx calendar and returns its entries; the page shows them and saves them."""
    need_admin()
    if limited("cal:" + ip(), 20, 3600):
        return jsonify(error="too many uploads, try again later"), 429
    try:
        res = calendar_xlsx.parse(request.get_data(cache=False))
    except ValueError as e:
        return jsonify(error=str(e)), 400
    except Exception as e:
        _log("calendar upload", e)
        return jsonify(error="could not read this file"), 400
    for e in res["entries"]:
        e["id"] = calendar_xlsx.entry_id(e["date"], e["topic"])
    return jsonify(res)

@app.get("/api/refresh")
def refresh_status():
    st = dict(refresher.status()); st.pop("t0", None)
    return jsonify(st)

@app.post("/api/refresh")
def refresh_start():
    if not is_admin() and not token_ok():
        return jsonify(error="sign-in required"), 403
    accepted = refresher.start(scheduled=not is_admin())   # the token caller is the 9 AM run: no paid Google lookup
    st = dict(refresher.status()); st.pop("t0", None)
    return jsonify(accepted=accepted, **st), 202

@app.get("/api/prev")
def prev():
    """Lets the scheduled refresh see yesterday's queries (for 'new' flags) and which weekly PDFs were already read."""
    if not token_ok():
        return jsonify(error="not allowed"), 403
    return jsonify(queries=[d["data"] for d in store.all_docs("queries")],
                   press=[{"issue_date": d["data"].get("issue_date"), "pdf_sha": d["data"].get("pdf_sha", "")} for d in store.all_docs("press")])

_used = {"day": "", "n": 0}
def _ai_provider():
    """The first AI that is set up: Sarvam (SARVAM_API_KEY), then Gemini (GEMINI_API_KEY), then Claude. "" if none.
    /api/sample tries them in this order and falls back to the next when one fails."""
    return ("sarvam" if os.environ.get("SARVAM_API_KEY") else "gemini" if os.environ.get("GEMINI_API_KEY")
            else "claude" if os.environ.get("ANTHROPIC_API_KEY") else "")

SARVAM = "https://api.sarvam.ai"

def _sarvam_err(r, what):
    try:
        j = r.json()
        msg = str(((j.get("error") or {}).get("message") if isinstance(j.get("error"), dict) else j.get("error") or j.get("message") or j.get("detail")) or "")
    except (ValueError, AttributeError):
        msg = ""
    msg = msg[:200].replace(os.environ.get("SARVAM_API_KEY", "\0"), "***")
    if r.status_code in (401, 403):
        return "Sarvam refused the key (%d)%s; check SARVAM_API_KEY on the server" % (r.status_code, ": " + msg if msg else "")
    if r.status_code == 429:
        return "Sarvam's limit or credits are used up for now%s" % (": " + msg if msg else "")
    return "Sarvam %s returned an error (%d)%s" % (what, r.status_code, ": " + msg if msg else "")

def _sarvam(prompt, quick, system=""):
    """Sarvam's chat model (sarvam-105b, Indian languages). Key in the api-subscription-key header.
    Reasoning is OFF by default (SARVAM_REASONING unset): with it on, the hidden reasoning used the whole token budget on
    our long prompt and no script came back ("no text (length)"). If the answer is still cut off with no text, it retries
    once with a larger budget. Any <think> block is removed."""
    model = os.environ.get("SARVAM_MODEL", "sarvam-105b")
    effort = os.environ.get("SARVAM_REASONING") or None   # None is sent as null = no reasoning
    want_json = "ONLY JSON" in prompt   # our prompts that expect JSON say so; ask Sarvam for valid JSON then
    t0 = time.time()
    for budget in ((3000 if quick else 4096), 8192):
        left = AI_DEADLINE - (time.time() - t0)
        if left < 20:
            break
        msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        body = {"model": model, "messages": msgs, "temperature": 0.7,
                "max_tokens": budget, "reasoning_effort": effort}
        if want_json:
            body["response_format"] = {"type": "json_object"}
        try:
            r = requests.post(SARVAM + "/v1/chat/completions", timeout=(10, min(AI_TRY + 15, left)), json=body,
                              headers={"api-subscription-key": os.environ["SARVAM_API_KEY"], "content-type": "application/json"})
            if r.status_code == 400 and want_json and "response_format" in r.text:   # option not accepted: once without it
                want_json = False; body.pop("response_format", None)
                r = requests.post(SARVAM + "/v1/chat/completions", timeout=(10, min(AI_TRY + 15, left)), json=body,
                                  headers={"api-subscription-key": os.environ["SARVAM_API_KEY"], "content-type": "application/json"})
        except requests.RequestException as e:
            return None, "Sarvam did not answer in time (%s)" % type(e).__name__
        if r.status_code != 200:
            return None, _sarvam_err(r, "writing")
        try:
            ch = (r.json().get("choices") or [{}])[0]
        except (ValueError, AttributeError):
            return None, "Sarvam sent an unreadable reply"
        text = re.sub(r"(?s)<think>.*?</think>", "", str((ch.get("message") or {}).get("content") or "")).strip()
        if text:
            return {"text": text, "truncated": ch.get("finish_reason") == "length"}, None
        if ch.get("finish_reason") != "length":
            return None, "Sarvam gave no text (%s)" % (ch.get("finish_reason") or "empty answer")
        effort = None   # ran out of room before writing: no reasoning, bigger budget, once
    return None, "Sarvam gave no text (length): it ran out of room before writing"

def _sarvam_tts(text):
    """Sarvam Bulbul text to speech in Hindi. Returns (wav bytes, None) or (None, error message)."""
    body = {"text": " ".join(l.strip() for l in text.splitlines() if l.strip())[:2500], "language_code": "hi-IN",
            "model": os.environ.get("SARVAM_TTS_MODEL", "bulbul:v3"), "speaker": os.environ.get("SARVAM_VOICE", "shubh"),
            "pace": float(os.environ.get("SARVAM_PACE", "1.1")), "speech_sample_rate": 24000, "output_audio_codec": "wav"}
    try:
        r = requests.post(SARVAM + "/text-to-speech", timeout=(10, 60), json=body,
                          headers={"api-subscription-key": os.environ["SARVAM_API_KEY"], "content-type": "application/json"})
    except requests.RequestException as e:
        return None, "Sarvam voice did not answer in time (%s)" % type(e).__name__
    if r.status_code != 200:
        return None, _sarvam_err(r, "voice")
    try:
        audio = base64.b64decode((r.json().get("audios") or [""])[0])
    except (ValueError, AttributeError, TypeError):
        return None, "Sarvam voice sent an unreadable reply"
    if not audio:
        return None, "Sarvam voice sent no audio"
    try:   # clean the ending the same way as Gemini's audio (16-bit mono WAV)
        w = wave.open(io.BytesIO(audio))
        if w.getsampwidth() == 2 and w.getnchannels() == 1:
            return _wav(w.readframes(w.getnframes()), w.getframerate()), None
    except (wave.Error, EOFError):
        pass
    return audio, None

_gemini_pick = {}

def _next_pacific_midnight(now=None):
    """Google resets free daily limits at midnight US Pacific time. US daylight time runs from 2 am on the second Sunday
    of March to 2 am on the first Sunday of November (UTC-7), otherwise UTC-8. Returns the next reset in India time."""
    now = now or dt.datetime.now(dt.timezone.utc)
    def sunday(year, month, nth):
        d = dt.date(year, month, 1)
        return d + dt.timedelta(days=(6 - d.weekday()) % 7 + 7 * (nth - 1))
    def offset(day):   # Pacific offset in force at the midnight that starts `day`
        return -7 if sunday(day.year, 3, 2) < day <= sunday(day.year, 11, 1) else -8
    ist = dt.timezone(dt.timedelta(hours=5, minutes=30))
    local_day = (now + dt.timedelta(hours=offset(now.date()))).date()
    nxt = local_day + dt.timedelta(days=1)
    reset = dt.datetime(nxt.year, nxt.month, nxt.day, tzinfo=dt.timezone(dt.timedelta(hours=offset(nxt))))
    return reset.astimezone(ist), reset - now

def _quota_msg(r, what="Gemini"):
    """Turns Google's 429 into a plain message: per-minute or per-day limit, and how long to wait if Google says."""
    try:
        j = r.json()
        err = (j.get("error") if isinstance(j, dict) else None) or {}
    except ValueError:
        err = {}
    text = json.dumps(err).lower()
    wait = re.search(r'"retrydelay": "(\d+)', text)
    if "perday" in text or "per_day" in text or "per day" in text:
        when, left = _next_pacific_midnight()
        h, m = divmod(int(left.total_seconds()) // 60, 60)
        return ("the free %s limit for today is used up. Google resets it every day at midnight US Pacific time: next reset "
                "%s India time (in %d h %02d min). For more, turn on billing for the Google Cloud project."
                % (what, when.strftime("%a %d %b, %I:%M %p").replace(" 0", " "), h, m))
    return "the free %s per-minute limit is reached; wait %s and try again." % (what, ("%s seconds" % wait.group(1)) if wait else "a minute")


def _gemini_candidates():
    """Flash models this key lists that can generate text, best first: stable before preview, full before lite,
    then the newest version. Listed is not always allowed (some are gated per key), so callers try them in order."""
    try:
        r = requests.get("https://generativelanguage.googleapis.com/v1beta/models", timeout=30, params={"pageSize": 200},
                         headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]})
        models = r.json().get("models", []) if r.status_code == 200 else []
    except (requests.RequestException, ValueError):
        models = []
    names = [m["name"].split("/", 1)[-1] for m in models
             if "generateContent" in m.get("supportedGenerationMethods", []) and "flash" in m.get("name", "")
             and not re.search(r"image|tts|audio|live|embedding|thinking", m.get("name", ""))]
    def rank(n):
        v = re.search(r"gemini-(\d+(?:\.\d+)?)", n)
        return ("preview" not in n and "exp" not in n, "lite" not in n, float(v.group(1)) if v else 0, n.endswith("latest"))
    out = sorted(set(names), key=rank, reverse=True)
    return out + [m for m in ("gemini-flash-latest", "gemini-flash-lite-latest") if m not in out]

AI_DEADLINE = 120   # whole request, under gunicorn's 150 s
AI_TRY = 45         # one model; a slow or unreachable one is skipped for the next

def _gemini_call(model, prompt, quick, timeout=AI_TRY, system=""):
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"maxOutputTokens": 3000 if quick else 4096, "temperature": 0.8}}
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    return requests.post("https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % model, timeout=(10, timeout),
                         headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"], "content-type": "application/json"}, json=body)

def _gemini(prompt, quick, system=""):
    """Google Gemini generateContent. The key goes in a header, never the URL, so it cannot end up in a log line.
    Model: GEMINI_MODEL if set; otherwise the model that last worked, else the listed candidates in order, skipping any
    the key may not use (403 permission or 404), and the first one that answers is remembered."""
    fixed = os.environ.get("GEMINI_MODEL_QUICK" if quick else "GEMINI_MODEL") or os.environ.get("GEMINI_MODEL")
    def tries():   # the model list is only fetched when there is no remembered model, or it stopped working
        if fixed:
            yield fixed
            for m in [m for m in _gemini_candidates() if m != fixed][:3]:   # only reached if the fixed model is busy
                yield m
            return
        known = _gemini_pick.get("model")
        if known:
            yield known
        for m in [m for m in _gemini_candidates() if m != known][:4]:
            yield m
    last, limited_by, slow, t0 = None, None, None, time.time()
    for model in tries():
        left = AI_DEADLINE - (time.time() - t0)
        if left < 15:   # not enough time for another try before the server would cut the request
            break
        if not re.match(r"^[\w.-]{1,60}$", model):
            continue
        try:
            r = _gemini_call(model, prompt, quick, timeout=min(AI_TRY, left), system=system)
        except requests.RequestException as e:   # slow or unreachable: try the next model
            slow = slow or type(e).__name__
            continue
        if r.status_code == 429:   # free limits are per model: another model usually still has allowance
            limited_by = limited_by or r
            if _gemini_pick.get("model") == model:
                _gemini_pick.pop("model", None)
            continue
        if r.status_code == 200:
            if not fixed:
                _gemini_pick["model"] = model
            try:
                j = r.json()
            except ValueError:
                return None, "the AI service sent an unreadable reply; try again"
            cand = ((j.get("candidates") if isinstance(j, dict) else None) or [{}])[0]
            text = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", []) if not p.get("thought"))
            if not text.strip():
                why = cand.get("finishReason") or ((j.get("promptFeedback") or {}).get("blockReason") if isinstance(j, dict) else "") or "empty answer"
                return None, "the AI gave no text (%s); try rewording the topic" % why
            return {"text": text, "truncated": cand.get("finishReason") == "MAX_TOKENS"}, None
        try:   # Google's own reason; never contains the key, blanked anyway
            why = str((r.json().get("error") or {}).get("message", ""))[:220].replace(os.environ["GEMINI_API_KEY"], "***")
        except ValueError:
            why = ""
        last = (model, r.status_code, why)
        busy = r.status_code in (500, 502, 503, 504)   # overloaded or a hiccup on Google's side: another model may answer
        if _gemini_pick.get("model") == model and not busy:
            _gemini_pick.pop("model", None)            # refused for good; a busy model stays remembered for next time
        model_specific = busy or r.status_code == 404 or (r.status_code == 403 and "denied access" not in why and "has not been used" not in why)
        if (fixed and not busy) or not model_specific:   # a project-wide refusal will not change with another model
            break
    if not last:
        if limited_by:
            return None, _quota_msg(limited_by)
        if slow:
            return None, "Gemini did not answer in time (%s); Google is probably busy. Wait a minute and try again." % slow
        return None, "no Gemini model is available for this key"
    model, code, why = last
    if code in (500, 502, 503, 504):
        return None, "Gemini is overloaded right now (every model tried was busy). Wait a minute and try again."
    hint = "; remove GEMINI_MODEL on the server to let it choose" if fixed and code in (403, 404) else ""
    return None, "Gemini refused the request (%d, model %s)%s%s" % (code, model, ": " + why if why else "", hint)

_tts_pick = {}

def _tts_candidates():
    """Gemini speech models this key lists (names with "tts"), stable before preview, newest first."""
    try:
        r = requests.get("https://generativelanguage.googleapis.com/v1beta/models", timeout=30, params={"pageSize": 200},
                         headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]})
        models = r.json().get("models", []) if r.status_code == 200 else []
    except (requests.RequestException, ValueError):
        models = []
    names = [m["name"].split("/", 1)[-1] for m in models if "tts" in m.get("name", "") and "generateContent" in m.get("supportedGenerationMethods", [])]
    def rank(n):
        v = re.search(r"gemini-(\d+(?:\.\d+)?)", n)
        return ("preview" not in n, "flash" in n, float(v.group(1)) if v else 0)
    return sorted(set(names), key=rank, reverse=True)

def _smooth(pcm, rate):
    """16-bit mono PCM from the speech model, cleaned for playback:
    - lowers the level if it clips (clipping sounds harsh), peak about -3 dB;
    - cuts the tail after the last spoken part (the model often ends with a short glitch that sounds like a crack);
    - fades in 15 ms and out 200 ms, then adds 300 ms of silence."""
    import array
    pcm = pcm[: len(pcm) - len(pcm) % 2]
    a = array.array("h"); a.frombytes(pcm)
    if sys.byteorder == "big":
        a.byteswap()
    if not a:
        return pcm
    peak = max(abs(x) for x in a)
    if peak > 23000:
        g = 23000 / peak
        a = array.array("h", (int(x * g) for x in a))
    win = max(1, rate // 50)   # 20 ms windows
    rms = [(sum(x * x for x in a[k:k + win]) / len(a[k:k + win])) ** 0.5 for k in range(0, len(a), win)]
    speech = max(rms) * 0.12 if rms else 0
    # the last stretch of at least 120 ms of speech-level sound is the end of the voice; a short blip after it is not
    end = len(rms)
    run = 0
    for k in range(len(rms) - 1, -1, -1):
        run = run + 1 if rms[k] >= speech else 0
        if run >= 6:
            end = k + run
            break
    cut = min(len(a), end * win + rate * 15 // 100)   # keep 150 ms after the last word
    a = a[:cut]
    n_in, n_out = min(len(a), rate * 15 // 1000), min(len(a), rate // 5)
    for k in range(n_in):
        a[k] = int(a[k] * k / n_in)
    for k in range(n_out):
        q = len(a) - n_out + k
        a[q] = int(a[q] * ((n_out - k) / n_out) ** 2)
    a.extend([0] * (rate * 3 // 10))
    if sys.byteorder == "big":
        a.byteswap()
    return a.tobytes()

def _wav(pcm, rate=24000):
    pcm = _smooth(pcm, rate)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(pcm)
    return buf.getvalue()

@app.post("/api/tts")
def tts():
    """Reads a script aloud with a Gemini speech model (same free key). Returns audio/wav. Team sign-in only."""
    need_admin()
    if not (os.environ.get("SARVAM_API_KEY") or os.environ.get("GEMINI_API_KEY")):
        return jsonify(error="natural voice needs SARVAM_API_KEY or GEMINI_API_KEY on the server"), 503
    if limited("tts:" + ip(), 10, 300):
        return jsonify(error="slow down"), 429
    text = (request.get_json(silent=True) or {}).get("text")
    if not isinstance(text, str) or not text.strip() or len(text) > 2500:
        return jsonify(error="text missing or too long"), 400
    sarvam_err = None
    if os.environ.get("SARVAM_API_KEY"):   # Sarvam's Bulbul first: made for Indian voices
        audio, sarvam_err = _sarvam_tts(text)
        if audio:
            resp = make_response(audio); resp.headers["Content-Type"] = "audio/wav"; resp.headers["X-Voice-Provider"] = "sarvam"
            return resp
        print("sarvam voice failed: %s" % sarvam_err, file=sys.stderr, flush=True)
        if not os.environ.get("GEMINI_API_KEY"):
            return jsonify(error=sarvam_err), 502
    # Short style cue in the documented "Say ...: <text>" form, so the model speaks only the script, not the instruction.
    say = ("Say in Hindi, warm and friendly like a young person from a Madhya Pradesh village talking to neighbours: brisk "
           "natural pace, lively but gentle, soft voice, not loud: " + " ".join(l.strip() for l in text.splitlines() if l.strip()))
    known = _tts_pick.get("model")
    def names():   # remembered model first; the list is only fetched if that one is missing or fails
        if known:
            yield known
        for m in [m for m in _tts_candidates() if m != known][:3]:
            yield m
    limited_by = None
    last = "no speech model is available for this key"
    t0 = time.time()
    def speak(model, lang=True):
        sc = {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": os.environ.get("GEMINI_VOICE", "Sulafat")}}}
        if lang:
            sc["languageCode"] = "hi-IN"   # Hindi stated outright, so the voice does not guess the language
        return requests.post("https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % model,
                             timeout=(10, max(10, min(60, AI_DEADLINE - (time.time() - t0)))),
                             headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"], "content-type": "application/json"},
                             json={"contents": [{"parts": [{"text": say}]}],
                                   "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": sc}})
    for model in names():
        try:
            r = speak(model)
            if r.status_code == 400 and "language" in r.text.lower():   # a model that does not take the setting: once without it
                r = speak(model, lang=False)
        except requests.RequestException as e:   # slow or unreachable: try the next voice model if there is time
            last = "the voice service did not answer in time (%s); Google is probably busy, try again in a minute" % type(e).__name__
            if AI_DEADLINE - (time.time() - t0) < 20:
                break
            continue
        if r.status_code == 429:   # per-model limit: try the next voice model
            limited_by = limited_by or r
            if _tts_pick.get("model") == model:
                _tts_pick.pop("model", None)
            continue
        if r.status_code == 200:
            try:
                parts = (((r.json().get("candidates") or [{}])[0].get("content") or {}).get("parts") or [])
            except (ValueError, AttributeError):
                parts = []
            data = next((p["inlineData"] for p in parts if p.get("inlineData", {}).get("data")), None)
            if not data:
                last = "the voice service sent no audio"
                continue
            _tts_pick["model"] = model
            rate = int((re.search(r"rate=(\d+)", data.get("mimeType", "")) or [0, 24000])[1])
            resp = make_response(_wav(base64.b64decode(data["data"]), rate))
            resp.headers["Content-Type"] = "audio/wav"; resp.headers["X-Voice-Provider"] = "gemini"
            if sarvam_err:
                resp.headers["X-Fallback-Reason"] = re.sub(r"[^\x20-\x7e]", "?", sarvam_err)[:200]
            return resp
        try:
            why = str((r.json().get("error") or {}).get("message", ""))[:200].replace(os.environ["GEMINI_API_KEY"], "***")
        except ValueError:
            why = ""
        last = "voice model %s refused (%d)%s" % (model, r.status_code, ": " + why if why else "")
        if _tts_pick.get("model") == model:
            _tts_pick.pop("model", None)
        if r.status_code not in (403, 404, 500, 502, 503, 504) or "denied access" in why:
            break
    if limited_by is not None and last == "no speech model is available for this key":
        return jsonify(error=_quota_msg(limited_by, "voice")), 429
    return jsonify(error=last), 502

def _ai_budget():
    """One more AI call allowed today? The page and the overnight drafts share SAMPLE_DAILY_LIMIT (resets at midnight India time)."""
    day = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).strftime("%Y-%m-%d")
    if _used["day"] != day:
        _used.update(day=day, n=0)
    if _used["n"] >= int(os.environ.get("SAMPLE_DAILY_LIMIT", "150")):
        return False
    _used["n"] += 1
    return True

def ai_write(prompt, quick=False, system=""):
    """Sarvam first, then Gemini, then Claude; the first that answers wins. Returns (reply dict with provider, None)
    or (None, the reasons each one failed)."""
    errs = []
    if os.environ.get("SARVAM_API_KEY"):
        t_s = time.time()
        out, err = _sarvam(prompt, quick, system)
        if out:
            return dict(out, provider="sarvam"), None
        errs.append(err)
        print("sarvam failed after %.1fs: %s" % (time.time() - t_s, err), file=sys.stderr, flush=True)   # shows in Render's logs
    if os.environ.get("GEMINI_API_KEY"):
        out, err = _gemini(prompt, quick, system)
        if out:
            return dict(out, provider="gemini", fallback_reason=errs[0] if errs else ""), None
        errs.append(err)
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return None, " | ".join(e for e in errs if e) or "AI is not set up on this server"
    model = os.environ.get("CLAUDE_MODEL_QUICK", "claude-haiku-4-5") if quick else os.environ.get("CLAUDE_MODEL", "claude-sonnet-4-5")
    try:
        r = requests.post("https://api.anthropic.com/v1/messages", timeout=120,
                          headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01", "content-type": "application/json"},
                          json=dict({"model": model, "max_tokens": 1500 if quick else 2500, "messages": [{"role": "user", "content": prompt}]},
                                    **({"system": system} if system else {})))
    except requests.RequestException:
        return None, "Claude is not reachable right now"
    if r.status_code != 200:
        return None, "Claude returned an error (%d)" % r.status_code
    j = r.json()
    text = "".join(c.get("text", "") for c in j.get("content", []) if c.get("type") == "text")
    return {"text": text, "truncated": j.get("stop_reason") == "max_tokens", "provider": "claude"}, None

def _draft_ai(prompt, quick, system):
    if not _ai_budget():
        return None, "daily AI limit reached"
    return ai_write(prompt, quick, system)

def _after_refresh():
    """After a successful refresh: first drafts for today's and tomorrow's calendar topics (needs an AI key)."""
    if not _ai_provider():
        return ""
    refresher.progress("Writing first drafts for the calendar")
    return autodraft.run(_draft_ai)
refresher.AFTER.append(_after_refresh)

@app.post("/api/sample")
def sample():
    need_admin()
    if not _ai_provider():
        return jsonify(error="AI is not set up on this server"), 503
    if limited("sample:" + ip(), 20, 60):
        return jsonify(error="slow down"), 429
    b = request.get_json(silent=True) or {}
    prompt = b.get("prompt")
    if not isinstance(prompt, str) or not prompt or len(prompt) > 80_000:
        return jsonify(error="bad prompt"), 400
    quick = b.get("modelTier") == "quick"
    system = b.get("system") if isinstance(b.get("system"), str) else ""
    if len(system) > 20_000:
        return jsonify(error="system text too long"), 400
    if not _ai_budget():
        return jsonify(error="daily AI limit reached"), 429
    out, err = ai_write(prompt, quick, system)
    if out:
        return jsonify(out)
    return jsonify(error=err), 502

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "8000")))
