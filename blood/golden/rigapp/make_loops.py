"""Golden data for blood/rigapp/listen.blood and record.blood: engine.py's loops and calibrate.py's recorder with stand-in programs
in a scratch folder (aseqdump, aconnect and the recorder are small scripts there). No port and no audio device is opened.

    PYTHONPATH=.:guitarmood/src python blood/golden/rigapp/make_loops.py [--check]
"""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

SCRATCH = Path(tempfile.mkdtemp(prefix="loops-golden-"))
os.environ["HOME"] = str(SCRATCH)
BIN = SCRATCH / "bin"
BIN.mkdir()
os.environ["PATH"] = f"{BIN}:{os.environ['PATH']}"

import numpy as np  # noqa: E402

from guitarmood import calibrate, engine  # noqa: E402

HERE = Path(__file__).resolve().parent
FIXTURE = (HERE.parents[2] / "guitarmood/tests/fixtures/fcb-live.log").read_text().splitlines()[:70]
ODD = ["", "Control change", "  0:1   Control change         15, controller 104, value 9", "  0:1   Pitch bend              0, value 12",
       "Port unsubscribed            128:0 -> 129:0", " 24:0   Program change         15, program 99"]


def script(name, body):
    p = BIN / name
    p.write_text("#!/bin/bash\n" + body)
    p.chmod(0o755)


class Stop:
    """The engine's `stopping`: each wait is written down, and the last one ends the loop."""

    def __init__(self, log, waits):
        self.log, self.left, self.on = log, waits, False

    def is_set(self):
        return self.on

    def wait(self, s):
        self.log.append(["wait", str(int(s * 1000))])
        self.left -= 1
        self.on = self.left <= 0
        return self.on


class Straight:
    games = None

    def translate(self, ev):
        return None, [ev]


def listen(ports, reads, waits, source=None):
    """`ports`: is the pedal there at each look. `reads`: (lines, stderr) of each run."""
    n = SCRATCH / "count"
    shutil.rmtree(n, ignore_errors=True)
    n.mkdir()
    for i, (lines, err) in enumerate(reads):
        (n / f"out{i}").write_text("".join(x + "\n" for x in lines))
        (n / f"err{i}").write_text(err)
    (n / "ports").write_text("".join(("28:0 " + engine.qr.FCB[0] if p else "14:0 Midi Through") + "\n" for p in ports))
    script("aseqdump", f"""cd {n}
if [ "$1" = -l ]; then i=$(cat looks 2>/dev/null || echo 0); echo $((i+1)) > looks; sed -n "$((i+1))p" ports; exit; fi
i=$(cat runs 2>/dev/null || echo 0); echo $((i+1)) > runs; cat out$i; cat err$i >&2; exit 1
""")
    log = []
    e = engine.Engine(lambda s: log.append(["fcb", "1" if s["fcb"] else "0", s["fcbDetail"]]), lambda *a: None, lambda *a: None, no_rig=True, source=source)
    e.stopping, e.translator, e._watching = Stop(log, waits), Straight(), True
    e._routed = lambda addr, events: log.append(["message", " ".join(map(str, events[0]))])
    e._midi_loop()
    return {"ports": ports, "reads": [{"lines": a, "err": b} for a, b in reads], "replay": source is not None, "missing": source == "no-such-program-here", "log": log}


def watch(there):
    log, left = [], list(there)
    (SCRATCH / "names").write_text("".join(("client 130: 'FCB Router' [type=user]" if t else "client 14: 'Midi Through'") + "\n" for t in there))
    script("aconnect", f"""i=$(cat {SCRATCH}/asked 2>/dev/null || echo 0); echo $((i+1)) > {SCRATCH}/asked; sed -n "$((i+1))p" {SCRATCH}/names
""")
    e = engine.Engine(lambda s: log.append(["router", "1" if s["router"] else "0", s["routerDetail"]]), lambda *a: None, lambda *a: None, no_rig=True)
    e.stopping = Stop(log, len(left))
    e._watch_router()
    return {"there": there, "log": log}


