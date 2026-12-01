"""Cairo on a real OpenStreetMap road network: build the node set of one run.

Input: osm/cairo20_mtp.json (Overpass `out geom` for highway=motorway|trunk|primary inside a
20 km box around Tahrir Square, 30.0444 N 31.2357 E).

The synthetic corridors are 1-D (position along a line). A real map is not, so the radio layer
gets an optional second coordinate sc["Y"] and distances become Euclidean. Everything else -
beacon rule, equipped set, source choice, event time, trace length - mirrors common/scenario.py
so the two studies stay comparable.

Mobility: each vehicle gets a random-walk route of ROUTE_EDGES edges on the OSM graph (preferring
to continue straight), then moves at its road's speed limit (capped) for the trace duration.
This is a documented kinematic model, not SUMO: no SUMO binary is available in this environment.
Beacons: placed every `spacing_km` of accumulated length along motorway and trunk ways (the
paper's fixed beacons are toll gates, fuel stations and checkpoints, which sit on those roads).
"""
import json, os, math
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(HERE, "cairo20_mtp.json")
CENTER = (30.0444, 31.2357)
M_PER_DEG_LAT = 111132.0
M_PER_DEG_LON = 111320.0 * math.cos(math.radians(CENTER[0]))
T_WARM = 10.0
T_AFTER = 160.0
ROUTE_EDGES = 8
SPEED_CAP_KMH = 70.0
CLASS_KMH = {"motorway": 100.0, "trunk": 80.0, "primary": 60.0}
CLASS_SPEED_DEFAULT = {"motorway": 100.0, "trunk": 80.0, "primary": 60.0}

_CACHE = {}

def _parse_speed(tag, cls):
    v = tag.get("maxspeed")
    if v:
        try: return min(float(str(v).split()[0]), SPEED_CAP_KMH)
        except (ValueError, IndexError): pass
    return min(CLASS_SPEED_DEFAULT.get(cls, 50.0), SPEED_CAP_KMH)

def _graph():
    """node -> [(nbr, length_m, speed_kmh, bearing_out)], plus way list and node xy in metres."""
    if "g" in _CACHE: return _CACHE["g"]
    d = json.load(open(SRC))
    xy = {}; adj = {}
    ways = []
    for e in d["elements"]:
        tags = e.get("tags", {}); cls = tags.get("highway", "primary")
        nodes = e.get("nodes") or []
        geom = e.get("geometry") or []
        if len(nodes) < 2 or len(geom) != len(nodes): continue
        sp = _parse_speed(tags, cls)
        pts = []
        for nid, g in zip(nodes, geom):
            x = (g["lon"] - CENTER[1]) * M_PER_DEG_LON
            y = (g["lat"] - CENTER[0]) * M_PER_DEG_LAT
            xy[nid] = (x, y); pts.append((nid, x, y))
        ways.append(dict(nodes=nodes, pts=pts, cls=cls, speed=sp, name=tags.get("name", "")))
        for (a, ax, ay), (b, bx, by) in zip(pts[:-1], pts[1:]):
            L = math.hypot(bx - ax, by - ay)
            if L <= 0.5: continue
            brg = math.atan2(by - ay, bx - ax)
            adj.setdefault(a, []).append((b, L, sp, brg))
            adj.setdefault(b, []).append((a, L, sp, brg + math.pi))
    _CACHE["g"] = (adj, ways, xy)
    return _CACHE["g"]

