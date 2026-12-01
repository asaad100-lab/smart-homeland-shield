"""Batch runner for layer (c). Jobs come from a JSONL file (one config per line); results are appended to a JSONL file.
python3 ns3/run_batch.py JOBS.jsonl OUT.jsonl"""
import json, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cosim
import numpy as np
from common import scenario as S, spec, metrics
from pylayer.shs_py import service_rate

def key(j): return json.dumps(j, sort_keys=True)

def run_job(j):
    sc = S.build(j["road"], j["q"], j["pen"], j["spacing_km"], j["seed"], long=j.get("long", False),
                 fleet_mult=j.get("fleet_mult", 1.0), t_after=j.get("t_after"))
    radio = j["radio"]; r = spec.RADIO[radio]
    hello = j.get("hello", 1.0); ttl = j.get("ttl", 120.0)
    t_end = min(float(sc["t"][-1]), ttl + 30.0) + spec.T_WARM
    X = sc["X"]
    cfg = dict(range_m=r["range_m"], ttl=ttl, hop_limit=j.get("hop_limit", 10), cap=service_rate(radio, hello), hello=hello,
               grid=j.get("grid", 0.02 if ttl <= 120 else 0.25), t_end=t_end, data_bytes=r["data_bytes"],
               hello_bytes=r["hello_bytes"], gen=spec.T_WARM, spray_cap=j.get("spray_cap", 0))
    t0 = time.time()
    res = cosim.run(X, sc["n_veh"], sc["n_beacons"], sc["src"], cfg, j["seed"])
    k0 = int(np.argmin(np.abs(sc["t"])))
    m = metrics.from_deliveries(res["deliv"], sc["n_beacons"], res["when"], X, sc["n_veh"], sc["ev_x"], k0,
                                res["tx_data"], res["tx_hello"], dict(n_veh=sc["n_veh"], n_beacons=sc["n_beacons"]))
    m.update(job=j, layer="ns3", wall_s=round(time.time() - t0, 2))
    return m

if __name__ == "__main__":
    jobs = [json.loads(l) for l in open(sys.argv[1]) if l.strip()]
    done = set()
    if os.path.exists(sys.argv[2]):
        done = {key(json.loads(l)["job"]) for l in open(sys.argv[2]) if l.strip()}
    for j in jobs:
        if key(j) in done: continue
        m = run_job(j)
        with open(sys.argv[2], "a") as f: f.write(json.dumps(m) + "\n")
        print(j["road"], j["seed"], m["delivered"], [round(x, 2) for x in m["delay"]], m["wall_s"], flush=True)
