"""Golden data for the first module of the Blood port (docs/blood-port.md, step 1): cases.json, the inputs and
answers of live_levels.py, which a port has to reproduce. FORMAT.md describes it without Python.

    uv run python blood/golden/live_levels/make.py          write cases.json from today's live_levels.py
    uv run python blood/golden/live_levels/make.py --check  exit 1 if live_levels.py no longer gives these answers

Every tab here is made up by this file, never a song's. It goes when live_levels.py goes; cases.json stays.
"""
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
import live_levels as ll  # noqa: E402

LEVELS_ASKED = (-1, 0, 1, 2, 3, 4, 5, 6)


def note(k, t, midi):
    return {"id": f"n{k}", "t": t, "midi": midi}


def tab_of(times, midis=None):
    return [note(k, t, midis[k] if midis else 40 + (k * 7) % 25) for k, t in enumerate(times)]


def grid(start, beat, n, per_bar=4):
    beats = [start + k * beat for k in range(n)]
    return {"beats": beats, "downbeats": beats[::per_bar]}


def fuzz(seed):
    """A made-up riff: a tempo that drifts, chords, grace notes, late hits, gaps, and sometimes no usable grid."""
    r = random.Random(seed)
    beat, start, per_bar = 60 / r.uniform(60, 210), r.uniform(0, 40), r.choice((3, 4, 4, 4, 5, 7))
    beats = [start]
    for _ in range(r.randint(6, 40)):
        beats.append(beats[-1] + beat * r.uniform(0.96, 1.04))
    tab, k = [], 0
    for b, nxt in zip(beats, beats[1:]):
        if r.random() < 0.12:
            continue
        for step in r.choice(((0,), (0, .5), (0, .25, .5, .75), (0, 1 / 3, 2 / 3), (.5,), (0, .75), (.06, .5, .95))):
            t = b + (nxt - b) * (step + r.gauss(0, 0.03))
            for c in range(r.choice((1, 1, 1, 2, 3))):
                tab.append(note(k, t + c * r.uniform(0, 0.02), r.randint(35, 88)))
                k += 1
    r.shuffle(tab)
    downs = beats[r.randrange(per_bar)::per_bar]
    g = r.choice(({"beats": beats, "downbeats": downs},) * 5 + ({"beats": beats, "downbeats": []}, {"beats": beats[:1], "downbeats": beats[:1]},
                 {"beats": beats[2:-2], "downbeats": [d for d in downs if beats[2] <= d <= beats[-3]]}, None, None))
    return tab, g


