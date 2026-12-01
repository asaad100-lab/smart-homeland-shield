"""Generate Poisson departures and run SUMO, writing 1 Hz position traces.

SUMO 1.28's <flow ... period="exp(x)"> ignores the mean of the exponential
distribution, so departures are generated here as explicit <vehicle> elements
with exponential inter-arrival times drawn from a seeded RNG.

Usage:
  python3 run_traces.py --scn desert --seed 1 --out traces/desert_s1.npz
"""
import argparse
import json
import math
import os
import subprocess
import sys
import xml.etree.ElementTree as ET

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
NETS = os.path.join(HERE, "nets")
BIN = os.path.join(os.path.expanduser("~"), ".local", "bin")
SUMO = os.path.join(BIN, "sumo") if os.path.exists(os.path.join(BIN, "sumo")) else "sumo"

SCN = {
    "desert": dict(net="desert/desert.net.xml", L=50000.0, q=300.0, vlim=120.0,
                   routes={"fwd": ["E0"], "bwd": ["E1"]},
                   edges_start={"fwd": "E0", "bwd": "E1"},
                   t_event=1800.0, t_end=2000.0, tls=False),
    "urban": dict(net="urban/urban.net.xml", L=12000.0, q=900.0, vlim=60.0,
                  routes={"fwd": ["F%d" % i for i in range(9)],
                          "bwd": ["B%d" % i for i in range(8, -1, -1)]},
                  edges_start={"fwd": "F0", "bwd": "B8"},
                  t_event=1200.0, t_end=1400.0, tls=True),
}

VTYPES = """
  <vType id="car" carFollowModel="Krauss" accel="2.6" decel="4.5" emergencyDecel="9.0"
         sigma="0.5" length="5.0" minGap="2.5" maxSpeed="%.2f"
         speedFactor="normc(0.92,0.05,0.70,1.20)" speedDev="0.0"/>
  <vType id="truck" carFollowModel="Krauss" accel="1.3" decel="4.0" emergencyDecel="9.0"
         sigma="0.5" length="12.0" minGap="3.0" maxSpeed="%.2f"
         speedFactor="normc(0.80,0.04,0.60,0.95)" speedDev="0.0"/>
  <vType id="slow" carFollowModel="Krauss" accel="1.0" decel="3.5" emergencyDecel="9.0"
         sigma="0.5" length="6.0" minGap="3.0" maxSpeed="%.2f"
         speedFactor="normc(0.62,0.05,0.45,0.80)" speedDev="0.0"/>
"""


def poisson_departures(rng, rate_veh_s, t0, t1):
    """Exponential inter-arrival times, generated explicitly (not via SUMO flow exp())."""
    times = []
    t = t0
    while True:
        t += rng.exponential(1.0 / rate_veh_s)
        if t > t1:
            break
        times.append(t)
    return times


def write_routes(scn, seed, path):
    cfg = SCN[scn]
    rng = np.random.default_rng([seed, 101])
    vmax = cfg["vlim"] / 3.6
    lines = ['<routes>', VTYPES % (1.2 * vmax, min(80 / 3.6, 1.2 * vmax), min(60 / 3.6, 1.2 * vmax))]
    for d in ("fwd", "bwd"):
        lines.append('  <route id="r_%s" edges="%s"/>' % (d, " ".join(cfg["routes"][d])))
    # departures per direction: q veh/h for the whole carriageway (both lanes)
    rate = cfg["q"] / 3600.0
    vehs = []
    for d in ("fwd", "bwd"):
        for t in poisson_departures(rng, rate, 0.0, cfg["t_end"]):
            u = rng.random()
            vt = "car" if u < 0.85 else ("truck" if u < 0.95 else "slow")
            vehs.append((t, d, vt))
    # SUMO requires the route file sorted by departure time across all routes
    vehs.sort(key=lambda v: v[0])
    kinds = []
    for n, (t, d, vt) in enumerate(vehs):
        vid = "%s_%d" % (d, n)
        lines.append('  <vehicle id="%s" type="%s" route="r_%s" depart="%.2f" '
                     'departSpeed="desired" departLane="best"/>' % (vid, vt, d, t))
        kinds.append((vid, d, vt))
    lines.append('</routes>')
    with open(path, "w") as f:
        f.write("\n".join(lines))
    return kinds


