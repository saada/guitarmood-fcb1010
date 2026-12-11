# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa>=0.10", "numpy", "soundfile"]
# ///
"""D73: a second opinion on each hit's pitch, on both sides. For every hit in hits.csv, pyin's f0 on the
owner's DI (and on the stem, at the expected note) in the same window coach reads (20-120 ms after the
onset, cut short by the next onset), as MIDI with cents. Also the stem's tuning against A440.
Reads the owner's DIs read-only.

  OMP_NUM_THREADS=1 chrt -i 0 nice -n 19 uv run experiments/d73/pyin_check.py
    -> experiments/d73/pyin.csv (one row per hit), prints the tuning and agreement
"""
import csv
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))
sys.path.insert(0, str(HERE))
import coach  # noqa: E402
import hits as H  # noqa: E402
import practice  # noqa: E402

PHOP = 128


def f0_track(y):
    import librosa
    f0, voiced, prob = librosa.pyin(y, fmin=55.0, fmax=1400.0, sr=coach.SR, frame_length=2048, hop_length=PHOP,
                                    center=True)
    t = librosa.frames_to_time(np.arange(len(f0)), sr=coach.SR, hop_length=PHOP)
    return t, f0, voiced, prob


def window_f0(track, a, z):
    t, f0, voiced, prob = track
    sel = (t >= a) & (t <= z) & voiced & np.isfinite(f0)
    if not sel.any():
        return None, 0.0
    m = 69 + 12 * np.log2(np.median(f0[sel]) / 440.0)
    return float(m), float(np.mean(prob[(t >= a) & (t <= z)]))


def main():
    s = practice.load_section(H.SHORTS / "sections" / f"{H.SEC}.json")
    rows = list(csv.DictReader(open(HERE / "hits.csv")))
    out = []
    wavs = {pid: (wav, sp) for pid, wav, sp in H.passes()}
    # the stem, on the song clock (stem_lag as coach reads it): pyin at each expected note
    a0 = s["first_note"] - 1.0
    stem = coach.load_audio(H.STEMS / H.SONG / "guitar.flac", offset=a0 + coach.MP3_STEM_LAG,
                            duration=s["end"] + 1.0 - a0)
    st = f0_track(stem)
    exp_t = sorted({float(r["t"]) for r in rows if r["pass"] != "stem-self"})  # song clock
    stem_read = {}
    for k, t in enumerate(exp_t):
        nxt = exp_t[k + 1] if k + 1 < len(exp_t) else t + 1
        stem_read[round(t, 3)] = window_f0(st, t - a0 + 0.02, t - a0 + max(0.035, min(0.12, nxt - t - 0.005)))
    for pid in sorted({r["pass"] for r in rows} - {"stem-self"}):
        wav, speed = wavs[pid]
        y = coach.load_audio(wav)
        tr = f0_track(y)
        g = sorted((r for r in rows if r["pass"] == pid), key=lambda r: float(r["di_t"]))
        for k, r in enumerate(g):
            t = float(r["di_t"])
            nxt = float(g[k + 1]["di_t"]) if k + 1 < len(g) else t + 1
            m, p = window_f0(tr, t + 0.02, t + max(0.035, min(0.12, nxt - t - 0.005)))
            sm, sp = stem_read.get(round(float(r["t"]), 3), (None, 0.0))
            out.append({**r, "di_pyin": None if m is None else round(m, 2), "di_prob": round(p, 2),
                        "stem_pyin": None if sm is None else round(sm, 2), "stem_prob": round(sp, 2)})
        print(pid, len(g), flush=True)
    with open(HERE / "pyin.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)


if __name__ == "__main__":
    main()
