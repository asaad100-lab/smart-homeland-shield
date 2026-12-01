"""Layer (d): SUMO + Veins/OMNeT++ (802.11p, SimplePathloss). Batch runner (resumable).
python3 veins/run_veins.py matched OUT.jsonl [--seeds N] [--part i/n]
Environment: VEINS_HOME (veins source tree), OMNETPP_HOME. See README section 6."""
import argparse, json, os, re, shutil, subprocess, sys, time, socket
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT); sys.path.insert(0, HERE)
from common import spec, scenario as S, matrix, metrics
from pylayer.shs_py import service_rate
import vutil

VEINS = os.environ.get("VEINS_HOME", os.path.expanduser("~/veins/veins-veins-5.4"))
OMNET = os.environ.get("OMNETPP_HOME", os.path.expanduser("~/veins/omnetpp-6.0.3"))
MARGIN = 25.0
# transmit power (mW) so that a 64 B frame has ~50% reception at the nominal range R (calibrated, see calibration/)
CAL = json.load(open(os.path.join(HERE, "calibration.json"))) if os.path.exists(os.path.join(HERE, "calibration.json")) else {}

def port_open(p):
    s = socket.socket(); s.settimeout(0.5)
    try: s.connect(("127.0.0.1", p)); return True
    except Exception: return False
    finally: s.close()

