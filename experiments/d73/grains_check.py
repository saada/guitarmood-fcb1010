# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa>=0.10", "numpy", "soundfile"]
# ///
"""D73: why D59's "owner-di" grain passes read pitch_ok 0.63-0.82 with no wrong note. One grain pass of unison 1
(100 %, sigma 10 ms, no errors) and one pluck pass; per hit: the truth (the note synthesised), coach's read,
pyin's read, the source grain's own label and the resampling ratio. Writes WAVs only to /tmp.

  OMP_NUM_THREADS=1 chrt -i 0 nice -n 19 uv run experiments/d73/grains_check.py -> experiments/d73/grains.csv
"""
import csv
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "d59"))
sys.path.insert(0, str(HERE))
import bench  # noqa: E402
import coach  # noqa: E402
import synth  # noqa: E402
from pyin_check import f0_track, window_f0  # noqa: E402


def main():
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        notes, sec, stem = bench.source("itnog-unison-1", out)
        grains = synth.di_grains()
        for timbre in ("owner-di", "pluck"):
            y, truth = synth.perform(notes, sec, 1.0, bench.LATENCY, 0.010, False, seed=0, timbre=timbre,
                                     grains=grains if timbre == "owner-di" else None)
            di = out / "di.wav"
            synth.write(di, y)
            r = coach.score(di, sec, 1.0, stem_path=stem, detail=True, latency_ms=bench.LATENCY * 1000, stem_lag=0.0)
            tr = f0_track(coach.load_audio(di))
            hits = [n for n in r["notes"] if n["ms"] is not None]
            for k, n in enumerate(hits):
                t = (n["t"] + n["ms"] / 1000 - sec["cue"] - bench.LATENCY)
                nxt = (hits[k + 1]["t"] + hits[k + 1]["ms"] / 1000 - sec["cue"] - bench.LATENCY) if k + 1 < len(hits) else t + 1
                m, p = window_f0(tr, t + 0.02, t + max(0.035, min(0.12, nxt - t - 0.005)))
                rows.append({"timbre": timbre, "t": n["t"], "truth_midi": n["midi"], "coach_read": n["played_midi"],
                             "ok": int(n["ok"]), "pyin_read": "" if m is None else round(m, 2), "pyin_prob": round(p, 2)})
            g = [x for x in rows if x["timbre"] == timbre]
            pyok = [x for x in g if x["pyin_read"] != "" and round(x["pyin_read"]) % 12 == x["truth_midi"] % 12]
            print(f"{timbre}: hits {len(g)}, coach pitch_ok {r['pitch_ok']}, pyin class = truth {len(pyok)}/{len(g)}, "
                  f"coach wrong & pyin right {sum(1 for x in pyok if not x['ok'])}", flush=True)
    with open(HERE / "grains.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
