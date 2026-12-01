"""Re-derive the numbers reported in the paper from the raw JSONL files.
Run from the package root:  python3 analysis/paper_numbers.py > results/rerun/paper_numbers_output.txt
Bootstrap: 10,000 resamples, numpy default_rng(7) re-seeded for every statistic (results do not depend on call order).
Sections: Table 5 / radio split / range sweep (Sec 4.2-4.6), dedup check (Sec 3.5), cross-layer (Table 7, Sec 4.8),
Section 4.7 observations (Table 6), hybrid (Table 8), contention cell, Cairo (Table 9, Appendix A)."""
import json, math, os, collections, numpy as np
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results")
def load(p): return [json.loads(l) for l in open(os.path.join(R, p)) if l.strip()]
def arm(j):
    if j.get("epidemic"): return "epidemic"
    if j.get("snw"): return "snw%d" % j["snw"]
    if j.get("hop_limit") == 1: return "source_only"
    return "P"
def frac(r): return float(np.mean(r["delivered"]))
def first(r):
    d = [x for x in r["delay"] if x == x]; return min(d) if d else None
def ci(x, n=None, B=10000):
    x = np.asarray(x, float); idx = np.random.default_rng(7).integers(0, len(x), (B, len(x)))
    return np.percentile(x[idx].mean(1), [2.5, 97.5])
def ratio_ci(a, b, B=10000):
    a = np.asarray(a, float); b = np.asarray(b, float); idx = np.random.default_rng(7).integers(0, len(a), (B, len(a)))
    q = a[idx].mean(1) / b[idx].mean(1); return np.percentile(q, [2.5, 97.5])

print("=== Sections 4.2-4.6: baselines on the nine independent cells (540 runs per arm)")
IND = {"X1","X2","X3","X4","X8","X9","X11","X12","X13"}
D = {(arm(r["job"]), r["job"]["group"], r["job"]["radio"], r["job"]["seed"]): r for r in load("rerun/py_full_baselines.jsonl") if r["job"]["group"] in IND}
keys = sorted({k[1:] for k in D}); print("paired runs per arm:", len(keys))
ARMS = ["P","epidemic","snw16","snw8","snw4","source_only"]
X = {a: np.array([frac(D[(a,)+k]) for k in keys]) * 100 for a in ARMS}
TX = {a: np.array([D[(a,)+k]["tx_data"] for k in keys]) for a in ARMS}
for a in ARMS:
    lo, hi = ci(X[a]); s = "%-12s delivery %.1f [%.1f, %.1f]" % (a, X[a].mean(), lo, hi)
    if a != "P":
        d = X["P"] - X[a]; l2, h2 = ci(d); l3, h3 = ratio_ci(TX["P"], TX[a])
        s += "  P-arm %+.2f [%+.2f, %+.2f]  tx ratio %.2f [%.2f, %.2f]" % (d.mean(), l2, h2, TX["P"].mean()/TX[a].mean(), l3, h3)
    fd = [first(D[(a,)+k]) for k in keys]; fd = [x for x in fd if x is not None]
    s += "  first-delivery delay median %.1f IQR [%.1f, %.1f]" % (np.median(fd), *np.percentile(fd, [25, 75]))
    print(s)
for rad in ("ble", "subghz"):
    ks = [i for i, k in enumerate(keys) if k[1] == rad]; d = (X["P"] - X["source_only"])[ks]
    print("radio %-6s P %.2f source-only %.2f P-source-only %+.2f [%+.2f, %+.2f] (n=%d)" % (rad, X["P"][ks].mean(), X["source_only"][ks].mean(), d.mean(), *ci(d), len(ks)))
for a in ("P","epidemic","snw4","snw8","snw16","source_only"):
    rs = [D[(a,)+k] for k in keys]; hops = [h for r in rs for h in r["hops"] if h == h]
    print("%-12s pairs served %.1f%%  direct %.1f%%  relayed %.1f%%" % (a, 100*sum(r["pairs_delivered"] for r in rs)/sum(r["pairs_total"] for r in rs), 100*np.mean(np.array(hops)==0), 100*np.mean(np.array(hops)>0)))
