"""Golden data for blood/learning's doctor on screen: doctor_bridge.py, message by message, on a made-up rig. The slow
facts and the fixes end when a step says so, and nothing real is read, linked or started.

    PYTHONPATH=.:guitarmood/src python blood/golden/learning/make_doctor.py [--check]
"""
import json
import random
import sys
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]
from make_bridges import Clock, NoTimer  # noqa: E402
from guitarmood import doctor_bridge as db  # noqa: E402


def camel(x):
    return {"action_label" if k == "actionLabel" else k: v for k, v in x.items()}


def facts_json(f):
    f = dict(f)
    volume = f.pop("volume_db", "none")
    out = {k: v for k, v in f.items() if v is not None and k not in ("raised", "asked", "fcb_detail", "in_db")}
    out["top"] = [{"name": n, "pct": p} for n, p in f.get("top", ())]
    return out | ({} if volume == "none" else {"volume": {"db": volume}})


def case(seed):
    r = random.Random(900 + seed)
    clock, steps, waiting = Clock(), [], []
    calm = seed in (0, 3)
    kept = db.QTimer, db.threading.Thread, db.force_quantum, db._qr

    class Later:
        """A thread that ends when a step says so."""

        def __init__(self, target=None, name="", **k):
            self.target, self.name = target, name

        def start(self):
            waiting.append(self)
    timer = type("T", (NoTimer,), {"singleShot": staticmethod(lambda ms, f: effect("again", str(ms)))})
    db.QTimer = timer
    db.threading = types.SimpleNamespace(Thread=Later)
    buffer = {"ok": True}

    def force(q):
        effect("buffer", str(q))
        return buffer["ok"], "" if buffer["ok"] else " no such\nserver " + "é" * 130 + " "
    db.force_quantum = force
    db._qr = lambda: types.SimpleNamespace(QUANTUM=128)

    def effect(kind, text=""):
        steps[-1]["effects"].append([kind, text])
    rig = types.SimpleNamespace(tuning=False, volume_db=0.0)
    bridge = types.SimpleNamespace(status={}, rig=rig)
    health = types.SimpleNamespace(state={}, vitals=lambda: health.v, v={})
    slow = {}

    def shuffle():
        ok = lambda p: r.random() < (p if calm else 1.6 * p)  # noqa: E731
        bridge.status = {"engine": r.choice(("demo", "error", "starting", None)) if ok(.1) else "live", "detail": "no port", **({"fcb": not ok(.1), "router": not ok(.1)} if r.random() < .9 else {})}
        rig.tuning, rig.volume_db = ok(.1), r.choice((None, -41.0)) if ok(.1) else -3.2
        health.state = {"rig": {"level": "off" if ok(.1) else "ok"}, "audio": {"level": "ok", "xruns": 3 if ok(.2) else 0, "load": r.choice((40, 95)) if ok(.2) else 12} if r.random() < .9 else {},
                        "preset": {"level": "warn" if ok(.1) else "ok", "detail": "Alpha didn't answer"}, "disk": {"level": "ok", "free_gb": 40.5}, "usb": {"level": "ok", "detail": ""}}
        q = health.v.get("quantum", 128)
        if d_raised():
            q = d_raised() if r.random() < .8 else 128
        elif r.random() < .2:
            q = r.choice((128, 128, 256, 1024, 2048, 0))
        health.v = {"quantum": q, "rig_quantum": r.choice((128, 128, 128, 128, 256, None)), "temp": 60.5, "top": [("chrome", 12)], "throttled": False, "silences": 0,
                    "in_peak": r.choice((-12.34, -40.0, -45.0, -70.0)), "out_db": r.choice((-20.0, -50.0, -51.0, -80.0)), "silent": ok(.05)}

    def d_raised():
        return doc.raised if doc else None

    def read(rig_running, engine, watched, full=True):
        out = {"interface": {"present": r.random() > .1, "name": "Box USB", "known": bool(watched)}}
        if engine == "demo":
            return out
        if rig_running:
            out["links"] = {"guitar_in": r.random() > .1, "out": r.random() > .1}
            if len(steps) % 9 == 4:  # the Blood host has died
                out["fallback"] = ["host died"]
            if full:
                out["capture"] = {"found": True, "id": 7, "muted": r.random() < .2, "volume": 1.0}
        if engine == "error" or (engine == "live" and not rig_running):
            out["journal"] = r.choice(("", "rigd crashed"))
        if r.random() < .04:
            raise OSError("gone")
        return out

    class Watched(db.Doctor):
        def _read_slow(self, now):
            super()._read_slow(now)
            cells = dict(zip(waiting[-1].target.__code__.co_freevars, (c.cell_contents for c in waiting[-1].target.__closure__)))
            running, engine, _, full = cells["args"]
            on = bool(running) and engine != "demo"
            effect("slow", f"{int(on)}{int(on and full)}{int(engine == 'error' or (engine == 'live' and not running))}")

    def step(op, do, **k):
        steps.append({"op": op, "at": clock.t, "effects": [], **k})
        do()
        d = doc
        top = camel({k: v for k, v in d._v.items() if k not in ("findings", "checks", "chain")})
        steps[-1]["view"] = {"top": top, "findings": [[x["cause"], x["headline"], x["fix"]] for x in d._v["findings"]], "checks": len(d._v["checks"]), "open": d.open, "busy": d.busy, "said": d.said,
                             "banner": d.banner, "since": d.since, "action": d.action}
    doc = None
    shuffle()
    doc = Watched.__new__(Watched)

    def begin():
        Watched.__init__(doc, health=health, bridge=bridge, slow=read, overrides={}, interval=0, clock=clock.monotonic, heard=lambda x: effect("heard", str(x)), fixes=dict.fromkeys(db.doctor.ACTIONS))
    doc.raised = None
    first = facts_only(health, bridge, clock)
    step("facts", begin, facts=first)
    real = db.default_fixes(bridge, doc)
    doc.fixes = {k: {"run": real[k]["run"] if "buffer" in k or "quantum" in k else (lambda k=k: (effect("run", k), f"{k} is done")[1]), "thread": False} for k in real}

    for _ in range(110):
        clock.t = round(clock.t + r.choice((0.2, 1.0, 1.0, 1.0, 1.0, 1.0, 4.0, 12.0)), 3)
        x = r.random()
        if waiting and x < 0.4:
            t = waiting.pop(0)
            got = {}
            try:
                got = t.target.__closure__ and read(*dict(zip(t.target.__code__.co_freevars, (c.cell_contents for c in t.target.__closure__)))["args"])
            except OSError:
                got = {}
            step("read", lambda: doc._got_slow(dict(got) or {"slow_error": "OSError: gone"}), slow=got)
        elif x < 0.7:
            if r.random() < 0.5:
                shuffle()
            step("facts", doc.refresh, facts=facts_only(health, bridge, clock))
        elif x < 0.77:
            on = r.random() < .5
            step("open", lambda: doc.setOpen(on), on=on)
        elif x < 0.82:
            step("hide", doc.hideBanner)
        elif x < 0.86:
            step("recheck", doc.recheck)
        elif x < 0.9:
            step("lookagain", doc.recheck_quiet)
        else:
            fix = r.choice(("raise_buffer", "raise_buffer", "reset_quantum", "relink", "nonsense"))
            buffer["ok"] = r.random() < .85
            step("fix", lambda: doc.runFix(fix), text=fix, why="" if buffer["ok"] else force_words())
    db.QTimer, _, db.force_quantum, db._qr = kept
    import threading
    db.threading = threading
    last = None
    for s in steps:
        if s["view"] == last:
            s.pop("view")
        else:
            last = s["view"]
    return {"steps": steps}


def force_words():
    return " no such\nserver " + "é" * 130 + " "


def facts_only(health, bridge, clock):
    """The facts that cost nothing, as the app sends them."""
    quiet = types.SimpleNamespace(bridge=bridge, health=health, _slowv={}, raised=None, _open=False, overrides={})
    return facts_json(db.Doctor.facts(quiet))


def build():
    return json.dumps({"doctor": [case(k) for k in range(6)]}, separators=(",", ":")) + "\n"


if __name__ == "__main__":
    out, made = HERE / "doctor.json", build()
    if "--check" in sys.argv:
        sys.exit(0 if out.read_text() == made else "doctor.json differs from what the Python gives now")
    out.write_text(made)
    print(f"{out}: {len(made)} bytes")
    from collections import Counter
    g = json.loads(made)
    print(Counter(s["op"] for c in g["doctor"] for s in c["steps"]), Counter(e[0] for c in g["doctor"] for s in c["steps"] for e in s["effects"]),
          Counter(s["view"]["top"]["cause"] for c in g["doctor"] for s in c["steps"] if "view" in s), sum("is raised to" in json.dumps(s) for c in g["doctor"] for s in c["steps"]))
