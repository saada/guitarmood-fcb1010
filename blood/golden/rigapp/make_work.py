"""Golden data for blood/rigapp/work.blood: what engine.py does, in order, when it starts, stops, retunes and turns a knob.

    HOME=/tmp/empty PYTHONPATH=.:guitarmood/src python blood/golden/rigapp/make_work.py [--check]

Every process, port and file is a stand-in that writes down the call and gives a made-up answer. Nothing is started or sent.
"""
import itertools
import json
import random
import sys
import types
from pathlib import Path

from guitarmood import engine as e

HERE = Path(__file__).resolve().parent
R = random.Random(89)
real_how, real_fx = e.turns.how, e.turns.is_fx


def rig(rigd, runs, tuning, ports, answers):
    """An Engine whose world is `answers`, and the list of what it does."""
    log, clock = [], [0.0]
    g = object.__new__(e.Engine)
    g.no_rig, g.down, g.fcb, g.port, g.in_app_tuner, g.tuner_proc = False, False, None, None, True, None
    g.tuning, g.played, g.settings, g.stopping = tuning, [], answers.get("settings", {0: (375, "G Major")}), types.SimpleNamespace(set=lambda: log.append(["listening stops"]))
    g.router = types.SimpleNamespace(stop=lambda: log.append(["router stops"]), closed=types.SimpleNamespace(wait=lambda _: None))
    g.on_adopt = lambda _: None

    def status(d):
        if "engine" in d:
            log.append(["say", d["engine"], d["detail"]])
        elif "warning" in d:
            log.append(["warn", d["warning"]])
        elif "pitch" in d:
            log.append(["pitch", str(d["pitch"]["st"]), d["pitch"]["phase"], d["pitch"]["detail"]])
        elif "knob" in d:
            log.append(["knob", d["knob"]["phase"], d["knob"]["detail"]])
        else:
            log.append([next(iter(d))])
    g.on_status = status
    host = e.qr.rig_host
    host.RIGD, host.NAME = rigd, "rigd" if rigd else "Qtractor"

    def fails(key):
        if why := answers.get(key):
            raise SystemExit(why)

    def do(name, key=None):
        def f(*_, **__):
            log.append([name])
            if key:
                fails(key)
        return f
    looks = [0]

    def port():
        looks[0] += 1
        return "9:0" if ports is not None and looks[0] > ports else ""
    q = e.qr
    q.pid = lambda: 1 if runs else None
    q.up, q.down, q.tuner_off, q.qtractor_port, q.QUANTUM = do("host starts", "up"), do("host stops", "down"), do("tuner off"), port, 512
    q.t3k = types.SimpleNamespace(build=do("presets", "build"), load_rigs=lambda: [], rig_stem=lambda _: "")
    q.send_song = lambda _, pc, __: log.append(["song", str(pc)])
    e.read_daw_toggles = lambda: log.append(["toggles"]) or {"tuner": tuning}

    def run(cmd, **_):
        if cmd[0] == "systemctl":
            log.append(["helper stops"])
        elif cmd[3:]:
            log.append(["midi", "".join(cmd[3:])])
    e.subprocess = types.SimpleNamespace(run=run)
    e.os = types.SimpleNamespace(environ={"GUITARMOOD_NO_BUILD": "1"} if answers.get("skip") else {}, kill=lambda *_: log.append(["host killed"]))

    def sleep(s):
        clock[0] += s
    e.time = types.SimpleNamespace(sleep=sleep, monotonic=lambda: clock[0])
    return g, log, clock


def outcome(log, f):
    try:
        f()
        return ""
    except (SystemExit, RuntimeError) as x:
        return str(x) or "failed"


def starts():
    out = []
    for rigd, runs, tuning in itertools.product((True, False), repeat=3):
        for ports, answers in ((0, {}), (3, {"skip": True}), (None, {}), (0, {"build": "no cover"}), (0, {"up": "no guitar"}), (1, {"settings": {}})):
            g, log, _ = rig(rigd, runs, tuning, ports, answers)
            why = outcome(log, g._bring_up)
            out.append({"rigd": rigd, "runs": runs, "tuning": tuning, "ports": ports, "answers": {k: str(v) for k, v in answers.items() if k != "settings"}, "first": 0 if "settings" not in answers else None,
                        "log": log, "why": why, "port": g.port or ""})
    return out


def stops():
    out = []
    for rigd, tuning, shown in itertools.product((True, False), repeat=3):
        for down in ("", "it hung"):
            for left in (True, False):
                g, log, _ = rig(rigd, left, tuning, 0, {"down": down})
                g.no_rig = shown
                g.stop()
                out.append({"rigd": rigd, "tuning": tuning, "display_only": shown, "down": down, "left": left, "log": log})
    return out


