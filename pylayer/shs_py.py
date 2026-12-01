"""Layer (b): SUMO traces + the simplified Python radio model, protocol P (see README section 3).

Protocol P (identical in all three simulators):
 * every equipped vehicle and every fixed beacon sends a hello every H s (random phase); the hello
   carries the set of messages the sender holds;
 * a node that holds message m and hears a hello from a neighbour that lacks m queues m for broadcast
   (not more often than once per `resend_min` s per message, at most `spray_cap` copies per node if set);
 * the source queues its two reports (airbag = priority 1, theft = priority 2) at the event time;
 * each node serves its send queue at a fixed rate `cap` packets/s (a QUEUE: nothing is dropped);
 * messages expire `ttl` s after generation; hop limit; beacons receive and never relay.
Radio abstraction: hard reference range R with optional log-normal shadowing (sigma) and ALOHA collisions
with a 6 dB capture threshold (the model of the earlier Python study). time step dt (default 0.1 s).
"""
import math
import numpy as np
from scipy.spatial import cKDTree
from common import spec

CAPTURE_DB = 6.0
NM = 2           # message 0 = airbag, 1 = theft

def service_rate(radio, hello):
    r = spec.RADIO[radio]
    a_h = spec.airtime(radio, r["hello_bytes"]); a_d = spec.airtime(radio, r["data_bytes"])
    phys = (1.0 - a_h / hello) / a_d
    return min(phys, r["cap"]) if r["cap"] else phys

