"""Throwaway: does Practice's slowdown detune? Render 20 s of a file through mpv offline
(--ao=pcm, nothing plays) at several speeds and filter settings; estimate the tuning (cents off
A440) of the whole render and of each 5 s of source, against a plain ffmpeg decode.
argv: file, start s, out dir."""
import subprocess
import sys
from pathlib import Path

import librosa
import numpy as np

f, start, out = sys.argv[1], float(sys.argv[2]), Path(sys.argv[3])
out.mkdir(parents=True, exist_ok=True)
DUR = 20.0
VARIANTS = [
    ("decode", None, None),
    ("rb 100%", 1.0, "rubberband"),
    ("rb 75%", 0.75, "rubberband"),
    ("rb 50%", 0.5, "rubberband"),
    ("rb 50% faster", 0.5, "rubberband=engine=faster"),
    ("rb 50% pitch=quality", 0.5, "rubberband=pitch=quality"),
    ("rb 50% smoothing+long", 0.5, "rubberband=smoothing=on:window=long"),
    ("scaletempo2 50%", 0.5, "scaletempo2"),
]


def render(name, speed, af):
    w = out / (name.replace(" ", "_").replace("%", "").replace("=", "-").replace("+", "_") + ".wav")
    if af is None:
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", str(start), "-t", str(DUR), "-i", f,
                        "-ar", "48000", str(w)], check=True)
    else:
        subprocess.run(["mpv", "--no-config", "--no-video", "--no-terminal", f"--start={start}", f"--end={start + DUR}",
                        f"--speed={speed}", f"--af={af}", "--audio-pitch-correction=no", "--audio-format=s16",
                        "--audio-samplerate=48000", "--ao=pcm", f"--ao-pcm-file={w}", f], check=True)
    return w


def cents(y, sr):
    return 100 * librosa.estimate_tuning(y=y, sr=sr, resolution=0.01, bins_per_octave=12)


for name, speed, af in VARIANTS:
    w = render(name, speed, af)
    y, sr = librosa.load(w, sr=None, mono=True)
    seg = int(5 * sr / (speed or 1.0))  # 5 s of source, however long it takes to play
    parts = [cents(y[i:i + seg], sr) for i in range(0, len(y) - seg + 1, seg)]
    print(f"{name:24s} {len(y) / sr:6.2f} s  whole {cents(y, sr):+6.1f} c   per 5 s of source: "
          + " ".join(f"{p:+5.1f}" for p in parts))
