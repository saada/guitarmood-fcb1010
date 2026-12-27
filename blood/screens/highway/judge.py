"""python3 blood/screens/highway/judge.py HIGHWAY [today|forge]: does the highway keep up? Both looks, or the one named.

Three runs of 1,500 full frames for each look (about 40 s), none in a window, at the owner's size: 2376 x 1296 points at scale 1.6, 3802 x 2074
dots. A look passes when the 99th percentile of every run is under LIMIT_MS with the Intel chip at its full clock (kit/bench.blood). Refuses beside a live rig. Exit 0 for a pass, 1 for a fail, 2 when the machine was too busy to judge.
"""
import os
import re
import subprocess
import sys

LIMIT_MS = 8.0   # p99 of a whole frame: 120 frames a second leave 8.3 ms
FRAMES, FROM = 1500, 8.0
SIZE = "2376 1296@1.6"
MOST_LOAD = 4.0  # runnable programs, of 12 cores
LONGEST_S = 40   # for one run

here = os.path.dirname(os.path.abspath(__file__))
if subprocess.run([os.path.join(here, "../../quiet-check"), "Timing the highway"]).returncode:
    sys.exit(2)
exe, looks = sys.argv[1], sys.argv[2:] or ["today", "forge"]
busy = os.getloadavg()[0]
bad = False
for look in looks:
    worst = 0.0
    for _ in range(3):
        try:
            said = subprocess.run([exe, os.path.join(here, "demo.json"), "time", str(FRAMES), str(FROM), look, *SIZE.split()], capture_output=True, text=True, timeout=LONGEST_S).stdout.strip()
        except subprocess.TimeoutExpired:
            said = f"not done in {LONGEST_S} s, p99 999 ms"
        print("  " + said)
        found = re.search(r"at full clock .*?p99 ([\d.]+) ms", said) or re.search(r"p99 ([\d.]+) ms", said)
        worst = max(worst, float(found[1]) if found else 999.0)
    bad = bad or worst >= LIMIT_MS
    print(f"{look}: p99 {worst:.2f} ms at worst, limit {LIMIT_MS:.0f} ms: {'FAIL' if worst >= LIMIT_MS else 'pass'}")
print(f"load {busy:.1f} at the start" + (f": over {MOST_LOAD:.0f}, so this doesn't count" if busy > MOST_LOAD else ""))
sys.exit(2 if busy > MOST_LOAD else bad)
