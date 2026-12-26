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

from datetime import date

from guitarmood import board, drops, gig, highway, retune, session, state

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
             "Program change x, Control change 1, controller 2, value 3", "Program change\t2, program 9 tail", "Control change 3, controller 4, value"]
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
            "retune": [{"st": n, "sysex": retune.sysex(n), "name": retune.name(n)} for n in range(-12, 13)]}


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


def build():
    r = random.Random(20260131)
    runs = run_cases(r)
    return {"gig.json": {"runs": runs, "records": records(r, runs), "views": song_views(r), "words": gig_words()},
            "highway.json": {"tabs": tabs(r), "passes": passes(r), "tunings": tunings()},
            "state.json": state_cases(r), "session.json": session_cases(r), "drops.json": drop_cases(r)}


if __name__ == "__main__":
    stale = []
    for name, data in build().items():
        text = json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n"
        if "--check" not in sys.argv:
            (HERE / name).write_text(text)
        elif (HERE / name).read_text() != text:
            stale.append(name)
    sys.exit(f"changed: {', '.join(stale)}" if stale else 0)
