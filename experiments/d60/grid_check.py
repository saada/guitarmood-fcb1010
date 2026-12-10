# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa>=0.10", "numpy", "soundfile"]
# ///
"""D60: is studio_analysis's beat grid tight enough to click on? For every saved Section, each
beat between the cue and the end is compared with the nearest onset of the drum stem
(Demucs), and the beats' spacing with the median spacing: first the raw grid from features(),
then grid(), each beat moved onto the nearest strong drum hit and smoothed over 7 beats. Writes results.csv beside it."""

import csv
import json
import sys
from pathlib import Path

import librosa
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import studio  # noqa: E402
import studio_analysis as sa  # noqa: E402

SECTIONS = Path.home() / "Music/fcb-rig/shorts/sections"
rows = []
for f in sorted(SECTIONS.glob("*.json")):
    s = json.loads(f.read_text())
    song = Path(s["record"]).stem
    feat = sa.features(song)
    beats = feat["beats"][(feat["beats"] >= s["cue"]) & (feat["beats"] <= s["end"])]
    downs = feat["downbeats"][(feat["downbeats"] >= s["cue"]) & (feat["downbeats"] <= s["end"])]
    drums, sr = librosa.load(studio.stems_dir(song) / "drums.flac", sr=22050, mono=True,
                             offset=max(0, s["cue"] - 1), duration=s["end"] - s["cue"] + 2)
    on = librosa.onset.onset_detect(y=drums, sr=sr, hop_length=128, units="time", backtrack=False) + max(0, s["cue"] - 1)
    near = np.array([on[np.argmin(np.abs(on - b))] - b for b in beats]) * 1000 if len(on) else np.array([np.nan])
    g = sa.grid(song, s["cue"], s["end"])
    gb = np.array(g["beats"])
    gnear = np.array([on[np.argmin(np.abs(on - b))] - b for b in gb]) * 1000 if len(on) and len(gb) else np.array([np.nan])
    ibi = np.diff(beats)
    row = {"section": s["id"], "song": song, "seconds": round(s["end"] - s["cue"], 1), "beats": len(beats),
           "bars": len(downs), "bpm_median": round(60 / np.median(ibi), 1),
           "ibi_spread_pct": round(100 * np.std(ibi) / np.median(ibi), 1),
           "off_median_ms": round(float(np.median(near)), 1),
           "abs_median_ms": round(float(np.median(np.abs(near))), 1),
           "within_20ms_pct": round(100 * float(np.mean(np.abs(near) <= 20)), 1),
           "within_40ms_pct": round(100 * float(np.mean(np.abs(near) <= 40)), 1),
           "beats_per_bar": round(len(beats) / max(1, len(downs)), 2),
           "snapped_pct": round(100 * g["snapped"], 1),
           "snap_off_median_ms": round(float(np.median(gnear)), 1) if len(gb) else "",
           "snap_abs_median_ms": round(float(np.median(np.abs(gnear))), 1) if len(gb) else "",
           "snap_within_20ms_pct": round(100 * float(np.mean(np.abs(gnear) <= 20)), 1) if len(gb) else "",
           "snap_ibi_spread_pct": round(100 * np.std(np.diff(gb)) / np.median(np.diff(gb)), 1) if len(gb) > 2 else "",
           "snap_beats_per_bar": round(len(gb) / max(1, len(g["downbeats"])), 2),
           "steady": g.get("steady", "")}
    rows.append(row)
    print(row, flush=True)

out = Path(__file__).with_name("results.csv")
with out.open("w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
print("wrote", out)
