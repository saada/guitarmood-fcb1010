"""The router program's own behavior: GuitarMood's lines, layout reload, one owner only, and how it stops. No pedal, no rig.

  python blood/router/side/protocol.py ROUTER WORKDIR
"""

import json
import os
import select
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

GOLDEN = Path(__file__).resolve().parents[2] / "golden/router"
TAG = str(os.getpid())
failed = 0


def check(what, got, want):
    global failed
    ok = want(got) if callable(want) else got == want
    failed += not ok
    print(("ok   " if ok else "WRONG"), what, "" if ok else repr(got))


class Router:
    def __init__(self, layout, *more):
        self.p = subprocess.Popen([sys.argv[1], "--layout", str(layout), "--own", f"Proto {TAG}", "--pedal", f"No pedal {TAG}",
                                   "--rig", f"No rig {TAG}", *more], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.buf = b""

    def line(self, wait=5.0):
        end = time.monotonic() + wait
        while b"\n" not in self.buf:
            if not select.select([self.p.stdout], [], [], max(0, end - time.monotonic()))[0]:
                return None
            data = os.read(self.p.stdout.fileno(), 65536)
            if not data:
                return None
            self.buf += data
        out, self.buf = self.buf.split(b"\n", 1)
        return out.decode()

    def ask(self, text):
        self.p.stdin.write(text.encode() + b"\n")
        self.p.stdin.flush()
        return self.line()


def main():
    layout = Path(sys.argv[2]) / "proto-layout.json"
    shutil.copy(GOLDEN / "layout.json", layout)
    data = json.loads(layout.read_text())
    n = len(data["layout"])
    bank, sw, pc = next((b, s, e[2]) for b, s, ev in data["layout"] for e in ev if s <= 5 and e[:2] == ["pc", 0])
    r = Router(layout, "--hooks")
    try:
        check("ready", r.line(), f"status ready {n}")
        check("links", r.line(), "status links 0 0")
        t0 = time.monotonic()
        check("whammy mode", r.ask("exp_a whammy"), "event -|pb 0 8192;cc 0 118 127;cc 0 115 127;whammy 1 1 0.0 -24.0 127")
        check("answered at once", time.monotonic() - t0, lambda s: s < 0.05)
        check("arm", r.ask("arm"), "event -|cc 0 115 0;whammy 1 0 0.0 -24.0 127")
        check("a sound and its pitch", r.ask(f"sound {pc} {bank} {sw} -2 Verse one"), lambda s: s.startswith(f"event {bank},{sw}|pc 0 {pc};"))
        check("the pitch", r.line(), "pitch -2 Verse one")
        check("a sound that isn't there", r.ask("sound 999 - - - Verse two"), "missing Verse two")
        check("nonsense", r.ask("dance 1"), "status warning not a command: dance 1")
        r.p.stdin.write(b"arm\nexp_a wah\n")
        r.p.stdin.flush()
        check("two at once", (r.line() or "")[:7] + (r.line() or "")[:7], "event -event -")
        second = subprocess.run([sys.argv[1], "--layout", str(layout), "--own", f"Proto {TAG}", "--pedal", f"No pedal {TAG}", "--rig", f"No rig {TAG}"],
                                capture_output=True, text=True, timeout=10)
        check("one owner only", (second.returncode, second.stderr.strip()), (1, f"another 'Proto {TAG}' is already running (one owner only)"))
        data["layout"].pop()
        layout.write_text(json.dumps(data))
        check("reload", r.line(), f"status layout {n - 1}")
        layout.write_text("{")
        check("a broken edit", r.line(), lambda s: s.startswith("status warning layout reload failed, keeping the last one"))
        check("the last layout still plays", r.ask(f"sound {pc} - - - x"), None)  # it plays already
        r.p.stdin.close()
        check("the end of stdin stops it", r.line(), "status stopped")
        check("cleanly", r.p.wait(5), 0)
        layout.write_text(json.dumps(data))
        r = Router(layout)
        check("ready without hooks", r.line(), f"status ready {n - 1}")
        r.line()
        r.p.send_signal(signal.SIGTERM)
        check("SIGTERM stops it", (r.line(), r.p.wait(5)), ("status stopped", 0))
        r = Router(layout, "--nonsense")
        check("bad options", r.p.wait(5), 2)
    finally:
        if r.p.poll() is None:
            r.p.kill()
    print(f"{failed} wrong")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
