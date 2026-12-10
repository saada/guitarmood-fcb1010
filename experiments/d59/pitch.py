# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa>=0.10", "numpy", "soundfile"]
# ///
"""D59: which pitch-class rule catches a wrong note (1-2 semitones off) without flagging right
ones? Per hit of synthetic passes (σ = 10 ms, errors on): the truth (ok / wrong), the stem's and
the DI's pitch, and the share of the stem's chroma at the played class. -> OUTDIR/pitch.csv

  nice -n 19 uv run experiments/d59/pitch.py OUTDIR
"""

import csv
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bench  # noqa: E402
import coach  # noqa: E402
import synth  # noqa: E402

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
rows = []
for scale in (1.0, 0.5):
    coach.CQT_SCALE = scale
    bench._cache.clear()
    for name in ("synth", "itnog-unison-1", "as-i-am-solo"):
        notes, sec, stem = bench.source(name, out)
        for speed in (0.5, 1.0):
            for seed in (0, 1):
                y, truth = synth.perform(notes, sec, speed, bench.LATENCY, 0.010, True, seed=seed)
                di = out / "pitch-di.wav"
                synth.write(di, y)
                r = coach.score(di, sec, speed, stem_path=stem, detail=True)
                tt = np.array([t for t, _ in truth["notes"]])
                for n in r["notes"]:
                    if n["ms"] is None:
                        continue
                    k = int(np.argmin(np.abs(tt - n["t"])))
                    if abs(tt[k] - n["t"]) > 0.04:
                        continue
                    rows.append({"cqt_scale": scale, "source": name, "speed": speed, "seed": seed, "truth": truth["notes"][k][1],
                                 "ref_midi": n["midi"], "played_midi": n["played_midi"], "share": n["share"]})
with open(out / "pitch.csv", "w", newline="") as f:
    w = csv.DictWriter(f, list(rows[0]))
    w.writeheader()
    w.writerows(rows)

RULES = {
    "share<0.5 (chroma)": lambda r: r["share"] < 0.5,
    "share<0.8 (chroma)": lambda r: r["share"] < 0.8,
    "pc != stem pitch pc": lambda r: r["played_midi"] % 12 != r["ref_midi"] % 12,
    "pc != stem pc and share<0.8": lambda r: r["played_midi"] % 12 != r["ref_midi"] % 12 and r["share"] < 0.8,
}
for scale in (1.0, 0.5):
    for src in ("synth", "itnog-unison-1", "as-i-am-solo"):
        g = [r for r in rows if r["cqt_scale"] == scale and r["source"] == src]
        wrong = [r for r in g if r["truth"] == "wrong"]
        ok = [r for r in g if r["truth"] == "ok"]
        for name, rule in RULES.items():
            print(f"scale {scale} {src:15s} {name:28s} wrong flagged {sum(map(rule, wrong)):3d}/{len(wrong):3d}"
                  f"  right flagged {sum(map(rule, ok)):3d}/{len(ok):4d}")
