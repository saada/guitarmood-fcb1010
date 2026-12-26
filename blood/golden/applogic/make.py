"""Golden data for blood/applogic: what guitarmood's plain-logic modules answer today, on made-up inputs only.

    PYTHONPATH=.:guitarmood/src python blood/golden/applogic/make.py          write *.json beside this file
    PYTHONPATH=.:guitarmood/src python blood/golden/applogic/make.py --check  exit 1 if the code answers differently now

Keys are the Python ones in snake_case. A float is compared exactly: both sides do the same IEEE operations.
"""
import copy
import json
import random
import re
import sys
import tempfile
import types
from pathlib import Path

from datetime import date

from guitarmood import board, drops, gear, gig, highway, minigames, onboarding, retune, session, state

import screens  # noqa: E402 - beside this file
import work  # noqa: E402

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
    for k in range(48):
        ev = events(r, r.choice((0, 1, 5, 12, 12, 30, 70)), step=r.choice((.4, 2.0)), good=r.choice((.3, .8, .97, 1.0)))
        bs = bars(r, r.choice((0, 1, 2, 5, 12)))
        end = r.choice((None, 31.23456))
        if k == 0:  # two stretches that cost the same: the earlier, shorter one is the answer
            ev = [{"id": f"n{i}", "t": 2.0 * i + 1, "verdict": v, "dt_ms": None} for i, v in enumerate(("hit", "miss", "hit", "hit", "hit", "hit", "miss", "hit"))]
            bs = [2.0 * i for i in range(9)]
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
    for k in range(46):
        tab, t = [], r.uniform(0, 4)
        for i in range(r.choice((0, 1, 3, 40))):
            t += r.choice((0.0, r.uniform(.05, .9)))
            tab.append({"id": f"n{i}", "t": t, "d": r.choice((None, 0.0, r.uniform(0, 1))),
                        "string": r.choice((None, 0, 1, 2, 3, 4, 5, 6, 7)), "fret": r.choice((None, -1, 0, 3, 12))})
        beats = [0.3 + i * .51 + r.gauss(0, .004) for i in range(r.choice((0, 5, 8, 60)))]
        lines = [b + r.gauss(0, .06) for b in beats[r.randrange(4)::4] if r.random() < .5]
        if k == 45:  # one line just inside the 0.06 s a bar line may be off, for beat 3, and one just outside for beat 2
            beats = [i * .5 for i in range(24)]
            lines = [beats[2] + .058, beats[1] + .062]
        score = [{"t0": 1.9 * i + .1, "t1": 1.9 * (i + 1) + .1, "beats": r.choice((0, 3, 4, 7))} for i in range(0 if k == 45 else r.choice((0, 0, 1, 9)))]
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
    for k in range(36):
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
    for k in range(80):
        ev = events(r, r.choice((0, 1, 6, 25, 40)), good=r.choice((.2, .5, .8, .93, 1.0)))
        at = {"speed": r.choice((None, 50, 70, 85, 100)), "level": r.randint(1, 5), "max_level": r.choice((None, 1, 5)), "best": r.choice((None, 0, 80, 100))}
        bs, st = bars(r, r.choice((0, 1, 2, 8, 20))), stats(r)
        best = None if at["best"] is None else {"accuracy": at["best"]}
        out.append({"events": ev, "bars": bs, "at": at, "stats": st, "streaks": dict(zip(("run", "best"), highway.streaks(ev))),
                    "want": highway.pass_result(ev, bs, at["speed"], at["level"], at["max_level"], best, st)})
    return out


def tunings():
    sets = ([], [35, 40, 45, 50, 55, 59, 64], [38, 45, 50, 55, 59, 64], [36, 41, 46, 51, 55, 60], "C G C F A D", "E A D G B E", "Eb Ab Db Gb Bb Eb",
            "D# G# C# F# A# D#", "e a d g b e", "B1 E2 A2 D3 G3 B3 E4", "D")
    return [{"midi": s if isinstance(s, list) else [], "names": s.split() if isinstance(s, str) else [], "want": highway.tuning(s)} for s in sets]


def state_cases(r):
    lines = [" 28:0   Program change          0, program 12", " 28:0   Control change          0, controller 80, value 127", "",
             " 28:0   Control change         11, controller 7, value 0", "Program change 0", "Program change0, program 3", " 28:0   Note on   0, note 60, velocity 1",
             "Program change 0, program 1, Program change 5, program 6", "Program change x, Control change 1, controller 2, value 3", "Program change\t2, program 9 tail", "Control change 3, controller 4, value"]
    texts = ("MXR Micro Amp, low gain (clean solo lift)", "Plexi (jumped)", "", "A — B", "One - two", "A very long pedal name that never ends anywhere",
             "Exactly twenty-six letters", "Wörter mit Ümläuten überall drin", "abcdefghijklmnopqrstuvwx yz and more")
    jobs = (*state.JOB_WORDS, "something_else")
    words = []
    for _ in range(200):
        p = {"plan": r.choice(("", "ready", "running", "paused", "done")), "drill": r.choice(("", "whole", "drill", "chain")),
             "film": r.choice(("", "armed", *state.FILMING)), "playing": r.random() < .5, "recording": r.random() < .2, "take": r.random() < .4}
        j = r.choice(jobs)
        w = state.job_words(j, p)
        words.append({"job": j, "practice": p, "want": {"label": w[0], "detail": w[1]}})
    views = []
    for _ in range(50):
        n = r.choice((0, 1, 4, 8))
        loops = (None, [0, 0], [1, 3])
        ps = [{"clean": r.random() < .8, "speed": r.choice((.85, .85, .9)), "loop": r.choice((None, None, [1, 3])), "score": r.choice((None, r.uniform(0, 100), 72.5)),
               "best": r.choice(("", "clean")), "bars": [{"hit": r.choice((None, r.random()))} for _ in range(r.choice((n, n, 2)))]} for _ in range(r.choice((0, 1, 5, 9)))]
        weak = [{"bar": b, "miss": r.random(), "ready": r.random() < .7} for b in range(n)] if r.random() < .5 else []
        st = [{"title": f"Step {i}", "mock": r.random() < .3} for i in range(r.choice((0, 3)))]
        f = {"name": "Riff", "hear": r.choice(("", "backing")), "text": "said", "speed": r.choice((None, .85, .925, 1.0)), "loop": r.choice(loops), "bars": n,
             "clean_run": r.choice((0, 2, 3)), "trainer": r.random() < .5, "passes": ps, "weak": weak, "plan": r.choice(("", "ready", "running", "paused")),
             "step": r.choice((0, 1, 5)), "steps": st, "counting": r.random() < .5}
        if len(views) == 0:  # exactly the clean run the trainer asks for: 3 of 3, not 0
            ps = [{"clean": True, "speed": .85, "loop": None, "score": 90.0, "best": "", "bars": []} for _ in range(3)]
            f.update(passes=ps, clean_run=3, trainer=True)
        v = state.learn_view({"name": f["name"], "hear": f["hear"], "text": f["text"],
                              "coach": {"passes": ps, "bars": [0] * n, "loop": f["loop"], "clean_run": f["clean_run"], "weak": {"bars": weak}, "speed": f["speed"], "trainer": f["trainer"]},
                              "plan": {"state": f["plan"], "step": f["step"], "plan": {"steps": st}, "counting": f["counting"]}})
        v = snake({k: x for k, x in v.items() if k not in ("endsAt", "leftS")})
        v["loop_bars"], v["where_words"] = v.pop("loop"), v.pop("where")
        f["loop_bars"] = f.pop("loop")
        f["passes"] = [{("loop_bars" if k == "loop" else k): x for k, x in p.items()} for p in ps]
        views.append({"shorts": f, "want": v})
    dbs = (None, 0.0, -6.0, 3.25, -0.04, -12.35, 0.05, -0.25, 0.35)
    return {"lines": [{"line": x, "want": (lambda e: None if e is None else list(e[1:]))(state.parse(x))} for x in lines],
            "short": [{"text": t, "want": board.short(t, 26)} for t in texts], "volume": [{"db": d, "want": state.volume_readout(d)} for d in dbs],
            "words": words, "views": views, "pedal": [{"bank": b, "want": list((state.pedal_jobs(b) or {}).values())} for b in range(11)],
            "retune": [{"st": n, "sysex": retune.sysex(n), "name": retune.name(n)} for n in range(-12, 13)],
            "lights": lights(), "sheets": sheets()}


