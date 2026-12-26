"""Golden data for blood/learning's progress and practice: the answers of progress.py, practice.py and
practice_coach.py on made-up passes. Every number compares exactly.

    PYTHONPATH=. python blood/golden/learning/make_progress.py [--check]
"""
import json
import random
import sys
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
import practice as pr  # noqa: E402
import practice_coach as pc  # noqa: E402
import progress as pg  # noqa: E402


def passes_of(r, n, start):
    out, d = [], start
    for _ in range(n):
        if r.random() < 0.3:
            d += timedelta(days=r.choice((1, 1, 1, 2, 5, 40)))
        rule = r.choice((3, 3, 3, 3, 2, None))
        score = r.choice((None, round(r.uniform(5, 100), 1), round(r.uniform(5, 100), 1), float(r.randint(20, 100)), 61.5))
        sec = r.randrange(3)
        loop = r.choice((None, None, None, (1, 1), (0, 2)))
        p = {"t": f"{d.isoformat()}T{r.randint(0, 23):02}:{r.randint(0, 59):02}:00", "day": d.isoformat(), "section": f"s{sec}",
             "name": f"Song {sec}", "speed": r.choice((0.5, 0.6, 0.6, 0.85, 1.0, 1.0)), "loop": loop,
             "seconds": round(r.uniform(5, 200), 1), "score": score, "clean": r.random() < 0.25,
             "timing": r.choice((None, round(r.random(), 3))), "pitch": r.choice((None, round(r.random(), 3))),
             "rule": rule, "rescored": r.random() < 0.1, "best": "", "take": r.choice(("", "", "", "film", "mock"))}
        p["current"] = rule == 3 and score is not None
        out.append(p)
    return out


def loop_bars(x):
    return x and {"first": x[0], "last": x[1]}


def plain(p):
    return {**{k: v for k, v in p.items() if k != "loop"}, "loop_bars": loop_bars(p["loop"])}


def progress_case(seed):
    r = random.Random(seed)
    ps = passes_of(r, r.choice((0, 1, 3, 20, 60)), date(2023, 12, 20) + timedelta(days=r.randrange(900)))
    today = (date.fromisoformat(ps[-1]["day"]) if ps else date(2026, 3, 1)) + timedelta(days=r.choice((0, 0, 1, 3)))
    s = pg.summary(ps, today)
    s.pop("rule")
    news = []
    for _ in range(6):
        sec, loop = f"s{r.randrange(4)}", r.choice((None, None, (1, 1), (0, 2)))
        e = {"section": sec, "loop": loop, "speed": r.choice((0.5, 0.6, 0.85, 1.0, 1.1)), "clean": r.random() < 0.5,
             "score": r.choice((None, round(r.uniform(50, 100), 1), 100.0)), "rule": r.choice((None, 3, 3, 3, 3))}
        news.append({"entry": {**{k: v for k, v in e.items() if k != "loop"}, "loop_bars": loop_bars(loop)}, "news": pg.best_news(ps, e)})
    return {"passes": [plain(p) for p in ps], "today": today.isoformat(), "summary": s, "news": news,
            "best": [pg.section_brief(ps, f"s{k}", today)["best"] for k in range(4)]}


def tries(f, *a):
    try:
        return f(*a)
    except (pr.SectionError, ValueError):
        return None


def grid_case(seed):
    r = random.Random(500 + seed)
    beat, t0 = r.uniform(0.28, 0.9), r.uniform(0, 20)
    beats = [round(t0 + k * beat + r.gauss(0, 0.01), 3) for k in range(r.choice((2, 8, 40)))]
    downs = beats[r.randrange(4)::4]
    s = {"cue": round(t0 + r.uniform(-1, 3), 3), "end": round(t0 + len(beats) * beat * r.uniform(0.6, 1.1) + 3, 3)}
    if r.random() < 0.7:
        s["first_note"] = r.choice(beats) + r.choice((0, 0.05, -0.05, 0.13, 0.3))
    first = s.get("first_note", s["cue"])
    grid = {"beats": beats, "downbeats": downs}
    times, anchor = pr.count_in(grid, s["cue"], first)
    return {"beats": beats, "downbeats": downs, "cue": s["cue"], "end": s["end"], "first_note": s.get("first_note"),
            "bars": pc.bars(grid, s), "loops": [{"first": i, "last": j, "range": tries(pc.loop_range, grid, s, (i, j))}
                                                for i, j in ((0, 0), (0, 1), (1, 1), (2, 3), (1, 0), (-1, 0), (3, 20))],
            "count_in": times, "anchor": anchor}


def mix_case(seed):
    r = random.Random(700 + seed)
    lv = {p: r.randint(0, 100) for p in pr.MIX_PARTS}
    has = r.random() < 0.5
    main, st = pr.mix_coefs({"backing_record": "x/no-guitar.flac" if has else "x/no-guitar-no-vocals.flac"}, lv)
    click, gain, guide = r.random() < 0.6, r.choice((0.0, round(r.uniform(-15, 9), 1))), r.choice((None, 0.25, 1.4, -0.2))
    return {**lv, "has_vocals": has, "backing": main, "stems": [st["guitar"], st["drums"], st["vocals"]], "click": click, "gain": gain,
            "guide": guide, "graph": pr.mix_graph(click, gain, guide, main, list(st.values())), "plain": pr.mix_graph(click, gain)}


def build():
    r = random.Random(9)
    times = ["321.5", "5:21", "5:21.5", "0", "007", "1:2:3", "", ":", "1:", "-3", "1.", ".5", "1e3", "5 ", "a", "1.2.3", "10:75.25"]
    names = ["As I Am solo", "  --Odd__name!! 7", "", "¡Olé! riff", "ABC", "a-b", "!!!", "x  (live) [2]"]
    speeds = [0.0, 0.5, 0.525, 0.549, 0.575, 0.625, 0.675, 0.725, 0.875, 0.925, 0.995, 1.0, 1.1, 1.2, 0.615, 0.845]
    return {"progress": [progress_case(k) for k in range(24)], "grids": [grid_case(k) for k in range(40)],
            "mixes": [mix_case(k) for k in range(40)], "times": [{"text": t, "seconds": tries(pr.seconds, t)} for t in times],
            "slugs": [{"name": n, "slug": pr.slug(n)} for n in names],
            "speeds": [{"x": x, "clamped": pr.clamp_speed(x), "cue": pr.cue_name_speed(x), "pct": pr.pct(x)} for x in speeds],
            "gains": [{"lufs": a, "peak": b, "gain": pr.gain_for(a, b)}
                      for a, b in ((round(r.uniform(-30, -5), 1), round(r.uniform(-12, 1), 1)) for _ in range(40))]}


if __name__ == "__main__":
    out = HERE / "progress.json"
    new = "{" + ",\n".join(f"{json.dumps(k)}:[\n" + ",\n".join(json.dumps(x, separators=(",", ":"), allow_nan=False) for x in v) + "\n]"
                           for k, v in build().items()) + "}\n"
    if "--check" in sys.argv:
        same = out.read_text() == new
        print("progress.json matches the Python" if same else "progress.json differs from the Python")
        sys.exit(0 if same else 1)
    out.write_text(new)
    print(f"{out}: {len(new)} bytes")
