"""Aggregate raw JSONL runs into per-cell tables. Counts, Wilson intervals, median/IQR (no t-intervals on binary outcomes).
python3 analysis/aggregate.py   -> results/summary_all.csv"""
import csv, glob, json, math, os, sys
import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def wilson(k, n, z=1.96):
    if n == 0: return (float("nan"), float("nan"))
    p = k / n; d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))

def cellkey(job):
    return json.dumps({k: v for k, v in sorted(job.items()) if k not in ("seed",)}, sort_keys=True)

def load(path):
    rows = []
    for l in open(path):
        if l.strip(): rows.append(json.loads(l))
    return rows

def summarize(rows):
    n = len(rows)
    rep = [d for r in rows for d in r["delivered"]]
    k_rep = sum(rep); n_rep = len(rep)
    k_any = sum(1 for r in rows if any(r["delivered"])); k_both = sum(1 for r in rows if all(r["delivered"]))
    dl = [x for r in rows for x, d in zip(r["delay"], r["delivered"]) if d and x == x]
    hp = [x for r in rows for x, d in zip(r["hops"], r["delivered"]) if d and x == x]
    lo, hi = wilson(k_rep, n_rep)
    out = dict(n_runs=n, reports_delivered=k_rep, reports_total=n_rep, pdr=k_rep / n_rep if n_rep else float("nan"), pdr_lo=lo, pdr_hi=hi,
               runs_any=k_any, runs_both=k_both)
    if dl:
        out.update(delay_med=float(np.median(dl)), delay_q25=float(np.percentile(dl, 25)), delay_q75=float(np.percentile(dl, 75)), n_delay=len(dl))
    else:
        out.update(delay_med=float("nan"), delay_q25=float("nan"), delay_q75=float("nan"), n_delay=0)
    out["hops_med"] = float(np.median(hp)) if hp else float("nan")
    out["tx_data_per_run"] = float(np.mean([r["tx_data"] for r in rows]))
    out["tx_per_delivered_report"] = float(np.sum([r["tx_data"] for r in rows]) / k_rep) if k_rep else float("nan")
    out["cov60"] = float(np.nanmean([r["cov60"] for r in rows]))
    out["n_veh_mean"] = float(np.mean([r["n_veh"] for r in rows]))
    return out

def main():
    files = sorted(glob.glob(os.path.join(ROOT, "results", "raw", "*.jsonl")))
    allrows = []
    for f in files:
        rows = load(f); cells = {}
        for r in rows: cells.setdefault((r["layer"], cellkey(r["job"])), []).append(r)
        extra = {}
        for (layer, ck), rs in cells.items():
            if layer.startswith("py") and json.loads(ck).get("group", "").startswith("X"):
                sub = [r for r in rs if r["job"]["seed"] <= 15]
                if sub: extra[(layer + "_s1-15", ck)] = sub
        cells.update(extra)
        for (layer, ck), rs in cells.items():
            job = json.loads(ck); s = summarize(rs)
            allrows.append(dict(layer=layer, file=os.path.basename(f), **{k: job.get(k, "") for k in
                ("group", "road", "q", "pen", "spacing_km", "radio", "hello", "ttl", "hop_limit", "spray_cap", "lbt", "fleet_mult", "long")}, **s))
    out = os.path.join(ROOT, "results", "summary_all.csv")
    if allrows:
        keys = list(allrows[0].keys())
        with open(out, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=keys); w.writeheader(); [w.writerow(r) for r in allrows]
    print("cells:", len(allrows), "->", out)
if __name__ == "__main__": main()
