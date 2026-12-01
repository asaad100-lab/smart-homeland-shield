"""All experiment cells. A cell = one configuration run for seeds 1..30. Layers: py (all cells), ns3 + veins (MATCHED cells)."""
import itertools
def cell(group, road, q, pen, sp, radio, **kw):
    d = dict(group=group, road=road, q=q, pen=pen, spacing_km=sp, radio=radio)
    d.update(kw); return d

def full():
    C = []
    for q, pen, radio in itertools.product((300, 900, 1800), (.1, .3, .6, 1.0), ("ble", "subghz")):
        if radio == "subghz" and q == 1800 and pen > .3: continue
        C.append(cell("E1", "desert", q, pen, 5, radio))
    for q, sp, radio in itertools.product((300, 900, 1800), (2, 10, 20), ("ble", "subghz")):
        if radio == "subghz" and q == 1800: continue
        C.append(cell("E2", "desert", q, .3, sp, radio))
    for radio in ("ble", "subghz"):
        for hop in (5, 20): C.append(cell("E3", "desert", 900, .3, 5, radio, hop_limit=hop))
        for ttl in (60, 300): C.append(cell("E3", "desert", 900, .3, 5, radio, ttl=ttl))
        for h in (.5, 2, 5): C.append(cell("E3", "desert", 900, .3, 5, radio, hello=h))
    for q, pen, radio in itertools.product((300, 900, 1800), (.1, .3, 1.0), ("ble", "subghz")):
        if radio == "subghz" and q == 1800 and pen > .3: continue
        C.append(cell("E6u", "urban", q, pen, 5, radio))
    for q, radio in itertools.product((300, 900), ("ble", "subghz")):
        C.append(cell("E6r", "rural", q, .3, 5, radio))
    # M1 fleet multiplier
    for road, q, sp in (("desert", 300, 5), ("desert", 300, 10), ("desert", 900, 5), ("urban", 300, 5)):
        for fm in (2, 3): C.append(cell("M1", road, q, .1, sp, "ble", fleet_mult=fm))
    # M2 long TTL + 20 hops (long traces)
    for q, pen, sp in ((300, .1, 10), (300, .1, 20), (900, .3, 20)):
        for ttl, hop in ((120, 10), (900, 10), (900, 20), (1800, 20)):
            C.append(cell("M2", "desert", q, pen, sp, "ble", long=True, ttl=ttl, hop_limit=hop))
    # M3 radio/hello/LBT/spray
    for h, lbt in ((1, False), (5, False), (1, True), (5, True)):
        C.append(cell("M3", "desert", 900, .3, 5, "subghz", hello=h, lbt=lbt))
    for road in ("desert", "urban"):
        C.append(cell("M3", road, 900, .3, 5, "ble", spray_cap=3))
        C.append(cell("M3", road, 900, .3, 5, "subghz", spray_cap=3))
    # combined worst case
    C.append(cell("MC", "desert", 300, .1, 10, "ble", fleet_mult=3, long=True, ttl=900, hop_limit=20))
    C.append(cell("MC", "desert", 300, .1, 10, "subghz", fleet_mult=3, long=True, ttl=900, hop_limit=20, hello=5, lbt=True))
    return C

def matched():
    """Cells run in ALL layers (py with shadow, py hard-cut, ns-3, Veins). Same seeds, traces, equipped sets."""
    M = []
    M.append(cell("X1", "desert", 300, .1, 5, "ble"))
    M.append(cell("X2", "desert", 300, .1, 10, "ble"))
    M.append(cell("X3", "desert", 900, .3, 5, "ble"))
    M.append(cell("X4", "desert", 900, .3, 10, "ble"))
    M.append(cell("X5", "desert", 300, .1, 5, "subghz"))
    M.append(cell("X6", "desert", 300, .1, 10, "subghz"))
    M.append(cell("X7", "desert", 900, .3, 5, "subghz"))
    M.append(cell("X8", "urban", 900, .3, 5, "ble"))
    M.append(cell("X9", "urban", 300, .1, 5, "ble"))
    M.append(cell("X10", "urban", 900, .3, 5, "subghz"))
    M.append(cell("X11", "desert", 300, .1, 10, "ble", fleet_mult=3))
    M.append(cell("X12", "desert", 300, .1, 10, "ble", long=True, ttl=900, hop_limit=20))
    M.append(cell("X13", "desert", 300, .1, 10, "ble", fleet_mult=3, long=True, ttl=900, hop_limit=20))
    return M

def jobs(cells, seeds=range(1, 31)):
    out = []
    for c in cells:
        for s in seeds:
            j = {k: v for k, v in c.items() if k != "group"}; j["seed"] = s; j["group"] = c["group"]; out.append(j)
    return out