def lights():
    """Each LEARN and FILM switch's light, read off RigState.foot, which holds the rule."""
    out = []
    for bank in (8, 9):
        for playing in (False, True):
            for recording in (False, True):
                for film in ("", "armed", *state.FILMING):
                    for drill in ("", "whole", "drill", "chain"):
                        p = {"playing": playing, "recording": recording, "film": film, "drill": drill}
                        rig = types.SimpleNamespace(mode=state.LEARN if bank == 9 else state.FILM, pedal_bank=bank, games_jobs=None, games_words={},
                                                    practice_ctx=p, job_sw=None, bank=0)
                        cells = state.RigState.foot(rig, [{"sw": n} for n in range(1, 6)])["cells"]
                        out.append({"bank": bank, "practice": p, "want": [c["on"] for c in cells]})
    return out


def sheets():
    """retune.write_star on scratch files: the made-up sheets' bytes before and after."""
    head = "preset,level_db,pitch_st,note\n"
    made = (head + "*,0,,all\nA Song,1,2,\n", head + "# a comment, with commas\n\n*\nX,1,,\"a, b\"\n", head + 'A,"q ""x""",,\n *  ,-1.5,3,"say ""hi"", twice"\n*,9,9,9\n',
            head.replace("\n", "\r\n") + "*,0,-4,x\r\nB,,,\r\n", "preset, pitch_st \n*,1", head + "*,1,2,3,4,5\nlast,no,newline,é", head + "A,1,,\n", "preset,level_db\n*,1\n",
            head + '*,1,2,"left open\nB,1,,\n', head + '*,a"b,2,"x"y\n')
    out = []
    for text in made:
        for st in (-12, 0, 5):
            with tempfile.TemporaryDirectory() as d:
                f = Path(d) / "tone.csv"
                f.write_bytes(text.encode())
                try:
                    retune.write_star(st, f)
                    want = f.read_bytes().decode()
                except ValueError:
                    want = None
            out.append({"sheet": text, "st": st, "want": want})
    return out


class Picks:
    """random.Random's place: every choice comes from the one number the step gives."""
    r = 0

    def choice(self, xs):
        k = self.r % len(xs)
        self.r //= len(xs)
        return xs[k]


def arcade_cases(r):
    out = {"hunt": [], "pocket": [], "shapes": [], "syncs": [],
           "names": [{"pc": p, "want": minigames.other_name(p)} for p in range(12)],
           "chords": [{"name": n, "notes": minigames.chord(n)["notes"], "classes": minigames.chord(n)["classes"]}
                      for n in sorted({x for lv in minigames.SHAPE_LEVELS for x in lv} | {"F#", "Dbm7", "G#7", "B7", "Ebm", "Cb"})]}
    strings = [{"n": 3 - k, "name": n, "midi": m} for k, (n, m) in enumerate((("E", 40), ("G", 55), ("B", 59)))]
    base = lambda v: {k: x for k, x in v.items() if k in ("left", "seconds", "score", "combo", "mult", "hits", "misses", "wrong")}  # noqa: E731
    totals = lambda v: {k: x for k, x in v.items() if k in ("score", "hits", "misses", "wrong", "best_combo", "accuracy", "seconds")}  # noqa: E731
    heard = lambda e: {**{k: v for k, v in e.items() if k != "read"}, "guess": e.get("read") == "new"}  # noqa: E731
    for k in range(4):
        g = minigames.Hunt(r.choice((20, 45)), Picks(), {"string": k % 2}, )
        g.strings = strings if k % 2 else []
        now, steps = 100.0, []
        g.rng.r = first = r.randrange(10**6)
        g.begin(now)
        for _ in range(45):
            now = round(now + r.choice((.2, .7, 1.1, 2.9)), 3)
            n = r.randrange(10**6)
            g.rng.r = n
            ev = None
            if r.random() < .75:
                pc = g.target["pc"]
                ev = {"midi": r.choice((pc + 12 * r.randint(3, 6) + r.choice((-.4, .3)),) * 5 + (r.uniform(35, 80), None))}
                if r.random() < .7:
                    ev["pluck_at"] = now - r.choice((.05, .08, 1.5))
            got = g.onset(ev, now) if ev else g.tick(now)
            v = g.view(now)
            t = v["target"]
            steps.append({"now": now, "random": n, "ev": ev, "want": got, "deadline": g.next_deadline(), "row": base(v), "view": {**t, "streak": v["streak"]}})
        res = g.result()
        out["hunt"].append({"seconds": g.seconds, "strings": g.strings, "first": first, "steps": steps, "result": totals(res), "reaction_ms": res["reaction_ms"]})
    for k in range(4):
        g = minigames.Pocket(r.choice((9, 14)), None, None, sync=r.choice((0.0, .012, -.02)))
        g.begin(100.0)
        pos, steps = 0.0, []
        while pos < g.beats[-1]["t"] + 1.2:
            pos = round(pos + r.uniform(.05, .45), 3)
            clock = {"mono": 100 + pos, "pos": None if r.random() < .05 else pos}
            g.clock = lambda c=clock: (c["mono"], c["pos"])
            ev = None
            if r.random() < .7:
                near = min(g.beats, key=lambda b: abs(b["t"] - pos))["t"]
                ev = {"t": near + g.sync + r.choice((r.gauss(0, .02), r.gauss(0, .05), .0225, -.0225, r.uniform(-.3, .3))), "pluck_at": 100 + pos - .1}
                if r.random() < .8:
                    ev["db"] = r.choice((-50.0, -20.0, -21.0, -30.0))
                if r.random() < .8:
                    ev["env"] = r.choice((.1, .5))
            now = 100 + pos
            got = g.onset(ev, now) if ev else g.tick(now)
            v = g.view(now)
            t = v["target"]
            steps.append({"now": now, "clock": clock, "ev": ev, "want": got, "deadline": g.next_deadline(), "row": base(v),
                          "view": {**t, "tight": v["tight"], "sync_ms": v["sync_ms"]}})
        res = g.result()
        out["pocket"].append({"seconds": g.seconds, "sync": g.sync, "beats": g.beats, "steps": steps, "result": totals(res), "sample": g.sync_sample(),
                              "steady": {k: res[k] for k in ("beats", "tight", "extra", "median_ms", "spread_ms", "top_bpm")}})
    for k in range(4):
        g = minigames.Shapes(r.choice((60, 90)), Picks())
        now, steps = 100.0, []
        g.rng.r = first = r.randrange(10**6)
        g.begin(now)
        for _ in range(60):
            now = round(now + r.choice((.2, .7, 1.1, 2.9)), 3)
            n = r.randrange(10**6)
            g.rng.r = n
            ev = None
            if r.random() < .95:
                pc = g.shape["classes"][g.got]
                ev = {"midi": r.choice((pc + 48.2,) * 9 + (g.shape["classes"][0] + 36, r.uniform(35, 80), None))}
                if r.random() < .7:
                    ev["pluck_at"] = now - r.choice((.05, .08, 1.5))
                if r.random() < .3:
                    ev["read"] = "new"
            got = g.onset(ev, now) if ev else g.tick(now)
            v = g.view(now)
            t = v["target"]
            steps.append({"now": now, "random": n, "ev": ev and heard(ev), "want": got, "row": base(v),
                          "view": {"text": t["text"], "notes": [x["n"] for x in t["notes"]], "got": g.got, "sub": t["sub"], "completed": v["completed"], "level": v["level"]}})
        out["shapes"].append({"seconds": g.seconds, "first": first, "steps": steps, "result": totals(g.result())})
    s = minigames.Store(Path("/nonexistent/games.json"))
    s.save = lambda: None
    for _ in range(12):
        v = r.uniform(-.12, .12)
        s.add_sync(v)
        out["syncs"].append({"value": v, "kept": list(s.data["sync"]), "want": s.sync()})
    return out


