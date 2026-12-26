"""Golden data for blood/rigapp/peek.blood: board.peek at the made-up moments of golden/applogic/view.json.

    PYTHONPATH=.:guitarmood/src python blood/golden/rigapp/make_peek.py [--check]
"""
import importlib.util
import json
import random
import sys
from pathlib import Path

from guitarmood import board, covers, state, turns

HERE = Path(__file__).resolve().parent


def build():
    r = random.Random(100)
    covers.uri_for = lambda name: f"cover:{name}" if len(name) % 5 else ""
    turns.defaults = lambda stem, ttl=2.0: {}
    b = board.Board()
    view = json.loads((HERE.parent / "applogic/view.json").read_text())
    runs = []
    for run in view["runs"]:
        g = state.RigState(b)
        g.guitar = run["guitar"]
        steps = []
        for s in run["steps"]:
            if s["op"] == "adopt":
                g.adopt({"wah": True, "vibe": False, "tuner": False})
            else:
                g.feed((s["op"], *s["args"]))
            g.practice_ctx = {**s["practice"], "gig": None}
            g.via = "screen" if s["on_screen"] else "pedal"
            live, bank = g.snapshot(), r.choice((*b.banks, 9))
            p = board.peek(g, bank, live)
            step = {"bank": bank, "want": None}
            if p is not live:
                cell = lambda c: {q: v for q, v in c.items() if v not in (None, "")}  # noqa: E731
                nb = lambda x: x and x["number"]  # noqa: E731
                step["want"] = {"peek": p["peek"], "from": p["playingBank"], "bank": p["bank"], "title": p["title"], "switches": [cell(c) for c in p["switches"]], "facts": p["facts"], "playing": p["playing"],
                                "synced": p["synced"], "cover": p["cover"], "reference": p["reference"], "tuning": p["tuning"], "presses": p["presses"], "last": p["last"], "last_sw": p["lastSw"],
                                "up": nb(p["up"]), "down": nb(p["down"]), "stages": len(p["chain"]), "foot": [cell(c) for c in p["foot"]["cells"]], "exp_a": p["expA"], "exp_b": p["expB"]}
            steps.append(step)
        runs.append(steps)
    return {"runs": runs}


if __name__ == "__main__":
    path, text = HERE / "peek.json", json.dumps(build(), ensure_ascii=False, separators=(",", ":")) + "\n"
    if "--check" in sys.argv:
        same = path.is_file() and path.read_text() == text
        print("peek:", "same" if same else "the Python answers differently now")
        sys.exit(0 if same else 1)
    path.write_text(text)
    print(f"peek: {len(text.encode())} bytes")
