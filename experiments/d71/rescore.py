# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa>=0.10", "numpy", "soundfile"]
# ///
"""D71: every expected note of the owner's kept passes, as Practice now keeps them (coach.score
detail -> weak_spots.pass_notes on the Section's practice grid), plus the record's guitar stem
played as the "DI" (the scorer's own floor: what it misses when the playing is the record).
Reads the owner's passes, Sections, grids and log read-only; writes only here.

  OMP_NUM_THREADS=1 chrt -i 0 nice -n 19 uv run experiments/d71/rescore.py [--pinned]
    -> experiments/d71/passes.csv, experiments/d71/notes.csv
--pinned: every pass at one latency, the median of the free run's usable passes (passes.csv), as
Practice scores once it has learned the rig's latency -> passes-pinned.csv, notes-pinned.csv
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
import practice_coach as pc  # noqa: E402
import weak_spots as ws  # noqa: E402

SHORTS = Path("~/Music/fcb-rig/shorts").expanduser()
STEMS = Path("~/Projects/shorts/records/stems").expanduser()
SONG = "in-the-name-of-god"
DIRS = {"in-the-name-of-god-unison-part-1": "itnog-unison-1", "in-the-name-of-god-unison-part-2": "itnog-unison-2"}


def rows_of(sec_id, pass_id, rec):
    for k, t in enumerate(rec["t"]):
        yield {"section": sec_id, "pass": pass_id, "t": t, "bar": rec["bar"][k], "beat": rec["beat"][k],
               "midi": rec["midi"][k], "hit": int(rec["ms"][k] is not None), "ms": rec["ms"][k], "ok": "" if rec["ok"][k] is None else int(rec["ok"][k])}


def main(pinned=False):
    lat = {}
    if pinned:
        for row in csv.DictReader(open(HERE / "passes.csv")):
            if row["used"] == "1":
                lat.setdefault(row["section"], []).append(float(row["latency_ms"]))
        lat = {k: sorted(v)[len(v) // 2] for k, v in lat.items()}
        print("pinned latency:", lat, flush=True)
    log = [json.loads(line) for line in open(SHORTS / "practice-log.jsonl")]
    prow, nrow = [], []
    for d, sec_id in DIRS.items():
        s = practice.load_section(SHORTS / "sections" / f"{sec_id}.json")
        grid = pc.cached_grid(s, SHORTS / "grids")
        if grid is None:
            print(f"{sec_id}: no grid cached, bars are null", flush=True)
        for wav in sorted((SHORTS / "passes" / d).glob("*.wav")):
            t = datetime.strptime(wav.stem, "%Y%m%d-%H%M%S")
            near = min((e for e in log if e["section"] == sec_id),
                       key=lambda e: abs((datetime.fromisoformat(e["t"]) - t).total_seconds()))
            r = coach.score(wav, s, near["speed"], song_id=SONG, detail=True, latency_ms=lat.get(sec_id))
            rec = ws.pass_notes(r, grid, s, {"pass": wav.stem})
            why = ws.usable(rec) if not pinned or sec_id in lat else "no usable pass to pin from"
            prow.append({"section": sec_id, "pass": wav.stem, "speed": near["speed"], "score": r["score"],
                         "hit": r["hit"], "expected": r["expected"], "within_25ms": r["timing"]["within_25ms"],
                         "pitch_ok": r["pitch_ok"], "latency_ms": r["latency_ms"],
                         "latency_confidence": r["latency_confidence"], "used": int(not why), "why_not": why})
            print(prow[-1], flush=True)
            nrow += rows_of(sec_id, wav.stem, rec)
        # the scorer's floor: the record's guitar stem as the DI, at full speed on the stem's own clock
        with tempfile.TemporaryDirectory() as tmp:
            di = Path(tmp) / "stem.wav"
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{s['cue']:.3f}", "-t", f"{s['end'] - s['cue']:.3f}",
                            "-i", str(STEMS / SONG / "guitar.flac"), "-ac", "1", "-ar", "48000", str(di)], check=True)
            r = coach.score(di, s, 1.0, stem_path=STEMS / SONG / "guitar.flac", stem_lag=0.0, detail=True)
        rec = ws.pass_notes(r, grid, s, {"pass": "stem-self"})  # stem clock vs the grid's: 25 ms, bars unaffected
        prow.append({"section": sec_id, "pass": "stem-self", "speed": 1.0, "score": r["score"], "hit": r["hit"],
                     "expected": r["expected"], "within_25ms": r["timing"]["within_25ms"], "pitch_ok": r["pitch_ok"],
                     "latency_ms": r["latency_ms"], "latency_confidence": r["latency_confidence"], "used": 0,
                     "why_not": "control"})
        print(prow[-1], flush=True)
        nrow += rows_of(sec_id, "stem-self", rec)
    for name, rows in (("passes.csv", prow), ("notes.csv", nrow)):
        name = name.replace(".csv", "-pinned.csv") if pinned else name
        with open(HERE / name, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)


if __name__ == "__main__":
    main(pinned="--pinned" in sys.argv)
