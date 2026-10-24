import os, sys, json, subprocess, time, tempfile, pathlib, urllib.request
from playwright.sync_api import sync_playwright
ROOT = pathlib.Path(__file__).resolve().parent.parent
tmp = tempfile.mkdtemp()
env = dict(os.environ, SQLITE_PATH=os.path.join(tmp, "e.db"), ADMIN_PASSWORD="pw-test-1234", IMPORT_TOKEN="x" * 32, SECRET_KEY="k" * 32, PORT="8765", PYTHONPATH=str(ROOT / "server"))
srv = subprocess.Popen([sys.executable, str(ROOT / "server" / "app.py")], env=env, cwd=str(ROOT / "server"))
try:
    for _ in range(40):
        try: urllib.request.urlopen("http://127.0.0.1:8765/healthz"); break
        except Exception: time.sleep(0.25)
    def post(d):
        rq = urllib.request.Request("http://127.0.0.1:8765/api/import", data=json.dumps(d).encode(), headers={"Authorization": "Bearer " + "x" * 32, "Content-Type": "application/json"}); return urllib.request.urlopen(rq).read()
    ex = json.load(open(ROOT / "examples" / "refresh_2026-10-13.json", encoding="utf-8"))
    ex["own"] = {"posts": [{"id": "ig-100000%d" % i, "postedAt": "2026-10-%02d" % (13 - i), "likes": 20, "comments": 2, "views": 400, "reach": 300, "caption": "c", "hook": "h", "format": "reel"} for i in range(6)], "account": {"username": "ours", "followers": 850, "fetched": "2026-10-13"}}
    post(ex); post(json.load(open(ROOT / "data" / "press" / "krishakdoot_2026-10-13.json", encoding="utf-8")))
    errs = []; out = {}
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH") or None)
        p = b.new_page(viewport={"width": 1100, "height": 900})
        p.on("pageerror", lambda e: errs.append(str(e))); p.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
        p.goto("http://127.0.0.1:8765/"); p.wait_for_timeout(1500)
        cnt = lambda s: len(p.query_selector_all(s))
        out["public_news"] = cnt("#news .row-link, #news details, #news article")
        p.evaluate("__kdTab('press')"); p.wait_for_timeout(300); out["public_press_items"] = cnt("#press-list .row-link")
        p.evaluate("__kdTab('own')"); p.wait_for_timeout(300); out["public_own_kpis"] = p.inner_text("#own-kpis")[:80]; out["public_add_disabled"] = p.is_disabled("#btn-add") if p.query_selector("#btn-add") else None
        out["signin_btn"] = p.inner_text("body").count("Team sign-in")
        p.once("dialog", lambda d: d.accept("pw-test-1234")); p.click("text=Team sign-in"); p.wait_for_timeout(1500)
        p.evaluate("__kdTab('own')"); p.wait_for_timeout(500); out["admin_own_kpis"] = p.inner_text("#own-kpis")[:80]; out["admin_snap_rows"] = cnt("#acct-table tbody tr")
        p.fill("#acct-followers", "900"); p.click("#acct-save"); p.wait_for_timeout(800); out["save"] = p.inner_text("#acct-status")
        out["snap_rows_after"] = cnt("#acct-table tbody tr")
        b.close()
    print(json.dumps(out, indent=1, ensure_ascii=False)); print("errors:", errs)
finally:
    srv.terminate()