def run_sumo(scn, seed, workdir, tls_add=None):
    cfg = SCN[scn]
    rou = os.path.join(workdir, "routes.rou.xml")
    fcd = os.path.join(workdir, "fcd.xml")
    net = os.path.join(NETS, cfg["net"])
    cmd = [SUMO, "-n", net, "-r", rou, "--begin", "0", "--end", "%.1f" % cfg["t_end"],
           "--step-length", "1.0", "--seed", str(seed), "--no-step-log", "true",
           "--no-warnings", "true", "--fcd-output", fcd,
           "--time-to-teleport", "-1", "--max-depart-delay", "600",
           "--lateral-resolution", "0", "--default.speeddev", "0"]
    if tls_add:
        cmd += ["--additional-files", tls_add]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.stderr.write(r.stdout[-3000:] + r.stderr[-3000:])
        raise SystemExit("sumo failed")
    return fcd


def parse_fcd(path, t_from, t_to):
    times, recs = [], []
    cur_t = None
    cur = []
    for ev, el in ET.iterparse(path, events=("start", "end")):
        if ev == "start" and el.tag == "timestep":
            cur_t = float(el.get("time"))
            cur = []
        elif ev == "end" and el.tag == "vehicle" and cur_t is not None:
            if t_from <= cur_t <= t_to:
                cur.append((el.get("id"), float(el.get("x")), float(el.get("y")),
                            float(el.get("speed")), float(el.get("angle"))))
        elif ev == "end" and el.tag == "timestep":
            if t_from <= cur_t <= t_to:
                times.append(cur_t)
                recs.append(cur)
            el.clear()
    return times, recs


def build_arrays(times, recs, kinds):
    dirn = {vid: (1.0 if d == "fwd" else -1.0) for vid, d, _ in kinds}
    vtype = {vid: k for vid, _, k in kinds}
    ids = sorted({r[0] for rec in recs for r in rec})
    idx = {v: i for i, v in enumerate(ids)}
    T, N = len(times), len(ids)
    X = np.full((T, N), np.nan, np.float32)
    Y = np.full((T, N), np.nan, np.float32)
    S = np.full((T, N), np.nan, np.float32)
    for ti, rec in enumerate(recs):
        for vid, x, y, sp, ang in rec:
            j = idx[vid]
            X[ti, j] = x
            Y[ti, j] = y
            S[ti, j] = sp
    return dict(t=np.array(times, np.float64), ids=np.array(ids), X=X, Y=Y, S=S,
                dirn=np.array([dirn.get(v, 1.0) for v in ids], np.float32),
                vtype=np.array([vtype.get(v, "car") for v in ids]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scn", required=True, choices=sorted(SCN))
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workdir", default=None)
    ap.add_argument("--tls", default=None, help="additional file with the signal programs")
    a = ap.parse_args()

    workdir = a.workdir or os.path.join("/tmp", "sumo_%s_%d" % (a.scn, a.seed))
    os.makedirs(workdir, exist_ok=True)
    kinds = write_routes(a.scn, a.seed, os.path.join(workdir, "routes.rou.xml"))
    tls_add = a.tls
    if SCN[a.scn]["tls"] and tls_add is None:
        # random per-junction offset, 90 s cycle, drawn from the run seed
        import make_net
        rng = np.random.default_rng([a.seed, 202])
        net = os.path.join(NETS, SCN[a.scn]["net"])
        ids = sorted(make_net.tls_link_counts(net))
        offsets = {tid: float(rng.uniform(0.0, 90.0)) for tid in ids}
        tls_add = os.path.join(workdir, "tls.add.xml")
        make_net.write_tls_program(net, tls_add, offsets)
    fcd = run_sumo(a.scn, a.seed, workdir, tls_add)
    cfg = SCN[a.scn]
    times, recs = parse_fcd(fcd, cfg["t_event"] - 10.0, cfg["t_end"])
    arr = build_arrays(times, recs, kinds)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    np.savez_compressed(a.out, **arr)
    meta = dict(scn=a.scn, seed=a.seed, L=cfg["L"], q=cfg["q"], t_event=cfg["t_event"],
                n_vehicles=int(len(arr["ids"])), n_steps=int(len(arr["t"])),
                t0=float(arr["t"][0]), t1=float(arr["t"][-1]))
    with open(os.path.splitext(a.out)[0] + ".json", "w") as f:
        json.dump(meta, f, indent=2)
    print(json.dumps(meta))


if __name__ == "__main__":
    main()
