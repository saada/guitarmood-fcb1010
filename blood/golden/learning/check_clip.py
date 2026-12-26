"""The listen check's clip from notes_bridge.ab_clip and from Blood's (learning.bench clip), over made-up notes and a
made-up stem. The tolerance is zero: every byte of the WAV must be the same.

    PYTHONPATH=.:guitarmood/src python blood/golden/learning/check_clip.py BENCH_PROGRAM SCRATCH_FOLDER
"""
import json
import random
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

BENCH, DIR = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
tempfile.tempdir = str(DIR)
from guitarmood import notes_bridge as nb  # noqa: E402

SR = 48000
bad = 0


def stem(name, seconds, rate, channels, level):
    """A made-up guitar: a wobbling tone with noise on it."""
    t = np.arange(int(seconds * rate)) / rate
    y = level * np.sin(2 * np.pi * (110 + 40 * np.sin(t)) * t) + level * .2 * np.random.default_rng(3).normal(size=len(t))
    raw = np.repeat(np.clip(y, -1, 1)[:, None], channels, 1) * np.linspace(1, .6, channels)
    path = DIR / name
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(rate), "-ac", str(channels), "-i", "-", str(path)], input=raw.astype("<f4").tobytes(), check=True)
    return path


def notes(r, a, b, n):
    out = []
    for k in range(n):
        s, f = r.randrange(0, 8), r.randrange(0, 22)
        out.append({"id": f"n{k}", "t": round(r.uniform(a - .3, b + .3), 4), "d": round(r.uniform(.02, 2.6), 4), "midi": r.randrange(33, 84), "amp": .5, "string": s, "fret": f, "tech": "", "techs": [],
                    "edited": False, "added": False})
    return [x for x in out if not a - .001 <= x["t"] < a]  # the hair before the bar is its own case below


def both(name, tab, a, b, path, lag):
    global bad
    try:
        old = nb.ab_clip([x for x in tab if x["string"]], a, b, path, lag).read_bytes()
    except Exception as e:  # noqa: BLE001 - what the panel would say
        old = f"listen: {e}"
    (DIR / "notes.json").write_text(json.dumps(tab))
    out = DIR / "new.wav"
    out.unlink(missing_ok=True)
    r = subprocess.run([str(BENCH), "clip", str(DIR / "notes.json"), repr(a), repr(b), str(path), repr(lag), str(out)], capture_output=True, text=True, timeout=30)
    new = out.read_bytes() if out.is_file() else r.stderr.strip()
    if isinstance(old, bytes) and isinstance(new, bytes):
        x, y = (np.frombuffer(v[44:], "<i2").astype(int) for v in (old, new))
        same = old == new
        print("ok  " if same else "BAD ", name, len(x), "samples", "" if same else f"{len(y)} here, {np.count_nonzero(x[:len(y)] != y[:len(x)])} differ, by up to {np.abs(x[:len(y)] - y[:len(x)]).max()}")
        bad += not same
    return old, new


def main():
    global bad
    r = random.Random(8)
    flac, stereo, quiet = stem("guitar.flac", 12, 48000, 1, .3), stem("stereo.flac", 12, 44100, 2, .9), stem("quiet.wav", 12, 48000, 2, 0)
    for k in range(12):
        a = round(r.uniform(0, 8), 4)
        b = a + r.choice((.4, 1.9, 2.123456789))
        both(f"bar {k}", notes(r, a, b, r.choice((0, 1, 6, 20))), a, b, (flac, stereo)[k % 2], r.choice((0.0, .0213, -.5)))
    both("a silent stem", notes(r, 1, 3, 5), 1.0, 3.0, quiet, 0.0)
    both("past the stem's end", notes(r, 11, 13, 5), 11.0, 13.0, flac, 0.0)
    old, new = both("nothing left of the stem", notes(r, 20, 22, 5), 20.0, 22.0, flac, 0.0)
    good = isinstance(old, str) and len(new) == 44 + 2 * (2 * SR + SR // 2)
    bad += not good
    print("ok  " if good else "BAD ", "a bar after the stem's end, different on purpose: the tab alone here, the old one says", repr(old)[:90])
    old, new = both("no stem", [], 1.0, 2.0, DIR / "none.flac", 0.0)
    good = isinstance(old, str) and new == "couldn't read the record's guitar: none.flac"
    bad += not good
    print("ok  " if good else "BAD ", "no stem: both say so |", new)
    hair = [{"id": "h", "t": .9995, "d": .5, "midi": 60, "amp": .5, "string": 2, "fret": 1, "tech": "", "techs": [], "edited": False, "added": False}]
    old, new = both("a hair early", hair, 1.0, 2.0, flac, 0.0)
    good = isinstance(old, str) and isinstance(new, bytes)
    bad += not good
    print("ok  " if good else "BAD ", "a note a hair before the bar, different on purpose: the old one says", repr(old)[:90])
    print(f"{bad} wrong")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
