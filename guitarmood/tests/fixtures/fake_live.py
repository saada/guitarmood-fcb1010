"""FakeLive: the `live` bridge's contract (agent J's live detection, wave 4), replayed from a judged
pass log at real speed, so LEARN's note highway is built and tested without the detector.

The contract (brief-w4): signals noteJudged(e) and heard(h); properties running, latencyMs,
passStats, songTime (latency-compensated playback position, s); slots setWait(bool), setLevel(int).
e = {id, t, string, fret, verdict: hit|early|late|wrong|miss, dt_ms, cents, at}; h = {t, midi,
string_guess, level_db}.

The log (JSON): {"speed": 0.85, "from": s, "to": s, "latency_ms": 38, "rate_hz": 30,
"events": [e, ...], "heard": [h, ...], "tab": [optional: the tab notes the ids name]}. An event is
sent when the song reaches its note time plus the detection latency (a miss once its window closes,
+60 ms more), each at its own wall time, so a replay looks like the detector live. songTime is
published at rate_hz (J's rate is unknown: the highway interpolates between updates).

  replay = FakeLive.load(path); replay.start()      real speed, from the log's start (loops = passes)
  replay.seek(t)                                      everything judged before song time t, at once, held there
  replay.finish()                                     the rest of the pass at once (the results card)
  make_log(tab, ...)                                  a realistic judged pass for any tab (seeded)
  from_jsonl(path)                                    agent J's recorded judge output (live-pass.jsonl,
                                                      {at, kind, data} a line) as a log: each pass replayed
                                                      as recorded, with J's own passEnded

passEnded(s) comes at each pass's end, as J's live sends it: the pass's stats plus {pass, partial, level,
latency_ms} (the recorded ones when the log has them).
"""

import json
import random
import time
from pathlib import Path

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

MISS_WINDOW_S = 0.06  # a miss is said once the note's window closes (the scorer's ±60 ms, D78)


def _due(e, latency_s):
    if "due" in e:  # a recorded event: the song time it was sent at
        return float(e["due"])
    return float(e["t"]) + latency_s + (MISS_WINDOW_S if e.get("verdict") == "miss" else 0.0)