def run(sc, radio, seed, hello=1.0, ttl=120.0, hop_limit=10, shadow=True, lbt=False, spray_cap=0,
        dt=0.1, t_end=None, resend_min=1.0, backhaul=0.1, rssi_sigma=None,
        range_m=None, epidemic=False, snw=0, hybrid=False, sub_range=3500.0):
    # range_m: per-job radio-range override (sensitivity sweep); default keeps spec.RADIO unchanged.
    # epidemic: unbounded flooding baseline - a node queues a message immediately on reception
    #           (no hello discovery wait) and the resend_min throttle is dropped. Copies unbounded.
    # hybrid:   radio split (option A of the design): vehicles carry BLE only, fixed beacons receive
    #           over BLE and forward each message once to the centre over a Sub-GHz uplink
    #           (airtime from spec.RADIO["subghz"], 64 B = 0.44 s). Beacons within sub_range of each
    #           other share that uplink channel: a beacon may start only when no beacon in its
    #           Sub-GHz neighbourhood is already transmitting, otherwise it backs off at random.
    #           Adds the end-to-end delivery-to-centre metric. Default False keeps the single-radio
    #           model bit-identical.
    # snw:      Spray-and-Wait baseline with a global copy budget of `snw` copies per message
    #           (vanilla source-spray). Only the source hands copies to vehicles, only while its
    #           budget lasts; any holder hearing a beacon hello transmits (wait-phase direct
    #           delivery). Broadcast artifact: one source broadcast can spend several copies at
    #           once, and vehicles overhearing a delivery become holders too (documented).
    road = spec.ROADS[sc["road"]]
    R = float(range_m) if range_m else spec.RADIO[radio]["range_m"]
    a_h = spec.airtime(radio, spec.RADIO[radio]["hello_bytes"]); a_d = spec.airtime(radio, spec.RADIO[radio]["data_bytes"])
    n_pl = road["shadow_n"]; sig = road["shadow_sigma"] if shadow else 0.0
    cap = service_rate(radio, hello); gap = 1.0 / cap
    rng = np.random.default_rng([seed, 4242, int(R), int(hello * 10)])
    rs_min = 0.0 if epidemic else resend_min
    copies = np.zeros(NM, np.int64)     # snw: vehicle copies handed out by the source so far
    X = sc["X"]; tt = sc["t"]; N = X.shape[0]; nv = sc["n_veh"]; nb = sc["n_beacons"]
    Y = sc.get("Y")                      # optional second coordinate: real-map (OSM) geometry
    is_b = np.zeros(N, bool); is_b[nv:] = True
    src = sc["src"]
    t_end = t_end if t_end is not None else min(float(tt[-1]), ttl + 30.0)
    has = np.zeros((N, NM), bool); hop = np.full((N, NM), 99, np.int16)
    when = np.full((N, NM), np.nan)
    queued = np.zeros((N, NM), bool); last_enq = np.full((N, NM), -1e9); ncopy = np.zeros((N, NM), np.int32)
    next_tx = np.zeros(N)
    phase = rng.uniform(0.0, hello, N)
    has[src, :] = True; hop[src, :] = 0; when[src, :] = 0.0; queued[src, :] = True
    deliv = np.full((NM, nb), np.nan); deliv_hop = np.full((NM, nb), np.nan)
    tx_data = np.zeros(NM); tx_total = 0.0
    datarate = np.zeros(N); win_tx = np.zeros(N)
    cur_sec = -1; nbr = None
    steps = int(round(t_end / dt))
    k0 = int(np.argmin(np.abs(tt)))
    # ---- hybrid: Sub-GHz beacon uplink to the centre (option A)
    up_arr = np.full((nb, NM), np.inf); up_ready = np.full((nb, NM), np.inf)
    up_ok = np.zeros((nb, NM), bool); up_done = np.full((nb, NM), np.inf)
    busy_until = np.zeros(nb); up_tx = 0; up_defer = 0
    if hybrid:
        a_sub = spec.airtime("subghz", spec.RADIO["subghz"]["data_bytes"])
        bx = np.asarray(sc["beacon_x"], float)
        by = np.asarray(sc.get("beacon_y", np.zeros_like(bx)), float)
        dsub = np.hypot(bx[:, None] - bx[None, :], by[:, None] - by[None, :]) <= float(sub_range)
        np.fill_diagonal(dsub, False)
        sub_idx = [np.flatnonzero(dsub[b]) for b in range(nb)]
        rng_up = np.random.default_rng([seed, 9090, int(nb)])   # separate stream: BLE draws stay identical
    else:
        a_sub = 0.0; sub_idx = None; rng_up = None
    for st in range(steps):
        t = st * dt
        sec = int(math.floor(t))
        if sec != cur_sec:
            cur_sec = sec
            datarate = win_tx.copy(); win_tx[:] = 0
            col = min(k0 + sec, X.shape[1] - 1)
            x = X[:, col]
            y = Y[:, col] if Y is not None else None
            alive = ~np.isnan(x)
            if y is not None: alive &= ~np.isnan(y)
            idx = np.flatnonzero(alive)
            pts = np.stack([x[idx], y[idx] if y is not None else np.zeros(len(idx))], 1)
            nbr = [None] * N
            lst_i = []; lst_j = []; lst_d = []
            if len(idx) > 1:
                tree = cKDTree(pts)
                pr = tree.query_pairs(1.6 * R if sig > 0 else R, output_type="ndarray")
                if len(pr):
                    a = idx[pr[:, 0]]; b = idx[pr[:, 1]]
                    d = np.abs(x[a] - x[b]) if y is None else np.hypot(x[a] - x[b], y[a] - y[b])
                    si = np.concatenate([a, b]); ri = np.concatenate([b, a]); dd = np.concatenate([d, d])
                    o = np.argsort(si, kind="stable"); si, ri, dd = si[o], ri[o], np.maximum(dd[o], 1.0)
                    starts = np.searchsorted(si, np.arange(N + 1))
                    nbr = (ri, dd, starts)
                    inr = dd <= R
                    lam = np.bincount(ri[inr], weights=(1.0 / hello + datarate[si[inr]]), minlength=N)
                else:
                    nbr = (np.zeros(0, int), np.zeros(0), np.zeros(N + 1, int)); lam = np.zeros(N)
            else:
                nbr = (np.zeros(0, int), np.zeros(0), np.zeros(N + 1, int)); lam = np.zeros(N)
            lam_eff = lam * (0.5 if lbt else 1.0)
            ri_, dd_, starts = nbr
        # ---- hellos sent in this step
        hs = np.flatnonzero(alive & (((t - phase) % hello) < dt))
        for s in hs:
            a, b = starts[s], starts[s + 1]
            if a == b: continue
            r = ri_[a:b]; d = dd_[a:b]
            ok = _rx_ok(rng, d, R, n_pl, sig, a_h, lam_eff[r])
            r = r[ok]
            if len(r) == 0: continue
            # receivers that hold a message the sender lacks queue it
            need = has[r] & ~has[s][None, :]                       # (k, NM)
            need &= (hop[r] < hop_limit) & ~is_b[r][:, None]
            need &= ((t - last_enq[r]) >= rs_min) & (~queued[r]) & ((t) <= ttl)
            if spray_cap: need &= ncopy[r] < spray_cap
            if snw and not is_b[s]:
                # spray phase: only the source hands copies to vehicles, while its budget lasts
                need &= (r == src)[:, None] & (copies < snw)[None, :]
            rr, mm = np.nonzero(need)
            if len(rr):
                nodes = r[rr]
                queued[nodes, mm] = True; last_enq[nodes, mm] = t
        tx_total += len(hs)
        # ---- data transmissions
        if t <= ttl:
            ready = np.flatnonzero(alive & queued.any(1) & (t >= next_tx) & ~is_b)
            for s in ready:
                m = 0 if queued[s, 0] else 1
                queued[s, m] = False; ncopy[s, m] += 1
                next_tx[s] = t + gap; win_tx[s] += 1; tx_data[m] += 1
                a, b = starts[s], starts[s + 1]
                if a == b: continue
                r = ri_[a:b]; d = dd_[a:b]
                ok = _rx_ok(rng, d, R, n_pl, sig, a_d, lam_eff[r])
                r = r[ok & ~has[r, m]]
                if len(r) == 0: continue
                tr_ = t + a_d
                has[r, m] = True; hop[r, m] = hop[s, m] + 1; when[r, m] = tr_
                if epidemic:
                    queued[r, m] |= (hop[r, m] < hop_limit) & ~is_b[r]
                if snw and s == src:
                    copies[m] += int((~is_b[r]).sum())
                for b_ in r[is_b[r]]:
                    deliv[m, b_ - nv] = tr_ + backhaul
                    deliv_hop[m, b_ - nv] = hop[b_, m] - 1      # relays before the beacon
                    if hybrid and tr_ < up_arr[b_ - nv, m]:
                        up_arr[b_ - nv, m] = tr_; up_ready[b_ - nv, m] = tr_
        # ---- hybrid: beacon -> centre Sub-GHz uplink (one shared channel per neighbourhood)
        if hybrid and t >= 0.0:
            cb, cm = np.nonzero((up_arr <= t) & ~up_ok & (up_ready <= t))
            for k in (rng_up.permutation(len(cb)) if len(cb) else []):
                b_ = cb[k]; m_ = cm[k]
                if up_ok[b_, m_]:
                    continue
                if busy_until[b_] > t:                       # own radio still busy
                    up_ready[b_, m_] = busy_until[b_]
                    continue
                si = sub_idx[b_]
                if len(si) and (busy_until[si] > t).any():   # channel busy in the neighbourhood
                    up_ready[b_, m_] = t + rng_up.uniform(0.1, 1.0)
                    up_defer += 1
                    continue
                busy_until[b_] = t + a_sub
                up_ok[b_, m_] = True; up_done[b_, m_] = t + a_sub; up_tx += 1
        # beacons also forward nothing; nothing else
    got = ~np.isnan(deliv)
    first = np.where(got.any(1), np.nanmin(np.where(got, deliv, np.inf), axis=1), np.nan)
    fhop = np.array([deliv_hop[m][np.nanargmin(np.where(got[m], deliv[m], np.inf))] if got[m].any() else np.nan for m in range(NM)])
    if Y is None:
        near = np.flatnonzero((np.abs(X[:nv, k0] - sc["ev_x"]) <= 5000.0) & ~np.isnan(X[:nv, k0]))
    else:
        dy = Y[:nv, k0] - float(sc.get("ev_y", 0.0))
        near = np.flatnonzero((np.hypot(X[:nv, k0] - sc["ev_x"], dy) <= 5000.0)
                              & ~np.isnan(X[:nv, k0]) & ~np.isnan(dy))
    cov60 = float(np.mean(np.nanmin(np.where(np.isnan(when[near]), np.inf, when[near]), axis=1) <= 60.0)) if len(near) else float("nan")
    out = dict(delivered=[bool(g.any()) for g in got], delay=[float(v) for v in first], hops=[float(v) for v in fhop],
               pairs_delivered=int(got.sum()), pairs_total=int(got.size), tx_data=float(tx_data.sum()),
               tx_hello=float(tx_total), cov60=cov60, n_veh=int(nv), n_beacons=int(nb), cap=cap)
    if hybrid:
        okc = np.isfinite(up_done) & (up_done <= t_end)
        cdel = [bool(okc[:, m].any()) for m in range(NM)]
        ctime = [float(np.min(up_done[:, m][okc[:, m]])) if okc[:, m].any() else float("nan") for m in range(NM)]
        with np.errstate(invalid="ignore"):
            wait = up_done - up_arr
        out.update(center_delivered=cdel, center_delay=ctime,
                   center_pairs=int(okc.sum()), center_pairs_total=int(NM * nb),
                   uplink_tx=int(up_tx), uplink_defer=int(up_defer),
                   uplink_wait_mean=float(np.nanmean(np.where(okc, wait, np.nan))) if okc.any() else float("nan"),
                   a_sub=float(a_sub))
    return out

def _rx_ok(rng, d, R, n_pl, sig, air, lam_r):
    margin = -10 * n_pl * np.log10(d / R)
    link = (margin + (sig * rng.standard_normal(len(d)) if sig > 0 else 0.0)) > 0
    phi = np.minimum(1.0, d / R * 10 ** (CAPTURE_DB / (10 * n_pl)))
    p = np.exp(-phi * lam_r * (air + 0.5 * air + 0.0))
    return link & (rng.random(len(d)) < p)
