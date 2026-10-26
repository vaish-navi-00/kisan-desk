"""Reads the team's content calendar from an Excel file (.xlsx) into dated entries. Standard library only.

Each sheet with a Date column and a topic column becomes entries {date, topic, formats, sheet}. A column whose header
names a format (reel / short video, static post, carousel) marks that format: "-" or empty means not planned, "done"
means made, any other text means planned. Excel dates typed day-first are sometimes stored month-first (1 Sep becomes
9 Jan); such a date is read whichever way lands nearer the sheet's other dates.
"""
import datetime, hashlib, io, re, zipfile
import xml.etree.ElementTree as ET

MAX_PART = 20 * 1024 * 1024    # uncompressed size allowed for one part of the file (guards against zip bombs)
FORMATS = (("reel", re.compile(r"reel|short\s*video|रील", re.I)), ("post", re.compile(r"static|\bpost\b|पोस्ट", re.I)),
           ("carousel", re.compile(r"car+[ao]u?sel|कैरोसेल", re.I)))
DATE_H = re.compile(r"^\s*(date|तारीख|दिनांक)\s*$", re.I)
TOPIC_H = re.compile(r"topic|विषय|short\s*video", re.I)
DONE = re.compile(r"^\s*(done|posted|complete[d]?|yes|ok|✓|✔|हो गया)\s*$", re.I)


MAX_ROWS = 5000                # a month's calendar has a few dozen rows


def _read(z, name):
    info = z.getinfo(name)
    if info.file_size > MAX_PART:
        raise ValueError("the file is too large to read")
    return z.read(name)


def _xml(z, name):
    """The part parsed with ElementTree (linear time; the expat parser refuses external entities and entity blow-ups)."""
    try:
        return ET.fromstring(_read(z, name))
    except ET.ParseError:
        raise ValueError("a part of this Excel file is damaged")


def _tag(el):
    return el.tag.rsplit("}", 1)[-1]


def _text(el):
    return "".join(t.text or "" for t in el.iter() if _tag(t) == "t")


def _col(ref):
    n = 0
    for ch in ref:
        n = n * 26 + ord(ch) - 64
    return n


def _sheets(z):
    """(sheet name, rows) in workbook order; a row is {column number: text}."""
    shared = [_text(si) for si in _xml(z, "xl/sharedStrings.xml").iter() if _tag(si) == "si"] \
        if "xl/sharedStrings.xml" in z.namelist() else []
    rels = {r.get("Id"): r.get("Target", "") for r in _xml(z, "xl/_rels/workbook.xml.rels").iter() if _tag(r) == "Relationship"}
    out = []
    for sh in (e for e in _xml(z, "xl/workbook.xml").iter() if _tag(e) == "sheet"):
        name = sh.get("name", "")
        rid = next((v for k, v in sh.attrib.items() if k.endswith("}id")), "")
        target = rels.get(rid, "")
        path = target.lstrip("/") if target.startswith("/") else "xl/" + target
        if path not in z.namelist():
            continue
        rows = []
        for row in (e for e in _xml(z, path).iter() if _tag(e) == "row"):
            if len(rows) >= MAX_ROWS:
                break
            cells = {}
            for c in (e for e in row if _tag(e) == "c"):
                m = re.match(r"^([A-Z]{1,3})\d+$", c.get("r", ""))
                if not m:
                    continue
                v = next((e.text or "" for e in c if _tag(e) == "v"), None)
                val = v if v is not None else _text(c)
                if c.get("t") == "s" and v is not None:
                    try:
                        i = int(v)
                        val = shared[i] if 0 <= i < len(shared) else ""
                    except ValueError:
                        val = ""
                val = re.sub(r"\s+", " ", val).strip()
                if val:
                    cells[_col(m.group(1))] = val
            rows.append(cells)
        out.append((name, rows))
    return out


