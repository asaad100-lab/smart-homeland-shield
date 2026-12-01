#include "veins/modules/application/shield/ShieldApp.h"
#include <cstdio>
#include <cstdlib>

using namespace veins;
Define_Module(veins::ShieldApp);

void ShieldApp::initialize(int stage)
{
    DemoBaseApplLayer::initialize(stage);
    if (stage != 0) return;
    isBeacon = (mobility == nullptr);
    myId = isBeacon ? ("rsu" + std::to_string(getParentModule()->getIndex())) : mobility->getExternalId();
    sourceId = par("sourceId").stdstringValue();
    genTime = par("genTime").doubleValue(); hello = par("helloPeriod").doubleValue(); ttl = par("ttl").doubleValue();
    cap = par("cap").doubleValue(); resendMin = par("resendMin").doubleValue(); stopAt = par("stopAt").doubleValue();
    hopLimit = par("hopLimit"); sprayCap = par("sprayCap"); dataBytes = par("dataBytes"); helloBytes = par("helloBytes");
    helloEvt = new cMessage("hello", HELLO_EVT); serveEvt = new cMessage("serve", SERVE_EVT); fireEvt = new cMessage("fire", FIRE_EVT);
    scheduleAt(simTime() + uniform(0, hello), helloEvt);
    if (!isBeacon && myId == sourceId) scheduleAt(std::max(simTime() + 0.0001, SimTime(genTime)), fireEvt);
}

void ShieldApp::handleSelfMsg(cMessage* msg)
{
    switch (msg->getKind()) {
    case HELLO_EVT: sendHello(); if (simTime() < stopAt) scheduleAt(simTime() + hello, helloEvt); break;
    case SERVE_EVT: serve(); break;
    case FIRE_EVT:
        for (int m = 0; m < NM; ++m) { has[m] = true; hop[m] = 0; when[m] = simTime().dbl() - genTime; enqueue(m); }
        break;
    default: DemoBaseApplLayer::handleSelfMsg(msg);
    }
}

void ShieldApp::sendHello()
{
    ShieldMsg* h = new ShieldMsg("hello");
    populateWSM(h);
    h->setPtype(0);
    int bm = 0; for (int m = 0; m < NM; ++m) if (has[m]) bm |= (1 << m);
    h->setBitmap(bm);
    h->addByteLength(helloBytes);
    sendDown(h); txHello++;
}

void ShieldApp::enqueue(int m)
{
    queued[m] = true; lastEnq[m] = simTime().dbl();
    if (!serving) {
        serving = true;
        double d = nextTx - simTime().dbl(); if (d < 0) d = 0;
        scheduleAt(simTime() + d, serveEvt);
    }
}

void ShieldApp::serve()
{
    serving = false;
    double t = simTime().dbl();
    int m = queued[0] ? 0 : (queued[1] ? 1 : -1);
    if (m < 0) return;
    queued[m] = false;
    if (t - genTime <= ttl) {
        ShieldMsg* d = new ShieldMsg("data");
        populateWSM(d);
        d->setPtype(1); d->setMid(m); d->setHop(hop[m]);
        d->addByteLength(dataBytes);
        sendDown(d); ncopy[m]++; txData++;
        nextTx = t + 1.0 / cap;
    }
    if (queued[0] || queued[1]) { serving = true; scheduleAt(simTime() + 1.0 / cap, serveEvt); }
}

void ShieldApp::onWSM(BaseFrame1609_4* frame)
{
    ShieldMsg* w = dynamic_cast<ShieldMsg*>(frame);
    if (!w) return;
    double t = simTime().dbl();
    rxCount[w->getPtype() == 1 ? 1 : 0]++;
    if (w->getPtype() == 1) {
        int m = w->getMid(); if (m < 0 || m >= NM || has[m]) return;
        has[m] = true; hop[m] = w->getHop() + 1; when[m] = t - genTime;
        if (isBeacon) delivs.push_back({m, t - genTime, w->getHop()});
        return;
    }
    if (isBeacon) return;
    if (t - genTime > ttl) return;
    for (int m = 0; m < NM; ++m) {
        if (!has[m] || (w->getBitmap() & (1 << m)) || queued[m]) continue;
        if (hop[m] >= hopLimit) continue;
        if (t - lastEnq[m] < resendMin) continue;
        if (sprayCap && ncopy[m] >= sprayCap) continue;
        enqueue(m);
    }
}

void ShieldApp::finish()
{
    DemoBaseApplLayer::finish();
    const char* path = getenv("SHS_OUT");
    if (!path) return;
    FILE* f = fopen(path, "a");
    if (!f) return;
    if (isBeacon) {
        for (auto& d : delivs) fprintf(f, "D %s %d %.6f %d\n", myId.c_str(), d.m, d.t, d.hops);
        fprintf(f, "B %s %ld %ld %ld %ld\n", myId.c_str(), txData, txHello, rxCount[0], rxCount[1]);
    }
    else {
        fprintf(f, "V %s %ld %ld %.4f %.4f %ld %ld\n", myId.c_str(), txData, txHello, when[0], when[1], rxCount[0], rxCount[1]);
    }
    fclose(f);
}
