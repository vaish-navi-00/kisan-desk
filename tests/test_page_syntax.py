# The page Render serves must be valid JavaScript. Checks the final server/static/index.html (after build_site.py's
# text swaps), not only dist/page.html: one bare apostrophe in a swapped text once broke the whole live page.
import os, re, subprocess, sys, tempfile, pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent
for name in ("dist/page.html", "server/static/index.html"):
    html = (ROOT / name).read_text(encoding="utf-8")
    code = "\n;\n".join(body for attrs, body in re.findall(r"<script([^>]*)>([\s\S]*?)</script>", html) if "src=" not in attrs)
    assert code.strip(), name + ": no inline script found"
    f = tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8"); f.write(code); f.close()
    r = subprocess.run(["node", "--check", f.name], capture_output=True, text=True)
    os.unlink(f.name)
    assert r.returncode == 0, name + " has a JavaScript syntax error:\n" + r.stderr[-600:]
print("page syntax ok")
