"""Golden data for blood/applogic: what guitarmood's plain-logic modules answer today, on made-up inputs only.

    PYTHONPATH=.:guitarmood/src python blood/golden/applogic/make.py          write *.json beside this file
    PYTHONPATH=.:guitarmood/src python blood/golden/applogic/make.py --check  exit 1 if the code answers differently now

Keys are the Python ones in snake_case. A float is compared exactly: both sides do the same IEEE operations.
"""
import json
import random
import re
import sys
import types
from pathlib import Path

from guitarmood import gig, highway

HERE = Path(__file__).resolve().parent
V = ("hit", "early", "late", "wrong", "miss")


def snake(x):
    if isinstance(x, dict):
        return {re.sub(r"(?<=[a-z0-9])([A-Z])", lambda m: "_" + m[1].lower(), str(k)): snake(v) for k, v in x.items()}
    return [snake(v) for v in x] if isinstance(x, (list, tuple)) else x


def events(r, n, t0=0.0, step=0.4, good=0.7):
    out, t = [], t0
    for k in range(n):
        t += r.uniform(0.02, step * 2)
        v = "hit" if r.random() < good else r.choice(V)
        out.append({"id": f"n{k}", "t": t if r.random() < .5 else round(t, 2), "verdict": v,
                    "dt_ms": None if v in ("wrong", "miss") or r.random() < .1 else r.uniform(-60, 60)})
    return out


def bars(r, n):
    t, out = r.uniform(0, 3), []
    for _ in range(n):
        out.append(t)
        t += r.uniform(1.2, 2.4)
    return out


def stats(r):
    s = {}
    if r.random() < .5:
        s = {v: r.randint(0, 30) for v in V}
        if r.random() < .2:
            del s[r.choice(V)]
        s["accuracy_pct"] = r.choice((r.uniform(0, 100), 84.5, 85.5, 95.0, 49.95, 70.25))
    if r.random() < .3:
        s["best_streak"] = r.randint(0, 80)
    if r.random() < .3:
        s["notes"] = r.choice((0, 12, 300))
    return s


def run_cases(r):
    out = []
    for k in range(55):
        ev = events(r, r.choice((0, 1, 5, 30, 70)), good=r.choice((.3, .8, .97, 1.0)))
        bs = bars(r, r.choice((0, 1, 2, 5, 12)))
        end = r.choice((None, 31.23456))
        t, steps = gig.Tally(), []
        for e in ev:
            s = t.add(e)
            steps.append(snake(s))
        st, before = stats(r), r.choice((None, 0, 900, 123456, t.score))
        played = {"song": f"song-{k % 3}", "title": "A Song", "artist": "Nobody", "level": r.randint(1, 6),
                  "speed": r.choice((50, 85, 100)), "source": r.choice(("file", "auto")), "partial": r.random() < .2,
                  "notes": r.choice((None, None, 0, 61))}
        res = gig.end_result(t, st, None if before is None else {"score": before}, {"id": played["song"], "title": "A Song", "artist": "Nobody"},
                             played["level"], played["speed"], played["source"], bs, end, played["notes"], played["partial"])
        out.append({"events": ev, "bars": bs, "end": end, "stats": st, "before": before, "played": played,
                    "want": {"steps": steps, "live": snake(t.live()), "result": snake(res), "lines": gig.end_lines(res)}})
    return out


def records(r, runs):
    tmp = Path(sys.argv[0]).resolve().parent / "no-such-dir" / "records.json"
    rec = gig.Records(tmp)
    rec._write = lambda: None
    kept = []
    gig.time = types.SimpleNamespace(strftime=lambda *a: "2026-01-31T18:00:00", localtime=lambda t: t, time=lambda: 0)
    for c in runs + runs[:100]:
        t = gig.score_events(c["events"])
        p = c["played"]
        res = gig.end_result(t, c["stats"], None, {"id": p["song"]}, p["level"], p["speed"], p["source"], None, None, p["notes"], p["partial"])
        kept.append(rec.offer(res)[0])
    return {"kept": kept, "text": json.dumps(rec.data, indent=1)}


