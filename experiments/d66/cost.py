"""D66: what one Practice score costs the laptop, run the way Practice runs it.

  python3 experiments/d66/cost.py LABEL ENV(k=v,k=v or -) -- CMD...

Runs CMD once; prints and appends to experiments/d66/cost.csv: wall s, user+sys CPU s, the CPU it
averaged (cores busy), peak threads, peak RSS. Thread count is sampled from /proc every 50 ms.
"""

import csv
import os
import resource
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def threads(pid):
    """Threads of pid and all its descendants."""
    total, todo = 0, [pid]
    while todo:
        p = todo.pop()
        try:
            total += int(next(l for l in Path(f"/proc/{p}/status").read_text().splitlines() if l.startswith("Threads:")).split()[1])
            kids = Path(f"/proc/{p}/task/{p}/children").read_text().split()
        except (OSError, StopIteration):
            continue
        todo += [int(k) for k in kids]
    return total


def main():
    label, env_s = sys.argv[1], sys.argv[2]
    cmd = sys.argv[sys.argv.index("--") + 1:]
    env = dict(os.environ)
    if env_s != "-":
        env.update(kv.split("=", 1) for kv in env_s.split(","))
    r0 = resource.getrusage(resource.RUSAGE_CHILDREN)
    t0 = time.monotonic()
    p = subprocess.Popen(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    peak = 0
    while p.poll() is None:
        peak = max(peak, threads(p.pid))
        time.sleep(0.05)
    wall = time.monotonic() - t0
    r1 = resource.getrusage(resource.RUSAGE_CHILDREN)
    cpu = (r1.ru_utime - r0.ru_utime) + (r1.ru_stime - r0.ru_stime)
    row = {"label": label, "exit": p.returncode, "wall_s": round(wall, 2), "cpu_s": round(cpu, 2),
           "cores_avg": round(cpu / wall, 2), "peak_threads": peak, "peak_rss_mb": round(r1.ru_maxrss / 1024)}
    print(row)
    path = HERE / "cost.csv"
    new = not path.exists()
    with open(path, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(row))
        if new:
            w.writeheader()
        w.writerow(row)


if __name__ == "__main__":
    main()
