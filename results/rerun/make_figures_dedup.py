"""Step 4: paper figures + run-level CI statistics from the step-3 raw records."""
import json, os, math
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

SRC = os.path.dirname(os.path.abspath(__file__))
HERE = os.path.join(SRC, "dedup"); os.makedirs(HERE, exist_ok=True)
DROP = {"X5","X6","X7","X10"}
full = [json.loads(l) for l in open(os.path.join(SRC, "py_full_baselines.jsonl"))]
full = [r for r in full if r["job"]["group"] not in DROP]
rngrecs = [json.loads(l) for l in open(os.path.join(SRC, "py_range_sweep.jsonl"))]

ARMS = ["P", "epidemic", "snw4", "snw8", "snw16", "source_only"]
ARM_LABEL = {"P": "P (protocol)", "epidemic": "Epidemic", "snw4": "S&W L=4", "snw8": "S&W L=8",
             "snw16": "S&W L=16", "source_only": "Source-only"}
CELLS = ["X%d" % i for i in range(1, 14) if "X%d" % i not in DROP]

def arm(j):
    if j.get("epidemic"): return "epidemic"
    if j.get("snw"): return "snw%d" % j["snw"]
    if j.get("hop_limit") == 1: return "source_only"
    return "P"

def basekey(j):
    b = {k: v for k, v in j.items() if k not in ("hop_limit", "epidemic", "snw")}
    return json.dumps(b, sort_keys=True)

# per-run series per arm (full sweep)
runs = {}   # arm -> list of records
for r in full:
    runs.setdefault(arm(r["job"]), {})[basekey(r["job"])] = r

common_keys = set.intersection(*[set(v) for v in runs.values()])
assert all(len(v) == len(common_keys) for v in runs.values()), "unpaired arms"
KS = sorted(common_keys)
print("paired runs per arm:", len(KS))

def run_delivery(r): return float(np.mean(r["delivered"]))
def run_firstdelay(r):
    d = [x for x in r["delay"] if not math.isnan(x)]
    return min(d) if d else float("nan")

DEL = {a: np.array([run_delivery(runs[a][k]) for k in KS]) for a in ARMS}
TX = {a: np.array([runs[a][k]["tx_data"] for k in KS]) for a in ARMS}
DLY = {a: np.array([run_firstdelay(runs[a][k]) for k in KS]) for a in ARMS}

rngb = np.random.default_rng(7)
def boot_ci(x, stat=np.mean, n=10000):
    idx = rngb.integers(0, len(x), (n, len(x)))
    s = stat(x[idx], axis=1)
    return float(np.percentile(s, 2.5)), float(np.percentile(s, 97.5))

def boot_ci_paired_diff(a, b, n=10000):
    d = DEL[a] - DEL[b]
    idx = rngb.integers(0, len(d), (n, len(d)))
    s = d[idx].mean(axis=1)
    return float(d.mean()), float(np.percentile(s, 2.5)), float(np.percentile(s, 97.5))

def boot_ci_ratio(a, b, n=10000):
    idx = rngb.integers(0, len(KS), (n, len(KS)))
    s = TX[a][idx].mean(axis=1) / TX[b][idx].mean(axis=1)
    return float(TX[a].mean() / TX[b].mean()), float(np.percentile(s, 2.5)), float(np.percentile(s, 97.5))

print("\n=== run-level delivery (fraction of 2 reports delivered per run) ===")
for a in ARMS:
    lo, hi = boot_ci(DEL[a])
    print("%-12s mean=%.4f  95%% CI [%.4f, %.4f]" % (a, DEL[a].mean(), lo, hi))
print("\n=== paired differences (same cell/seed/radio) ===")
for a, b in (("P", "source_only"), ("P", "epidemic"), ("P", "snw8"), ("P", "snw4"), ("P", "snw16")):
    m, lo, hi = boot_ci_paired_diff(a, b)
    print("%s - %s: mean=%.4f  95%% CI [%.4f, %.4f]" % (a, b, m, lo, hi))
print("\n=== tx_data ratio of run-level means (paired bootstrap) ===")
for b in ("source_only", "epidemic", "snw4", "snw8", "snw16"):
    m, lo, hi = boot_ci_ratio("P", b)
    print("P / %s: ratio=%.2f  95%% CI [%.2f, %.2f]" % (b, m, lo, hi))
