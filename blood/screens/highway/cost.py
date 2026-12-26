"""python cost.py HIGHWAY DEMO.json FROM STYLE DRAWS.so: a frame's draw calls and CPU time, which a busy machine hardly changes.
CPU is the whole process, driver included: 630 frames less 30, five times, the middle one. DRAWS.so is count_draws.c."""
import os
import statistics
import subprocess
import sys

exe, demo, start, style, so = sys.argv[1:6]


def run(frames):
    p = subprocess.Popen([exe, demo, "time", str(frames), start, style], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env={**os.environ, "LD_PRELOAD": so})
    out, err = p.stdout.read(), p.stderr.read()
    _, code, use = os.wait4(p.pid, 0)
    assert code == 0, err
    return use.ru_utime + use.ru_stime, err.strip().splitlines()[-1]


cpu = []
for _ in range(5):
    long, says = run(630)
    cpu.append((long - run(30)[0]) / 600 * 1000)
print(f"{style} from {start} s: {says}, {statistics.median(cpu):.2f} ms of CPU a frame ({min(cpu):.2f} to {max(cpu):.2f})")