def tabs():
    yield "empty tab, no grid", [], None
    yield "empty tab, with a grid", [], grid(0.0, 0.5, 9)
    yield "one note, no grid", tab_of([2.5]), None
    yield "one note before the grid", tab_of([0.2]), grid(4.0, 0.5, 9)
    yield "one chord, no grid", tab_of([1.0, 1.0, 1.02], [52, 40, 47]), None
    yield "sixteenths over four bars", tab_of([1.0 + 0.125 * k for k in range(64)]), grid(1.0, 0.5, 17)
    yield "sixteenths, no grid", tab_of([1.0 + 0.125 * k for k in range(64)]), None
    yield "whole-number times", tab_of([4, 5, 6, 7, 8, 9]), grid(4, 1, 9)
    yield "input out of time order", tab_of([3.0, 1.0, 2.0, 1.5, 2.5]), grid(1.0, 0.5, 9)
    yield "equal times sort by pitch", tab_of([1.0, 1.0, 1.0, 1.5, 1.5], [60, 40, 50, 45, 45]), grid(1.0, 0.5, 9)
    yield "chord gap, either side of 0.03 s", tab_of([0.0, 0.03, 1.0, 1.029, 2.0, 2.031], [50, 60, 50, 60, 50, 60]), grid(0.0, 0.5, 9)
    yield "a gap of exactly 0.03 s is still one chord", tab_of([0.0, 0.03, 1.0, 1.5]), grid(0.5, 0.5, 9)
    yield "a chord's gap counts from its first note", tab_of([1.0, 1.02, 1.04, 1.06], [50, 60, 70, 80]), grid(1.0, 0.5, 9)
    yield "an eighth of a beat, either side", tab_of([1.0, 1.4374, 1.4376, 1.5624, 1.5626, 2.1874, 2.1876]), grid(1.0, 0.5, 9)
    yield "off-beat, either side of the window", tab_of([0.0, 0.374, 0.376, 0.624, 0.626, 1.374, 1.626]), grid(0.0, 1.0, 9)
    yield "a gap of exactly a beat starts a phrase", tab_of([1.0, 1.25, 1.75, 2.0, 2.45]), grid(1.0, 0.5, 9)
    yield "notes before the first beat and after the last", tab_of([0.1, 0.8, 0.95, 1.2, 5.6, 6.1, 9.0]), grid(1.0, 0.5, 9)
    yield "no downbeats", tab_of([1.0 + 0.25 * k for k in range(24)]), {"beats": grid(1.0, 0.5, 13)["beats"], "downbeats": []}
    yield "no downbeats key", tab_of([1.0 + 0.25 * k for k in range(8)]), {"beats": grid(1.0, 0.5, 13)["beats"]}
    yield "one beat is no grid", tab_of([1.0 + 0.25 * k for k in range(24)]), {"beats": [1.0], "downbeats": [1.0]}
    yield "two beats", tab_of([1.0, 1.25, 1.5, 1.75, 2.0]), {"beats": [1.0, 1.5], "downbeats": [1.0]}
    yield "a pickup before the first downbeat", tab_of([1.0 + 0.25 * k for k in range(24)]), {"beats": grid(1.0, 0.5, 13)["beats"], "downbeats": [2.0, 4.0, 6.0]}
    yield "three in a bar", tab_of([0.5 + 0.2 * k for k in range(45)]), grid(0.5, 0.4, 25, 3)
    yield "a peak off the beat", tab_of([1.0 + 0.25 * k for k in range(32)], [70 if k == 13 else 50 + k % 5 for k in range(32)]), grid(1.0, 0.5, 17)
    yield "a repeated peak: the first one counts", tab_of([1.0 + 0.125 * k for k in range(16)], [40, 60, 41, 60, 41, 40, 60, 40] * 2), grid(1.0, 0.5, 9)
    yield "no pitch, or none given", [{"id": "n0", "t": 1.0}, {"id": "n1", "t": 1.3, "midi": None}, note(2, 1.4, 45), {"id": "n3", "t": 1.6}], grid(1.0, 0.5, 9)
    yield "very fast, no grid: the guessed beat doubles", tab_of([0.05 * k for k in range(40)]), None
    yield "all one chord twice, no grid", tab_of([1.0, 1.01, 1.02, 1.05, 1.06]), None
    for seed in range(60):
        yield f"made-up riff {seed}", *fuzz(seed)


def next_levels():
    pcts = (0.0, 59.9, 60.0, 75.0, 89.9, 90.0, 100.0)
    for level in range(1, 6):
        for hist in [[], [95.0], [10.0], [95.0, 95.0, 10.0], [10.0, 95.0, 95.0], [95.0, 10.0, 10.0]] + [[a, b] for a in pcts for b in pcts]:
            yield {"level": level, "history": hist, "next": ll.next_level(level, hist)}


def build():
    cases = []
    for name, tab, g in tabs():
        cases.append({"name": name, "tab": tab, "grid": g, "rank": ll.ranks(tab, g), "counts": ll.counts(tab, g),
                      "asked": [{"level": lv, "ids": [x["id"] for x in ll.notes_for(tab, lv, g)]} for lv in LEVELS_ASKED]})
    guesses = []
    for times in ([], [2.5], [1.0, 1.02], [1.0, 1.4], [0.0, 0.05, 0.1, 0.15], [1.0, 1.25, 1.5, 2.5, 2.75], [3.0, 3.61, 4.2, 4.83, 6.0]):
        beats, downs = ll._guess_grid(times)
        guesses.append({"times": times, "beats": beats, "downbeats": downs})
    return {"format": 1, "module": "live_levels", "levels": ll.LEVELS, "cases": cases, "guess_grid": guesses, "next_level": list(next_levels())}


def text(d):
    """One case a line, so a diff names the case."""
    line = lambda x: json.dumps(x, separators=(",", ":"), allow_nan=False)  # noqa: E731
    lists = [k for k, v in d.items() if isinstance(v, list)]
    head = [f"{line(k)}:{line(v)}" for k, v in d.items() if k not in lists]
    return "{" + ",\n".join(head + [f"{line(k)}:[\n" + ",\n".join(map(line, d[k])) + "\n]" for k in lists]) + "}\n"


if __name__ == "__main__":
    out, new = HERE / "cases.json", text(build())
    if "--check" in sys.argv:
        same = out.read_text() == new
        print("cases.json matches live_levels.py" if same else "cases.json differs from live_levels.py")
        sys.exit(0 if same else 1)
    out.write_text(new)
    d = json.loads(new)
    print(f"{out}: {len(d['cases'])} tabs, {len(d['guess_grid'])} grids, {len(d['next_level'])} steps, {len(new)} bytes")