def gear_cases(r):
    makes = ("Ibanez TS9", "Boss SD-1", "boss ds-1", "SD-10", "ProCo RAT", "Scratch", "Tube Screamer", "TubeScreamer 808", "MXR Distortion+", "Marshall JCM800", "1987 Marshall 1960A",
             "'65 Fender Twin", "Mesa Mark IIC+", "Vox AC30", "Fortin 33", "Peavey 5150", "Hiwatt DR103", "Roland JC-120 2x12", "Made Up", "Germanium treble booster", "Rockman X100", "TC Spark", "")
    ways = ("drive 3 / tone 5 / level 5", "V4 T6 M7 B5", "D0 T6 L10", "3 o'clock", "@ 11 o'clock", "at noon", "40%", "75 %", "dimed", "gain i 6.5", "Volume=7.25", "vol: 12", "bass 5.5k mids 4",
            "Red channel High", "T5. B2", "v-3 t13", "drive 3 drive 9", "presence 2 contour 3 sustain 4 fuzz 5 bias 6 comp 7", "12T6-10", "T12 D12.5", "100% wet", "master10", "mv 0.05", "O4.0", "123 o'clock", "")
    ends = ("", " (full rig)", " (a, b) and more", " — clean", " - bright", "; other", " (G12T-75)", ", V30 1x12")
    labels = sorted({f"{r.choice(makes)}{r.choice((', ', ' ', ' ('))}{r.choice(ways)}{r.choice(ends)}" for _ in range(260)} | set(ways) | set(makes))
    face = lambda f: {{"fullRig": "full_rig", "type": "kind"}.get(k, k): v for k, v in f.items() if k not in ("look", "image")}  # noqa: E731
    out = []
    for text in labels:
        tone = {"bass": r.choice((5.0, 6.5)), "mid": 5.0, "treble": r.choice((5.0, 0.0, 3.25))}
        eq, pre, role = r.choice(([], [0, 0], [1.5, -2.0])), r.random() < .3, r.choice(("boost", "drive"))
        rig = {"tone_params": {"toneBass": tone["bass"], "toneMid": tone["mid"], "toneTreble": tone["treble"]}}
        out.append({"label": text, "role": role, "tone": tone, "eq": eq, "eq_pre": pre, "pedal": face(gear.describe({"role": role, "label": text})),
                    "amp": face(gear.describe({"role": "amp", "label": text}, rig)),
                    "cab": face(gear.describe({"role": "cab", "label": text, "_block": {"eq": eq, "eq_pre": pre}}))})
    nums = [0.0, -0.0, 5.0, 0.05, 7.25, 1 / 3, 99999.95, 123456.0, -18.9, 0.000123456789, 1e5, 9.9999996, 0.1 + 0.2, 12.5, 999999.4] + [r.uniform(-1, 1) * 10 ** r.randint(-2, 5) for _ in range(60)]
    return {"labels": out, "numbers": [{"x": x, "want": f"{x:g}"} for x in nums], "clock": [{"hour": h, "want": gear.clock(h)} for h in range(0, 13)]}


def setup_cases(r):
    """onboarding.steps on made-up homes: every file it looks at is written in a scratch folder."""
    out = []
    ob = onboarding
    for k in range(60):
        lots = r.random()
        n = lambda *xs: r.choice(xs) if r.random() < lots else 0  # noqa: E731, B023
        f = {"rt_limit": r.choice((None, 0, 95, 5000)), "interfaces": r.choice(([], ["Box"], ["Zed", "Box", "Box"])), "songs": n(1, 2, 5), "sections": n(1, 3), "passes": n(1, 4), "cameras": n(1, 2),
             "kept": 0, "takes": n(1, 3), "youtube_signed_in": bool(n(1)), "youtube_secret": bool(n(1)), "phones": n(1, 2), "phone_played": bool(n(1)), "tone3000": bool(n(1)), "rendering": n(1, 2)}
        f["backings"], f["scored"] = min(f["songs"], n(1, 2)), min(f["passes"], n(1, 3))
        f["best"] = float(r.choice((87, 92.5))) if f["scored"] else 0.0
        f["kept"] = 1 if f["takes"] and n(1) else 0
        f["pedal"] = r.choice((None, "guide", "owner", "pressed", "")) if n(1) else None
        f["sound"] = {"in_db": "-18.5", "at": r.choice(("", "2026-01-31 18:00"))} if n(1) else None
        gid = r.choice(("", "made-up", "gone", ob.guitars.REFERENCE))
        cal = r.random() < .6
        voice = r.choice(("", "Voice 1"))
        skipped = [s[0] for s in ob.STEPS if r.random() < .15]
        seen = r.random() < .2
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            p = ob.Paths(fcb=d / "fcb.json", guitars=d / "guitars", records=d / "songs", section=d / "practice" / "section.json", remote_cache=d / "phone", youtube=d / "yt", t3k=d / "t3k.json", shipped=d / "shipped")
            for x in (p.guitars, p.shipped, p.records / "backing", d / "practice/sections", d / "practice/backing-queue", d / "practice/takes", p.remote_cache, p.youtube):
                x.mkdir(parents=True)
            put = lambda q, v: q.write_text(json.dumps(v))  # noqa: E731
            if f["pedal"] is not None:
                put(p.fcb, {"how": f["pedal"]})
            for i in range(f["songs"]):
                (p.records / f"s{i}.flac").touch()
            for i in range(f["backings"]):
                (p.records / "backing" / f"s{i}.guitar.flac").touch()
            for i in range(f["rendering"]):
                put(d / f"practice/backing-queue/{i}.json", {"state": "running"})
            for i in range(f["sections"]):
                put(d / f"practice/sections/{i}.json", {})
            (d / "practice/practice-log.jsonl").write_text("".join(json.dumps({"score": f["best"]} if i < f["scored"] else {}) + "\n" for i in range(f["passes"])))
            put(p.angles, [{}] * f["cameras"])
            for i in range(f["takes"]):
                (d / f"practice/takes/sec/t{i}").mkdir(parents=True)
                put(d / f"practice/takes/sec/t{i}/take.json", {})
            if f["kept"]:
                (d / "practice/takes/sec/keeper").symlink_to("t0")
            if f["youtube_signed_in"]:
                put(p.youtube / "token.json", {})
            if f["youtube_secret"]:
                put(p.youtube / "client_secret.json", {})
            if f["phone_played"]:
                (p.remote_cache / "a.m4a").touch()
            if f["tone3000"]:
                put(p.t3k, {"access_token": "made-up"})
            if gid:
                (p.guitars / "active").write_text(gid)
            if gid and gid != "gone":
                put(p.guitars / f"{gid}.json", {"id": gid, "name": "A Guitar", **({"calibration": {"at": "x"}} if cal else {}), **({"voice": voice} if voice else {})})
            put(d / "onboarding.json", {"skipped": skipped, "seen": seen, **({"heard": {"in_db": -18.5, "at": f["sound"]["at"]}} if f["sound"] else {})})
            ob.rt_limit = lambda f=f: ob.resource.RLIM_INFINITY if f["rt_limit"] is None else f["rt_limit"]
            ob.interfaces = lambda f=f: dict(enumerate(f["interfaces"]))
            g = ob.guitars.resolve(json.loads((p.guitars / f"{gid}.json").read_text())) if gid not in ("", "gone") else {}
            f["guitar"] = {"id": gid, "name": g.get("name", gid), "profile": bool(g), "reference": gid == ob.guitars.REFERENCE, "calibrated": bool(g.get("calibration")), "voice": g.get("voice") or ""}
            rows = ob.steps(p, f["phones"])
            text = {s[0]: s[3:5] for s in ob.STEPS}
            assert all((x["why"], x["how"]) == text[x["id"]] for x in rows)
            out.append({"found": f, "skipped": skipped, "seen": seen, "summary": ob.summary(rows), "first_run": ob.first_run(rows, p),
                        "steps": [snake(x) if k == 0 else {q: x[q] for q in ("id", "done", "skipped", "detail", "action", "label", "next")} for x in rows]})
    return {"whole": out[0]["steps"], "homes": [{**c, "steps": [{q: x[q] for q in ("id", "done", "skipped", "detail", "action", "label", "next")} for x in c["steps"]]} for c in out]}


