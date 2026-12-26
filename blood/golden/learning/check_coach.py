"""Practice's screen data, from the same made-up folders: practice.coach_status against learning.coach (bench's `coach`).
Every value must be the same. The mixer, the clean rule and the streak aren't in the port.

    PYTHONPATH=..:../guitarmood/src python golden/learning/check_coach.py BENCH      from blood/
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import practice
import practice_coach as pc

BENCH = str(Path(sys.argv[1]).resolve())
checked = wrong = 0


def home(root, name, state, passes, grid=True, notes=0, record=True):
    d = root / name
    d.mkdir()
    (d / "song.wav").write_bytes(b"RIFF")
    s = {"name": "The riff", "record": str(d / "song.wav") if record else str(d / "gone.wav"), "cue": 1.0, "end": 17.0, "first_note": 2.0}
    key = practice.section_key(s)
    (d / "section.json").write_text(json.dumps(s))
    if state is not None:
        (d / "practice-state.json").write_text(state if isinstance(state, str) else json.dumps({k: {key: v[0]} if isinstance(v, list) else v for k, v in state.items()}))
    if grid:
        f = pc._grid_file(s, d / "grids")
        f.parent.mkdir()
        beats = [round(.5 * k, 3) for k in range(40)]
        f.write_text(json.dumps({"beats": beats, "downbeats": beats[::4], "first_note": 2.0, "steady": grid == "steady"}))
    rows = []
    for i in range(passes):
        rows.append({"t": f"2026-12-2{i % 7}T10:00:0{i % 10}", "key": key if i % 5 != 4 else "another", "speed": round(.5 + .05 * (i % 8), 2), "loop": [1, 2] if i % 4 == 3 else None, "score": None if i == 6 else 70.5 + i % 20,
                     "clean": i % 3 == 0, "hit": 40 + i % 9, "expected": 50, "extra": i % 11, "pitch_ok": None if i % 6 == 2 else .9, "timing": {"median_ms": 9.0, "within_25ms": round(.5 + .01 * (i % 40), 2)} if i % 7 else None,
                     "bars": [{"bar": b, "hit": round(1 - .1 * ((i + b) % 4), 2)} for b in range(7)], "best": "Your best" if i % 9 == 0 else ""})
    (d / "practice-log.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows) + ("{broken\n" if passes else ""))
    folder = d / "passes/the-riff"
    folder.mkdir(parents=True)
    for i in range(notes):
        t = [round(2 + .5 * k, 3) for k in range(30)]
        (folder / f"2026122{i}-100000.notes.json").write_text(json.dumps(
            {"v": 1, "pass": f"2026122{i}-100000", "key": key, "speed": .6, "loop": None, "pitch_ok": .9, "rule": 3, "t": t, "bar": [int(x // 2) - 1 for x in t], "beat": [1.0] * 30, "midi": [52] * 30,
             "ms": [None if k % 9 == 4 or k in (12, 13) and i % 2 else float(k % 5 * 8 - 12) for k in range(30)], "ok": [k % 7 != 3 for k in range(30)], "played": [52] * 30}))
    return d / "section.json"


def same(what, a, b):
    global checked, wrong
    checked += 1
    if a != b or isinstance(a, bool) != isinstance(b, bool):
        wrong += 1
        print(f"{what}: Python {a}, NOT Blood's {b}")


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    cases = {
        "nothing": (None, 0, False), "played": ({"speeds": [.75], "loops": [[1, 2]], "click": "on", "trainer": True, "hear": "backing", "hear_first": True, "guide": 30}, 60, "steady", 6),
        "few": ({"click": "count-in", "trainer": False}, 3, True, 2), "broken state": ("{", 7, True, 4), "no record": ({"click": "on"}, 5, True, 0, False), "no grid": ({"speeds": [1.0]}, 9, False, 5), "chain": ({"loops": [[6, 6]]}, 12, "steady", 5),
    }
    for name, args in cases.items():
        path = home(root, name, *args)
        old = practice.coach_status(path)
        run = subprocess.run([BENCH, "coach", str(path)], capture_output=True, text=True)
        if run.returncode:
            sys.exit(f"{name}: {run.stderr}")
        new = json.loads(run.stdout)
        bars = lambda x: None if x is None else [x["first"], x["last"]]
        for k in ("click", "trainer", "hear_first", "guide", "speed", "grid", "steady", "bars"):
            same(f"{name}: {k}", old[k], new.get(k))
        same(f"{name}: loop", old["loop"], bars(new.get("loop_bars")))
        same(f"{name}: how many passes", len(old["passes"]), len(new["passes"]))
        for i, (p, q) in enumerate(zip(old["passes"], new["passes"])):
            for k in ("t", "speed", "score", "clean", "hit", "expected", "extra", "pitch_ok", "best"):
                same(f"{name}: pass {i} {k}", p[k], q.get(k))
            same(f"{name}: pass {i} loop", p["loop"], bars(q.get("loop_bars")))
            same(f"{name}: pass {i} beat", (p["timing"] or {}).get("within_25ms"), q.get("on_beat"))
            same(f"{name}: pass {i} bars", [b["hit"] for b in p["bars"]], q["bars"])
        weak = old.get("weak") or {"bars": [], "top": [], "need": 0, "drill": None}
        same(f"{name}: weak bars", [[b["bar"], b["miss"], b["ready"]] for b in weak["bars"]], [[b["bar"], b["miss"], b["ready"]] for b in new["weak"]])
        same(f"{name}: worst", weak["top"], new["top"])
        same(f"{name}: need", weak["need"], new["need"])
        d, e = weak["drill"], new.get("drill")
        same(f"{name}: drill", d and [*d["loop"], d["speed"], d["clean_at"], d["played_at"]], e and [e["first"], e["last"], e["speed"], e.get("clean_at"), e.get("played_at")])
print(f"{checked} checks, {wrong} wrong")
sys.exit(bool(wrong))
