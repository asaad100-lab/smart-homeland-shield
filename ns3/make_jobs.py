"""Write the ns-3 matched-cell job list (13 cells x 30 seeds = 390 jobs).
python3 ns3/make_jobs.py results/jobs/ns3_matched30.jsonl"""
import json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from common import matrix
js = matrix.jobs(matrix.matched(), range(1, 31))
os.makedirs(os.path.dirname(os.path.abspath(sys.argv[1])), exist_ok=True)
open(sys.argv[1], "w").write("\n".join(json.dumps(j) for j in js) + "\n"); print(len(js), "jobs")
