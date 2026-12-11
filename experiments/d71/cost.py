# /// script
# requires-python = ">=3.10"
# ///
"""D71: what --notes costs a score. `coach.py score` on one of the owner's kept passes, as Practice runs
it (practice_coach.quiet: one math thread, nice 19, idle class), with and without --notes, alternating.
Reads the pass read-only. -> experiments/d71/cost.csv

  python3 experiments/d71/cost.py [RUNS]
"""
import csv
import json
import resource
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))
import practice_coach as pc  # noqa: E402

SHORTS = Path("~/Music/fcb-rig/shorts").expanduser()
WAV = SHORTS / "passes" / "in-the-name-of-god-unison-part-1" / "20261210-201022.wav"


def main(runs=3):
    sec = json.loads((SHORTS / "sections" / "itnog-unison-1.json").read_text())
    rows = []
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(sec, f)
    for k in range(runs):
        for notes in (False, True):
            before = resource.getrusage(resource.RUSAGE_CHILDREN)
            t0 = time.perf_counter()
            out = subprocess.run(pc.quiet(["uv", "run", "--quiet", str(HERE.parent.parent / "coach.py"), "score", str(WAV), f.name,
                                           "1.0", *(["--notes"] if notes else [])]), capture_output=True, text=True,
                                 env=pc.quiet_env(), check=True)
            wall = time.perf_counter() - t0
            after = resource.getrusage(resource.RUSAGE_CHILDREN)
            rows.append({"run": k + 1, "notes": int(notes), "wall_s": round(wall, 2),
                         "cpu_s": round(after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime, 2),
                         "stdout_kb": round(len(out.stdout) / 1024, 1), "score": json.loads(out.stdout)["score"]})
            print(rows[-1], flush=True)
    Path(f.name).unlink()
    with open(HERE / "cost.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 3)