print("\n=== delay median/IQR (first delivery per run, delivered runs only) ===")
for a in ARMS:
    d = DLY[a]; d = d[~np.isnan(d)]
    print("%-12s n=%d median=%.2f IQR=[%.2f, %.2f]" % (a, len(d), np.median(d), *np.percentile(d, [25, 75])))

# ---------- Figure 1: heatmap 13 cells x 6 arms, one panel per radio ----------
val = {radio: np.full((len(CELLS), 6), np.nan) for radio in ("ble", "subghz")}
for r in full:
    j = r["job"]; c = CELLS.index(j["group"]); a = ARMS.index(arm(j))
    cur = val[j["radio"]][c, a]
    prev = 0 if math.isnan(cur) else cur
    # accumulate report-level delivery: average over runs; store running mean weighted by count
for radio in ("ble", "subghz"):
    M = np.full((len(CELLS), 6), np.nan)
    for ci, cell in enumerate(CELLS):
        for ai, a in enumerate(ARMS):
            rs = [r for r in full if r["job"]["group"] == cell and r["job"]["radio"] == radio and arm(r["job"]) == a]
            if rs: M[ci, ai] = 100 * np.mean([d for r in rs for d in r["delivered"]])
    val[radio] = M

fig, axes = plt.subplots(1, 2, figsize=(13, 6.5), constrained_layout=True)
for ax, radio, ttl in zip(axes, ("ble", "subghz"), ("BLE", "Sub-GHz")):
    M = val[radio]
    im = ax.imshow(M, vmin=0, vmax=100, cmap="viridis", aspect="auto")
    ax.set_xticks(range(6)); ax.set_xticklabels([ARM_LABEL[a] for a in ARMS], rotation=30, ha="right", fontsize=8)
    ax.set_yticks(range(len(CELLS))); ax.set_yticklabels(CELLS, fontsize=8)
    ax.set_title("Report delivery (%%), %s" % ttl, fontsize=10)
    for ci in range(len(CELLS)):
        for ai in range(6):
            v = M[ci, ai]
            ax.text(ai, ci, "%.0f" % v, ha="center", va="center", fontsize=7,
                    color="white" if v < 55 else "black")
    ax.set_xlabel("Arm"); ax.set_ylabel("Cell")
fig.colorbar(im, ax=axes, label="Delivery (%)", shrink=0.85)
fig.savefig(os.path.join(HERE, "fig1_heatmap.png"), dpi=300)
plt.close(fig)

# ---------- Figure 2: run-level distributions ----------
fig, axes = plt.subplots(1, 3, figsize=(15, 4.6), constrained_layout=True)
ax = axes[0]
for a in ARMS:
    xs = np.sort(DEL[a]); ys = np.arange(1, len(xs) + 1) / len(xs)
    ax.step(xs, ys, where="post", label=ARM_LABEL[a], lw=1.4)
ax.set_xlabel("Per-run delivery fraction (2 reports)"); ax.set_ylabel("ECDF")
ax.set_title("(a) Delivery distribution"); ax.legend(fontsize=7); ax.set_xlim(-0.02, 1.02)
ax = axes[1]
for a in ARMS:
    d = DLY[a]; d = np.sort(d[~np.isnan(d)])
    ys = np.arange(1, len(d) + 1) / len(d)
    ax.step(d, ys, where="post", label=ARM_LABEL[a], lw=1.4)
ax.set_xscale("log"); ax.set_xlabel("First-delivery delay (s, log)"); ax.set_ylabel("ECDF")
ax.set_title("(b) Delay distribution (delivered runs)")
ax = axes[2]
data = [TX[a] + 1.0 for a in ARMS]
bp = ax.boxplot(data, showfliers=False, medianprops=dict(color="black"))
ax.set_xticklabels([ARM_LABEL[a] for a in ARMS], rotation=30, ha="right", fontsize=8)
ax.set_yscale("log"); ax.set_ylabel("Data transmissions per run (+1, log)")
ax.set_title("(c) Transmission count")
fig.savefig(os.path.join(HERE, "fig2_distributions.png"), dpi=300)
plt.close(fig)

# ---------- Figure 3: direct vs relayed share of first deliveries ----------
sh = {}
for a in ARMS:
    h = [h for k in KS for h in runs[a][k]["hops"] if not math.isnan(h)]
    sh[a] = (float(np.mean([x == 0 for x in h])) * 100, float(np.mean([x > 0 for x in h])) * 100, len(h))
