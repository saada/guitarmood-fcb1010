"""Golden data for blood/learning's screens: what live_bridge.py and progress_bridge.py tell the highway, the player and
the files, message by message. A made-up player loops a made-up tab, and rigd's ears send lines for made-up plucks. No
threads, no audio, no window: the clock and the threads are fakes.

    PYTHONPATH=.:guitarmood/src python blood/golden/learning/make_screens.py [--wait] [--check]      (--wait: wait.json, wait mode by itself)
"""
import json
import random
import sys
import tempfile
import types
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]), str(HERE.parents[2] / "guitarmood/src"), str(HERE)]
from PySide6.QtCore import QCoreApplication  # noqa: E402

app = QCoreApplication([])
from guitarmood import live_bridge as lb  # noqa: E402
from guitarmood import progress_bridge as pb  # noqa: E402
from make_progress import passes_of  # noqa: E402

STATS = ("hit", "early", "late", "wrong", "miss", "streak", "best_streak", "notes", "judged", "accuracy_pct", "score", "mean_ms", "extra")
TICK = 0.025
QUIET = {0: (1, 0.1), 2: (1, 1.0), 6: (1, 1.0)}


class NoThread:
    def __init__(self, *a, **k):
        self.live = False

    def start(self):
        self.live = True

    def is_alive(self):
        return self.live

    def join(self, *_):
        pass


FAKE = types.SimpleNamespace(**{**vars(lb.threading), "Thread": NoThread})


class Player:
    """A record that plays from a to b and round again, unless it's paused."""

    def __init__(self, r, out):
        self.r, self.out, self.pos, self.paused = r, out, 0.0, False

    def alive(self):
        return True

    def position(self):
        return self.seen

    def command(self, *a):
        self.paused = True
        self.out.append({"kind": "pause"})

    def play(self):
        self.paused = False
        self.out.append({"kind": "resume"})

    def move(self, dt, speed, loop):
        was = self.pos
        if not self.paused:
            self.pos += dt * speed
            if self.pos >= loop["b"]:
                self.pos = loop["a"] + self.pos - loop["b"]
        self.seen = None if self.r.random() < 0.01 else round(self.pos + self.r.uniform(-0.002, 0.002), 4)
        return was


def tab_of(r, n, start):
    out, t = [], start
    for k in range(n):
        for c in range(r.choice((1, 1, 1, 2))):
            x = {"id": f"n{len(out)}", "t": round(t + 0.004 * c, 3), "d": 0.2, "midi": r.randint(36, 70), "string": r.randint(1, 7), "fret": r.randint(0, 12)}
            if r.random() < 0.2:
                x["di"] = x["midi"] + r.choice((0, 1))
            if r.random() < 0.05:
                x["string"] = 0
            if r.random() < 0.1:
                x["tech"] = "pm"
            out.append(x)
        t += r.choice((0.25, 0.25, 0.375, 0.5))
    return out, t


def wait_tab():
    """Single notes, chords of two and three, and rests of up to two seconds, by hand."""
    out = []
    for t, *ms in ((12.0, 40), (12.5, 45, 52), (13.0, 47), (14.0, 40, 47, 52), (15.5, 43), (15.75, 45), (16.0, 47, 54), (18.0, 40), (18.5, 40), (19.0, 38, 45, 50)):
        out += [{"id": f"n{len(out) + i}", "t": round(t + 0.004 * i, 3), "d": 0.2, "midi": m, "string": 6 - i, "fret": 5} for i, m in enumerate(ms)]
    return out, 20.0


# what a made-up player does at each note the record stands still at, in turn. Each is a list of (seconds after it stopped, what)
WAITED = [("right", [(0.3, "right")]), ("wrong first", [(0.3, "wrong"), (0.8, "wrong"), (1.3, "right")]), ("another note of the chord", [(0.4, "last")]), ("an octave up", [(0.4, "octave")]),
          ("unheard pitch", [(0.4, None), (1.0, "right")]), ("long silence", [(4.0, "right")]), ("leaves", [(1.0, "leave")]), ("a new speed", [(0.4, "speed"), (0.9, "right")])]


