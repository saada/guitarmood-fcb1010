"""The old router and the new one on the same input, between two virtual ports made here (never the pedal's or the rig's).

  python blood/router/side/compare.py ROUTER SIDE WORKDIR [PRESSES]     ROUTER, SIDE: the built binaries

Each router runs alone, with the same layout and the same presses 10 ms apart. Exact: every burst, SysEx, note and bend
that arrives, and the stage put at rest at the start. EXP B's glide steps follow each router's own clock, so there only
where it ends is compared; blood/golden/router compares every step, with the time given.
"""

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


def main():
    router, side, work = sys.argv[1], sys.argv[2], Path(sys.argv[3])
    presses = int(sys.argv[4]) if len(sys.argv) > 4 else 2500
    new_cmd = [router, "--layout", str(GOLDEN / "layout.json"), "--own", f"Side new {TAG}", "--pedal", PEDAL, "--rig", RIG]
    old, old_cpu = play("old", [sys.executable, __file__, "--old"], side, work, presses)
    new, new_cpu = play("new", new_cmd, side, work, presses)
    wrong = 0
    for i, (a, b) in enumerate(zip(old, new)):
        if a[3] != b[3]:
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
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(old_router() if sys.argv[1:] == ["--old"] else main())
