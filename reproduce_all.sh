#!/bin/sh
# Re-run every reported experiment, in the order of the paper. Every runner is resumable (re-run the same command).
# Expected record counts are in README.md section 4. Run from the package root. Heavy steps: 1 (traces), 5 (ns-3), 6 (Veins).
set -e
cd "$(dirname "$0")"
# 1. Mobility traces (330 traces, ~10 s each; the Veins SUMO states for the 150 matched-cell traces are shipped in results/veins_state)
python3 sumo/make_net.py && sh sumo/make_all_traces.sh
# 2. Python layer: full matrix, matched cells (shadowing and hard cut) -> results/raw/
python3 pylayer/run_batch.py full    results/raw/py_full.jsonl
python3 pylayer/run_batch.py matched results/raw/py_matched.jsonl
python3 pylayer/run_batch.py matched results/raw/py_matched_hardcut.jsonl --hardcut
# 3. Baseline arms (4680 runs) and BLE range sweep (1080 runs): job lists are in results/rerun/
python3 pylayer/run_batch.py results/rerun/jobs_full.jsonl  results/rerun/py_full_baselines.jsonl
python3 pylayer/run_batch.py results/rerun/jobs_range.jsonl results/rerun/py_range_sweep.jsonl
# 4. Hybrid (1080), Sub-GHz contention cell (90), Cairo main (480) and appendix (480)
python3 pylayer/run_hybrid.py hybrid results/rerun/py_hybrid.jsonl
python3 pylayer/run_contention.py results/rerun/py_contention.jsonl
python3 osm/run_cairo.py results/rerun/py_cairo_d6_sp25.jsonl --dens 6 --spacing 2.5
python3 osm/run_cairo.py results/rerun/py_cairo_d3.jsonl      --dens 3
# 5. ns-3 (390 jobs)   6. Veins (390 runs; needs the OMNeT++/Veins build, see veins/BUILD.md)
python3 ns3/make_jobs.py results/jobs/ns3_matched30.jsonl
python3 ns3/run_batch.py results/jobs/ns3_matched30.jsonl results/raw/ns3_matched.jsonl
# python3 veins/run_veins.py matched results/raw/veins_matched.jsonl --seeds 30
# 7. Analysis: every number, table and figure of the paper
python3 analysis/aggregate.py && python3 analysis/make_tables.py
python3 results/rerun/make_figures_dedup.py          # Table 5, Figures 1-4 (writes results/rerun/dedup/)
python3 results/rerun/analyze_hybrid.py
python3 analysis/paper_numbers.py > results/rerun/paper_numbers_output.txt
