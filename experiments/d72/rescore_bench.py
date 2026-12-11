"""D72: rescore the owner's old-rule passes the way GuitarMood does (progress.rescore with Practice's quiet
scorer), on a copy of the shorts folder, so nothing of the owner's is written. Times each score and
writes rescore.csv (per pass: the logged old-rule score next to the new one) beside this file.

  uv run --project guitarmood python experiments/d72/rescore_bench.py [SHORTS_DIR]
Run it only with the rig down (pgrep -x qtractor empty), as D66's background work.
"""

import csv
import json
import resource
import shutil
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

import practice_coach as pc  # noqa: E402
import progress  # noqa: E402

src = Path(sys.argv[1] if len(sys.argv) > 1 else "~/Music/fcb-rig/shorts").expanduser()
tmp = Path(tempfile.mkdtemp(prefix="d72-"))
try:
    for name in ("practice-log.jsonl", "section.json"):
        shutil.copy2(src / name, tmp / name)
    for name in ("passes", "sections", "grids"):
        if (src / name).is_dir():
            shutil.copytree(src / name, tmp / name)
    log = tmp / "practice-log.jsonl"
    timed = {}

    def scorer(wav, s, speed, **kw):
        t0, c0 = time.perf_counter(), resource.getrusage(resource.RUSAGE_CHILDREN)
        r = pc.default_scorer(wav, s, speed, **kw)
        c1 = resource.getrusage(resource.RUSAGE_CHILDREN)
        timed[Path(wav).name] = ({"wall_s": round(time.perf_counter() - t0, 2),
                      "cpu_s": round(c1.ru_utime + c1.ru_stime - c0.ru_utime - c0.ru_stime, 2), "hint_ms": kw.get("hint_ms")})
        return r

    t0 = time.perf_counter()
    n = progress.rescore(log, scorer)
    wall = time.perf_counter() - t0
    old = {e["t"]: e for e in progress.reader(log).read()}
    rows = []
    for i, r in enumerate(x for x in progress.reader(progress.rescore_path(log)).read()):
        e = old[r["t"]]
        rows.append({"t": r["t"], "section": e["section"], "wav": r["wav"], "speed": e["speed"],
                     "old_score": e["score"], "old_pitch_ok": e["pitch_ok"], "old_latency_ms": e["latency_ms"],
                     "new_score": r.get("score"), "new_clean": r.get("clean"), "new_hit": r.get("hit"), "expected": r.get("expected"),
                     "new_within_25ms": (r.get("timing") or {}).get("within_25ms"), "new_pitch_ok": r.get("pitch_ok"),
                     "new_latency_ms": r.get("latency_ms"), "error": r.get("error", ""),
                     **timed.get(r["wav"], {})})
    with open(HERE / "rescore.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
        w.writeheader()
        w.writerows(rows)
    print(json.dumps({"rescored": n, "wall_s": round(wall, 1), "pending_after": len(progress.pending(log))}))
finally:
    shutil.rmtree(tmp, ignore_errors=True)
