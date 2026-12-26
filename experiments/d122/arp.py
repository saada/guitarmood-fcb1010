# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "scipy", "soundfile"]
# ///
"""D122: a let-ring arpeggio at -4, where every new pick re-syncs the notes still ringing. Energy off the shifted
partials (dB; `ideal` is the arpeggio synthesized at the shifted pitch), and the attacks.
  D122=SCRATCH uv run experiments/d122/arp.py > arp.csv"""
import numpy as np

import bench as b

RATIO = 2 ** (-4 / 12)


def arp(fs, ratio=1.0):
    x, at = np.zeros(6 * b.R), []
    for i in range(20):  # a note every 230 ms, each string cut when it is picked again
        a = int((0.5 + 0.23 * i) * b.R)
        y = b.pluck(fs[i % len(fs)] * ratio, 3.0, 1.5, pick=0.05, seed=i % len(fs))[:int(0.23 * len(fs) * b.R) + 144]
        y[:48] *= np.linspace(0, 1, 48)
        y[-144:] *= np.linspace(1, 0, 144)
        m = min(len(y), len(x) - a)
        x[a:a + m] += 0.2 * y[:m]
        at.append(a)
    return x, at


print("arpeggio,engine,off dB,worst attack ms,missed,doubled")
for name, fs in {"E9": [82.41, 146.83, 207.65, 246.94, 369.99], "low B": [61.74, 92.5, 123.47, 146.83]}.items():
    print(f"{name},ideal,{b.off_db(arp(fs, RATIO)[0], fs, RATIO):.1f},,,")
    x, at = arp(fs)
    for e in ("today: TONE3000 splice 30 ms", "rigd shift.rs"):
        y = b.ENGINES[e](x.astype(np.float32), -4)[0]
        d, missed, doubled = b.attacks(x, y, at, RATIO)
        print(f"{name},{e},{b.off_db(y, fs, RATIO):.1f},{d.max():.1f},{missed},{doubled}")
