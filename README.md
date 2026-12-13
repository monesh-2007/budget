# Budget Agent

An ad-budget allocation agent with an evaluator. Python (FastAPI) backend, React (Vite) frontend.

## Run it
```bash
# terminal 1 - backend
cd backend && python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app:app --reload --port 8000

# terminal 2 - frontend
cd frontend && npm install && npm run dev      # opens http://localhost:5173
```
CLI evals without the UI: `cd backend && python run_evals.py [requests.csv]`

## How it works
- `backend/agent.py`: tools `get_brief`, `query_performance`, `inspect_creative`, then a planner. It drops cells below the sample floor or breaking the client's guardrail, ranks the rest, and allocates by objective (cost per outcome: spread across cheapest cells; max outcomes / net value: one whole block, or hold the money).
- `backend/evaluator.py`: re-reads raw data and checks evidence, claims, limits, restraint for every request.
- `backend/data.py`: **synthetic** deterministic delivery results per campaign. Replace `db()` with your real SQLite/extract queries, and the agent and evals pick them up unchanged.
- The CSV in `backend/data/` loads on start; the UI can also upload another one.

## Not yet covered
Audit-floor gating, dashboard vs signed-snapshot reconciliation, A/B attribution claims, peer-benchmark ideas, and partial-audit worst-case math need the real audit and extract data.

## Data and API layer
- **SQLite** (`backend/data/budget.db`, created on first run; override with `BUDGET_DB=/path/to.db`). Tables `requests`, `ads`, `cells`, with indexes on campaign and objective, WAL mode, one connection per thread.
- **Caches**: campaign data, agent runs and eval results are held in memory and cleared together whenever an import happens. Responses carry ETags that include the data version, so the browser gets `304 Not Modified` for unchanged runs.
- **Endpoints**: `GET /api/health`, `GET /api/requests?q=&objective=&campaign=&page=&size=`, `GET /api/campaigns/{id}/performance`, `GET /api/run/{case_id}`, `GET /api/evals[?refresh=true]`, `POST /api/import/requests`, `POST /api/import/performance`, `DELETE /api/import/performance`. Responses are gzip-compressed.
- **Plugging in real data**: POST a performance CSV with columns `campaign_id, ad_id, market, spend_usd, outcomes, secondary_rate_pct` (optional: `copy, version, note, clicks, pending`). It replaces those campaigns' synthetic rows in one transaction; the agent and evaluator use it immediately. Campaigns you don't import stay synthetic.
