# /// script
# requires-python = ">=3.10"
# ///
"""Quality per bit: the Short's x264 encode against VAAPI H.264 / HEVC on the iGPU, at the same bitrate.

For each source (a lossless 1080x1920 60 fps reference, made here once):
  camera   a real 720p60 recording of the owner playing (from ~/Videos; not committed), cropped to 9:16
           and scaled to 1080x1920 the way render.picture frames a landscape camera
  pattern  D77's camera-like synthetic picture: testsrc2 drifting about a pixel a frame + sensor noise
each encoder encodes the reference; VMAF (libvmaf, vmaf_v0.6.1, every 2nd frame) and SSIM (all frames)
are measured against it, with the wall time of the encode. x264 medium crf 18 runs first; its bitrate
is the "same bitrate" every VAAPI VBR encode is given (maxrate 1.5x); the ICQ rows are VAAPI's
quality-targeted mode (global_quality), whose bitrate follows the picture like x264's crf.

  uv run experiments/d101/encode_quality.py WORK [SECONDS]   -> encode_quality.csv beside this file
Every process runs at idle priority (chrt -i 0, nice 19).
"""

import csv
import json
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
QUIET = ["chrt", "-i", "0", "nice", "-n", "19"]
CAMERA = Path.home() / "Videos" / "2026-11-29 18-28-22.mp4"
DEV = "/dev/dri/renderD128"


def ff(*args, timeout=3600):
    subprocess.run([*QUIET, "ffmpeg", "-hide_banner", "-v", "error", "-nostdin", "-y", *map(str, args)], check=True, timeout=timeout)


def reference(work, name, seconds):
    out = work / f"{name}.ref.mkv"
    if out.exists():
        return out
    if name == "camera":
        ff("-ss", "8", "-t", seconds, "-i", CAMERA, "-an",
           "-vf", "crop=ih*9/16:ih,scale=1080:1920:flags=lanczos,format=yuv420p", "-c:v", "ffv1", out)
    else:
        ff("-f", "lavfi", "-i", f"testsrc2=s=1080x1920:r=60:d={seconds}",
           "-vf", "scroll=h=0.001:v=0.0005,noise=alls=4:allf=t,format=yuv420p", "-c:v", "ffv1", out)
    return out


def encoders(bitrate):
    b = f"{bitrate / 1e6:.2f}M"
    mx = f"{1.5 * bitrate / 1e6:.2f}M"
    hw = ["-vaapi_device", DEV]
    up = ["-vf", "format=nv12,hwupload"]
    return [
        ("x264 medium crf18", [], ["-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p"]),
        ("h264_vaapi vbr same", hw, [*up, "-c:v", "h264_vaapi", "-rc_mode", "VBR", "-b:v", b, "-maxrate", mx]),
        ("h264_vaapi vbr 1.5x", hw, [*up, "-c:v", "h264_vaapi", "-rc_mode", "VBR", "-b:v", mx,
                                      "-maxrate", f"{2.25 * bitrate / 1e6:.2f}M"]),
        ("h264_vaapi icq 20", hw, [*up, "-c:v", "h264_vaapi", "-rc_mode", "ICQ", "-global_quality", "20"]),
        ("h264_vaapi qvbr 20 cap 24M", hw, [*up, "-c:v", "h264_vaapi", "-rc_mode", "QVBR", "-global_quality", "20",
                                           "-b:v", "24M", "-maxrate", "24M"]),
        ("hevc_vaapi vbr same", hw, [*up, "-c:v", "hevc_vaapi", "-rc_mode", "VBR", "-b:v", b, "-maxrate", mx]),
        ("x264 medium same-bitrate", [], ["-c:v", "libx264", "-preset", "medium", "-b:v", b, "-maxrate", mx,
                                          "-bufsize", f"{3 * bitrate / 1e6:.2f}M", "-pix_fmt", "yuv420p"]),
        ("x264 veryfast crf18", [], ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p"]),
    ]


def bitrate_of(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=bit_rate,duration", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return float(json.loads(out)["format"]["bit_rate"])


def metrics(ref, enc, work):
    log = work / "vmaf.json"
    r = subprocess.run([*QUIET, "ffmpeg", "-hide_banner", "-nostdin", "-i", str(enc), "-i", str(ref), "-lavfi",
                        "[0:v]setpts=PTS-STARTPTS[a];[1:v]setpts=PTS-STARTPTS[b];[a][b]ssim;"
                        "[0:v]setpts=PTS-STARTPTS[c];[1:v]setpts=PTS-STARTPTS[d];"
                        f"[c][d]libvmaf=n_subsample=2:n_threads=4:log_fmt=json:log_path={log}",
                        "-f", "null", "-"], capture_output=True, text=True)
    ssim = re.findall(r"SSIM .*All:([\d.]+)", r.stderr)
    try:
        v = json.loads(log.read_text())["pooled_metrics"]["vmaf"]
        vmaf, vmin = v["mean"], v["min"]
    except (OSError, ValueError, KeyError):
        vmaf = vmin = None
    return (float(ssim[-1]) if ssim else None), vmaf, vmin


def main(work, seconds=20):
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    rows = []
    for name in ("camera", "pattern"):
        if name == "camera" and not CAMERA.is_file():
            continue
        ref = reference(work, name, seconds)
        bitrate = None
        for label, pre, args in encoders(1.0):
            if bitrate is not None:
                args = dict((l, a) for l, _, a in encoders(bitrate))[label]
            out = work / f"{name}.{re.sub(r'[^a-z0-9]+', '-', label)}.mp4"
            t = time.monotonic()
            try:
                ff(*pre, "-i", ref, *args, "-an", out)
            except subprocess.CalledProcessError as e:
                rows.append({"source": name, "encoder": label, "error": str(e)})
                continue
            wall = time.monotonic() - t
            br = bitrate_of(out)
            if bitrate is None:
                bitrate = br
            ssim, vmaf, vmin = metrics(ref, out, work)
            row = {"source": name, "encoder": label, "seconds": seconds, "wall_s": round(wall, 2),
                   "realtime_factor": round(wall / seconds, 3), "mbps": round(br / 1e6, 2),
                   "ssim": round(ssim, 5) if ssim else None, "vmaf_mean": round(vmaf, 2) if vmaf else None,
                   "vmaf_min": round(vmin, 2) if vmin else None, "error": ""}
            print(row, flush=True)
            rows.append(row)
    keys = ["source", "encoder", "seconds", "wall_s", "realtime_factor", "mbps", "ssim", "vmaf_mean", "vmaf_min", "error"]
    with (HERE / "encode_quality.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, keys)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in keys})


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 20)
