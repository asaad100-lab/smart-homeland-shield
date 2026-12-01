#pragma once
#include "veins/veins.h"
#include "veins/modules/application/ieee80211p/DemoBaseApplLayer.h"
#include "veins/modules/application/shield/ShieldMsg_m.h"
#include <string>
#include <vector>

namespace veins {

// Protocol P (epidemic store-and-forward with hello summaries and a send queue). Same logic as pylayer/shs_py.py and ns3/shs_p.h.
class VEINS_API ShieldApp : public DemoBaseApplLayer {
public:
    void initialize(int stage) override;
    void finish() override;
protected:
    enum { HELLO_EVT = 101, SERVE_EVT = 102, FIRE_EVT = 103 };
    static const int NM = 2;
    void handleSelfMsg(cMessage* msg) override;
    void onWSM(BaseFrame1609_4* wsm) override;
    void sendHello();
    void enqueue(int m);
    void serve();
    bool isBeacon = false;
    std::string myId;
    std::string sourceId;
    double genTime, hello, ttl, cap, resendMin, stopAt;
    int hopLimit, sprayCap, dataBytes, helloBytes;
    bool has[NM] = {false, false}; int hop[NM] = {99, 99}; bool queued[NM] = {false, false};
    double lastEnq[NM] = {-1e9, -1e9}; int ncopy[NM] = {0, 0}; double when[NM] = {-1, -1}; double firstTime[NM] = {-1, -1};
    double nextTx = 0; bool serving = false; long txData = 0, txHello = 0; long rxCount[2] = {0, 0};
    cMessage *helloEvt = nullptr, *serveEvt = nullptr, *fireEvt = nullptr;
    struct Deliv { int m; double t; int hops; };
    std::vector<Deliv> delivs;
};
}
