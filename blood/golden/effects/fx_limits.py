"""Judges d126/parity.py's table by D130's rule: bit for bit without the reverb, and at most -120 dBFS apart with it, which the
control must break. parity.py's own verdict is from before the reverb was in Blood, when all had to be bit for bit.

    python fx_limits.py D126.csv
"""

import csv
import sys

rows = [r for r in csv.DictReader(open(sys.argv[1])) if r["command"] == "fx render"]
control = [r for r in rows if r["case"].startswith("CONTROL")]
wrong = [r for r in rows if r not in control and (float(r["largest_difference_dbfs"]) > -120 if "reverb" in r["case"] or r["case"].startswith(("all", "a new preset")) else int(r["samples_that_differ"]))]
for r in wrong:
    print(r)
good = len(rows) == 30 and not wrong and len(control) == 1 and float(control[0]["largest_difference_dbfs"]) > -120
print("PASS" if good else "FAIL", f"{len(rows)} cases, {len(wrong)} wrong")
sys.exit(not good)
