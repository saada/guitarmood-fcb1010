# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa>=0.10", "numpy", "soundfile"]
# ///
"""The hook-first Short, its tab and the GPU encode, on D77's full-size synthetic Take (nothing filmed).

D77's clean case (experiments/d77/qc_bench.py: D58's synthetic Take with camera-like moving pictures,
1080x1920, 32 s Section at 120 bpm: chords, 16ths, picked 8ths, chords) gets a made-up NOTES
transcription of the very notes its synthetic guitar plays (so the tab is right by construction),
then each case renders it (render.render, QC right after in the same job) and keeps the numbers:

  before      D58/D77's render: the straight cut, no tab, x264 medium crf 18 (the old default)
  after       the new default: hook-first, the tab (auto), VAAPI H.264
  hook-x264   hook-first + tab on x264 (what the GPU saves on the same Short)
  straight-gpu  the straight cut on VAAPI (what the GPU saves alone)
  cuts        `render.py cuts`: the three test cuts in one job (straight, hook, tab)
  countin     the straight cut of a Section whose first bar is a stick count and no guitar (planted)
  silent      the straight cut of a Section that starts with 1.5 s of silence and no guitar (planted)
countin-fixed and silent-fixed are those two rendered with the fix QC offers (RENDER HOOK-FIRST).
A case named NAME#2 runs NAME again (before/after pairs, interleaved, against other load on the laptop).

  uv run experiments/d101/bench.py WORK [CASE ...]   -> bench.csv, checks.csv, frames/ beside this file
Every process runs at idle priority; nothing touches the rig, ~/Music or ~/.config.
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
REPO = HERE.parents[1]
sys.path[:0] = [str(REPO), str(REPO / "experiments" / "d58"), str(REPO / "experiments" / "d77")]
import notes  # noqa: E402
import practice  # noqa: E402
import qc  # noqa: E402
import qc_bench  # noqa: E402 - patches synth_take._video with the camera-like picture
import render  # noqa: E402
import studio  # noqa: E402
import synth_take  # noqa: E402

CASES = {  # name: (options, encoder, plant)
    "before": ({"cut": "plain", "tab": "off"}, "x264", None),
    "after": ({}, "vaapi", None),
    "hook-x264": ({}, "x264", None),
    "straight-gpu": ({"cut": "plain", "tab": "off"}, "vaapi", None),
    "cuts": ({"cuts": True}, "vaapi", None),
    "countin": ({"cut": "plain", "tab": "off"}, "vaapi", "countin"),
    "silent": ({"cut": "plain", "tab": "off"}, "vaapi", "silent"),
    "countin-fixed": ({"cut": "hook", "hook_rank": 0, "tab": "off"}, "vaapi", "countin"),  # QC's one-tap fix applied
    "silent-fixed": ({"cut": "hook", "hook_rank": 0, "tab": "off"}, "vaapi", "silent"),
}
SCALES = [(-4, 0), (2, 3), (5, 7)]  # a C major-ish scale's string/fret pairs, cycled for the fast run


def fake_notes(truth, song_id="song"):
    """notes.json for the synthetic song: one note per pluck synth_take.music makes (chords: 3 notes
    at the bar, fast: 16ths, pick: 8ths), pitches from the seven-string's low strings, so NOTES'
    fingering puts them on the tab; every bar marked checked by ear but the last two."""
    bpm, first, cue = 120.0, truth["first_note"], truth["cue"]
    bar, beat = 2.0, 0.5
    plan = truth["plan"]
    out = []
    scale = [52, 55, 57, 59, 60, 62, 64, 65, 67, 69, 71]
    roots = [41, 43, 45, 38]
    rng = np.random.default_rng(3)
    end = first + truth["short_s"]
    for b in range(int((end + 2) / bar) + 1):
        t0 = b * bar
        idx = int(round((t0 - first) / bar))
        mode = plan[idx] if 0 <= idx < len(plan) else "chord"
        r = roots[b % 4]
        if mode == "chord":
            out += [[t0, 1.8, r + 12 + k, 0.6] for k in (0, 7, 12)]
        elif mode == "fast":
            out += [[t0 + s * beat / 4, 0.1, int(rng.choice(scale)) + 12, 0.5] for s in range(16)]
        elif mode == "pick":
            out += [[t0 + s * beat / 2, 0.2, r + 24, 0.5] for s in range(8)]
    out = [[round(a, 4), d, m, amp] for a, d, m, amp in out if a + d > 0]
    p = notes.cache_path(song_id)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"version": notes.VERSION, "song": song_id, "notes": out}))
    c = {"v": 1, "edits": {}, "added": [], "verified": [round(first + k * bar, 2) for k in range(int(truth["short_s"] / bar) - 2)]}
    notes.save_corrections(song_id, c)
    return len(out)


def plant(truth, kind):
    take = Path(truth["take"])
    t0 = truth["first_note"] - truth["cue"] + truth["lat"]  # Take time of Short time 0
    sr = render.SR

    def rewrite(path, change, ch):
        x = render.decode(path, 0, None, ch)
        render.write_wav(path.with_suffix(".tmp.wav"), change(x.copy()))
        path.with_suffix(".tmp.wav").replace(path)
    span = 2.0 if kind == "countin" else 1.5
    for f, ch in (("rig-DI-1.wav", 1), ("rig-Rig_Print-1.wav", 2)):
        def mute(x):
            x[int(t0 * sr): int((t0 + span) * sr)] = 0
            return x
        rewrite(take / f, mute, ch)
    bk = Path(truth["section"]["backing_record"])
    song0 = truth["first_note"] + studio.stem_lag("song")
    x = render.decode(bk, 0, None, 2, 44100).copy()
    a, b = int(song0 * 44100), int((song0 + span) * 44100)
    x[a:b] = 0
    if kind == "countin":  # four stick clicks on the beats of the silent bar
        tt = np.arange(int(0.03 * 44100)) / 44100
        click = (0.5 * np.sin(2 * np.pi * 2500 * tt) * np.exp(-tt / 0.006)).astype(np.float32)
        for k in range(4):
            i = a + int(k * 0.5 * 44100)
            x[i: i + len(click)] += click[:, None]
    render.write_wav(bk.with_suffix(".tmp.flac"), x, 44100, "flac")
    bk.with_suffix(".tmp.flac").replace(bk)


def contact(short, out, times, report):
    """Frames of the Short at phone scale (390 px wide: a phone's width in points), with YouTube's
    Shorts buttons and words mocked over them (render.SAFE), side by side in one JPEG."""
    w = 390
    k = w / 1080
    s = render.SAFE
    boxes = (f"drawbox=x=iw-{s['right'] * k:.0f}:y=ih*0.45:w={s['right'] * k:.0f}:h=ih*0.5:color=white@0.25:t=fill,"
             f"drawbox=x=0:y=ih-{s['bottom'] * k:.0f}:w=iw:h={s['bottom'] * k:.0f}:color=white@0.18:t=fill,"
             f"drawbox=x=0:y=0:w=iw:h={s['top'] * k:.0f}:color=white@0.10:t=fill")
    tiles = []
    for i, t in enumerate(times):
        f = out.with_name(f"{out.stem}-{i}.png")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", str(short), "-frames:v", "1",
                        "-vf", f"scale={w}:-2:flags=area,{boxes}", str(f)], check=True)
        tiles.append(f)
    inputs = sum((["-i", str(f)] for f in tiles), [])
    subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex",
                    "".join(f"[{i}:v]pad=iw+8:ih:0:0:color=gray[p{i}];" for i in range(len(tiles)))
                    + "".join(f"[p{i}]" for i in range(len(tiles))) + f"hstack=inputs={len(tiles)}", "-q:v", "3", str(out)],
                   check=True)
    for f in tiles:
        f.unlink()


def run_case(work, name):
    opts, enc, planted = CASES[name.split("#")[0]]  # "before#2": the same case again (timing pairs)
    home = work / name.replace("#", "-")
    shutil.rmtree(home, ignore_errors=True)
    home.mkdir(parents=True)
    os.environ.update(SHORTS_SECTION=str(home / "shorts" / "section.json"), SHORTS_RECORDS=str(home / "records"),
                      XDG_CACHE_HOME=str(home / "cache"), SHORTS_NO_WORKER="1")
    practice.SECTION = home / "shorts" / "section.json"
    studio.RECORDS = home / "records"
    render.ENCODER = enc
    truth = qc_bench.make_case(home, "clean")
    n_notes = fake_notes(truth)
    if planted:
        plant(truth, planted)
    take = Path(truth["take"])
    info = json.loads((take / "take.json").read_text())
    info["short"] = {k: v for k, v in opts.items() if k != "cuts"}
    (take / "take.json").write_text(json.dumps(info))
    load = os.getloadavg()[0]
    t = time.monotonic()
    report = render.render(take, rig_live=lambda: False, poll=0.5, cuts=bool(opts.get("cuts")))
    wall = time.monotonic() - t
    q = qc.load(take)
    cut = report["cut"]
    row = {"case": name, "cut": cut["kind"], "tab": bool(report.get("tab")), "encoder": report["encoder"]["kind"],
           "duration_s": report["duration"], "render_qc_wall_s": round(wall, 1), "qc_wall_s": q["cost"]["wall_s"],
           "render_wall_s": round(wall - q["cost"]["wall_s"], 1), "load1": round(load, 2),
           "mb": round(Path(report["short"]).stat().st_size / 1e6, 1),
           "hook": f"{cut['hook']['start']:.2f}-{cut['hook']['end']:.2f}" if cut.get("hook") else "",
           "hook_density": cut["hook"]["density"] if cut.get("hook") else "",
           "hook_missed": cut["hook"]["missed"] if cut.get("hook") else "",
           "section": f"{cut['start']:.2f}-{cut['end']:.2f}",
           "seam_level_db_render": (cut.get("master") or {}).get("seam_level_db", ""),
           "lufs": report["loudness"]["integrated_lufs"], "tp": report["loudness"]["true_peak_dbtp"],
           "tab_notes": (report.get("tab") or {}).get("events", ""), "tab_px_per_s": (report.get("tab") or {}).get("px_per_s", ""),
           "fake_notes": n_notes, "qc_ok": q["ok"], "problems": "; ".join(q["problems"]), "warnings": "; ".join(q["warnings"])}
    if report.get("test_cuts"):
        row["cuts_wall_s"] = "; ".join(f"{c['name']} {c['wall_s']}" for c in report["test_cuts"]["cuts"])
    checks = [{"case": name, **{k: c.get(k) for k in ("id", "level", "value", "detail", "fix_kind", "button")}}
              for c in q["checks"]]
    print(name, json.dumps(row), flush=True)
    frames = HERE / "frames"
    frames.mkdir(exist_ok=True)
    if name in ("after", "before"):  # contact frames at phone scale
        d = report["duration"]
        contact(report["short"], frames / f"{name}.jpg", [0.5, 1.6, 6.5, 12.3, d - 0.3], report)
    return row, checks, report


def _merge(path, rows, key="case"):
    """The CSV's rows for other cases kept; this run's cases replace theirs."""
    old = []
    if path.is_file():
        with path.open() as f:
            old = [r for r in csv.DictReader(f) if r.get(key) not in {x[key] for x in rows}]
    return old + rows


def main(work, cases):
    work = Path(work)
    rows, checks = [], []
    for name in cases or list(CASES):
        r, c, _ = run_case(work, name)
        rows.append(r)
        checks += c
    rows = _merge(HERE / "bench.csv", rows)
    checks = _merge(HERE / "checks.csv", checks)
    keys = list(dict.fromkeys(k for r in rows for k in r))
    for fname, data, ks in (("bench.csv", rows, keys), ("checks.csv", checks, ["case", "id", "level", "value", "detail", "fix_kind", "button"])):
        with (HERE / fname).open("w", newline="") as f:
            w = csv.DictWriter(f, ks, extrasaction="ignore")
            w.writeheader()
            w.writerows(data)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2:])