LEGACY = {"lead": 26, "delay": 24, "mod": 31}


def rig_cases(r):
    """state.RigState on a made-up board: the message, then the whole state after it."""
    Sw, fx = board.Switch, board.fx
    toggles = {6: Sw(6, "toggle", "wah", "Wah"), 7: Sw(7, "toggle", "harmony", "Harmony"), 8: Sw(8, "toggle", "lead", "Lead"), 9: Sw(9, "toggle", "delay", "Delay"), 10: Sw(10, "toggle", "tuner", "Tuner")}
    song = {**toggles, 7: Sw(7, "toggle", "mod", "Flanger"), 9: Sw(9, "toggle", "boost", "Boost")}
    banks = {0: board.Bank(0, "songs", "Songs One", "", {**{n: Sw(n, "song", str(9 + n), f"Song {n}") for n in (1, 2, 3)}, 4: Sw(4, "empty", "", "—"), **toggles}),
             1: board.Bank(1, "scenes", "Scenes", "", {**{k: Sw(k, "scene", n, n.title()) for k, n in enumerate(("rhythm", "solo", "clean", "acoustic", "crunch"), 1)}, **toggles, 7: Sw(7, "toggle", "octaver", "Octaver"), 9: Sw(9, "toggle", "drive", "Drive")},
                           presets={"heavy": 20, "clean": 21, "acoustic": 22, "harmony": 23}),
             2: board.Bank(2, "songs", "Songs Two", "", {1: Sw(1, "song", "30", "Other"), 7: Sw(7, "toggle", "vibe", "Vibe")})}
    rows = {10: toggles, 11: song, 12: toggles, 30: banks[2].switches}
    rows = {pc: {**banks[2 if pc == 30 else 0].switches, **row} for pc, row in rows.items()}
    blocks = {10: (None, True), 11: (False, True), 12: (True, None), 20: (False, False), 30: (True, True)}
    lamp = {pc: [{"delay": bool(pc & 1), "mod": False}, {"delay": True, "mod": bool(pc & 2)}] for pc in blocks}
    songs = {10: (0, 1), 11: (0, 2), 12: (0, 3), 30: (2, 1)}
    out = []
    dbs = [state.qr.fcb_router.volume_db(v) for v in range(128)]
    travel = [state.qr.fcb_router.volume_travel(v) for v in range(128)]
    delay, mod = (fx.params()[f"{w}.on"]["cc"] for w in ("delay", "mod"))
    row = lambda sws: [{"sw": s.sw, "kind": s.kind, "key": s.key, "label": s.label} for _, s in sorted(sws.items())]  # noqa: E731
    for start, whammy in ((0, False), (1, False), (0, True), (1, False)):
        b = types.SimpleNamespace(banks=banks, start_bank=start, start_pc=11, settings={11: 1, 30: 1}, song_pc=songs, heavy_pc={20: 1}, rigs={},
                                  fx={pc: {"scenes": [{"delay": True, "mod": False}] * 2, "legacy": LEGACY} if pc == 12 else {"scenes": lamp[pc], "boost": pc == 11} for pc in blocks}, clean_kind=lambda pc: "acoustic" if pc == 22 else "clean",
                                  switches=lambda bank, pc=None: rows[pc] if songs.get(pc, (None,))[0] == bank else banks[bank].switches,
                                  block_default=lambda pc, t: blocks.get(pc, (None, None))[t == "drive"])
        g = state.RigState(b)
        g.guitar = {"exp_a": "whammy"} if whammy else {}

        def seen():
            return {"bank": g.bank, "heavy_pc": g.heavy_pc, "clean_pc": g.clean_pc, "harmony_pc": g.harmony_pc, "drive": g.drive, "select": g.select, "scene": g.scene or "", "song_sw": g.song_sw,
                    "daw": g.daw, "fx": g.fx.on, "boost_presses": g.flips.get("boost", 0), "drive_presses": g.flips.get("drive", 0), "blocks_known": g.t3k_known, "tuning": g.tuning,  # noqa: B023
                    "exp_a": g.exp[27], "exp_b": g.exp[7], "volume_db": g.volume_db, "last": g.last, "last_sw": g.last_sw, "synced": g.synced, "presses": g.presses, "pedal_bank": g.pedal_bank,  # noqa: B023
                    "job_sw": g.job_sw, "whammy": whammy, "armed": g.whammy["armed"], "bend_st": g.whammy["st"], "dive": g.whammy["dive"], "whammy_raw": g.whammy["raw"],  # noqa: B023
                    "fx_pc": g.fx.pc, "fx_adopted": g.fx.adopted}  # noqa: B023
        first, steps = json.loads(json.dumps(seen())), []
        for k in range(110):
            if k == 60:
                section = {"preset": 11, "lead": True, "params": {"delay.on": True}} if start else {}
                g.adopt({"wah": True, "vibe": True, "tuner": k % 2 == 1, "fx": board.fx.adopted(section)})
                steps.append({"op": "adopt", "args": [11] if section else [], "rig": json.loads(json.dumps(seen()))})
                continue
            if r.random() < .15:
                e = ("addr", r.choice((0, 1, 2, 5, 8, 9)), r.randint(1, 10))
            elif r.random() < .3:
                e = ("pc", r.choice((0, 0, 0, 1, 2, 5)), r.choice((*blocks, 21, 22, 22, 99)))
            else:
                e = ("cc", r.choice((0, 0, 0, 0, 0, 11, 3)), r.choice((7, 20, 21, 22, 23, 24, 25, 26, 27, 28, 31, 92, 80, 81, 81, 105, 106, 107, 116, 110, delay, mod, 50)), r.choice((0, 127, 127, 127, 48, 63, 72, 64)))
                if e[1] == 11 or r.random() < .1:
                    e = ("cc", 11, r.choice((110, delay, mod)), e[3])
            extra = {}
            if r.random() < .25:
                e = r.choice((("volume",), ("whammy",), ("whammy",), ("pb",), ("fx", "lead"), ("fx", "delay"), ("fx", "mod"), ("said",), ("job",), ("went",)))
                if e[0] == "volume":
                    extra = {"db": r.choice((None, 0.0, -6.25)), "raw": r.randint(0, 127)}
                    e = ("volume", extra["raw"], extra["db"])
                elif e[0] == "whammy":
                    extra = {"status": {"mode": whammy, "armed": r.random() < .5, "st": round(r.uniform(-24, 0), 2), "dive": -24.0, "raw": r.randint(0, 127)}}
                    e = ("whammy", *extra["status"].values())
                elif e[0] == "pb":
                    e = ("pb", 0, r.randint(0, 16383))
                    extra = {"raw": e[2]}
                elif e[0] == "fx":
                    extra = {"key": e[1]}
                elif e[0] == "said":
                    e, extra = ("shorts", "Take 2 kept"), {"key": "Take 2 kept"}
                elif e[0] == "job":
                    g.practice_ctx = {"playing": True}
                    extra = {"key": r.choice(("play", "slower", "next", "keep"))}
                    e = ("shorts", "press", extra["key"])
                    extra["press"] = True
                else:
                    extra = {"raw": r.choice((0, 1, 8, 9))}
                    g.went_to(extra["raw"])
                    e = ("went",)
            act = None if e == ("went",) else g.feed(e)
            steps.append({"op": e[0], "args": [] if extra else list(e[1:]), **extra, "action": "" if act is None else f"{act[0]} {int(act[1])}", "boost": g.toggle_on("boost"), "drive": g.toggle_on("drive"), "rig": json.loads(json.dumps(seen()))})
        out.append({"start_bank": start, "whammy": whammy, "first": first, "steps": steps})
    return {"board": {"start_bank": 0, "start_pc": 11, "cc_delay": delay, "cc_mod": mod, "volume_db": dbs, "travel": travel,
                      "banks": [{"number": n, "title": x.title, "scenes": x.kind == "scenes", **{k: x.presets.get(k) for k in ("heavy", "clean", "harmony")}, "switches": row(x.switches)} for n, x in banks.items()],
                      "songs": [{"pc": pc, "bank": bk, "sw": sw, "switches": row(rows[pc]), "settings": pc in (11, 30)} for pc, (bk, sw) in songs.items()],
                      "presets": [{"pc": pc, "boost": bo, "drive": dr, "lead_pedal": pc == 11,
                                   **({"rhythm": {"delay": True}, "lead": {"delay": True}, "legacy": LEGACY} if pc == 12 else {"rhythm": lamp[pc][0], "lead": lamp[pc][1]})} for pc, (bo, dr) in blocks.items()] + [{"pc": 22, "acoustic": True}]},
            "runs": out}


