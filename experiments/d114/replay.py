"""D114: the doctor's silence banner, old rule against new, over the owner's DI (di-ref.wav) and a stop.
The rig's output is SIMULATED: a healthy rig sounds at -20 dBFS while the guitar is over the gate's -60, a
dead one gives -180. `cd guitarmood && uv run python ../experiments/d114/replay.py` writes replay.csv."""
import csv
import struct
from pathlib import Path

import numpy as np

from guitarmood import silence as s

b = (Path.home() / "Music/fcb-rig/di-ref.wav").read_bytes()
f, d = b.index(b"fmt ") + 8, b.index(b"data") + 8
fmt, ch, sr = struct.unpack("<HHI", b[f:f + 8])
assert fmt == 3 and struct.unpack("<H", b[f + 14:f + 16])[0] == 32, "float32 WAV"
x = np.frombuffer(b[d:d + sr * 30 * ch * 4], "<f4")[::ch].astype(np.float64)
n = int(sr * 0.05)
db = [20 * np.log10(np.sqrt(np.mean(x[k:k + n] ** 2)) + 1e-9) for k in range(0, len(x) - n, n)]
play = len(db) * 0.05
lin = [(i * 0.05, d) for i, d in enumerate(db + [-90.0] * 300)]  # the DI, then 15 s of stopped guitar
rows = []
for rig in ("healthy", "dead"):
    lout = [(t, -20.0 if rig == "healthy" and d > -60 else -180.0) for t, d in lin]
    old = new = 0.0
    first = {}
    for k in range(20, len(lin), 10):  # the doctor looks every half second
        now = lin[k][0]
        a, b = lin[max(0, k - 200):k + 1], lout[max(0, k - 200):k + 1]
        o = max(d for _, d in a) >= s.IN_DB and b[-1][1] < s.OUT_DB
        v = s.dead_now(a, b, now)
        for name, hit in (("old", o), ("new", v)):
            if hit:
                first.setdefault(name, now)
        old, new = old + 0.5 * o, new + 0.5 * v
    rows.append({"rig": rig, "played_s": round(play, 1), "stopped_s": 15, "old_banner_s": old, "new_banner_s": new,
                 "old_first_s": round(first.get("old", -1), 2), "new_first_s": round(first.get("new", -1), 2)})
with open(Path(__file__).with_name("replay.csv"), "w", newline="") as f:
    c = csv.DictWriter(f, rows[0]); c.writeheader(); c.writerows(rows)
print(*rows, sep="\n")
