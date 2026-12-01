"""Verify that SUMO started from the saved state reproduces the stored trace. python3 veins/check_state.py road q seed [long]"""
import sys, os
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT); sys.path.insert(0, HERE)
from common import spec, scenario
import vutil as P
road, q, seed = sys.argv[1], float(sys.argv[2]), int(sys.argv[3]); long = len(sys.argv) > 4
cfg = spec.ROADS[road]; t0 = cfg["t_event"] - spec.T_WARM
d = os.path.join(ROOT, "results", "veins_state", "%s%s_q%d_s%d" % (road, "LONG" if long else "", int(q), seed))
tr = scenario.load(road, q, seed, long)
tls = os.path.join(d, "tls.add.xml") if cfg["tls"] else None
import libsumo as ls
ls.start(["sumo"] + P.sumo_args(road, os.path.join(d, "routes.rou.xml"), tls, t0, t0 + 80, seed, os.path.join(d, "state.xml")))
ids = list(tr["ids"]); mx = 0; n = 0
while ls.simulation.getTime() < t0 + 70 - 1e-6:
    ls.simulation.step(); t = ls.simulation.getTime()
    k = int(np.argmin(np.abs(tr["t"] - t)))
    for v in ls.vehicle.getIDList():
        j = ids.index(v) if v in ids else None
        if j is None: mx = 1e9; continue
        dx = abs(ls.vehicle.getPosition(v)[0] - tr["X"][k, j]); mx = max(mx, dx); n += 1
ls.close(); print("compared", n, "positions, max |dx| =", mx)
