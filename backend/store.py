"""SQLite store: schema, indexed queries, bulk imports, and version-stamped caches.

Design notes
- One connection per thread (FastAPI runs sync endpoints in a thread pool), WAL mode so reads never block each other.
- Every import bumps VERSION and clears all caches, so ETags and cached plans can never go stale.
- Campaigns without imported data are seeded lazily from the synthetic generator, on first read.
"""
import csv, io, os, sqlite3, threading, time
from pathlib import Path
from synth import synth

DB_PATH = os.environ.get("BUDGET_DB", str(Path(__file__).parent / "data" / "budget.db"))
BOOT = int(time.time())
VERSION = 1
CAMPAIGNS, RUNS, EVALS = {}, {}, {}          # caches, cleared together by bump()
_local, _lock = threading.local(), threading.RLock()

REQ_COLS = ["case_id", "campaign_id", "question", "as_of", "decision_deadline", "budget_usd", "objective",
            "success_event", "outcome_value_usd", "incentive_cost_usd", "secondary_metric",
            "secondary_operator", "secondary_limit_pct"]
SCHEMA = """
CREATE TABLE IF NOT EXISTS requests(
  case_id TEXT PRIMARY KEY, campaign_id TEXT NOT NULL, question TEXT NOT NULL, as_of TEXT, decision_deadline TEXT,
  budget_usd INTEGER NOT NULL, objective TEXT NOT NULL, success_event TEXT, outcome_value_usd REAL,
  incentive_cost_usd REAL, secondary_metric TEXT, secondary_operator TEXT, secondary_limit_pct REAL);
CREATE INDEX IF NOT EXISTS ix_req_campaign  ON requests(campaign_id);
CREATE INDEX IF NOT EXISTS ix_req_objective ON requests(objective);
CREATE TABLE IF NOT EXISTS ads(
  ad_id TEXT PRIMARY KEY, campaign_id TEXT NOT NULL, copy TEXT, ver TEXT, note TEXT, source TEXT NOT NULL DEFAULT 'synthetic');
CREATE INDEX IF NOT EXISTS ix_ads_campaign ON ads(campaign_id);
CREATE TABLE IF NOT EXISTS cells(
  id INTEGER PRIMARY KEY, ad_id TEXT NOT NULL REFERENCES ads(ad_id) ON DELETE CASCADE, market TEXT NOT NULL,
  spend REAL NOT NULL, outcomes INTEGER NOT NULL, clicks INTEGER, sec REAL NOT NULL, pending INTEGER NOT NULL DEFAULT 0,
  UNIQUE(ad_id, market));
"""

def conn():
    c = getattr(_local, "c", None)
    if c is None:
        Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
        c = sqlite3.connect(DB_PATH, timeout=15); c.row_factory = sqlite3.Row
        for p in ("journal_mode=WAL", "synchronous=NORMAL", "foreign_keys=ON", "cache_size=-20000", "temp_store=MEMORY"):
            c.execute("PRAGMA " + p)
        _local.c = c
    return c

def init():
    with _lock: conn().executescript(SCHEMA)

def bump():
    global VERSION
    VERSION += 1
    for d in (CAMPAIGNS, RUNS, EVALS): d.clear()

# ---------- delivery data ----------
_Q = """SELECT a.ad_id, a.copy, a.ver, a.note, c.market, c.spend, c.outcomes, c.clicks, c.sec, c.pending
        FROM ads a JOIN cells c ON c.ad_id = a.ad_id WHERE a.campaign_id = ? ORDER BY a.ad_id, c.id"""

def _seed(cid):
    c = conn()
    with c:
        for a in synth(cid):
            c.execute("INSERT OR IGNORE INTO ads(ad_id,campaign_id,copy,ver,note,source) VALUES(?,?,?,?,?,'synthetic')",
                      (a["id"], cid, a["copy"], a["ver"], a["note"]))
            c.executemany("INSERT OR IGNORE INTO cells(ad_id,market,spend,outcomes,clicks,sec,pending) VALUES(?,?,?,?,?,?,?)",
                          [(a["id"], x["market"], x["spend"], x["out"], x["clicks"], x["sec"], int(x["pend"])) for x in a["cells"]])

def campaign(cid):
    ads = CAMPAIGNS.get(cid)
    if ads is not None: return ads
    with _lock:
        rows = conn().execute(_Q, (cid,)).fetchall()
        if not rows:
            _seed(cid); rows = conn().execute(_Q, (cid,)).fetchall()
        by = {}
        for r in rows:
            ad = by.setdefault(r["ad_id"], {"id": r["ad_id"], "copy": r["copy"], "ver": r["ver"], "note": r["note"], "cells": []})
            ad["cells"].append({"market": r["market"], "spend": r["spend"], "out": r["outcomes"], "clicks": r["clicks"],
                                "sec": r["sec"], "pend": bool(r["pending"])})
        CAMPAIGNS[cid] = list(by.values())
        return CAMPAIGNS[cid]

