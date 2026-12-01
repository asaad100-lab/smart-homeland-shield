# Reproducibility package: Smart Homeland Shield (paper version v12; numbers unchanged from v11 except the corrected CI endpoints and radio split)

Supplementary material for "Smart Homeland Shield: A Simulation Study of a Vehicular Mesh for Incident and Theft Reporting"
(author: Ahmed Saad Zaghloul Gaber Serag). Everything here re-runs, from the code and seeds, the simulations behind every
number in the paper. All results are simulation outputs; there is no field data. Package date: 2026-12-01.

## 1. What is simulated
Protocol P (hello-driven store-and-forward relay of 64-byte reports from a source vehicle to roadside beacons), compared with
source-only, Epidemic and Spray-and-Wait. Three layers: the Python layer (`pylayer/`, explicit BLE / Sub-GHz airtime and
collisions), ns-3 3.44 (`ns3/`) and Veins 5.4 on OMNeT++ 6.0.3 with SUMO 1.28.0 (`veins/`), on the same SUMO traces and seeds.
The hybrid design (vehicles BLE, beacons uplink to the centre over Sub-GHz) and the Cairo scenario (OpenStreetMap geometry,
simulated mobility, `osm/`) run in the Python layer only.

## 2. Layout
```
common/ sumo/ ns3/ veins/ pylayer/ osm/ analysis/   code (pylayer/run_hybrid.py, run_contention.py, osm/run_cairo.py: Sections 4.9-4.10)
osm/cairo20_mtp.json                                  OpenStreetMap extract used by the paper (motorway, trunk, primary; 20 km around Tahrir Square)
osm/earlier_extracts/                                 earlier extracts, used only by the excluded artefact runs
results/raw/                                          v10 raw runs (py_full 3060, py_matched 390, py_matched_hardcut 390, ns3_matched 390, veins_matched 390)
results/rerun/                                        baselines, range sweep, hybrid, contention, Cairo raw runs + job lists + analysis scripts + figures
results/rerun/excluded_artifact_runs/                 two Cairo runs the paper excludes (setup artefacts, see paper Section 4.10), kept for transparency
results/rerun/checks/                                 312-run early consistency check of the baseline arms on X1 (not used in the paper)
results/veins_state/                                  SUMO states and routes for the 150 matched-cell traces (needed by the Veins layer)
results/summary_all.csv, results/tables.md            v10 aggregate outputs (cross-layer Table 7)
results/rerun/paper_numbers_output.txt                output of analysis/paper_numbers.py (all numbers re-derived from the raw files)
reproduce_all.sh, requirements.txt                    run order and versions
CHECKSUMS.sha256                                      SHA-256 of every file in this package
```
Not included (too large for the supplementary archive; deposit separately if the journal's repository requires it): the 330 mobility
traces (about 600 MB). They regenerate bit-identically with `sh sumo/make_all_traces.sh` (about 10 s per trace). We regenerated the 150 traces
of the matched cells and compared them with the stored traces: 150 of 150 identical (positions, times, directions, equipment draws).

## 3. Paper statement -> file
| Paper | Where |
|---|---|
| Sec 3.1-3.2 layers, SUMO traces | `pylayer/shs_py.py`, `ns3/`, `veins/`, `sumo/gen_trace.py`, `sumo/make_all_traces.sh` |
| Sec 3.4 matrix (102 cells, X1-X13) | `common/matrix.py`, `results/raw/py_full.jsonl`, `py_matched*.jsonl` |
| Sec 3.5 baselines, dedup | `results/rerun/jobs_full.jsonl`, `py_full_baselines.jsonl`; dedup check in `analysis/paper_numbers.py` (1440 run pairs, 0 differences) |
| Table 5, Figures 1-4, Sec 4.2-4.6 | `results/rerun/make_figures_dedup.py` (seed 7), `analysis/paper_numbers.py` |
| Range sweep (Sec 4.5) | `results/rerun/jobs_range.jsonl`, `py_range_sweep.jsonl` |
| Table 6 (Sec 4.7), Table 7 (Sec 4.8) | `results/raw/py_full.jsonl`, `analysis/paper_numbers.py`, `results/tables.md` |
| Table 8, contention cell (Sec 4.9) | `pylayer/run_hybrid.py`, `run_contention.py`, `py_hybrid.jsonl`, `py_contention.jsonl`, `analyze_hybrid.py` |
| Table 9, Appendix A (Sec 4.10) | `osm/`, `py_cairo_d6_sp25.jsonl`, `py_cairo_d3.jsonl` |
| Veins calibration | `veins/calibration.json`, `veins/calibrate.py` |

## 4. Expected raw record counts (one JSON object per run)
py_full 3060; py_matched 390; py_matched_hardcut 390; ns3_matched 390; veins_matched 390; py_full_baselines 4680;
py_range_sweep 1080; py_hybrid 1080; py_contention 90; py_cairo_d6_sp25 480; py_cairo_d3 480. Total 12,990 reported runs.
Excluded artefact runs: py_cairo 480, py_cairo_d6 480.

## 5. Requirements and run order
See `requirements.txt` and `reproduce_all.sh`. Python 3.10. ns-3 and Veins need their own builds (`veins/BUILD.md`).
Runners are resumable and skip finished jobs. A 1-CPU, 2 GB machine was used; run one heavy batch at a time.

## 6. Verification performed on 2026-12-01
Re-running the code from this package and comparing with the stored raw files (delivery, delay, hops, transmissions, centre delivery):
24 of 24 sampled baseline jobs, 12 of 12 range-sweep jobs, 8 of 8 Cairo jobs and all 66 sampled contention runs identical.
The ns-3 and Veins layers were not re-run in this verification (their stored raw files are the v10 outputs); the Python layer
reproduces the Python rows of the cross-layer table.
`analysis/paper_numbers.py` re-derives Table 5, the radio split, the range sweep, Tables 6-9 and Appendix A from the raw files.
Bootstrap CIs use 10,000 resamples with the generator re-seeded to 7 for each statistic; endpoints can differ by one resolution step
(for 30-seed cells, 1.7 points) from CIs computed with a different resampling stream. Point estimates do not change.

## 7. Notes
- Hybrid intervals (Table 8) are run-level; results/rerun/analyze_hybrid.py prints them.
- Statistics: 10,000-resample run-level bootstrap, paired by cell, seed and radio; Wilson intervals only for the cross-layer k/n counts.
- Random seeds: 1 to 30 in every layer; the source position and the equipped set are seeded per run.
- The hybrid uplink model assumes the centre receiver is reachable from every beacon; only contention between beacons within 3.5 km is modelled.
- Licence: Creative Commons Attribution 4.0 International (CC BY 4.0) for the whole package, as chosen for the Zenodo deposit (DOI 10.5281/zenodo.24726143).
