# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa>=0.10", "numpy", "soundfile"]
# ///
"""D65: the DI attack filter (coach.attacks) in variants, on the owner's kept passes and on D59's bench
(synthetic passes with the truth known).

  nice -n 19 uv run experiments/d65/eval.py OUTDIR

Writes experiments/d65/passes.csv and experiments/d65/bench.csv. Reads the owner's passes, stems and
Sections read-only; the bench's WAVs go under OUTDIR.
"""

import csv
import json
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "d59"))
import bench  # noqa: E402  (puts the repo on sys.path)
import synth  # noqa: E402
import coach  # noqa: E402

VARIANTS = {  # name -> (DI_CLEAN, ATTACK_DB, PICK_DB)
    "off": (False, 6.0, 8.0),
    "attack3": (True, 3.0, 999.0),
    "attack6": (True, 6.0, 999.0),
    "attack9": (True, 9.0, 999.0),
    "attack6+pick8": (True, 6.0, 8.0),
}
ROUND = "round2"
PASSES = Path("~/Music/fcb-rig/shorts/passes").expanduser()
SECTIONS = Path("~/Music/fcb-rig/shorts/sections").expanduser()
LOG = Path("~/Music/fcb-rig/shorts/practice-log.jsonl").expanduser()
DIRS = {"in-the-name-of-god-unison-part-1": "itnog-unison-1", "in-the-name-of-god-unison-part-2": "itnog-unison-2"}


def use(name):
    coach.DI_CLEAN, coach.ATTACK_DB, coach.PICK_DB = VARIANTS[name]


def passes():
    log = [json.loads(line) for line in open(LOG)]
    rows = []
    for d, sec_id in DIRS.items():
        section = SECTIONS / f"{sec_id}.json"
        for wav in sorted((PASSES / d).glob("*.wav")):
            t = datetime.strptime(wav.stem, "%Y%m%d-%H%M%S")
            near = min((e for e in log if e["section"] == sec_id),
                       key=lambda e: abs((datetime.fromisoformat(e["t"]) - t).total_seconds()))
            for name in VARIANTS:
                use(name)
                r = coach.score(wav, section, near["speed"], song_id="in-the-name-of-god")
                rows.append({"section": sec_id, "pass": wav.stem, "speed": near["speed"], "variant": name,
                             "expected": r["expected"], "played": r["played"], "hit": r["hit"], "extra": r["extra"],
                             "pitch_ok": r["pitch_ok"], "within_25ms": r["timing"]["within_25ms"],
                             "latency_ms": r["latency_ms"], "score": r["score"], "clean": r["clean"]})
                print("pass", wav.stem, name, r["hit"], "/", r["expected"], "extra", r["extra"], "score", r["score"], flush=True)
    return rows


def bench_rows(out):
    rows, grains = [], synth.di_grains()
    for src in ("synth", "as-i-am-solo", "itnog-main-riff", "itnog-unison-1"):
        for timbre in ("pluck", "owner-di"):
            for speed in (0.5, 1.0):
                for name in VARIANTS:
                    use(name)
                    r = bench.run(out, src, speed, 10, True, timbre=timbre, grains=grains if timbre == "owner-di" else None)
                    r["variant"] = name
                    rows.append(r)
                    print("bench", src, timbre, speed, name, "hit", r["hit"], "/", r["hit_true"],
                          "extra", r["extra"], "/", r["extra_true"], flush=True)
    return rows


def write(path, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    write(HERE / f"passes-{ROUND}.csv", passes())
    write(HERE / f"bench-{ROUND}.csv", bench_rows(out))
