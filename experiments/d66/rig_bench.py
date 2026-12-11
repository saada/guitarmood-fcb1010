"""D66 rig bench: what Practice's background scoring does to the live rig, the old way and the quiet way.

  uv run --project guitarmood python experiments/d66/rig_bench.py [--secs 90]

Against a Qtractor that `qtractor_rig.py up` started (refuses if GuitarMood drives the rig). The speakers
are cut for the run and the Scarlett unlinked from the Guitar insert (all put back), the DI loops through
one persistent pw-play node into Guitar/in_1+2 (D10). Phases: idle; scores back to back as Practice ran
them (nice 19); cool-down; quiet (practice_coach.quiet: one thread, SCHED_IDLE); cool-down; the old way
again. Back to back is far harsher than practice (one score per pass, ~46 s); it shows the difference.
Per phase: Qtractor's and its driver's ERR delta, Qtractor's B/Q, the CPU package temperature and mean
clock, the 1-min load average, scores done. Writes experiments/d66/rig.csv.
"""

import argparse
import csv
import os
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(ROOT))
import xrun_bench as xb  # noqa: E402
import practice_coach as pc  # noqa: E402
from guitarmood.drops import cpu_temp  # noqa: E402
from guitarmood.health import PwTop  # noqa: E402

PASS = Path("~/Music/fcb-rig/shorts/passes/in-the-name-of-god-unison-part-1/20261210-201022.wav").expanduser()
SECTION = Path("~/Music/fcb-rig/shorts/sections/itnog-unison-1.json").expanduser()
SCORE = ["uv", "run", "--quiet", str(ROOT / "coach.py"), "score", str(PASS), str(SECTION), "1.0",
         "--song-id", "in-the-name-of-god"]


def mhz():
    vals = [float(l.split(":")[1]) for l in open("/proc/cpuinfo") if l.startswith("cpu MHz")]
    return statistics.mean(vals) if vals else None


class Scorer(threading.Thread):
    def __init__(self, quiet):
        super().__init__(daemon=True)
        self.quiet, self.stop, self.done = quiet, threading.Event(), 0

    def run(self):
        while not self.stop.is_set():
            if self.quiet:
                subprocess.run(pc.quiet(SCORE), env=pc.quiet_env(), capture_output=True)
            else:
                subprocess.run(["nice", "-n", "19", *SCORE], capture_output=True)
            self.done += 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--secs", type=float, default=90.0)
    a = ap.parse_args()
    if [l for l in xb.sh("pgrep", "-af", "[g]uitarmood/.venv/bin/guitarmood").splitlines()]:
        sys.exit("GuitarMood is running: not now.")
    if not xb.qtractor_pid():
        sys.exit("Qtractor is not running")
    loop = Path("/tmp/d66-rig-di.wav")
    xb.looped_wav(str(Path.home() / "Music/fcb-rig/di-ref.wav"), 6 * a.secs + 120, loop)
    speakers, guitar = xb.speaker_links(), xb.guitar_links()
    stop_guard = threading.Event()
    player = top = None
    rows = []

    def guard():
        while not stop_guard.is_set():
            if s := xb.speaker_links():
                xb.unlink(s)
            stop_guard.wait(0.5)

    try:
        xb.unlink(speakers)
        xb.unlink(guitar)
        threading.Thread(target=guard, daemon=True).start()
        player = subprocess.Popen(["pw-play", "-P", "{ node.name = d66-di node.autoconnect = false }", str(loop)],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(50):
            outs = [p for p in xb.sh("pw-link", "-o").split() if p.startswith("d66-di:")]
            if outs:
                break
            time.sleep(0.1)
        for i, dst in enumerate(("Qtractor:Guitar/in_1", "Qtractor:Guitar/in_2")):
            xb.sh("pw-link", outs[min(i, len(outs) - 1)], dst)
        top = PwTop()
        top.start()
        time.sleep(3.0)

        def phase(name, scorer, secs):
            s0 = top.snapshot()
            sc = Scorer(scorer == "quiet") if scorer else None
            if sc:
                sc.start()
            t0 = time.monotonic()
            bq, temps, clocks, loads = [], [], [], []
            while time.monotonic() - t0 < secs:
                time.sleep(1.0)
                q = top.snapshot().get("Qtractor")
                if q and q["bq"] is not None:
                    bq.append(q["bq"])
                temps.append(cpu_temp())
                clocks.append(mhz())
                loads.append(os.getloadavg()[0])
            if sc:
                sc.stop.set()
                sc.join(60)
            s1 = top.snapshot()
            q0, q1 = s0.get("Qtractor", {}), s1.get("Qtractor", {})
            drv = q1.get("driver", "")
            row = {"phase": name, "secs": round(time.monotonic() - t0, 1), "scores_done": sc.done if sc else 0,
                   "qtractor_err": q1.get("err", 0) - q0.get("err", 0),
                   "driver_err": s1.get(drv, {}).get("err", 0) - s0.get(drv, {}).get("err", 0),
                   "bq_mean": round(statistics.mean(bq), 3) if bq else None,
                   "bq_p95": round(float(np.percentile(bq, 95)), 3) if bq else None,
                   "bq_max": round(max(bq), 3) if bq else None,
                   "temp_mean_c": round(statistics.mean(t for t in temps if t), 1),
                   "temp_max_c": max(t for t in temps if t),
                   "mhz_mean": round(statistics.mean(c for c in clocks if c)),
                   "load1_mean": round(statistics.mean(loads), 2)}
            rows.append(row)
            print(row, flush=True)

        phase("idle", None, a.secs)
        phase("old: nice 19", "old", a.secs)
        phase("cool-down", None, 60)
        phase("quiet: 1 thread, SCHED_IDLE", "quiet", a.secs)
        phase("cool-down", None, 60)
        phase("old: nice 19 (again)", "old", a.secs)
    finally:
        stop_guard.set()
        if player and player.poll() is None:
            player.terminate()
            player.wait(5)
        if top:
            top.stop()
        xb.relink(guitar)
        xb.relink(speakers)
        loop.unlink(missing_ok=True)
        print("relinked")
    with open(HERE / "rig.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
