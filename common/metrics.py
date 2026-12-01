import numpy as np
NM = 2
BACKHAUL = 0.1

def from_deliveries(deliv, nb, when, X, n_veh, ev_x, k0, tx_data, tx_hello, extra=None):
    """deliv: iterable (msg, beacon, t_rel_s, hops_relayed). when: (N*NM,) arrival time rel. to event or -1."""
    got = np.zeros((NM, nb), bool); dt = np.full((NM, nb), np.nan); hp = np.full((NM, nb), np.nan)
    for m, b, t, h in sorted(deliv, key=lambda r: r[2]):
        if m < NM and b < nb and not got[m, b]:
            got[m, b] = True; dt[m, b] = t + BACKHAUL; hp[m, b] = h
    first = [float(np.nanmin(dt[m])) if got[m].any() else float("nan") for m in range(NM)]
    fh = [float(hp[m][np.nanargmin(np.where(got[m], dt[m], np.inf))]) if got[m].any() else float("nan") for m in range(NM)]
    w = np.asarray(when).reshape(-1, NM)
    near = np.flatnonzero((np.abs(X[:n_veh, k0] - ev_x) <= 5000.0) & ~np.isnan(X[:n_veh, k0]))
    cov = float("nan")
    if len(near):
        ww = np.where(w[near] < 0, np.inf, w[near]).min(axis=1)
        cov = float(np.mean(ww <= 60.0))
    out = dict(delivered=[bool(g.any()) for g in got], delay=first, hops=fh, pairs_delivered=int(got.sum()),
               pairs_total=int(got.size), tx_data=float(tx_data), tx_hello=float(tx_hello), cov60=cov)
    if extra: out.update(extra)
    return out
