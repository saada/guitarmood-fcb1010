"""D102: what the stem mixer costs while practising: mpv's CPU playing a Section's Backing alone (as before),
with the guide (D79), and with the mixer's inputs (guide + drums + vocals, drums at 0 so their coefficient
is live), at 100 % and 70 % speed. practice.Mpv as Practice runs it, but into --ao=null (real time, nothing
reaches the audio graph). Read only: the owner's Backing and stems. Each case N s, CPU from /proc.
Also: a live level change (set_mix) timed over mpv's IPC.
  uv run --with numpy experiments/d102/mixer_cpu.py [seconds] > experiments/d102/mixer-cpu.csv
"""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import practice  # noqa: E402

REC = Path.home() / "Projects/shorts/records"
SONG = "in-the-name-of-god"
N = float(sys.argv[1]) if len(sys.argv) > 1 else 20
TCK = os.sysconf("SC_CLK_TCK")


def cpu(pid):
    f = open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()
    return (int(f[11]) + int(f[12])) / TCK


backing = REC / "backing" / f"{SONG}.no-guitar.flac"
st = REC / "stems" / SONG
s = {"record": str(REC / f"{SONG}.mp3"), "backing_record": str(backing)}
levels = {"guitar": 50, "drums": 0, "bass": 100, "vocals": 100}
main, coefs = practice.mix_coefs(s, levels)
cases = [("backing alone", {}),
         ("guide (D79)", {"guide": (st / "guitar.flac", 0.5)}),
         ("mixer: guide + drums + vocals", {"guide": (st / "guitar.flac", 0.5),
                                             "stems": [(st / "drums.flac", coefs["drums"]), (st / "vocals.flac", 0.0)],
                                             "main": main})]
print("case,speed,seconds,cpu_s,cpu_pct,set_mix_ms,load1")
for name, kw in cases:
    for speed in (1.0, 0.7):
        p = practice.Mpv(backing, 60.0, 60.0 + N + 5, speed, -3.0, ao=(["--ao=null"], {}), **kw)
        time.sleep(1.0)  # past the start-up decode
        c0, t0 = cpu(p.proc.pid), time.monotonic()
        time.sleep(N)
        c1, t1 = cpu(p.proc.pid), time.monotonic()
        sm = ""
        if kw.get("stems"):
            ts = []
            for d in (0, 50, 100, 25):
                lv = {**levels, "drums": d}
                m2, c2 = practice.mix_coefs(s, lv)
                a = time.perf_counter()
                assert p.set_mix(0.5, [(st / "drums.flac", c2["drums"]), (st / "vocals.flac", 0.0)], m2)
                ts.append((time.perf_counter() - a) * 1000)
            sm = f"{sorted(ts)[len(ts) // 2]:.1f}"
        p.close()
        print(f"{name},{speed},{t1 - t0:.1f},{c1 - c0:.2f},{100 * (c1 - c0) / (t1 - t0):.2f},{sm},{os.getloadavg()[0]:.1f}")
        sys.stdout.flush()
