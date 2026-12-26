"""Golden data for the highway bridge: made-up Sections and passes through highway_bridge.py, its answers kept.

    PYTHONPATH=.:guitarmood/src:guitarmood/tests:guitarmood/tests/fixtures TZ=America/New_York \\
        python blood/golden/window/make_highway.py > blood/golden/window/highway.json

The Section map (load_current's answer) is the boundary: notes.py and practice.py aren't in it.
"""
import json
import os
import random
import sys
import tempfile
import time
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
import fake_live  # noqa: E402
import qml_highway as q  # noqa: E402
from guitarmood import highway_bridge as hb  # noqa: E402
from PySide6.QtCore import Property, QCoreApplication, QObject, Signal, Slot  # noqa: E402

app = QCoreApplication([])
rnd = random.Random(1129)
clock = [1_766_600_000.25]
time.strftime = lambda f, t=None, real=time.strftime: real(f, t or time.localtime(clock[0]))


class Live(QObject):
    noteJudged = Signal("QVariantMap")
    passEnded = Signal("QVariantMap")
    runningChanged = Signal()
    changed = Signal()

    def __init__(self, calls):
        super().__init__()
        self._level, self.running, self.passStats, self.calls = 0, True, {}, calls

    level = Property(int, lambda self: self._level)

    @Slot(int)
    def setLevel(self, n):
        self.calls.append(["live.setLevel", n])

    @Slot(bool)
    def setWait(self, on):
        self.calls.append(["live.setWait", on])


def section(k):
    tab, bars, beats = q.riff_tab(bars=rnd.choice([1, 2, 4]), six=k % 5 == 4)
    if k % 6 == 5:
        bars, beats = [], []
    if k % 7 == 6:
        tab = []
    tab = [dict(n, t=round(n["t"] + rnd.uniform(-0.01, 0.01), 5)) for n in tab]
    if tab and k % 3 == 0:
        tab[2]["string"], tab[3]["fret"], tab[4]["string"] = 0, -1, 7
    a, b = (tab[0]["t"], tab[-1]["t"] + 1) if tab else (0.0, 8.0)
    loop = [bars[0], bars[1]] if len(bars) > 1 and k % 2 else None
    s = {"id": f"s{k % 4}", "name": f"Riff “{k}”", "from": a - 1, "to": b, "first_note": a, "bars": bars, "beats": beats, "loop": loop,
         "loop_bars": [0, 0] if loop else None, "speed": rnd.choice([1.0, 0.85, 0.7]), "tab": tab, "status": "" if tab else "No tab",
         "tuning": q.C_STANDARD if k % 5 == 4 else ["B", "E", "A", "D", "G", "B", "E4"] if k % 5 == 3 else None, "source": rnd.choice(["auto", "file", ""])}
    return {} if k == 13 else s


cases = []
for c in range(15):
    store = Path(tempfile.mkdtemp()) / "highway.json"
    first = rnd.choice([None, "{broken", '{"bars": 2.0, "level": {"s1": 3}, "reduced_motion": true}', '{"best": {"s2": {"85|5": {"accuracy": 60}}}}', "[1]"])
    if first:
        store.write_text(first)
    calls, sent, now = [], [], [section(c)]
    live = Live(calls) if c % 6 else None
    h = hb.Highway(live=live, act=lambda a, b: calls.append(["rig.shortsAction", a, b]), load=lambda: now[0], store=store, clock=lambda: clock[0] - 1.7e9)
    for name in ("viewChanged", "resultsChanged", "optionsChanged", "speedChanged"):
        getattr(h, name).connect(lambda name=name: sent.append(name))
    steps, last = [], {}

    def note(slot, args, do):
        global last
        clock[0] += rnd.uniform(0.1, 400)
        read = {"section.map": now[0]}
        if live is not None:
            read |= {"live.level": live._level, "live.running": live.running, "live.passStats": live.passStats, "live.noteJudged": True, "live.passEnded": True}
        if do is not None:
            calls.clear(), sent.clear()
            do()
        props = {k: getattr(h, k) for k in ("view", "pinned", "results", "level", "wait", "reducedMotion", "bars", "speed")}
        props = json.loads(json.dumps(props))
        steps.append({"slot": slot, "args": args, "now": clock[0], "mono": clock[0] - 1.7e9, "read": {k: v for k, v in read.items() if not steps or v != seen.get(k)},
                      "props": {k: v for k, v in props.items() if last.get(k) != v}, "effects": [list(x) for x in calls],
                      "options": sent.count("optionsChanged"), "built": sent.count("viewChanged"), "cards": sent.count("resultsChanged"),
                      "file": store.read_text() if store.exists() else None})
        seen.update(json.loads(json.dumps(read)))
        last = props

    seen = {}
    note("start", [], None)
    note("refresh", [], h.refresh)
    for turn in range(3):
        need = [g for g in h._view["notes"] if g["req"]]
        lost = rnd.choice([0.0, 0.05, 0.5])
        some = h._view["notes"][: rnd.choice([12, 30])]
        for g in some if live is not None else []:
            v = rnd.choice(["miss", "wrong"]) if rnd.random() < lost else rnd.choice(["hit", "hit", "hit", "early", "late"])
            e = {"id": g["id"], "t": g["t"], "verdict": v, "dt_ms": None if v == "miss" else round(rnd.uniform(-50, 50), 1), "pass": turn + (1 if c % 2 else 0)}
            if turn == 1 and c % 4 == 1:
                e.pop("pass")
            note("judged", [e], lambda: live.noteJudged.emit(e))
        end = rnd.choice(["ended", "running", "finishPass", "wrap"])
        if live is not None and end == "ended":
            s = rnd.choice([{}, {"accuracy_pct": 91.5, "best_streak": 40, "partial": False}, {"accuracy_pct": 97.4, "partial": True}, {"partial": False}])
            note("ended", [s], lambda: live.passEnded.emit(s))
        elif live is not None and end == "running":
            live.running, live.passStats = False, rnd.choice([{}, {"accuracy_pct": 72.5, "best_streak": 3}])
            note("running", [], live.runningChanged.emit)
            live.running = True
        elif end == "finishPass":
            note("finishPass", [], h.finishPass)
        step = (h.results or {}).get("next") or {"kind": "again", "arg": ""}
        for slot, args in rnd.sample([("nextStep", [step["kind"], step["arg"]]), ("dismissResults", []), ("setLevel", [rnd.randrange(-1, 8)]), ("setWait", [turn != 1]),
                                      ("setBars", [rnd.choice([0, 1.5, 4, 40])]), ("setReducedMotion", [turn == 0]), ("nudgeSpeed", [rnd.choice([-2, 0, 1])])], 4):
            note(slot, args, lambda: getattr(h, slot)(*args))
        if live is not None and turn == 1:
            live._level = rnd.choice([1, 2, 5, 9])
            note("liveChanged", [], live.changed.emit)
        now[0] = section(c + 20 * turn + 1)
        note("refresh", [], h.refresh)
    cases.append({"file": first, "steps": steps})
json.dump({"format": 1, "cases": cases}, sys.stdout, ensure_ascii=False, separators=(",", ":"))
