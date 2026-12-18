# /// script
# dependencies = ["numpy", "scipy", "soundfile"]
# ///
"""D91 (run from the repo root): the High Cut stage's real response. `rigd render` of the heavy
instance from a config exported with this branch (`uv run rig-host/export.py DIR`), with the
High Cut opened (its CC = 127) and at 37 (7 kHz) and 53 (10 kHz), against a digital
Butterworth of each order. Writes experiments/d91/response.csv.
Usage: uv run experiments/d91/response.py RIGD CONFIG.json"""
import csv, subprocess, sys
from pathlib import Path
import numpy as np, soundfile as sf
from scipy import signal
sys.path.insert(0, ".")
from qtractor_rig import CC_HICUT  # noqa: E402
rigd, cfg = sys.argv[1], sys.argv[2]
di = str(Path.home() / "Music/fcb-rig/di-ref.wav")
Path("/tmp/d91").mkdir(exist_ok=True)

def render(name, *midi):
    out = f"/tmp/d91/{name}.wav"
    subprocess.run([rigd, "render", cfg, "heavy", di, out, *midi], check=True, capture_output=True)
    y, r = sf.read(out)
    return y[int(4 * r):int(14 * r)].mean(1)

f, a = signal.welch(render("open", f"B0:{CC_HICUT:02X}:7F"), 48000, nperseg=4096)
with open("experiments/d91/response.csv", "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["cc_value", "fc", "at", "measured_db", "butter12_db", "butter24_db"])
    for cc in (37, 53):
        _, b = signal.welch(render(f"cut{cc}", f"B0:{CC_HICUT:02X}:{cc:02X}"), 48000, nperseg=4096)
        fc = 10 + 23990 * cc / 127
        for m in (0.5, 1, 2):
            ref = [20 * np.log10(abs(signal.freqz(*signal.butter(o, fc, fs=48000), worN=[m * fc], fs=48000)[1][0])) for o in (2, 4)]
            w.writerow([cc, round(fc), f"{m}fc", round(10 * np.log10(np.interp(m * fc, f, b) / np.interp(m * fc, f, a)), 1), *(round(v, 1) for v in ref)])
        w.writerow([cc, round(fc), "2-5k", round(10 * np.log10(b[(f >= 2000) & (f < 5000)].sum() / a[(f >= 2000) & (f < 5000)].sum()), 2), "", ""])
