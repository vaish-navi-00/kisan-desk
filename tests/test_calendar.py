# Content calendar: reading the team's Excel sheet, the upload endpoint (team only) and seeding from data/calendar.
import io, os, sys, json, zipfile, datetime, tempfile, pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "server"))
tmp = tempfile.mkdtemp(); os.environ.update(SQLITE_PATH=os.path.join(tmp, "t.db"), SECRET_KEY="k" * 32, ADMIN_PASSWORD="test-pass-123")
import calendar_xlsx


def xlsx(sheets):
    """A minimal .xlsx: sheets = {name: [[cell, ...], ...]}; strings go to sharedStrings, numbers stay numbers."""
    shared, b = [], io.BytesIO()
    z = zipfile.ZipFile(b, "w")
    wb = "".join('<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (n, i + 1, i + 1) for i, n in enumerate(sheets))
    z.writestr("xl/workbook.xml", '<workbook xmlns:r="r"><sheets>%s</sheets></workbook>' % wb)
    z.writestr("xl/_rels/workbook.xml.rels", "<Relationships>%s</Relationships>" % "".join(
        '<Relationship Id="rId%d" Target="worksheets/sheet%d.xml"/>' % (i + 1, i + 1) for i in range(len(sheets))))
    for i, rows in enumerate(sheets.values()):
        xml = ""
        for r, row in enumerate(rows):
            cells = ""
            for c, v in enumerate(row):
                ref = chr(65 + c) + str(r + 1)
                if v is None:
                    continue
                if isinstance(v, (int, float)):
                    cells += '<c r="%s"><v>%s</v></c>' % (ref, v)
                else:
                    shared.append(v); cells += '<c r="%s" t="s"><v>%d</v></c>' % (ref, len(shared) - 1)
            xml += "<row>%s</row>" % cells
        z.writestr("xl/worksheets/sheet%d.xml" % (i + 1), "<worksheet><sheetData>%s</sheetData></worksheet>" % xml)
    z.writestr("xl/sharedStrings.xml", "<sst>%s</sst>" % "".join("<si><t>%s</t></si>" % s for s in shared))
    z.close()
    return b.getvalue()


serial = lambda d: (d - datetime.date(1899, 12, 30)).days
plan = xlsx({
    "Posting Calender": [["Date ", "Short Video (structured)", "Static Post", "Carausel"],
                         [serial(datetime.date(2026, 1, 9)), "Seed saving", None, None],          # 1 Sep stored as 9 Jan
                         ["13/09/2026", "PMFBY for Rabi", None, "PMFBY for Rabi"],
                         ["14/09/2026", None, None, None]],                                       # an empty day
    "structured": [["Date", "Short Video (structured)", "reel", "post", "Carausel"],
                   [serial(datetime.date(2026, 10, 1)), "Seed saving", "done", "done", "-"],
                   [serial(datetime.date(2026, 10, 20)), "Weeds", None, "-", "done"],
                   ["25/09/2035", "Typo year", "done", None, None]],
    "Notes": [["no dates here"]],
})
r = calendar_xlsx.parse(plan, today=datetime.date(2026, 10, 24))
got = {(e["date"], e["topic"]): e["formats"] for e in r["entries"]}
assert got == {("2026-09-01", "Seed saving"): {"reel": "planned"},
               ("2026-09-13", "PMFBY for Rabi"): {"reel": "planned", "carousel": "planned"},
               ("2026-10-01", "Seed saving"): {"reel": "done", "post": "done"},
               ("2026-10-20", "Weeds"): {"carousel": "done"}}, got
assert len(r["skipped"]) == 1 and "2035" in r["skipped"][0]
for bad in (b"not a zip", b""):
    try:
        calendar_xlsx.parse(bad); raise AssertionError("bad file accepted")
    except ValueError:
        pass

# correctly stored dates stay as they are (10 Sep is not turned into 9 Oct); a time part and month names are read
ok = xlsx({"Plan": [["Date", "Topic", "reel"]] + [[serial(datetime.date(2026, 9, 1) + datetime.timedelta(days=k)), "T%d" % k, "-"] for k in range(61)]
                   + [[46304.5, "With a time", "done"], ["26-Oct-2026", "Month name", None], ["Oct 27, 2026", "US style", None]]})
got = {e["topic"]: e["date"] for e in calendar_xlsx.parse(ok, today=datetime.date(2026, 10, 24))["entries"]}
assert got["T9"] == "2026-09-10" and got["T0"] == "2026-09-01" and got["T60"] == "2026-10-31", (got["T9"], got["T0"])
assert got["With a time"] == "2026-10-09" and got["Month name"] == "2026-10-26" and got["US style"] == "2026-10-27"
# a damaged sheet (rows never closed) is refused quickly instead of tying up the server
import time as _t
b2 = io.BytesIO(); z = zipfile.ZipFile(b2, "w")
z.writestr("xl/workbook.xml", '<workbook xmlns:r="r"><sheets><sheet name="S" sheetId="1" r:id="rId1"/></sheets></workbook>')
z.writestr("xl/_rels/workbook.xml.rels", '<Relationships><Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>')
z.writestr("xl/worksheets/sheet1.xml", "<worksheet><sheetData>" + "<row><c r=\"A1\"><v>1</v></c>" * 200000); z.close()
t0 = _t.time()
try:
    calendar_xlsx.parse(b2.getvalue()); raise AssertionError("damaged file accepted")
except ValueError:
    pass
assert _t.time() - t0 < 5, _t.time() - t0

# the attached October sheet, committed as data/calendar: every entry has a date, a topic and an id
seed = json.load(open(ROOT / "data" / "calendar" / "calendar_2026-10.json", encoding="utf-8"))["entries"]
assert len(seed) > 50 and all(e["date"] and e["topic"] for e in seed)

# server: seeded on start, team only, upload needs sign-in
import app as A
c = A.app.test_client()
assert c.get("/api/col/calendar").json["docs"] == []                                  # hidden from the public
assert c.post("/api/calendar/parse", data=plan).status_code == 403
assert c.post("/api/login", json={"password": "test-pass-123"}).status_code == 200
assert len(c.get("/api/col/calendar").json["docs"]) == len({calendar_xlsx.entry_id(e["date"], e["topic"]) for e in seed})
j = c.post("/api/calendar/parse", data=plan, headers={"Content-Type": "application/octet-stream"}).json
assert len(j["entries"]) == 4 and all(e["id"] for e in j["entries"])
assert c.post("/api/calendar/parse", data=b"nope").status_code == 400
# an entry deleted on the page is not seeded again on the next deploy
first = calendar_xlsx.entry_id(seed[0]["date"], seed[0]["topic"])
assert c.delete("/api/doc/calendar/" + first).status_code == 200
A.seed_calendar()
assert not c.get("/api/doc/calendar/" + first).json["exists"]
print("calendar ok")
