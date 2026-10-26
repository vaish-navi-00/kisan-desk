"""Tiny document store: path 'collection/id' -> JSON. SQLite locally, Postgres in production (DATABASE_URL)."""
import json, os, secrets, time, datetime as dt
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

def _url():
    u = os.environ.get("DATABASE_URL", "").strip()
    if not u:
        if os.environ.get("RENDER"):   # Render's disk is wiped on every deploy: a SQLite file there silently loses all edits
            raise RuntimeError("DATABASE_URL is not set. Link the Postgres database to this service in Render.")
        return "sqlite:///" + os.environ.get("SQLITE_PATH", os.path.join(os.path.dirname(__file__), "kisan.db"))
    if u.startswith("postgres://"):
        u = "postgresql://" + u[len("postgres://"):]
    if u.startswith("postgresql://"):
        u = "postgresql+psycopg2://" + u[len("postgresql://"):]
    return u

engine = create_engine(_url(), pool_pre_ping=True, pool_recycle=300)

def init():
    """Create the table. Two gunicorn workers start together, so on Postgres they take a lock first and retry once."""
    ddl = "CREATE TABLE IF NOT EXISTS docs (coll VARCHAR(40) NOT NULL, id VARCHAR(100) NOT NULL, data TEXT NOT NULL, updated VARCHAR(30) NOT NULL, PRIMARY KEY (coll, id))"
    for attempt in (1, 2, 3):
        try:
            with engine.begin() as c:
                if engine.dialect.name == "postgresql":
                    c.execute(text("SELECT pg_advisory_xact_lock(7342911)"))
                c.execute(text(ddl))
            return
        except Exception:
            if attempt == 3:
                raise
            time.sleep(1.5 * attempt)

def _now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")

def get(coll, id):
    with engine.connect() as c:
        r = c.execute(text("SELECT data FROM docs WHERE coll=:c AND id=:i"), {"c": coll, "i": id}).fetchone()
    return json.loads(r[0]) if r else None

def put(coll, id, data, merge=False):
    if merge:
        old = get(coll, id) or {}
        old.update(data)
        data = old
    body = json.dumps(data, ensure_ascii=False)
    for attempt in (1, 2):
        try:
            with engine.begin() as c:
                n = c.execute(text("UPDATE docs SET data=:d, updated=:u WHERE coll=:c AND id=:i"), {"d": body, "u": _now(), "c": coll, "i": id}).rowcount
                if not n:
                    c.execute(text("INSERT INTO docs (coll,id,data,updated) VALUES (:c,:i,:d,:u)"), {"c": coll, "i": id, "d": body, "u": _now()})
            return
        except IntegrityError:   # another worker inserted the same new doc a moment ago: update it instead
            if attempt == 2:
                raise

def insert_new(coll, id, data):
    """Adds the doc only if the id is free. True if this call added it (an atomic claim, used as a lock)."""
    try:
        with engine.begin() as c:
            c.execute(text("INSERT INTO docs (coll,id,data,updated) VALUES (:c,:i,:d,:u)"),
                      {"c": coll, "i": id, "d": json.dumps(data, ensure_ascii=False), "u": _now()})
        return True
    except IntegrityError:
        return False

def delete(coll, id):
    with engine.begin() as c:
        c.execute(text("DELETE FROM docs WHERE coll=:c AND id=:i"), {"c": coll, "i": id})

def count_prefix(coll, prefix):
    """How many docs in coll have an id starting with prefix (one SQL count; prefix must not contain % or _)."""
    with engine.connect() as c:
        return c.execute(text("SELECT COUNT(*) FROM docs WHERE coll=:c AND id LIKE :p"), {"c": coll, "p": prefix + "%"}).scalar() or 0

def delete_before(coll, id_below):
    """Removes the docs of coll whose id sorts before id_below (old daily records)."""
    with engine.begin() as c:
        c.execute(text("DELETE FROM docs WHERE coll=:c AND id < :i"), {"c": coll, "i": id_below})

def new_id():
    return secrets.token_hex(10)

def all_docs(coll, order_by=None, desc=False, limit=500):
    with engine.connect() as c:
        rows = c.execute(text("SELECT id,data FROM docs WHERE coll=:c"), {"c": coll}).fetchall()
    out = [{"id": r[0], "data": json.loads(r[1])} for r in rows]
    if order_by:   # docs without the field go last either way; numbers sort as numbers (9 < 10 < 100)
        has = [d for d in out if d["data"].get(order_by) not in (None, "")]
        nums = all(isinstance(d["data"][order_by], (int, float)) and not isinstance(d["data"][order_by], bool) for d in has)
        has.sort(key=lambda d: d["data"][order_by] if nums else str(d["data"][order_by]), reverse=desc)
        out = has + [d for d in out if d["data"].get(order_by) in (None, "")]
    else:
        out.sort(key=lambda d: d["id"])
    return out[:limit]
