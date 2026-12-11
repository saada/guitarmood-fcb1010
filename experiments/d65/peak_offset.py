# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa>=0.10", "numpy", "soundfile"]
# ///
"""Where the waveform's sharpest rise sits relative to each DI onset the scorer matched (hits) and to
the ones it couldn't (extras): if hits' rises come before the onset time, a fixed before/after window
mis-reads them. Also: the sharpest 9 ms rise (dB) near each, hits vs extras."""
import json
import sys

import numpy as np

sys.path.insert(0, sys.argv[1])
import coach  # noqa: E402

coach.DI_CLEAN = False
wav, section, speed = sys.argv[2], sys.argv[3], float(sys.argv[4])
r = coach.score(wav, section, speed, song_id="in-the-name-of-god", detail=True)
lat = r["latency_ms"] / 1000
cue = json.load(open(section))["cue"]
to_di = lambda song_t: (song_t - cue - lat) / speed  # noqa: E731
hits = np.array([to_di(n["t"] + n["ms"] / 1000) for n in r["notes"] if n["ms"] is not None])
extras = np.array([to_di(t) for t in r["extras"]])
y = coach.load_audio(wav)
blk = int(0.003 * coach.SR)
nb = len(y) // blk
pk = np.abs(y[: nb * blk]).reshape(nb, blk).max(axis=1)
db = 20 * np.log10(pk + 1e-6)
rise = np.full_like(db, -99.0)
rise[3:] = db[3:] - np.maximum.reduce([db[2:-1], db[1:-2], db[:-3]])  # this block over the 3 before (9 ms)


def near(t, a=-0.04, b=0.04):
    i, j = max(3, int((t + a) * coach.SR / blk)), min(nb, int((t + b) * coach.SR / blk) + 1)
    k = i + int(np.argmax(rise[i:j]))
    return (k * blk / coach.SR - t) * 1000, rise[k]


for name, ts in (("hits", hits), ("extras", extras)):
    off = np.array([near(t) for t in ts])
    print(name, len(ts), "sharpest-rise offset ms (q10,q50,q90)", np.percentile(off[:, 0], [10, 50, 90]).round(1).tolist(),
          "| rise dB (q10,q25,q50,q75)", np.percentile(off[:, 1], [10, 25, 50, 75]).round(1).tolist())
