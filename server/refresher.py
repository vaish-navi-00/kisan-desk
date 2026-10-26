"""Runs the daily refresh inside the server, so the 'Refresh now' button needs nothing on anyone's computer.
It starts refresh.py (and the Krishak Jagat headlines job) as child processes, then imports their output the same way the nightly job does.
Progress lives in the database (meta/refresh_run) so both web workers show the same status."""
import glob, json, os, re, subprocess, sys, tempfile, threading, time, datetime as dt
import store, importer
from newstags import tag_of   # importer puts the project folder on the path

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
# YouTube lookups per refresh, biggest search groups first. About 100 quota units each (free quota: 10,000 a day),
# so two refreshes a day use about 8,000. The page's "not measured" note says the same number.
YT_MAX = 40
MAX_RUN = 25 * 60   # the refresh.py child; each later step has its own shorter timeout
STALE = 30 * 60     # no progress for this long means the server restarted mid-run (longer than any single step)

def _now():
    return dt.datetime.now(IST).isoformat(timespec="minutes")

def status():
    st = store.get("meta", "refresh_run") or {"state": "idle"}
    # judged by the last progress, not the start: a long run that is still moving is not "restarted"
    if st.get("state") == "running" and time.time() - st.get("beat", st.get("t0", 0)) > STALE:
        # the server restarted or went to sleep mid-run (Render's free plan does this), so the run will never finish
        st = dict(st, state="error", message="the server restarted before the refresh finished")
    return st

_local = threading.local()   # the run id of the run this thread belongs to

def _owns():
    """True while the lock still belongs to this thread's run (a newer run may have taken over a stale one)."""
    lock = store.get("_lock", "refresh") or {}
    return lock.get("run") == getattr(_local, "run", None)

def _set(**kw):
    if not _owns():
        return   # a newer run took over: this one must not overwrite its status or lock
    d = store.get("meta", "refresh_run") or {}
    d.update(kw, beat=time.time()); store.put("meta", "refresh_run", d)
    if d.get("state") == "running":
        store.put("_lock", "refresh", {"t": time.time(), "run": _local.run})   # keep the lock fresh while the run makes progress

AFTER = []   # steps the server adds (first drafts for the calendar); each returns a short note for the status line

def progress(message):
    _set(message=message)

def start(scheduled=False):
    """Starts one run. Two clicks (or two web workers) at once: the database lock lets only one through.
    scheduled: the 9 AM run, which leaves out the paid Google lookup (that stays a Refresh now choice)."""
    if status().get("state") == "running":
        return False
    lock = store.get("_lock", "refresh")
    if lock and time.time() - lock.get("t", 0) > STALE:
        store.delete("_lock", "refresh")   # left behind by a run the server killed
    run = os.urandom(6).hex()
    if not store.insert_new("_lock", "refresh", {"t": time.time(), "run": run}):
        return False
    t = time.time()
    store.put("meta", "refresh_run", {"state": "running", "t0": t, "beat": t, "started": _now(), "scheduled": scheduled, "run": run, "message": "Starting"})
    threading.Thread(target=_run, args=(scheduled, run), daemon=True).start()
    return True

def _env():
    keep = {k: os.environ[k] for k in ("PATH", "HOME", "LANG", "YOUTUBE_API_KEY", "IG_ACCESS_TOKEN") if k in os.environ}
    keep["PYTHONUNBUFFERED"] = "1"
    return keep

def _summary(stdout):
    keys = ("news:", "searches:", "clusters:", "youtube", "instagram:")
    return "; ".join(l.strip()[:90] for l in stdout.splitlines() if l.strip().startswith(keys))[:400]

