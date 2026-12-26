"""Golden answers for how blood/tabs draws a tab: Sections, the AUTO guess, layout, fingering, songs.csv. All made up.

    PYTHONPATH=<repo>:<repo>/guitarmood/src python make_view.py
"""

import copy
import json
import random
import tempfile
from pathlib import Path

import make
import notes
import tabs

HERE = Path(__file__).resolve().parent
rng = random.Random(23)


def drawn(bars, coach):
    """The bars as drawn, then laid out."""
    before = copy.deepcopy(bars)
    after = tabs.cb_map(tabs.layout(bars), coach, 0)
    return json.loads(json.dumps(before)), after


def section_case(n, mine, guitar):
    make.rng.seed(rng.random())
    while True:
        sc = make.random_score(n)
        try:
            k = tabs.pick_track(sc)
        except tabs.TabError:
            continue
        given = json.loads(json.dumps(sc))
        tab = tabs.keep(sc, k)
        al = tabs.align(tab, [], None, nudge=1.5)
        if len(al["bars"]) <= 6:
            break
    for b in al["bars"]:
        b.update(t0=round(b["t0"] * 1.02, 4), t1=round(b["t1"] * 1.02, 4), err_ms=rng.choice([None, 6.0, 12.3]), found=rng.choice([None, 0.8]))
    tab["align"] = al
    end = al["bars"][-1]["t1"]
    a, b = rng.choice([(0.0, end + 5), (end * 0.3, end * 0.8)])
    got = tabs.section_score(a, b, tab, "mine" if mine else "recorded", guitar, notes._finger_high_first)
    got["plan"] = {**got["plan"], "retune": [{"string": s, "from_midi": x, "to_midi": y} for s, x, y in got["plan"]["retune"]]}
    coach = [round(x["t0"] + rng.uniform(-1, 1), 3) for x in al["bars"]]
    before, after = drawn(got["bars"], coach)
    return {"score": given, "align": al, "from": a, "to": b, "mine": mine, "guitar": list(guitar), "want": {**got, "bars": before}, "coach": coach, "laid": after,
            "ascii_first": 1, "ascii_count": 3, "ascii": tabs.ascii_tab(tab, 1, 3)}


def auto_case(n):
    beat = rng.uniform(0.35, 0.8)
    t0 = rng.uniform(0, 5)
    bars = [round(t0 + 4 * beat * k + rng.uniform(-0.02, 0.02), 4) for k in range(n)]
    beats = [round(t0 + beat * k + rng.uniform(-0.01, 0.01), 4) for k in range(4 * n) if rng.random() > 0.03]
    if rng.random() < 0.3:
        bars.insert(1, bars[0] + 0.1)
    ns = []
    for k in range(4 * n * 2):
        if rng.random() < 0.6:
            t = t0 + beat * (k / 2 + rng.choice([0, 0, 0.25, 1 / 3, 2 / 3])) + rng.gauss(0, 0.012)
            for _ in range(rng.choice([1, 1, 1, 2])):
                ns.append({"id": f"a{len(ns)}", "t": round(t, 4), "d": round(rng.uniform(0.05, 1.5), 4), "midi": rng.randrange(35, 85), "string": rng.randrange(0, 8),
                           "fret": rng.randrange(0, 24), "tech": rng.choice(["", "", "h", "pm", "/"]), "amp": rng.choice([0.0, 0.31, 0.55, 0.7, 0.93])})
    end = bars[-1] + 4 * beat
    got = tabs.auto_score(ns, bars, end, beats)
    before, after = drawn(got, bars)
    return {"notes": ns, "bars": bars, "to": end, "beats": beats, "want": before, "laid": after}


def finger_case():
    tuning = rng.choice([list(tabs.OWNER), list(tabs.STANDARD), [62, 57, 53, 48, 43, 36]])
    t, rows, prefer = 0.0, [], []
    for _ in range(24):
        for _ in range(rng.choice([1, 1, 2, 3, 4, 6])):
            rows.append([round(t + rng.uniform(0, 0.025), 4), 0.3, rng.randrange(34, 90), rng.choice([0.6, 0.6, 0.4, 0.9])])
            prefer.append(rng.randrange(0, len(tuning) + 1))
        t += rng.choice([0.028, 0.1, 0.25])
    prefer = rng.choice([prefer, []])
    got = notes.fingering(rows, tuning=tuple(reversed(tuning)), prefer=prefer or None)
    return {"notes": rows, "tuning": tuning, "prefer": prefer, "want": [x and {"string": x[0], "fret": x[1]} for x in got]}


CSV = '''song,artist,tuning,record_st,notes
"The Long, Winding Test (Live) - 2009 Remaster",Nobody,Eb,-1,"a ""quoted"" note
on two lines"
Short,Nobody,,,
The Name of Nobody,Nobody,Drop D,,
Name of Nobody Knows Best,Nobody,,-2,
Déjà Test [Demo],Nobody,D standard,0,x
'''


def rows_cases():
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "rigs").mkdir()
        (Path(d) / "rigs/songs.csv").write_text(CSV)
        old = tabs.__file__
        tabs.__file__ = str(Path(d) / "tabs.py")
        out = []
        for i in ["the-long-winding-test", "long_winding_test-live", "short", "a-short", "nobody-the-name-of-nobody-remastered", "x-name-of-nobody-knows-best-y", "name-of-nobody", "deja-test",
                  "d-j-test", "none", ""]:
            r = tabs._songs_row(i)
            out.append({"id": i, "want": r and {"song": r["song"], "tuning": r["tuning"] or "", "record_st": int(r["record_st"] or 0)}})
        tabs.__file__ = old
    return {"csv": CSV, "cases": out}


def main():
    data = {"sections": [section_case(3, bool(i % 2), [tabs.OWNER, tabs.STANDARD][i // 2]) for i in range(3)], "autos": [auto_case(rng.randrange(1, 4)) for _ in range(4)],
            "fingers": [finger_case() for _ in range(5)], "rows": rows_cases()}
    text = json.dumps(data, separators=(",", ":"))
    (HERE / "view.json").write_text(text + "\n")
    print("view", len(text))


if __name__ == "__main__":
    main()
