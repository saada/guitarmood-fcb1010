# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa>=0.10", "numpy", "soundfile"]
# ///
"""D77: does qc.py pass a clean Short and catch each planted defect, and what does it cost?

Full size (1080x1920, 60 fps, render's real x264 settings), on D58's synthetic Take
(experiments/d58/synth_take.py) with one change: each Angle's picture is a moving test pattern with
sensor-like noise (testsrc2 + noise), not a solid colour, so a clean camera doesn't read as frozen.
(It drifts about a pixel a frame, `scroll`, like a hand-held camera: the slowest motion the freeze
check must not mistake for a freeze.) Each case plants one defect, renders the Take (render.render, which runs qc.check right after) and
keeps the verdict:

  clean       nothing planted
  freeze      the Fretboard camera repeats one frame for 2.0 s (Short 5.0-7.0 s)
  black       the Picking camera goes black for 0.5 s (Short 9.0-9.5 s)
  drops       the Picking camera's frames 9.5-9.8 s never arrive (timestamps kept)
  desync      the Wide camera's sound is noise only: no sync by sound, placed by its clock
  drift       the Fretboard camera's clock runs 0.2 % fast (64 ms over 32 s)
  clip        the DI clips (x4, cut at full scale)
  early       the Take stops 4 s before the Section's end
  dropout     20 ms of exact zeros in the Rig Print at Short 10 s
and three on the clean Short itself, checked again without rendering:
  quiet       its sound 6 dB down
  hot         its sound 8 dB up (the AAC clips)
  fps30       re-encoded at 30 fps

  uv run experiments/d77/qc_bench.py OUT_DIR [CASE ...] [--qc-only]   -> experiments/d77/qc_bench.csv
(--qc-only checks the renders an earlier run left in OUT_DIR again, after a change to qc.py.)
Nothing is filmed or played. Every process runs at idle priority; check the rig is closed first.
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

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO), str(REPO / "experiments" / "d58")]
import practice  # noqa: E402
import qc  # noqa: E402
import render  # noqa: E402
import studio  # noqa: E402
import synth_take  # noqa: E402

SHORT_S = 32.0
PLAN = {}  # the case being made: {angle: {"freeze"|"black"|"drops": (a, b) Short s, "noise": True, "drift": e}}
TIMES = {}  # the Take's truths synth_take passes on: Short time s -> the Angle's file time


def _video(path, name, kind, seconds, flashes, size, rate, audio_wav):
    """synth_take._video with a camera-like picture and the case's defects."""
    fps = 30 if kind == "v4l2" else 60
    w, h = (size[1], size[0]) if kind == "v4l2" else size
    plan = PLAN.get(name, {})
    file_of = lambda s: flashes[0] - 0.5 + s  # noqa: E731 - flashes[k] = file time of Short time 0.5 + k
    vf = "[0:v]scroll=h=0.001:v=0.0005,noise=alls=4:allf=t"  # the whole picture drifts ~1 px a frame, like a hand-held camera
    if "freeze" in plan:
        a, b = (int(round(file_of(t) * fps)) for t in plan["freeze"])
        vf += f",split[x][y];[x][y]freezeframes=first={a}:last={b}:replace={a}"
    if "black" in plan:
        a, b = (file_of(t) for t in plan["black"])
        vf += f",drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill:enable='between(t,{a:.4f},{b:.4f})'"
    if "drops" in plan:
        a, b = (file_of(t) for t in plan["drops"])
        vf += f",select='not(between(t,{a:.4f},{b:.4f}))'"
    vf += "[v]"
    audio = audio_wav
    af = []
    if plan.get("noise"):
        noise = Path(str(audio_wav) + ".noise.wav")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"anoisesrc=d={seconds:.3f}:a=0.05:r=48000",
                        "-ac", "2", str(noise)], check=True)
        audio, af = noise, []
    if plan.get("drift"):
        e = plan["drift"]
        af = ["-af", f"asetrate={48000 * (1 + e):.3f},aresample=48000"]
    if kind == "v4l2":
        codecs = ["-c:v", "mjpeg", "-q:v", "5", "-pix_fmt", "yuvj420p", "-c:a", "flac"]
    else:
        codecs = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
                  "-f", "mpegts"]
    if plan.get("drift"):
        vf = vf.replace("[0:v]", f"[0:v]setpts=PTS/{1 + plan['drift']:.6f},")
    subprocess.run([*qc.quiet(), "ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i",
                    f"testsrc2=s={w}x{h}:r={fps}:d={seconds:.4f}", "-i", str(audio), "-filter_complex", vf,
                    "-map", "[v]", "-map", "1:a", *af, *(["-fps_mode", "passthrough"] if "drops" in plan else []),
                    *codecs, "-shortest", str(path)], check=True, capture_output=True)
    return path


synth_take._video = _video


def _rewrite_wav(path, change):
    x = render.decode(path, 0, None, 2 if "Rig_Print" in path.name else 1)
    x = change(x)
    tmp = path.with_suffix(".tmp.wav")
    render.write_wav(tmp, x)
    tmp.replace(path)


