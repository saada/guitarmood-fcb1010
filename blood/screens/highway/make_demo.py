"""Makes demo.json: a made-up riff as the highway bridge's own view, and how each note was played.

    PYTHONPATH=.:guitarmood/src:guitarmood/tests:guitarmood/tests/fixtures python blood/screens/highway/make_demo.py

Bars 1 to 4 are calm, 5 to 12 are dense (16ths over seven strings, a three-note chord on every beat), all in made-up notes.
"""
import json
import os
import random
import sys
import tempfile
from pathlib import Path

BEAT = 0.5
OPEN = [64, 59, 55, 50, 45, 40, 35]


def section():
    tab, rnd = [], random.Random(7)

    def note(t, s, f, d=0.11, tech=""):
        tab.append({"id": f"{t:.3f}:{s}", "t": round(t, 4), "d": round(d, 4), "midi": OPEN[s - 1] + f, "string": s, "fret": f, "tech": tech})

    for b in range(12):
        t0, base = 2.0 + b * 4 * BEAT, [0, 3, 5, 7, 12, 10, 8, 7, 14, 12, 10, 7][b]
        if b < 4:
            for s, f in ((7, base), (6, base + 2), (5, base + 2)):
                note(t0, s, f, 0.9)
            note(t0 + 2 * BEAT, 4, base + 4, 0.2, "h")
            note(t0 + 2.5 * BEAT, 3, base + 2 + b % 3, 0.2)
            note(t0 + 3 * BEAT, 2, base + 5, 0.45, "b" if b % 2 else "~")
            continue
        for k in range(16):
            t = t0 + k * BEAT / 4
            if k % 4 == 0:
                for s, f in ((7, base), (6, base + 2), (5, base + 2)):
                    note(t, s, f)
            else:
                note(t, [4, 3, 2, 1, 2, 3, 4][(k + b) % 7], base + rnd.choice([0, 2, 3, 4, 5]), tech={3: "h", 7: "p", 11: "/"}.get(k, ""))
    bars = [round(2.0 + i * 4 * BEAT, 4) for i in range(12)]
    beats = [round(2.0 + i * BEAT, 4) for i in range(48)]
    return {"id": "demo", "name": "Made-up riff", "from": 1.0, "to": 26.5, "first_note": 2.0, "bars": bars, "beats": beats, "loop": None,
            "loop_bars": None, "speed": 1.0, "tab": tab, "status": "", "tuning": None, "source": "auto"}


def events(sec):
    """Two slips early on, then clean: a combo that grows."""
    out = []
    for i, n in enumerate(sec["tab"]):
        verdict, dt = {4: ("early", -48), 9: ("late", 55), 11: ("miss", None), 17: ("wrong", 5), 38: ("miss", None)}.get(i, ("hit", (i * 7) % 23 - 11))
        out.append({"id": n["id"], "t": n["t"], "string": n["string"], "fret": n["fret"], "verdict": verdict, "dt_ms": dt, "cents": 0, "pass": 1})
    return out


def stats(evs, to):
    """The live judge's numbers for the pass so far."""
    seen = [e for e in evs if e["t"] <= to]
    streak = 0
    for e in seen:
        streak = streak + 1 if e["verdict"] == "hit" else 0
    return {"streak": streak, "accuracy_pct": round(100 * sum(e["verdict"] == "hit" for e in seen) / len(seen), 1)} if seen else {}


def view(sec):
    os.environ["SHORTS_SECTION"] = tempfile.mkdtemp() + "/section.json"
    from PySide6.QtCore import QCoreApplication
    app = QCoreApplication.instance() or QCoreApplication(sys.argv[:1])
    from guitarmood.highway_bridge import Highway
    h = Highway(live=None, load=lambda: sec)
    h.refresh()
    for _ in range(50):
        app.processEvents()
        if h.view["notes"]:
            break
    return h.view


if __name__ == "__main__":
    sec = section()
    v = view(sec)
    v["loop"] = v["loop_bars"] = None
    evs = [{"id": e["id"], "t": e["t"], "verdict": e["verdict"], "dt": e["dt_ms"] or 0} for e in events(sec)]
    Path(__file__).with_name("demo.json").write_text(json.dumps({"view": v, "played": evs}, separators=(",", ":")) + "\n")
    print(len(v["notes"]), "gems,", len(v["chords"]), "chords")