def session_cases(r):
    taps, g, t = [], session.Gesture(), 0.0
    for _ in range(300):
        t += r.choice((.05, .3, .6, .9, 1.4, 2.5))
        taps.append({"t": t, "want": g.tap(t)})
    jobs = []
    for _ in range(25):
        js = [{"id": f"j{i}", "kind": r.choice(("backing", "render")), "state": r.choice(("waiting", "running", "paused", "done", "failed")),
               "at": r.uniform(0, 200), "progress": r.random(), "note": "", "error": r.choice(("", "é" * 150 + "x" * 120)), "name": f"Song {i} · 1"} for i in range(r.choice((0, 1, 6)))]
        studio = types.SimpleNamespace(song=lambda i: {"title": i})
        v = session.jobs_view([dict(j, finished=j["at"]) for j in js], 100.0, studio)
        jobs.append({"jobs": [dict(j, name=session._job_name(j, studio)) for j in js], "want": v})
    session.progress = types.SimpleNamespace(take_gap=lambda ps: [])
    recaps = []
    for _ in range(25):
        ps = [{"section": f"s{r.randrange(4)}", "name": r.choice(("", "Riff", "Solo")), "day": f"2026-01-{r.choice((29, 30, 31)):02}", "speed": r.choice((.7, .85, .9, 1.0)),
               "score": r.uniform(0, 100), "seconds": r.uniform(5, 90), "current": r.random() < .9, "clean": r.random() < .5, "whole": r.random() < .7, "take": r.random() < .2}
              for _ in range(r.choice((0, 3, 25)))]
        if len(recaps) == 0:  # as fast as before is no gain
            ps = [{"section": "s0", "name": "Riff", "day": d, "speed": .85, "score": 90.0, "seconds": 30.0, "current": True, "clean": True, "whole": True, "take": False}
                  for d in ("2026-01-30", "2026-01-31")]
        v = session.practice_recap([dict(p, loop=None if p["whole"] else [0, 1]) for p in ps], date(2026, 1, 31))
        v.pop("gap")
        recaps.append({"passes": ps, "want": v})
    sums = [[r.uniform(-60, 60) for _ in range(r.randint(0, 12))] for _ in range(60)] + [[1e16, 1.0, -1e16]]
    rounds = [(r.uniform(-300, 300), n) for n in (0, 1, 3, 4) for _ in range(20)] + [(x, n) for x in (2.675, 1.005, 0.5, 1.5, 2.5, -0.5, 0.25, 0.0625, 1.0005, 33.33335) for n in (0, 1, 3, 4)]
    return {"taps": taps, "jobs": jobs, "recaps": recaps, "sums": [{"xs": x, "want": sum(x)} for x in sums],
            "rounds": [{"x": x, "digits": n, "want": round(x, n)} for x, n in rounds]}


def event(e):
    return None if e is None else {"rank": 0, "ports": [], "t": 0.0, "count": 1, "clues": [], **{k: v for k, v in e.items() if k not in ("id", "last", "parts", "back")}}


