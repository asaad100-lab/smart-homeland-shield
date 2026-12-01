"""Single source of truth for scenarios and parameters (all simulators read this file)."""
import os
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

ROADS = {
    # L metres, lanes per direction, speed limit km/h, event time s, junction signals
    "desert": dict(L=50000.0, lanes=2, vlim=120.0, t_event=1200.0, tls=False,
                   net="desert/desert.net.xml", fwd=["E0"], bwd=["E1"], shadow_n=4.0, shadow_sigma=4.0),
    "urban":  dict(L=12000.0, lanes=2, vlim=60.0, t_event=1200.0, tls=True,
                   net="urban/urban.net.xml", fwd=["F%d" % i for i in range(9)],
                   bwd=["B%d" % i for i in range(8, -1, -1)], shadow_n=3.2, shadow_sigma=6.0),
    "rural":  dict(L=30000.0, lanes=1, vlim=90.0, t_event=1300.0, tls=False,
                   net="rural/rural.net.xml", fwd=["E0"], bwd=["E1"], shadow_n=3.5, shadow_sigma=5.0),
}
# source vehicle is drawn among equipped vehicles inside this window (fractions of L)
EV_WINDOW = (0.15, 0.35)
T_WARM = 10.0                 # trace lead-in before the event
T_AFTER_STD = 160.0           # trace length after the event (standard runs)
T_AFTER_LONG = 1810.0         # for M2 (long TTL) runs

RADIO = {
    # range in metres, bitrate bit/s, data/hello bytes, service rate of the send queue (packets/s)
    "ble":    dict(range_m=275.0,  bitrate=125e3,  data_bytes=64, hello_bytes=32, cap=10.0),
    "subghz": dict(range_m=3500.0, bitrate=1.76e3, data_bytes=64, hello_bytes=32, cap=None),
}
def airtime(radio, nbytes):
    r = RADIO[radio]
    return nbytes * 8.0 / r["bitrate"] if radio == "ble" else {64: 0.440, 32: 0.2706}[nbytes]

PROTO = dict(ttl_crit=120.0, hop_limit=10, buffer=200, hello=1.0, resend_min=1.0,
             backhaul=0.1, spray_cap=0)
SEEDS = list(range(1, 31))
