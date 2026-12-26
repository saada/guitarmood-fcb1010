"""Golden data for blood/rigapp/match.blood: guitar_match.py's answers on made-up plucks.

    PYTHONPATH=. python blood/golden/rigapp/make_match.py [--check]

A take is a recipe both sides play: decaying, slightly sharp harmonics and noise, rounded to 16 bits, so the samples are the
same to the bit. No recording of anyone's guitar is used.
"""
import json
import random
import sys
import warnings
from pathlib import Path

import numpy as np

import guitar_match as gm
import guitars

HERE = Path(__file__).resolve().parent
R = random.Random(37)


def noise(n, seed):
    """-1..1 from the usual 32-bit generator."""
    out = np.empty(n)
    s = seed
    for i in range(n):
        s = (s * 1664525 + 1013904223) & 0xFFFFFFFF
        out[i] = s / 2147483648.0 - 1.0
    return out


def play(t):
    n = int(t["seconds"] * gm.SR)
    x = np.zeros(n)
    for p in t["plucks"]:
        at = int(p["at"] * gm.SR)
        m = min(n - at, 72000)
        s = np.arange(m) / gm.SR
        f0 = 440.0 * 2.0 ** ((p["midi"] - 69) / 12.0)
        for k in range(1, 13):
            f = f0 * k * (1.0 + p["stiff"] * k * k) ** 0.5
            x[at:at + m] += p["amp"] * k ** -p["dull"] * np.sin(2 * np.pi * f * s) * np.exp(-p["decay"] * k ** 0.5 * s)
    x += t["hiss"] * noise(n, t["seed"])
    return np.clip(np.floor(x * 32767.0 + 0.5), -32768, 32767) / 32768.0


def take(notes, amp, dull, hiss=0.0005, seconds=None):
    step = 0.75
    return {"seconds": seconds or len(notes) * step + 1.0, "hiss": hiss, "seed": R.randrange(1 << 31),
            "plucks": [{"at": round(0.2 + i * step, 3), "midi": m, "amp": round(amp * R.uniform(0.7, 1.2), 4), "decay": round(R.uniform(1.5, 4), 3), "dull": dull,
                        "stiff": R.choice((0.0, 0.0001, 0.0003))} for i, m in enumerate(notes)]}


def build():
    warnings.simplefilter("ignore")
    open_ = [35, 40, 45, 50, 55, 59, 64]
    takes = [take(open_ * 2, 0.15, 1.0), take(open_ * 2, 0.08, 0.6), take([36, 41, 46, 51, 56] * 2, 0.3, 1.6), take([45, 45, 50, 50], 0.9, 0.2), take([76, 76], 0.02, 1.2),
             {"seconds": 0.1, "hiss": 0.2, "seed": 5, "plucks": []}, {"seconds": 2.0, "hiss": 0.0, "seed": 6, "plucks": []}, take(open_ * 3, 0.15, 1.05)]
    prints = [gm.fingerprint(play(t)) for t in takes]
    ref = gm.reference_fingerprint()
    keep = lambda c: {k: c[k] for k in c if k not in ("at", "reference")}
    compared = [{"new": i, "ref": j, "says": keep(gm.compare(prints[i], prints[j] if j is not None else ref))} for i in range(len(prints)) for j in (0, 1, 3, 4, None) if i != j]
    calibrated = [{"new": i, "same": j, "says": keep(gm.calibrate(prints[i], ref, prints[j] if j is not None else None))} for i in range(len(prints)) for j in (0, 4, None) if i != j]
    frames = []
    for k in range(40):
        t = {"seconds": 0.2, "hiss": R.choice((0.0, 0.001, 0.05)), "seed": R.randrange(1 << 31),
             "plucks": [{"at": 0.0, "midi": R.randrange(31, 88), "amp": 0.3, "decay": 2.0, "dull": 1.0, "stiff": 0.0001} for _ in range(R.choice((1, 1, 1, 2)))]}
        frames.append({"take": t, "hz": float(gm.yin(play(t)[None, :gm.N])[0])})
    gates = []
    for sec, hiss, plucks in ((3.0, 0.001, []), (3.0, 0.00001, []), (1.0, 0.002, []), (0.01, 0.1, []), (3.0, 0.003, [0.1, 1.2]), (3.0, 0.0, []), (2.5, 0.03, []), (3.0, 0.02, [1.0])):
        t = {"seconds": sec, "hiss": hiss, "seed": R.randrange(1 << 31), "plucks": [{"at": a, "midi": 45, "amp": 0.4, "decay": 3.0, "dull": 1.0, "stiff": 0.0} for a in plucks]}
        gates.append({"take": t, "says": gm.noise_gate(play(t))})
    return {"takes": [{"take": t, "sum": int(np.sum(play(t) * 32768.0)), "print": p} for t, p in zip(takes, prints)], "ref": ref, "compared": compared, "calibrated": calibrated, "frames": frames,
            "gates": gates, "names": [{"n": n, "name": gm.note_name(n)} for n in range(-3, 128)]}


if __name__ == "__main__":
    path, text = HERE / "match.json", json.dumps(build(), separators=(",", ":")) + "\n"
    if "--check" in sys.argv:
        same = path.is_file() and path.read_text() == text
        print("match:", "same" if same else "the Python answers differently now")
        sys.exit(0 if same else 1)
    path.write_text(text)
    print(f"match: {len(text)} bytes")
