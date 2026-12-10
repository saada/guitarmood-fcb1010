# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "soundfile"]
# ///
"""D60: do the Record (an mp3, as ffmpeg/mpv decode it), its Demucs stems and its Backing share one
timeline? The click is placed from the drum stem but mixed into the Record or the Backing.
GCC-PHAT lag of each against the Record over 30 s windows (+ = the stem is late).
Appends to timeline_results.csv beside it.  uv run experiments/d60/timeline_check.py SONG_ID"""

import csv
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

RECORDS = Path.home() / "Projects/shorts/records"
SR = 44100


def decode(path, start, dur):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(start), "-t", str(dur), "-i", str(path),
                          "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32)


def gcc_phat(ref, sig, max_ms=300):
    n = 1 << int(np.ceil(np.log2(len(ref) + len(sig))))
    r = np.fft.rfft(sig, n) * np.conj(np.fft.rfft(ref, n))
    cc = np.fft.irfft(r / (np.abs(r) + 1e-12), n)
    m = int(SR * max_ms / 1000)
    cc = np.concatenate([cc[-m:], cc[:m + 1]])
    k = int(np.argmax(np.abs(cc)))
    peak = np.abs(cc[k]) / (np.sort(np.abs(cc))[-20:-1].mean() + 1e-12)
    return (k - m) / SR * 1000, float(peak)


song = sys.argv[1]
rec = RECORDS / f"{song}.mp3"
others = {"drums": RECORDS / "stems" / song / "drums.flac", "guitar": RECORDS / "stems" / song / "guitar.flac",
          "backing": RECORDS / "backing" / f"{song}.no-guitar.flac"}
dur = float(sf.info(others["drums"]).duration)
rows = []
for start in np.linspace(30, dur - 60, 5).round(1):
    ref = decode(rec, start, 30)
    for name, f in others.items():
        lag, peak = gcc_phat(ref, decode(f, start, 30))
        rows.append({"song": song, "window_s": float(start), "track": name, "lag_ms": round(lag, 2), "peak_ratio": round(peak, 1)})
        print(rows[-1], flush=True)
res = Path(__file__).with_name("timeline_results.csv")
new = not res.exists()
with res.open("a", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0]))
    if new:
        w.writeheader()
    w.writerows(rows)
