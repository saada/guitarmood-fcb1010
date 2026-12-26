"""Golden answers for blood/listen's pure parts: the metronome's sounds, matching and scoring a pass, latency, bar lines
and markers, the plucked preview. All made up. The sound itself is checked by check_listen.py.

    PYTHONPATH=<repo>:<site-packages with librosa> python make.py
"""

import json
import random
from pathlib import Path

import numpy as np

import coach
import metronome
import notes
import studio_analysis as sa

HERE = Path(__file__).resolve().parent
rng = random.Random(9)


def some(xs):
    """Enough of a sound to know it: every 37th sample, and its sum of squares."""
    xs = np.asarray(xs, float)
    return {"length": len(xs), "each": [float(x) for x in xs[::37]], "energy": float(np.sum(xs**2))}


def pass_case(n, downbeats):
    ref = sorted(rng.uniform(10, 24) for _ in range(n))
    play = sorted([t + rng.gauss(0.004, 0.02) for t in ref if rng.random() > 0.12] + [rng.uniform(10, 24) for _ in range(n // 8)])
    pairs = coach.match(ref, play)
    ok = [rng.random() > 0.15 for _ in pairs]
    grid = [round(9.1 + 1.7 * k, 3) for k in range(10)] if downbeats else []
    first, end = rng.choice([(10.0, 24.0), (None, None)])
    want = coach.summarize(ref, play, pairs, ok, first_note=first, end=end, downbeats=np.array(grid) if grid else None)
    return {"expected": ref, "played": play, "pairs": [{"expected": i, "played": j} for i, j in pairs], "right": ok, "first": first, "end": end, "downbeats": grid, "want": want}


def lag_case(lag):
    t = np.arange(0, 12, 0.0058)
    hits = np.cumsum([rng.choice([0.12, 0.24, 0.36]) for _ in range(45)])

    def env(shift):
        return sum(rng.uniform(0.6, 1.2) * np.exp(-0.5 * ((t - h - shift) / 0.008) ** 2) for h in hits)
    a, b = env(0), env(-lag)
    out = coach.estimate_latency(t, a, t, b, 0.5, 11.0)
    return {"at": [round(float(x), 6) for x in t], "a": [round(float(x), 5) for x in a], "b": [round(float(x), 5) for x in b]}, out


def main():
    lags = []
    for lag in (0.083, -0.21):
        c, _ = lag_case(lag)
        at, a, b = (np.array(c[k]) for k in ("at", "a", "b"))
        lat, sure = coach.estimate_latency(at, a, at, b, 0.5, 11.0)
        lags.append({**c, "want": {"s": lat, "sure": sure}, "tries": [x for x, _ in coach.latency_candidates(at, a, at, b, 0.5, 11.0)]})
    kicks = []
    for _ in range(12):
        p, k = 0, []
        for i in range(rng.randrange(6, 70)):
            if rng.random() < 0.04:
                p += rng.choice([1, 2, 3])
            k.append(round(rng.uniform(0, 0.6) + (1.0 if (i + p) % 4 == 0 else 0), 4))
        starts, clear = sa.bar_starts(np.array(k))
        kicks.append({"kick": k, "want": [{"beat": int(s), "clear": c} for s, c in zip(starts, clear)]})
    grid = {"beats": [[round(0.5 * k + rng.gauss(0, 0.01), 4), rng.random() > 0.2] for k in range(24)], "bars": [2.0, 4.0]}
    marks = [round(rng.uniform(-1, 13), 3) for _ in range(60)] + [2.0, 4.004, grid["beats"][7][0]]
    snaps = [{"t": t, "to": sa.snap_to_beat(t, grid["beats"]), "place": sa.grid_place(t, grid)} for t in marks]
    levels = [[round(rng.uniform(0, 1) ** 3, 5) for _ in range(72)] for _ in range(30)]
    beats = [round(0.41 * k + 0.05, 4) for k in range(12)]
    sn = [{"id": "x", "t": t, "d": d, "midi": m, "amp": 0.8, "string": 1, "fret": 1, "tech": "", "techs": [], "edited": False, "added": False} for t, d, m in ((1.0, 0.3, 52), (1.21, 0.05, 64), (1.4, 3.0, 45), (2.6, 0.4, 59))]
    data = {
        "hits": [{"sound": s, "accent": a, "rate": sr, "want": some(metronome.hit(s, a, sr))} for s in metronome.SOUNDS for a in (False, True) for sr in ((48000,) if a else (48000, 44100))],
        "render": {"beats": beats, "accents": beats[::4], "end": 4.2, "sound": "bell", "shift": 0.025, "want": some(metronome.render(beats, beats[::4], 4.2, 48000, "bell", 0.025))},
        "bpms": [{"t": t, "speed": s, "want": metronome.bpm_at(beats, t, s)} for t in (-1.0, 0.05, 2.0, 9.0) for s in (1.0, 0.7)],
        "passes": [pass_case(n, d) for n, d in ((40, False), (90, True), (1, False), (25, True))],
        "lags": lags, "kicks": kicks, "grid": {"beats": [{"t": t, "steady": s} for t, s in grid["beats"]], "bars": grid["bars"]}, "snaps": snaps,
        "pitches": [{"levels": x, "want": coach.harmonic_pitch(x)} for x in levels],
        "synth": {"notes": sn, "from": 1.0, "to": 3.0, "rate": 8000, "want": some(notes.synth(sn, 1.0, 3.0, 8000))},
    }
    text = json.dumps(data, separators=(",", ":"))
    (HERE / "listen.json").write_text(text + "\n")
    print("listen", len(text))


if __name__ == "__main__":
    main()
