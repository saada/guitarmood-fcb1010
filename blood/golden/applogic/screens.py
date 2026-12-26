"""The three game and tone screens' answers, from the Qt bridges run with fakes: no rig, no player, no files. Each step is
a message, then the state after it and what the bridge asked of the outside, in order. make.py calls gig_runs."""
import json
import os
import sys
import tempfile
import threading
import types
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QCoreApplication  # noqa: E402

from guitarmood import gig, gig_bridge, notes_bridge  # noqa: E402

LOG = []


def app():
    return QCoreApplication.instance() or QCoreApplication([])


class Now(threading.Thread):
    """A thread whose work is done by the time start() returns. GIG's watcher is only noted."""

    def start(self):
        if self.name == "gig-watch":
            LOG.append("watch")
        else:
            self.run()

    def join(self, timeout=None):
        pass


class Timer:
    def setInterval(self, ms):
        self.ms = ms

    def start(self, *a):
        LOG.append(f"count-start {self.ms}")

    def stop(self):
        LOG.append("count-stop")


class Player:
    def __init__(self, record, end, speed, gain):
        LOG.append(f"open {speed:.2f}")
        if Player.broken:
            raise RuntimeError("no mpv")
    broken = False

    def set_speed(self, v):
        LOG.append(f"rate {v:.2f}")

    def play(self):
        LOG.append("play")

    def pause(self):
        LOG.append("pause")

    def close(self):
        LOG.append("close")


SONGS = [{"id": "alpha", "title": "Alpha Song", "artist": "The Makers", "tab": "file"}, {"id": "beta", "title": "Beta", "artist": "", "tab": "auto"},
         {"id": "gamma", "title": "Gamma", "artist": "Nobody", "tab": "none"}]


