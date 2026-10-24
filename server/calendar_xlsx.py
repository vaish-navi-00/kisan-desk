"""Reads the team's content calendar from an Excel file (.xlsx) into dated entries. Standard library only.

Each sheet with a Date column and a topic column becomes entries {date, topic, formats, sheet}. A column whose header
names a format (reel / short video, static post, carousel) marks that format: "-" or empty means not planned, "done"
means made, any other text means planned. Excel dates typed day-first are sometimes stored month-first (1 Sep becomes
9 Jan); such a date is read whichever way lands nearer the sheet's other dates.
"""
import datetime, hashlib, html, io, re, zipfile

MAX_PART = 20 * 1024 * 1024    # uncompressed size allowed for one part of the file (guards against zip bombs)
FORMATS = (("reel", re.compile(r"reel|short\s*video|रील", re.I)), ("post", re.compile(r"static|\bpost\b|पोस्ट", re.I)),
           ("carousel", re.compile(r"car+[ao]u?sel|कैरोसेल", re.I)))
DATE_H = re.compile(r"^\s*(date|तारीख|दिनांक)\s*$", re.I)
TOPIC_H = re.compile(r"topic|विषय|short\s*video", re.I)
DONE = re.compile(r"^\s*(done|posted|complete[d]?|yes|ok|✓|✔|हो गया)\s*$", re.I)


def _read(z, name):
    info = z.getinfo(name)
    if info.file_size > MAX_PART:
        raise ValueError("the file is too large to read")
    return z.read(name).decode("utf-8", "replace")


def _texts(xml):
    return html.unescape("".join(re.findall(r"<t[^>]*>([^<]*)</t>", xml)))


def _col(ref):
    n = 0
    for ch in ref:
        n = n * 26 + ord(ch) - 64
    return n


def _sheets(z):
    """(sheet name, rows) in workbook order; a row is {column number: text}."""
    shared = [_texts(si) for si in re.findall(r"<si>(.*?)</si>", _read(z, "xl/sharedStrings.xml"), re.S)] \
        if "xl/sharedStrings.xml" in z.namelist() else []
    rels = dict(re.findall(r'<Relationship [^>]*?Id="([^"]+)"[^>]*?Target="([^"]+)"', _read(z, "xl/_rels/workbook.xml.rels")))
    rels.update({k: v for v, k in re.findall(r'<Relationship [^>]*?Target="([^"]+)"[^>]*?Id="([^"]+)"', _read(z, "xl/_rels/workbook.xml.rels"))})
    out = []
    for attrs in re.findall(r"<sheet ([^>]*)/?>", _read(z, "xl/workbook.xml")):
        name = html.unescape((re.search(r'name="([^"]*)"', attrs) or [None, ""])[1])
        rid = (re.search(r'r:id="([^"]*)"', attrs) or [None, ""])[1]
        target = rels.get(rid, "")
        path = target.lstrip("/") if target.startswith("/") else "xl/" + target
        if path not in z.namelist():
            continue
        rows = []
        for row in re.findall(r"<row[^>]*>(.*?)</row>", _read(z, path), re.S):
            cells = {}
            for ref, attrs2, inner in re.findall(r'<c r="([A-Z]+)\d+"([^>]*?)(?:/>|>(.*?)</c>)', row, re.S):
                v = re.search(r"<v>([^<]*)</v>", inner or "")
                val = v.group(1) if v else _texts(inner or "")
                if 't="s"' in attrs2 and v:
                    i = int(val)
                    val = shared[i] if 0 <= i < len(shared) else ""
                val = re.sub(r"\s+", " ", html.unescape(val)).strip()
                if val:
                    cells[_col(ref)] = val
            rows.append(cells)
        out.append((name, rows))
    return out


def _dates(val):
    """Possible dates for one cell: one, or two when an Excel date may have day and month swapped."""
    v = val.strip()
    if re.match(r"^\d{4,6}(\.0+)?$", v):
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
    except (zipfile.BadZipFile, KeyError):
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
        sure = sorted(o[0] for o, _, _ in found if len(o) == 1 and abs((o[0] - today).days) <= 400)   # typo years left out
        mid = sure[len(sure) // 2] if sure else today
        for opts, topic, formats in found:
            d = min(opts, key=lambda x: abs((x - mid).days))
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
