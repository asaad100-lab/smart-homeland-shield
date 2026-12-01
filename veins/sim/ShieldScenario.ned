package org.car2x.veins.examples.shield;
import org.car2x.veins.nodes.RSU;
import org.car2x.veins.nodes.Scenario;

network ShieldScenario extends Scenario
{
    parameters:
        int numRsu = default(1);
    submodules:
        rsu[numRsu]: RSU {
            @display("i=veins/sign/yellowdiamond;is=vs");
        }
}
