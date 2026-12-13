"""CLI: python run_evals.py [path/to/requests.csv]  -> prints an eval report."""
import pathlib, sys
from agent import run_agent
from evaluator import CHECKS, evaluate
import store
from requests_io import DEFAULT, parse

store.init()

rows = parse(pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else DEFAULT).read_text(encoding="utf-8"))
tot, ok, hold, bad = {c: 0 for c in CHECKS}, 0, 0, []
for r in rows:
    p = run_agent(r); w = evaluate(r, p)
    hold += not p["alloc"]
    for k, v in w.items(): tot[k] += v
    if all(w.values()): ok += 1
    else: bad.append(r["case_id"])
print(f"{len(rows)} requests | {ok} pass ({ok / len(rows):.0%}) | {hold} held back entirely")
for k, v in tot.items(): print(f"  {k:<10} {v}/{len(rows)}")
if bad: print("failed:", ", ".join(bad[:30]))
