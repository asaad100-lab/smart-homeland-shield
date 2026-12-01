import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, "sumo"))
from common import spec
import gen_trace as G

def sumo_args(road, rou, tls, begin, end, seed, state=None):
    cfg = spec.ROADS[road]
    a = ["-n", os.path.join(G.NETS, cfg["net"]), "-r", rou, "--begin", str(begin), "--end", str(end), "--step-length", "1.0",
         "--seed", str(seed), "--no-step-log", "true", "--no-warnings", "true", "--time-to-teleport", "-1",
         "--max-depart-delay", "600", "--lateral-resolution", "0"]
    if tls: a += ["--additional-files", tls]
    if state: a += ["--load-state", state]
    return a

