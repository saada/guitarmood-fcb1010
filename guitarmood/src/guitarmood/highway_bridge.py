"""The `highway` context property: LEARN's note highway (HighwayView.qml, ResultsCard.qml).

It gives the view the current Section as gems once (highway.py: strings, frets, chords, repeats,
the hand's positions, bar lines and beat ticks, which notes the level asks for), listens to the
`live` bridge's noteJudged (agent J's live detection; tests/fixtures/fake_live.py replays a pass)
to know when a pass is over, and then makes the results card: accuracy, the bars that cost the
most, against this Section's best at this speed and level, and the next step, which it can do
(speed up, level up or down, drill bars X-Y: practice.py's own actions).

Nothing here runs per frame: the view moves one strip from `live.songTime` by itself (a QML
FrameAnimation). Python runs once per Section or level (refresh) and once per judged note.

Kept beside the Section (practice's folder): highway.json, {"best": {section id: {"85|2": {...}}},
"level": {section id: n}, "reduced_motion": bool}. Tests pass their own path.
"""

import json
import os
import time
from pathlib import Path

from PySide6.QtCore import Property, QObject, Signal, Slot

from . import highway as hw

LEAD = 1.0  # s shown before the Section's first note (notes_bridge.LEAD)


def _repo():
    from .board import qr  # noqa: F401 - puts the rig repo on sys.path
    import notes
    import practice
    import practice_coach as pc
    return notes, practice, pc


def load_current(section_path=None):
    """The current Section, as the highway draws it -> {id, name, from, to, first_note, bars, beats,
    loop (s span or None), loop_bars, speed (0..1), tab (notes.section_notes' notes, or None), status}."""
    notes, practice, pc = _repo()
    from .notes_bridge import default_part
    path = Path(section_path or practice.SECTION)
    try:
        s = practice.load_section(path)
    except practice.SectionError:
        return {"status": "No Section yet: make one in the STUDIO"}
    sid = practice.current_id(s, path) or ""
    try:
        coach = practice.coach_status(path)
    except Exception:  # noqa: BLE001 - the gems show without bars
        coach = {}
    bars = list(coach.get("bars") or [])
    g = pc.cached_grid(s, path.with_name("grids")) or {}
    beats = [float(b[0] if isinstance(b, (list, tuple)) else b) for b in g.get("beats") or []]
    loop = coach.get("loop")
    span = None
    if loop and bars and 0 <= int(loop[0]) <= int(loop[1]) < len(bars):
        i, j = int(loop[0]), int(loop[1])
        span = [bars[i], bars[j + 1] if j + 1 < len(bars) else float(s["end"])]
    try:
        sn = notes.section_notes(s, lead=LEAD, part=default_part(s))
    except Exception:  # noqa: BLE001 - said in the view
        sn = None
    first = float(s.get("first_note", s["cue"]))
    status = ""
    if sn is None:
        status = "No tab for this Section yet: open the TAB once and it's transcribed (a few minutes)"
    # agent L's notes model (D107): the strings the tab is fingered on, "shown" (string 1 = the highest, from
    # string "first" of the seven-string): a real tab as recorded is on the record's strings (C standard: 6),
    # one played in my tuning is on B E A D G B E. Here the lanes count from the top shown string.
    tab = sn["notes"] if sn else None
    shown = (sn or {}).get("shown")
    if shown:
        tun = [int(m) for m in reversed(shown)]  # low to high, as highway.tuning reads it
        off = int((sn or {}).get("first") or 1) - 1
        if off and tab:
            tab = [dict(n, string=int(n["string"]) - off) if n.get("string") else n for n in tab]
    else:
        tun = s.get("tuning")
    source = (sn or {}).get("source") or ("auto" if sn is not None else "")
    return {"tuning": tun, "source": source, "id": sid, "name": s.get("name", ""), "from": first - LEAD, "to": float(s["end"]), "first_note": first,
            "bars": bars, "beats": beats, "loop": span, "loop_bars": [int(x) for x in loop] if span else None,
            "speed": float(coach.get("speed") or 1.0), "tab": tab, "status": status}


