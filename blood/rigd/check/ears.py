"""`ears stdin` of two rigds, side by side: python ears.py RIGD_A RIGD_B SCRATCH. Made-up notes, a judge at two speeds and a
tuner on each, every line compared but for the clocks (t, cpu and when a cycle came).
A tuner's Hz may be 1e-6 off: its transform isn't Rust's (blood/dsp/parity). No audio server, no device. Needs numpy.
"""
import json, socket, struct, subprocess, sys, threading, time
from pathlib import Path

import numpy as np

SR, N = 48000, 512
rng = np.random.default_rng(3)
t = np.arange(12 * SR)
f = 61.74 * 2 ** ((t // 12000 * 5 % 24) / 12)
x = (0.3 * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-(t % 12000) / 5000) + 0.1 * rng.normal(size=t.size) * np.exp(-(t % 12000) / 300)).astype("<f4")
x[t % 12000 >= 2200] += (0.4 * rng.normal(size=t.size) * np.exp(-(t % 12000 - 2200.0) / 200))[t % 12000 >= 2200].astype("<f4")  # a second strike 46 ms on: two notes, or one at half speed
ASKS = ["judge 1.0\n", "judge 0.5\n", "judge nonsense\n", "tuner\n"]


def hear(rigd, scratch):
    path = str(Path(scratch) / f"ears-{time.monotonic_ns()}.sock")
    p = subprocess.Popen([rigd, "ears", "stdin", path], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    assert p.stdout.readline() == f"ears on {path}\n".encode()
    got, threads = [[] for _ in ASKS], []
    for k, ask in enumerate(["nobody\n", *ASKS]):
        s = socket.socket(socket.AF_UNIX)
        s.settimeout(20)
        s.connect(path)
        s.sendall(ask.encode())
        if k == 0:
            assert s.recv(10) == b"", "a stranger is sent away"
            continue
        threads.append(threading.Thread(target=lambda s=s, k=k: got[k - 1].extend(s.makefile())))
        threads[-1].start()
    time.sleep(0.5)
    for i in range(0, x.size, N):
        p.stdin.write(b"A" + struct.pack("<qI", i, N) + x[i:i + N].tobytes())
        p.stdin.flush()
        time.sleep(N / SR / 4)
    time.sleep(0.5)
    p.stdin.write(b"Q")
    p.stdin.close()
    code = p.wait(5)
    [th.join() for th in threads]
    out, clocks = [], []
    for lines in got:
        rows = [json.loads(q) for q in lines]
        clocks += [r["c"][1] for r in rows]
        out.append([[list(r), {k: v for k, v in r.items() if k not in ("t", "cpu", "c")}, r["c"][0]] for r in rows])
    assert min(clocks) > 1 and time.monotonic() - max(clocks) < 60
    return code, Path(path).exists(), out


def same(m, n):
    hz = [r[1].pop("hz", 0.0) for r in (m, n)]
    return m == n and abs(hz[0] - hz[1]) <= 1e-6


a, b = (hear(r, sys.argv[3]) for r in sys.argv[1:3])
bad = 0
for ask, p, q in zip(ASKS, a[2], b[2]):
    off = sum(not same(m, n) for m, n in zip(p, q)) + abs(len(p) - len(q))
    bad += off + (not p)
    print(f"{ask.strip()}: {len(p)} and {len(q)} lines, {sum(len(r[1].get('o', [])) for r in p)} onsets, {off} differ")
print(f"exit codes {a[0]} and {b[0]}, socket left behind: {a[1]} and {b[1]}")
print("PASS" if not bad and a[0] == b[0] else "FAIL")
sys.exit(bool(bad))