def _within(ways, R):
    out = []
    for w in ways:
        pts = w["pts"]
        if not pts: continue
        mid = pts[len(pts) // 2]
        if math.hypot(mid[1], mid[2]) <= R: out.append(w)
    return out

def _route(adj, rng, start_node, n_edges):
    """Random walk preferring to continue straight; returns list of (node, x, y)."""
    path = []
    cur = start_node; brg_in = None
    for _ in range(n_edges):
        nb = adj.get(cur)
        if not nb: break
        if brg_in is not None and rng.random() < 0.75:
            def delta(b):
                d = abs((b - brg_in + math.pi) % (2 * math.pi) - math.pi)
                return d
            k = int(np.argmin([delta(t[3]) for t in nb]))
        else:
            k = int(rng.integers(len(nb)))
        nxt, L, sp, brg = nb[k]
        path.append((cur, sp, L))
        brg_in = brg; cur = nxt
    return path

def build(R_km, seed, pen, spacing_km, fleet_mult=1.0, n_max=10**6, route_edges=ROUTE_EDGES, dens=9.0):
    """Return the same dict shape as common.scenario.build, with X and Y (metres, 2-D)."""
    adj, ways, xy = _graph()
    R = R_km * 1000.0
    sub = _within(ways, R)
    if not sub: raise SystemExit("no ways within %.1f km" % R_km)
    sub_ids = {n for w in sub for n in w["nodes"]}
    road_km = sum(t[2] for w in sub for t in [(0, 0, 0)]) # placeholder
    road_km = 0.0
    for w in sub:
        for (a, ax, ay), (b, bx, by) in zip(w["pts"][:-1], w["pts"][1:]):
            road_km += math.hypot(bx - ax, by - ay) / 1000.0
    rng = np.random.default_rng([seed, 4711, int(R_km * 100)])
    N = int(min(n_max, max(40, round(road_km * dens))))
    starts = sorted(sub_ids)
    tt = np.arange(-T_WARM, T_AFTER + 1e-9, 1.0)
    X = np.full((len(tt), N), np.nan, np.float32)
    Y = np.full((len(tt), N), np.nan, np.float32)
    ids = []
    for i in range(N):
        for _try in range(20):
            sn = starts[int(rng.integers(len(starts)))]
            if adj.get(sn): break
        path = _route(adj, rng, sn, route_edges)
        if len(path) < 2: continue
        segs = []
        for (nid, sp, L) in path:
            if nid not in xy: break
            segs.append((xy[nid], L, sp))
        if len(segs) < 2: continue
        # polyline: node positions in order
        pts = [s[0] for s in segs]
        last = path[-1][0]
        nxts = [t for t in adj.get(last, [])]
        if nxts:
            nid = nxts[0][0]
            if nid in xy: pts.append(xy[nid])
        cum = [0.0]
        for (ax, ay), (bx, by) in zip(pts[:-1], pts[1:]):
            cum.append(cum[-1] + math.hypot(bx - ax, by - ay))
        total = cum[-1]
        if total < 50.0: continue
        v = min(path[0][1], SPEED_CAP_KMH) / 3.6 * float(rng.uniform(0.75, 1.0))
        s = v * (tt + T_WARM)
        ok = s <= total
        if not ok.any(): continue
        xs = np.interp(s, cum, [p[0] for p in pts])
        ys = np.interp(s, cum, [p[1] for p in pts])
        X[ok, i] = xs[ok]; Y[ok, i] = ys[ok]
        ids.append("osm_%d" % i)
    keep = ~np.all(np.isnan(X), axis=0)
    X = X[:, keep]; Y = Y[:, keep]
    N = X.shape[1]
    p = min(1.0, pen * fleet_mult)
    u = rng.random(N)
    eq = u < p
    k0 = int(np.argmin(np.abs(tt)))
    # source: an equipped vehicle present at the event, inside 1-3 km of the map centre
    present = np.flatnonzero(eq & ~np.isnan(X[k0]) & ~np.isnan(Y[k0]))
    rr = np.hypot(X[k0][present], Y[k0][present])
    cand = present[(rr >= 1000.0) & (rr <= 3000.0)]
    if len(cand) == 0: cand = present
    if len(cand) == 0: raise SystemExit("no equipped vehicle for the source")
    src = int(cand[int(rng.integers(len(cand)))])
    # beacons along motorway/trunk at the requested spacing
    bx, by = [], []
    for w in sub:
        if w["cls"] not in ("motorway", "trunk", "primary"): continue
        acc = 0.0
        for (_, ax, ay), (_, cx, cy) in zip(w["pts"][:-1], w["pts"][1:]):
            seg = math.hypot(cx - ax, cy - ay)
            while acc + seg >= spacing_km * 1000.0:
                f = (spacing_km * 1000.0 - acc) / seg
                bx.append(ax + f * (cx - ax)); by.append(ay + f * (cy - ay))
                acc -= spacing_km * 1000.0
                ax, ay = bx[-1], by[-1]; seg = math.hypot(cx - ax, cy - ay)
                if seg <= 1e-9: break
            acc += seg
    if len(bx) < 2:
        bx = [-R / 2.0, R / 2.0]; by = [0.0, 0.0]
    bx = np.array(bx); by = np.array(by)
    nb = len(bx)
    T = X.shape[0]
    Xn = np.vstack([X.T, np.repeat(bx[:, None], T, axis=1).astype(np.float32)])
    Yn = np.vstack([Y.T, np.repeat(by[:, None], T, axis=1).astype(np.float32)])
    return dict(X=Xn, Y=Yn, t=tt, n_veh=N, n_beacons=nb, src=src,
                ev_x=float(X[k0, src]), ev_y=float(Y[k0, src]), L=2 * R,
                beacon_x=bx, beacon_y=by, veh_ids=ids, road="cairo%gkm" % R_km, q=0,
                pen=pen, seed=seed, spacing_km=spacing_km, n_eq_total=int(eq.sum()),
                road_km=road_km, R_km=R_km)

if __name__ == "__main__":
    for R in (2, 5, 10, 20):
        sc = build(R, 1, 0.3, 5)
        print("R=%2d km  roads %.0f km  vehicles %d  equipped %d  beacons %d  source (%.0f,%.0f) m"
              % (R, sc["road_km"], sc["n_veh"], sc["n_eq_total"], sc["n_beacons"], sc["ev_x"], sc["ev_y"]))
