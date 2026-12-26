"""Golden data for the rest of blood/learning's screens: metronome_bridge.py, session_bridge.py, doctor_bridge.py and
notes_bridge.py, message by message, and what practice.py's player starts. The clock, the threads, the player and every
process are fakes, and the songs are made up.

    PYTHONPATH=.:guitarmood/src python blood/golden/learning/make_bridges.py [--check]
"""
import json
import random
import sys
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]), str(HERE.parents[2] / "guitarmood/src"), str(HERE)]
from PySide6.QtCore import QCoreApplication  # noqa: E402

app = QCoreApplication([])
import metronome  # noqa: E402
import practice_coach as pc  # noqa: E402
from guitarmood import metronome_bridge as mb  # noqa: E402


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
            return x if self.gig or x < b - early else a - early + (x - (b - early)) % (b - a) + early

        def position(self):
            if clock.t not in self.jitter:
                self.jitter[clock.t] = None if r.random() < 0.01 else self.line() + (0 if self.paused else r.choice((0, 0, r.gauss(0, 0.003))))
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


def build():
    return json.dumps({"lags": [[s / 100, mb.position_lag(s / 100)] for s in range(40, 135, 3)], "metronome": [metronome_case(k) for k in range(6)]}, separators=(",", ":")) + "\n"


if __name__ == "__main__":
    out, made = HERE / "bridges.json", build()
    if "--check" in sys.argv:
        sys.exit(0 if out.read_text() == made else "bridges.json differs from what the Python gives now")
    out.write_text(made)
    print(f"{out}: {len(made)} bytes")
    from collections import Counter
    g = json.loads(made)
    print(Counter(s["op"] for c in g["metronome"] for s in c["steps"]), Counter(e[0] + e[1][:4] for c in g["metronome"] for s in c["steps"] for e in s.get("effects", ())),
          {s["view"]["error"] for c in g["metronome"] for s in c["steps"] if "view" in s})
