# Two separate server processes share one database: no call goes uncounted, the limit holds, restarts keep the count.
import os, sys, tempfile, subprocess, json
import pathlib
ROOT = str(pathlib.Path(__file__).resolve().parent.parent)
db = os.path.join(tempfile.mkdtemp(), "t.db")
env = dict(os.environ, SQLITE_PATH=db, SECRET_KEY="k" * 32, ADMIN_PASSWORD="pw-test-1234", SAMPLE_DAILY_LIMIT="60")
code = "import sys; sys.path.insert(0, %r); import app; print(sum(app._ai_budget() for _ in range(50)))" % os.path.join(ROOT, "server")
procs = [subprocess.Popen([sys.executable, "-c", code], env=env, cwd=os.path.join(ROOT, "server"), stdout=subprocess.PIPE, text=True) for _ in range(2)]
allowed = [int(p.communicate()[0].strip().splitlines()[-1]) for p in procs]
sys.path.insert(0, os.path.join(ROOT, "server")); os.environ.update(env)
import store, datetime as dt
store.init()
day = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).strftime("%Y-%m-%d")
counted = store.count_prefix("_usage", day + "-")
print("allowed per worker", allowed, "total allowed", sum(allowed), "counted", counted)
assert counted == sum(allowed), "a call went uncounted"
assert 60 <= sum(allowed) <= 62, "the limit did not hold"
# a restarted worker sees the same count
r = subprocess.run([sys.executable, "-c", code], env=env, cwd=os.path.join(ROOT, "server"), capture_output=True, text=True)
assert r.stdout.strip().splitlines()[-1] == "0", r.stdout
print("budget ok")
