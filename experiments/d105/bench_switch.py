"""D105: how long a mode switch takes to its first whole frame, before (main's overlays) and after (the mode bar).

  uv run --project guitarmood python experiments/d105/bench_switch.py OUT.csv [--src OTHER/guitarmood/src] [--n 15]

Runs the real GuitarMood offscreen and display only (GUITARMOOD_NO_RIG=1) on the layout audit's fixture tree,
at 1280x800. For each switch it times, in the GUI thread: setting the property that opens the place (main:
shortsOpen / filming.filmSection / vibeOpen; this branch: route = learn / film / tone / play) through the
window's grab, which polishes, syncs and renders the scene (the first frame with the new page whole).
A grab with nothing changed is timed too (the floor). Each switch goes from PLAY and back, N times.
"""

import argparse
import csv
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DRIVER = r'''
import json, os, sys, time
from PySide6.QtCore import QTimer
import guitarmood.audit.probe as probe
from guitarmood import app as gm
N = int(os.environ["D105_N"])
rows = []
def attach(app, engine, win, out):
    win.setWidth(1280); win.setHeight(800)
    ctx = engine.rootContext()
    filming = ctx.contextProperty("filming")
    new = win.property("route") is not None
    def setter(place, on):
        if new:
            return lambda: win.setProperty("route", place if on else "play")
        if place == "film":
            return (lambda: filming.filmSection("")) if on else (lambda: filming.close())
        prop = {"learn": "shortsOpen", "tone": "vibeOpen"}[place]
        return lambda: win.setProperty(prop, on)
    jobs = []
    for i in range(N):
        jobs.append(("idle", lambda: None))
        for place in ("learn", "film", "tone"):
            jobs.append((place, setter(place, True)))
            jobs.append((place + "->play", setter(place, False)))
    def step(i=0):
        if i >= len(jobs):
            print("ROWS" + json.dumps(rows), flush=True); app.exit(0); return
        name, act = jobs[i]
        t0 = time.perf_counter(); act(); win.grabWindow(); t1 = time.perf_counter()
        rows.append([name, round((t1 - t0) * 1000, 2)])
        QTimer.singleShot(250, lambda: step(i + 1))
    QTimer.singleShot(3000, step)
probe.attach = attach
sys.argv = sys.argv[:1]
gm.main()
'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--src", help="another checkout's guitarmood/src (the baseline)")
    ap.add_argument("--n", type=int, default=15)
    ap.add_argument("--label", default="")
    a = ap.parse_args()
    sys.path.insert(0, str(REPO / "guitarmood/src"))
    from guitarmood.audit import fixtures
    root = Path(tempfile.gettempdir()) / "d105-fixture"
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GUITARMOOD_", "QT_"))}
    env.update(fixtures.build(root))
    env.update({"QT_QPA_PLATFORM": "offscreen", "GUITARMOOD_NO_RIG": "1", "GUITARMOOD_AUDIT": "/tmp/d105-audit",
                "GUITARMOOD_FILM_SHOTS": str(fixtures._paths(root)["shots"]), "D105_N": str(a.n), "OMP_NUM_THREADS": "1"})
    if a.src:
        env["PYTHONPATH"] = a.src
    out = subprocess.run([sys.executable, "-c", DRIVER], env=env, cwd=REPO / "guitarmood", capture_output=True,
                         text=True, timeout=600)
    line = [x for x in out.stdout.splitlines() if x.startswith("ROWS")]
    if not line:
        sys.exit(out.stderr[-3000:])
    import json
    rows = json.loads(line[-1][4:])
    new = not os.path.exists(a.out)
    with open(a.out, "a", newline="") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(["build", "switch", "ms"])
        for name, ms in rows:
            w.writerow([a.label or ("before" if a.src else "after"), name, ms])
    print(f"{len(rows)} rows -> {a.out}")


if __name__ == "__main__":
    main()