def retunes():
    out = []
    for rigd, state, tuning, st in itertools.product((True, False), (True, False), (True, False), (-2, 0, 1)):
        for takes, answers, bad in ((0, {}, []), (3, {}, None), (None, {}, ["Heavy (X) at +0 st, wants -2"]), (None, {"up": "no guitar"}, []), (0, {"down": "it hung"}, []), (0, {"write": "disk full"}, [])):
            g, log, clock = rig(rigd, True, tuning, 0, answers)
            pitch = [0]

            def read():
                pitch[0] += 1
                return ({"pitch": st if takes is not None and pitch[0] > takes + 1 else 5} if state else {}) if rigd else None
            e.qr.rigd_state = read

            def write(x):
                log.append(["tuning", str(x)])
                if answers.get("write"):
                    raise SystemExit(answers["write"])
            e.retune.set_tuning = write
            e.running_session = lambda: None if bad is None else 1
            e.retune.instances, e.retune.mismatches = lambda _: log.append(["check"]) or 1, lambda _: bad
            e.qr.pid = lambda: None  # by the time it starts again, the rig is down
            why = outcome(log, lambda: g._retune(st, "9:0"))
            out.append({"rigd": rigd, "pitch": state, "tuning": tuning, "st": st, "takes": takes, "answers": answers, "bad": bad, "log": [x for x in log if x != ["check"]], "why": why})
    return out


def turns():
    out = []
    names = [k for k in e.turns.kb.KNOBS if real_how(k)]
    for i in range(160):
        rigd = R.random() < 0.7
        g, log, clock = rig(rigd, True, False, 0, {})
        some = R.sample(names, R.choice((1, 1, 1, 2, 3)))
        mode, pc, fx = R.choice(("turn", "reset", "apply")), R.choice((None, 7, 12)), R.choice((None, {"lead": False}))
        moved = {k: [("left", 3)] if R.random() < 0.4 else [] for k in some if real_how(k) == "reload"}
        silent = {k: R.random() < 0.3 for k in some}
        after = R.choice((0, 2, None))
        looks = [0]

        class Log:
            def exists(self): return True
            def stat(self): return types.SimpleNamespace(st_size=0)

        class Read:
            def __enter__(self): return self
            def __exit__(self, *_): return False
            def seek(self, _): pass

            def read(self):
                looks[0] += 1
                return b"Loaded preset: x" if after is not None and looks[0] > after else b""
        e.TONE3000_LOG, e.open = Log(), lambda *_: Read()
        g._take_preview = lambda _: None
        g._write_knobs = lambda _: log.append(["write"]) or ({}, moved)
        e.turns.cc_messages = lambda _, k, __, state: [("cc", 0, 1, 1)] if not real_fx(k) or state else []
        e.turns.kb.targets = lambda _, __: [1]
        e.turns.tail_messages = lambda _, k, __: [] if silent[k] else [("cc", 9, 2, 2)]
        e.router_mod = types.SimpleNamespace(fx_mod=types.SimpleNamespace(restore_messages=lambda _: [("cc", 11, 3, 3)]))
        flipped = R.sample([22, 23], R.randrange(3))
        arg = {"knob": some[0], "knobs": some, "value": 0.2, "pc": pc, "channel": R.choice((0, 1)), "toggles": flipped, "fx": fx, "mode": mode}
        g._set_knob(arg, "9:0")
        inside = [k for k in some if real_how(k) == "reload" and not moved[k]]
        # bursts of one kind are one step in Blood
        short = [x for i, x in enumerate(log) if not (i and x[0] == "midi" and x == log[i - 1])]
        out.append({"rigd": rigd, "names": some, "mode": mode, "pc": pc, "channel": arg["channel"], "flipped": flipped, "effects": bool(fx), "inside": bool(inside),
                    "moved": sum(map(bool, moved.values())), "silent": sum(silent[k] for k in some if moved.get(k)), "after": after, "log": short})
    return out


def titles():
    """HISTORY's line for a turn and a reset, through _write_knobs."""
    out = []
    names = [k for k in e.turns.kb.KNOBS if real_how(k)]
    for i in range(80):
        some = R.sample(names, R.choice((1, 2, 3)))
        mode = R.choice(("turn", "reset"))
        some = some[:1] if mode == "turn" else some
        was = {k: R.choice((0.1234, 0.5, 380.0, 7000.0, -12.5)) for k in some}
        to = {k: R.choice((was[k], 0.25, 5200.0)) for k in some}
        g, log, _ = rig(True, True, False, 0, {})
        kept = []
        e.t3k = types.SimpleNamespace(load_rigs=lambda: [1], rig_stem=lambda _: "s")
        kb = e.turns.kb
        old = kb.value, kb.defaults, kb.off, kb.clamp
        kb.value, kb.defaults, kb.off, kb.clamp = lambda _, k: was[k], lambda *_: to, lambda k, a, b: a != b, lambda k, v: v
        e.turns.record = lambda stem, n, title, **_: kept.append(title)
        e.turns.set_knob, e.turns.reset_knobs = lambda *_: (1, []), lambda *_: (1, {})
        g._write_knobs({"stem": "s", "knob": some[0], "knobs": some, "value": to[some[0]], "pc": 1, "mode": mode, "name": R.choice(("", "A Song"))} | {"name": "A Song"})
        kb.value, kb.defaults, kb.off, kb.clamp = old
        out.append({"names": some, "reset": mode == "reset", "was": [was[k] for k in some], "to": [to[k] for k in some], "title": kept[0] if kept else None})
    return out


if __name__ == "__main__":
    text = json.dumps({"titles": titles(), "starts": starts(), "stops": stops(), "retunes": retunes(), "turns": turns()}, ensure_ascii=False, separators=(",", ":")) + "\n"
    path = HERE / "work.json"
    if "--check" in sys.argv:
        same = path.is_file() and path.read_text() == text
        print("work:", "same" if same else "the Python answers differently now")
        sys.exit(0 if same else 1)
    path.write_text(text)
    print(f"work: {len(text.encode())} bytes")
