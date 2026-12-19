"""D103 bench: does the doctor name the right cause and fix for each fault it can detect, and how fast?

  uv run --project guitarmood python experiments/d103/bench.py      (writes the CSVs beside this file)

Everything is SIMULATED: the faults are facts (guitarmood/tests/fixtures/doctor_scenarios.json) fed to
doctor.diagnose(), and, for the timing, to a live doctor_bridge.Doctor on its real timers through stub
health / board / slow-fact objects. No rig, no pw-link, no MIDI; the fixes are never run.
"""

import csv
import json
import random
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "guitarmood/src"))

from PySide6.QtCore import QCoreApplication  # noqa: E402

from guitarmood import doctor, doctor_bridge  # noqa: E402

SC = json.loads((REPO / "guitarmood/tests/fixtures/doctor_scenarios.json").read_text())


def confusion():
    rows, pairs = [], Counter()
    for s in SC:
        v = doctor.diagnose(s["facts"])
        rows.append({"id": s["id"], "simulated": s["simulated"], "true_cause": s["cause"] or "none",
                     "named_cause": v["cause"] or "none", "cause_ok": int(v["cause"] == s["cause"]),
                     "true_fix": s["action"] or "-", "offered_fix": v["action"] or "-", "fix_ok": int(v["action"] == s["action"]),
                     "level": v["level"], "banner": int(v["level"] == "stop"), "headline": v["headline"],
                     "fix_words": v["fix"], "before": s["before"], "findings": len(v["findings"])})
        pairs[(s["cause"] or "none", v["cause"] or "none")] += 1
    with open(HERE / "confusion.csv", "w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    labels = sorted({a for a, _ in pairs} | {b for _, b in pairs})
    with open(HERE / "matrix.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["true \\ named"] + labels)
        for a in labels:
            w.writerow([a] + [pairs[(a, b)] for b in labels])
    return rows


class Health:
    def __init__(self):
        self.state = {"rig": {"level": "ok"}, "audio": {"level": "ok", "xruns": 0, "load": 40},
                      "preset": {"level": "ok"}, "disk": {"level": "ok", "free_gb": 40.0}, "usb": {"level": "ok"}}
        self.v = {"temp": 60.0, "top": [], "quantum": 512, "rig_quantum": 512, "in_peak": -18.0, "out_db": -20.0}

    def vitals(self):
        return dict(self.v)


class Rig:
    tuning, volume_db = False, 0.0


class Bridge:
    def __init__(self):
        self.status = {"engine": "live", "detail": "", "fcb": True, "router": True}
        self.rig = Rig()


HEALTHY_SLOW = {"interface": {"present": True, "name": "Scarlett 2i2 USB", "known": True},
                "links": {"guitar_in": True, "out": True}, "capture": {"found": True, "muted": False, "volume": 1.0}}
# fault -> (how it's injected, the cause the doctor must name)
FAULTS = {
    "tuner (board)": (lambda d, s: setattr(d.bridge.rig, "tuning", True), "tuner"),
    "EXP B heel (board)": (lambda d, s: setattr(d.bridge.rig, "volume_db", None), "volume"),
    "crackles (health)": (lambda d, s: d.health.state["audio"].update(xruns=12), "crackles"),
    "rig error (engine)": (lambda d, s: d.bridge.status.update(engine="error", detail="rigd did not come up"), "rig_error"),
    "guitar unlinked (pw-link)": (lambda d, s: s.update(links={"guitar_in": False, "out": True}), "guitar_link"),
    "Scarlett unplugged (sysfs)": (lambda d, s: s.update(interface={"present": False, "name": "Scarlett 2i2 USB", "known": True}), "interface"),
    "input muted (pw-dump)": (lambda d, s: s.update(capture={"found": True, "muted": True, "volume": 1.0}), "input_muted"),
}


def timing(app, reps=4, seed=103):
    rnd = random.Random(seed)
    out = []
    for name, (inject, cause) in FAULTS.items():
        for opened in (False, True):
            for r in range(reps):
                slow = dict(HEALTHY_SLOW)
                d = doctor_bridge.Doctor(health=Health(), bridge=Bridge(), slow=lambda *a: dict(slow), fixes={}, overrides={},
                                         heard=lambda db: None)
                d.setOpen(opened)
                end = time.monotonic() + rnd.uniform(0.2, 6.0)  # a random phase against the timers
                while time.monotonic() < end:
                    app.processEvents()
                    time.sleep(0.005)
                assert d.cause in ("", "input_silent"), d.headline
                t0 = time.monotonic()
                inject(d, slow)
                while d.cause != cause and time.monotonic() - t0 < 15:
                    app.processEvents()
                    time.sleep(0.005)
                ms = (time.monotonic() - t0) * 1000
                out.append({"fault": name, "doctor_open": int(opened), "rep": r, "named": int(d.cause == cause),
                            "ms": round(ms), "headline": d.headline})
                d._timer.stop()
    with open(HERE / "timing.csv", "w", newline="") as f:
        w = csv.DictWriter(f, list(out[0]))
        w.writeheader()
        w.writerows(out)
    return out


def cost():
    facts = next(s["facts"] for s in SC if s["id"] == "crackles-browser")
    n = 20000
    t = time.perf_counter()
    for _ in range(n):
        doctor.diagnose(facts)
    return (time.perf_counter() - t) / n * 1e6


if __name__ == "__main__":
    app = QCoreApplication.instance() or QCoreApplication([])
    rows = confusion()
    ok = sum(r["cause_ok"] for r in rows)
    fix = sum(r["fix_ok"] for r in rows)
    print(f"cause right {ok}/{len(rows)}, fix right {fix}/{len(rows)}")
    us = cost()
    print(f"diagnose(): {us:.0f} µs a call")
    tm = timing(app)
    by = {}
    for r in tm:
        by.setdefault((r["fault"], r["doctor_open"]), []).append(r["ms"])
    for (f, o), v in by.items():
        print(f"{f:32s} open={o}  median {sorted(v)[len(v) // 2]:5d} ms  max {max(v):5d} ms")
    (HERE / "cost.txt").write_text(f"diagnose() {us:.1f} us per call (mean of 20000, crackles-browser facts)\n")
