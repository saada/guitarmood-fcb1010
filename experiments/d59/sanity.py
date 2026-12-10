# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa>=0.10", "numpy", "soundfile"]
# ///
"""D59 sanity on the real records: the guitar stem scored against itself (should be ~100) and
against another part of the same song (should be low), plus the runtime of `uv run coach.py`
for a ~60 s pass at nice 19. Reads the owner's stems read-only; renders under OUTDIR.

  nice -n 19 uv run experiments/d59/sanity.py OUTDIR      -> OUTDIR/sanity.csv, OUTDIR/runtime.csv
"""

import csv
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO))
import coach  # noqa: E402

SECTIONS = Path("~/Music/fcb-rig/shorts/sections").expanduser()
STEMS = Path("~/Projects/shorts/records/stems").expanduser()


def cut(stem, start, dur, speed, out):
    """The stem from `start` for `dur` s of song time, slowed to `speed` with ffmpeg's atempo
    (WSOLA, like Practice's scaletempo2), mono 48 kHz."""
    af = ["-af", f"atempo={speed}"] if speed != 1 else []
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", str(stem),
                    *af, "-ac", "1", "-ar", "48000", str(out)], check=True)


def main(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    secs = {f.stem: json.loads(f.read_text()) for f in sorted(SECTIONS.glob("*.json"))}
    rows = []
    for sid, s in secs.items():
        song = Path(s["record"]).stem
        stem = STEMS / song / "guitar.flac"
        dur = s["end"] - s["cue"]
        others = [o for o in secs.values() if Path(o["record"]).stem == song and o is not s]
        # another part of the same song: the next Section of it, else the same length 60 s earlier/later
        other_cue = others[0]["cue"] if others else (s["cue"] - 60 if s["cue"] > 60 else s["cue"] + 60)
        cases = [("self", s["cue"], 1.0), ("self", s["cue"], 0.5), ("other part", other_cue, 1.0)]
        for kind, start, speed in cases:
            di = out / f"{sid}-{kind.replace(' ', '-')}-{speed}.wav"
            cut(stem, start, dur, speed, di)
            t0 = time.perf_counter()
            r = coach.score(di, s, speed, stem_path=stem, stem_lag=0.0)  # the "DI" is the stem: its own clock
            row = {"section": sid, "case": kind, "di_from": round(start, 2), "speed": speed,
                   "latency_ms": r["latency_ms"], "latency_conf": r["latency_confidence"], "expected": r["expected"],
                   "played": r["played"], "hit": r["hit"], "missed": r["missed"], "extra": r["extra"],
                   "abs_ms": r["timing"]["abs_ms"], "pitch_ok": r["pitch_ok"], "score": r["score"], "clean": r["clean"],
                   "runtime_s": round(time.perf_counter() - t0, 2)}
            rows.append(row)
            print(row, flush=True)
            di.unlink()
    with open(out / "sanity.csv", "w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    # runtime of the CLI, as GuitarMood would run it: a 61 s pass (As I Am solo at 75 %)
    s = secs["as-i-am-solo"]
    stem = STEMS / "as-i-am" / "guitar.flac"
    di = out / "runtime-pass.wav"
    cut(stem, s["cue"], s["end"] - s["cue"], 0.75, di)
    sec = out / "as-i-am-solo.json"
    sec.write_text(json.dumps(s))
    rt = []
    for k in range(3):
        t0 = time.perf_counter()
        p = subprocess.run(["nice", "-n", "19", "uv", "run", "--quiet", str(REPO / "coach.py"), "score", str(di), str(sec), "0.75"],
                           capture_output=True, text=True, check=True)
        r = json.loads(p.stdout)
        rt.append({"run": k + 1, "pass_s": r["seconds"], "wall_s": round(time.perf_counter() - t0, 2), "score": r["score"]})
        print(rt[-1], flush=True)
    with open(out / "runtime.csv", "w", newline="") as f:
        w = csv.DictWriter(f, list(rt[0]))
        w.writeheader()
        w.writerows(rt)
    di.unlink()


if __name__ == "__main__":
    main(sys.argv[1])
