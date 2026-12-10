# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa>=0.10", "numpy", "soundfile"]
# ///
"""D59: the onset spectrum's FFT size against latency bias and timing noise, on a subset of the
bench (σ = 10 ms, errors on, seeds 0-1). -> OUTDIR/variants.csv

  nice -n 19 uv run experiments/d59/variants.py OUTDIR
"""

import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bench  # noqa: E402
import coach  # noqa: E402

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
rows = []
for n_fft in (2048, 1024, 512):
    coach.N_FFT = n_fft
    bench._cache.clear()  # the real sources' truth is coach's own transcription: redo it per setting
    for name in ("synth", "itnog-unison-1", "as-i-am-solo"):
        for speed in (0.5, 1.0):
            for seed in (0, 1):
                r = bench.run(out, name, speed, 10, True, seed=seed)
                r["n_fft"] = n_fft
                rows.append(r)
                print(n_fft, name, speed, seed, r["latency_err_ms"], r["hit_true"], r["hit"], r["extra_true"], r["extra"],
                      r["abs_true_ms"], r["abs_ms"], flush=True)
with open(out / "variants.csv", "w", newline="") as f:
    w = csv.DictWriter(f, ["n_fft"] + bench.FIELDS)
    w.writeheader()
    w.writerows(rows)
