"""Golden data for the rest of blood/learning's screens: metronome_bridge.py, session_bridge.py, doctor_bridge.py and
notes_bridge.py, message by message, and what practice.py's player starts. The clock, the threads, the player and every
process are fakes, and the songs are made up.

    PYTHONPATH=.:guitarmood/src python blood/golden/learning/make_bridges.py [--check]
"""
import json
import random
import sys
import tempfile
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]), str(HERE.parents[2] / "guitarmood/src"), str(HERE)]
from PySide6.QtCore import QCoreApplication  # noqa: E402

app = QCoreApplication([])
import metronome  # noqa: E402
import practice_coach as pc  # noqa: E402
from guitarmood import metronome_bridge as mb  # noqa: E402
from guitarmood import session_bridge as sb  # noqa: E402


class Clock:
    def __init__(self, t=100.0):
        self.t = t

    def monotonic(self):
        return self.t


# ---------------------------------------------------------------- the metronome
class Done(Exception):
    pass


def metronome_case(seed):
    r = random.Random(seed)
    clock, steps = Clock(), []
    old_time, old_cached = mb.time, pc.cached_grid
    mb.time = clock

    def step(op, **k):
        if steps:
            steps[-1]["view"] = {"mode": m._mode, "sound": m._sound, "level": m._level, "playing": m._playing, "error": m._error}
        steps.append({"op": op, "at": clock.t, **k, "effects": []})

    def effect(kind, text=""):
        steps[-1]["effects"].append([kind, text])

    def grid(gig):
        period, t, beats = r.uniform(0.35, 0.7), 0.4, []
        while t < 24:
            beats.append(round(t + r.uniform(-0.01, 0.01), 3))
            t += period
        g = {"beats": beats, "downbeats": beats[r.randrange(4)::4]}
        if gig:
            g["gig"] = True
        elif seed != 3:
            g["steady"] = True
        if seed == 2:
            g["steady"] = False
        return g

    class Owner:
        def __init__(self, name, gig):
            self.name, self.gig, self.grid, self.grids_dir, self.speed = name, gig, grid(gig), "", 1.0
            self.click_lag = r.choice((0.0, 0.0213))
            self.player = self
            self.where, self.since, self.paused = 1.0, clock.t, False
            self.jitter = {}
            self.pick()

        def pick(self):
            a = round(r.uniform(0.5, 6.0), 3)
            self.now = {"key": f"{self.name}|{r.randrange(3)}", "section": {"grid": self.grid}, "a": a, "first": round(a + r.uniform(0.2, 1.5), 3), "b": round(a + r.uniform(2.5, 7.0), 3)}
            self.where, self.since = a, clock.t

        def alive(self):
            return True

        def move(self, pos=None):
            self.where, self.since = self.line() if pos is None else pos, clock.t

        def line(self):
            if self.paused:
                return self.where
            x = self.where + (clock.t - self.since) * self.speed
            a, b = self.now["a"], self.now["b"]
            early = 0.2 * self.speed  # mpv says it's back before the loop's end is heard
            if seed >= 6 and not self.gig:  # and stands there until the new round is heard, as the real one does
                x = a + (x - a) % (b - a)
                return a if x >= b - early else x
            return x if self.gig or x < b - early else a - early + (x - (b - early)) % (b - a) + early

        def position(self):
            if clock.t not in self.jitter:
                self.jitter[clock.t] = None if r.random() < 0.01 else self.line() + (0 if self.paused or (seed >= 6 and self.line() == self.now["a"]) else r.choice((0, 0, r.gauss(0, 0.003))))
            return self.jitter[clock.t]

    owners = [Owner("learn", False), Owner("gig", True)]
    state = {"what": owners[0], "kept": {"click": r.choice(("on", "count-in")), "click_sound": "bell", "click_level": r.choice((2, "4", None, 9))}}
    pc.cached_grid = lambda s, d: s["grid"]
    fails = [seed % 3 == 1]

    class Out:
        def __init__(self):
            effect("start")
            if fails[0]:
                fails[0] = False
                step("broke", why="the metronome didn't start")
                raise RuntimeError("the metronome didn't start")

        def sound(self, name):
            effect("load", name)

        def hit(self, t, accent, gain):
            effect("tell", f"hit\t{t:.6f}\t{int(accent)}\t{gain:.4f}")

        def clear(self):
            effect("tell", "clear")

        def close(self):
            effect("close")

    def act():
        """Something the owner or the record does while the thread waits."""
        w, x = state["what"], r.random()
        if w is not None and w.paused and r.random() < 0.8:
            x = 0.7
        if x < 0.12:
            v = r.random() < 0.8
            step("on", on=v)
            m.setOn(v)
        elif x < 0.2:
            v = r.choice(metronome.SOUNDS + ("gong",))
            step("sound", text=v)
            m.setSound(v)
        elif x < 0.28:
            v = r.randrange(-1, 8)
            step("level", level=v)
            m.setLevel(v)
        elif x < 0.42:
            state["kept"] = {"click": r.choice(("on", "on", "count-in", "off", "loud")), "click_sound": r.choice(("wood", "stick", 5)), "click_level": r.choice((1, 3, "x", 2.7, None))}
            step("kept", kept=json.dumps(state["kept"]))
            m.refresh()
        elif w is not None and x < 0.6:
            w.move()
            w.speed = r.choice((0.5, 0.65, 0.8, 0.85, 1.0, 1.15))
        elif w is not None and x < 0.75:
            w.move()
            w.paused = not w.paused
        elif w is not None and x < 0.82:
            w.pick()
        elif w is not None and x < 0.9:
            w.move(round(r.uniform(w.now["a"], w.now["b"] - 1), 3))
        else:
            state["what"] = r.choice((None, owners[0], owners[0], owners[1]))
            if state["what"]:
                state["what"].pick()

    class Event:
        def __init__(self):
            self.on = False

        def is_set(self):
            return False

        def set(self):
            self.on = True

        def clear(self):
            self.on = False

        def wait(self, s=None):
            if clock.t > 117:
                raise Done
            clock.t = round(clock.t + (0.5 if s is None else s), 6)
            if s is None or r.random() < 0.03:
                act()

    m = mb.Metronome(practice=lambda: state["what"], act=lambda a, b: effect(a, b), state=lambda: state["kept"], player=Out)
    m._stop, m._wake = Event(), Event()
    first = dict(state["kept"])
    now_playing, last = m._now_playing, [None]

    def watched():
        pm, pl = now_playing()
        if last[0] != clock.t:  # asked twice when a record starts
            last[0] = clock.t
            if pm is None:
                step("none")
            else:
                n = pm.now
                step("tick", what=owners.index(pm), track=[n["key"], n["a"], n["first"], n["b"]], speed=pm.speed, pos=pm.position())
        return pm, pl
    m._now_playing = watched
    try:
        while True:
            m._loop()
    except Done:
        pass
    finally:
        mb.time, pc.cached_grid = old_time, old_cached
    steps.pop()  # its end was cut short
    out = [{k: v for k, v in s.items() if not (k == "effects" and not v)} for s in steps]
    for a, b in zip(reversed(out[:-1]), reversed(out[1:])):
        if a["view"] == b.get("view"):
            b.pop("view")
    return {"kept": json.dumps(first), "grids": [json.dumps(o.grid) for o in owners], "lags": [o.click_lag for o in owners], "steps": out}