def gig_runs(r):
    app()
    sys.modules["guitarmood.notes_bridge"] = notes_bridge  # make.py stands something in for it
    fake = types.SimpleNamespace
    gig_bridge.threading = fake(Thread=Now, Lock=threading.Lock, Event=lambda: fake(set=lambda: LOG.append("unwatch"), clear=lambda: None, wait=lambda s: True),
                                current_thread=threading.current_thread)
    real_timer = gig_bridge.QTimer
    gig_bridge.QTimer = type("QTimer", (real_timer,), {"singleShot": staticmethod(lambda ms, fn: LOG.append(f"settle {ms}"))})
    gig_bridge.MpvPlayer = Player
    gig_bridge.cues_on = lambda: True
    gig_bridge.write_grid = lambda view, d: None
    gig.count_in_file = lambda period, d, **k: f"count {period:.4f}"
    gig.song_sound = lambda song: {"sound": "some-preset", "pitch_st": -1} if song == "alpha" else {}
    import history
    import studio
    history.record = lambda *a, **k: LOG.append("tab-history")
    out = []
    for run in range(7):
        now = [100.0]
        level, speed = r.choice(((3, 100), (2, 80), (5, 95)))
        store = Path(tempfile.mkdtemp(prefix="gig-golden-"))
        (store / "records.json").write_text(json.dumps({"version": 1, "records": {}, "runs": [], "prefs": {"level": level, "speed": speed}}))
        songs_fail, view = [False], {}

        def songs(records, pct):
            LOG.append(f"songs {pct}")
            if songs_fail[0]:
                raise OSError("disk")
            return [dict(c) for c in SONGS]
        feed = fake(hold=lambda on: LOG.append(f"hold {int(on)}"), finishPass=lambda: LOG.append("finish"))
        g = gig_bridge.Gig(live=feed, store=store, songs_loader=songs, view_loader=lambda song, pct: json.loads(json.dumps(view)), clock=lambda: now[0], act=lambda a, x: LOG.append(f"{a} {x}"),
                           stop_learn=lambda: LOG.append("stop-learn"), sound=lambda s, p, n: LOG.append(f"sound {s} {p}"), play_sound=lambda n: LOG.append(f"cue {n}"), count_sound=lambda d, n: LOG.append(n),
                           tab_tool=lambda *a: tool(a))
        g._countTimer = Timer()
        g._gain = lambda v: 0.0
        g._transcribe = lambda s, p, v: v
        g._attach_feed = lambda: LOG.append("attach")
        g._detach_feed = lambda: LOG.append("detach")
        g.records._write = lambda: LOG.append("write")
        g.hwy = fake(view=None, compute=lambda v, lv: ({"level": lv},), adopt=lambda v, b: setattr(g.hwy, "view", {"required": v["required"]}), _saved={}, set_speed=lambda v: None, load=None)  # noqa: B023
        pending = {}

        def tool(args):
            LOG.append(" ".join(str(a) for a in args))  # noqa: B023
            got = pending["got"]  # noqa: B023
            if isinstance(got, str):
                raise RuntimeError(got)
            return got
        steps = []

        def seen():
            s = g._state()  # noqa: B023
            rec, res, step = s["record"], s["result"], s["run"]["step"]
            return {"phase": s["phase"], "song": s["song"], "index": s["index"], "level": s["level"], "speed": s["speed"], "slowest": s["slowest"], "source": s["source"], "status": s["status"], "next_speed": s["nextSpeed"],
                    "record": rec.get("score"), "score": s["run"]["score"], "streak": s["run"]["streak"], "total": s["run"]["total"], "count": s["run"]["count"] if s["phase"] == "countin" else 0, "step": step or None, "run": s["run"]["runNo"],
                    "stars": res.get("stars"), "new_record": bool(res.get("newRecord")), "first_record": bool(res.get("firstRecord")), "lines": s["lines"], "jobs": [s["jobs"].get(str(k), "") for k in range(1, 6)], "busy": s["busy"],
                    "tab_busy": s["tabBusy"], "picker": s["picker"] and {**{k: s["picker"][k] for k in ("song", "file", "title", "pick")}, "tracks": s["picker"]["tracks"]}, "foot": g.foot_ctx(), "songs": s["songCount"], "beat": s["run"]["beat"]}  # noqa: B023

        def step(op, fn, **arg):
            LOG.clear()
            if fn is not None:
                fn()
            app().processEvents()
            steps.append({"op": op, **arg, "did": list(LOG), "want": seen()})  # noqa: B023
        real = [d for d in (g._pass_ended,)][0]
        step("shown", lambda: g.setShown(True), n=1)
        for i in range(150):
            now[0] += r.choice((0.01, 0.5, 1.2345))
            running = g._phase in gig_bridge.RUNNING
            ops = ["count"] * 9 + ["level", "speed", "nudge", "cycle", "job", "pedal", "job"] if g._phase == "countin" else \
                  ["judged"] * 20 + ["pause", "speed", "toggle", "job", "pedal", "ended", "ended", "ended", "restart", "count", "start", "level", "select"] if running and g._phase == "playing" and not g._ending else \
                  ["settled"] * 5 + ["passed", "judged", "ended", "speed"] if g._ending and running else \
                  ["resume", "toggle", "job", "ended", "restart", "quit", "pedal", "shown", "resume"] if g._phase == "paused" else \
                  ["practice", "practice", "practice", "start", "start", "back", "next", "level", "speed", "job", "pedal", "shown", "count"] if g._phase == "done" else \
                  ["start", "start", "start", "start", "practice", "back", "select", "next", "prev", "level", "speed", "nudge", "cycle", "job", "pedal", "refresh", "shown", "import", "track", "cancel", "badfile", "settled", "judged", "pause", "say", "quit"]
            op = r.choice(ops)
            if op == "shown":
                on = r.random() < .6
                step(op, lambda: g.setShown(on), n=int(on))
            elif op == "refresh":
                songs_fail[0] = r.random() < .3
                step(op, g.refresh, fail=songs_fail[0])
                songs_fail[0] = False
            elif op == "select":
                k = r.choice(("alpha", "beta", "gamma", "nope"))
                step(op, lambda: g.select(k), key=k)
            elif op in ("next", "prev", "cycle", "pause", "resume", "toggle", "restart", "back", "cancel"):
                view.clear()
                view.update(make_view(r, g._song))
                step(op, {"next": g.nextSong, "prev": g.prevSong, "cycle": g.cycleSpeed, "pause": g.pause, "resume": g.resume, "toggle": g.togglePause, "restart": g.restart, "back": g.back, "cancel": g.cancelImport}[op], view=dict(view))
            elif op == "quit":
                step(op, g.quit)
            elif op in ("level", "speed", "nudge"):
                n = r.randint(0, 7) if op == "level" else r.choice((30, 52, 53, 90, 97, 100, 110, 140)) if op == "speed" else r.choice((-1, 1, -4))
                step(op, lambda: {"level": g.setLevel, "speed": g.setSpeed, "nudge": g.nudgeSpeed}[op](n), n=n)
            elif op in ("start", "job"):
                view.clear()
                view.update(make_view(r, g._song))
                Player.broken = op == "start" and r.random() < .08
                k = "start" if op == "start" else r.choice([*gig.JOB_WORDS, "nothing"])
                if k == "practise":
                    k = "gig:nothing"
                step(op, lambda: g.start() if op == "start" else g.job(r.choice(("", "gig:")) + k), key=k, view=dict(view), fail=Player.broken)
                Player.broken = False
            elif op == "pedal":
                k = r.choice(("play", "slower", "faster", "drill-cycle", "next", "hear-last"))
                g._pedalJob.disconnect()
                got = []
                g._pedalJob.connect(got.append)
                said = g.pedal(k)
                app().processEvents()
                step(op, None, key=k, said=said, job=got[0] if got else "")
            elif op == "count":
                step(op, g._count_tick)
            elif op == "judged":
                e = {"t": round(r.uniform(0, 24), 3), "verdict": r.choice(("hit",) * 14 + ("early", "late", "wrong", "miss"))}
                step(op, lambda: g._judged(e), note=e, now=now[0])
            elif op == "passed":
                t = g._tally.counts
                e = {**t, "accuracy_pct": 91.5, "best_streak": 12, "notes": 40}
                step(op, lambda: real(e), stats=e)
            elif op == "ended":
                step(op, g._song_end)
            elif op == "settled":
                step(op, g._final)
            elif op == "practice":
                have = [{"id": "s1", "first_note": r.uniform(0, 12), "end": r.uniform(12, 24)} for _ in range(2)]
                have.append({"id": "whole", "first_note": 0.0, "end": 24.0})
                bad = r.random() < .2

                def save(song, name, t0, t1, bpm=None):
                    LOG.append(f"save {song} {name} {t0:.3f} {t1:.3f} {bpm:.3f}")
                    if bad:  # noqa: B023
                        raise ValueError("too short")
                    return {"id": "new"}
                studio.sections_of = lambda song: [{**x, "cue": 0.0} for x in have]  # noqa: B023
                studio.save_section = save
                step(op, g.practise, sections=have, fail=bad)
            elif op == "say":
                step(op, lambda: g._set_status("Heard you"), key="Heard you")
            elif op in ("import", "badfile"):
                name = "/tmp/My Song.v2.GP5" if op == "import" else "/tmp/notes.txt"
                tracks = [{"index": k, "name": f"Guitar {k}", "notes": r.choice((0, 0, 120))} for k in range(3)]
                pending["got"] = "bad header" if r.random() < .2 else {"title": r.choice(("", "Titled")), "tracks": tracks, "pick": 1}
                first = pending["got"]
                laid = {"track_name": r.choice(("", "Lead")), "track": 2, "tuning": "E standard", "played": 88}
                base = tool

                def both(args, first=first, laid=laid):
                    pending["got"] = first if args[0] == "tracks" else laid  # noqa: B023
                    return base(args)  # noqa: B023
                g.tab_tool = lambda *a: both(a)  # noqa: B023
                step(op, lambda: (g.importTab(name), app().processEvents(), app().processEvents()), key=name, tabs=first if isinstance(first, dict) else None, laid=laid)
            elif op == "track":
                k = r.choice((-1, 0, 1, 2))
                step(op, lambda: (g.chooseTrack(k), app().processEvents()), n=k, laid=laid if g._picker else None)
        if run == 0:  # a second file, a track, a song chosen, while the first file is still read
            held = []
            gig_bridge.threading.Thread = lambda target, **k: types.SimpleNamespace(start=lambda: held.append(target))
            answer = {"title": "Slow file", "tracks": [{"index": 0, "name": "A", "notes": 5}, {"index": 3, "name": "B", "notes": 9}], "pick": 0}
            g.tab_tool = lambda *a: LOG.append(" ".join(str(x) for x in a)) or answer
            step("quit", g.quit)
            step("select", lambda: g.select("beta"), key="beta")
            step("import", lambda: g.importTab("/tmp/one.gp"), key="/tmp/one.gp", held=True)
            for op, fn, key in (("import", lambda: g.importTab("/tmp/two.gp5"), "/tmp/two.gp5"), ("badfile", lambda: g.importTab("/tmp/notes.txt"), "/tmp/notes.txt")):
                step(op, fn, key=key, held=True)
            step("track", lambda: g.chooseTrack(0), n=0, held=True)
            step("read", lambda: held.pop(0)(), key="/tmp/one.gp", tabs=answer)
            step("track", lambda: g.chooseTrack(3), n=3, held=True)
            step("import", lambda: g.importTab("/tmp/two.gp5"), key="/tmp/two.gp5", held=True)
            gig_bridge.threading.Thread = Now
        out.append({"level": level, "speed": speed, "steps": steps})
    return {"songs": SONGS, "runs": out}


