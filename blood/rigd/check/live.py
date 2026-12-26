"""Two runs of live.sh side by side: live.py OUT_A OUT_B. The sound and the takes sample by sample, and state.json (each one it
had), the log, what the ears said, what's left behind, line by line. Needs numpy.
FRAMES: the block size of both runs, 1024 if not said.
Aside: the process id, the folder's name, and in the ears' lines the clocks and where the stream began (rigd was up for longer
in one run). A tuner's Hz may be 1e-6 off: its transform isn't Rust's (blood/dsp/parity).
"""
import json, os, re, sys
from pathlib import Path

import numpy as np

A, B = map(Path, sys.argv[1:3])
bad = 0


def say(what, n, of):
    global bad
    bad += n > 0 or of == 0
    print(f"{what}: {n} of {of} differ")


def text(d, name):
    return re.sub(r'"pid": \d+', '"pid": 0', (d / name).read_text()).replace(d.name, "OUT").splitlines()


def lines(name):
    a, b = text(A, name), text(B, name)
    if name in ("run", "err"):
        a, b = (sorted(x, key=lambda q: not q.startswith("rigd:")) for x in (a, b))
    say(name, sum(p != q for p, q in zip(a, b)) + abs(len(a) - len(b)), max(len(a), len(b)) or 1)


def states(d):
    return re.findall(r"^\{.*?^\}", "\n".join(text(d, "states")), re.M | re.S)


FRAMES = int(os.environ.get("FRAMES", 1024))
a, b = (np.fromfile(d / "out.f32", "<f4").reshape(-1, FRAMES, 2) for d in (A, B))
say("samples", int((a != b).sum()), a.size)
if (a != b).any():
    print("  cycles that differ:", *(int(k) for k in np.flatnonzero((a != b).any((1, 2)))[:12]), "... at most", abs(a - b).max())
print(f"  cycles with sound: {int((a != 0).any((1, 2)).sum())} of {len(a)}")
for name in ("state.json", "run", "err", "left", "code"):  # stdout holds the plugins' own lines too, in no order against rigd's
    lines(name)
a, b = states(A), states(B)
say("states on the way", sum(p != q for p, q in zip(a, b)) + abs(len(a) - len(b)), max(len(a), len(b)))
takes = sorted(p.name for p in A.glob("*.wav"))
if takes != sorted(p.name for p in B.glob("*.wav")):
    say("a take's files", 1, 1)
for t in takes:
    p, q = ((d / t).read_bytes() for d in (A, B))
    n = min(len(p), len(q))
    say(t, int((np.frombuffer(p[:n], "u1") != np.frombuffer(q[:n], "u1")).sum()) + abs(len(p) - len(q)), len(p))
if (A / "ears-judge").exists():
    p, q = ([json.loads(x) for x in (d / "ears-judge").read_text().splitlines()] for d in (A, B))
    print("  dropped:", p[-1]["drop"], q[-1]["drop"])
    p, q = ([o for r in rows for o in r.get("o", [])] for rows in (p, q))
    key = "i" if isinstance(p[0], dict) else 0
    shift = q[0][key] - p[0][key]
    for o in q:
        o[key] -= shift
    say("the judge's onsets", sum(m != n for m, n in zip(p, q)) + abs(len(p) - len(q)), len(p))
    p, q = ({r["c"][0] - s: r for r in map(json.loads, (d / "ears-tuner").read_text().splitlines())} for d, s in ((A, 0), (B, shift)))
    both = sorted(set(p) & set(q))
    say("the tuner's readings", sum(p[k]["db"] != q[k]["db"] or abs(p[k]["hz"] - q[k]["hz"]) > 1e-6 for k in both), len(both))
    print(f"  with a pitch: {sum(p[k]['hz'] > 0 for k in both)}; lines only one of them had, before or after the other listened: {len(set(p) ^ set(q))}")
print("PASS" if not bad else "FAIL")
sys.exit(bad > 0)