class FakeLive(QObject):
    noteJudged = Signal("QVariantMap", arguments=["e"])
    heard = Signal("QVariantMap", arguments=["h"])
    passEnded = Signal("QVariantMap", arguments=["s"])
    runningChanged = Signal()
    songTimeChanged = Signal()
    passStatsChanged = Signal()
    latencyMsChanged = Signal()

    def __init__(self, log, clock=time.monotonic, parent=None, loops=1):
        super().__init__(parent)
        self.log = log
        self.clock = clock
        self.loops = loops
        self.speed = float(log.get("speed") or 1.0)
        self.a, self.b = float(log["from"]), float(log["to"])
        self.lat = float(log.get("latency_ms") or 0) / 1000
        self.passes = log.get("passes") or [{"events": log.get("events") or [], "heard": log.get("heard") or []}]
        if log.get("passes"):
            self.loops = max(loops, len(self.passes))
        self.level = int(log.get("level") or 0)
        self._use(0)
        self._running = False
        self._t = self.a
        self._stats = {}
        self._k = self._h = 0
        self._wall0 = None
        self._pass = 0
        self.calls = []  # setWait / setLevel, for tests
        self.sent = 0    # events emitted (tests, the bench)
        self._timer = QTimer(self, interval=max(5, int(1000 / float(log.get("rate_hz") or 30))), timeout=self._tick)
        self._reset_stats()

    def _use(self, k):
        """Pass k's events (a recorded log has its own per pass; a made one repeats its one)."""
        p = self.passes[min(k, len(self.passes) - 1)]
        self.events = sorted(p.get("events") or [], key=lambda e: _due(e, self.lat))
        self.heards = sorted(p.get("heard") or [], key=lambda h: _due(h, self.lat) if "due" in h else float(h["t"]) + self.lat)
        self.ended = p.get("ended")

    @classmethod
    def load(cls, path, **kw):
        if str(path).endswith(".jsonl"):
            return cls(from_jsonl(path), **kw)
        return cls(json.loads(Path(path).read_text()), **kw)

    # ---------------------------------------------------------------- the contract
    @Property(bool, notify=runningChanged)
    def running(self):
        return self._running

    @Property(float, notify=songTimeChanged)
    def songTime(self):
        return self._t

    @Property("QVariantMap", notify=passStatsChanged)
    def passStats(self):
        return self._stats

    @Property(float, notify=latencyMsChanged)
    def latencyMs(self):
        return self.lat * 1000

    @Slot(bool)
    def setWait(self, on):
        self.calls.append(["setWait", bool(on)])

    @Slot(int)
    def setLevel(self, n):
        self.calls.append(["setLevel", int(n)])

    # ---------------------------------------------------------------- the replay
    def _reset_stats(self):
        self._stats = {"hit": 0, "early": 0, "late": 0, "wrong": 0, "miss": 0, "streak": 0, "best_streak": 0,
                       "accuracy_pct": None}
        self._run = 0

    def _emit(self, e):
        v = e["verdict"]
        s = dict(self._stats)
        s[v] = s.get(v, 0) + 1
        self._run = self._run + 1 if v in ("hit", "early", "late") else 0
        s["streak"] = self._run
        s["best_streak"] = max(s["best_streak"], self._run)
        n = sum(s[k] for k in ("hit", "early", "late", "wrong", "miss"))
        s["accuracy_pct"] = round(100 * (s["hit"] + s["early"] + s["late"]) / n, 1)
        self._stats = s
        self.sent += 1
        self.noteJudged.emit(dict(e, at=round(self.clock(), 4)))
        self.passStatsChanged.emit()

    def _send_until(self, t):
        while self._h < len(self.heards) and _due(self.heards[self._h], self.lat) <= t:
            self.heard.emit(dict(self.heards[self._h]))
            self._h += 1
        while self._k < len(self.events) and _due(self.events[self._k], self.lat) <= t:
            self._emit(self.events[self._k])
            self._k += 1

    def _set_t(self, t):
        self._t = t
        self.songTimeChanged.emit()

    def _end_pass(self, partial=False):
        s = dict(self.ended) if self.ended else dict(self._stats, judged=self.sent, pass_=None)
        s.pop("pass_", None)
        s.setdefault("pass", self._pass + 1)
        s.setdefault("level", self.level)
        s.setdefault("latency_ms", self.lat * 1000)
        s["partial"] = bool(partial or s.get("partial"))
        self.passEnded.emit(s)

    def start(self):
        """Play the pass at real speed from the log's start (and loop it `loops` times)."""
        self._pass = 0
        self._use(0)
        self._k = self._h = 0
        self._reset_stats()
        self._wall0 = self.clock()
        self._set_t(self.a)
        self._running = True
        self.runningChanged.emit()
        self.passStatsChanged.emit()
        self._timer.start()

    def stop(self):
        self._timer.stop()
        if self._running:
            self._running = False
            self.runningChanged.emit()

    def _tick(self):
        t = self.a + (self.clock() - self._wall0) * self.speed
        if t >= self.b + self.lat + MISS_WINDOW_S + 0.05:
            self._send_until(self.b + 1.0)
            self._end_pass()
            self._pass += 1
            if self._pass >= self.loops:
                self._set_t(self.b)
                self.stop()
                return
            self._use(self._pass)
            self._k = self._h = 0  # the loop wraps: songTime jumps back, a new pass
            self._reset_stats()
            self._wall0 = self.clock()
            self._set_t(self.a)
            self.passStatsChanged.emit()
            return
        self._send_until(t)
        self._set_t(t)

    def seek(self, t, running=True):
        """Everything judged by song time t, sent now, and songTime held at t (a still frame)."""
        self._timer.stop()
        self._send_until(float(t))
        self._set_t(float(t))
        if self._running != running:
            self._running = running
            self.runningChanged.emit()

    def finish(self):
        """The rest of the pass, now; the player stops (the results card)."""
        self._timer.stop()
        self._send_until(self.b + 10.0)
        self._end_pass()
        self._set_t(self.b)
        self._running = False
        self.runningChanged.emit()


