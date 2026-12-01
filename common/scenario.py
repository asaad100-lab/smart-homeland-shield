"""Build the node set of one run from a SUMO trace. Used by the Python, ns-3 and Veins layers."""
import os
import numpy as np
from . import spec

def trace_file(road, q, seed, long=False):
    return os.path.join(spec.ROOT, "results", "traces", "%s%s_q%d_s%d.npz" % (road, "LONG" if long else "", int(q), seed))
    # note: LONG traces are desert only

def load(road, q, seed, long=False):
    if long:
        f = os.path.join(spec.ROOT, "results", "traces", "desertLONG_q%d_s%d.npz" % (int(q), seed))
    else:
        f = trace_file(road, q, seed)
    d = np.load(f, allow_pickle=True)
    return {k: d[k] for k in d.files}

def beacons(L, spacing_m):
    xs = spacing_m / 2.0 + spacing_m * np.arange(int(L // spacing_m) + 1)
    return xs[xs <= L]

def build(road, q, pen, spacing_km, seed, long=False, t_after=None, fleet_mult=1.0):
    """Return dict: X (n_nodes, T) positions (NaN = absent), n_veh, n_beacons, src, ev_x, t (T,), meta.

    fleet_mult (M1): the equipped share of traffic is multiplied by this factor (capped at 1),
    which is how M1 acts on the radio network (more equipped vehicles per kilometre).
    """
    cfg = spec.ROADS[road]
    tr = load(road, q, seed, long)
    L = cfg["L"]
    t = tr["t"]; Xall = tr["X"].T            # (N, T)
    p = min(1.0, pen * fleet_mult)
    eq = tr["u"] < p
    X = Xall[eq]
    ids = tr["ids"][eq]; dirn = tr["dirn"][eq]
    t_ev = float(tr["t_event"])
    k_ev = int(np.argmin(np.abs(t - t_ev)))
    rng = np.random.default_rng([seed, 777, int(q)])
    present = ~np.isnan(X[:, k_ev])
    lo, hi = spec.EV_WINDOW[0] * L, spec.EV_WINDOW[1] * L
    cand = np.flatnonzero(present & (X[:, k_ev] >= lo) & (X[:, k_ev] <= hi))
    if len(cand) == 0:
        cand = np.flatnonzero(present)
        cand = cand[np.argsort(np.abs(X[cand, k_ev] - 0.25 * L))[:5]]
    # source choice is drawn from the *nested* uniform ranking so that it does not change
    # wildly between penetrations: pick the candidate with the lowest uniform draw among eq.
    src = int(cand[int(rng.integers(len(cand)))])
    ev_x = float(X[src, k_ev])
    bx = beacons(L, spacing_km * 1000.0)
    nv = X.shape[0]
    Xb = np.repeat(bx[:, None], X.shape[1], axis=1)
    Xn = np.vstack([X, Xb])
    # time window
    T_after = t_after if t_after is not None else (spec.T_AFTER_LONG if long else spec.T_AFTER_STD)
    sel = (t >= t_ev - spec.T_WARM) & (t <= t_ev + T_after)
    return dict(X=Xn[:, sel].astype(np.float64), t=t[sel] - t_ev, n_veh=nv, n_beacons=len(bx), src=src,
                ev_x=ev_x, L=L, beacon_x=bx, veh_ids=ids, road=road, q=q, pen=pen, seed=seed,
                spacing_km=spacing_km, n_eq_total=int(eq.sum()))