def song_views(r):
    """gig.song_view with STUDIO, NOTES and the tabs replaced by made-up answers."""
    out = []
    import live_levels  # noqa: F401
    sys.modules["guitarmood.notes_bridge"] = types.SimpleNamespace(default_part=lambda s: None)
    for k in range(60):
        tab, t = [], r.uniform(0, 4)
        for i in range(r.choice((0, 1, 3, 40))):
            t += r.choice((0.0, r.uniform(.05, .9)))
            tab.append({"id": f"n{i}", "t": t, "d": r.choice((None, 0.0, r.uniform(0, 1))),
                        "string": r.choice((None, 0, 1, 2, 3, 4, 5, 6, 7)), "fret": r.choice((None, -1, 0, 3, 12))})
        beats = [0.3 + i * .51 + r.gauss(0, .004) for i in range(r.choice((0, 5, 8, 60)))]
        lines = [b + r.gauss(0, .02) for b in beats[r.randrange(4)::4] if r.random() < .5]
        score = [{"t0": 1.9 * i + .1, "t1": 1.9 * (i + 1) + .1, "beats": r.choice((0, 3, 4, 7))} for i in range(r.choice((0, 0, 1, 9)))]
        f = {"seconds": r.choice((0.0, t, t + .4, t + 1.1, 200.0)), "notes": tab, "score": score,
             "shown": r.choice(([], [40, 45, 50, 55, 59, 64], [35, 40, 45, 50, 55, 59, 64])), "first": r.choice((0, 1, 2)),
             "grid_beats": beats, "grid_lines": lines}
        sn = {"notes": tab, "shown": f["shown"] or None, "first": f["first"],
              "score": {"bars": [{"t0": b["t0"], "t1": b["t1"], "ts": [b["beats"], 4]} for b in score]}}
        no = types.SimpleNamespace(is_file=lambda: False)
        gig._repo = lambda sn=sn, f=f: (
            types.SimpleNamespace(fitting_mode=lambda *a: None, section_notes=lambda *a, **kw: sn), None,
            types.SimpleNamespace(record_path=lambda s: Path("x.flac"), meta=lambda p: {"duration": f["seconds"]}, backing_path=lambda *a: no),
            types.SimpleNamespace(_songs_row=lambda s: None, as_recorded=lambda s: {}, song_tuning=lambda s: {"strings": []}, load=lambda s: None))
        gig.song_sound = lambda s: {}
        sys.modules["studio_analysis"] = types.SimpleNamespace(cached_song_grid=lambda s, f=f: {"beats": f["grid_beats"], "bars": f["grid_lines"]})
        v = gig.song_view("made-up")
        want = {k: v[k] for k in ("to", "first_note", "bars", "beats", "tab", "tuning", "status")}
        out.append({"files": f, "want": want, "period": gig.beat_period(v)})
    return out


def gig_words():
    phases = ("list", "countin", "playing", "paused", "done", "elsewhere")
    jobs = [{"phase": p, "action": a, "want": gig.job_of(p, a)} for p in phases for a in (*gig.SW_OF_ACTION, "other")]
    words = []
    for j in (*gig.JOB_WORDS, "unknown"):
        for s in ({}, {"speed": 80, "next_speed": 70, "level": 1}, {"speed": 100, "next_speed": 90, "level": 5}, {"level": 4}):
            w = gig.job_words(j, s)
            words.append({"job": j, "state": s, "want": {"label": w[0], "detail": w[1]}})
    return {"jobs": jobs, "words": words, "group": [{"n": n, "want": gig.group(n)} for n in (0, 7, 999, 1000, 12340, 1234567, -4321)],
            "max_score": [{"n": n, "want": gig.max_score(n)} for n in (0, 9, 10, 24, 25, 49, 50, 51, 800)],
            "next_speed": [{"n": n, "want": gig.next_speed(n)} for n in range(45, 125, 5)],
            "milestones": [n for n in range(0, 401) if gig.milestone(n)]}