# ---------------------------------------------------------------- a realistic pass for any tab
def make_log(tab, speed=0.85, a=None, b=None, seed=7, weak_bars=(), bars=(), skill=0.86, late_ms=14.0,
             latency_ms=38.0, rate_hz=30, with_tab=False):
    """A judged pass over the tab's notes in [a, b): most notes hit, a timing lean (late_ms, the owner
    drags a little), more misses and wrongs in weak_bars (bar indexes into `bars`' starts), and a
    `heard` onset for every wrong note (a semitone or two off). Seeded: the same tab gives the same log."""
    rnd = random.Random(seed)
    notes = sorted((n for n in tab if int(n.get("string") or 0) > 0 and int(n.get("fret", -1)) >= 0), key=lambda n: n["t"])
    a = float(a if a is not None else (notes[0]["t"] - 1.0 if notes else 0.0))
    b = float(b if b is not None else (notes[-1]["t"] + 1.0 if notes else 1.0))
    events, heard = [], []
    for n in notes:
        t = float(n["t"])
        if not a <= t < b:
            continue
        bar = max([i for i, x in enumerate(bars) if x <= t + 1e-6], default=0)
        p = skill - (0.35 if bar in weak_bars else 0.0)
        r = rnd.random()
        dt = rnd.gauss(late_ms, 14.0)
        if r < p:
            verdict = "hit" if abs(dt) <= 25 else ("late" if dt > 0 else "early")
        elif r < p + (1 - p) * 0.45:
            verdict = "miss"
        elif r < p + (1 - p) * 0.75:
            verdict = "wrong"
        else:
            verdict = "late" if dt > 0 else "early"
            dt = (abs(dt) + 28) * (1 if dt > 0 else -1)
        midi = int(n.get("midi") or 0)
        e = {"id": str(n["id"]), "t": round(t, 4), "string": int(n["string"]), "fret": int(n["fret"]), "verdict": verdict,
             "dt_ms": None if verdict == "miss" else round(dt, 1), "cents": None if verdict in ("miss", "wrong") else round(rnd.gauss(0, 9), 1)}
        events.append(e)
        if verdict == "wrong":
            off = rnd.choice((-2, -1, 1, 2))
            heard.append({"t": round(t + dt / 1000, 4), "midi": midi + off, "string_guess": int(n["string"]),
                          "level_db": round(rnd.uniform(-30, -18), 1)})
    log = {"speed": speed, "from": round(a, 4), "to": round(b, 4), "latency_ms": latency_ms, "rate_hz": rate_hz,
           "SIMULATED": True, "events": events, "heard": heard}
    if with_tab:
        log["tab"] = [{k: n.get(k) for k in ("id", "t", "d", "midi", "string", "fret", "tech")} for n in notes if a <= n["t"] < b]
    return log


def every_other(tab, level):
    """A stand-in for live_levels.notes_for (agent J's) in tests and the audit: level 1 asks for every
    fourth attack, level 2 every other one, level 3 for all. SIMULATED: the real levels are J's."""
    starts = sorted({round(n["t"], 3) for n in tab})
    keep = {t for i, t in enumerate(starts) if level >= 3 or (level == 2 and i % 2 == 0) or (level == 1 and i % 4 == 0)}
    return [n["id"] for n in tab if round(n["t"], 3) in keep]


def attach_from_env(context, highway, env):
    """app.py's test hook (the layout audit, snapshots): GUITARMOOD_FAKE_LIVE=auto (a pass made for the
    current Section's tab by make_log) or a log's path becomes the `live` context property, and the
    highway listens to it. GUITARMOOD_FAKE_LIVE_AT=seconds after the first note (a still frame, judged up
    to there) or "finish" (the pass over: the results card). GUITARMOOD_FAKE_LEVELS=1: level 2 (of
    live_levels' 5; every_other's 3 where live_levels isn't importable). -> the FakeLive, or None without the env."""
    src = env.get("GUITARMOOD_FAKE_LIVE")
    if not src:
        return None
    if env.get("GUITARMOOD_FAKE_LEVELS") and not highway.max_level:  # live_levels (D108) when it's there
        highway.notes_for, highway.max_level = every_other, 3
    highway.refresh()
    raw = highway._raw
    if env.get("GUITARMOOD_FAKE_LEVELS"):
        highway.setLevel(2)
    if src == "auto":
        tab = raw.get("tab") or []
        bars = raw.get("bars") or []
        log = make_log(tab, speed=float(raw.get("speed") or 0.85), a=raw.get("from"), b=raw.get("to"), bars=bars,
                       weak_bars=(2, 5), seed=104)
    else:
        log = from_jsonl(src) if src.endswith(".jsonl") else json.loads(Path(src).read_text())
    feed = FakeLive(log)
    context.setContextProperty("live", feed)
    highway.set_live(feed)
    at = env.get("GUITARMOOD_FAKE_LIVE_AT", "")
    first = float(raw.get("first_note") or log["from"])

    def go():
        if at == "finish":
            feed.finish()
        elif at:
            feed.seek(first + float(at), running=False)
        else:
            feed.start()
    QTimer.singleShot(int(env.get("GUITARMOOD_FAKE_LIVE_MS", "600")), go)
    return feed


