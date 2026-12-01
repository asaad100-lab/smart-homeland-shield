"""python3 pylayer/run_batch.py full|matched  OUT.jsonl [--hardcut] [--seeds N]   (resumable)"""
import json, os, sys, time, argparse
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
import numpy as np
from common import scenario as S, spec, matrix
from pylayer import shs_py

ap = argparse.ArgumentParser(); ap.add_argument("which"); ap.add_argument("out"); ap.add_argument("--hardcut", action="store_true")
ap.add_argument("--seeds", type=int, default=30); ap.add_argument("--part", default="0/1")
a = ap.parse_args()
if os.path.isfile(a.which):
    jobs = [json.loads(l) for l in open(a.which) if l.strip()]
else:
    cells = matrix.full() if a.which == "full" else matrix.matched()
    jobs = matrix.jobs(cells, range(1, a.seeds + 1))
pi, pn = map(int, a.part.split("/")); jobs = jobs[pi::pn]
def key(j): return json.dumps({k: v for k, v in j.items()}, sort_keys=True)
done = set()
if os.path.exists(a.out): done = {key(json.loads(l)["job"]) for l in open(a.out) if l.strip()}
cache = {}
for j in jobs:
    if key(j) in done: continue
    t0 = time.time()
    sc = S.build(j["road"], j["q"], j["pen"], j["spacing_km"], j["seed"], long=j.get("long", False), fleet_mult=j.get("fleet_mult", 1.0))
    ttl = j.get("ttl", 120.0)
    r = shs_py.run(sc, j["radio"], j["seed"], hello=j.get("hello", 1.0), ttl=ttl, hop_limit=j.get("hop_limit", 10),
                   shadow=not a.hardcut, lbt=j.get("lbt", False), spray_cap=j.get("spray_cap", 0), dt=0.1 if ttl <= 120 else 0.25,
                   resend_min=j.get("resend_min", 1.0), backhaul=j.get("backhaul", 0.1),
                   range_m=j.get("range_m"), epidemic=j.get("epidemic", False), snw=j.get("snw", 0))
    r.update(job=j, layer="py_hardcut" if a.hardcut else "py_shadow", wall_s=round(time.time() - t0, 2))
    with open(a.out, "a") as f: f.write(json.dumps(r) + "\n")
print("done")
