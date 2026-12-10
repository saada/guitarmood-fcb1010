# /// script
# requires-python = ">=3.10,<3.12"
# dependencies = ["basic-pitch[onnx]==0.4.0", "numpy<2", "setuptools<81", "soundfile", "scipy"]
# ///
"""D61, part 2: does notes.ghosts() take out distortion's harmonics without taking real notes?

The records have no tab, so this uses passages whose notes are known: plucked strings
(Karplus-Strong at the pitches of a seven-string in B E A D G B E), written as MIDI here, played
distorted (gain, tanh, a 5 kHz cabinet low-pass) or clean, then transcribed by basic-pitch with
notes.SETTINGS. Note F1: a transcribed note is right if its pitch is exact and it starts within
50 ms of a written note's start (one to one).

  uv run experiments/d61/ghost_bench.py OUT.csv
"""
import csv
import json
import os
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import notes  # noqa: E402

SR = 44100
rng = np.random.default_rng(61)


def pluck(midi, dur, amp=0.5):
    f = 440 * 2 ** ((midi - 69) / 12)
    n = int(dur * SR)
    period = SR / f
    p = int(period)
    frac = period - p
    buf = rng.uniform(-1, 1, p)
    buf -= buf.mean()
    out = np.zeros(n)
    for k in range(n):  # Karplus-Strong with a fractional delay and a little damping
        out[k] = buf[k % p]
        nxt = buf[(k + 1) % p]
        buf[k % p] = 0.996 * ((1 - frac) * 0.5 * (buf[k % p] + nxt) + frac * nxt)
    return amp * out * np.minimum(1, np.arange(n) / (0.002 * SR))


def render(events, length, drive):
    y = np.zeros(int(length * SR) + SR)
    for t, d, m, a in events:
        x = pluck(m, d, a)
        i = int(t * SR)
        y[i:i + len(x)] += x
    if drive:
        from scipy.signal import butter, lfilter
        y = np.tanh(drive * y)
        b, a = butter(2, 5000 / (SR / 2))
        y = lfilter(b, a, y)
    return 0.8 * y / np.abs(y).max()


def passages():
    """name -> (events [t, d, midi, amp], drive)."""
    out = {}
    q = 60 / 140 / 4  # 16ths at 140 bpm
    riff = [35, 35, 47, 35, 35, 46, 35, 45, 40, 40, 52, 40, 43, 42, 41, 40] * 2
    out["low riff, distorted"] = ([[k * q, q * 0.9, m, 0.6] for k, m in enumerate(riff)], 12)
    pcs = [(35, 42, 47), (38, 45, 50), (40, 47, 52), (37, 44, 49)] * 2  # root, fifth, octave
    ev = []
    for k, ch in enumerate(pcs):
        for m in ch:
            ev.append([k * 0.43, 0.4, m, 0.45])
    out["power chords, distorted"] = (ev, 10)
    shapes = [(40, 47, 52, 56, 59, 64), (45, 52, 57, 61, 64), (43, 47, 50, 55, 59, 67), (50, 57, 62, 66)]  # E A G D open
    ev = []
    for k, ch in enumerate(shapes * 2):
        for j, m in enumerate(ch):
            ev.append([k * 1.0 + j * 0.012, 0.95, m, 0.35])
    out["open chords, clean"] = (ev, 0)
    arp = [(40, 47, 52, 56), (45, 52, 57, 61), (43, 50, 55, 59), (38, 45, 50, 54)] * 2
    out["arpeggios, clean"] = ([[k * 0.2, 0.6, m, 0.5] for k, m in enumerate(n for a in arp for n in a)], 0)
    line = [71, 74, 76, 78, 79, 78, 76, 74, 71, 69, 67, 69, 71, 74, 76, 79, 81, 79, 76, 74] * 2
    out["solo line, distorted"] = ([[k * q * 2, q * 1.9, m, 0.6] for k, m in enumerate(line)], 8)
    return out


def f1(ref, est, tol=0.05):
    used, hit = set(), 0
    for t, _, m, _ in ref:
        best = None
        for j, e in enumerate(est):
            if j in used or e[2] != m or abs(e[0] - t) > tol:
                continue
            if best is None or abs(e[0] - t) < abs(est[best][0] - t):
                best = j
        if best is not None:
            used.add(best)
            hit += 1
    p, r = hit / max(1, len(est)), hit / max(1, len(ref))
    return p, r, 2 * p * r / max(1e-9, p + r)


def main(out_csv):
    import soundfile as sf
    from basic_pitch import ICASSP_2022_MODEL_PATH
    from basic_pitch.inference import Model, predict
    model = Model(ICASSP_2022_MODEL_PATH)
    rows = []
    with tempfile.TemporaryDirectory(dir=os.environ.get("BENCH_TMP")) as tmp:
        for name, (ev, drive) in passages().items():
            length = max(t + d for t, d, _, _ in ev)
            wav = Path(tmp) / "p.wav"
            sf.write(wav, render(ev, length, drive), SR)
            _, _, events = predict(str(wav), model, **notes.SETTINGS)
            est = [[float(s), float(e) - float(s), int(m), float(a)] for s, e, m, a, *_ in events]
            for ratio in (None, 0.5, 0.6, 0.75, 0.9, 1.0):
                g = set() if ratio is None else notes.ghosts(est, ratio=ratio)
                kept = [x for i, x in enumerate(est) if i not in g]
                p, r, f = f1(ev, kept)
                rows.append({"passage": name, "ghost_ratio": "off" if ratio is None else ratio, "written": len(ev),
                             "transcribed": len(kept), "dropped": len(g), "precision": round(p, 3),
                             "recall": round(r, 3), "f1": round(f, 3)})
                print(json.dumps(rows[-1]), flush=True)
    with open(out_csv, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main(sys.argv[1])
