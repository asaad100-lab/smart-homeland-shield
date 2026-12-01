"""Tables for the baseline arms + BLE range sweep. Run: python3 results/rerun/analyze_baselines.py"""
import json, os, sys, math
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))

def arm(j):
    if j.get("epidemic"): return "epidemic"
    if j.get("snw"): return "snw%d" % j["snw"]
    if j.get("hop_limit") == 1: return "source_only"
    return "P"
ARMS = ["P", "source_only", "epidemic", "snw4", "snw8", "snw16"]

def load(p):
    if not os.path.exists(p): return []
    out = []
    for l in open(p):
        l = l.strip()
        if l:
            try: out.append(json.loads(l))
            except json.JSONDecodeError: pass
    return out

def rows(recs, keyf):
    groups = {}
    for r in recs: groups.setdefault(keyf(r), []).append(r)
    out = []
    for k, rs in sorted(groups.items()):
        nruns = len(rs)
        deliv = [d for r in rs for d in r["delivered"]]
        hops = [h for r in rs for h in r["hops"] if not math.isnan(h)]
        delay = [d for r in rs for d in r["delay"] if not math.isnan(d)]
        tx = [r["tx_data"] for r in rs]
        pd = sum(r["pairs_delivered"] for r in rs); pt = sum(r["pairs_total"] for r in rs)
        direct = float(np.mean([h == 0 for h in hops])) if hops else float("nan")
        out.append((k, nruns, np.mean(deliv) * 100, pd, pt, 100.0 * pd / pt if pt else float("nan"),
                    direct * 100, np.median(delay) if delay else float("nan"),
                    np.median(tx), np.mean([r["wall_s"] for r in rs])))
    return out

def emit(title, rs, f):
    f.write("\n## %s\n\n" % title)
    f.write("| key | runs | delivery%% | pairs | pairs%% | direct%% | med delay s | med tx_data | mean wall_s |\n")
    f.write("|---|---|---|---|---|---|---|---|---|\n")
    for k, n, d, pd, pt, pp, dr, md, tx, w in rs:
        f.write("| %s | %d | %.1f | %d/%d | %.1f | %.1f | %.3f | %.0f | %.2f |\n" % (k, n, d, pd, pt, pp, dr, md, tx, w))

full = load(os.path.join(HERE, "py_full_baselines.jsonl"))
rng = load(os.path.join(HERE, "py_range_sweep.jsonl"))
with open(os.path.join(HERE, "tables_baselines.md"), "w") as f:
    f.write("# Baseline arms and BLE range sweep (py layer)\n")
    f.write("\nRecords: full sweep %d, range sweep %d\n" % (len(full), len(rng)))
    emit("Per arm, all matched cells", rows(full, lambda r: arm(r["job"])), f)
    emit("Per cell x arm (radios pooled as run)", rows(full, lambda r: "%s %s %s" % (r["job"]["group"], r["job"]["radio"], arm(r["job"]))), f)
    emit("Range sweep: per range x arm (BLE cells)", rows(rng, lambda r: "R=%s %s" % (r["job"].get("range_m"), arm(r["job"]))), f)
    emit("Range sweep: per cell x range x arm", rows(rng, lambda r: "%s R=%s %s" % (r["job"]["group"], r["job"].get("range_m"), arm(r["job"]))), f)
print("wrote tables_baselines.md: full=%d range=%d" % (len(full), len(rng)))
