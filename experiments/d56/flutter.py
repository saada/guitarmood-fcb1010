"""Throwaway: pitch flutter of a stretched stem. Renders a stem through mpv (offline, nothing plays)
at 100 % and 50 % with Rubber Band (Practice's chain, pitch correction left at mpv's default) and
scaletempo2; pyin on each; within held notes (>= 150 ms of source at one semitone), the frame-to-frame
pitch spread (flutter) and the offset from the nearest equal-tempered note. argv: stem, start s, out dir."""
import subprocess
import sys
from pathlib import Path

import librosa
import numpy as np

stem, start, out = sys.argv[1], float(sys.argv[2]), Path(sys.argv[3])
out.mkdir(parents=True, exist_ok=True)
DUR = 15.0
RUNS = [("rb 100%", 1.0, "rubberband"), ("rb 50%", 0.5, "rubberband"),
        ("rb 50% window=short", 0.5, "rubberband=window=short"),
        ("rb 50% faster", 0.5, "rubberband=engine=faster"), ("scaletempo2 50%", 0.5, "scaletempo2")]


def render(name, speed, af):
    w = out / (name.replace(" ", "_").replace("%", "").replace("=", "-") + ".wav")
    subprocess.run(["mpv", "--no-config", "--no-video", "--no-terminal", f"--start={start}", f"--end={start + DUR}",
                    f"--speed={speed}", f"--af={af}", "--audio-format=s16", "--audio-samplerate=48000",
                    "--ao=pcm", f"--ao-pcm-file={w}", stem], check=True)
    return w


for name, speed, af in RUNS:
    y, sr = librosa.load(render(name, speed, af), sr=22050, mono=True)
    hop = 256
    f0, v, p = librosa.pyin(y, fmin=35, fmax=400, sr=sr, hop_length=hop, frame_length=4096)
    midi = librosa.hz_to_midi(f0)
    ok = v & (p > 0.6) & np.isfinite(midi)
    near = np.round(midi)
    # held notes: runs of frames on one semitone, long enough in source time
    min_frames = int(0.15 / speed * sr / hop)
    flutter, offset, run = [], [], []
    for i in range(len(midi)):
        if ok[i] and run and near[i] == near[run[-1]]:
            run.append(i)
            continue
        if len(run) >= min_frames:
            c = 100 * (midi[run] - near[run])
            core = c[len(c) // 5: -len(c) // 5 or None]  # skip the attack and release
            flutter.append(np.std(np.diff(core)))
            offset.append(np.median(core))
        run = [i] if ok[i] else []
    print(f"{name:22s} held notes {len(offset):3d}  offset from ET {np.median(offset):+5.1f} c  "
          f"flutter (frame-to-frame) {np.median(flutter):4.2f} c  90th pct {np.percentile(flutter, 90):4.2f} c")