# ---------------------------------------------------------------- done for today
class NoTimer:
    """A QTimer that never fires by itself."""

    def __init__(self, *a, interval=0, timeout=None, **k):
        self.ms, self.live = interval, False

    def start(self):
        self.live = True

    def stop(self):
        self.live = False

    def setInterval(self, ms):
        self.ms = ms

    @staticmethod
    def singleShot(ms, f):
        pass


class Soon:
    """A thread that runs at once."""

    def __init__(self, target=None, **k):
        self.target = target

    def start(self):
        self.target()


JOB = ("waiting", "running", "paused", "done", "failed")


def session_case(seed):
    r = random.Random(500 + seed)
    clock, steps, queue = Clock(), [], {"jobs": [], "bad": ""}
    clock.time = lambda: 1.7e9 + clock.t
    kept = {k: getattr(sb, k) for k in ("time", "QTimer", "studio", "queue_jobs")}, sb.threading.Thread

    def effect(kind, text=""):
        steps[-1]["effects"].append([kind, text])

    def read():
        effect("jobs")
        if queue["bad"]:
            raise OSError(queue["bad"])
        return [dict(j, finished=j["at"]) for j in queue["jobs"]]

    def spin():
        queue["bad"] = "" if r.random() < 0.06 else ""  # a queue that can't be read is broken_case's
        queue["jobs"] = [{"id": f"song{k}", "kind": "backing", "state": r.choice(JOB if r.random() < 0.35 else ("done", "done", "failed")), "at": r.choice((1.7e9, clock.time())), "progress": r.random(),
                          "note": r.choice(("", "drums")), "error": r.choice(("", "it broke"))} for k in range(r.randrange(4))]
    sb.time, sb.QTimer, sb.queue_jobs = clock, NoTimer, read
    sb.studio = types.SimpleNamespace(song=lambda i: {"title": i.upper()}, wake=lambda: effect("wake"), ensure_worker=lambda: None)
    s = sb.Session(stop_rig=lambda: effect("stop"), start_rig=lambda press: effect("rig", "" if press is None else f"{press[0]} {press[1]}"), before_stop=lambda: effect("before"),
                   engine_status=lambda: status, no_rig=seed == 1)
    s._stopped.disconnect()
    s._watch_pedal = lambda: None if s.no_rig else effect("watch")
    s._stop_watch = lambda: effect("unwatch")
    s.refreshRecap = lambda: effect("recap")
    status = {}

    def step(op, do, **k):
        steps.append({"op": op, "at": clock.t, "wall": clock.time(), "effects": [], **k})
        do()
        v = s.state
        steps[-1]["view"] = {"phase": v["phase"], "countdown": v["countdown"], "jobs": v["jobs"], "active": v["active"], "progress": v["progress"], "recap": v["recap"] or "", "finished_s": v["finished_s"],
                             "message": v["message"], "by_pedal": v["how"] == "pedal", "counting": s._arm.live, "poll_ms": s._poll.ms if s._poll.live else None}
        steps[-1]["effects"].sort(key=lambda e: e[0] == "jobs")  # it reads the queue in place

    def jobs():
        return {"jobs": [{"id": j["id"], "kind": j["kind"], "name": f"Backing: {j['id'].upper()}", "state": j["state"], "at": j["at"], "progress": j["progress"], "note": j["note"], "error": j["error"]}
                         for j in queue["jobs"]], "why": queue["bad"]}
    for _ in range(90):
        clock.t = round(clock.t + r.choice((0.05, 0.3, 0.5, 1.0, 1.9)), 3)
        x, phase = r.random(), s.state["phase"]
        spin()
        if phase in ("idle", "arming") and x > 0.3:
            if s._arm.live and x > 0.35:
                step("count", s._count)
            else:
                step("tap", lambda: s.tuner_tapped(clock.t))
        elif x < 0.6 and phase == "starting":
            status = {"engine": r.choice(("live", "demo", "error", "starting")), "detail": r.choice(("", "no interface"))}
            step("engine", s.engine_changed, **status)
        elif x < 0.12:
            step("pressed", s.pressed)
        elif x < 0.17:
            step("cancel", s.cancel)
        elif x < 0.3:
            step("stop", s.stopNow)
        elif phase == "stopping":
            step("stopped", s._after_stop, **jobs())
        elif x < 0.6 and phase in ("finishing", "recap"):
            step("jobs", s._tick, **jobs())
        elif x < 0.75:
            head = f"recap {len(steps)}"
            step("recapped", lambda: s._show_recap(head), text=head)
        elif x < 0.8:
            step("again", s.playAgain)
        elif x < 0.88:
            bank, sw = r.choice((0, 3, 7, 8, 9)), r.randrange(1, 11)
            replay = sw <= 5 and bank not in sb.qr.fcb_router.PRACTICE_BANKS
            step("woke", lambda: s._wake_press(bank if replay else -1, sw if replay else -1), bank=bank, sw=sw)
        else:
            status = {"engine": r.choice(("live", "demo", "error", "starting")), "detail": r.choice(("", "no interface"))}
            step("engine", s.engine_changed, **status)
    step("quit", s.shutdown)
    for k, v in kept[0].items():
        setattr(sb, k, v)
    heads = [{"minutes": m, "passes": p, "clean": c, "planned": q, "want": f"{round(max(m, q))} min played · {p} pass{'' if p == 1 else 'es'} · {c} clean" if p else "No scored pass today"}
             for m, p, c, q in ((0.0, 0, 0, 3.0), (2.5, 1, 1, 0.0), (3.5, 4, 0, 1.0), (7.2, 12, 5, 20.4))]
    return {"view_only": seed == 1, "steps": steps, "heads": heads}


