# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa>=0.10", "numpy", "soundfile"]
# ///
"""D60 end to end: does the click land on the drums once mpv has stretched and looped them?
mpv plays a Section's drum stem (left) with Practice's click track (right) exactly as Practice
mixes it (--audio-files + --lavfi-complex, then scaletempo2, A-B loop), at SPEED, rendered to a
file (--ao=pcm, nothing plays aloud). It plays the Section twice (one loop back), so the wrap is
in it too. Each click found in the output is compared with the nearest drum onset in the output.
Appends to click_results.csv beside it. The render is capped at 300 MB (RLIMIT_FSIZE) and 300 s:
a loop that never ends can't fill a disk (the first version of this script did, with --length).

  D60_TMP=dir uv run experiments/d60/click_through_mpv.py SECTION_ID SPEED"""

import csv
import json
import os
import resource
import subprocess
import sys
import tempfile
from pathlib import Path

import librosa
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import practice  # noqa: E402
import studio  # noqa: E402
import studio_analysis as sa  # noqa: E402

CAP = 300 << 20

if len(sys.argv) != 3:  # the first version took a length in seconds as a third argument (the runaway)
    sys.exit("usage: [D60_TMP=dir] uv run experiments/d60/click_through_mpv.py SECTION_ID SPEED  (no length: it plays the Section twice)")
sid, speed = sys.argv[1], float(sys.argv[2])
s = json.loads((Path.home() / f"Music/fcb-rig/shorts/sections/{sid}.json").read_text())
song = Path(s["record"]).stem
g = sa.grid(song, s["cue"], s["end"])
tmp = Path(tempfile.mkdtemp(dir=os.environ.get("D60_TMP")))
drums = studio.stems_dir(song) / "drums.flac"
click = practice.click_track(g, s["cue"], s["end"], tmp / "click.flac", "on", sr=practice.sample_rate(drums), shift=g["stem_lag"])
out = tmp / "out.wav"
try:
    subprocess.run(["mpv", "--no-config", "--no-video", "--no-terminal", "--ao=pcm", f"--ao-pcm-file={out}",
                    "--ao-pcm-waveheader=yes", f"--start={s['cue']}", f"--ab-loop-a={s['cue']}", f"--ab-loop-b={s['end']}",
                    "--ab-loop-count=1", f"--end={s['end']}", f"--speed={speed}", *os.environ.get("D60_MPV", "").split(), f"--audio-files={click}",
                    "--lavfi-complex=[aid1]pan=mono|c0=0.5*c0+0.5*c1[d];[aid2]anull[c];[d][c]join=inputs=2:channel_layout=stereo[ao]",
                    f"--af={practice.STRETCH}", "--untimed", str(drums)], check=True, timeout=300,
                   preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_FSIZE, (CAP, CAP)))
    y, sr = librosa.load(out, sr=None, mono=False)
finally:
    out.unlink(missing_ok=True)
    click.unlink(missing_ok=True)
    tmp.rmdir()
d, c = y[0], y[1]
on_d = librosa.onset.onset_detect(y=d, sr=sr, hop_length=128, units="time")
env_c = np.abs(c)
# a click: the first sample over half the click's peak after 100 ms of quiet
above = np.flatnonzero(env_c > 0.5 * env_c.max())
clicks = above[np.insert(np.diff(above) > sr * 0.1, 0, True)] / sr
off = np.array([on_d[np.argmin(np.abs(on_d - t))] - t for t in clicks]) * 1000
ibi = np.diff(clicks)
half = len(clicks) // 2
pass_off = [round(float(np.median(off[:half])), 1), round(float(np.median(off[half:])), 1)]
row = {"section": sid, "speed": speed, "seconds_out": round(len(d) / sr, 1), "clicks": len(clicks),
       "beats_in_grid": len(g["beats"]), "steady": g["steady"],
       "off_median_ms": round(float(np.median(off)), 1),
       "pass1_off_ms": pass_off[0], "pass2_off_ms": pass_off[1],
       "abs_median_ms": round(float(np.median(np.abs(off))), 1),
       "within_20ms_pct": round(100 * float(np.mean(np.abs(off) <= 20)), 1),
       "click_ibi_ms": round(1000 * float(np.median(ibi[ibi < 1.5 * np.median(ibi)])), 1),
       "expected_ibi_ms": round(1000 * float(np.median(np.diff(g["beats"]))) / speed, 1)}
print(row)
res = Path(__file__).with_name("click_results.csv")
new = not res.exists()
with res.open("a", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(row))
    if new:
        w.writeheader()
    w.writerow(row)
