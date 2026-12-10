# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy"]
# ///
"""D54: does Practice's mpv chain keep the pitch when it slows the Record down, and does its A-B
loop repeat the Section? Renders offline (ao=pcm, nothing plays) a 440 Hz tone, cue 1 s, end 3 s,
one extra pass, at each speed, through the filter chain practice.Mpv uses; prints duration and
the strongest frequency."""

import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np

tmp = Path(tempfile.mkdtemp())
tone = tmp / "tone.wav"
subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=6",
                "-ar", "48000", "-ac", "2", str(tone)], check=True)
print("speed,chain,seconds,expected_s,peak_hz")
for chain in ("rubberband,lavfi=[volume=0dB]", "scaletempo2"):
    for speed in (0.5, 0.75, 1.0):
        out = tmp / "out.wav"
        subprocess.run(["mpv", "--no-config", "--no-video", "--no-terminal", "--audio-format=s16", "--ao=pcm",
                        f"--ao-pcm-file={out}", "--start=1", "--ab-loop-a=1", "--ab-loop-b=3", "--ab-loop-count=1",
                        f"--speed={speed}", f"--af={chain}", str(tone)], check=True, timeout=120)
        w = wave.open(str(out))
        sr, n = w.getframerate(), w.getnframes()
        x = np.frombuffer(w.readframes(n), dtype=np.int16)[::2].astype(float)
        seg = x[sr:2 * sr]
        peak = np.fft.rfftfreq(len(seg), 1 / sr)[np.argmax(np.abs(np.fft.rfft(seg)))]
        # 1->3 s, back to 1 once, then 3->6 s: 7 s of the file
        print(f"{speed},{chain.split(',')[0]},{n / sr:.2f},{7 / speed:.2f},{peak:.1f}")
