// Protocol P on ns-3 (see README section 3). Compiled through cppyy; ns-3 headers are already loaded by `from ns import ns`.
namespace shs {

class PHeader : public ns3::Header
{
public:
  uint8_t kind = 0;      // 0 = hello, 1 = data
  uint8_t msg = 0;       // data: message id
  uint8_t hop = 0;       // data: hops travelled
  uint8_t bitmap = 0;    // hello: messages held (bit m)
  static ns3::TypeId GetTypeId (void)
  { static ns3::TypeId tid = ns3::TypeId ("shs::PHeader").SetParent<ns3::Header> ().AddConstructor<PHeader> (); return tid; }
  ns3::TypeId GetInstanceTypeId (void) const override { return GetTypeId (); }
  uint32_t GetSerializedSize (void) const override { return 4; }
  void Serialize (ns3::Buffer::Iterator i) const override { i.WriteU8 (kind); i.WriteU8 (msg); i.WriteU8 (hop); i.WriteU8 (bitmap); }
  uint32_t Deserialize (ns3::Buffer::Iterator i) override { kind = i.ReadU8 (); msg = i.ReadU8 (); hop = i.ReadU8 (); bitmap = i.ReadU8 (); return 4; }
  void Print (std::ostream &os) const override {}
};

struct Delivery { uint32_t msg; uint32_t beacon; double t; uint32_t hops;
  Delivery () : msg (0), beacon (0), t (0), hops (0) {}
  Delivery (uint32_t m, uint32_t b, double tt, uint32_t h) : msg (m), beacon (b), t (tt), hops (h) {} };

class CoSim
{
public:
  static const int NM = 2;
  void Configure (uint32_t n, uint32_t nb, uint32_t port, double ttl, uint32_t hop_limit, double cap,
                  double hello, double grid, double t_end, uint32_t seed, uint32_t data_bytes,
                  uint32_t hello_bytes, uint32_t spray_cap, double resend_min)
  {
    m_n = n; m_nb = nb; m_port = port; m_ttl = ttl; m_hop_limit = hop_limit; m_gap = 1.0 / cap;
    m_hello = hello; m_grid = grid; m_t_end = t_end; m_data_bytes = data_bytes; m_hello_bytes = hello_bytes;
    m_spray = spray_cap; m_resend = resend_min;
    m_has.assign (n * NM, 0); m_hop.assign (n * NM, 99); m_queued.assign (n * NM, 0);
    m_last_enq.assign (n * NM, -1e9); m_ncopy.assign (n * NM, 0); m_when.assign (n * NM, -1.0);
    m_next_tx.assign (n, 0.0); m_serving.assign (n, 0); m_mob.assign (n, nullptr); m_socks.assign (n, nullptr);
    m_phase.assign (n, 0.0); m_alive.assign (n, 1); m_tx_data = 0; m_tx_hello = 0;
    ns3::RngSeedManager::SetSeed (seed); ns3::RngSeedManager::SetRun (1);
  }
  void SetMobility (uint32_t i, ns3::Ptr<ns3::ConstantPositionMobilityModel> m) { m_mob[i] = m; }
  void SetTrace (std::vector<float> xs, uint32_t n_times, double t0, double dt)
  { m_xs = xs; m_nt = n_times; m_t0 = t0; m_dt = dt; }
  void SetHelloPhases (std::vector<double> ph) { m_phase = ph; }
  void SetSource (uint32_t src, double gen) { m_src = src; m_gen = gen; }
  void InitSockets ()
  {
    for (uint32_t i = 0; i < m_n; ++i)
      {
        ns3::Ptr<ns3::Socket> s = ns3::Socket::CreateSocket (ns3::NodeList::GetNode (i), ns3::UdpSocketFactory::GetTypeId ());
        s->Bind (ns3::InetSocketAddress (ns3::Ipv4Address::GetAny (), m_port));
        s->SetAllowBroadcast (true);
        s->SetRecvCallback (ns3::MakeCallback (&CoSim::OnRecv, this));
        m_socks[i] = s;
      }
  }
  void Start ()
  {
    ns3::Simulator::Schedule (ns3::Seconds (0.0), &CoSim::Grid, this);
    for (uint32_t i = 0; i < m_n; ++i) ns3::Simulator::Schedule (ns3::Seconds (m_phase[i]), &CoSim::Hello, this, i);
    ns3::Simulator::Schedule (ns3::Seconds (m_gen), &CoSim::Fire, this);
    ns3::Simulator::Stop (ns3::Seconds (m_t_end));
  }
  void Run () { ns3::Simulator::Run (); }
  std::vector<Delivery> Deliveries () { return m_deliv; }
  std::vector<double> When () { return m_when; }
  double TxData () { return m_tx_data; }
  double TxHello () { return m_tx_hello; }
private:
  size_t ix (uint32_t i, int m) const { return (size_t) i * NM + m; }
  bool Alive (uint32_t i) const { return m_alive[i] != 0; }
  void Grid ()
  {
    double t = ns3::Simulator::Now ().GetSeconds ();
    double f = (t - m_t0) / m_dt; if (f < 0) f = 0;
    int k = (int) f; if (k > (int) m_nt - 2) k = (int) m_nt - 2; if (k < 0) k = 0;
    double a = f - k;
    for (uint32_t i = 0; i < m_n; ++i)
      {
        float x0 = m_xs[(size_t) i * m_nt + k], x1 = m_xs[(size_t) i * m_nt + k + 1];
        bool al = (x0 > -1e6f) && (x1 > -1e6f);
        double x = al ? x0 * (1.0 - a) + x1 * a : -1e7 - 1000.0 * i;
        m_alive[i] = al ? 1 : 0;
        m_mob[i]->SetPosition (ns3::Vector (x, 0.0, 0.0));
      }
    if (t + m_grid < m_t_end + 1e-9) ns3::Simulator::Schedule (ns3::Seconds (m_grid), &CoSim::Grid, this);
  }
  void Hello (uint32_t i)
  {
    if (Alive (i))
      {
        ns3::Ptr<ns3::Packet> p = ns3::Create<ns3::Packet> (m_hello_bytes - 4);
        PHeader h; h.kind = 0;
        for (int m = 0; m < NM; ++m) if (m_has[ix (i, m)]) h.bitmap |= (1 << m);
        p->AddHeader (h);
        m_socks[i]->SendTo (p, 0, ns3::InetSocketAddress (ns3::Ipv4Address ("255.255.255.255"), m_port));
        m_tx_hello++;
      }
    ns3::Simulator::Schedule (ns3::Seconds (m_hello), &CoSim::Hello, this, i);
  }
  void Fire ()
  {
    for (int m = 0; m < NM; ++m)
      { m_has[ix (m_src, m)] = 1; m_hop[ix (m_src, m)] = 0; m_when[ix (m_src, m)] = 0.0; Enqueue (m_src, m); }
  }
  void Enqueue (uint32_t i, int m)
  {
    double t = ns3::Simulator::Now ().GetSeconds ();
    m_queued[ix (i, m)] = 1; m_last_enq[ix (i, m)] = t;
    if (!m_serving[i])
      {
        m_serving[i] = 1;
        double d = m_next_tx[i] - t; if (d < 0) d = 0;
        ns3::Simulator::Schedule (ns3::Seconds (d), &CoSim::Serve, this, i);
      }
  }
  void Serve (uint32_t i)
  {
    double t = ns3::Simulator::Now ().GetSeconds ();
    m_serving[i] = 0;
    int m = m_queued[ix (i, 0)] ? 0 : (m_queued[ix (i, 1)] ? 1 : -1);
    if (m < 0) return;
    m_queued[ix (i, m)] = 0;
    if (Alive (i) && (t - m_gen) <= m_ttl)
      {
        ns3::Ptr<ns3::Packet> p = ns3::Create<ns3::Packet> (m_data_bytes - 4);
        PHeader h; h.kind = 1; h.msg = m; h.hop = m_hop[ix (i, m)];
        p->AddHeader (h);
        m_socks[i]->SendTo (p, 0, ns3::InetSocketAddress (ns3::Ipv4Address ("255.255.255.255"), m_port));
        m_ncopy[ix (i, m)]++; m_tx_data++;
        m_next_tx[i] = t + m_gap;
      }
    if (m_queued[ix (i, 0)] || m_queued[ix (i, 1)])
      { m_serving[i] = 1; ns3::Simulator::Schedule (ns3::Seconds (m_gap), &CoSim::Serve, this, i); }
  }
  void OnRecv (ns3::Ptr<ns3::Socket> s)
  {
    ns3::Ptr<ns3::Packet> p = s->Recv ();
    if (!p || p->GetSize () < 4) return;
    PHeader h; p->RemoveHeader (h);
    uint32_t i = s->GetNode ()->GetId ();
    if (i >= m_n || !Alive (i)) return;
    double t = ns3::Simulator::Now ().GetSeconds ();
    bool beacon = (i >= m_n - m_nb);
    if (h.kind == 1)
      {
        int m = h.msg; if (m >= NM || m_has[ix (i, m)]) return;
        m_has[ix (i, m)] = 1; m_hop[ix (i, m)] = h.hop + 1; m_when[ix (i, m)] = t - m_gen;
        if (beacon) m_deliv.push_back (Delivery (m, i - (m_n - m_nb), t - m_gen, h.hop));
        return;
      }
    // hello: queue what I hold and the sender lacks
    if (beacon) return;
    if ((t - m_gen) > m_ttl) return;
    for (int m = 0; m < NM; ++m)
      {
        size_t k = ix (i, m);
        if (!m_has[k] || (h.bitmap & (1 << m)) || m_queued[k]) continue;
        if (m_hop[k] >= m_hop_limit) continue;
        if (t - m_last_enq[k] < m_resend) continue;
        if (m_spray && m_ncopy[k] >= m_spray) continue;
        Enqueue (i, m);
      }
  }
  uint32_t m_n = 0, m_nb = 0, m_port = 7000, m_hop_limit = 10, m_src = 0, m_spray = 0;
  uint32_t m_data_bytes = 64, m_hello_bytes = 32;
  double m_ttl = 120, m_gap = 0.1, m_hello = 1, m_grid = 0.02, m_t_end = 150, m_gen = 10, m_resend = 1, m_t0 = 0, m_dt = 1;
  double m_tx_data = 0, m_tx_hello = 0;
  uint32_t m_nt = 0;
  std::vector<float> m_xs;
  std::vector<ns3::Ptr<ns3::ConstantPositionMobilityModel>> m_mob;
  std::vector<ns3::Ptr<ns3::Socket>> m_socks;
  std::vector<uint8_t> m_has, m_queued, m_serving, m_alive; std::vector<int16_t> m_hop;
  std::vector<double> m_last_enq, m_next_tx, m_when, m_phase; std::vector<uint32_t> m_ncopy;
  std::vector<Delivery> m_deliv;
};
} // namespace shs
