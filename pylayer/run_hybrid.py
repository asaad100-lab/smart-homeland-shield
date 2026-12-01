"""Hybrid arm (design option A): vehicles BLE only, beacons forward to the centre over Sub-GHz.

  python3 pylayer/run_hybrid.py hybrid  OUT.jsonl [--seeds N]
  python3 pylayer/run_hybrid.py verify  OUT.jsonl [--cells X1,X3] [--seeds N]

Same cells and seeds as the deduplicated baselines study (the 9 independent matched cells).
Arms: P (hop_limit 10), source_only (hop_limit 1), epidemic, snw8 - identical definitions to
results/rerun/analyze_baselines.py. Resumable: existing (job) keys in OUT.jsonl are skipped.
"""
import json, os, sys, time, argparse
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
import numpy as np
from common import scenario as S, spec, matrix
from pylayer import shs_py

# the 9 independent cells (X5,X6,X7,X10 dropped: literal duplicates of X1,X2,X3,X8)
DROP = {"X5", "X6", "X7", "X10"}
CELLS = [c for c in matrix.matched() if c["group"] not in DROP]

def arms(cell):
    out = []
    for name, kw in (("P", dict()),
                     ("source_only", dict(hop_limit=1)),
                     ("epidemic", dict(epidemic=True)),
                     ("snw8", dict(snw=8))):
        j = {k: v for k, v in cell.items() if k != "group"}
        j.update(kw); j["arm"] = name; j["group"] = cell["group"]
        out.append(j)
    return out

def key(j):
    return json.dumps({k: v for k, v in j.items() if k != "group"}, sort_keys=True)

def run_one(j, hybrid):
    sc = S.build(j["road"], j["q"], j["pen"], j["spacing_km"], j["seed"],
                 long=j.get("long", False), fleet_mult=j.get("fleet_mult", 1.0))
    ttl = j.get("ttl", 120.0)
    t0 = time.time()
    r = shs_py.run(sc, j["radio"], j["seed"], hello=j.get("hello", 1.0), ttl=ttl,
                   hop_limit=j.get("hop_limit", 10), shadow=True, lbt=j.get("lbt", False),
                   spray_cap=j.get("spray_cap", 0), dt=0.1 if ttl <= 120 else 0.25,
                   resend_min=j.get("resend_min", 1.0), backhaul=j.get("backhaul", 0.1),
                   range_m=j.get("range_m"), epidemic=j.get("epidemic", False),
                   snw=j.get("snw", 0), hybrid=hybrid)
    r.update(job=j, layer="py_hybrid" if hybrid else "py_shadow", wall_s=round(time.time() - t0, 2))
    return r

ap = argparse.ArgumentParser()
ap.add_argument("which", choices=["hybrid", "verify"])
ap.add_argument("out")
ap.add_argument("--seeds", type=int, default=30)
ap.add_argument("--cells", default="")
ap.add_argument("--part", default="0/1")
a = ap.parse_args()

done = set()
if os.path.exists(a.out):
    for l in open(a.out):
        l = l.strip()
        if l:
            try: done.add(key(json.loads(l)["job"]))
            except Exception: pass

if a.which == "hybrid":
    sel = [c for c in CELLS if (not a.cells or c["group"] in a.cells.split(","))]
    jobs = []
    for c in sel:
        for j in arms(c):
            for s in range(1, a.seeds + 1):
                jobs.append(dict(j, seed=s))
    # arm-major order so the headline P numbers land first
    jobs.sort(key=lambda j: ({"P": 0, "source_only": 1, "epidemic": 2, "snw8": 3}[j["arm"]],
                             j["group"], j["seed"]))
    todo = [j for j in jobs if key(j) not in done]
    pi, pn = map(int, a.part.split("/")); todo = todo[pi::pn]
    print("hybrid: %d total, %d todo" % (len(jobs), len(todo)), flush=True)
    for j in todo:
        r = run_one(j, True)
        with open(a.out, "a") as f: f.write(json.dumps(r) + "\n")
    print("done", flush=True)
else:
    ref = os.path.join(ROOT, "results", "raw", "py_matched.jsonl")
    want = [json.loads(l) for l in open(ref) if l.strip()]
    if a.cells:
        want = [w for w in want if w["job"]["group"] in a.cells.split(",")]
    want = [w for w in want if w["job"]["seed"] <= a.seeds]
    bad = 0
    for w in want:
        j = dict(w["job"]); j["arm"] = "P"
        if key(j) in done: continue
        r = run_one(j, False)
        same = (r["delivered"] == w["delivered"] and
                all((np.isnan(x) and np.isnan(y)) or abs(x - y) < 1e-9 for x, y in zip(r["delay"], w["delay"])) and
                abs(r["tx_data"] - w["tx_data"]) < 1e-9 and abs(r["tx_hello"] - w["tx_hello"]) < 1e-9 and
                r["pairs_delivered"] == w["pairs_delivered"])
        if not same: bad += 1
        r["match"] = bool(same)
        with open(a.out, "a") as f: f.write(json.dumps(r) + "\n")
    print("verify: %d checked, %d mismatches" % (len(want), bad), flush=True)
