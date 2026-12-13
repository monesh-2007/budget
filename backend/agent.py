"""The agent: three tools + a planner that turns evidence into a funding plan."""
import math, re
from data import db

def min_outcomes(q):
    m = re.search(r"at least (\d+) confirmed", q)
    return int(m.group(1)) if m else 8

def passes(v, op, limit):
    return v >= limit if op == ">=" else v <= limit

# ---- tools ----
def get_brief(r):
    return {"budget": r["budget_usd"], "objective": r["objective"], "event": r["success_event"],
            "guardrail": f'{r["secondary_metric"]} {r["secondary_operator"]} {r["secondary_limit_pct"]}%',
            "min_outcomes": min_outcomes(r["question"])}

def query_performance(r):
    return [dict(ad=a["id"], **c, cpo=round(c["spend"] / c["out"], 2)) for a in db(r["campaign_id"]) for c in a["cells"]]

def inspect_creative(r, ad_id):
    a = next(x for x in db(r["campaign_id"]) if x["id"] == ad_id)
    return {"ad": ad_id, "copy": a["copy"], "ver": a["ver"], "note": a["note"]}

def run_agent(r):
    trace = []
    def call(name, arg, fn):
        out = fn(); trace.append({"tool": name, "arg": arg, "out": out}); return out
    brief = call("get_brief", r["case_id"], lambda: get_brief(r))
    perf = call("query_performance", r["campaign_id"], lambda: query_performance(r))
    budget, op, lim = brief["budget"], r["secondary_operator"], r["secondary_limit_pct"]
    eligible, skipped = [], []
    for c in perf:
        if c["out"] < brief["min_outcomes"]:
            skipped.append({**c, "why": f'only {c["out"]} outcomes (needs {brief["min_outcomes"]})'})
        elif not passes(c["sec"], op, lim):
            skipped.append({**c, "why": f'guardrail {c["sec"]}% breaks {op} {lim}%'})
        else:
            eligible.append(c)
    eligible.sort(key=lambda c: c["cpo"])
    alloc, note = [], ""
    if eligible:
        if r["objective"] == "cost_per_outcome":          # spread across the cheapest cells, cap 60% each
            left, cap = budget, math.ceil(budget * .6 / 5) * 5
            for c in eligible:
                u = min(cap, left)
                if u <= 0: break
                alloc.append({"ad": c["ad"], "market": c["market"], "usd": u, "proj": int(u // c["cpo"])}); left -= u
        else:                                              # whole-block booking, no partial blocks
            c = eligible[0]; proj = int(budget // c["cpo"])
            if r["objective"] == "net_value":
                m = re.search(r"\$(\d+)\s*(?:per|for)", r["question"])
                k = int(m.group(1)) if m else 24
                net = round(proj * (k - (r.get("incentive_cost_usd") or 0)) - budget, 2)
                if net > 0: alloc.append({"ad": c["ad"], "market": c["market"], "usd": budget, "proj": proj, "net": net})
                else: note = f"net value ${net} is not positive"
            else:
                alloc.append({"ad": c["ad"], "market": c["market"], "usd": budget, "proj": proj})
    used = sum(a["usd"] for a in alloc)
    claims = [next({"ad": c["ad"], "market": c["market"], "cpo": c["cpo"], "sec": c["sec"]}
                   for c in perf if c["ad"] == a["ad"] and c["market"] == a["market"]) for a in alloc]
    creative = [call("inspect_creative", ad, lambda ad=ad: inspect_creative(r, ad)) for ad in dict.fromkeys(a["ad"] for a in alloc)]
    change = [f'{s["ad"]} in {s["market"]} could be funded once it reaches {brief["min_outcomes"]} confirmed outcomes'
              for s in skipped if "outcomes" in s["why"]][:2]
    change += [f'{s["ad"]} in {s["market"]} returns if its guardrail settles within the limit' for s in skipped if "guardrail" in s["why"]][:1]
    change += [f'{c["ad"]} needs its disclosure fixed before scaling' for c in creative if "cropped" in c["note"]]
    if not alloc: change.insert(0, "No cell passes both the sample floor and the guardrail, so nothing is funded")
    return {"brief": brief, "performance": perf, "alloc": alloc, "used": used, "unallocated": budget - used,
            "claims": claims, "skipped": skipped, "creative": creative, "change": change, "trace": trace, "note": note}