def drop_cases(r):
    watched = {"3-1.1.4.1.2": "Interface", "3-1.1.3": "Pedal cable", "1-2": "Desk mic"}
    hubs = {p: f"Hub {i}" for i, p in enumerate(sorted({a for p in watched for a in drops.ancestors(p)}))}
    says = ("USB disconnect, device number 5", "reset high-speed USB device number 4 using xhci_hcd", "new high-speed USB device number 9 using xhci_hcd",
            "device descriptor read/64, error -71", "device not accepting address 7, error -62", "Product: Thing", "can't set config #1, error -110")
    ports = (*watched, *hubs, "3-1.1.4.4", "3-9.1", "3-1.1.3.2", "2-7")
    kernel = [f"usb {p}: {s}" for p in ports for s in says] + ["usb usb3: root hub lost", "usb 3-1.: USB disconnect", "usb 3: x", "hub 3-1:1.0: USB hub found", " usb 1-2: USB disconnect "]
    pw = ["spa.alsa: hw:USB,0p: (0 suspended) snd_pcm_start: No such device", "spa.alsa: hw:USB: (12) No such file or directory " + "é" * 200, "spa.alsa: front:0p: XRun!",
          "spa.alsa: hw:0: under-run of 12", "mod.rt: xrun", "spa.alsa: hw:: No such device", "spa.alsa: hw:1 ok", ""]
    ctxs = []
    for _ in range(120):
        c = {"quantum": r.choice((0, 64, 128)), "joined": [["obs", r.uniform(0, 3)]] * r.randrange(3), "preset": r.choice((None, {"name": "Lead", "ago": r.uniform(0, 4)})),
             "load": r.choice((None, 20, 70, 95)), "temp": r.choice((None, 60.0, 90.0, 97.5)), "throttled": r.choice((None, False, True)),
             "top": [[r.choice(("ffmpeg", "python3", "chrome")), r.randint(1, 180)] for _ in range(r.randrange(4))], "nodes": ["a", "b", "c", "d"][:r.randrange(5)]}
        if r.random() < .4:
            c.update(quantum=0, joined=[], preset=None, load=None, temp=None, top=[])
        k, q = r.choice(("drop", "silence", "cut", "usb")), r.choice((0, 64))
        want = drops.likely_cause({"kind": k, "detail": "why"}, c, q)
        ctxs.append({"kind": k, "quantum": q, "want": want, "ctx": {**c, "joined": [{"name": n, "ago": a} for n, a in c["joined"]], "top": [{"name": n, "pct": p} for n, p in c["top"]]}})
    logs = []
    for _ in range(6):
        log = drops.DropLog(Path("/nonexistent/drops.jsonl"))
        log._write = log._rewrite = lambda *a: None
        t, evs, at = 1.7e9, [], []
        for _ in range(60):
            t += r.choice((0.0, .0004, .5, 3.0, 5.5, 6.5, 7.0, 19.0, 25.0, r.uniform(0, 30)))
            e = drops.classify_kernel(r.choice(kernel), watched, hubs) or {"kind": r.choice(("drop", "silence")), "title": "Dropout", "detail": "", "key": r.choice(("a", "b")), "clues": r.choice(([], ["x"]))}
            e = {**e, "t": t}
            evs.append(event(e))
            got = log.add(dict(e))
            at.append(None if got is None else log.events.index(got))
        logs.append({"events": evs, "at": at, "want": [{"id": e["id"], "event": event(e), "last": e["last"], "parts": e.get("parts", []), "back": e.get("back")} for e in log.events]})
    pairs = lambda d: [{"port": p, "name": n} for p, n in d.items()]  # noqa: E731
    return {"watched": pairs(watched), "hubs": pairs(hubs), "kernel": [{"msg": m, "want": event(drops.classify_kernel(m, watched, hubs))} for m in kernel],
            "pipewire": [{"msg": m, "want": event(drops.classify_pipewire(m))} for m in pw], "causes": ctxs, "logs": logs}


def view_cases(r):
    """The whole screen (RigState.snapshot) on the repo's own board and presets, at made-up moments."""
    from guitarmood import covers, turns
    covers.uri_for = lambda name: f"cover:{name}" if len(name) % 5 else ""
    shipped = {"hicut.freq": 6000.0, "delay.db": -14.0, "delay.mix": .2, "room.mix": .1}
    turns.defaults = lambda stem, ttl=2.0: shipped
    b = board.Board()
    row = lambda sws: [{"sw": s.sw, "kind": s.kind, "key": s.key, "label": s.label, "detail": s.detail} for _, s in sorted(sws.items())]  # noqa: E731
    presets = []
    for pc, rig in b.rigs.items():
        f = b.fx[pc]
        old = f.get("legacy")
        presets.append({"pc": pc, "acoustic": rig.get("scene") == "acoustic", "boost": b.block_default(pc, "boost"), "drive": b.block_default(pc, "drive"),
                        "rhythm": f["scenes"][0], "lead": f["scenes"][1], "lead_pedal": bool(f.get("boost")), "legacy": old, "boost_label": b.block_label(pc, "boost"),
                        "drive_label": b.block_label(pc, "drive"), "cover": covers.uri_for(rig["name"]), "reference": rig.get("reference", ""),
                        "vibe": {k: v for k, v in b.vibe[pc].items()} if pc in b.vibe else None})
    pm = state.qr.fcb_router
    params = fx_params = board.fx.params()  # noqa: F841
    data = {"start_bank": b.start_bank, "start_pc": b.start_pc, "cc_delay": params["delay.on"]["cc"], "cc_mod": params["mod.on"]["cc"],
            "volume_db": [pm.volume_db(v) for v in range(128)], "travel": [pm.volume_travel(v) for v in range(128)], "presets": presets,
            "banks": [{"number": n, "title": x.title, "scenes": x.kind == "scenes", **{k: x.presets.get(k) for k in ("heavy", "clean", "harmony", "acoustic")},
                       "switches": row(x.switches), "subtitle": x.subtitle, "name": x.name, "tagline": x.tagline, "tempo": str(x.song.get("tempo_bpm") or ""),
                       "scale_note": x.song.get("harmony_scale_note", ""), "scale": x.song.get("harmony_scale", "")} for n, x in b.banks.items()],
            "songs": [{"pc": pc, "bank": bk, "sw": sw, "switches": row(b.switches(bk, pc)), "settings": pc in b.settings} for pc, (bk, sw) in b.song_pc.items()]}
    guitars = [json.loads((HERE.parents[2] / f"rigs/guitars/{n}.json").read_text()) for n in ("jp70", "boden-n27")]
    guitars += [{"id": "made-up", "name": "Sterling Test", "match": {"gain_db": 2.5, "eq_db": [0, 1, 0, 0, -1.5, 0]}, "gate": {"threshold_db": -61.2}, "exp_a": "whammy"}]
    known = ("id", "name", "match", "gate", "exp_a", "voice", "setting")
    runs = []
    # no bank has scene switches today, so a made-up one keeps that half of the state tested
    kinds = list(dict.fromkeys([*state.SCENE_BY_DRIVE.values(), "rhythm", "clean", "acoustic"]))
    stage = board.Bank(0, "scenes", b.banks[0].title, b.banks[0].subtitle, {n + 1: board.Switch(n + 1, "scene", q, q.title(), "made up") for n, q in enumerate(kinds)}, {},
                       {"heavy": b.start_pc, "clean": next(pc for pc, q in b.rigs.items() if q.get("scene") == "clean")})
    stage_data = {"number": 0, "title": stage.title, "scenes": True, "heavy": stage.presets["heavy"], "clean": stage.presets["clean"], "switches": row(stage.switches), "subtitle": stage.subtitle, "name": stage.name, "tagline": stage.tagline,
                     "tempo": "", "scale_note": "", "scale": ""}
    whole = b
    for k in range(10):
        if k == 8:
            b = copy.copy(whole)
            b.banks, b.start_bank = {**whole.banks, 0: stage}, 0
            b.song_pc = {pc: at for pc, at in whole.song_pc.items() if at[0] != 0}  # a scene bank holds no songs
        g = state.RigState(b)
        g.guitar = guitars[k % 3]
        steps = []
        for i in range(16 if k < 6 else 5 if k < 8 else 7):
            x = r.random()
            songs = list(b.song_pc)
            e = ("pc", 0, r.choice(songs + list(b.heavy_pc))) if i % 2 == 0 else \
                ("cc", 0, 81, r.choice((0, 127))) if x < .15 else ("pc", 1, r.choice([pc for pc, q in b.rigs.items() if q.get("scene") in ("clean", "acoustic")])) if x < .3 else \
                ("cc", 11, 110, r.choice((0, 127))) if x < .5 else ("cc", 0, r.choice((20, 21, 22, 23, 25, 28, 92, 80, 27, 7)), r.choice((127, 72, 127))) if x < .85 else \
                ("addr", r.choice((8, 9, 9, 0, 1)), r.randint(1, 5))
            if k > 5 and i < (4 if k < 9 else 0):  # before the first preset
                e = (("addr", 9, 1), ("cc", 0, 7, 90), ("cc", 11, 110, 127), ("cc", 0, 25, 127))[i]
            if (i == 9 and k % 2) or (i == 1 and k > 7):
                e = ("adopt",)
                g.adopt({"wah": True, "vibe": False, "tuner": False})
            else:
                g.feed(e)
            g.practice_ctx = {"playing": r.random() < .5, "plan": r.choice(("", "running", "ready"))}
            gg = {"phase": r.choice(gig.PHASES if hasattr(gig, "PHASES") else ("list", "playing", "paused", "done")), "speed": 80, "next_speed": 70, "level": 2} if r.random() < .3 else None
            g.practice_ctx["gig"] = gg
            words = {"arcade-1": ("GO", "play")}
            g.games_jobs = {1: "arcade-1", 2: "next"} if r.random() < .2 else None
            g.games_words = words
            g.via = r.choice(("pedal", "screen"))
            s = g.snapshot()
            cell = lambda c: {q: v for q, v in c.items() if v not in (None, "")}  # noqa: E731
            step = {"op": e[0], "args": list(e[1:]), "practice": {q: g.practice_ctx[q] for q in ("playing", "plan")}, "gig": gg,
                    "games": [{"job": "arcade-1", "label": "GO", "detail": "play"}, {"job": "next"}] if g.games_jobs else [], "on_screen": g.via == "screen"}
            chain = [{**{q: v for q, v in c.items() if q != "gear"}, "gear": {{"fullRig": "full_rig", "type": "kind"}.get(q, q): v for q, v in {"body": "", "ink": "", **c["gear"]}.items() if q not in ("look", "image")}} for c in json.loads(json.dumps(s["chain"]))]
            for c in chain:
                for kn in c["gear"]["knobs"]:
                    if "def" in kn.get("live", {}):
                        kn["live"]["shipped"] = kn["live"].pop("def")
            nb = lambda x: x and x["number"]  # noqa: E731
            step["want"] = {"mode": s["mode"], "foot": [cell(c) for c in s["foot"]["cells"]], "foot_bank": s["foot"]["bank"], "preset_bank": s["foot"]["presetBank"], "switches": [cell(c) for c in s["switches"]],
                            "facts": s["facts"], "playing": s["playing"], "exp_a": s["expA"], "exp_b": s["expB"], "tuning": s["tuning"], "chain": chain,
                            "cover": s["cover"], "reference": s["reference"], "presses": s["presses"], "last_sw": s["lastSw"], "last": s["last"], "up": nb(s["up"]), "down": nb(s["down"]),
                            "bank": s["bank"], "title": s["title"], "synced": s["synced"], "cards": s["banks"] if i == 5 else []}
            steps.append(step)
        runs.append({"guitar": {q: v for q, v in g.guitar.items() if q in known}, "whammy": g.whammy_mode, "stage": k > 7, "steps": steps})
    b = whole
    knobs = []
    for knob in turns.kb.KNOBS:
        for v in (0.0, .125, .3333, 7.0, 999.4, 1234.5, 380.0):
            knobs.append({"knob": knob, "v": v, "say": turns.say(knob, v), "label": turns.LABEL[knob], "how": turns.how(knob)})
    turned = []
    for pc, rig in b.rigs.items():
        for knob in turns.kb.KNOBS:
            if r.random() < .25 and turns.kb.value(rig, knob) is not None:
                on = {q: r.random() < .5 for q in ("lead", "delay", "mod")}
                v, ch = r.choice((-9.0, .4, 300.0, 5000.0)), r.choice((0, 1))
                msgs = lambda ms: [list(m[1:]) for m in ms]  # noqa: E731
                turned.append({"pc": pc, "knob": knob, "v": v, "channel": ch, "lead": on["lead"], "delay": on["delay"], "mod": on["mod"],
                               "cc": msgs(turns.cc_messages(rig, knob, ch, on)), "preview": msgs(turns.preview_messages(rig, knob, v, ch, rigd=True, tails={}, state=on))})
    slim = lambda rig: {q: v for q, v in rig.items() if q in ("pc", "name", "scene", "left", "right", "fx", "daw", "chorus", "vibe", "tone_params", "instance")}  # noqa: E731
    return ({"board": data, "stage": stage_data, "runs": runs, "shipped": [{"knob": q, "v": v} for q, v in shipped.items()], "knobs": knobs, "turned": turned}, [slim(q) for q in b.rigs.values()])