print("per-cell P / source-only / epidemic delivery (%), by radio")
for c in sorted(IND, key=lambda s: int(s[1:])):
    for rad in ("ble", "subghz"):
        ks = [i for i, k in enumerate(keys) if k[0] == c and k[1] == rad]
        print("  %-4s %-6s P %5.1f  src %5.1f  epi %5.1f" % (c, rad, X["P"][ks].mean(), X["source_only"][ks].mean(), X["epidemic"][ks].mean()))
print("\n=== Range sweep (BLE cells, R=100 vs 275)")
G = {(arm(r["job"]), r["job"]["range_m"], r["job"]["group"], r["job"]["seed"]): r for r in load("rerun/py_range_sweep.jsonl")}
ks = sorted({(k[2], k[3]) for k in G})
for a in ("P", "source_only"):
    x100 = np.array([frac(G[(a, 100)+k]) for k in ks])*100; x275 = np.array([frac(G[(a, 275)+k]) for k in ks])*100; d = x100 - x275
    rs100 = [r for k_, r in G.items() if k_[0]==a and k_[1]==100]; rs275 = [r for k_, r in G.items() if k_[0]==a and k_[1]==275]
    med = lambda rs: np.median([x for r in rs for x in r["delay"] if x == x])
    print("%-12s R=100 %.1f  R=275 %.1f  diff %+.2f [%+.2f, %+.2f] n=%d   per-report median delay %.1f -> %.1f s" % (a, x100.mean(), x275.mean(), d.mean(), *ci(d), len(ks), med(rs275), med(rs100)))
for c in sorted({k[2] for k in G}, key=lambda s: int(s[1:])):
    print("  %-4s P R=100 %.1f  R=275 %.1f" % (c, *[np.mean([frac(G[("P", rm, c, s)]) for s in range(1, 31)])*100 for rm in (100, 275)]))

print("\n=== Section 3.5: duplicate cells (X5,X6,X7,X10 vs X1,X2,X3,X8)")
full = {}
base = {"group","pen","q","radio","road","seed","spacing_km"}
for r in load("rerun/py_full_baselines.jsonl"):
    j = r["job"]; full[(tuple(sorted((k, str(v)) for k, v in j.items() if k not in base)), j["group"], j["radio"], j["seed"])] = r
armsets = {k[0] for k in full}; n = mism = 0
for a, b in (("X1","X5"),("X2","X6"),("X3","X7"),("X8","X10")):
    for ar in armsets:
        for rad in ("ble","subghz"):
            for s in range(1, 31):
                ra, rb = full.get((ar,a,rad,s)), full.get((ar,b,rad,s))
                if ra is None or rb is None: continue
                n += 1; mism += any(json.dumps(ra[f]) != json.dumps(rb[f]) for f in ("delivered","delay","hops","tx_data","pairs_delivered"))
print("run pairs compared: %d (= %d runs), pairs with any difference: %d" % (n, 2*n, mism))

print("\n=== Section 4.8 / Table 7: cross-layer (k/n delivered reports, median delay s)")
files = {"py_shadow": "raw/py_matched.jsonl", "py_hardcut": "raw/py_matched_hardcut.jsonl", "ns3": "raw/ns3_matched.jsonl", "veins": "raw/veins_matched.jsonl"}
T = {}
for lay, f in files.items():
    g = collections.defaultdict(list)
    for r in load(f): g[r["job"]["group"]].append(r)
    for c, v in g.items():
        dl = [d for r in v for d in r["delay"] if d == d]
        T[(c, lay)] = "%d/%d d=%.1f" % (sum(sum(r["delivered"]) for r in v), sum(len(r["delivered"]) for r in v), np.median(dl) if dl else float("nan"))
for c in ["X%d" % i for i in range(1, 14)]:
    print("  %-4s" % c, " | ".join("%s %s" % (l, T[(c, l)]) for l in files))

print("\n=== Section 4.7 / Table 6: full Python matrix (delivered/60, median delay s)")
g = collections.defaultdict(list)
for r in load("raw/py_full.jsonl"):
    j = r["job"]; g[(j["group"], j["road"], j["radio"], j["q"], j["pen"], j["spacing_km"], j.get("ttl",120), j.get("hello",1), j.get("lbt",False), j.get("spray_cap",0), j.get("fleet_mult",1), j.get("hop_limit",10))].append(r)
print("  cells:", len(g), " runs:", sum(len(v) for v in g.values()))
for k in sorted(g, key=str):
    v = g[k]; dl = [d for r in v for d in r["delay"] if d == d]
    print("  %s  %d/%d d=%.1f" % (k, sum(sum(r["delivered"]) for r in v), sum(len(r["delivered"]) for r in v), np.median(dl) if dl else float("nan")))