def sound(parts):
    """A sawtooth from whole numbers, so Blood makes the same samples: [(samples, period, thousandths)]."""
    out = []
    for count, period, loud in parts:
        out += [((i % period) * 2 - period) * loud / (period * 1000) for i in range(count)]
    return np.array(out, "<f4").tobytes()


def record(parts, extra=0, finish_after=None, noise=None, target=30.0, longest=120.0):
    raw = sound(parts) + b"\1" * extra
    (SCRATCH / "take.raw").write_bytes(raw)
    os.environ["GUITARMOOD_CAPTURE_SOURCE"] = f"cat {SCRATCH / 'take.raw'}"
    reports, blocks = [], [0]
    block = 4800 * 4
    cls = calibrate.NoiseMeasure if noise else calibrate.Calibration
    c = cls("g", reports.append, noise) if noise else cls("g", reports.append, target, longest)
    # the clock is the sound's own: how much of it has been read
    real = calibrate.np.frombuffer

    def count(b, t):
        blocks[0] += len(b) / block
        if finish_after and round(blocks[0]) >= finish_after:
            c.finish()
        return real(b, t)
    calibrate.np = type("np", (), {**{k: getattr(np, k) for k in dir(np) if not k.startswith("__")}, "frombuffer": staticmethod(count)})
    calibrate.time = type("time", (), {"monotonic": staticmethod(lambda: blocks[0] * 0.1), "strftime": staticmethod(lambda f: "")})
    error, kept = "", 0
    try:
        kept = len(c._listen_for(noise) if noise else c._listen())
    except Exception as e:  # noqa: BLE001 - as the measurement's own thread does
        error = f"{type(e).__name__}: {e}"
    return {"parts": [list(p) for p in parts], "extra": extra, "finish_after": finish_after or 0, "noise": noise, "target": target, "longest": longest,
            "reports": [json.dumps(r) for r in reports], "kept": kept, "error": error}


def build():
    listens = [
        listen([True], [(FIXTURE + ODD, "")], 1),
        listen([False, False, True, True], [(FIXTURE[:9], "ALSA lib: x\nCannot connect: no such port\n"), (ODD, "\n")], 4),
        listen([True, False, False, True], [([], ""), (FIXTURE[5:8], "gone")], 4),
        listen([], [(FIXTURE, "")], 3, source="aseqdump-replay"),
        listen([], [], 3, source="no-such-program-here"),
    ]
    quiet, loud = (24000, 100, 1), (48000, 436, 300)
    records = [
        record([quiet, loud, quiet, loud]), record([loud], extra=3), record([(12345, 218, 500)], extra=2), record([], extra=0), record([], extra=3),
        record([loud, loud], finish_after=7), record([loud, loud], target=1.0), record([quiet] * 6, longest=2.0), record([(4800 * 40, 145, 200)], target=50.0),
        record([quiet, quiet], noise=0.75), record([quiet], noise=3.0), record([], noise=3.0), record([(3000, 60, 2)], extra=1, noise=3.0),
    ]
    return {"listens": listens, "watch": watch([False, True, True, False]), "records": records}


if __name__ == "__main__":
    script("aseqdump-replay", f"cat {SCRATCH}/count/out0\n")
    data = build()
    shutil.rmtree(SCRATCH)
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace(str(SCRATCH), "SCRATCH") + "\n"
    at = HERE / "loops.json"
    if "--check" in sys.argv:
        sys.exit(0 if at.read_text() == text else "loops.json is not what today's code gives")
    at.write_text(text)
    print(len(text), "bytes")
    for x in data["listens"]:
        print([r for r in x["log"] if r[0] != "message"], sum(r[0] == "message" for r in x["log"]))
    print(data["watch"])
    for r in data["records"]:
        print(len(r["reports"]), r["kept"], r["error"], r["reports"][-1:])
