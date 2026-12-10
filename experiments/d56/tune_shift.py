"""Throwaway: the pitch shift of each render against the plain decode, from the long-term spectrum.
CQT at 10 cents per bin (120 per octave), 55 Hz-3.5 kHz, averaged over time, in dB; the lag that best
lines a render's spectrum up with the decode's is its pitch shift. Also the spread of each render's
per-second shift (a wobble shows as spread). argv: dir of renders from tune_bench.py."""
import sys
from pathlib import Path

import librosa
import numpy as np

d = Path(sys.argv[1])
BPO, FMIN, OCT = 120, 55.0, 6


def spectrum(y, sr):
    C = np.abs(librosa.cqt(y, sr=sr, hop_length=1024, fmin=FMIN, n_bins=BPO * OCT, bins_per_octave=BPO))
    return librosa.amplitude_to_db(C + 1e-9)


def best_lag(a, b, max_lag=10):
    """Lag in bins (10 c) of b against a, by correlation of mean-removed spectra; sub-bin by parabola."""
    a, b = a - a.mean(), b - b.mean()
    lags = range(-max_lag, max_lag + 1)
    c = np.array([np.dot(a[max(0, -l):len(a) - max(0, l)], b[max(0, l):len(b) - max(0, -l)]) for l in lags])
    i = int(np.argmax(c))
    if 0 < i < len(c) - 1:
        frac = 0.5 * (c[i - 1] - c[i + 1]) / (c[i - 1] - 2 * c[i] + c[i + 1])
    else:
        frac = 0.0
    return (list(lags)[i] + frac) * 1200 / BPO


ref_y, sr = librosa.load(d / "decode.wav", sr=None, mono=True)
R = spectrum(ref_y, sr)
ref = R.mean(axis=1)
for w in sorted(d.glob("*.wav")):
    y, _ = librosa.load(w, sr=sr, mono=True)
    S = spectrum(y, sr)
    whole = best_lag(ref, S.mean(axis=1))
    # per ~2 s of the render: how steady is it?
    step = int(2 * sr / 1024)
    per = [best_lag(ref, S[:, i:i + step].mean(axis=1)) for i in range(0, S.shape[1] - step, step)]
    print(f"{w.stem:26s} shift {whole:+5.1f} c   per-2s spread (std) {np.std(per):4.1f} c   range {min(per):+5.0f}..{max(per):+5.0f}")
