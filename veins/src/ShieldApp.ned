package org.car2x.veins.modules.application.shield;
import org.car2x.veins.modules.application.ieee80211p.DemoBaseApplLayer;

simple ShieldApp extends DemoBaseApplLayer
{
    parameters:
        @class(veins::ShieldApp);
        string sourceId = default("");       // SUMO id of the vehicle that generates the two reports
        double genTime @unit("s") = default(10s);
        double helloPeriod @unit("s") = default(1s);
        double ttl @unit("s") = default(120s);
        int hopLimit = default(10);
        double cap = default(10);            // send-queue service rate, packets/s
        int sprayCap = default(0);           // 0 = unlimited
        double resendMin @unit("s") = default(1s);
        int dataBytes = default(64);
        int helloBytes = default(32);
        double stopAt @unit("s") = default(200s);
        @display("i=block/app2");
}
