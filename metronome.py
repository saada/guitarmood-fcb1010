# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy"]
# ///
"""The metronome's sounds (experiments D116), synthesised here: no samples, nothing downloaded.

Each is a struck object as physics has it: a few inharmonic modes that die at their own rates (the high ones
first), under a millisecond or two of contact noise. Beat 1 is the same object struck higher and harder, so the
bar is heard without a second instrument. They sit at 1-4 kHz, over a heavy guitar's body and under its fizz, and
all four are levelled to the same A-weighted energy, so changing the sound never changes the volume.

  uv run metronome.py demo OUT.wav [BPM]    two bars of each, one after another
"""

import sys
import wave

SOUNDS = ("wood", "stick", "bell", "click")
WORDS = {"wood": "WOOD BLOCK", "stick": "SIDE STICK", "bell": "COWBELL", "click": "STUDIO CLICK"}
DEFAULT = "wood"
PEAK = 0.35              # the loudest sound's peak at LEVEL 3 (practice's old click: -9 dBFS)
LEVELS = {1: -12.0, 2: -6.0, 3: 0.0, 4: 3.0, 5: 6.0}  # dB
LEVEL_START = 3

# (Hz, gain, decay s) per mode; noise: (gain, decay s, low Hz, high Hz); up: beat 1's pitch over the others'
_RECIPES = {
    "wood": {"modes": ((1040, 1.0, 0.024), (1622, 0.45, 0.013), (2704, 0.32, 0.008), (4210, 0.16, 0.004)),
             "noise": (0.55, 0.0016, 1500, 8000), "up": 1.335, "len": 0.16},
    "stick": {"modes": ((412, 0.45, 0.018), (1720, 1.0, 0.013), (2390, 0.55, 0.010), (3560, 0.35, 0.006)),
              "noise": (0.9, 0.0030, 2000, 11000), "up": 1.19, "len": 0.13},
    "bell": {"modes": ((587, 0.75, 0.070), (845, 1.0, 0.055), (1530, 0.35, 0.030), (2585, 0.30, 0.020), (3820, 0.18, 0.012)),
             "noise": (0.35, 0.0012, 2500, 9000), "up": 1.26, "len": 0.32},
    "click": {"modes": ((2100, 1.0, 0.0075), (4200, 0.35, 0.0035)),
              "noise": (0.35, 0.0008, 3000, 14000), "up": 1.5, "len": 0.06},
}


def _raw(sound, accent, sr, tighten=1.0):
    import numpy as np
    r = _RECIPES[sound]
    n = int(r["len"] * sr)
    t = np.arange(n) / sr
    up = r["up"] if accent else 1.0
    y = np.zeros(n)
    for f, a, d in r["modes"]:
        if f * up < 0.45 * sr:
            bend = 1 + 0.012 * np.exp(-t / 0.004)  # a hard strike starts a hair sharp
            y += a * np.sin(2 * np.pi * f * up * np.cumsum(bend) / sr) * np.exp(-t / (d * tighten))
    g, d, lo, hi = r["noise"]
    spec = np.fft.rfft(np.random.default_rng(116).standard_normal(n))
    fr = np.fft.rfftfreq(n, 1 / sr)
    spec *= (fr > lo) & (fr < min(hi, 0.45 * sr))
    hiss = np.fft.irfft(spec, n)
    y += g * hiss / (np.abs(hiss).max() or 1) * np.exp(-t / d)
    y *= np.minimum(1, t / 0.0002)                                # no step at its start
    y *= np.minimum(1, np.maximum(0, (r["len"] - t) / 0.01))      # nor at its end
    return y


def _loud(y, sr):
    """A-weighted energy, dB."""
    import numpy as np
    f2 = np.fft.rfftfreq(len(y), 1 / sr) ** 2
    a = 12194**2 * f2**2 / ((f2 + 20.6**2) * np.sqrt((f2 + 107.7**2) * (f2 + 737.9**2)) * (f2 + 12194**2) + 1e-9)
    return 10 * np.log10(np.sum(np.abs(np.fft.rfft(y) * a) ** 2) / sr + 1e-20)


def hit(sound=DEFAULT, accent=False, sr=48000):
    """One beat (float64 mono). Every sound's plain beat has the same A-weighted energy; beat 1 is 3 dB over it."""
    import numpy as np
    sound = sound if sound in _RECIPES else DEFAULT
    plain = {s: _raw(s, False, sr) for s in SOUNDS}
    # the level at which the peakiest sound, its beat 1, just meets PEAK: every other one sits under it
    want = min(20 * np.log10(PEAK / np.abs(_raw(s, True, sr)).max()) + _loud(_raw(s, True, sr), sr) - 3 for s in SOUNDS)
    y = _raw(sound, True, sr) if accent else plain[sound]
    return y * 10 ** ((want + (3 if accent else 0) - _loud(y, sr)) / 20)


def render(beats, accents, end, sr=48000, sound=DEFAULT, shift=0.0):
    """A hit on every beat (s), on a timeline from 0 to end + 1 s -> int16 mono. accents: the beats that are
    beat 1 (to the ms). shift: the file's lag behind the beats' clock."""
    import numpy as np
    n = int((end + 1.0) * sr)
    y = np.zeros(n, dtype=np.float32)
    kinds = {a: hit(sound, a, sr).astype(np.float32) for a in (False, True)}
    ones = {round(a, 3) for a in accents}
    for b in beats:
        x = kinds[round(b, 3) in ones]
        i = int(round((b + shift) * sr))
        if 0 <= i < n:
            m = min(len(x), n - i)
            y[i:i + m] += x[:m]
    return (np.clip(y, -1, 1) * 32767).astype(np.int16)


def bpm_at(beats, t, speed=1.0):
    """The tempo heard around t: the median gap of the beats near it, at the record's speed -> BPM or 0."""
    import bisect
    i = bisect.bisect_right(beats, t)
    near = beats[max(0, i - 3):i + 5]
    gaps = sorted(b - a for a, b in zip(near, near[1:]) if b > a)
    return 60.0 / gaps[len(gaps) // 2] * speed if gaps else 0.0


def demo(path, bpm=110.0, sr=48000):
    import numpy as np
    out, p = [], 60.0 / float(bpm)
    for s in SOUNDS:
        beats = [k * p for k in range(8)]
        out.append(render(beats, beats[::4], 8 * p - 1.0 + p, sr, s))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(np.concatenate(out).tobytes())
    return path


if __name__ == "__main__":
    if sys.argv[1:2] == ["demo"] and len(sys.argv) > 2:
        print(demo(sys.argv[2], *(sys.argv[3:4])))
    else:
        sys.exit(__doc__)
