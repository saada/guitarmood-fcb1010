# /// script
# dependencies = ["numpy", "scipy", "soundfile"]
# ///
"""D91 (run from the repo root): where should every pedalboard's High Cut sit?
Input: a folder of `rigsim.py --exact --wav DIR` renders (before the High Cut existed).
Writes experiments/d91/bands.csv (each preset's 2-5k / 5-8k / 8-12k / 12-20k energy against its
100 Hz-8 kHz), grid.csv (Butterworth order x cutoff: presence loss vs fizz cut) and loudness.csv
(each preset at its tone.csv hicut_hz: BS.1770 loudness and band changes)."""
import csv, glob, sys
from pathlib import Path
import numpy as np, soundfile as sf
from scipy import signal
sys.path.insert(0, ".")
import tone3000 as t3k

R, OUT = 48000, Path("experiments/d91")
wavs = {Path(w).stem.rsplit("-", 1)[0]: sf.read(w)[0][int(4 * R):int(14.5 * R)] for w in sorted(glob.glob(sys.argv[1] + "/*.wav"))}
spec = {k: signal.welch(y.mean(1), R, nperseg=8192) for k, y in wavs.items()}
band = lambda f, p, lo, hi: p[(f >= lo) & (f < hi)].sum()
BANDS = {"2-5k": (2000, 5000), "5-8k": (5000, 8000), "8-12k": (8000, 12000), "12-20k": (12000, 20000)}

with open(OUT / "bands.csv", "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["preset", *BANDS])
    for k, (f, p) in sorted(spec.items(), key=lambda kv: -band(*kv[1], 8000, 12000) / band(*kv[1], 100, 8000)):
        w.writerow([k, *(round(10 * np.log10(band(f, p, *b) / band(f, p, 100, 8000) + 1e-30), 1) for b in BANDS.values())])
fizzy = sorted(spec, key=lambda k: -band(*spec[k], 8000, 12000) / band(*spec[k], 100, 8000))[:5]

def change(f, p, g, lo, hi):
    return 10 * np.log10(band(f, p * g, lo, hi) / band(f, p, lo, hi))

with open(OUT / "grid.csv", "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["db_per_oct", "fc", "presence_median", "presence_worst", "fizz_cut_5_fizziest", "5-8k_median", "total_worst"])
    for order in (2, 4):
        for fc in (6000, 7000, 8000, 9000, 10000, 12000):
            g = np.abs(signal.freqz(*signal.butter(order, fc, fs=R), worN=spec[fizzy[0]][0], fs=R)[1]) ** 2
            pres = [change(f, p, g, 2000, 5000) for f, p in spec.values()]
            mid = [change(f, p, g, 5000, 8000) for f, p in spec.values()]
            tot = [change(f, p, g, 20, 20000) for f, p in spec.values()]
            fiz = [change(*spec[k], g, 8000, 12000) for k in fizzy]
            w.writerow([order * 6, fc, *(round(v, 2) for v in (np.median(pres), min(pres), np.median(fiz), np.median(mid), min(tot)))])

def lufs(y):  # BS.1770 K-weighting, ungated (the change is what matters)
    b1, a1 = [1.53512485958697, -2.69169618940638, 1.19839281085285], [1, -1.69065929318241, 0.73248077421585]
    b2, a2 = [1, -2, 1], [1, -1.99004745483398, 0.99007225036621]
    k = signal.lfilter(b2, a2, signal.lfilter(b1, a1, y, axis=0), axis=0)
    return -0.691 + 10 * np.log10((k ** 2).mean(0).sum())

hz = {r["name"]: r["daw"]["hicut_hz"] for r in t3k.load_rigs()}
with open(OUT / "loudness.csv", "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["preset", "hicut_hz", "lu", *BANDS])
    for k, y in wavs.items():
        sos = signal.butter(4, hz[k], fs=R, output="sos")
        z = signal.sosfilt(sos, y, axis=0)
        f, p = spec[k]; _, q = signal.welch(z.mean(1), R, nperseg=8192)
        w.writerow([k, hz[k], round(lufs(z) - lufs(y), 2),
                    *(round(10 * np.log10(band(f, q, *b) / band(f, p, *b) + 1e-30), 1) for b in BANDS.values())])
print("fizziest:", fizzy)
