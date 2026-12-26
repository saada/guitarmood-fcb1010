"""Golden data for blood/learning/drawn.blood: notes_bridge.section_view on made-up tabs, guesses, grids and passes.
The Sections come from blood/golden/tabs/make_notes.py.

    PYTHONPATH=.:guitarmood/src python blood/golden/learning/make_drawn.py [--check]
"""
import importlib.util
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "tabs"))
spec = importlib.util.spec_from_file_location("tab_cases", HERE.parent / "tabs/make_notes.py")
cases = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cases)
from guitarmood import notes_bridge as nb  # noqa: E402

OVER = ("marks", "missed", "edited", "added", "t")


def record(r, k, tab, bars):
    """A pass over most of the tab: notes near its notes, some not."""
    rows = sorted(round(x["t"] + r.choice((0,) * 12 + (.004, -.03, .049, .06)), 4) for x in tab if r.random() < .97)
    bar = [max([i for i, b in enumerate(bars) if b <= t], default=None) for t in rows]
    n = len(rows)
    return {"v": 1, "pass": f"20260131-1845{10 + k}", "t": rows, "bar": bar, "beat": [r.choice((1.0, 2.5, 4.0)) if b is not None else None for b in bar], "midi": [r.randrange(35, 80) for _ in rows],
            "ms": [None if i % 4 == 0 and r.random() < .8 else r.choice((None, 0.0, -30.0, 5.0, 12.5, 40.0)) for i, _ in enumerate(rows)], "ok": [r.choice((None, True, True, True, False)) for _ in rows], "played": [r.randrange(35, 80) for _ in rows],
            "score": .5, "clean": False, "speed": 1.0, "pitch_ok": r.choice((None, .9)), "latency_ms": 10.0, "latency_confidence": r.choice((.9, .9, .1)), "n": n}


def case(k, made):
    r = random.Random(500 + k)
    sn = dict(made["sn"])
    a, end = made["from"], made["to"]
    real = sn["source"] == "file"
    if k == 2:  # the first note has no place on this neck, so the guessed bars start at the next one
        sn["notes"][0].update(string=0, fret=-1)
    if real:
        bars = [] if k % 4 == 3 else [round(b["t0"] + r.uniform(-.3, .3), 3) for b in sn["score"]["bars"]]
    else:
        bars = [] if k % 3 == 2 else [round(a + 1.9 * i, 3) for i in range(5)]
    beats = None if k % 4 == 1 or not bars else [round(b + .475 * i + r.uniform(-.01, .01), 4) for b in bars for i in range(4)]
    records = [record(r, i, sn["notes"], bars) for i in range((0, 1, 6, 7)[k % 4])][::-1]
    section = {"id": "s", "name": "Riff", "record": "/r/song.flac", "cue": a + nb.LEAD, "end": end}
    keep = nb.weak_spots.load, nb.notes.section_notes
    nb.weak_spots.load = lambda folder, recent=None: records[:recent]
    nb.notes.section_notes = lambda *x, **y: json.loads(json.dumps(sn))
    try:
        weak = nb.weak_spots.status("x", bars, end, beats)
        used = nb.passes_of(section, "/x/section.json")
        v = nb.section_view(section, {"bars": bars, "weak": weak}, records=used, corrections=made["corrections"], beats=beats)
    finally:
        nb.weak_spots.load, nb.notes.section_notes = keep
    s = v["score"]
    over = [[b["t"], *[n[x] for x in OVER]] for bar in s["bars"] for b in bar["beats"] for n in b["notes"]]
    over = [{"marks": m, "missed": x, "edited": e, "added": d, "t": t} for _, m, x, e, d, t in over]
    for bar in s["bars"]:
        for b in bar["beats"]:
            for n in b["notes"]:
                for x in OVER:
                    n.pop(x)
    p = v["pass"]
    return {"sn": cases.shown(sn), "end": end, "bars": bars, "beats": beats or [], "records": records,
            "want": {"bars": s["bars"], "over": over, "strings": s["strings"], "labels": s["labels"], "first": s["first"], "source": s["source"], "tuning": s["tuning"],
                     "guessed_grid": s.get("guessed_grid", False), "weak": v["weak"],
                     "pass": p and {"when": p["when"], "lines": p["lines"], "bars": p["bars"], "score": p["score"], "clean": p["clean"], "speed": p["speed"], "right": p["right"], "abs_ms": p["abs_ms"], "counts": [p["counts"][x] for x in ("hit", "early", "late", "wrong", "missed")]}}}


def sections():
    """The tabs maker's Sections, each with what section_notes gave."""
    got = []
    was = cases.shown
    cases.shown = lambda sn: got.append(json.loads(json.dumps({**sn, "plan": {**sn["plan"], "retune": list(sn["plan"]["retune"])}}))) or was(sn)
    out = []
    try:
        for make, n in ((cases.auto_case, 6), (cases.tab_case, 4)):
            for i in range(n):
                out.append({**{x: make_[x] for make_ in (make(i),) for x in ("from", "to", "corrections")}, "sn": got[-1]})
    finally:
        cases.shown = was
    return out


def build():
    return json.dumps({"drawn": [case(k, s) for k, s in enumerate(sections())]}, ensure_ascii=False, separators=(",", ":")) + "\n"


if __name__ == "__main__":
    out, made = HERE / "drawn.json", build()
    if "--check" in sys.argv:
        sys.exit(0 if out.read_text() == made else "drawn.json differs from what the Python gives now")
    out.write_text(made)
    print(f"{out}: {len(made.encode())} bytes")
    for c in json.loads(made)["drawn"]:
        w = c["want"]
        print(w["source"], len(w["bars"]), len(w["over"]), sum(any(x["marks"]) for x in w["over"]), sum(x["missed"] for x in w["over"]), w["weak"], w["guessed_grid"], len((w["pass"] or {}).get("lines", [])))
