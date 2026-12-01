"""Hybrid arm statistics (design option A). Run: python3 results/rerun/analyze_hybrid.py [FILES...]

Reads the hybrid jsonl shards, dedupes by job, and reports per arm:
  * delivery-to-centre (end-to-end, the headline) and delivery-to-beacon (radio layer),
  * first-delivery delay to centre (median/IQR over delivered runs),
  * Sub-GHz uplink wait and contention deferrals,
  * paired differences vs source-only (same cell+seed), with run-level 95% bootstrap CI.
Bootstrap: 10k resamples, rng seed 7 (same convention as the baselines study).
"""
import json, glob, os, sys, math
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
RNG = 7; NB = 10000
ARMS = ["P", "source_only", "epidemic", "snw8"]

def load(files):
    rs = {}
    for f in files:
        if not os.path.exists(f): continue
        for l in open(f):
            l = l.strip()
            if not l: continue
            try: d = json.loads(l)
            except json.JSONDecodeError: continue
            rs[json.dumps(d["job"], sort_keys=True)] = d
    return list(rs.values())

def boot_mean_ci(v, rng):
    v = np.asarray(v, float); n = len(v)
    if n == 0: return float("nan"), float("nan"), float("nan")
    idx = rng.integers(0, n, (NB, n))
    m = v[idx].mean(1)
    return v.mean(), float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))

def boot_med_ci(v, rng):
    v = np.asarray(v, float); n = len(v)
    if n == 0: return float("nan"), float("nan"), float("nan")
    idx = rng.integers(0, n, (NB, n))
    m = np.median(v[idx], axis=1)
    return float(np.median(v)), float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))

def paired(a, b, rng):
    """a,b: dict (cell,seed) -> value; paired diff a-b over shared keys."""
    ks = sorted(set(a) & set(b))
    d = np.array([a[k] - b[k] for k in ks], float)
    d = d[~np.isnan(d)]
    if len(d) == 0: return float("nan"), float("nan"), float("nan"), 0
    idx = rng.integers(0, len(d), (NB, len(d)))
    m = d[idx].mean(1)
    return d.mean(), float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5)), len(d)

def main():
    files = sys.argv[1:] or sorted(glob.glob("/tmp/hyb_p*.jsonl")) + [os.path.join(HERE, "py_hybrid.jsonl")]
    recs = load(files)
    if not recs:
        print("no hybrid records found"); return
    rng = np.random.default_rng(RNG)
    cells = sorted({r["job"]["group"] for r in recs})
    print("hybrid records: %d   cells: %s" % (len(recs), ",".join(cells)))
    print()
    print("== per arm (delivery to CENTRE = end-to-end, the headline)")
    print("%-12s %5s %5s %8s %18s %18s %10s %8s" % ("arm", "cells", "runs", "centre%", "centre% 95CI", "beacon% 95CI", "delay med", "IQR"))
    per = {}
    for arm in ARMS:
        sub = [r for r in recs if r["job"]["arm"] == arm]
        if not sub: continue
        vals = [float(np.mean(r["center_delivered"])) for r in sub]      # run-level: fraction of the 2 reports per run
        bvals = [float(np.mean(r["delivered"])) for r in sub]
        cm, cl, ch = boot_mean_ci(vals, rng)
        bm, bl, bh = boot_mean_ci(bvals, rng)
        dl = [t for r in sub for t in r["center_delay"] if t == t]
        q1, q3 = (np.percentile(dl, [25, 75]) if dl else (np.nan, np.nan))
        med = float(np.median(dl)) if dl else float("nan")
        per[arm] = sub
        print("%-12s %5d %5d %7.2f%% [%6.2f,%6.2f]  %6.2f%% [%6.2f,%6.2f]  %9.2f %6.1f-%.1f" % (
            arm, len({r["job"]["group"] for r in sub}), len(sub), 100 * cm, 100 * cl, 100 * ch,
            100 * bm, 100 * bl, 100 * bh, med, q1, q3))
    print()
    print("== per cell, centre delivery % (runs per cell)")
    hdr = "cell   " + "".join("%14s" % a for a in ARMS if a in per)
    print(hdr)
    for c in cells:
        row = "%-6s " % c
        for a in ARMS:
            if a not in per: continue
            v = [1.0 if d else 0.0 for r in per[a] if r["job"]["group"] == c for d in r["center_delivered"]]
            row += "%14s" % ("%.1f%% (n=%d)" % (100 * np.mean(v), len(v)) if v else "-")
        print(row)
    print()
    print("== paired centre delivery: P minus each arm (same cell+seed, percentage points)")
    def key(r): return (r["job"]["group"], r["job"]["seed"])
    def val(r):
        cd = r["center_delivered"]
        return float(np.mean([1.0 if d else 0.0 for d in cd]))
    base = {key(r): val(r) for r in per.get("P", [])}
    for a in ARMS:
        if a == "P" or a not in per: continue
        other = {key(r): val(r) for r in per[a]}
        m, l, h, n = paired(base, other, rng)
        print("  P - %-12s %+7.2f pp  [%+7.2f, %+7.2f]  n_pairs=%d" % (a, 100 * m, 100 * l, 100 * h, n))
    print()
    print("== uplink (Sub-GHz backhaul) and radio-layer diagnostics, arm P")
    sub = per.get("P", [])
    if sub:
        w = [r["uplink_wait_mean"] for r in sub if r["uplink_wait_mean"] == r["uplink_wait_mean"]]
        print("  mean uplink wait %.3f s (median %.3f), total uplink tx %d, contention deferrals %d" % (
            np.mean(w) if w else float("nan"), np.median(w) if w else float("nan"),
            sum(r["uplink_tx"] for r in sub), sum(r["uplink_defer"] for r in sub)))
        lost = [r for r in sub if any(r["delivered"]) and not any(r["center_delivered"])]
        print("  runs where a beacon received but the centre did not: %d / %d" % (len(lost), len(sub)))
        bh = [np.mean([1.0 if d else 0.0 for d in r["delivered"]]) for r in sub]
        ch = [np.mean([1.0 if d else 0.0 for d in r["center_delivered"]]) for r in sub]
        print("  beacon-layer %.2f%% -> centre %.2f%% (uplink loss %.2f pp)" % (
            100 * np.mean(bh), 100 * np.mean(ch), 100 * (np.mean(bh) - np.mean(ch))))
        tx = [r["tx_data"] for r in sub]
        print("  mean data transmissions per run %.1f" % np.mean(tx))

if __name__ == "__main__":
    main()
