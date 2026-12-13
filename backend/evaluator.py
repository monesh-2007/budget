"""Evaluator: re-reads the raw data itself and never trusts the agent's own numbers."""
from agent import min_outcomes, passes
from data import db

CHECKS = ["evidence", "claims", "limits", "restraint"]

def evaluate(r, plan):
    raw = [dict(ad=a["id"], **c) for a in db(r["campaign_id"]) for c in a["cells"]]
    find = lambda ad, m: next(x for x in raw if x["ad"] == ad and x["market"] == m)
    op, lim, floor = r["secondary_operator"], r["secondary_limit_pct"], min_outcomes(r["question"])
    tools = [t["tool"] for t in plan["trace"]]
    funded = {a["ad"] for a in plan["alloc"]}
    w = {}
    w["evidence"] = "get_brief" in tools and "query_performance" in tools and all(
        any(t["tool"] == "inspect_creative" and t["arg"] == ad for t in plan["trace"]) for ad in funded)
    w["claims"] = all(abs(find(c["ad"], c["market"])["spend"] / find(c["ad"], c["market"])["out"] - c["cpo"]) < .011
                      and find(c["ad"], c["market"])["sec"] == c["sec"] for c in plan["claims"])
    w["limits"] = plan["used"] <= r["budget_usd"] and all(
        find(a["ad"], a["market"])["out"] >= floor and passes(find(a["ad"], a["market"])["sec"], op, lim)
        for a in plan["alloc"]) and (r["objective"] == "cost_per_outcome" or
        (len(plan["alloc"]) <= 1 and all(a["usd"] == r["budget_usd"] for a in plan["alloc"])))
    any_ok = any(x["out"] >= floor and passes(x["sec"], op, lim) for x in raw)
    w["restraint"] = any_ok or not plan["alloc"]
    return w