def default_levels():
    """live_levels.notes_for (agent J) and its top level, or (None, None) while it isn't there."""
    try:
        from .board import qr  # noqa: F401, PLC0415 - puts the rig repo on sys.path
        import live_levels  # noqa: PLC0415 - J's module, beside practice.py (D108)
    except ImportError:
        try:
            from . import live_levels  # noqa: PLC0415
        except ImportError:
            return None, None
    top = getattr(live_levels, "MAX_LEVEL", None) or getattr(live_levels, "LEVELS", None)
    if top is not None and not isinstance(top, int):
        top = len(top)
    return live_levels.notes_for, top


def required_ids(notes_for, tab, level, grid=None):
    """The ids notes_for(tab, level[, grid]) asks for, whether it gives notes or ids; None = every note.
    grid: the Section's beat grid ({"beats", "downbeats"}, as live_levels reads it), so the highway and
    the live judge ask for the same notes."""
    if notes_for is None or not tab:
        return None
    try:
        got = notes_for(tab, level, grid) if grid else notes_for(tab, level)
    except TypeError:  # a notes_for(tab, level) with no grid
        got = notes_for(tab, level)
    if got is None:
        return None
    return {str(x["id"]) if isinstance(x, dict) else str(x) for x in got}


class Highway(QObject):
    viewChanged = Signal()
    resultsChanged = Signal()
    optionsChanged = Signal()
    speedChanged = Signal()

    def __init__(self, live=None, act=None, load=None, store=None, notes_for=None, max_level=None, clock=time.monotonic,
                 parent=None):
        """live: the live bridge (noteJudged, passStats, setLevel, setWait), or None until it's there.
        act(action, arg): a Practice action (the bridge's shortsAction). load(): load_current's map.
        store: highway.json's path. notes_for/max_level: the levels (default: live_levels, if present;
        max_level=0: none, every note asked for)."""
        super().__init__(parent)
        self.act = act or (lambda action, arg: None)
        self.load = load or load_current
        if store is None:
            _, practice, _ = _repo()
            store = Path(practice.SECTION).with_name("highway.json")
        self.store = Path(store)
        if notes_for is None and max_level is None:
            notes_for, max_level = default_levels()
        self.notes_for, self.max_level = notes_for, max_level
        self.clock = clock
        self._view = {"notes": [], "chords": [], "hands": [], "barStarts": [], "barLines": [], "beats": [], "status": "", "level": 1,
                      "maxLevel": max_level or 0}
        self._results = {}
        self._raw = {}
        self._pass = []          # this pass's judgements, in the order they came
        self._seen = set()
        self._expect = set()     # the required ids in the loop: all judged = the pass is over
        self._last_t = None
        self._passes = 0
        self._wait = False
        self.on_speed = None     # GIG: (steps of 5 %) -> its run's speed; else Practice's own slower / faster
        self._pinned = False
        self._ends = False       # the live bridge says when a pass ends (passEnded): no guessing
        self._live_pass = None   # the pass number its judgements carry
        self._saved = self._read()
        self.live = None
        if live is not None:
            self.set_live(live)

    # ---------------------------------------------------------------- the store
    def _read(self):
        try:
            d = json.loads(self.store.read_text())
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def _write(self):
        try:
            self.store.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.store.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._saved, indent=1))
            tmp.replace(self.store)
        except OSError:
            pass  # a best not kept is no reason to stop the pass

    # ---------------------------------------------------------------- the live bridge
    def set_live(self, live):
        if self.live is not None:
            for sig, slot in ((getattr(self.live, "noteJudged", None), self._judged),
                              (getattr(self.live, "runningChanged", None), self._running),
                              (getattr(self.live, "passEnded", None), self._ended),
                              (getattr(self.live, "changed", None), self._live_changed)):
                if sig is not None:
                    try:
                        sig.disconnect(slot)
                    except (RuntimeError, TypeError):
                        pass
        self.live = live
        if live is None:
            return
        live.noteJudged.connect(self._judged)
        if hasattr(live, "runningChanged"):
            live.runningChanged.connect(self._running)
        self._ends = hasattr(live, "passEnded")
        if self._ends:
            live.passEnded.connect(self._ended)
        if hasattr(live, "changed") and hasattr(live, "level"):  # J's live: its own level moves (auto)
            live.changed.connect(self._live_changed)
        self._tell_live()

    def _live_changed(self):
        """The live judge moved its level (the adaptive step, or its own control): the highway follows."""
        try:
            n = int(self.live.level)
        except (AttributeError, TypeError, ValueError, RuntimeError):
            return
        if self.max_level and 1 <= n <= self.max_level and n != self._view.get("level"):
            self._saved.setdefault("level", {})[self._raw.get("id", "")] = n
            self._write()
            self._build()

    def _tell_live(self):
        for name, value in (("setLevel", self.level), ("setWait", self._wait)):
            fn = getattr(self.live, name, None) if self.live is not None else None
            if fn is not None:
                try:
                    fn(value)
                except Exception:  # noqa: BLE001 - the view still shows it
                    pass

    def _stats(self):
        try:
            s = self.live.passStats if self.live is not None else None
            return dict(s) if s else None
        except Exception:  # noqa: BLE001
            return None

    # ---------------------------------------------------------------- what the view draws
    @Property("QVariantMap", notify=viewChanged)
    def view(self):
        return self._view

    @Property(bool, constant=True)
    def pinned(self):
        """Shown over LEARN's stage by Main.qml's mount (app.py: GUITARMOOD_PANEL=highway, the audit's fixtures)."""
        return self._pinned

    @pinned.setter
    def pinned(self, on):
        self._pinned = bool(on)

    @Property("QVariantMap", notify=resultsChanged)
    def results(self):
        return self._results

    @Property(int, notify=viewChanged)
    def level(self):
        """This Section's level: the one last chosen here, else the live judge's, else the top (every note)."""
        if not self.max_level:
            return 1
        sid = self._raw.get("id", "")
        lv = (self._saved.get("level") or {}).get(sid)
        if not lv:
            try:
                lv = int(self.live.level) if self.live is not None and hasattr(self.live, "level") else None
            except (TypeError, ValueError, RuntimeError):
                lv = None
        return max(1, min(int(lv or self.max_level), self.max_level))

    @Property(bool, notify=optionsChanged)
    def wait(self):
        return self._wait

    @Property(bool, notify=optionsChanged)
    def reducedMotion(self):
        env = os.environ.get("GUITARMOOD_REDUCED_MOTION")
        if env is not None:
            return env not in ("", "0", "false")
        return bool(self._saved.get("reduced_motion", False))

    @Property(float, notify=optionsChanged)
    def bars(self):
        """How many bars the lanes show ahead of the line, as the owner zoomed them; 0: the view picks (D116)."""
        try:
            return max(0.0, min(16.0, float(self._saved.get("bars") or 0)))
        except (TypeError, ValueError):
            return 0.0

    @Slot(float)
    def setBars(self, n):
        self._saved["bars"] = float(n)
        self._write()
        self.optionsChanged.emit()

    @Property(float, notify=speedChanged)
    def speed(self):
        return float(self._view.get("speed") or 1.0)

    @Slot(int)
    def nudgeSpeed(self, steps):
        """Slower or faster by 5 % a step, while it plays."""
        if self.on_speed is not None:
            self.on_speed(int(steps))
        elif steps:
            self.act("faster" if steps > 0 else "slower", "")

    def set_speed(self, speed):
        """The record's speed moved mid-song (GIG): the gems stay as they are."""
        self._view["speed"] = float(speed)
        self.speedChanged.emit()

    @Slot()
    def refresh(self):
        """Read the Section again (a new Section, loop, speed or tab), and rebuild the gems."""
        raw = self.load() or {}
        if raw and raw is self._raw:  # the very same map (GIG's whole song, D110): nothing to rebuild
            return
        self._raw = raw
        self._build()

    def _build(self):
        self._view, self._expect = self.compute(self._raw, self.level)
        self._pass, self._seen, self._last_t = [], set(), None
        self.viewChanged.emit()
        self.speedChanged.emit()

    def adopt(self, raw, built):
        """A view built off the UI thread by compute() (GIG's whole song, D110): shown as _build would."""
        self._raw = raw
        self._view, self._expect = built
        self._pass, self._seen, self._last_t = [], set(), None
        self.viewChanged.emit()
        self.speedChanged.emit()

    def compute(self, r, level):
        """The gems and the grid for a Section map at a level: (view, the ids a pass expects). Pure: any thread."""
        tab = r.get("tab") or []
        top = hw.tuning(r.get("tuning"))["n"]
        tab = [x for x in tab if int(x.get("string") or 0) <= top]  # a string the tuning hasn't: not drawn
        grid = {"beats": r.get("beats") or [], "downbeats": r.get("bars") or []} if r.get("beats") else None
        req = required_ids(self.notes_for, tab, level, grid) if self.max_level else None
        gems = hw.lane_notes(tab, req)
        a, b = (r.get("loop") or [r.get("from", 0.0), r.get("to", 0.0)])
        expect = {g["id"] for g in gems if g["req"] and a - 0.001 <= g["t"] < b + 0.001}
        span = [r.get("from", 0.0), r.get("to", 0.0)]
        gaps = []  # each gem's room on its string, for its width (s to the nearest neighbour there)
        last = {}
        for i, g in enumerate(gems):
            if (p := last.get(g["s"])) is not None:
                d = g["t"] - gems[p]["t"]
                gems[p]["room"] = min(gems[p].get("room", 9.0), d)
                g["room"] = d
            last[g["s"]] = i
        for g in gems:
            g.setdefault("room", 9.0)
            gaps.append(g["room"])
        gaps.sort()
        dense = gaps[len(gaps) // 10] if gaps else 1.0  # the tightest tenth: the zoom keeps these apart
        marks = hw.grid(r.get("bars"), r.get("beats"), span[0], span[1])
        tun = hw.tuning(r.get("tuning"))
        view = {"id": r.get("id", ""), "name": r.get("name", ""), "status": r.get("status", ""),
                      "from": span[0], "to": span[1], "first_note": r.get("first_note", span[0]),
                      "loop": r.get("loop"), "loop_bars": r.get("loop_bars"), "speed": r.get("speed", 1.0),
                      "notes": gems, "chords": hw.named(hw.chords(gems), gems, tun["midi"], r.get("bars") or []), "hands": hw.hand_spans(gems, min_s=0.35),
                      "barStarts": [float(x) for x in r.get("bars") or []],
                      "barLines": marks["bars"], "beats": marks["beats"],
                      "strings": tun["n"], "names": tun["names"], "openMidi": tun["midi"], "tuning": tun["label"],
                      "source": r.get("source", ""), "guessed": r.get("source", "") == "auto",
                      "dense": round(dense, 4), "level": level, "maxLevel": self.max_level or 0,
                      "required": sum(g["req"] for g in gems), "ghosts": sum(not g["req"] for g in gems)}
        return view, expect

    # ---------------------------------------------------------------- a pass, judged note by note
    def _judged(self, e):
        e = dict(e or {})
        nid, t = str(e.get("id", "")), float(e.get("t") or 0.0)
        new_pass = e.get("pass") is not None and self._live_pass is not None and e.get("pass") != self._live_pass
        if self._pass and (new_pass or nid in self._seen or (self._last_t is not None and t < self._last_t - 1.0)):
            self._finish()  # the loop wrapped (its passEnded missed): the pass before it is over, as judged
        self._live_pass = e.get("pass")
        self._pass.append(e)
        self._seen.add(nid)
        self._last_t = t
        if not self._ends and self._expect and self._expect <= self._seen:
            self._finish()  # a live bridge without passEnded: every note asked for is judged

    def _ended(self, s):
        """passEnded(s): the live judge's own end of a pass, its stats the card's numbers."""
        s = dict(s or {})
        if self._pass:
            self._finish(stats=s)

    def _running(self, *_):
        try:
            on = bool(self.live.running)
        except Exception:  # noqa: BLE001
            on = True
        if not on and self._pass:
            self._finish()

    @Slot()
    def finishPass(self):
        """The pass is over (the player stopped): the card for what was judged."""
        if self._pass:
            self._finish()

    def _finish(self, stats=None):
        events, self._pass, self._seen, self._last_t = self._pass, [], set(), None
        req = {g["id"] for g in self._view.get("notes") or [] if g["req"]}
        scored = [e for e in events if not req or str(e.get("id")) in req]
        scored.sort(key=lambda e: float(e.get("t") or 0))
        if not scored:
            return
        sid = self._view.get("id", "")
        speed = round(float(self._view.get("speed") or 1.0) * 100)
        key = f"{speed}|{self.level}"
        bests = (self._saved.setdefault("best", {})).setdefault(sid, {})
        before = bests.get(key)
        stats = stats or self._stats()
        res = hw.pass_result(scored, self._view.get("barStarts") or [], speed, self.level, self.max_level, before, stats)
        self._passes += 1
        res.update(pass_no=self._passes, section=self._view.get("name", ""), ghosts=len(events) - len(scored),
                   at=round(self.clock(), 3),
                   partial=bool(stats.get("partial")) if stats and "partial" in stats
                   else bool(self._expect - {str(e.get("id")) for e in events}))
        if res["new_best"] and not res["partial"]:
            bests[key] = {"accuracy": res["accuracy"], "best_streak": res["best_streak"], "t": time.strftime("%Y-%m-%dT%H:%M:%S")}
            self._write()
        self._results = res
        self.resultsChanged.emit()

    @Slot()
    def dismissResults(self):
        if self._results:
            self._results = {**self._results, "dismissed": True}
            self.resultsChanged.emit()

    # ---------------------------------------------------------------- the owner's choices
    @Slot(int)
    def setLevel(self, n):
        if not self.max_level:
            return
        n = max(1, min(int(n), self.max_level))
        self._saved.setdefault("level", {})[self._raw.get("id", "")] = n
        self._write()
        fn = getattr(self.live, "setLevel", None) if self.live is not None else None
        if fn is not None:
            fn(n)
        self._build()

    @Slot(bool)
    def setWait(self, on):
        self._wait = bool(on)
        fn = getattr(self.live, "setWait", None) if self.live is not None else None
        if fn is not None:
            fn(self._wait)
        self.optionsChanged.emit()

    @Slot(bool)
    def setReducedMotion(self, on):
        self._saved["reduced_motion"] = bool(on)
        self._write()
        self.optionsChanged.emit()

    @Slot(str, str)
    def nextStep(self, kind, arg):
        """The results card's next step, done: level-up/level-down (arg: the level), speed-up, slower,
        drill (arg: bars "i-j" from 0); again and film only close the card."""
        if kind in ("level-up", "level-down") and arg:
            self.setLevel(int(arg))
        elif kind == "speed-up":
            self.act("faster", "")
        elif kind == "slower":
            self.act("slower", "")
        elif kind == "drill" and arg:
            self.act("loop", arg)
        self.dismissResults()