# ---------------------------------------------------------------- agent J's recorded judge output
def from_jsonl(path):
    """live-pass.jsonl (live_bridge's recording: {at, kind, data} a line; kinds start, songTime,
    noteJudged, heard, passEnded) -> a FakeLive log. Each event is due at the song time the recording
    had when it was sent (its `at` on the songTime samples), so a replay keeps J's own latency; each
    pass keeps its own judgements and its passEnded."""
    rows = [json.loads(x) for x in Path(path).read_text().splitlines() if x.strip()]
    start = next((r["data"] for r in rows if r["kind"] == "start"), {})
    clock = [(float(r["at"]), float(r["data"]["songTime"])) for r in rows if r["kind"] == "songTime"]
    speed = float(start.get("speed") or 1.0)

    def song_at(at):  # the newest songTime sample by `at`, run on at the speed
        best = clock[0] if clock else (0.0, 0.0)
        for c in clock:
            if c[0] > at:
                break
            best = c
        return round(best[1] + (at - best[0]) * speed, 4)

    passes = {}
    for r in rows:
        d = dict(r["data"])
        if r["kind"] in ("noteJudged", "heard"):
            d["due"] = song_at(float(r["at"]))
            p = passes.setdefault(int(d.get("pass") or 1), {"events": [], "heard": []})
            p["events" if r["kind"] == "noteJudged" else "heard"].append(d)
        elif r["kind"] == "passEnded":
            passes.setdefault(int(d.get("pass") or 1), {"events": [], "heard": []})["ended"] = d
    notes = start.get("notes") or []
    loop = start.get("loop") or [notes[0]["t"], notes[-1]["t"] + 1.0] if notes else [0.0, 1.0]
    return {"speed": speed, "from": clock[0][1] if clock else float(loop[0]), "to": float(loop[1]),
            "loop": [float(loop[0]), float(loop[1])], "latency_ms": float(start.get("latencyMs") or 0),
            "rate_hz": round(1 / max(0.01, (clock[1][0] - clock[0][0]))) if len(clock) > 1 else 10,
            "level": start.get("level"), "levels": start.get("levels"),
            "required": [n["id"] for n in notes if n.get("required", True)],
            "tab": [{k: v for k, v in n.items() if k != "required"} for n in notes],
            "passes": [passes[k] for k in sorted(passes)],
            "about": f"agent J's recorded judge output ({Path(path).name}), replayed as recorded"}


# ---------------------------------------------------------------- GIG (D110): a whole song on a replayed judge
def gig_log(view, required=None, speed=None, weak_bars=(20, 21, 22), seed=110, skill=0.9):
    """A judged whole-song run for GIG's view (gig.song_view): make_log over the notes the level asks for
    (required: their ids; None = every note), from 0 to the song's end. SIMULATED, seeded."""
    tab = [n for n in view.get("tab") or [] if required is None or str(n["id"]) in required]
    return make_log(tab, speed=float(speed or view.get("speed") or 1.0), a=0.0, b=float(view["to"]), bars=view.get("bars") or (),
                    weak_bars=weak_bars, seed=seed, skill=skill)


def attach_gig_from_env(gig, env):
    """app.py's GIG hook (the layout audit, snapshots, the D110 bench): GUITARMOOD_GIG_DEMO=
      list            the song list (nothing else)
      countin         a run's count-in on screen
      run[:S]         a run held S song seconds in (default 60), everything judged by then (a still frame)
      end             the whole song judged at once: the end screen
      live            a run replayed at real speed to its end (the bench)
    GUITARMOOD_GIG_SONG picks the song (default: the list's first). -> the FakeLive, or None."""
    spec = env.get("GUITARMOOD_GIG_DEMO") or ""
    kind, _, arg = spec.partition(":")
    if not kind or kind == "list":
        def show():
            gig.setShown(True)
            if env.get("GUITARMOOD_GIG_SONG"):
                gig.select(env["GUITARMOOD_GIG_SONG"])
        QTimer.singleShot(50, show)
        return None
    holder = {}

    def go():
        gig.setShown(True)
        if env.get("GUITARMOOD_GIG_SONG"):
            gig.select(env["GUITARMOOD_GIG_SONG"])
        view = gig.view_loader(gig._song, gig._speed / 100.0)
        req = None
        hw = gig.hwy
        if hw is not None and hw.max_level:
            from guitarmood.highway_bridge import required_ids
            grid = {"beats": view.get("beats") or [], "downbeats": view.get("bars") or []} if view.get("beats") else None
            req = required_ids(hw.notes_for, view.get("tab") or [], gig._level, grid)
        feed = FakeLive(gig_log(view, req, speed=gig._speed / 100.0))
        holder["feed"] = feed
        gig.demo(feed)
        if kind == "countin":
            gig._countTimer.stop()
            return
        gig._countTimer.stop()
        gig._go()
        if kind == "live":
            feed.start()
            return
        gig._stop_watch()
        if kind == "end":
            feed.seek(float(view["to"]) * 0.5, running=False)
            gig.finishNow()
        else:
            feed.seek(float(arg or 60.0), running=False)
    QTimer.singleShot(int(env.get("GUITARMOOD_GIG_MS", "300")), go)
    return holder
