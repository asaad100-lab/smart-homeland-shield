"""ns-3 co-simulation of protocol P (layer c). The pip ns3 wheel needs its libraries preloaded for cling."""
import glob, os, sys
if os.environ.get("SHS_NS3_PRELOADED") != "1":
    libs = sorted(glob.glob(os.path.expanduser("~/.local/lib/python3.*/site-packages/ns3/lib64/libns3-dev-*.so")))
    if libs:
        env = dict(os.environ); env["LD_PRELOAD"] = ":".join(libs); env["SHS_NS3_PRELOADED"] = "1"
        os.execve(sys.executable, [sys.executable] + sys.argv, env)
import cppyy
from ns import ns

def build_wifi(n_nodes, range_m):
    nodes = ns.NodeContainer(); nodes.Create(n_nodes)
    channel = ns.YansWifiChannelHelper()
    channel.SetPropagationDelay("ns3::ConstantSpeedPropagationDelayModel")
    channel.AddPropagationLoss("ns3::RangePropagationLossModel", "MaxRange", ns.DoubleValue(range_m))
    phy = ns.YansWifiPhyHelper()
    phy.Set("ChannelSettings", ns.StringValue("{1, 0, BAND_2_4GHZ, 0}"))   # 802.11b is 2.4 GHz
    phy.SetChannel(channel.Create())
    wifi = ns.WifiHelper(); wifi.SetStandard(ns.WIFI_STANDARD_80211b)
    wifi.SetRemoteStationManager("ns3::ConstantRateWifiManager", "DataMode", ns.StringValue("DsssRate1Mbps"),
                                 "ControlMode", ns.StringValue("DsssRate1Mbps"))
    mac = ns.WifiMacHelper(); mac.SetType("ns3::AdhocWifiMac")
    devs = wifi.Install(phy, mac, nodes)
    ns.InternetStackHelper().Install(nodes)
    addr = ns.Ipv4AddressHelper(); addr.SetBase(ns.Ipv4Address("10.1.0.0"), ns.Ipv4Mask("255.255.0.0")); addr.Assign(devs)
    mms = []
    for i in range(n_nodes):
        mm = ns.CreateObject["ns3::ConstantPositionMobilityModel"](); nodes.Get(i).AggregateObject(mm); mms.append(mm)
    return nodes, mms

def run(X, n_veh, n_beacons, src, cfg, seed):
    """X: (N, T) positions at 1 Hz, NaN = absent. Returns raw deliveries etc."""
    import numpy as np
    if not getattr(run, "_c", False):
        cppyy.add_include_path(os.path.dirname(os.path.abspath(__file__))); cppyy.include("shs_p.h"); run._c = True
    from cppyy.gbl import shs
    N = X.shape[0]
    nodes, mms = build_wifi(N, cfg["range_m"])
    sim = shs.CoSim()
    sim.Configure(N, n_beacons, 7000, cfg["ttl"], cfg["hop_limit"], cfg["cap"], cfg["hello"], cfg["grid"],
                  cfg["t_end"], seed, cfg["data_bytes"], cfg["hello_bytes"], cfg.get("spray_cap", 0), cfg.get("resend_min", 1.0))
    for i in range(N): sim.SetMobility(i, mms[i])
    Xf = np.where(np.isnan(X), -1e7, X).astype(np.float32)
    sim.SetTrace(Xf.reshape(-1).tolist(), X.shape[1], 0.0, 1.0)
    rng = np.random.default_rng([seed, 4242, int(cfg["range_m"]), int(cfg["hello"] * 10)])
    sim.SetHelloPhases(rng.uniform(0.0, cfg["hello"], N).tolist())
    sim.SetSource(src, cfg["gen"])
    sim.InitSockets(); sim.Start(); sim.Run()
    out = dict(deliv=[(d.msg, d.beacon, d.t, d.hops) for d in sim.Deliveries()], when=list(sim.When()),
               tx_data=sim.TxData(), tx_hello=sim.TxHello())
    ns.Simulator.Destroy()
    return out
