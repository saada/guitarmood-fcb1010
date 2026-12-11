"""D72: what reading the pass log costs PROGRESS. The owner's real log (read only), and the same lines
repeated to 1,000 and 10,000 passes in a tmp copy (SIMULATED sizes: years of practice at today's line
size, ~3.9 kB a pass with its bars). For each: the first read + summary, a re-read with nothing changed
(a stat), a re-read after one pass is appended (only the new line), and for scale a full json parse of
every line, which is what practice.coach_status does on each SHORTS refresh. Writes read-cost.csv.

  uv run --project guitarmood python experiments/d72/read_cost.py
"""

import csv
import json
import shutil
import statistics
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
import progress  # noqa: E402

REAL = Path("~/Music/fcb-rig/shorts/practice-log.jsonl").expanduser()


def ms(f, n=5):
    out = []
    for _ in range(n):
        t = time.perf_counter()
        f()
        out.append((time.perf_counter() - t) * 1000)
    return round(statistics.median(out), 3)


rows = []
tmp = Path(tempfile.mkdtemp(prefix="d72-read-"))
try:
    lines = REAL.read_text().splitlines()
    for n in (len(lines), 1000, 10000):
        log = tmp / f"{n}" / "practice-log.jsonl"
        log.parent.mkdir()
        log.write_text("".join(lines[i % len(lines)] + "\n" for i in range(n)))

        def cold():
            progress._readers.clear()
            progress._merged.clear()
            ps = progress.passes(log)
            progress.summary(ps)
        cold_ms = ms(cold, 3)
        unchanged_ms = ms(lambda: progress.summary(progress.passes(log)))
        stat_only_ms = ms(lambda: progress.passes(log))
        with log.open("a") as f:
            f.write(lines[-1] + "\n")
        t = time.perf_counter()
        progress.reader(log).read()
        append_read_ms = round((time.perf_counter() - t) * 1000, 3)
        with log.open("a") as f:  # and what the panel's refresh does after a pass: read, merge, summarise
            f.write(lines[-1] + "\n")
        t = time.perf_counter()
        progress.summary(progress.passes(log))
        append_refresh_ms = round((time.perf_counter() - t) * 1000, 3)
        full_parse_ms = ms(lambda: [json.loads(x) for x in log.read_text().splitlines()], 3)
        rows.append({"passes": n, "bytes": log.stat().st_size, "first_read_and_summary_ms": cold_ms,
                     "unchanged_passes_ms": stat_only_ms, "unchanged_passes_and_summary_ms": unchanged_ms,
                     "one_pass_appended_read_ms": append_read_ms, "one_pass_appended_refresh_ms": append_refresh_ms,
                     "full_parse_ms": full_parse_ms,
                     "simulated": n != len(lines)})
finally:
    shutil.rmtree(tmp, ignore_errors=True)
with open(HERE / "read-cost.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
for r in rows:
    print(r)