def suggest_cases(r):
    """suggest.result and suggest.status on made-up job folders."""
    from guitarmood import suggest
    suggest.ROOT = Path(tempfile.mkdtemp(prefix="suggest-golden-"))
    alive = [False]
    suggest.vibe._alive = lambda pid: alive[0]
    base = {"name": "Alpha  Song\n solo", "first_note": 61.5, "end": 92, "bpm": 120, "remove": "guitar+vocals", "confidence": "high", "why": "It starts there. " * 3, "sources": ["https://example.com/a"]}
    twists = [{}, {"first_note": "12.25"}, {"first_note": " 3 "}, {"first_note": "soon"}, {"first_note": None}, {"end": 61.5}, {"end": 61.6}, {"first_note": -0.5}, {"first_note": 0}, {"bpm": None}, {"bpm": 0}, {"bpm": "fast"}, {"bpm": "99.5"},
              {"remove": "drums"}, {"remove": None}, {"why": "é" * 900}, {"why": None}, {"sources": None}, {"sources": [f"u{k}" for k in range(9)]}, {"sources": [1, None, "x"]}, {"sources": 5}, {"sources": ""}, {"name": None}, {"name": 12},
              {"confidence": 0.5}, {"name": "\t Tabs\tand  spaces "}, {"first_note": True}, {"end": 1e9}]
    texts = [json.dumps({**base, **t}, ensure_ascii=k % 2 == 0) for k, t in enumerate(twists)]
    texts += [json.dumps({k: v for k, v in base.items() if k != gone}) for gone in base] + ["", "[]", "3", "{", "null", '"x"']
    ok = json.dumps(base)
    small = '{"first_note": 1, "end": 2}'
    says = [f"Here it is:\n```json\n{ok}\n```\nDone.", f"```\n{small}\n```", f"```json{small}```", f"```json\n{{bad}}\n```\n```json\n{small}\n```", f"no fence {ok} after", f"two {small} and {small}", "nothing", "", f"``` python\n{small}\n```",
            f"```json\n{small}\n", "```json\n{\"first_note\": 1, \"end\": 3, \"why\": {\"a\": 1}}\n```", "} {", f"````json\n{small}\n````", f"```json\n{{x}}\n```\n{small}", f"```json\n{small} \n\n ``` and ```{ok}```"]
    out = {"files": [], "messages": [], "states": []}

    def read(name):
        try:
            return suggest.result(name)
        except AttributeError:  # JSON that is no object raises today: docs/blood-old-bugs.md
            return None
    for k, text in enumerate(texts):
        d = suggest.ROOT / f"f{k}"
        d.mkdir()
        (d / "result.json").write_text(text)
        out["files"].append({"text": text, "want": read(d.name)})
    for k, text in enumerate(says):
        d = suggest.ROOT / f"m{k}"
        d.mkdir()
        (d / "events.jsonl").write_text(json.dumps({"type": "system"}) + "\n" + json.dumps({"type": "result", "result": text}) + "\n")
        out["messages"].append({"text": text, "want": read(d.name)})
    k = 0
    for running in (False, True):
        for text in (None, ok):
            for cancelled in (False, True):
                for err in (None, "", "  boom\n", "x" * 200 + "é" * 200):
                    for events in (False, True):
                        k += 1
                        d = suggest.ROOT / f"s{k}"
                        d.mkdir()
                        (d / "job.json").write_text(json.dumps({"id": d.name, "song": "a", "part": "b", "created": 0, "pid": 1, "cancelled": cancelled}))
                        if text:
                            (d / "result.json").write_text(text)
                        if err is not None:
                            (d / "stderr.log").write_text(err)
                        if events:
                            (d / "events.jsonl").write_text("")
                        alive[0] = running
                        s = suggest.status(d.name)
                        out["states"].append({"alive": running, "proposed": bool(text), "cancelled": cancelled, "stderr": err or "", "started": events, "state": s["state"], "error": s["error"]})
    return out


