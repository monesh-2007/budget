import time
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
import store
from agent import run_agent
from evaluator import CHECKS, evaluate
from requests_io import load_default, parse

@asynccontextmanager
async def lifespan(_):
    store.init()
    if store.count_requests() == 0:                     # first run: load the bundled CSV, if present
        rows = load_default()
        if rows: store.import_requests(rows)
    yield

app = FastAPI(title="Budget Agent", lifespan=lifespan)
app.add_middleware(GZipMiddleware, minimum_size=800)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

def etag304(req: Request, tag: str):
    """Return (304 response | None, headers). The tag includes boot time + data version, so it can't go stale."""
    tag = f'W/"{store.BOOT}-{store.VERSION}-{tag}"'
    h = {"ETag": tag, "Cache-Control": "no-cache"}
    return (Response(status_code=304, headers=h) if req.headers.get("if-none-match") == tag else None), h

async def body_text(req: Request):
    t = (await req.body()).decode("utf-8-sig")
    if not t.strip(): raise HTTPException(400, "empty body: send the CSV text with Content-Type: text/csv")
    return t

@app.get("/api/health")
def health():
    return {"ok": True, **store.stats()}

@app.get("/api/requests")
def requests_list(q: str = "", objective: str = "", campaign: str = "", page: int = Query(1, ge=1), size: int = Query(50, ge=1, le=200)):
    items, total = store.query_requests(q.strip(), objective, campaign, size, (page - 1) * size)
    return {"items": items, "total": total, "page": page, "size": size}

@app.get("/api/campaigns/{cid}/performance")
def performance(cid: str):
    return {"campaign_id": cid, "ads": store.campaign(cid)}

@app.post("/api/import/requests")
async def import_requests(req: Request):
    try: rows = parse(await body_text(req))
    except (KeyError, ValueError) as e: raise HTTPException(400, f"bad requests CSV: {e}")
    if not rows: raise HTTPException(400, "no rows found")
    return {"loaded": store.import_requests(rows)}

@app.post("/api/import/performance")
async def import_perf(req: Request):
    """CSV columns: campaign_id, ad_id, market, spend_usd, outcomes, secondary_rate_pct  (+ optional copy, version, note, clicks, pending)."""
    try: return store.import_performance(await body_text(req))
    except ValueError as e: raise HTTPException(400, str(e))

@app.delete("/api/import/performance")
def reset_perf():
    store.reset_performance(); return store.stats()

@app.get("/api/run/{case_id}")
def run(case_id: str, req: Request):
    not_modified, h = etag304(req, case_id)
    if not_modified: return not_modified
    out = store.RUNS.get(case_id)
    if out is None:
        r = store.get_request(case_id)
        if not r: raise HTTPException(404, "unknown case_id")
        plan = run_agent(r); checks = evaluate(r, plan)
        out = store.RUNS[case_id] = {"request": r, "plan": plan, "checks": checks, "passed": all(checks.values())}
    return Response(content=__import__("json").dumps(out), media_type="application/json", headers=h)

@app.get("/api/evals")
def evals(req: Request, refresh: bool = False):
    not_modified, h = etag304(req, "evals")
    if not_modified and not refresh: return not_modified
    cached = store.EVALS.get("all")
    if cached is None or refresh:
        t0, totals, failed, ok = time.perf_counter(), {c: 0 for c in CHECKS}, [], 0
        rows = store.all_requests()
        for r in rows:
            w = evaluate(r, run_agent(r))
            for k, v in w.items(): totals[k] += v
            if all(w.values()): ok += 1
            else: failed.append(r["case_id"])
        cached = store.EVALS["all"] = {"total": len(rows), "passed": ok, "checks": totals, "failed": failed[:100],
                                        "ms": round((time.perf_counter() - t0) * 1000)}
    return Response(content=__import__("json").dumps(cached), media_type="application/json", headers=h)
