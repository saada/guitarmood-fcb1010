# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa>=0.10", "numpy", "soundfile"]
# ///
"""D73: every hit of the owner's kept passes of In the Name of God (unison part 1), with what the
scorer read on each side: the stem's note (midi), the DI's read (played_midi), the stem chroma share
at the played class, the verdict, and where the played note sits in the DI file (di_t, s). Plus the
record's guitar stem played as the DI (the control). Reads the owner's files read-only.

  OMP_NUM_THREADS=1 chrt -i 0 nice -n 19 uv run experiments/d73/hits.py [OUT.csv]
    -> experiments/d73/hits.csv (default)
"""
import csv
import json
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))
import coach  # noqa: E402
import practice  # noqa: E402

SHORTS = Path("~/Music/fcb-rig/shorts").expanduser()
STEMS = Path("~/Projects/shorts/records/stems").expanduser()
SONG = "in-the-name-of-god"
DIR = "in-the-name-of-god-unison-part-1"
SEC = "itnog-unison-1"
SKIP = {"20261210-200930"}  # aligned a note off (D63, D71): not usable


def rows_of(pass_id, r, cue, speed):
    lat = r["latency_ms"] / 1000
    for n in r["notes"]:
        if n["ms"] is None:
            continue
        song_t = n["t"] + n["ms"] / 1000
        yield {"pass": pass_id, "t": n["t"], "midi": n["midi"], "played_midi": n["played_midi"],
               "share": n["share"], "ok": int(n["ok"]), "ms": n["ms"], "speed": speed,
               "di_t": round((song_t - cue - lat) / speed, 4), "latency_ms": r["latency_ms"]}


def passes():
    """(pass id, wav, speed) of the usable passes."""
    log = [json.loads(line) for line in open(SHORTS / "practice-log.jsonl")]
    for wav in sorted((SHORTS / "passes" / DIR).glob("*.wav")):
        if wav.stem in SKIP:
            continue
        t = datetime.strptime(wav.stem, "%Y%m%d-%H%M%S")
        near = min((e for e in log if e["section"] == SEC),
                   key=lambda e: abs((datetime.fromisoformat(e["t"]) - t).total_seconds()))
        yield wav.stem, wav, float(near["speed"])


def stem_di(s, tmp):
    di = Path(tmp) / "stem.wav"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{s['cue']:.3f}", "-t", f"{s['end'] - s['cue']:.3f}",
                    "-i", str(STEMS / SONG / "guitar.flac"), "-ac", "1", "-ar", "48000", str(di)], check=True)
    return di


def main(out):
    s = practice.load_section(SHORTS / "sections" / f"{SEC}.json")
    rows = []
    for pid, wav, speed in passes():
        r = coach.score(wav, s, speed, song_id=SONG, detail=True)
        rows += rows_of(pid, r, s["cue"], speed)
        print(pid, r["score"], r["pitch_ok"], r["latency_ms"], flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        r = coach.score(stem_di(s, tmp), s, 1.0, stem_path=STEMS / SONG / "guitar.flac", stem_lag=0.0, detail=True)
    rows += rows_of("stem-self", r, s["cue"], 1.0)
    print("stem-self", r["score"], r["pitch_ok"], flush=True)
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "hits.csv")
