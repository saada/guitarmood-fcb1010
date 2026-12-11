# /// script
# requires-python = ">=3.10"
# ///
"""D74: what TODAY'S PLAN costs the UI thread. practice.plan_status() runs on every SHORTS refresh
(each Practice word), so it's timed on the render fixtures (render_fixture.py): a ready plan (built
from the files each time) and a finished one (its summary). Read only; run quietly with the rig down.

  python3 experiments/d74/cost.py FIXTURES_DIR [runs]  -> cost.csv beside this file
"""
import csv
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))
import practice  # noqa: E402


def main(base, runs=200):
    rows = []
    for variant in ("real", "rescored", "done"):
        path = Path(base) / variant / "section.json"
        t = time.perf_counter()
        st = practice.plan_status(path)
        first = (time.perf_counter() - t) * 1000
        ts = []
        for _ in range(runs):
            t = time.perf_counter()
            practice.plan_status(path)
            ts.append((time.perf_counter() - t) * 1000)
        rows.append({"variant": variant, "state": st["state"], "steps": len(st["plan"]["steps"]), "first_ms": round(first, 2),
                     "median_ms": round(statistics.median(ts), 3), "p90_ms": round(sorted(ts)[int(0.9 * len(ts))], 3), "runs": runs})
        print(rows[-1])
    with open(HERE / "cost.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 200)
