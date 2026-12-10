"""Throwaway: each Record's tuning against A440, in cents, over 30 s excerpts across the song and
over the whole. argv: files."""
import sys

import librosa
import numpy as np

for f in sys.argv[1:]:
    y, sr = librosa.load(f, sr=22050, mono=True)
    n = 30 * sr
    parts = [100 * librosa.estimate_tuning(y=y[i:i + n], sr=sr, resolution=0.01) for i in range(0, len(y) - n, n)]
    whole = 100 * librosa.estimate_tuning(y=y, sr=sr, resolution=0.01)
    print(f"{f.rsplit('/', 1)[-1]:48s} whole {whole:+5.1f} c   median of 30 s parts {np.median(parts):+5.1f} c   "
          f"parts: {' '.join(f'{p:+.0f}' for p in parts)}")
