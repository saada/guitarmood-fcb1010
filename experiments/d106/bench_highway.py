"""LEARN's note highway: frame times and CPU while FakeLive replays a dense judged pass at real speed.

Each run is one `guitarmood/tests/qml_highway.py bench` process (HighwayView.qml on the real highway
bridge, FakeLive replaying tests/fixtures/live-pass.json: 328 notes of 16ths at 120 bpm, at 85 %).
Two display paths:
  gpu       a private headless sway (wlroots, WLR_RENDERER=gles2 on the laptop's GPU, a 60 Hz virtual
            output at the run's size): Qt's real Wayland + OpenGL path, with vsync, nobody's screen
  software  QT_QPA_PLATFORM=offscreen: Qt Quick's software renderer (no GPU): an upper bound on CPU
Rows also hold the idle case (held still, nothing moving) and FakeLive alone (no window): its own 30 Hz
tick stands in for agent J's songTime updates, so it is subtracted, not charged to the view.

  uv run --project guitarmood experiments/d106/bench_highway.py OUT.csv [SECONDS]
"""

import csv
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
GM = REPO / "guitarmood"
HARNESS = GM / "tests/qml_highway.py"
LOG = GM / "tests/fixtures/live-pass.json"
QUIET = ["chrt", "-i", "0", "nice", "-n", "19"]


def run(args, env):
    out = subprocess.run([*QUIET, sys.executable, str(HARNESS), "bench", *args], env=env, capture_output=True,
                         text=True, timeout=180)
    lines = [x for x in out.stdout.splitlines() if x.startswith("{")]
    if not lines:
        raise RuntimeError(out.stderr[-800:])
    return json.loads(lines[-1])


def sway(size):
    """A headless sway with one output of `size`: -> (proc, env for its clients)."""
    rt = Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp"))
    before = set(p.name for p in rt.glob("wayland-*") if not p.name.endswith(".lock"))
    w, h = size.split("x")
    cfg = Path(tempfile.mkdtemp(prefix="hw-sway-")) / "config"
    cfg.write_text(f"output HEADLESS-1 resolution {w}x{h}@60Hz\ndefault_border none\n")
    env = {**os.environ, "WLR_BACKENDS": "headless", "WLR_RENDERER": "gles2", "WLR_LIBINPUT_NO_DEVICES": "1"}
    env.pop("WAYLAND_DISPLAY", None)
    env.pop("DISPLAY", None)
    p = subprocess.Popen(["sway", "-c", str(cfg)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(100):
        time.sleep(0.1)
        new = set(x.name for x in rt.glob("wayland-*") if not x.name.endswith(".lock")) - before
        if new:
            return p, {"WAYLAND_DISPLAY": sorted(new)[0], "QT_QPA_PLATFORM": "wayland"}
    p.terminate()
    raise RuntimeError("headless sway didn't start")


def main(argv):
    out = Path(argv[0])
    secs = argv[1] if len(argv) > 1 else "20"
    base = {**os.environ, "OMP_NUM_THREADS": "1", "QT_QPA_PLATFORM": "offscreen"}
    base.pop("GUITARMOOD_REDUCED_MOTION", None)
    rows = []

    def add(path, case, size, extra, env):
        r = run([secs, size, "--log", str(LOG), *extra], env)
        r.update(path=path, case=case)
        rows.append(r)
        print(json.dumps(r))

    for size in ("1280x800", "1920x1080", "2560x1440"):
        try:
            proc, wenv = sway(size)
        except (OSError, RuntimeError) as e:
            print(f"gpu path skipped: {e}")
            break
        try:
            env = {**base, **wenv}
            add("gpu", "replay 30 Hz", size, [], env)
            if size == "1920x1080":
                add("gpu", "replay 10 Hz", size, ["--rate", "10"], env)
                add("gpu", "replay 30 Hz reduced motion", size, [], {**env, "GUITARMOOD_REDUCED_MOTION": "1"})
                add("gpu", "held still", size, ["--still"], env)
        finally:
            proc.terminate()
            proc.wait(10)
    for size in ("1280x800", "1920x1080"):
        add("software", "replay 30 Hz", size, [], base)
    add("software", "held still", "1920x1080", ["--still"], base)
    add("none", "FakeLive alone (no window)", "1920x1080", ["--feed-only"], base)
    keys = ["path", "case", "size", "seconds", "frames", "fps", "interval_p50", "interval_p95", "interval_p99",
            "interval_max", "over_20ms", "cpu_pct", "ms_per_frame_cpu", "python_calls_per_s", "song_updates_per_s",
            "judged", "notes", "graphics", "load1"]
    with out.open("w", newline="") as f:
        w = csv.DictWriter(f, keys, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main(sys.argv[1:])
