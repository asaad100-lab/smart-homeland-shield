"""python3 osm/run_cairo.py OUT.jsonl [--seeds N] : Cairo OSM scale sweep, hybrid design, 4 arms. Resumable."""
import json, os, sys, time, argparse
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT,"osm"))
import numpy as np
from pylayer import shs_py
import build_cairo as B
ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("--seeds", type=int, default=30); ap.add_argument("--dens", type=float, default=3.0); ap.add_argument("--spacing", type=float, default=0.0); ap.add_argument("--radii", default="2,5,10,20"); a = ap.parse_args()
ARMS = (("P", {}), ("source_only", dict(hop_limit=1)), ("epidemic", dict(epidemic=True)), ("snw8", dict(snw=8)))
done = set()
if os.path.exists(a.out):
    for l in open(a.out):
        if l.strip(): done.add(json.dumps(json.loads(l)["job"], sort_keys=True))
for R in [int(x) for x in a.radii.split(",")]:
    sp = a.spacing if a.spacing else max(1.0, R / 4.0)
    for s in range(1, a.seeds + 1):
        sc = None
        for arm, kw in ARMS:
            j = dict(R_km=R, pen=0.3, spacing_km=sp, seed=s, arm=arm, dens=a.dens)
            if json.dumps(j, sort_keys=True) in done: continue
            if sc is None: sc = B.build(R, s, 0.3, sp, dens=a.dens); sc["road"] = "urban"  # urban shadowing params (n=3.2, sigma=6)
            t0 = time.time()
            r = shs_py.run(sc, "ble", s, ttl=120.0, hop_limit=kw.get("hop_limit", 10), hybrid=True,
                           epidemic=kw.get("epidemic", False), snw=kw.get("snw", 0))
            r.update(job=j, layer="osm_hybrid", wall_s=round(time.time()-t0, 2), n_eq=sc["n_eq_total"], road_km=sc["road_km"])
            with open(a.out, "a") as f: f.write(json.dumps(r) + "\n")
print("done")
