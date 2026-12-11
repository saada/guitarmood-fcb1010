# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy"]
# ///
"""D77: where "the same frame again" ends and a still camera begins, for qc.FREEZE_DIFF.

A still scene filmed by a camera is never the same frame twice: the sensor's noise changes every
frame. A frozen stream (a stalled phone, a held edge frame) repeats the frame exactly, and x264
encodes a repeat as skipped blocks. This makes 1080x1920 60 fps clips of a still test pattern with
temporal noise of several strengths (ffmpeg's noise filter, allf=t), each with 1 s frozen in the
middle (freezeframes), encodes them as a phone would (x264, crf 23) and again as render does
(libx264 medium crf 18), then reads qc.scan_video's per-frame difference on the frozen and the
live frames.

  uv run experiments/d77/freeze_calib.py OUT_DIR     -> experiments/d77/freeze_calib.csv
Nothing is filmed or played; it runs at idle priority.
"""

import csv
import subprocess
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
import qc  # noqa: E402

NOISE = [0, 1, 2, 4, 8]   # noise filter strength (0-100, luma +- that much); 0 = a still synthetic picture
MOTION = ["still", "moving"]
SECONDS, F1, F2 = 4.0, 120, 180  # frozen frames 120-180 (1 s at 60 fps)


def clip(out, noise, motion):
    frames = int(SECONDS * 60)
    vf = "[0:v]" + ("" if motion == "moving" else f"loop=loop=-1:size=1,trim=end_frame={frames},setpts=N/60/TB,")
    vf += f"noise=alls={noise}:allf=t," if noise else ""
    vf += f"split[a][b];[a][b]freezeframes=first={F1}:last={F2}:replace={F1}[v]"
    phone = out.with_suffix(".phone.mp4")
    subprocess.run([*qc.quiet(), "ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s=1080x1920:r=60:d={SECONDS}",
                    "-filter_complex", vf, "-map", "[v]", "-frames:v", str(frames), "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "23", "-pix_fmt", "yuv420p", str(phone)], check=True)
    subprocess.run([*qc.quiet(), "ffmpeg", "-v", "error", "-y", "-i", str(phone), "-c:v", "libx264", "-preset", "medium",
                    "-crf", "18", "-pix_fmt", "yuv420p", str(out)], check=True)
    phone.unlink()
    return out


def main(out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for motion in MOTION:
        for n in NOISE:
            f = clip(out_dir / f"{motion}-n{n}.mp4", n, motion)
            s = qc.scan_video(f, [])
            d = s["diff"]
            frozen = d[F1 + 1: F2 + 1]
            live = np.concatenate([d[1:F1 - 1], d[F2 + 3:]])
            row = {"motion": motion, "noise": n, "frozen_max": round(float(frozen.max()), 4),
                   "frozen_p50": round(float(np.median(frozen)), 4),
                   "live_min": round(float(live.min()), 4), "live_p05": round(float(np.percentile(live, 5)), 4),
                   "live_p50": round(float(np.median(live)), 4),
                   "frozen_flagged": int(np.count_nonzero(frozen < qc.FREEZE_DIFF)), "frozen_frames": len(frozen),
                   "live_flagged": int(np.count_nonzero(live < qc.FREEZE_DIFF)), "live_frames": len(live)}
            rows.append(row)
            print(row, flush=True)
            f.unlink()
    path = Path(__file__).with_name("freeze_calib.csv")
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(path)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/d77-freeze")
