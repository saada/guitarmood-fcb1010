"""What instr.c saw, with the program's names: instr.py PROGRAM OUT [THREADS]. For each of the busiest threads: how many thousand
instructions a cycle, and the places that took most. The program needs its names (blood build --symbols, Rust's as it is)."""
import bisect
import os
import re
import subprocess
import sys
from collections import Counter

program, out, most = sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 12
own = os.path.basename(program) if len(sys.argv) < 5 else sys.argv[4]
segs = [(int(a, 16), int(v, 16), int(n, 16)) for a, v, n in re.findall(r"LOAD\s+0x(\w+)\s+0x(\w+)\s+0x\w+\s+0x(\w+)", subprocess.run(["readelf", "-lW", program], capture_output=True, text=True).stdout)]
names = sorted((int(p[0], 16), p[2]) for p in (x.split(" ", 2) for x in subprocess.run(["nm", "-C", program], capture_output=True, text=True).stdout.splitlines()) if len(p) == 3 and p[0] and p[1] in "tT")
starts = [a for a, _ in names]


def place(p):
    mod, off = p.rsplit("+", 1)
    if mod != own:
        return mod
    off = int(off, 16)
    at = next((off - a + v for a, v, n in segs if a <= off < a + n), off)
    i = bisect.bisect_right(starts, at) - 1
    return "* " + re.sub(r"::h[0-9a-f]{16}$", "", names[i][1])[:90] if i >= 0 else mod


seconds, period, threads, hits = 1.0, 1, {}, {}
for line in open(out):
    w = line.split()
    if w[0] == "S":
        seconds, period = float(w[1]), int(w[2])
    elif w[0] == "T":
        threads[w[1]] = (w[2], int(w[3]))
    else:
        hits.setdefault(w[1], Counter())[w[2]] += 1
cycles = seconds * 48000 / int(os.environ.get("FRAMES", 512))
print(f"all threads: {sum(n for _, n in threads.values()) / cycles / 1e3:.0f} thousand instructions a cycle")
for tid, (name, n) in sorted(threads.items(), key=lambda t: -t[1][1])[:most]:
    by = Counter()
    for p, k in hits.get(tid, {}).items():
        by[place(p)] += k
    print(f"{name} {tid}: {n / cycles / 1e3:.0f}")
    for where, k in by.most_common(int(os.environ.get("PLACES", 9))):
        print(f"    {k * period / cycles / 1e3:9.1f}  {where}")