fig, ax = plt.subplots(figsize=(8.5, 4.2), constrained_layout=True)
y = np.arange(len(ARMS))
d = np.array([sh[a][0] for a in ARMS]); r = np.array([sh[a][1] for a in ARMS])
ax.barh(y, d, color="#4c72b0", label="Direct to beacon (0 relays)")
ax.barh(y, r, left=d, color="#dd8452", label="Relayed (>=1 relay)")
for i, a in enumerate(ARMS):
    ax.text(d[i] / 2, i, "%.1f%%" % d[i], va="center", ha="center", color="white", fontsize=9)
    if r[i] > 0.5:
        ax.text(d[i] + r[i] / 2, i, "%.1f%%" % r[i], va="center", ha="center", color="white", fontsize=9)
ax.set_yticks(y); ax.set_yticklabels([ARM_LABEL[a] for a in ARMS])
ax.invert_yaxis(); ax.set_xlim(0, 100)
ax.set_xlabel("Share of first deliveries (%)")
ax.legend(fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=2)
ax.set_title("Direct vs relayed share of first beacon deliveries")
fig.savefig(os.path.join(HERE, "fig3_direct_share.png"), dpi=300)
plt.close(fig)

# ---------- Figure 4: BLE range sensitivity ----------
BLE_CELLS = [c for c in CELLS if any(r["job"]["group"] == c and r["job"]["radio"] == "ble" for r in rngrecs)]
def agg(cell, R, a):
    rs = [r for r in rngrecs if r["job"]["group"] == cell and r["job"].get("range_m") == R and arm(r["job"]) == a]
    if not rs: return None
    delv = np.array([np.mean(r["delivered"]) for r in rs])
    lo, hi = boot_ci(delv)
    dl = np.array([run_firstdelay(r) for r in rs]); dl = dl[~np.isnan(dl)]
    return delv.mean() * 100, lo * 100, hi * 100, (np.median(dl) if len(dl) else float("nan")), \
           (np.percentile(dl, 25) if len(dl) else float("nan")), (np.percentile(dl, 75) if len(dl) else float("nan"))

combos = [("P", 100, "#4c72b0"), ("P", 275, "#55a868"), ("source_only", 100, "#c44e52"), ("source_only", 275, "#dd8452")]
labels = ["P R=100", "P R=275", "Src-only R=100", "Src-only R=275"]
fig, axes = plt.subplots(2, 1, figsize=(11, 8), constrained_layout=True)
x = np.arange(len(BLE_CELLS)); w = 0.2
for i, (a, R, col) in enumerate(combos):
    vals, los, his, meds, q1s, q3s = [], [], [], [], [], []
    for c in BLE_CELLS:
        g = agg(c, R, a)
        vals.append(g[0]); los.append(g[0] - g[1]); his.append(g[2] - g[0])
        meds.append(g[3]); q1s.append(g[3] - g[4]); q3s.append(g[5] - g[3])
    axes[0].bar(x + (i - 1.5) * w, vals, w, yerr=[los, his], color=col, label=labels[i],
                error_kw=dict(lw=0.8), capsize=2)
    axes[1].bar(x + (i - 1.5) * w, meds, w, yerr=[q1s, q3s], color=col, label=labels[i],
                error_kw=dict(lw=0.8), capsize=2)
axes[0].set_xticks(x); axes[0].set_xticklabels(BLE_CELLS)
axes[0].set_ylabel("Report delivery (%)"); axes[0].set_ylim(0, 105)
axes[0].set_title("(a) Delivery, BLE cells at R = 100 m vs 275 m (95% run-level CI)")
axes[0].legend(fontsize=8, ncol=4)
axes[1].set_xticks(x); axes[1].set_xticklabels(BLE_CELLS)
axes[1].set_ylabel("Median first-delivery delay (s)"); axes[1].set_yscale("log")
axes[1].set_title("(b) Delay (median, IQR whiskers)")
axes[1].legend(fontsize=8, ncol=4)
fig.savefig(os.path.join(HERE, "fig4_range.png"), dpi=300)
plt.close(fig)

print("\nfigures written:", [f for f in os.listdir(HERE) if f.startswith("fig")])