def _serp(tmp):
    """Google results for the top searched questions, through Apify (about $0.09 a run). Refresh now always runs it; the
    9 AM run only once a week (see _serp_due), which the team asked for on 2026-10-26."""
    _set(message="Looking up what Google shows for the top questions")
    try:
        qf, out = os.path.join(tmp, "queries.json"), os.path.join(tmp, "serp.json")
        json.dump([d["data"] for d in store.all_docs("queries")], open(qf, "w", encoding="utf-8"), ensure_ascii=False)
        env = dict(_env(), APIFY_TOKEN=os.environ["APIFY_TOKEN"])   # only this child gets the token
        subprocess.run([sys.executable, os.path.join(ROOT, "jobs", "serp.py"), "--queries", qf, "--out", out], capture_output=True, text=True, timeout=330, env=env, cwd=ROOT)
        if os.path.exists(out):
            importer.import_data(json.load(open(out, encoding="utf-8")))
            return "; Google results added"
        return "; Google results could not be fetched this time"
    except Exception:
        return "; Google results skipped"

def _press(tmp):
    """Reads this week's Krishak Doot PDF with Gemini (or Claude), only when it is a PDF we have not read before (the job
    checks its fingerprint), so the daily run reads each weekly issue once."""
    _set(message="Reading the weekly Krishak Doot paper (a few minutes)")
    try:
        seen = os.path.join(tmp, "seen.json")
        json.dump({"press": [{"pdf_sha": d["data"].get("pdf_sha", "")} for d in store.all_docs("press")]}, open(seen, "w", encoding="utf-8"))
        env = _env()   # only this child gets the AI keys
        for k in ("GEMINI_API_KEY", "GEMINI_MODEL", "ANTHROPIC_API_KEY", "PRESS_MODEL"):
            if os.environ.get(k):
                env[k] = os.environ[k]
        p = subprocess.run([sys.executable, os.path.join(ROOT, "jobs", "press_krishakdoot.py"), "--out", tmp, "--seen", seen],
                           capture_output=True, text=True, timeout=900, env=env, cwd=ROOT)
        files = sorted(glob.glob(os.path.join(tmp, "krishakdoot_*.json")))
        if files:
            importer.import_data(json.load(open(files[-1], encoding="utf-8")))
            return "; new Krishak Doot issue added"
        if "already read" in p.stdout:
            return "; Krishak Doot unchanged"
        return "; Krishak Doot could not be read this time"
    except Exception:
        return "; Krishak Doot skipped"

def _questions():
    return {str(i.get("q", "")) for d in store.all_docs("queries") for i in (d["data"].get("items") or [])
            if isinstance(i, dict) and i.get("kind") == "question" and i.get("q")}

def _before():
    """What the desk held before this run, to tell the team what is new (meta/since, shown on Home)."""
    return {"news": {d["id"] for d in store.all_docs("news", None, False, 5000)}, "questions": _questions(),
            "press": {d["id"] for d in store.all_docs("press")}}

def _since(before):
    news = [d["data"] for d in store.all_docs("news", None, False, 5000) if d["id"] not in before["news"]]
    news.sort(key=lambda n: str(n.get("date") or n.get("added") or ""), reverse=True)
    qs = [q for q in sorted(_questions() - before["questions"]) if tag_of(q) != "not-farm"]   # farm questions only
    press = sorted(d["id"] for d in store.all_docs("press") if d["id"] not in before["press"])
    store.put("meta", "since", {"at": _now(), "news_n": len(news), "questions_n": len(qs), "press": press[:4], "questions": qs[:20],
                                "news": [{"title": n.get("title", ""), "source": n.get("source", ""), "url": n.get("url", ""), "tag": n.get("tag", "")} for n in news[:8]]})

SERP_EVERY = 7   # days between Google lookups in the 9 AM run

def _serp_due():
    """True when the stored Google results are a week old or missing. Judged by their age rather than a weekday, so a
    missed or failed morning is made up the next day instead of a week later."""
    d = str((store.get("meta", "serp") or {}).get("date") or "")
    try:
        age = (dt.datetime.now(IST).date() - dt.date.fromisoformat(d[:10])).days
    except ValueError:
        return True
    return age >= SERP_EVERY

