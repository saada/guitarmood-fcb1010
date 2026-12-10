# /// script
# requires-python = ">=3.10"
# ///
"""D55: an Angle's cost and timing, with a fake phone (ffmpeg testsrc2 -> x264 -> SRT caller on
localhost, 1080x1920 at 30 fps, keyframe every second). Nothing plays and no camera is touched.

Per trial: how long a Take's recorder takes to write its first bytes, how long until a vanished
phone counts as dropped, and the CPU the relay + recorder use (from /proc, the fake phone's own
encoder excluded). -> angles_bench.csv
"""

import csv
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))
import angles  # noqa: E402

TICK = os.sysconf("SC_CLK_TCK")


def cpu_s(pid):
    try:
        f = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        return (int(f[11]) + int(f[12])) / TICK
    except (OSError, IndexError):
        return 0.0


def trial(n, port):
    a = angles.SrtAngle("bench", port)
    a.open()
    time.sleep(0.5)
    phone = subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-re", "-f", "lavfi",
                              "-i", "testsrc2=size=1080x1920:rate=30", "-c:v", "libx264", "-preset", "ultrafast",
                              "-b:v", "12M", "-g", "30", "-f", "mpegts", f"srt://127.0.0.1:{port}?mode=caller&latency=200000"],
                             stdin=subprocess.DEVNULL)
    try:
        time.sleep(2)
        d = Path(tempfile.mkdtemp())
        t0 = time.monotonic()
        a.start(d)
        while not (a.file.exists() and a.file.stat().st_size > 0):
            time.sleep(0.01)
        first = time.monotonic() - t0
        c0 = cpu_s(a.relay.pid) + cpu_s(a.proc.pid)
        w0 = time.monotonic()
        time.sleep(10)
        cpu = (cpu_s(a.relay.pid) + cpu_s(a.proc.pid) - c0) / (time.monotonic() - w0) * 100
        phone.terminate()
        phone.wait()
        t1 = time.monotonic()
        while not a.dropped():
            time.sleep(0.05)
        drop = time.monotonic() - t1
        f = a.stop()
        mb_s = f.stat().st_size / 1e6 / (time.monotonic() - t0)
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)],
                                   capture_output=True, text=True).stdout.strip() or 0)
        return {"trial": n, "first_bytes_s": round(first, 2), "drop_noticed_s": round(drop, 2),
                "relay_plus_recorder_cpu_pct": round(cpu, 1), "file_mb_per_s": round(mb_s, 2), "file_duration_s": round(dur, 1)}
    finally:
        phone.kill()
        a.close()


def main():
    rows = [trial(n, 9920 + n) for n in range(1, 6)]
    with open(HERE / "angles_bench.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(r)


if __name__ == "__main__":
    main()
