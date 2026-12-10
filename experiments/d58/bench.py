# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy"]
# ///
"""D58 bench: render synthetic Takes at full size and measure what the plan promises.

Each trial makes a synthetic Take (synth_take.py: phones 1080x1920 H.264 + AAC at 60 fps in
MPEG-TS, the BRIO 1920x1080 MJPEG + FLAC at 30 fps) with known Record Print latency and camera
offsets, renders it with render.py's real settings (1080x1920, x264 medium crf 18, AAC 320k), and
writes one row per trial to results.csv: sync errors, the edit, loudness, duration, flashes found
in sync, wall time. Nothing plays; the rig is never touched (RECORDS and the Section point into WORK).

  uv run experiments/d58/bench.py WORK     (WORK: a scratch folder, deleted per trial)
"""

import csv
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent.parent), str(HERE)]
import practice  # noqa: E402
import render  # noqa: E402
import studio  # noqa: E402
import synth_take  # noqa: E402

TRIALS = [  # name, lat, offsets, noise dB, short s
    ("A", 0.123, {"fretboard": -0.37, "picking": 0.21, "wide": -1.05}, -38, 32.0),
    ("B", 0.0, {"fretboard": 0.37, "picking": -0.21, "wide": 0.50}, -38, 32.0),
    ("C", 0.31, {"fretboard": -0.92, "picking": -0.64, "wide": -1.33}, -38, 48.0),
    ("D-noisy-room", 0.123, {"fretboard": -0.37, "picking": 0.21, "wide": -1.05}, -14, 32.0),
]


def flashes(short, cuts):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(short), "-vf", "scale=4:4", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    fr = np.frombuffer(raw, np.uint8).reshape(-1, 4, 4, 3).mean(axis=(1, 2))
    bright = np.flatnonzero(fr.min(axis=1) > 200)
    errs = []
    for c in cuts:
        for k in range(int(np.ceil(c["start"] - 0.5)), int(np.ceil(c["end"] - 0.5))):
            want = round((k + 0.5) * 60)
            near = [int(b - want) for b in bright if -3 <= b - want <= 4]
            errs.append(min(near, key=abs) if near else None)
    return errs


def main(work):
    work = Path(work)
    rows = []
    for name, lat, offsets, noise, short_s in TRIALS:
        home = work / name
        shutil.rmtree(home, ignore_errors=True)
        home.mkdir(parents=True)
        t = synth_take.make(home, short_s=short_s, lat=lat, offsets=offsets, noise_db=noise, size=(1080, 1920))
        studio.RECORDS = Path(t["records"])
        practice.SECTION = Path(t["shorts"]) / "section.json"
        os.environ["XDG_CACHE_HOME"] = str(home / "cache")
        t0 = time.monotonic()
        cpu0 = os.times()
        r = render.render(t["take"], rig_live=lambda: False, poll=0.2)
        cpu1 = os.times()
        wall = time.monotonic() - t0
        probe = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", r["short"]],
                                          capture_output=True, text=True, check=True).stdout)["streams"]
        v = next(s for s in probe if s["codec_type"] == "video")
        a = next(s for s in probe if s["codec_type"] == "audio")
        fl = flashes(r["short"], r["cuts"])
        found = [e for e in fl if e is not None]
        row = {"trial": name, "short_s": short_s, "noise_db": noise,
               "record_offset_err_ms": round((r["timeline"]["record_offset"] - lat) * 1000, 3)}
        for ang, off in offsets.items():
            x = r["angles"][ang]
            row[f"{ang}_err_ms"] = round((x["offset"] + x["video_start"] - off) * 1000, 2)
            row[f"{ang}_conf"] = x["confidence"]
            row[f"{ang}_ref"] = x["ref"]
        row.update({
            "cuts": " ".join(f"{c['start']:g}-{c['end']:g}:{c['angle']}" for c in r["cuts"]),
            "lufs_master": r["audio"]["integrated_lufs"], "tp_master": r["audio"]["true_peak_dbtp"],
            "lufs_mp4": r["loudness"]["integrated_lufs"], "tp_mp4": r["loudness"]["true_peak_dbtp"],
            "mono_drop_db": r["audio"]["mono_sum_drop_db"], "low_end_share": r["audio"]["low_end_share"],
            "guitar_vs_backing_db": r["audio"]["guitar_vs_backing_db"],
            "record_guitar_vs_backing_db": r["audio"]["record_guitar_vs_backing_db"],
            "video": f"{v['codec_name']} {v['width']}x{v['height']} {v['avg_frame_rate']} {v['pix_fmt']}",
            "audio": f"{a['codec_name']} {a['sample_rate']} {a.get('bit_rate', '')}",
            "duration_err_frames": round((float(v["duration"]) - short_s) * 60, 2), "frames": v.get("nb_frames"),
            "flashes_found": f"{len(found)}/{len(fl)}", "flash_err_frames": " ".join(str(e) for e in fl),
            "render_wall_s": round(wall, 1),
            "render_cpu_s": round((cpu1.children_user + cpu1.children_system) - (cpu0.children_user + cpu0.children_system), 1),
            "warnings": " | ".join(r["warnings"]),
        })
        rows.append(row)
        print(json.dumps(row), flush=True)
        shutil.rmtree(home, ignore_errors=True)
    with (HERE / "results.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
