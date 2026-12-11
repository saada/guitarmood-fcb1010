"""D76: what FILM IT's pre-flight costs, on fixture.py's fake devices (no camera is opened: the
"snapshots" are JPEGs copied from disk, so a real camera's connect time is NOT in these numbers).

  uv run --project guitarmood experiments/d76/bench.py FIXTURE [runs] > experiments/d76/preflight-bench.csv
Each run times every step the pre-flight thread does, cold and warm, as the panel does them.
"""

import json
import os
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from guitarmood.board import qr  # noqa: F401 - puts the rig repo on sys.path
from guitarmood.filming_bridge import fixture_shoot

import filming  # noqa: E402


def run(fx, out):
    shorts = fx / "shorts"
    section = shorts / "section.json"
    specs = json.loads((shorts / "angles.json").read_text())
    shoot = fixture_shoot(fx / "shots")
    ms = {}

    def lap(name, f):
        t0 = time.perf_counter()
        r = f()
        ms[name] = (time.perf_counter() - t0) * 1000
        return r

    t_all = time.perf_counter()
    shots = lap("snapshots_parallel", lambda: dict(zip([s["name"] for s in specs], ThreadPoolExecutor(len(specs)).map(
        lambda s: filming.snapshot(s, out / f"{s['name']}.jpg", shoot), specs))))
    refs = lap("framing_refs", lambda: filming.framing_refs(shorts / "takes"))
    lap("disk_usage", lambda: shutil.disk_usage(shorts))
    got = lap("recent_pass", lambda: filming.recent_pass(section))
    stats = lap("di_stats", lambda: filming.di_stats(got[0]) if got else None)
    checks = lap("checks", lambda: [filming.check_camera(s, shots[s["name"]], refs.get(s["name"])) for s in specs]
                 + [filming.check_disk(shutil.disk_usage(shorts).free, 42, specs), filming.check_di(stats),
                    filming.check_drops([], time.time()), filming.check_tuning({}, "B E A D G B E".split()),
                    filming.check_rig(True), filming.check_remote(None)])
    lap("verdict", lambda: filming.verdict(checks))
    ms["total"] = (time.perf_counter() - t_all) * 1000
    ms["angles"] = len(specs)
    ms["answered"] = sum(1 for s in shots.values() if s["ok"])
    return ms


def main():
    fx = Path(sys.argv[1])
    runs = int(sys.argv[2]) if len(sys.argv) > 2 else 10
    out = Path(os.environ.get("TMPDIR", "/tmp")) / "d76-bench-thumbs"
    cols = ["run", "angles", "answered", "snapshots_parallel", "framing_refs", "disk_usage", "recent_pass", "di_stats",
            "checks", "verdict", "total"]
    print(",".join(cols))
    for i in range(runs):
        ms = run(fx, out)
        print(",".join([str(i + 1)] + [f"{ms[c]:.2f}" if isinstance(ms[c], float) else str(ms[c]) for c in cols[1:]]))
    shutil.rmtree(out, ignore_errors=True)


if __name__ == "__main__":
    main()
