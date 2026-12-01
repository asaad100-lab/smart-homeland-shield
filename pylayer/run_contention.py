"""Sub-GHz uplink contention cell: desert q=900 pen=.3, beacon spacing 2 km (< 3.5 km Sub-GHz range)."""
import json, sys, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from common import scenario as S
from pylayer import shs_py
out = sys.argv[1]
done = set()
if os.path.exists(out): done = {(json.loads(l)["job"]["arm"], json.loads(l)["job"]["seed"]) for l in open(out) if l.strip()}
for s in range(1, 31):
    sc = S.build("desert", 900, .3, 2, s)
    for arm, kw in (("P", {}), ("epidemic", dict(epidemic=True)), ("source_only", dict(hop_limit=1))):
        if (arm, s) in done: continue
        r = shs_py.run(sc, "ble", s, ttl=120.0, hybrid=True, epidemic=kw.get("epidemic", False), hop_limit=kw.get("hop_limit", 10))
        r["job"] = dict(arm=arm, seed=s, spacing_km=2, q=900, pen=.3, road="desert")
        open(out, "a").write(json.dumps(r) + "\n")