# ---------- requests ----------
def import_requests(rows):
    with _lock, conn() as c:
        c.execute("DELETE FROM requests")
        c.executemany(f"INSERT OR REPLACE INTO requests({','.join(REQ_COLS)}) VALUES({','.join('?' * len(REQ_COLS))})",
                      [tuple(r.get(k) for k in REQ_COLS) for r in rows])
    bump(); return len(rows)

def count_requests():
    return conn().execute("SELECT COUNT(*) FROM requests").fetchone()[0]

def _fix(r):
    r = dict(r)
    if r["secondary_limit_pct"] is not None and float(r["secondary_limit_pct"]).is_integer(): r["secondary_limit_pct"] = int(r["secondary_limit_pct"])
    r["incentive_cost_usd"] = r["incentive_cost_usd"] or 0.0
    return r

def query_requests(q="", objective="", campaign="", limit=50, offset=0):
    w, p = [], []
    if q: w.append("(question LIKE ? OR case_id LIKE ? OR campaign_id LIKE ? OR success_event LIKE ?)"); p += [f"%{q}%"] * 4
    if objective: w.append("objective = ?"); p.append(objective)
    if campaign: w.append("campaign_id = ?"); p.append(campaign)
    where = (" WHERE " + " AND ".join(w)) if w else ""
    c = conn()
    total = c.execute(f"SELECT COUNT(*) FROM requests{where}", p).fetchone()[0]
    rows = c.execute(f"SELECT case_id,campaign_id,question,budget_usd,objective FROM requests{where} ORDER BY CAST(SUBSTR(case_id,6) AS INTEGER), case_id LIMIT ? OFFSET ?", p + [limit, offset]).fetchall()
    return [dict(r) for r in rows], total

def get_request(case_id):
    r = conn().execute("SELECT * FROM requests WHERE case_id = ?", (case_id,)).fetchone()
    return _fix(r) if r else None

def all_requests():
    return [_fix(r) for r in conn().execute("SELECT * FROM requests ORDER BY CAST(SUBSTR(case_id,6) AS INTEGER), case_id")]

# ---------- performance import ----------
NEED = ["campaign_id", "ad_id", "market", "spend_usd", "outcomes", "secondary_rate_pct"]

def import_performance(text):
    rd = csv.DictReader(io.StringIO(text))
    missing = [k for k in NEED if k not in (rd.fieldnames or [])]
    if missing: raise ValueError("missing columns: " + ", ".join(missing))
    ads, cells, camps = {}, [], set()
    for i, r in enumerate(rd, start=2):
        try:
            camps.add(r["campaign_id"])
            ads.setdefault(r["ad_id"], (r["ad_id"], r["campaign_id"], r.get("copy") or "", r.get("version") or "", r.get("note") or ""))
            cells.append((r["ad_id"], r["market"], float(r["spend_usd"]), int(float(r["outcomes"])), int(float(r.get("clicks") or 0)),
                          float(r["secondary_rate_pct"]), 1 if (r.get("pending") or "").strip().lower() in ("1", "true", "yes") else 0))
        except (ValueError, TypeError) as e:
            raise ValueError(f"row {i}: {e}")
    if not cells: raise ValueError("no rows found")
    with _lock, conn() as c:
        c.executemany("DELETE FROM ads WHERE campaign_id = ?", [(x,) for x in camps])
        c.executemany("INSERT INTO ads(ad_id,campaign_id,copy,ver,note,source) VALUES(?,?,?,?,?,'imported')", list(ads.values()))
        c.executemany("INSERT INTO cells(ad_id,market,spend,outcomes,clicks,sec,pending) VALUES(?,?,?,?,?,?,?)", cells)
    bump(); return {"campaigns": len(camps), "ads": len(ads), "cells": len(cells)}

def reset_performance():
    with _lock, conn() as c: c.execute("DELETE FROM ads")
    bump()

def stats():
    c = conn()
    s = {r["source"]: r["n"] for r in c.execute("SELECT source, COUNT(DISTINCT campaign_id) n FROM ads GROUP BY source")}
    return {"requests": count_requests(), "campaigns_synthetic": s.get("synthetic", 0), "campaigns_imported": s.get("imported", 0),
            "db_path": DB_PATH, "version": VERSION}
