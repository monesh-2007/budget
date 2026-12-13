import csv, io, pathlib
DEFAULT = pathlib.Path(__file__).parent / "data" / "marketing_requests.csv"

def parse(text):
    rows = []
    for r in csv.DictReader(io.StringIO(text)):
        r["budget_usd"] = int(float(r["budget_usd"])); r["secondary_limit_pct"] = float(r["secondary_limit_pct"])
        if r["secondary_limit_pct"].is_integer(): r["secondary_limit_pct"] = int(r["secondary_limit_pct"])
        r["incentive_cost_usd"] = float(r["incentive_cost_usd"]) if r.get("incentive_cost_usd") else 0.0
        r["outcome_value_usd"] = float(r["outcome_value_usd"]) if r.get("outcome_value_usd") else None
        rows.append(r)
    return rows

def load_default():
    return parse(DEFAULT.read_text(encoding="utf-8")) if DEFAULT.exists() else []