print("\n=== Section 4.9 / Table 8: hybrid (delivery to the centre)")
H = {(r["job"]["arm"], r["job"]["group"], r["job"]["seed"]): r for r in load("rerun/py_hybrid.jsonl")}
hk = sorted({k[1:] for k in H}); HX = {a: np.array([np.mean(H[(a,)+k]["center_delivered"]) for k in hk])*100 for a in ("P","epidemic","snw8","source_only")}
for a, x in HX.items():
    dl = [d for k in hk for d in H[(a,)+k]["center_delay"] if d == d]
    s = "%-12s %.2f [%.2f, %.2f]  median delay %.1f IQR [%.1f, %.1f]  tx/run %.1f" % (a, x.mean(), *ci(x), np.median(dl), *np.percentile(dl, [25, 75]), np.mean([H[(a,)+k]["tx_data"] for k in hk]))
    if a != "P": d = HX["P"] - x; s += "  P-arm %+.2f [%+.2f, %+.2f]" % (d.mean(), *ci(d))
    print(s)
print("runs: %d; runs where the beacon layer delivered but the centre did not (arm P): %d" % (len(hk)*4, sum(1 for k in hk if any(H[("P",)+k]["delivered"]) and not any(H[("P",)+k]["center_delivered"]))))
print("hybrid BLE layer equals single-radio BLE runs (delivery, delay) for P:", sum(1 for k in hk if D.get(("P", k[0], "ble", k[1])) and D[("P", k[0], "ble", k[1])]["delivered"] == H[("P",)+k]["delivered"] and json.dumps(D[("P", k[0], "ble", k[1])]["delay"]) == json.dumps(H[("P",)+k]["delay"])), "of", len(hk))
print("\n=== Section 4.9: Sub-GHz contention cell (desert q=900 pen=0.3, 2 km spacing, 25 beacons)")
C = collections.defaultdict(list)
for r in load("rerun/py_contention.jsonl"): C[r["job"]["arm"]].append(r)
for a, v in C.items(): print("  %-12s runs %d centre delivery %.1f%%  uplink tx %d  deferrals %d  mean uplink wait %.2f s  data tx/run %.1f" % (a, len(v), 100*np.mean([np.mean(r["center_delivered"]) for r in v]), sum(r["uplink_tx"] for r in v), sum(r["uplink_defer"] for r in v), np.mean([r["uplink_wait_mean"] for r in v]), np.mean([r["tx_data"] for r in v])))

def cairo(f, label):
    rs = load(f); g = collections.defaultdict(dict)
    for r in rs: g[(r["job"]["R_km"], r["job"]["arm"])][r["job"]["seed"]] = r
    print("\n=== %s (%d runs)" % (label, len(rs)))
    for Rk in sorted({k[0] for k in g}):
        res = {a: np.array([np.mean(g[(Rk, a)][s]["center_delivered"]) for s in sorted(g[(Rk, a)])])*100 for a in ("P","epidemic","snw8","source_only")}
        txr = np.mean([g[(Rk,"P")][s]["tx_data"] for s in g[(Rk,"P")]]) / np.mean([g[(Rk,"epidemic")][s]["tx_data"] for s in g[(Rk,"epidemic")]])
        d1 = res["P"] - res["source_only"]; d2 = res["P"] - res["epidemic"]
        print("  R=%2d km beacons %3d vehicles %4d | P %.1f Epi %.1f S&W8 %.1f src %.1f | P-src %+.1f [%+.1f, %+.1f] | P-Epi %+.1f [%+.1f, %+.1f] | tx ratio %.2f" % (Rk, g[(Rk,"P")][1]["n_beacons"], g[(Rk,"P")][1]["n_veh"], res["P"].mean(), res["epidemic"].mean(), res["snw8"].mean(), res["source_only"].mean(), d1.mean(), *ci(d1), d2.mean(), *ci(d2), txr))
cairo("rerun/py_cairo_d6_sp25.jsonl", "Section 4.10 / Table 9: Cairo, density 6, beacons every 2.5 km")
cairo("rerun/py_cairo_d3.jsonl", "Appendix A: Cairo, density 3, beacons every R/4 km (R=20 gave 0% for all arms and is not reported)")
