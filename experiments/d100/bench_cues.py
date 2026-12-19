# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy"]
# ///
"""D100 bench: what one headphone cue costs (cues.py). Plays every cue N times into a PipeWire null
sink (never the interface: nobody hears it) and records that sink's monitor with one persistent
pw-record, so each cue's start can be found in the recording.

Per cue: the CPU the player process used (pw-play, and the camera-drop beep's mpv for comparison:
getrusage of the children), the wall time of the call, and the latency from asking for the cue to
its first sample in the monitor (the recorder's chunk arrival times give the clock; ± one quantum).

  uv run experiments/d100/bench_cues.py SINK_NODE_NAME [N] > experiments/d100/cues-bench.csv
"""
import csv
import os
import resource
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
import cues  # noqa: E402

SR = 48000


class Monitor:
    """pw-record of the sink's monitor, each chunk stamped as it arrives (as practice_coach.Capture)."""

    def __init__(self, sink):
        self.proc = subprocess.Popen(["pw-record", "--target", sink, "-P", "{ stream.capture.sink=true }",
                                      "--rate", str(SR), "--channels", "1", "--format", "f32", "--raw", "-"],
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.chunks, self.n = [], 0
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        while (b := self.proc.stdout.read1(4096 * 4)):
            x = np.frombuffer(b, dtype=np.float32)
            self.chunks.append((time.monotonic(), self.n, x))
            self.n += len(x)

    def onset_after(self, t0, thr=10 ** (-40 / 20)):
        """The first sample over -40 dBFS whose chunk arrived after t0 -> its time (s, monotonic)."""
        for arrived, start, x in list(self.chunks):
            if arrived < t0:
                continue
            hit = np.flatnonzero(np.abs(x) > thr)
            if hit.size:
                return arrived - (len(x) - hit[0]) / SR
        return None

    def close(self):
        self.proc.terminate()
        self.proc.wait(3)


def child_cpu():
    r = resource.getrusage(resource.RUSAGE_CHILDREN)
    return r.ru_utime + r.ru_stime


def main():
    sink = sys.argv[1]
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 10
    names = ["speed-85", "clean", "take-2", "step-up", "chain"]
    mon = Monitor(sink)
    time.sleep(1.0)
    out = csv.writer(sys.stdout)
    out.writerow(["player", "cue", "run", "seconds_long", "cpu_ms", "wall_ms", "latency_ms", "load1"])
    for player in ("pw-play", "mpv"):
        for k in range(n):
            for name in names:
                f = cues.path(name)
                dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                                            "csv=p=0", str(f)], capture_output=True, text=True).stdout)
                cmd = (["pw-play", "--target", sink, str(f)] if player == "pw-play" else
                       ["mpv", "--no-config", "--no-video", "--no-terminal", "--ao=pipewire",
                        f"--audio-device=pipewire/{sink}", str(f)])
                c0, t0 = child_cpu(), time.monotonic()
                subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
                wall, cpu = time.monotonic() - t0, child_cpu() - c0
                time.sleep(0.4)
                on = mon.onset_after(t0)
                out.writerow([player, name, k, round(dur, 3), round(cpu * 1000, 1), round(wall * 1000, 1),
                              "" if on is None else round((on - t0) * 1000, 1), os.getloadavg()[0]])
                sys.stdout.flush()
                time.sleep(0.3)
    mon.close()


if __name__ == "__main__":
    main()