def tabs(r):
    out = []
    for k in range(55):
        tab, t = [], r.uniform(0, 2)
        for i in range(r.choice((0, 1, 4, 30))):
            t += r.uniform(.05, .6)
            shape = r.choice(((0,), (0,), (0, 7), (0, 4, 7), (0, 3, 7), (0, 7, 12), (0, 5)))
            top, fret = r.randint(3, 7), r.choice((0, 0, 2, 3, 5, 7, 12))
            for c, _ in enumerate(shape):
                tab.append({"id": f"n{len(tab)}", "t": t + c * r.choice((0, .004, .012, .02)), "d": r.choice((0.0, r.uniform(0, .5))),
                            "string": top - c if r.random() > .04 else 0, "fret": fret + (2 if c else 0) if r.random() > .3 else r.randint(-1, 14),
                            "tech": r.choice(("", "", "bend"))})
        r.shuffle(tab)
        req = None if r.random() < .4 else [n["id"] for n in tab if r.random() < .5]
        bs = bars(r, r.choice((0, 3, 9)))
        beats = sorted([b + d for b in bs for d in (0.0, .0004, .0006, .5, 1.0)])
        midi = highway.tuning(r.choice((None, [38, 43, 48, 53, 57, 62])))["midi"]
        a, b, min_s = r.uniform(0, 3), r.uniform(5, 20), r.choice((0.0, .3))
        gems = highway.lane_notes(tab, req)
        chs = highway.chords(gems)
        nm = highway.named(chs, gems, midi, bs)
        out.append({"tab": tab, "required": req, "bars": bs, "beats": beats, "midi": midi, "a": a, "b": b, "min_s": min_s,
                    "gems": gems, "chords": chs, "named": snake(nm), "spans": highway.hand_spans(gems, min_s=min_s),
                    "grid": highway.grid(bs, beats, a, b)})
    return out


def passes(r):
    out = []
    for k in range(110):
        ev = events(r, r.choice((0, 1, 6, 25, 40)), good=r.choice((.2, .5, .8, .93, 1.0)))
        at = {"speed": r.choice((None, 50, 70, 85, 100)), "level": r.randint(1, 5), "max_level": r.choice((None, 1, 5)), "best": r.choice((None, 0, 80, 100))}
        bs, st = bars(r, r.choice((0, 1, 2, 8))), stats(r)
        best = None if at["best"] is None else {"accuracy": at["best"]}
        out.append({"events": ev, "bars": bs, "at": at, "stats": st, "streaks": dict(zip(("run", "best"), highway.streaks(ev))),
                    "want": highway.pass_result(ev, bs, at["speed"], at["level"], at["max_level"], best, st)})
    return out


def tunings():
    sets = ([], [35, 40, 45, 50, 55, 59, 64], [38, 45, 50, 55, 59, 64], [36, 41, 46, 51, 55, 60], "C G C F A D", "E A D G B E", "Eb Ab Db Gb Bb Eb",
            "D# G# C# F# A# D#", "e a d g b e", "B1 E2 A2 D3 G3 B3 E4", "D")
    return [{"midi": s if isinstance(s, list) else [], "names": s.split() if isinstance(s, str) else [], "want": highway.tuning(s)} for s in sets]


def build():
    r = random.Random(20260131)
    runs = run_cases(r)
    return {"gig.json": {"runs": runs, "records": records(r, runs), "views": song_views(r), "words": gig_words()},
            "highway.json": {"tabs": tabs(r), "passes": passes(r), "tunings": tunings()}}


if __name__ == "__main__":
    stale = []
    for name, data in build().items():
        text = json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n"
        if "--check" not in sys.argv:
            (HERE / name).write_text(text)
        elif (HERE / name).read_text() != text:
            stale.append(name)
    sys.exit(f"changed: {', '.join(stale)}" if stale else 0)
