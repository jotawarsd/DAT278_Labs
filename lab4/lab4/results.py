#!/usr/bin/env python3
"""Show the measurements used by the plots: the last valid row of each (variant, frequency).

Usage: python3 results.py [variants...]     e.g.  python3 results.py P2 C5
Every run, including repeated and not-valid ones, stays in data/results.csv.
"""
import csv
import sys

COLUMNS = [("variant", "variant"), ("freq_mhz", "MHz"), ("threads", "threads"),
           ("latency_ms", "ms/frame"), ("gflops", "GFLOP/s"), ("power_w", "W"),
           ("energy_mj", "mJ/frame")]

wanted = [v.upper() for v in sys.argv[1:]]
rows, n_all = {}, 0
try:
    with open("data/results.csv") as f:
        for r in csv.DictReader(f):
            n_all += 1
            if r["valid"] == "1" and (not wanted or r["variant"] in wanted):
                rows[(r["variant"], int(r["freq_mhz"]))] = r      # a later run replaces an earlier one
except OSError:
    sys.exit("data/results.csv not found: measure some variants first (./run.sh preproc 1, ...)")
if not rows:
    sys.exit("no valid measurement" + (f" of {', '.join(wanted)}" if wanted else "") + " yet")

table = [[h for _, h in COLUMNS]]
for key in sorted(rows, key=lambda k: (k[0][0] != "P", k[0], k[1])):
    table.append([rows[key][c] for c, _ in COLUMNS])
width = [max(len(row[i]) for row in table) for i in range(len(COLUMNS))]
for row in table:
    print("  ".join(cell.rjust(w) if j else cell.ljust(w) for j, (cell, w) in enumerate(zip(row, width))))
print(f"\n{len(rows)} rows (last valid run of each variant and frequency); "
      f"all {n_all} runs are in data/results.csv")