def doctor_cases(r):
    """doctor.diagnose on made-up facts, and its two readers of tool output."""
    from guitarmood import doctor
    maybe = lambda p, *xs: r.choice(xs) if r.random() < p else None  # noqa: E731
    out = {"verdicts": [], "links": [], "journals": [], "names": []}
    for k in range(300):
        calm = k % 3 == 0  # few faults, so the later rules lead now and then
        bad = .08 if calm else .35
        f = {"engine": r.choice(("live",) * 6 + ("demo", "error", "starting", "stopping", None)), "engine_detail": r.choice(("", "no port..", " rigd: exit 1. ")),
             "rig_running": r.choice((True,) * 5 + (False, None)) if not calm else True, "interface": {} if r.random() < .1 else {"present": r.random() > bad / 2, "name": r.choice(("Scarlett 2i2 USB", "", "Box", "USB", " My  USB ")), "known": r.random() < .5},
             "usb": {"level": r.choice(("ok", "warn", "bad")) if r.random() < bad else "ok", "detail": r.choice(("", "port 3-1 reset"))}, "links": {q: r.random() > bad / 2 for q in ("guitar_in", "out") if r.random() < .9},
             "xruns": maybe(.8, 0, 0, 0, 1, 7), "load": maybe(.8, 12, 60, 89, 90, 97), "quantum": r.choice((0, 64, 128)), "rig_quantum": r.choice((0, 64, 64)), "temp": maybe(.8, 61.5, 70.5, 89.9, 90.0, 94.6, 95.0, 101.2),
             "throttled": r.random() < bad / 2, "top": [(r.choice(("firefox", "pipewire", "python3", "chrome")), r.choice((4, 49, 50, 180))) for _ in range(r.randint(0, 3))],
             "preset": {"level": r.choice(("ok", "ok", "ok", "warn", "off")) if not calm else "ok", "detail": r.choice(("", "Alpha didn't answer"))}, "disk": {"level": r.choice(("ok", "ok", "warn", "bad")) if not calm else "ok", **({"free_gb": r.choice((3.25, 11.0, 0.4, 120.5))} if r.random() < .8 else {})},
             "asked": r.random() < .5, "in_peak": maybe(.8, -12.4, -39.9, -40.0, -59.9, -60.0, -60.1, -0.3, -88.0), "out_db": maybe(.7, -14.5, -70.0, -70.2, -0.2), "silent": r.random() < bad / 2, "silences": r.choice((0, 0, 0, 1, 3)) if not calm else 0,
             "router": maybe(.8, True, True, True, False), "router_detail": r.choice(("", " gone ")), "fcb": maybe(.8, True, True, False)}
        if r.random() < .8:
            f["capture"] = {"found": True, "muted": r.random() < bad / 2, "volume": r.choice((None, 1.0, .1, .0999, .045, .7))} if r.random() < .8 else {"found": False}
        if r.random() < .8:
            f["tuner"] = r.random() < bad / 2
        if r.random() < .8:
            f["volume_db"] = r.choice((0.0, 0.0, -0.4, 1.6, -6.5, -40.0, -40.1, None)) if not calm else -3.2
        if r.random() < .7:
            f["journal"] = r.choice(("", "", "rigd crashed"))
        if k % 6 == 0:  # today's part plays in place of the Blood one
            f["fallback"] = [["host died"], ["host missing"], ["router stopped"], ["router missing"], ["host died", "router stopped"]][k // 6 % 5]
        f = {q: v for q, v in f.items() if v is not None or q == "volume_db"}
        want = doctor.diagnose(f)
        fix = lambda x: {"action_label" if q == "actionLabel" else q: v for q, v in x.items()}  # noqa: E731
        facts = {q: v for q, v in f.items() if q != "volume_db"} | {"top": [{"name": n, "pct": p} for n, p in f["top"]]} | ({"volume": {"db": f["volume_db"]}} if "volume_db" in f else {})
        out["verdicts"].append({"facts": facts, "want": {"top": fix({q: v for q, v in want.items() if q not in ("findings", "checks", "chain")}), "findings": [fix(x) for x in want["findings"]], "checks": want["checks"], "chain": want["chain"]}})
    ports = ("mic:1", "rig:in", "rig:l", "rig:r", "phones:l", "guitarmood-silence:in")
    for _ in range(60):
        pairs = [(r.choice(ports), r.choice(ports)) for _ in range(r.randint(0, 5))]
        out["links"].append({"links": [{"from": a, "to": b} for a, b in pairs], "want": doctor.link_state(pairs, "rig:in", ("rig:l", "rig:r"))})
    lines = ["all fine", "no guitar port linked yet", "can't link a:1 -> b:2 (gone)", "can't link a:1 ->", "can't link  -> x", "can't link " + "p" * 80 + " -> q", "thread 'main' panicked at src/x.rs", "TONE3000 Did not come up in 20 s",
             "rigd.service: Main process exited, code=exited, status=1/FAILURE", "main process exited, code=a b, status=2", "Main Process Exited, code=killed, status=9", "main process exited, code=x, STATUS=9 z", "Failed to load the thing " + "é" * 70, "FAILED TO INSTANTIATE Chorus  ",
             "failed to load ", "failed to loadx y", "can't link one", "failed to instantiate a then failed to load b"]
    for _ in range(80):
        got = [r.choice(lines) for _ in range(r.randint(0, 4))]
        out["journals"].append({"lines": got, "want": doctor.journal_clue(got)})
    out["journals"] += [{"lines": [x], "want": doctor.journal_clue([x])} for x in lines]
    out["names"] = [{"name": n, "want": doctor.short_name(n)} for n in ("Scarlett 2i2 USB", "USB", "", " x USB ", "BoxUSB", "A  USB", "USB USB")]
    return out


def build():
    r = random.Random(20260131)
    runs = run_cases(r)
    old = {"gig.json": {"runs": runs, "records": records(r, runs), "views": song_views(r), "words": gig_words()},
            "highway.json": {"tabs": tabs(r), "passes": passes(r), "tunings": tunings()},
            "state.json": state_cases(r), "session.json": session_cases(r), "drops.json": drop_cases(r), "arcade.json": arcade_cases(r),
            "gear.json": gear_cases(r), "setup.json": setup_cases(r), "rig.json": rig_cases(r)}
    old["view.json"], old["presets.json"] = view_cases(random.Random(1212))
    old["gig_screen.json"] = screens.gig_runs(random.Random(110))
    old["games_screen.json"] = screens.game_runs(random.Random(111), Picks)
    old["suggest.json"] = suggest_cases(random.Random(45))
    old["doctor.json"] = doctor_cases(random.Random(46))
    old["tone_screen.json"] = screens.tone_runs(random.Random(102))
    old["turns.json"] = work.turn_cases(random.Random(90))
    old["tone_work.json"] = work.tone_jobs(random.Random(119))
    old["suggest_jobs.json"] = work.suggest_jobs(random.Random(121))
    old["capture.json"] = {"cases": work.capture_cases(random.Random(47))}
    old["gig_songs.json"] = work.gig_songs(random.Random(116))
    return old


if __name__ == "__main__":
    stale = []
    for name, data in build().items():
        text = json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n"
        if "--check" not in sys.argv:
            (HERE / name).write_text(text)
        elif (HERE / name).read_text() != text:
            stale.append(name)
    sys.exit(f"changed: {', '.join(stale)}" if stale else 0)