def ensure_launchd(port=9999):
    if port_open(port): return
    subprocess.Popen(["python3", os.path.join(VEINS, "bin", "veins_launchd"), "-c", os.path.expanduser("~/.local/bin/sumo"), "-p", str(port), "-L", "/tmp/launchd.log"],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    for _ in range(50):
        time.sleep(0.2)
        if port_open(port): return
    raise RuntimeError("launchd did not start")

def net_bounds(road):
    t = open(os.path.join(vutil.G.NETS, spec.ROADS[road]["net"])).read(4000)
    return [float(v) for v in re.search(r'convBoundary="([^"]+)"', t).group(1).split(",")]

def run_job(j, workroot="/tmp/vr", keep=False, port=9999):
    sc = S.build(j["road"], j["q"], j["pen"], j["spacing_km"], j["seed"], long=j.get("long", False), fleet_mult=j.get("fleet_mult", 1.0))
    road = j["road"]; cfg = spec.ROADS[road]; radio = j["radio"]; R = spec.RADIO[radio]["range_m"]
    ttl = j.get("ttl", 120.0); hello = j.get("hello", 1.0)
    t_after = spec.T_AFTER_LONG if j.get("long") else spec.T_AFTER_STD
    tlim = spec.T_WARM + min(ttl + 30.0, t_after)
    t0 = cfg["t_event"] - spec.T_WARM
    sdir = os.path.join(ROOT, "results", "veins_state", "%s%s_q%d_s%d" % (road, "LONG" if j.get("long") else "", int(j["q"]), j["seed"]))
    tr = S.load(road, j["q"], j["seed"], j.get("long", False))
    rd = os.path.join(workroot, "%s_%d_%d_%s_%s" % (road, int(j["q"]), j["seed"], radio, abs(hash(json.dumps(j, sort_keys=True))) % 10**8))
    shutil.rmtree(rd, ignore_errors=True); os.makedirs(rd)
    for f in ("routes.rou.xml", "state.xml", "tls.add.xml"):
        if os.path.exists(os.path.join(sdir, f)): shutil.copy(os.path.join(sdir, f), rd)
    shutil.copy(os.path.join(vutil.G.NETS, cfg["net"]), rd)
    netname = os.path.basename(cfg["net"])
    add = '        <additional-files value="tls.add.xml"/>\n' if cfg["tls"] else ""
    open(os.path.join(rd, "sumo.sumo.cfg"), "w").write(f'''<?xml version="1.0" encoding="UTF-8"?>
<configuration>
    <input><net-file value="{netname}"/><route-files value="routes.rou.xml"/>
{add}        <load-state value="state.xml"/></input>
    <time><begin value="{t0}"/><end value="{t0 + tlim + 60}"/><step-length value="1"/></time>
    <processing><time-to-teleport value="-1"/><max-depart-delay value="600"/><lateral-resolution value="0"/></processing>
    <report><xml-validation value="never"/><xml-validation.net value="never"/><no-step-log value="true"/><no-warnings value="true"/></report>
</configuration>''')
    files = [netname, "routes.rou.xml", "state.xml"] + (["tls.add.xml"] if cfg["tls"] else [])
    copies = "".join(f'  <copy file="{f}"/>\n' for f in files)
    open(os.path.join(rd, "launchd.xml"), "w").write(f'<?xml version="1.0"?>\n<launch>\n  <basedir path="{rd}"/>\n  <seed value="{j["seed"]}"/>\n{copies}  <copy file="sumo.sumo.cfg" type="config"/>\n</launch>\n')
    # equipment file: every SUMO vehicle with its uniform draw
    with open(os.path.join(rd, "equip.txt"), "w") as f:
        for vid, u in zip(tr["ids"], tr["u"]): f.write("%s %.12f\n" % (vid, u))
    bx = sc["beacon_x"]; b = net_bounds(road)
    ox = lambda x: x - b[0] + MARGIN
    oy = b[3] - 0.0 + MARGIN
    rsupos = "\n".join(f"*.rsu[{i}].mobility.x = {ox(x):.2f}\n*.rsu[{i}].mobility.y = {oy:.2f}" for i, x in enumerate(bx))
    key = "%s_%s" % (radio, "std")
    txp = CAL.get(radio, {}).get("txPower_mW", 20.0)
    alpha = CAL.get("alpha", 2.0)
    maxd = 2.2 * R if radio == "subghz" else 3.0 * R
    ini = open(os.path.join(HERE, "sim", "omnetpp.ini.tmpl")).read()
    rep = dict(TLIM=int(tlim), SEED=j["seed"], PGX=int(b[2] - b[0] + 2 * MARGIN + 20), PORT=port, PEN=min(1.0, j["pen"] * j.get("fleet_mult", 1.0)),
               NRSU=len(bx), RSUPOS=rsupos, SRC=str(sc["veh_ids"][sc["src"]]), HELLO=hello, TTL=ttl, HOP=j.get("hop_limit", 10),
               CAP="%.6f" % service_rate(radio, hello), SPRAY=j.get("spray_cap", 0), MAXD=int(maxd), TXP=txp)
    for k, v in rep.items(): ini = ini.replace("@%s@" % k, str(v))
    open(os.path.join(rd, "omnetpp.ini"), "w").write(ini)
    shutil.copy(os.path.join(HERE, "sim", "antenna.xml"), rd)
    open(os.path.join(rd, "config.xml"), "w").write(open(os.path.join(HERE, "sim", "config.xml")).read().replace("@ALPHA@", str(alpha)))
    out = os.path.join(rd, "out.txt")
    env = dict(os.environ, SHS_EQUIP_FILE=os.path.join(rd, "equip.txt"), SHS_T0=str(t0), SHS_OUT=out,
               PATH=os.path.join(OMNET, "bin") + ":" + os.path.expanduser("~/.local/bin") + ":" + os.environ.get("PATH", ""),
               LD_LIBRARY_PATH=os.path.join(OMNET, "lib") + ":" + os.environ.get("LD_LIBRARY_PATH", ""))
    ensure_launchd(port)
    t_start = time.time()
    cmd = [os.path.join(OMNET, "bin", "opp_run_release"), "-l", os.path.join(VEINS, "src", "veins"), "-n",
           os.path.join(VEINS, "src", "veins") + ":" + os.path.join(VEINS, "examples", "shield"), "-u", "Cmdenv", "-f", "omnetpp.ini"]
    r = subprocess.run(cmd, cwd=rd, env=env, capture_output=True, text=True, timeout=3 * 3600)
    wall = time.time() - t_start
    if r.returncode != 0 or not os.path.exists(out):
        raise RuntimeError("veins run failed: " + (r.stdout + r.stderr)[-1500:])
    deliv = []; when = np.full((sc["X"].shape[0], 2), -1.0); txd = txh = 0
    idx = {v: i for i, v in enumerate(sc["veh_ids"])}
    for line in open(out):
        p = line.split()
        if p[0] == "D": deliv.append((int(p[2]), int(p[1][3:]), float(p[3]), int(p[4])))
        elif p[0] == "B": txd += int(p[2]); txh += int(p[3])
        elif p[0] == "V":
            txd += int(p[2]); txh += int(p[3])
            if p[1] in idx: when[idx[p[1]]] = [float(p[4]), float(p[5])]
    k0 = int(np.argmin(np.abs(sc["t"])))
    m = metrics.from_deliveries(deliv, sc["n_beacons"], when.reshape(-1), sc["X"], sc["n_veh"], sc["ev_x"], k0, txd, txh,
                                dict(n_veh=sc["n_veh"], n_beacons=sc["n_beacons"]))
    m.update(job=j, layer="veins", wall_s=round(wall, 1))
    if not keep: shutil.rmtree(rd, ignore_errors=True)
    return m

def key(j): return json.dumps(j, sort_keys=True)

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("which"); ap.add_argument("out"); ap.add_argument("--seeds", type=int, default=30)
    ap.add_argument("--part", default="0/1"); ap.add_argument("--cells", default=None, help="comma list of cell groups, e.g. X1,X3")
    a = ap.parse_args()
    cells = matrix.matched()
    if a.cells: cells = [c for c in cells if c["group"] in a.cells.split(",")]
    jobs = matrix.jobs(cells, range(1, a.seeds + 1)); pi, pn = map(int, a.part.split("/")); jobs = jobs[pi::pn]
    done = set()
    if os.path.exists(a.out): done = {key(json.loads(l)["job"]) for l in open(a.out) if l.strip()}
    for j in jobs:
        if key(j) in done: continue
        try: m = run_job(j)
        except Exception as e:
            print("FAILED", j, str(e)[-400:], flush=True); continue
        with open(a.out, "a") as f: f.write(json.dumps(m) + "\n")
        print(j["group"], j["seed"], m["delivered"], [round(x, 2) for x in m["delay"]], m["wall_s"], flush=True)