def make_case(home, case):
    PLAN.clear()
    if case == "freeze":
        PLAN["fretboard"] = {"freeze": (5.0, 7.0)}
    elif case == "black":
        PLAN["picking"] = {"black": (9.0, 9.5)}
    elif case == "drops":
        PLAN["picking"] = {"drops": (9.5, 9.8)}
    elif case == "desync":
        PLAN["wide"] = {"noise": True}
    elif case == "drift":
        PLAN["fretboard"] = {"drift": 0.002}
    truth = synth_take.make(home, short_s=SHORT_S, size=render.SIZE)
    take = Path(truth["take"])
    t0 = truth["first_note"] - truth["cue"] + truth["lat"]  # Take time of Short time 0
    if case == "clip":
        _rewrite_wav(take / "rig-DI-1.wav", lambda x: np.clip(x * 4, -1.0, 1.0))
    elif case == "early":
        n = int((t0 + SHORT_S - 4.0) * render.SR)
        for f in take.glob("rig-*.wav"):
            _rewrite_wav(f, lambda x: x[:n])
    elif case == "dropout":
        a, k = int((t0 + 10.0) * render.SR), int(0.02 * render.SR)

        def cut(x):
            x = x.copy()
            x[a: a + k] = 0
            return x
        _rewrite_wav(take / "rig-Rig_Print-1.wav", cut)
    return truth


def recheck(take, case):
    """quiet / hot / fps30: the clean Short changed in place, then checked again."""
    short = Path(take) / "short.mp4"
    keep = short.with_name("short.clean.mp4")
    if not keep.exists():
        shutil.copy2(short, keep)
    tmp = short.with_name("short.tmp.mp4")
    if case in ("quiet", "hot"):
        gain = "-6dB" if case == "quiet" else "8dB"
        cmd = ["-i", str(keep), "-c:v", "copy", "-af", f"volume={gain}", "-c:a", "aac", "-b:a", "320k"]
    else:
        cmd = ["-i", str(keep), "-r", "30", *render.X264, "-c:a", "copy"]
    subprocess.run([*qc.quiet(), "ffmpeg", "-v", "error", "-y", *cmd, str(tmp)], check=True)
    tmp.replace(short)
    q = qc.check(take, rig_live=lambda: False, poll=0.5)
    shutil.copy2(keep, short)
    qc.check(take, rig_live=lambda: False, poll=0.5)  # the clean Short's own verdict and shots back
    return q


def main(out_dir, cases):
    out_dir = Path(out_dir)
    rows = []
    clean_take = None
    for case in cases:
        if case in ("quiet", "hot", "fps30"):
            if clean_take is None:
                raise SystemExit("run 'clean' first in the same call")
            t = time.monotonic()
            q = recheck(clean_take, case)
            wall = time.monotonic() - t
            render_s = None
        elif QC_ONLY:  # the renders already made: check them again (a changed qc.py)
            home = out_dir / case
            take = next(p.parent for p in (home / "shorts" / "takes").glob("*/*/take.json") if not p.parent.is_symlink())
            os.environ.update(SHORTS_SECTION=str(home / "shorts" / "section.json"), SHORTS_RECORDS=str(home / "records"),
                              XDG_CACHE_HOME=str(home / "cache"), SHORTS_NO_WORKER="1")
            practice.SECTION = home / "shorts" / "section.json"
            studio.RECORDS = home / "records"
            q = qc.check(take, rig_live=lambda: False, poll=0.5)
            wall, render_s = q["cost"]["wall_s"], None
            if case == "clean":
                clean_take = str(take)
        else:
            home = out_dir / case
            shutil.rmtree(home, ignore_errors=True)
            home.mkdir(parents=True)
            os.environ.update(SHORTS_SECTION=str(home / "shorts" / "section.json"), SHORTS_RECORDS=str(home / "records"),
                              XDG_CACHE_HOME=str(home / "cache"), SHORTS_NO_WORKER="1")
            practice.SECTION = home / "shorts" / "section.json"
            studio.RECORDS = home / "records"
            truth = make_case(home, case)
            t = time.monotonic()
            report = render.render(truth["take"], rig_live=lambda: False, poll=0.5)
            render_s = round(time.monotonic() - t, 1)
            q = qc.load(truth["take"])
            wall = q["cost"]["wall_s"]
            if case == "clean":
                clean_take = truth["take"]
            print(case, "render warnings:", report["warnings"], flush=True)
        print(case, "ok" if q["ok"] else "NOT OK", q["problems"], q["warnings"], q.get("cost"), flush=True)
        for c in q["checks"]:
            rows.append({"case": case, "ok": q["ok"], "check": c["id"], "level": c["level"], "value": c["value"],
                         "detail": c["detail"], "qc_wall_s": q.get("cost", {}).get("wall_s", round(wall, 2)),
                         "qc_cpu_s": q.get("cost", {}).get("cpu_s"), "render_wall_s": render_s})
    path = Path(__file__).with_name("qc_bench.csv")
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(path)


QC_ONLY = "--qc-only" in sys.argv  # check the bench's renders again, no new renders

if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--qc-only"]
    out = args[0] if args else "/tmp/d77-bench"
    main(out, args[1:] or ["clean", "quiet", "hot", "fps30", "freeze", "black", "drops", "desync", "drift", "clip",
                               "early", "dropout"])
