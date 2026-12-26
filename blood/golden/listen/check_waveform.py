"""Runs studio.py's `peaks` and Blood's `listen.waveform` on the same made-up audio and compares every number and the cache.

    blood build --release listen.golden.main -o GOLDEN
    PYTHONPATH=<repo> python check_waveform.py GOLDEN NEW_FOLDER      (needs numpy and ffmpeg; NEW_FOLDER must not exist)
"""

import json
import os
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

import studio

GOLDEN, ROOT = (Path(a).resolve() for a in sys.argv[1:])
checked = wrong = 0


def check(ok, what, *more):
    global checked, wrong
    checked += 1
    if not ok:
        wrong += 1
        print("MISMATCH", what, *[str(m)[:400] for m in more], sep="\n    ")


def sound(name, seconds, seed, rate=44100, channels=2, level=0.5):
    """Noise that swells and stops, with a tone that comes and goes."""
    rng, t = np.random.default_rng(seed), np.arange(int(seconds * rate)) / rate
    swell = np.abs(np.sin(2 * np.pi * 0.37 * t + seed)) ** 3 * (np.sin(2 * np.pi * 0.11 * t) > -0.6)
    x = np.stack([level * swell * (0.4 * rng.standard_normal(len(t)) + 0.5 * np.sin(2 * np.pi * (180 + 40 * c) * t)) for c in range(channels)], 1)
    with wave.open(str(ROOT / name), "wb") as w:
        w.setnchannels(channels), w.setsampwidth(2), w.setframerate(rate)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return ROOT / name


def blood(record, guitar, rate, cache):
    p = subprocess.run([str(GOLDEN), "waveform", str(record), str(guitar), str(rate)], capture_output=True, text=True, env={**os.environ, "XDG_CACHE_HOME": str(cache)})
    return json.loads(p.stdout) if p.returncode == 0 else p.stderr


def main():
    ROOT.mkdir(parents=True)
    song = sound("Made Up: Song.wav", 37.3, 1)
    cases = {"no guitar": (song, ROOT / "none.flac", 20), "a guitar": (song, sound("guitar.wav", 37.3, 2, level=0.2), 20),
             "a longer guitar": (song, sound("longer.wav", 41, 3), 20), "a shorter one": (song, sound("shorter.wav", 9.9, 4), 20),
             "8 a second": (song, ROOT / "guitar.wav", 8), "48 kHz, one channel": (sound("mono.wav", 12.34, 5, 48000, 1), ROOT / "none.flac", 20),
             "silence": (sound("silence.wav", 3, 6, level=0), ROOT / "guitar.wav", 20), "a blink": (sound("blink.wav", 0.03, 7), ROOT / "none.flac", 20)}
    for i, (what, (record, guitar, rate)) in enumerate(cases.items()):
        a, b = ROOT / f"old{i}", ROOT / f"new{i}"
        want = studio.peaks(record, rate, a / "guitarmood/peaks", guitar)
        got = blood(record, guitar, rate, b)
        check(got == want, what, got, want)
        mine, theirs = (sorted((d / "guitarmood/peaks").iterdir()) for d in (b, a))
        check([f.name for f in mine] == [f.name for f in theirs], f"{what}: the cache file's name", mine, theirs)
        check(json.loads(mine[0].read_text()) == want, f"{what}: the cache file")
        # each reads what the other kept: a changed copy comes back as it is
        kept = {**want, "peaks": [7, 8, 9]}
        for f, read in ((theirs[0], lambda: blood(record, guitar, rate, a)), (mine[0], lambda: studio.peaks(record, rate, b / "guitarmood/peaks", guitar))):
            f.write_text(json.dumps(kept))
            check(read() == kept, f"{what}: from the cache")
        theirs[0].write_text("{broken")
        check(blood(record, guitar, rate, a) == want, f"{what}: a broken cache file")
        print(f"{what}: {len(want['peaks'])} heights, {len(want['guitar'])} of the guitar, {want['duration']} s")
    check(isinstance(blood(ROOT / "missing.wav", song, 20, ROOT / "x"), str), "no such song")
    print(f"{checked} checks, {wrong} wrong")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
