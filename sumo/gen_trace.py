"""One SUMO run per (road, flow, seed); 1 Hz positions of every vehicle -> npz.

Poisson departures are drawn explicitly (seeded). Every vehicle carries a uniform draw u
(seeded); a vehicle is 'equipped' in a configuration when u < penetration. Equipment never
changes vehicle dynamics, so one trace serves every penetration.
Usage: python3 sumo/gen_trace.py --road desert --q 300 --seed 1 [--long] --out FILE.npz
"""
import argparse, json, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from common import spec
NETS = os.path.join(HERE, "nets")

VTYPES = """
  <vType id="car" carFollowModel="Krauss" accel="2.6" decel="4.5" emergencyDecel="9.0" sigma="0.5" length="5.0" minGap="2.5" maxSpeed="%.2f" speedFactor="normc(0.92,0.05,0.70,1.20)" speedDev="0.0"/>
  <vType id="truck" carFollowModel="Krauss" accel="1.3" decel="4.0" emergencyDecel="9.0" sigma="0.5" length="12.0" minGap="3.0" maxSpeed="%.2f" speedFactor="normc(0.80,0.04,0.60,0.95)" speedDev="0.0"/>
  <vType id="slow" carFollowModel="Krauss" accel="1.0" decel="3.5" emergencyDecel="9.0" sigma="0.5" length="6.0" minGap="3.0" maxSpeed="%.2f" speedFactor="normc(0.62,0.05,0.45,0.80)" speedDev="0.0"/>
"""

def write_routes(road, q_lane, seed, t_end, path):
    cfg = spec.ROADS[road]
    rng = np.random.default_rng([seed, 101, int(q_lane)])
    vmax = cfg["vlim"] / 3.6
    rate = q_lane * cfg["lanes"] / 3600.0          # per direction
    vehs = []
    for d in ("fwd", "bwd"):
        t = 0.0
        while True:
            t += rng.exponential(1.0 / rate)
            if t > t_end: break
            u = rng.random()
            vt = "car" if u < 0.85 else ("truck" if u < 0.95 else "slow")
            vehs.append((t, d, vt))
    vehs.sort(key=lambda v: v[0])
    ueq = np.random.default_rng([seed, 555, int(q_lane)]).random(len(vehs))
    lines = ['<routes>', VTYPES % (1.2 * vmax, min(80 / 3.6, 1.2 * vmax), min(60 / 3.6, 1.2 * vmax))]
    for d in ("fwd", "bwd"):
        lines.append('  <route id="r_%s" edges="%s"/>' % (d, " ".join(cfg[d])))
    meta = []
    for n, (t, d, vt) in enumerate(vehs):
        vid = "%s_%d" % (d, n)
        lines.append('  <vehicle id="%s" type="%s" route="r_%s" depart="%.2f" departSpeed="desired" departLane="best"/>' % (vid, vt, d, t))
        meta.append((vid, d, vt, float(ueq[n])))
    lines.append('</routes>')
    open(path, "w").write("\n".join(lines))
    return meta

def tls_file(road, seed, path):
    import make_net
    net = os.path.join(NETS, spec.ROADS[road]["net"])
    ids = sorted(make_net.tls_link_counts(net))
    rng = np.random.default_rng([seed, 202])
    make_net.write_tls_program(net, path, {t: float(rng.uniform(0, 90)) for t in ids})
    return path

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--road", required=True); ap.add_argument("--q", type=float, required=True)
    ap.add_argument("--seed", type=int, required=True); ap.add_argument("--long", action="store_true")
    ap.add_argument("--out", required=True); ap.add_argument("--keep-routes", default=None)
    ap.add_argument("--keep", default=None, help="directory that receives routes, tls program and state (for Veins)")
    a = ap.parse_args()
    import libsumo as ls
    cfg = spec.ROADS[a.road]
    t_after = spec.T_AFTER_LONG if a.long else spec.T_AFTER_STD
    t_ev = cfg["t_event"]; t_end = t_ev + t_after
    wd = "/tmp/gt_%s_%d_%d" % (a.road, int(a.q), a.seed); os.makedirs(wd, exist_ok=True)
    rou = a.keep_routes or os.path.join(wd, "r.rou.xml")
    meta = write_routes(a.road, a.q, a.seed, t_end, rou)
    sys.path.insert(0, HERE)
    cmd = ["-n", os.path.join(NETS, cfg["net"]), "-r", rou, "--begin", "0", "--end", str(t_end),
           "--step-length", "1.0", "--seed", str(a.seed), "--no-step-log", "true", "--no-warnings", "true",
           "--time-to-teleport", "-1", "--max-depart-delay", "600", "--lateral-resolution", "0"]
    if cfg["tls"]:
        cmd += ["--additional-files", tls_file(a.road, a.seed, os.path.join(wd, "tls.add.xml"))]
    # phase 1: run to t_event - T_WARM and save the state; phase 2: restart from that state (fresh seeded RNG) and record.
    # Veins starts SUMO from the very same state, so its mobility is identical to the trace used by the other layers.
    t0 = t_ev - spec.T_WARM
    state = os.path.join(wd, "state.xml")
    ls.start(["sumo"] + cmd[:cmd.index("--end") + 1] + [str(t0 + 1)] + cmd[cmd.index("--end") + 2:])
    while ls.simulation.getTime() < t0 - 1e-6:
        ls.simulation.step()
    ls.simulation.saveState(state)
    ls.close()
    cmd2 = list(cmd); cmd2[cmd2.index("--begin") + 1] = str(t0); cmd2 += ["--load-state", state]
    ls.start(["sumo"] + cmd2)
    info = {m[0]: i for i, m in enumerate(meta)}
    rec = {}; ts = []

    def sample():
        t = ls.simulation.getTime(); ts.append(t)
        for vid in ls.vehicle.getIDList():
            rec.setdefault(vid, {})[len(ts) - 1] = ls.vehicle.getPosition(vid)[0]
    sample()
    while ls.simulation.getTime() < t_end - 1e-6:
        ls.simulation.step()
        sample()
    ls.close()
    ids = sorted(rec); T = len(ts)
    X = np.full((T, len(ids)), np.nan, np.float32)
    for j, v in enumerate(ids):
        for ti, x in rec[v].items(): X[ti, j] = x
    mi = [meta[info[v]] for v in ids]
    np.savez_compressed(a.out, t=np.array(ts), X=X, ids=np.array(ids),
                        dirn=np.array([1.0 if m[1] == "fwd" else -1.0 for m in mi], np.float32),
                        vtype=np.array([m[2] for m in mi]), u=np.array([m[3] for m in mi], np.float64),
                        road=a.road, q=a.q, seed=a.seed, t_event=t_ev, L=cfg["L"])
    if a.keep:
        import shutil
        os.makedirs(a.keep, exist_ok=True)
        for f, n in ((rou, "routes.rou.xml"), (state, "state.xml")): shutil.copy(f, os.path.join(a.keep, n))
        if cfg["tls"]: shutil.copy(os.path.join(wd, "tls.add.xml"), os.path.join(a.keep, "tls.add.xml"))
    print(json.dumps(dict(road=a.road, q=a.q, seed=a.seed, n=len(ids), T=T)))
if __name__ == "__main__":
    main()