def make_view(r, song):
    """A made-up song: 12 bars of 2 s at 120 BPM, as gig.song_view gives them."""
    return {"song": song or "alpha", "id": f"gig-{song}", "title": song.title(), "artist": "", "record": "r.flac", "backing": r.choice((None, "b.flac")), "tab": {"notes": []} if song != "gamma" and r.random() < .95 else None,
            "source": "file" if song == "alpha" else "auto", "status": "" if r.random() < .5 else "No notes in it", "section": {"end": 24.0}, "beats": [round(k * r.choice((.5, .5)), 3) for k in range(49)], "bars": [k * 2.0 for k in range(13)],
            "first_note": 2.0, "to": 24.0, "required": r.choice((0, 40, 44))}


def game_runs(r, picks):
    """minigames_bridge.Games with a fake ear, a fake click and a store in memory."""
    from guitarmood import minigames as mg
    from guitarmood import minigames_bridge as mb
    app()
    mb.cues_on = lambda: True
    mb.live_bridge.default_latency = lambda *a: mb.live_bridge.ONSET_BIAS  # so a note's place on the click is the click's own
    mg.write_wav = lambda path, x: None
    mg.click_track = lambda beats: None
    out = []
    for run in range(8):
        now, click = [1000.0], [None]
        store = mg.Store(Path("/nonexistent/games.json"))
        store.save = lambda: LOG.append("save")
        broken = {"ear": False, "click": False}

        def ear(on_note, pitch):
            LOG.append(f"listen {pitch}")  # noqa: B023

            def start():
                if broken["ear"]:  # noqa: B023
                    raise RuntimeError("no guitar")
            return types.SimpleNamespace(start=start, stop=lambda: LOG.append("deaf"))

        def met(wav, seconds):
            def start():
                LOG.append("click")
                if broken["click"]:  # noqa: B023
                    raise RuntimeError("no mpv")
                click[0] = 0.0  # noqa: B023
            return types.SimpleNamespace(start=start, stop=lambda: LOG.append("click-off"), position=lambda at=None: click[0])  # noqa: B023
        g = mb.Games(store=store, ear=ear, metronome=met, cues=lambda n: LOG.append(f"cue {n}"), monotonic=lambda: now[0], rng=picks())  # noqa: B023
        g._tuning = lambda: "B E A D G B E"
        g._counter = types.SimpleNamespace(start=lambda: LOG.append("count-start"), stop=lambda: None)
        g._deadline = types.SimpleNamespace(start=lambda ms: LOG.append(f"tick-in {ms}"), stop=lambda: LOG.append("tick-off"))
        flashes = []
        g.verdict.connect(lambda e: flashes.append(dict(e)))  # noqa: B023
        g.quit.connect(lambda: LOG.append("quit"))
        steps = []
        g.setShown(True)
        for i in range(170):
            dt = r.choice((.05, .3, .9, 1.4))
            now[0] = round(now[0] + dt, 3)
            if click[0] is not None:
                click[0] = round(click[0] + dt, 3)
            LOG.clear()
            flashes.clear()
            n = r.randrange(10**6)
            g._rng.r = n
            broken.update(ear=r.random() < .06, click=r.random() < .1)
            op = r.choice(["count"] * 8 + ["go", "stop", "press"] if g._phase == "count" else ["note"] * 14 + ["tick"] * 6 + ["go", "press", "next"] + ["stop", "back", "shown", "late"] * (i % 3 == 0) if g._phase == "round" else
                          ["go", "go", "go", "go", "pick", "pick", "next", "prev", "string", "back", "press", "shown", "tick", "note", "stop"])
            arg = {"n": 0, "key": "", "note": None}
            if op in ("go", "next", "prev", "stop", "back"):
                left = getattr(g, op)()
                if op == "back" and left is False:
                    LOG.append("quit")
            elif op == "count":
                g._count_tick()
            elif op == "pick":
                arg["key"] = r.choice(mg.IDS)
                g.pick(arg["key"])
            elif op == "string":
                arg["n"] = r.randint(0, 1)
                g.setOption("string", bool(arg["n"]))
            elif op == "shown":
                arg["n"] = r.randint(0, 1)
                g.setShown(bool(arg["n"]))
            elif op == "press":
                arg["key"] = r.choice(("game-go", "game-next", "game-prev", "game-stop", "game-quit", "other"))
                g.press(arg["key"])
            elif op == "tick":
                g._tick()
            elif op == "late":  # the round's end
                now[0] = round(now[0] + 80, 3)
                if click[0] is not None:
                    click[0] += 80
                g._tick()
            elif op == "note":
                ev = {"midi": round(r.uniform(35, 80), 2), "pluck_at": now[0] - r.choice((.05, .08)), "db": -20.0, "env": .5, "read": "yin", "arrival": now[0]}
                rd = g._round
                if rd is not None and rd.kind == "hunt" and rd.target and r.random() < .8:
                    ev["midi"] = rd.target["pc"] + 48.2 + (rd.target["string"]["midi"] // 12 * 12 - 36 if rd.target.get("string") else 0)
                if rd is not None and rd.kind == "shapes" and rd.shape and rd.got < len(rd.shape["classes"]) and r.random() < .9:
                    ev["midi"] = rd.shape["classes"][rd.got] + 48.2
                if rd is not None and rd.kind == "pocket" and click[0] is not None:
                    near = min(rd.beats, key=lambda b: abs(b["t"] - click[0]))["t"]  # noqa: B023
                    if near >= click[0] - .3 and r.random() < .8:
                        d = near + r.gauss(0, .02) - click[0]
                        now[0], click[0] = now[0] + d, near + (click[0] + d - near)
                        ev["pluck_at"] = now[0] - .05
                arg["note"] = {k: ev[k] for k in ("midi", "pluck_at", "db", "env")} | ({"t": click[0] + mb.live_bridge.ONSET_BIAS - mb.live_bridge.ONSET_BIAS} if click[0] is not None and g._game == "pocket" else {})
                g._note(ev)
            app().processEvents()
            s = g.state
            e = s["end"]
            if g._met is None:
                was, click[0] = click[0], None
            else:
                was = click[0]
            steps.append({"op": op, **arg, "mono": now[0], "click": was, "random": n, "no_ear": broken["ear"], "no_click": broken["click"], "did": list(LOG),
                          "flashes": [{k: v for k, v in f.items() if k in ("kind", "at", "latency_ms", "text", "played", "points", "mult", "reaction_ms", "dt_ms", "beat", "index", "seconds")} for f in flashes],
                          "want": {"shown": s["shown"], "phase": s["phase"], "game": s["game"], "count": s["count"] if s["phase"] == "count" else 0, "listening": s["listening"], "error": s["error"], "string": s["options"]["string"], "best": s["best"],
                                   "bests": [c["best"] for c in s["games"]], "jobs": [[j["label"], j["detail"]] for j in s["pedal"]["jobs"]], "lines": e["lines"] if e else [], "new_best": bool(e and e["newBest"]), "latency_ms": e and e["latency_ms"],
                                   "before": e["before"] if e else 0, "score": e["score"] if e else 0, "sync": list(store.data["sync"])}})
        out.append({"steps": steps})
    return {"strings": mg.open_strings("B E A D G B E"), "names": [{**{k: x[k] for k in ("id", "name", "rule", "short")}, "seconds": x["seconds"]} for x in mg.GAMES], "runs": out}


def tone_runs(r):
    """tone_bridge.ToneBridge with its worker asleep: the jobs it queues, and its state after made-up answers."""
    from guitarmood import tone_bridge as tb
    app()
    presets = [{"stem": k, "name": k.title(), "pc": n, "channel": n % 2} for n, k in enumerate(("alpha", "beta", "gamma"), 11)]
    real, tb.threading = threading, types.SimpleNamespace(Lock=threading.Lock, Condition=threading.Condition, Thread=lambda **k: types.SimpleNamespace(start=lambda: None, join=lambda s: None))
    tb.ab_marker = lambda: Path("/nonexistent/ab.json")
    runs = []
    for run in range(5):
        play, live, can = [None], [(False, "display only")], [set()]
        hist = types.SimpleNamespace(undo=lambda i: LOG.append(f"undo {i}"), refresh=lambda: LOG.append("history"))
        g = tb.ToneBridge(playing=lambda: play[0], live=lambda: live[0], hist=hist)  # noqa: B023
        g._undoable = lambda stem: {"id": stem} if stem in can[0] else None  # noqa: B023
        g._changes = lambda stem: []
        g._poll = types.SimpleNamespace(start=lambda: None, stop=lambda: None)
        steps, working = [], None
        for i in range(140):
            LOG.clear()
            op = r.choice(("sound", "sound", "say", "say", "say", "a", "a", "b", "toggle", "reset", "undo", "undone", "shown", "shown") + ("work",) * 14)
            if i == 0:
                op = "shown"
            arg = {}
            if op == "sound":
                play[0] = r.choice((*presets, presets[0], presets[0], None))
                live[0] = r.choice(((True, ""),) * 5 + ((False, "The rig is off"),))
                can[0] = {p["stem"] for p in presets if r.random() < .5}
                if g._shown:
                    g.follow()
                g._publish()
                arg = {"playing": play[0], "live": live[0][0], "key": live[0][1], "undoable": sorted(can[0])}
            elif op == "shown":
                arg = {"on": i == 0 or r.random() < .75}
                g.setShown(arg["on"])
            elif op == "say":
                arg = {"key": r.choice(("brighter", "less fizz"))}
                g.say(arg["key"])
            elif op in ("a", "b"):
                g.ab(op)
            elif op == "toggle":
                g.toggleAB()
            elif op == "reset":
                g.reset()
            elif op == "undo":
                g.undoLast()
            elif op == "undone":
                arg = {"key": r.choice(presets)["stem"]}
                g.after_undo({"stem": arg["key"]})
            elif op == "work":
                if not g._jobs:
                    continue
                working = g._jobs.pop(0)
                kind = working[0]
                stem = working[1]["stem"] if isinstance(working[1], dict) else working[1]
                shape = [{"col": "eq_8k", "at": round(r.random(), 4)}] if r.random() < .8 else []
                if kind == "words":
                    words = [{"word": "brighter", "why": "w", "does": "8k +1", "ok": r.random() < .7, "reason": "", "diff": [], "to": []}]
                    arg = {"words": words, "shipped": r.choice((True, False, None)), "shape": shape}
                    g._on_done({"kind": "words", "stem": stem, **{k: v for k, v in arg.items()}})
                elif r.random() < .12:
                    arg = {"fail": "it broke"}
                    g._on_done({"kind": kind, "error": "it broke"})
                else:
                    based, kept = kind in ("word", "reset") and r.random() < .9, kind in ("word", "reset") and r.random() < .8
                    if based:
                        g._base.setdefault(stem, {})
                    sent = r.choice((None, 34.5, 120.0))
                    last = {"word": "brighter", "how": r.choice(("cc", "reload")), "notes": r.choice(([], ["not built yet"]))}
                    arg = {"heard": {**last, "ms": sent}, "shape": shape, "based": based, "kept": kept}
                    g._on_done({"kind": kind, "stem": stem, **last, "diff": [], "ms": {"sent": sent} if sent else None, "shape": shape, **({"entry": "e"} if kept else {})})
            app().processEvents()
            s = g._state
            jobs = []
            for j in g._jobs:
                on = j[1]["stem"] if isinstance(j[1], dict) else j[1]
                jobs.append(" ".join([j[0], on] + ([j[2]] if j[0] in ("word", "ab") else [])))
            last = s["last"]
            steps.append({"op": op, **arg, "did": list(LOG), "want": {"stem": s["stem"], "name": s["name"], "shown": s["shown"], "words": s["words"], "shape": s["shape"], "busy": s["busy"], "error": s["error"], "ab_ok": s["ab"]["ok"], "ab_on": s["ab"]["on"], "shipped": s["shipped"],
                                                                "can_undo": s["canUndo"], "word": last.get("word") or "", "how": last.get("how") or "", "notes": last.get("notes") or [], "jobs": jobs}})
        runs.append({"steps": steps})
        g._jobs.clear()
    tb.threading = real
    values, steps = [], []
    for col in (*tb.COLUMN_WORDS, "echo_mix"):
        for v in (0.0, -1.5, 3.0, 24.0, -30.0, 999.0, 1000.0, 6500.0, 20000.0, 55.5, [1.0, 2.5], [None, 4.0], None):
            vs = v if isinstance(v, list) else [v]
            values.append({"col": col, "values": vs, "say": tb.say_value(col, v), "at": tb.fader(col, v)})
        for v in (1.5, -1.0, 1000.0, -2500.0, 40.0):
            steps.append({"col": col, "step": v, "say": tb.does([(col, v)])})
    says = ["tone.csv line 2 (x), column verb_db: this preset has no verb block to set", "x: 40 is out of range", "no colon", "a: b: c", ""]
    return {"runs": runs, "values": values, "steps": steps, "errors": [{"name": x, "want": tb.plain_tone_error(ValueError(x))} for x in says]}
