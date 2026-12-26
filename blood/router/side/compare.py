"""The old router and the new one on the same input, between two virtual ports made here (never the pedal's or the rig's).

  python blood/router/side/compare.py ROUTER SIDE WORKDIR [PRESSES]     ROUTER, SIDE: the built binaries

Each router runs alone, with the same layout and the same presses 10 ms apart. Exact: every burst, SysEx, note and bend
that arrives, the stage put at rest at the start, and where each EXP B glide ends. A glide's steps in between follow each
router's own clock, so they're compared as curves: at every step of one, how far (dB) and how late (ms) the other is. The old
router plays twice, and old against old is the yardstick. Limits, set before the first run: every glide only moves toward its
goal, and 99 % of the steps are within 8 ms (two ticks) of the other curve. blood/golden/router compares every step exactly,
with the time given.
"""

import bisect
import math
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
GOLDEN = REPO / "blood/golden/router"
TAG = os.environ.get("SIDE_TAG", str(os.getpid()))
PEDAL, RIG = f"Side pedal {TAG}", f"Side rig {TAG}"


def old_router():
    """fcb_router.Router itself. Practice stays out: a press on its banks only says its job."""
    sys.path.insert(0, str(REPO))
    sys.path.insert(0, str(GOLDEN))
    import fcb_router as fr
    import make
    fr.DEST = (RIG, "FCB")  # so it puts the stage at rest, as it does for the rig
    table, ranges, exp_a = make.load("layout")
    r = fr.Router(source=PEDAL, dest=fr.DEST, name=f"Side old {TAG}", table=table, watch=False)
    r.translator = fr.Translator(table, ranges, exp_a)
    r._pedal = lambda action: ("shorts", action)
    signal.signal(signal.SIGTERM, lambda *_: r.stop())
    r.run()


def play(name, cmd, side, work, presses):
    out = work / f"{name}.txt"
    load = subprocess.Popen([side, PEDAL, RIG, str(GOLDEN / "trace.txt"), str(out), str(presses)])
    try:
        time.sleep(0.5)
        router = subprocess.Popen(cmd, env={**os.environ, "SIDE_TAG": TAG}, stdout=subprocess.DEVNULL)
    except OSError:
        load.kill()
        raise
    try:
        if load.wait(120):
            sys.exit(f"{name}: the load failed")
    finally:
        cpu = sum(int(x) for x in Path(f"/proc/{router.pid}/stat").read_text().rsplit(")", 1)[1].split()[11:13]) * 10
        router.send_signal(signal.SIGTERM)
        router.wait(10)
    rows = []
    for line in out.read_text().splitlines():
        kind, a, b, *rest = line.split(" ", 3)
        rows.append((kind, int(a), int(b), rest[0] if rest else ""))
    return rows, cpu


def curve(text):
    return [(int(t) / 1000, int(v)) for t, v in (p.split(":") for p in text.split(",") if p)]


def db(v):
    return max(-90.0, 20 * math.log10(v / 16383)) if v else -90.0


def apart(a, b):
    """At every step of `a`: (dB to curve `b` at that time, ms to the nearest time `b` passes that level)."""
    out = []
    for t, v in a:
        y = db(v)
        i = bisect.bisect_right(b, (t, 1 << 20))
        if i == 0 or i == len(b):
            here = db(b[min(i, len(b) - 1)][1])
        else:
            (t0, v0), (t1, v1) = b[i - 1], b[i]
            here = db(v0) + (db(v1) - db(v0)) * (t - t0) / max(1e-9, t1 - t0)
        late = min(((t0 + (t1 - t0) * (0 if db(v0) == db(v1) else (y - db(v0)) / (db(v1) - db(v0)))) - t for (t0, v0), (t1, v1) in zip(b, b[1:])
                    if min(db(v0), db(v1)) - 0.02 <= y <= max(db(v0), db(v1)) + 0.02), key=abs, default=None)
        out.append((abs(y - here), late))
    return out


def glides(name, old, new):
    """Prints how far apart two runs' glides are. -> how many limits are broken."""
    steps, gaps, bad = [], [], 0
    pairs = [(curve(a[3]), curve(b[3])) for a, b in zip(*([r for r in rows if r[0] == "path"] for rows in (old, new)))]
    for k, (a, b) in enumerate(pairs):
        steps += apart(b, a)
        gaps += [q[0] - p[0] for p, q in zip(b, b[1:])]
        if k < len(pairs) - 1 and len(b) > 1:  # one move: one way only
            up = b[-1][1] > b[0][1]
            bad += any((q[1] < p[1]) if up else (q[1] > p[1]) for p, q in zip(b, b[1:]))
    dbs, ms = sorted(s[0] for s in steps), sorted(abs(s[1]) for s in steps if s[1] is not None)
    unmet = sum(s[1] is None for s in steps)
    at = lambda xs, q: xs[min(len(xs) - 1, int(len(xs) * q))]
    gaps.sort()
    print(f"{name}: {len(steps)} steps against {sum(len(a) for a, _ in pairs)}, {bad} turned back, {unmet} at a level the other never passed")
    print(f"    time apart  median {at(ms, .5):.2f} ms  p99 {at(ms, .99):.2f}  max {ms[-1]:.2f}")
    print(f"    level apart median {at(dbs, .5):.3f} dB  p99 {at(dbs, .99):.3f}  max {dbs[-1]:.3f}")
    print(f"    step to step median {at(gaps, .5):.2f} ms  p99 {at(gaps, .99):.2f}  max {gaps[-1]:.2f}")
    return bad + (at(ms, .99) > 8) + (unmet > len(steps) / 100)


def main():
    router, side, work = sys.argv[1], sys.argv[2], Path(sys.argv[3])
    presses = int(sys.argv[4]) if len(sys.argv) > 4 else 2500
    new_cmd = [router, "--layout", str(GOLDEN / "layout.json"), "--own", f"Side new {TAG}", "--pedal", PEDAL, "--rig", RIG]
    old, old_cpu = play("old", [sys.executable, __file__, "--old"], side, work, presses)
    again, _ = play("again", [sys.executable, __file__, "--old"], side, work, 0)
    new, new_cpu = play("new", new_cmd, side, work, presses)
    wrong = 0
    for i, (a, b) in enumerate(zip(old, new)):
        if a[0] != "path" and a[3] != b[3]:
            wrong += 1
            if wrong <= 10:
                print(f"MISMATCH {i} {a[0]}: old {a[3][:150]!r} new {b[3][:150]!r}")
    if len(old) != len(new):
        sys.exit(f"{len(old)} and {len(new)} rows")
    n = sum(len(r[3].split(";")) for r in old if r[0] == "press" and r[3])
    print(f"{len(old)} inputs, {n} messages out: {wrong} wrong")
    for name, rows, cpu in (("old", old, old_cpu), ("new", new, new_cpu)):
        for what, k in (("first message", 1), ("whole burst", 2)):
            xs = sorted(r[k] / 1000 for r in rows if r[0] == "press" and r[3])
            print(f"{name} {what:13} median {xs[len(xs) // 2]:7.1f} us  p99 {xs[int(len(xs) * .99)]:7.1f}  max {xs[-1]:7.1f}  ({len(xs)})")
        print(f"{name} CPU {cpu} ms, glide steps {sum(r[1] for r in rows if r[0] == 'glide')}")
    glides("old against old", old, again)
    wrong += glides("new against old", old, new)
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(old_router() if sys.argv[1:] == ["--old"] else main())