MONTHS = {m: i + 1 for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"))}


def _dates(val):
    """Possible dates for one cell: one, or two when an Excel date may have day and month swapped."""
    v = val.strip()
    if re.match(r"^\d{4,6}(\.\d+)?$", v):   # an Excel serial number; a fraction is a time of day
        d = datetime.date(1899, 12, 30) + datetime.timedelta(days=int(float(v)))
        alt = [datetime.date(d.year, d.day, d.month)] if d.day <= 12 and d.day != d.month else []
        return [d] + alt
    m = re.match(r"^(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})$", v)
    if m:
        dd, mm, yy = int(m[1]), int(m[2]), int(m[3])
        try:
            return [datetime.date(yy + 2000 if yy < 100 else yy, mm, dd)]
        except ValueError:
            return []
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", v)
    if m:
        try:
            return [datetime.date(int(m[1]), int(m[2]), int(m[3]))]
        except ValueError:
            return []
    # 26-Oct-2026, 26 Oct 2026, Oct 26, 2026
    m = re.match(r"^(\d{1,2})[\s/-]+([A-Za-z]{3})[a-z]*\.?[\s/,-]+(\d{2,4})$", v) or re.match(r"^([A-Za-z]{3})[a-z]*\.?\s+(\d{1,2}),?\s+(\d{2,4})$", v)
    if m:
        a, b, yy = m.groups()
        dd, mon = (a, b) if a.isdigit() else (b, a)
        if mon.lower() in MONTHS:
            try:
                return [datetime.date(int(yy) + 2000 if int(yy) < 100 else int(yy), MONTHS[mon.lower()], int(dd))]
            except ValueError:
                return []
    return []


def entry_id(date, topic):
    return date + "-" + hashlib.sha1(re.sub(r"\s+", " ", topic.lower()).encode("utf-8")).hexdigest()[:8]


def parse(data, today=None):
    """Returns {"entries": [...], "skipped": [reasons]} from the bytes of an .xlsx file."""
    today = today or datetime.date.today()
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        if len(z.namelist()) > 500:
            raise ValueError("this does not look like a calendar file")
        sheets = _sheets(z)
    except (zipfile.BadZipFile, KeyError, RuntimeError, OSError):
        raise ValueError("this is not an Excel (.xlsx) file")
    entries, skipped = {}, []
    for name, rows in sheets:
        head_i = next((i for i, r in enumerate(rows[:15]) if any(DATE_H.match(t) for t in r.values())), None)
        if head_i is None:
            continue
        head = rows[head_i]
        date_c = next(c for c, t in head.items() if DATE_H.match(t))
        topic_c = next((c for c, t in sorted(head.items()) if c != date_c and TOPIC_H.search(t)), None)
        if topic_c is None:
            continue
        fmt_cols = {}
        for c, t in head.items():
            for f, rx in FORMATS:
                if c != date_c and rx.search(t) and not re.search(r"unstructured", t, re.I):
                    fmt_cols.setdefault(c, f); break
        if any(f == "reel" and c != topic_c for c, f in fmt_cols.items()):
            fmt_cols.pop(topic_c, None)    # a separate reel column exists: the topic column is only the topic
        found = []
        for r in rows[head_i + 1:]:
            topic, raw = r.get(topic_c, ""), r.get(date_c, "")
            if not topic or not raw:
                continue
            opts = _dates(raw)
            if not opts:
                skipped.append("%s: %s (date %r not understood)" % (name, topic[:60], raw)); continue
            formats = {}
            for c, f in fmt_cols.items():
                cell = r.get(c, "")
                if not cell or cell in ("-", "–", "—"):
                    continue
                formats[f] = "done" if DONE.match(cell) else (formats.get(f) or "planned")
            found.append((opts, topic, formats))
        # A date that could be read two ways takes the reading nearest the closest unambiguous date in the rows around it
        # (calendars run roughly in date order); with none in the sheet, the reading nearest today.
        sure = [(i, o[0]) for i, (o, _, _) in enumerate(found) if len(o) == 1 and abs((o[0] - today).days) <= 400]   # typo years left out
        for i, (opts, topic, formats) in enumerate(found):
            anchor = min(sure, key=lambda s: abs(s[0] - i))[1] if sure else today
            d = min(opts, key=lambda x: abs((x - anchor).days))
            if abs((d - today).days) > 400:
                skipped.append("%s: %s (date %s looks wrong)" % (name, topic[:60], d.isoformat())); continue
            iso = d.isoformat()
            e = entries.setdefault(entry_id(iso, topic), {"date": iso, "topic": topic[:300], "formats": {}, "sheet": name[:60]})
            for f, s in formats.items():
                if e["formats"].get(f) != "done":
                    e["formats"][f] = s
    return {"entries": sorted(entries.values(), key=lambda e: (e["date"], e["topic"])), "skipped": skipped[:50]}


if __name__ == "__main__":
    import json, sys
    print(json.dumps(parse(open(sys.argv[1], "rb").read()), ensure_ascii=False, indent=1))
