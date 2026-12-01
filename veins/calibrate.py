#!/usr/bin/env python3
"""Empirical txPower calibration for the Veins layer.
Two static beacons at distance d exchange 64 B hello frames; reception fraction
is read from the B lines in SHS_OUT. Sweep txPower until reception ~= target at d=R.
Usage: python3 veins/calibrate.py"""
import os, re, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
VEINS = os.environ["VEINS_HOME"]; OMNET = os.environ["OMNETPP_HOME"]
PORT = 9998
DUR = 300  # s; ~280 hello samples per direction

def port_open(port):
    import socket
    s = socket.socket(); s.settimeout(0.2)
    try: s.connect(("127.0.0.1", port)); s.close(); return True
    except Exception: return False

def ensure_launchd():
    if port_open(PORT): return
    subprocess.Popen(["python3", os.path.join(VEINS, "bin", "veins_launchd"), "-c",
                      os.path.expanduser("~/.local/bin/sumo"), "-p", str(PORT), "-L", "/tmp/launchd_cal.log"],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    for _ in range(50):
        time.sleep(0.2)
        if port_open(PORT): return
    raise RuntimeError("launchd did not start")

def one_run(dist, txp, alpha=2.0):
    rd = "/tmp/vcal"
    shutil.rmtree(rd, ignore_errors=True); os.makedirs(rd)
    net = os.path.join(ROOT, "sumo", "nets", "desert", "desert.net.xml")
    shutil.copy(net, os.path.join(rd, "desert.net.xml"))
    open(os.path.join(rd, "empty.rou.xml"), "w").write('<?xml version="1.0"?><routes xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:noNamespaceSchemaLocation="http://sumo.dlr.de/xsd/routes_file.xsd"/>')
    open(os.path.join(rd, "sumo.sumo.cfg"), "w").write('''<?xml version="1.0" encoding="UTF-8"?>
<configuration><input><net-file value="desert.net.xml"/><route-files value="empty.rou.xml"/></input>
<time><begin value="0"/><end value="%d"/><step-length value="1"/></time>
<report><xml-validation value="never"/><xml-validation.net value="never"/><no-step-log value="true"/><no-warnings value="true"/></report></configuration>''' % DUR)
    open(os.path.join(rd, "launchd.xml"), "w").write('''<?xml version="1.0"?>
<launch><basedir path="%s"/><seed value="1"/>
<copy file="desert.net.xml"/><copy file="empty.rou.xml"/><copy file="sumo.sumo.cfg" type="config"/></launch>''' % rd)
    ini = open(os.path.join(HERE, "sim", "omnetpp.ini.tmpl")).read()
    rsupos = "*.rsu[0].mobility.x = 100\n*.rsu[0].mobility.y = 100\n*.rsu[1].mobility.x = %.2f\n*.rsu[1].mobility.y = 100" % (100 + dist)
    rep = dict(TLIM=DUR, SEED=1, PGX=int(dist + 400), PORT=PORT, PEN=0.0, NRSU=2, RSUPOS=rsupos, SRC="none",
               HELLO=1, TTL=120, HOP=10, CAP=10, SPRAY=0, MAXD=int(dist * 2 + 500), TXP=txp)
    for k, v in rep.items(): ini = ini.replace("@%s@" % k, str(v))
    ini += "\n*.**.appl.helloBytes = 64\n"
    open(os.path.join(rd, "omnetpp.ini"), "w").write(ini)
    shutil.copy(os.path.join(HERE, "sim", "antenna.xml"), rd)
    open(os.path.join(rd, "config.xml"), "w").write(open(os.path.join(HERE, "sim", "config.xml")).read().replace("@ALPHA@", str(alpha)))
    out = os.path.join(rd, "out.txt")
    env = dict(os.environ)
    env.update(SHS_OUT=out, VEINS_HOME=VEINS, OMNETPP_HOME=OMNET, SHS_T0="0",
               PATH=os.path.join(OMNET, "bin") + ":" + os.path.expanduser("~/.local/bin") + ":" + os.environ.get("PATH", ""),
               LD_LIBRARY_PATH=os.path.join(OMNET, "lib") + ":" + os.environ.get("LD_LIBRARY_PATH", ""))
    cmd = [os.path.join(OMNET, "bin", "opp_run_release"), "-l", os.path.join(VEINS, "src", "veins"), "-n",
           os.path.join(VEINS, "src", "veins") + ":" + os.path.join(VEINS, "examples", "shield"), "-u", "Cmdenv", "-f", "omnetpp.ini"]
    r = subprocess.run(cmd, cwd=rd, env=env, capture_output=True, text=True, timeout=3600)
    if r.returncode != 0 or not os.path.exists(out):
        raise RuntimeError("cal run failed: " + (r.stdout + r.stderr)[-1200:])
    got, sent = 0, 1
    for l in open(out):
        p = l.split()
        if p[0] == "B":
            sent += int(p[3])
        # rxCount[0] of each beacon counts hellos heard from the other
    rx = sum(int(l.split()[4]) for l in open(out) if l.startswith("B "))
    return rx / float(sent)

def calibrate(dist, target=0.5):
    lo, hi = 0.2, 2000.0  # mW
    # ensure bracket: lo gives < target, hi gives > target
    flo = one_run(dist, lo)
    fhi = one_run(dist, hi)
    print("d=%d txp=%.2f -> %.3f ; txp=%.0f -> %.3f" % (dist, lo, flo, hi, fhi), flush=True)
    if flo > target: return lo, flo
    if fhi < target: return hi, fhi
    for _ in range(8):
        mid = (lo * hi) ** 0.5
        fm = one_run(dist, mid)
        print("d=%d txp=%.2f -> %.3f" % (dist, mid, fm), flush=True)
        if abs(fm - target) < 0.04: return mid, fm
        if fm < target: lo = mid
        else: hi = mid
    return mid, fm

if __name__ == "__main__":
    ensure_launchd()
    res = {}
    for name, dist in (("ble", 275), ("subghz", 3500)):
        txp, f = calibrate(dist)
        res[name] = {"txPower_mW": round(txp, 3), "reception_at_R": round(f, 3), "R_m": dist}
        print(name, res[name], flush=True)
    import json
    cal = {"alpha": 2.0, "frame_bytes": 64, "note": "reception fraction of 64 B frames at reference range R, two-beacon static test, Veins 5.4 SimplePathlossModel alpha=2, noiseFloor -98 dBm, 6 Mbps"}
    cal.update(res)
    open(os.path.join(HERE, "calibration.json"), "w").write(json.dumps(cal, indent=2))
    print("WROTE", os.path.join(HERE, "calibration.json"))