YT_EVERY = 20 * 3600   # seconds between YouTube measurements (free quota 10,000 units a day, one run uses about 4,000)

def _yt_due():
    return time.time() - float((store.get("meta", "yt") or {}).get("at", 0)) >= YT_EVERY

def _failed_everywhere(stdout):
    """True when refresh.py reached none of its sources: no news, and every search request failed (it then keeps the
    previous searches, so their count alone does not show the failure)."""
    news = re.search(r"^news: (\d+) MP items", stdout, re.M)
    q = re.search(r"^searches: \d+ queries, (\d+) of (\d+) requests failed", stdout, re.M)
    no_news = bool(news) and news.group(1) == "0"
    no_queries = not q or (int(q.group(2)) > 0 and q.group(1) == q.group(2))
    return no_news and no_queries

def _run(scheduled=False, run=None):
    _local.run = run
    try:
        tmp = tempfile.mkdtemp(prefix="kd_")
        before = _before()
        prev = os.path.join(tmp, "prev.json")
        json.dump({"queries": [d["data"] for d in store.all_docs("queries")], "clusters": [d["data"] for d in store.all_docs("clusters")]},
                  open(prev, "w", encoding="utf-8"), ensure_ascii=False)
        cmd = [sys.executable, os.path.join(ROOT, "refresh.py"), "--out", tmp, "--prev", prev,
               "--skill-clusters", os.path.join(ROOT, "data", "skill_clusters")]
        if os.environ.get("KD_REFRESH_QUICK"):
            cmd.append("--quick")
        yt = os.environ.get("YOUTUBE_API_KEY") and _yt_due()
        if yt:   # at most once in 20 hours, so extra refreshes never use up the next morning's YouTube quota
            cmd += ["--yt", "--yt-max", str(YT_MAX)]
        if os.environ.get("IG_ACCESS_TOKEN"):
            cmd.append("--ig")
        _set(message="Collecting news and searches (a few minutes)")
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=MAX_RUN - 120, env=_env(), cwd=ROOT)
        files = sorted(glob.glob(os.path.join(tmp, "refresh_*.json")))
        if p.returncode != 0 or not files:
            raise RuntimeError("the refresh script did not finish")
        importer.import_data(json.load(open(files[-1], encoding="utf-8")))
        if yt and "youtube evidence:" in p.stdout:
            store.put("meta", "yt", {"at": time.time()})
        note = _summary(p.stdout)
        _set(message="Reading Krishak Jagat headlines")
        try:
            j = os.path.join(tmp, "jagat.json")
            subprocess.run([sys.executable, os.path.join(ROOT, "jobs", "jagat.py"), "--out", j], capture_output=True, text=True, timeout=300, env=_env(), cwd=ROOT)
            if os.path.exists(j):
                importer.import_data(json.load(open(j, encoding="utf-8")))
                note += "; Krishak Jagat headlines added"
            else:
                note += "; Krishak Jagat could not be read this time"
        except Exception:
            note += "; Krishak Jagat skipped"
        if os.environ.get("APIFY_TOKEN") and (not scheduled or _serp_due()):
            note += _serp(tmp)
        if os.environ.get("GEMINI_API_KEY") or os.environ.get("ANTHROPIC_API_KEY"):
            note += _press(tmp)
        if _failed_everywhere(p.stdout):
            _set(state="error", finished=_now(), message="the news and search sources could not be reached from the server, so nothing new was added")
            return
        _since(before)
        for step in AFTER:
            try:
                note += step() or ""
            except Exception as e:
                note += "; a later step failed (%s)" % type(e).__name__
        _set(state="done", finished=_now(), message=note or "Done")
    except Exception as e:
        _set(state="error", finished=_now(), message=("%s: %s" % (type(e).__name__, str(e)))[:200])
    finally:
        if _owns():
            store.delete("_lock", "refresh")
