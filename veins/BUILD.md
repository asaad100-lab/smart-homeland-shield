# Building the Veins layer (exact steps used)

Versions: OMNeT++ 6.0.3, Veins 5.4, SUMO 1.28.0 (eclipse-sumo), gcc, Linux.

## OMNeT++ 6.0.3

```bash
tar xzf omnetpp-6.0.3-linux-x86_64.tgz   # or source tgz
cd omnetpp-6.0.3
# configure.user overrides used:
#   WITH_QTENV=no
#   WITH_OSG=no
#   WITH_NETBUILDER=yes     # REQUIRED: Veins loads NED files at runtime
export PATH=$PWD/bin:$PATH
# bison and flex must be on PATH (any recent version)
make -j$(nproc)
```

## Veins 5.4 + patch

```bash
tar xzf veins-veins-5.4.tar.gz
cd veins-veins-5.4   # patch is a unified diff of src/veins/modules/mobility/traci/TraCIScenarioManager.cc
patch -p1 < /path/to/package/veins/patch/traciscenariomanager_shs.patch
# The patch makes TraCIScenarioManager read:
#   SHS_EQUIP_FILE : text file, one "vehicleId u" per line; vehicle equipped iff u < penetrationRate
#   SHS_T0         : seconds offset added to the SUMO step time (lets a run start from a saved SUMO state at t_event-10)
# ShieldApp sources: copy package/veins/src/* into src/veins/modules/application/shield/
# Scenario configs:  copy package/veins/sim/*  into examples/shield/
./configure --with-omnetpp=$OMNETPP_HOME
make -j$(nproc) MODE=release
```

## Running one coupled job

`veins/run_veins.py` builds a per-run directory with the generated omnetpp.ini,
launchd config and SUMO configuration that loads the saved state from
`results/veins_state/<road>_q<q>_s<seed>/state.xml`, starts `veins_launchd`,
runs `opp_run_release`, and parses the D/B/V output lines into JSONL.

Transmit-power calibration used for the paper: `veins/calibration.json`
(two-RSU static test, 64 B frames, ~50% reception at 275 m for BLE and
3500 m for Sub-GHz; path-loss exponent alpha = 2.0).
