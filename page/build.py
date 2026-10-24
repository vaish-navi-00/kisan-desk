#!/usr/bin/env python3
"""Builds dist/page.html: page.template.html with analysis.js inlined where /*__ANALYSIS__*/ sits.
The result is the exact file published as the Claude Artifact (no doctype/head/body; the Artifact tool adds those)."""
import json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
tpl = open(os.path.join(here, "page.template.html"), encoding="utf-8").read()
ana = open(os.path.join(here, "analysis.js"), encoding="utf-8").read().strip()
assert "/*__ANALYSIS__*/" in tpl, "marker missing in template"
out = tpl.replace("/*__ANALYSIS__*/", ana, 1)
# the script brief, shared with the server's overnight drafts; as a JSON string it is a valid JavaScript string literal
brief = open(os.path.join(here, "brief.txt"), encoding="utf-8").read()
assert "/*__BRIEF__*/''" in out, "brief marker missing in template"
out = out.replace("/*__BRIEF__*/''", json.dumps(brief, ensure_ascii=False).replace("</", "<\\/"), 1)
dest = os.path.join(here, "..", "dist", "page.html")
os.makedirs(os.path.dirname(dest), exist_ok=True)
open(dest, "w", encoding="utf-8").write(out)
print("wrote", os.path.normpath(dest), len(out), "bytes")