def broken_case(name, text, broken=True):
    """A queue whose one waiting job can't be read, through studio.jobs() itself: the Session takes it as finished."""
    kept = sb.studio, sb.QTimer
    real = sb.studio
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "song.json").write_text(text)
        old, real.queue_dir = real.queue_dir, lambda: Path(d)
        sb.QTimer = NoTimer
        sb.studio = types.SimpleNamespace(jobs=real.jobs, song=lambda i: None, wake=lambda: None, ensure_worker=lambda: None)
        try:
            s = sb.Session(stop_rig=lambda: None, start_rig=lambda p: None, before_stop=lambda: None, engine_status=lambda: {}, no_rig=True)
            s.refreshRecap = lambda: None
            s._after_stop()
            s._tick()
            v = s.state
        finally:
            real.queue_dir = old
            sb.studio, sb.QTimer = kept
    return {"name": name, "text": text, "finished": v["finished_s"] is not None, "message": v["message"], "broken": broken}


BROKEN = (("cut short", '{"id": "song", "state": "wai'), ("empty", ""), ("a job that's done", '{"id": "song", "state": "done", "queued": 1}', False))


def build():
    return json.dumps({"broken": [broken_case(*x) for x in BROKEN], "session": [session_case(k) for k in range(5)], "lags": [[s / 100, mb.position_lag(s / 100)] for s in range(40, 135, 3)], "metronome": [metronome_case(k) for k in range(12)]}, separators=(",", ":")) + "\n"


if __name__ == "__main__":
    out, made = HERE / "bridges.json", build()
    if "--check" in sys.argv:
        sys.exit(0 if out.read_text() == made else "bridges.json differs from what the Python gives now")
    out.write_text(made)
    print(f"{out}: {len(made)} bytes")
    from collections import Counter
    g = json.loads(made)
    print(Counter(s["op"] + ":" + s["view"]["phase"] for c in g["session"] for s in c["steps"]))
    print(Counter(s["op"] for c in g["metronome"] for s in c["steps"]), Counter(e[0] + e[1][:4] for c in g["metronome"] for s in c["steps"] for e in s.get("effects", ())),
          {s["view"]["error"] for c in g["metronome"] for s in c["steps"] if "view" in s})
