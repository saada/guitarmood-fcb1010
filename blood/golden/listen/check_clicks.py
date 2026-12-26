"""The metronome's eight clicks (four sounds, a beat and beat 1) as each GuitarMood writes them for `rigd metronome`: sample by sample.

    python check_clicks.py APP SCRATCH        (GuitarMood's Python, with the repo on PYTHONPATH)

Said before it ran: the same length, and every 16-bit sample the same, but for at most one step where the two sides' last bit of rounding falls
on either side of a whole number (both cut the fraction off; numpy's FFT and Blood's agree to about 1e-12). Beat 1 is 3 dB over a beat.
"""
import os
import subprocess
import sys
import wave
from pathlib import Path

import metronome
import numpy as np

app, scratch = sys.argv[1], Path(sys.argv[2])
wrong = total = steps = 0


def samples(path):
    with wave.open(path) as w:
        assert w.getparams()[:3] == (1, 2, 48000)
        return np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(int)


for name in metronome.SOUNDS:
    out = subprocess.run([app, "practice", ".", "click", name], env={**os.environ, "XDG_CACHE_HOME": str(scratch)}, capture_output=True, text=True, check=True).stdout.strip().split("\t")
    for accent, path in ((False, out[1]), (True, out[2])):
        a, b = (metronome.hit(name, accent, 48000) * 32767).astype("<i2").astype(int), samples(path)
        if len(a) != len(b):
            print("BAD ", name, accent, len(a), len(b))
            wrong += 1
            continue
        d = np.abs(a - b)
        total, steps, wrong = total + len(a), steps + int((d == 1).sum()), wrong + int((d > 1).sum())
        print(f"{name}{' beat 1' if accent else ''}: {len(a)} samples, {(d > 0).sum()} differ, at most by {d.max()}, peak {np.abs(b).max() / 32767:.3f}")
print(f"{total} samples: {steps} one step apart, {wrong} wrong")
sys.exit(1 if wrong else 0)
