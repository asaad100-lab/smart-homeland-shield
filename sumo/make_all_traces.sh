#!/bin/sh
# usage: sh sumo/make_all_traces.sh   (resumable). Saves SUMO state/routes (for Veins) for the matched cells.
cd "$(dirname "$0")/.."; export PATH=$HOME/.local/bin:$PATH; mkdir -p results/traces
for s in $(seq 1 30); do
 for r in desert urban rural; do for q in 300 900 1800; do
  f=results/traces/${r}_q${q}_s${s}.npz; keep=""
  case "$r$q" in desert300|desert900|urban300|urban900) keep="--keep results/veins_state/${r}_q${q}_s${s}";; esac
  [ -f $f ] || python3 sumo/gen_trace.py --road $r --q $q --seed $s --out $f $keep
 done; done
 f=results/traces/desertLONG_q300_s${s}.npz
 [ -f $f ] || python3 sumo/gen_trace.py --road desert --q 300 --seed $s --long --out $f --keep results/veins_state/desertLONG_q300_s${s}
 f=results/traces/desertLONG_q900_s${s}.npz
 [ -f $f ] || python3 sumo/gen_trace.py --road desert --q 900 --seed $s --long --out $f
done
echo ALLDONE