def live_case(seed, waiting=None, seen=None):
    """`waiting`: wait mode from the start, a player who plays only this share of the notes in time, and at a stop does what WAITED says."""
    r = random.Random(seed)
    tabs, loops, grids = {}, [], {}
    for k in range(2):
        tab, end = tab_of(r, 22, 12.0) if waiting is None else wait_tab()
        trusted, shift = r.random() < 0.7 or waiting is not None, r.choice((0, 0, -1, 2))
        retune = r.choice(([], [], [[7, 33]], [[1, 62], [9, 1]]))
        beats = [round(11.0 + 0.5 * i, 3) for i in range(40)] if r.random() < 0.7 else []
        tabs[f"k{k}"] = {"notes": tab, "trusted": trusted, "retune": retune, "shift": shift, "beats": beats, "downbeats": beats[2::4]}
        loops += [{"key": f"k{k}", "bars": None, "a": 11.0, "first": 12.0, "b": end}, {"key": f"k{k}", "bars": [0, 1], "a": 11.0, "first": 12.0, "b": 15.5}]
    out, says = [], []
    clock = types.SimpleNamespace(t=1000.0 + r.random())
    player = Player(r, out)
    pm = types.SimpleNamespace(player=player, now=None, speed=1.0, grids_dir="g", _turn="", fixed_level=seed % 6 == 5, notify=lambda t: out.append({"kind": "say", "text": t}),
                               passes=types.SimpleNamespace(speed_changed=lambda v: out.append({"kind": "spoiled"})), capture=None)
    lb.notes.section_notes = lambda s, **k: {"notes": tabs[s["k"]]["notes"], "source": "file" if tabs[s["k"]]["trusted"] else "auto", "mode": "recorded",
                                             "plan": {"retune": tabs[s["k"]]["retune"]}}
    lb.pc.cached_grid = lambda s, d: {"beats": tabs[s["k"]]["beats"], "downbeats": tabs[s["k"]]["downbeats"]} if tabs[s["k"]]["beats"] else None

    class Worker:
        def __init__(self, sock, speed):
            out.append({"kind": "listen", "text": f"judge {float(speed)!r}\n"})
            self.stdin = types.SimpleNamespace(write=lambda d: out.append({"kind": "unlisten"}) if d == b"Q" else None, close=lambda: None)
            self.stdout = []

        def wait(self, *_):
            return 0
    lb.rig_ears.JudgeWorker = Worker
    lb.threading = FAKE
    folder = Path(tempfile.mkdtemp())
    state = folder / "live-state.json"
    saved = r.choice(({}, {}, {"wait": False, "auto": True, "latency_s_per_speed": 0.031, "levels": {"k0": 3}, "other": [1.5]}))
    if seed in QUIET:
        saved = {"auto": True, "levels": {"k0": 4 if seed < 6 else 5}}
    state.write_text(json.dumps(saved))
    trip = r.choice((None, 27.5))
    live = lb.Live(lambda: pm, lambda: trip, state_path=state, monotonic=lambda: clock.t, ears=lambda: "sock")
    live._ticker = types.SimpleNamespace(start=lambda: None, stop=lambda: None)
    save = live._save_state
    live._save_state = lambda **kw: (save(**kw), out.append({"kind": "save", "text": state.read_text()}))

    def event(kind, e):
        e = dict(e)
        out.append({"kind": kind, "pass": e.pop("pass"), "event": {"kind": "noteJudged" if kind == "judged" else "heard", **e}})
    live.noteJudged.connect(lambda e: event("judged", e))
    live.heard.connect(lambda e: event("extra", e))
    live.passEnded.connect(lambda s: out.append({"kind": "ended", "pass": s["pass"], "end": {"stats": {k: s[k] for k in STATS}, **{k: s[k] for k in ("partial", "level", "latency_ms", "wait")}}}))
    steps, last = [], [None]

    def step(op, **k):
        while not live._q.empty():
            v = live._q.get_nowait()
            if v is not None:
                out.insert(next((i for i, e in enumerate(out) if e["kind"] == "listen"), -1) + 1, {"kind": "tell", "text": f"speed {v[1]!r}\n"})
        st = live._stats
        view = {"listening": live._on, "running": live._running, "level": live._level, "wait": live._wait, "auto": live._auto, "speed": live._speed, "calibrated": live._calibrated,
                "stats": {k: st[k] for k in STATS} if st else None, "latency_ms": live.latencyMs, "shift": live._shift, "trusted": live._pitch == "tab", "loop": live.loop,
                "tab": len(live.notes), "required": sorted(x["id"] for x in live.notes if x["required"])}
        s = {"op": op, "at": clock.t, **k}
        if out:
            s["effects"] = json.loads(json.dumps(out))
        if view != last[0]:
            s["view"] = last[0] = view
        if len(steps) % 8 == 0:
            s["song"] = live.song_time()
        out.clear()
        steps.append(s)
    off, held, since = 0, False, 0
    loop, playing, speed = 0, True, 1.0 if seed in QUIET else r.choice((1.0, 0.8))
    player.pos = 11.0
    live.start()
    step("start")
    base = clock.t - 5.0
    sent, plucks, wait = round((clock.t - base) * lb.lj.SR), [], 0.0
    lag, skill = r.choice((0.0, 0.03, -0.02)), r.choice((0.7, 0.93, 1.0))
    if seed in QUIET:  # short loops nobody touches, so passes end whole, the latency is learned and the level moves
        loop, skill = QUIET[seed]
    stops, stop_at, todo, back = 0, None, [], None
    if waiting is not None:
        skill = waiting
    if seed % 3 == 1 or waiting is not None:
        live.setWait(True)
        step("wait", on=True)
    for k in range(655 if waiting is None else 1600):
        clock.t = round(clock.t + TICK + r.uniform(-0.002, 0.002), 5)
        lp = loops[loop]
        x = 1.0 if seed in QUIET and k < 620 or waiting is not None else r.random()
        if back is not None and clock.t > back:
            back = None
            live.setWait(True)
            step("wait", on=True)
        if not playing and k - off > 15:
            playing = True
        if held and k - since > 12:
            held = False
            live.hold(False)
            step("hold", on=False)
        if x < 0.002:
            loop = r.randrange(4)
            lp, player.pos, player.paused = loops[loop], loops[loop]["a"], player.paused
        elif x < 0.005:
            speed = r.choice((1.0, 0.8, 0.5))
        elif x < 0.006:
            v = r.randint(0, 6)
            live.setLevel(v)
            step("level", level=v, key=lp["key"] if pm.now else None)
        elif x < 0.007:
            v = r.random() < 0.5
            live.setAuto(v)
            step("auto", on=v)
        elif x < 0.008:
            v = seed % 3 == 1 and r.random() < 0.7
            live.setWait(v)
            step("wait", on=v)
        elif x < 0.0095:
            held, since = r.random() < 0.7, k
            live.hold(held)
            step("hold", on=held)
        elif x < 0.010:
            live.finishPass()
            step("finish")
        elif x < 0.0115:
            playing, off = False, k
        elif x < 0.012:
            live.stop()
            step("stop")
            live.start()
            step("start")
        was = player.move(TICK, speed, lp)
        pm.now = {"key": lp["key"], "loop": lp["bars"], "a": lp["a"], "first": lp["first"], "b": lp["b"], "section": {"k": lp["key"], "name": "S", "pitch_st": tabs[lp["key"]]["shift"]}} if playing else None
        pm.speed, pm._turn = speed, "hear" if (k // 300) % 4 == 3 and seed % 2 else ""
        live._clock_tick()
        short = {"on": loop, "pos": player.seen, "speed": speed, "hearing": pm._turn == "hear", "fixed": pm.fixed_level}
        step("tick", **({"playing": {a: v for a, v in short.items() if v not in (None, False) or a == "on"}} if playing else {}))
        t = tabs[lp["key"]]
        for n in t["notes"] if playing and not player.paused else ():
            if was + lag < n["t"] <= player.pos + lag and r.random() < skill:
                m = n.get("di", n["midi"] - t["shift"]) + r.gauss(0, 0.1) + r.choice((0,) * 12 + (12, 12 if skill == 1.0 else 1))
                plucks.append((clock.t + r.gauss(0, 0.012), None if r.random() < 0.08 else round(m, 3)))
        if waiting is not None:
            if live._paused_at is None:
                stop_at = None
            elif stop_at is None:
                name, does = WAITED[(stops + seed) % len(WAITED)]
                stops, stop_at, todo = stops + 1, clock.t, list(does)
                seen.append((name, len(live._passes[-1]["judge"].attacks[live._paused_at]["notes"])))
            while stop_at is not None and todo and clock.t >= stop_at + todo[0][0]:
                what = todo.pop(0)[1]
                if what == "leave":
                    live.setWait(False)
                    step("wait", on=False)
                    back = clock.t + 2.0
                elif what == "speed":
                    speed = 0.8 if speed == 1.0 else 1.0
                else:
                    notes = live._passes[-1]["judge"].attacks[live._paused_at]["notes"]
                    n = notes[-1 if what == "last" else 0]
                    m = n.get("di", n["midi"] - t["shift"])
                    plucks.append((clock.t, None if what is None else m + {"wrong": 1, "octave": 12}.get(what, 0)))
        elif player.paused and live._paused_at is not None:
            wait += TICK
            if wait > 0.3:
                a = live._passes[-1]["judge"].attacks[live._paused_at]
                m = a["notes"][0].get("di", a["notes"][0]["midi"] - t["shift"]) + r.choice((0, 0, 0, 1))
                plucks.append((clock.t, m))
                wait = 0.0
        end = round((clock.t - base) * lb.lj.SR)
        now = [p for p in plucks if p[0] + 0.09 <= clock.t]
        plucks = [p for p in plucks if p not in now]
        msg = {"p": end, **({"cpu": 0.1, "t": clock.t, "drop": 0} if k % 40 == 0 else {}), "c": [end, round(clock.t + abs(r.gauss(0, 0.001)), 6)]}
        if now:
            msg["o"] = [{"i": round((p[0] - base) * lb.lj.SR), "midi": p[1], "db": round(r.uniform(-40, -10), 1), "env": 0.5} for p in sorted(now, key=lambda p: p[0])]
        line = json.dumps(msg, separators=(",", ":"))
        if live._worker is not None and k % 2 == 0 or now:
            live._line(line) if live._worker is not None else None
            step("ears", line=line)
    live.stop()
    step("stop")
    state.unlink(), folder.rmdir()
    return {"tabs": tabs, "saved": json.dumps(saved), "quantum": lb.qr.QUANTUM, "round_trip": trip, "loops": loops, "steps": steps}


def progress_case(seed):
    r = random.Random(900 + seed)
    folder = Path(tempfile.mkdtemp())
    log, day = folder / "practice-log.jsonl", types.SimpleNamespace(d=date(2026, 3, 1))
    pb.date, pb.threading = types.SimpleNamespace(today=lambda: day.d), FAKE
    pb.QTimer = type("T", (), {"__init__": lambda s, *a, interval=0, **k: setattr(s, "ms", interval), "start": lambda s: None, "stop": lambda s: None,
                               "setInterval": lambda s, ms: setattr(s, "ms", ms), "singleShot": staticmethod(lambda *a: None)})
    old = types.SimpleNamespace(n=0)
    pb.progress.pending = lambda *_: [None] * old.n
    rig = types.SimpleNamespace(router=None)
    p = pb.Progress(log, router=lambda: rig.router, scorer=lambda *a: None)
    steps, lines, last = [], [], [None]

    def step(op, **k):
        d = {a: b for a, b in p.data.items() if a != "rule"}
        d["guards"] = [{"kind": g["kind"], "tone": g["tone"], "text": g["text"]} for g in d["guards"]]
        extra = {a: d.pop(a) for a in ("rescoring", "waiting", "guards")}
        view = {"summary": d, **extra, "ms": p._timer.ms}
        s = {"op": op, "today": day.d.isoformat(), "waiting": old.n, **k}
        if view != last[0]:
            s["view"] = last[0] = view
        steps.append(json.loads(json.dumps(s)))
    step("tick", more="")
    ps = passes_of(r, 30, date(2026, 1, 20))
    for k in range(40):
        x, more = r.random(), ""
        old.n = r.choice((old.n, 0, 1, 7))
        if x < 0.35 and ps:
            q = ps.pop(0)
            more = json.dumps({"t": q["t"], "section": q["section"], "name": q["name"], "key": f"r|1.000|{q['section'][1]}0.000", "speed": q["speed"], "loop": q["loop"], "score": q["score"],
                               "clean": q["clean"], "seconds": q["seconds"], "rule": q["rule"], "timing": {"within_25ms": q["timing"]}, "pitch_ok": q["pitch"]}) + "\n"
            with log.open("a") as f:
                f.write(more)
        if x < 0.5:
            p.refresh()
            step("tick", more=more)
        elif x < 0.65:
            v = r.random() < 0.6
            p.setOpen(v)
            step("open", more="", on=v)
        elif x < 0.7:
            day.d = date(2026, 3, 1 + k // 4)
            p.refresh()
            step("tick", more="")
        elif x < 0.9:
            pr = r.choice((None, (False, False, False), (True, False, False), (False, True, False), (False, False, True), (False, False, False)))
            there = r.random() < 0.85
            rig.router = types.SimpleNamespace(practice=pr and types.SimpleNamespace(on=pr[0], recording=lambda: pr[1], _scoring=types.SimpleNamespace(locked=lambda: pr[2]))) if there else None
            was = p._worker
            p.rescore()
            step("rescore", more="", rig=there, practice=pr and list(pr), started=p._worker is not was)
        elif p._worker is not None and p._worker.live:
            p._worker.live = False
            p._after_rescore()
            step("rescored", more="")
    log.unlink(missing_ok=True), folder.rmdir()
    return {"steps": steps}


def build():
    return json.dumps({"live": [live_case(k) for k in range(7)], "progress": [progress_case(k) for k in range(2)]}, separators=(",", ":")) + "\n"


def build_wait():
    seen = []
    made = json.dumps({"live": [live_case(100 + k, share, seen) for k, share in enumerate((0.0, 0.5, 0.8))], "progress": []}, separators=(",", ":")) + "\n"
    return made, seen


if __name__ == "__main__":
    if "--wait" in sys.argv:
        out, (made, seen) = HERE / "wait.json", build_wait()
        if "--check" in sys.argv:
            sys.exit(0 if out.read_text() == made else "wait.json differs from what the Python gives now")
        out.write_text(made)
        from collections import Counter
        print(f"{out}: {len(made)} bytes; stops by what was done and the notes there:", dict(Counter(f"{a}, {b}" for a, b in seen)))
        sys.exit(0)
    out, made = HERE / "screens.json", build()
    if "--check" in sys.argv:
        sys.exit(0 if out.read_text() == made else "screens.json differs from what the Python gives now")
    out.write_text(made)
    print(f"{out}: {len(made)} bytes")
    from collections import Counter
    g = json.loads(made)
    print(Counter(e["kind"] + ":" + (e.get("event") or {}).get("verdict", "") for c in g["live"] for s in c["steps"] for e in s.get("effects", ())), Counter(s["op"] for c in g["progress"] for s in c["steps"]),
          sum(s.get("started", False) for c in g["progress"] for s in c["steps"]))
