# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy"]
# ///
"""D116: is a metronome hit still one clean hit after mpv slows it down? Eight beats at 120 bpm rendered through
mpv's own stretch to a file (--ao=pcm: nothing plays aloud), with each filter, speed and sound. Per hit: how many
separate strikes (a second peak over 35 % of the first, 3-60 ms later), and how long until it's 20 dB down,
against the dry hit. Two beds: the click alone, and under a loud mix (the stretch picks its splices by the mix).

  uv run experiments/d116/stretch.py [TMP]    -> stretch.csv beside it"""

import csv
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
import metronome as m  # noqa: E402

SR = 48000


def save(p, y, ch=1):
    with wave.open(str(p), "wb") as w:
        w.setnchannels(ch), w.setsampwidth(2), w.setframerate(SR)
        w.writeframes(y.astype(np.int16).tobytes())


def read(p):
    raw = Path(p).read_bytes()
    i = raw.index(b"data") + 8
    return np.frombuffer(raw[i:i + (len(raw) - i) // 4 * 4], np.float32)


def shape(y, at):
    """(strikes, ms to -20 dB) of the hit near `at` s."""
    i = int(at * SR)
    seg = np.abs(y[max(0, i - int(.05 * SR)):i + int(.2 * SR)])
    k = int(.001 * SR)
    env = np.sqrt(np.convolve(seg**2, np.ones(k) / k, "same"))
    p = int(np.argmax(env > .5 * env.max()))
    top = env[p:p + int(.003 * SR)].max()
    strikes, low = 1, False
    for v in env[p + int(.003 * SR):p + int(.06 * SR)]:  # a dip, then up again: struck twice
        if v < .2 * top:
            low = True
        elif low and v > .35 * top:
            strikes, low = strikes + 1, False
    over = np.flatnonzero(env[p:] > .1 * top)
    return strikes, 1000 * over[-1] / SR


def main(tmp):
    rows = []
    beats = [.5 + .5 * k for k in range(9)]
    noise = np.random.default_rng(1).standard_normal((int(6 * SR)))
    for sound in m.SOUNDS:
        c = tmp / "c.wav"
        save(c, m.render(beats, beats[::4], 5, SR, sound))
        d = np.frombuffer(c.read_bytes()[44:], np.int16) / 32767
        dry = [shape(d, b) for b in beats[:8]]
        for af in ("scaletempo2", "rubberband", "rubberband=transients=crisp:window=short"):
            for speed in (.5, .7, .85, 1.0):
                for bed in ("alone", "in a mix"):
                    b = tmp / "bed.wav"
                    save(b, noise * (3000 if bed != "alone" else 0))
                    out = tmp / "o.wav"
                    # left: the bed; right: the click, stretched as one stereo signal
                    subprocess.run(["mpv", "--no-config", "--no-video", "--no-terminal", "--ao=pcm", f"--ao-pcm-file={out}",
                                    "--audio-format=float", f"--speed={speed}", f"--audio-files={c}",
                                    "--lavfi-complex=[aid1][aid2]join=inputs=2:channel_layout=stereo[ao]", f"--af={af}", "--untimed",
                                    str(b)], check=True, timeout=60)
                    y = read(out)[1::2]
                    got = [shape(y, x / speed) for x in beats[:8]]
                    rows.append({"sound": sound, "filter": af, "speed": speed, "bed": bed,
                                 "strikes_max": max(g[0] for g in got), "hits_doubled": sum(g[0] > 1 for g in got),
                                 "ms_to_-20dB": round(float(np.median([g[1] for g in got])), 1),
                                 "dry_ms_to_-20dB": round(float(np.median([g[1] for g in dry])), 1)})
    with open(HERE / "stretch.csv", "w", newline="") as f:
        w = csv.DictWriter(f, rows[0])
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(*r.values(), sep="\t")


with tempfile.TemporaryDirectory(dir=sys.argv[1] if len(sys.argv) > 1 else None) as t:
    main(Path(t))
