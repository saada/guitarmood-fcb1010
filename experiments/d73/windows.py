# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa>=0.10", "numpy", "soundfile"]
# ///
"""D73 hypothesis 3: is the pitch read at the wrong moment of the owner's note? Re-reads each DI onset's
pitch with other windows (relative to the detected onset; "cut" = stop 5 ms before the next DI onset)
and CQT lengths, the stem side unchanged, every pass at the latency coach gave it (hits.csv), so the
same notes are hit and only the pitch verdict moves. Reads the owner's DIs read-only.

  OMP_NUM_THREADS=1 chrt -i 0 nice -n 19 uv run experiments/d73/windows.py -> experiments/d73/windows.csv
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

ORIG = coach.notes_of
# name: (start s, end s, cut at the next onset, CQT filter scale[, "new": what the attack added, the CQT
# after the onset less the CQT over (b0, b1) s before it, half-wave rectified])
VARIANTS = {
    "new energy, before -50..-10 ms": (0.020, 0.120, True, 1.0, (-0.050, -0.010)),
    "new energy, before -30..0 ms": (0.020, 0.120, True, 1.0, (-0.030, 0.000)),
    "new energy, before -80..-20 ms": (0.020, 0.120, True, 1.0, (-0.080, -0.020)),
    "new energy, before -50..-10, CQT 0.5": (0.020, 0.120, True, 0.5, (-0.050, -0.010)),
    "coach (20-120 ms, cut)": (0.020, 0.120, True, 1.0),
    "0-60 ms, cut": (0.000, 0.060, True, 1.0),
    "-10-50 ms, cut": (-0.010, 0.050, True, 1.0),
    "20-60 ms, cut": (0.020, 0.060, True, 1.0),
    "40-120 ms, cut": (0.040, 0.120, True, 1.0),
    "20-120 ms, no cut": (0.020, 0.120, False, 1.0),
    "20-200 ms, no cut": (0.020, 0.200, False, 1.0),
    "20-120 ms, cut, CQT 0.5": (0.020, 0.120, True, 0.5),
    "0-60 ms, cut, CQT 0.5": (0.000, 0.060, True, 0.5),
    "40-120 ms, cut, CQT 0.5": (0.040, 0.120, True, 0.5),
}


def patched(var):
    a0, z0, cut, scale = var[:4]
    before = var[4] if len(var) > 4 else None

    def notes_of(y, min_gap, rise_db=None, gate_db=coach.GATE_DB, clean=False):
        out = ORIG(y, min_gap, rise_db=rise_db, gate_db=gate_db, clean=clean)
        if gate_db != coach.GATE_DB or not len(out["times"]):  # the stem: as coach reads it
            return out
        import librosa
        C = np.abs(librosa.cqt(y, sr=coach.SR, hop_length=coach.CQT_HOP, fmin=librosa.midi_to_hz(coach.FMIN_MIDI),
                               n_bins=coach.N_BINS, bins_per_octave=12, filter_scale=scale))
        ct = librosa.frames_to_time(np.arange(C.shape[1]), sr=coach.SR, hop_length=coach.CQT_HOP)
        times = out["times"]
        midi, chroma = [], []
        for k, t in enumerate(times):
            nxt = times[k + 1] if k + 1 < len(times) else t + 1.0
            a, z = t + a0, t + z0
            if cut:
                z = max(t + a0 + 0.015, min(z, nxt - 0.005))
            sel = (ct >= a) & (ct <= z)
            if not sel.any():
                sel = np.argmin(np.abs(ct - a)) == np.arange(len(ct))
            spec = C[:, sel].mean(axis=1)
            if before is not None:
                bs = (ct >= t + before[0]) & (ct <= t + before[1])
                if bs.any():
                    new = np.maximum(0.0, spec - C[:, bs].mean(axis=1))
                    if new.max() > 0.1 * spec.max():
                        spec = new
            midi.append(coach.harmonic_pitch(spec))
            chroma.append(coach.chroma_of(spec))
        out["midi"], out["chroma"] = np.array(midi, int), np.array(chroma).reshape(-1, 12)
        return out
    return notes_of


def main():
    s = practice.load_section(H.SHORTS / "sections" / f"{H.SEC}.json")
    lat = {}
    for r in csv.DictReader(open(HERE / "hits.csv")):
        lat[r["pass"]] = float(r["latency_ms"])
    rows = []
    only = sys.argv[1:]  # variant names to run (default: all)
    for pid, wav, speed in H.passes():
        for name, var in VARIANTS.items():
            if only and name not in only:
                continue
            coach.notes_of = patched(var)
            r = coach.score(wav, s, speed, song_id=H.SONG, latency_ms=lat[pid])
            rows.append({"pass": pid, "variant": name, "hit": r["hit"], "pitch_ok": r["pitch_ok"], "score": r["score"]})
            print(rows[-1], flush=True)
    coach.notes_of = ORIG
    with open(HERE / ("windows.csv" if not only else "windows-extra.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print()
    for name in VARIANTS:
        if only and name not in only:
            continue
        g = [r for r in rows if r["variant"] == name]
        print(f"{name:28s} pitch_ok median {np.median([r['pitch_ok'] for r in g]):.3f}  "
              f"range {min(r['pitch_ok'] for r in g):.3f}-{max(r['pitch_ok'] for r in g):.3f}  "
              f"score median {np.median([r['score'] for r in g]):.1f}")


if __name__ == "__main__":
    main()
