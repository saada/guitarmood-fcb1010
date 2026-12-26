"""GIG (experiments D110) as the `gig` context property: pick a song, play it start to finish with the
guitar taken out, the note highway over the whole tab, and a big score at the end (gig.py has the rules).

The judge is the live judge (live_bridge.Live, D108/D109): while a song plays, app.py's practice() hands
it the run (GigRun: its player, the whole song as one Section, its speed), and every noteJudged scores
points here. Nothing is judged twice: the points, the multiplier and the stars are read off the judge's
verdicts and its passEnded.

Phases: list (the songs) -> loading (the tab, the grid, the record's level; a few hundred ms, the
first time a song's level is measured ~1 s) -> countin (4 beats at the song's tempo) -> playing <->
paused -> done (the end screen). quit/restart from countin, playing or paused; nothing is kept from a
run that didn't reach the end.

The pedal (fcb_router.Router.gig = Gig.pedal): while GIG is on screen or a song plays, LEARN's bank's
SW1-5 do GIG's jobs (gig.SWITCHES, by phase); anywhere else the press is Practice's as before. No flash,
no new bank.

Nothing polls when no song plays: a run's watcher thread reads the player's position 4 times a second
(the end of the song, the progress) and stops with the run.
"""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

from PySide6.QtCore import Property, QObject, Qt, QTimer, Signal, Slot

from . import gig as g
from . import retune

PHASES = ("list", "loading", "countin", "playing", "paused", "done")
RUNNING = ("countin", "playing", "paused")
WATCH_S = 0.25        # the run's watcher: the player's position, 4 times a second
END_EARLY_S = 0.3     # song s before the record's end the pass is closed (every note's window has shut by then)
SETTLE_MS = 150       # after the last pass ends: judgements still queued from the judge's threads land first
COUNT_LAG_S = 0.0     # the record starts this long after the count's last beat (pw-play's own start-up is
                      # ~0.1 s, the same as mpv's unpause through the rig's quantum: not measured apart, D110)


class ClockPlayer:
    """No rig (GUITARMOOD_NO_RIG, tests): the song's clock alone, paused at 0 until play()."""

    def __init__(self, end, speed, clock=time.monotonic):
        self.end, self.speed, self.clock = float(end), float(speed), clock
        self._pos, self._t0, self._closed = 0.0, None, False

    def position(self):
        if self._closed:
            return None
        if self._t0 is None:
            return self._pos
        return min(self.end, self._pos + (self.clock() - self._t0) * self.speed)

    def set_speed(self, speed):
        going = self._t0 is not None
        self.pause()
        self.speed = float(speed)
        if going:
            self.play()

    def play(self):
        if self._t0 is None and not self._closed:
            self._t0 = self.clock()

    def pause(self):
        if self._t0 is not None:
            self._pos, self._t0 = self.position(), None

    def alive(self):
        return not self._closed and (self.position() or 0.0) < self.end - 1e-3

    def close(self):
        self._closed = True


class MpvPlayer:
    """The record (its Backing, the guitar taken out, when there is one) through practice.Mpv: from 0 to the
    song's end once, paused until the count-in ends; its own IPC socket beside Practice's."""

    def __init__(self, record, end, speed, gain_db):
        from .board import qr  # noqa: F401 - the rig repo on sys.path
        import practice
        runtime = Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp")
        self.p = practice.Mpv(record, 0.0, end, speed, gain_db, sock=runtime / f"fcb-gig-{os.getpid()}.sock", loop=False,
                              paused=True)

    def position(self):
        return self.p.position()

    def set_speed(self, speed):
        self.p.set_speed(speed)

    def play(self):
        self.p.play()

    def pause(self):
        try:
            self.p.command("set_property", "pause", True)
        except (OSError, RuntimeError, ValueError):
            pass

    def alive(self):
        return self.p.alive()

    def close(self):
        self.p.close()


class GigRun:
    """What the live judge reads while a song plays (live_bridge's practice() contract: player, now, speed,
    capture, notify, grids_dir). fixed_level: the judge keeps the chosen level (no auto step, D110)."""

    fixed_level = True
    passes = None
    _turn = None
    capture = None

    def __init__(self, player, view, speed, grids_dir, notify=None):
        self.player = player
        self.view = view
        s = view["section"]
        self.now = {"key": view["id"], "section": s, "a": 0.0, "first": float(view.get("first_note") or 0.0),
                    "b": float(s["end"]), "loop": None}
        self.speed = float(speed)
        self.grids_dir = Path(grids_dir)
        self.notify = notify or (lambda text: None)
        self.on = True

    def click_lag(self):
        """The Backing's encoder delay against the beats' clock (D60), for the metronome."""
        if not self.view.get("backing"):
            return 0.0
        import studio
        return studio.stem_lag(self.view["song"])


def write_grid(view, grids_dir):
    """The run's beat grid where the live judge reads a Section's (practice_coach.cached_grid), so the judge
    and the highway ask for the same notes at a level (highway_bridge.required_ids)."""
    from .board import qr  # noqa: F401
    import practice_coach as pc
    path = pc._grid_file(view["section"], grids_dir)
    grid = view.get("grid") or {}
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"beats": grid.get("beats") or [], "downbeats": grid.get("downbeats") or [],
                                   "steady": True, "first_note": float(view.get("first_note") or 0.0), "gig": True}))
        tmp.replace(path)
    except OSError:
        pass
    return path


def cues_on():
    """practice-state.json's "cues" (default on): `practice.py cues off` silences GIG's sounds too."""
    try:
        from .board import qr  # noqa: F401
        import practice
        st = json.loads(practice.SECTION.with_name("practice-state.json").read_text())
        return bool(st.get("cues", True))
    except (OSError, ValueError, ImportError):
        return True


class Gig(QObject):
    changed = Signal()
    songsChanged = Signal()         # the song list (apart from state: a judged note never rebuilds the cards)
    practiseIn = Signal(str)        # a Section id: Main.qml opens LEARN's stage on it (the hardest stretch)
    _pedalJob = Signal(str)         # a pedal press, from the router's thread
    _loaded = Signal("QVariant")    # the loading thread's view (or its error)
    _watchEnd = Signal()            # the watcher saw the song's end
    _tabJob = Signal(str, str, str)  # (kind, song, json or "!why"): notes.py read or imported a tab file
    _say = Signal(str)              # a status line from another thread (the loader, the judge's notify)

    def __init__(self, live=None, highway=None, learn_highway=None, act=None, stop_learn=None, sound=None, play_sound=None,
                 count_sound=None, no_rig=False, store=None, grids_dir=None, player_factory=None, view_loader=None,
                 songs_loader=None, clock=time.monotonic, parent=None, shift=None, tab_tool=None):
        """live: the live judge (or a FakeLive); highway: GIG's own highway_bridge.Highway; learn_highway: LEARN's,
        let go of the judge while a song plays; act(action, arg): a Practice action (the bridge's shortsAction);
        sound(sound, None, name): the song's preset (the router's ("sound", ...)); play_sound(name)
        and count_sound(dir, name): the cues (None: silent); store: GIG's dir (gig.gig_dir()); shift(): the rig's
        pitch shift now (the frets fit it, D115); tab_tool(*args): notes.py's tracks / import (notes_bridge.run_tabs)."""
        super().__init__(parent)
        self.live = live
        self.hwy = highway
        self.learn_hwy = learn_highway
        self.act = act or (lambda action, arg: None)
        self.stop_learn = stop_learn or (lambda: None)
        self.sound = sound or (lambda snd, pitch, name: None)
        self.play_sound = play_sound
        self.count_sound = count_sound
        self.no_rig = bool(no_rig)
        self.dir = Path(store) if store else g.gig_dir()
        self.grids_dir = Path(grids_dir) if grids_dir else self.dir / "grids"
        self.records = g.Records(self.dir / "records.json")
        self.player_factory = player_factory
        self.shift = shift or (lambda: None)
        self.metronome = None  # () -> (sound, dB): the count-in is the metronome's (app.py)
        self.view_loader = view_loader or (lambda song, speed: g.song_view(song, speed, shift=self.shift()))
        self.tab_tool = tab_tool
        self._picker = None  # a tab file with several guitar tracks: {song, file, title, tracks, pick}
        self._tab_busy = False
        self._tabJob.connect(self._tab_done)
        self.songs_loader = songs_loader or g.songs
        self.clock = clock
        self._lock = threading.Lock()
        self._phase = "list"
        self._shown = False
        self._songs = []
        self._songs_read = False
        self._song = ""
        prefs = self.records.data.get("prefs") or {}
        self._level = int(prefs.get("level") or 3)
        self._speed = int(prefs.get("speed") or 100)
        self._slowest = self._speed  # over the run: what its record counts as
        if highway is not None:
            highway.on_speed = self.nudgeSpeed
        self._status = ""
        self._view = None
        self._run = None
        self._player = None
        self._feed = None
        self._tally = g.Tally()
        self._stats = None
        self._result = {}
        self._count = 0
        self._count_n = g.COUNT_IN
        self._beat = g.DEFAULT_BEAT
        self._started_live = False
        self._learn_live = None
        self._watch_stop = threading.Event()
        self._watch = None
        self._ending = False
        self._run_no = 0
        self._last_step = None    # {mult, at}: the × that just went up (the pop, the sound)
        self._t_press = None      # the start press (D110's start-up latency)
        self.timings = {}         # press -> loading done -> count-in shown -> record playing (s), for the bench
        self._countTimer = QTimer(self, singleShot=False, timeout=self._count_tick)
        self._pedalJob.connect(self.job, Qt.QueuedConnection)
        self._loaded.connect(self._begin, Qt.QueuedConnection)
        self._watchEnd.connect(self._song_end, Qt.QueuedConnection)
        self._say.connect(self._set_status, Qt.QueuedConnection)

    # ---------------------------------------------------------------- what QML reads
    @Property("QVariantMap", notify=changed)
    def state(self):
        return self._state()

    @Property("QVariantList", notify=songsChanged)
    def songs(self):
        """The song cards (gig.songs): their own property, so the per-note state changes never touch them."""
        return self._songs

    @Property(QObject, constant=True)
    def model(self):
        """GIG's note highway (highway_bridge.Highway over the whole song): HighwayView's model."""
        return self.hwy

    @Property(QObject, notify=changed)
    def feed(self):
        """The judge the highway follows while a song plays (the live judge, or a replay in tests)."""
        return self._feed or self.live

    def _card(self):
        return next((c for c in self._songs if c["id"] == self._song), None)

    def _source(self):
        c = self._card() or {}
        if self._view is not None and self._view.get("song") == self._song:
            return "file" if self._view.get("source") == "file" else "auto"
        return "file" if c.get("tab") == "file" else "auto"

    def _state(self):
        card = self._card() or {}
        tally = self._tally.live()
        nxt = g.next_speed(self._speed)
        req = int((self.hwy.view or {}).get("required") or 0) if self.hwy is not None and self._view else 0
        rec = self.records.get(self._song, self._level, self._speed, self._source()) if self._song else None
        return {"phase": self._phase, "shown": self._shown, "songCount": len(self._songs), "song": self._song,
                "index": next((i for i, c in enumerate(self._songs) if c["id"] == self._song), -1), "card": card,
                "level": self._level, "levels": g.LEVELS, "levelName": g.LEVEL_NAMES.get(self._level, ""),
                "levelWords": g.LEVEL_WORDS.get(self._level, ""), "speed": self._speed, "nextSpeed": nxt,
                "speeds": list(g.SPEEDS), "speedMin": g.SPEED_MIN, "speedTop": g.SPEED_TOP, "slowest": self._slowest, "source": self._source(), "guessed": self._source() != "file",
                "record": ({"score": rec["score"], "scoreText": g.group(rec["score"]), "stars": rec["stars"]} if rec else {}),
                "status": self._status, "picker": self._picker, "tabBusy": self._tab_busy, "run": {**tally, "total": req, "count": self._count, "countOf": self._count_n,
                                                "beat": self._beat, "step": self._last_step or {}, "runNo": self._run_no},
                "result": self._result, "lines": g.end_lines(self._result) if self._result else [],
                "jobs": {str(sw): job for sw, job in g.SWITCHES.get(self._pedal_phase(), {}).items()},
                "busy": self._phase in RUNNING or self._phase == "loading"}

    def _pedal_phase(self):
        return "list" if self._phase == "loading" else self._phase

    def _changed(self):
        self.changed.emit()

    # ---------------------------------------------------------------- the songs
    @Slot()
    def refresh(self):
        """Read the songs again (and their records at the speed chosen)."""
        try:
            self._songs = self.songs_loader(self.records, self._speed)
        except Exception as e:  # noqa: BLE001 - said on the page
            self._songs, self._status = [], f"Couldn't read the songs: {e}"
        self._songs_read = True
        if self._songs and not any(c["id"] == self._song for c in self._songs):
            self._song = self._songs[0]["id"]
        self.songsChanged.emit()
        self._changed()

    @Slot(bool)
    def setShown(self, on):
        """GIG is on screen (Main.qml): it has the pedal's LEARN bank while it is (or while a song plays)."""
        self._shown = bool(on)
        if self._shown and not self._songs_read:
            self.refresh()
        else:
            self._changed()

    def armed(self):
        return self._shown or self._phase in RUNNING or self._phase == "loading"

    @Slot(str)
    def select(self, song_id):
        if self._phase in RUNNING or self._phase == "loading":
            return
        if any(c["id"] == song_id for c in self._songs):
            self._song = song_id
            if self._phase == "done":
                self._phase, self._result = "list", {}
            self._changed()

    @Slot()
    def nextSong(self):
        self._step_song(1)

    @Slot()
    def prevSong(self):
        self._step_song(-1)

    def _step_song(self, d):
        if not self._songs or self._phase in RUNNING or self._phase == "loading":
            return
        i = next((k for k, c in enumerate(self._songs) if c["id"] == self._song), -1)
        self._song = self._songs[(i + d) % len(self._songs)]["id"]
        self._phase, self._result = "list", {}
        self._changed()

    def _prefs(self):
        self.records.data["prefs"] = {"level": self._level, "speed": self._speed}
        self.records._write()

    @Slot(int)
    def setLevel(self, n):
        """Difficulty, before a run: live_levels' 1 (anchors) .. 5 (every note). Fixed while a song plays."""
        if self._phase in RUNNING or self._phase == "loading":
            return
        self._level = max(1, min(g.LEVELS, int(n)))
        self._prefs()
        self._changed()

    @Slot(int)
    def setSpeed(self, pct):
        """Any time, also while the song plays (D116): the record, the lanes and the judge follow at once. The
        run's score then counts at the slowest speed it was played at."""
        if self._phase == "loading":
            return
        pct = max(g.SPEED_MIN, min(g.SPEED_TOP, int(round(int(pct) / g.SPEED_STEP)) * g.SPEED_STEP))
        if pct == self._speed:
            return
        self._speed = pct
        self._prefs()
        if self._phase not in RUNNING:
            return self.refresh()
        self._slowest = min(self._slowest, pct)
        try:
            self._player.set_speed(pct / 100.0)
        except (AttributeError, OSError, RuntimeError, ValueError):
            pass  # a player gone is the watcher's to see
        self._run.speed = pct / 100.0
        if self.hwy is not None:
            self.hwy.set_speed(pct / 100.0)
        self._changed()

    @Slot(int)
    def nudgeSpeed(self, steps):
        self.setSpeed(self._speed + int(steps) * g.SPEED_STEP)

    @Slot()
    def cycleSpeed(self):
        self.setSpeed(g.next_speed(self._speed))

    # ---------------------------------------------------------------- the pedal
    def pedal(self, action):
        """fcb_router's hook (its thread): LEARN's bank's SW1-5 while GIG has the pedal -> the press's words, or
        None (not GIG's: Practice answers it). The job itself runs on the UI thread."""
        if action not in g.SW_OF_ACTION:
            return None
        with self._lock:
            if not self.armed():
                return None
            job = g.job_of(self._pedal_phase(), action)
        if not job:
            return "GIG: that switch rests while the song plays"
        self._pedalJob.emit(job)
        return f"GIG: {g.JOB_WORDS.get(job, (job.upper(),))[0]}"

    def foot_ctx(self):
        """What state.py's foot strip needs (the Bridge copies it into rig.practice_ctx["gig"]): None when GIG
        hasn't the pedal."""
        if not self.armed():
            return None
        return {"phase": self._pedal_phase(), "level": self._level, "speed": self._speed,
                "next_speed": g.next_speed(self._speed)}

    @Slot(str)
    def job(self, job):
        """A GIG job, from the pedal or the foot strip (keys "gig:<job>"): gig.SWITCHES's words."""
        job = job[4:] if job.startswith("gig:") else job
        fn = {"start": self.start, "again": self.start, "easier": lambda: self.setLevel(self._level - 1),
              "harder": lambda: self.setLevel(self._level + 1), "speed": self.cycleSpeed, "next-song": self.nextSong,
              "pause": self.pause, "resume": self.resume, "restart": self.restart, "quit": self.quit,
              "practise": self.practise}.get(job)
        if fn is not None:
            fn()

    # ---------------------------------------------------------------- a real tab for the song chosen (D115)
    def _tab_run(self, kind, song, *args):
        tool = self.tab_tool
        if tool is None:
            from .notes_bridge import run_tabs as tool
        self._tab_busy = True
        self._changed()

        def run():
            try:
                self._tabJob.emit(kind, song, json.dumps(tool(*args)))
            except Exception as e:  # noqa: BLE001 - said on the page
                self._tabJob.emit(kind, song, "!" + str(e))
        threading.Thread(target=run, daemon=True, name=f"gig-tab-{kind}").start()

    @Slot(str)
    def importTab(self, url):
        """A Guitar Pro or MusicXML file for the song chosen: its tracks first, and with several the owner picks."""
        from .notes_bridge import _local
        import tabs
        if not self._song or self._tab_busy or self._phase in RUNNING or self._phase == "loading":
            return
        path = _local(url)
        name = Path(path).name
        if not path.lower().endswith(tabs.EXTS):
            self._status = f"{name} isn't a Guitar Pro or MusicXML file"
            return self._changed()
        self._picker, self._status, self._tab_file = None, f"Reading {name}…", path
        self._tab_run("tracks", self._song, "tracks", path)

    @Slot(int)
    def chooseTrack(self, index):
        pk = self._picker
        if pk and index >= 0 and not self._tab_busy:
            self._picker, self._status = None, f"Laying {Path(pk['file']).name} on the record…"
            self._tab_run("import", pk["song"], "import", pk["song"], pk["file"], "--track", str(index))

    @Slot()
    def cancelImport(self):
        self._picker, self._status = None, ""
        self._changed()

    @Slot(str, str, str)
    def _tab_done(self, kind, song, result):
        self._tab_busy = False
        if result.startswith("!"):
            self._status = f"The tab didn't load: {result[1:]}"
            return self._changed()
        r = json.loads(result)
        if kind == "tracks":
            ts = [t for t in r["tracks"] if t["notes"]]
            if not ts:
                self._status = "No track in that file has notes"
                return self._changed()
            self._picker = {"song": song, "file": self._tab_file, "title": r.get("title") or Path(self._tab_file).stem,
                            "tracks": ts, "pick": r["pick"]}
            if len(ts) == 1:
                return self.chooseTrack(ts[0]["index"])
            self._status = ""
            return self._changed()
        import history
        import tabs
        history.record("tab", f"Tab · {song}: imported", [tabs.tab_path(song), tabs.settings_path(song)])
        self._status = f"Real tab in: {r['track_name'] or 'track ' + str(r['track'] + 1)}, {r['tuning']}, {r['played']} bars"
        self._view = None if self._view is not None and self._view.get("song") == song else self._view
        self.refresh()

    # ---------------------------------------------------------------- a run
    @Slot()
    def start(self):
        """Play the song chosen: loading (off the UI thread) -> the count-in -> the song."""
        if self._phase in RUNNING or self._phase == "loading" or not self._song:
            return
        self._t_press = self.clock()
        self.timings = {}
        self._phase, self._result, self._status = "loading", {}, ""
        self._tally, self._stats, self._last_step = g.Tally(), None, None
        self._slowest = self._speed
        self._changed()
        song, speed = self._song, self._speed / 100.0
        self.stop_learn()  # LEARN's loop (if it plays) stops: one record at a time
        threading.Thread(target=self._load, args=(song, speed), daemon=True, name="gig-load").start()

    def _load(self, song, speed):
        try:
            view = self.view_loader(song, speed)
            if not view.get("tab"):
                view = self._transcribe(song, speed, view)
            gain = 0.0 if self.no_rig or self.player_factory is not None else self._gain(view)
            write_grid(view, self.grids_dir)
            view["gain_db"] = gain
            if self.hwy is not None:  # the highway's gems for the whole song, built here, not on the UI thread
                view["_built"] = self.hwy.compute(view, self._level)
            self._loaded.emit(view)
        except Exception as e:  # noqa: BLE001 - said on the page
            self._loaded.emit({"error": f"{type(e).__name__}: {e}"})

    def _transcribe(self, song, speed, view):
        """No tab yet: NOTES' transcription of the guitar stem (D61), as NOTES runs it (nice 19, a few minutes)."""
        if self.no_rig or self.player_factory is not None:
            return view
        import subprocess
        from .notes_bridge import ROOT
        self._say.emit("No tab yet: transcribing the guitar stem (a few minutes)")
        subprocess.run(["nice", "-n", "19", "uv", "run", "--quiet", str(ROOT / "notes.py"), "transcribe", song],
                       capture_output=True, text=True, timeout=1800)
        return self.view_loader(song, speed)

    def _gain(self, view):
        """The record's gain to the practice level (practice.measure, as a Section's): measured once per file."""
        from .board import qr  # noqa: F401
        import practice
        path = Path(view.get("backing") or view["record"])
        cache = self.dir / "gains.json"
        try:
            gains = json.loads(cache.read_text())
        except (OSError, ValueError):
            gains = {}
        st = path.stat()
        key = f"{path}|{st.st_mtime_ns}|{st.st_size}"
        if key not in gains:
            lufs, peak = practice.measure(path, 0.0, float(view["section"]["end"]))
            gains[key] = practice.gain_for(lufs, peak)
            try:
                self.dir.mkdir(parents=True, exist_ok=True)
                cache.write_text(json.dumps(gains, indent=1))
            except OSError:
                pass
        return float(gains[key])

    def _begin(self, view):
        """The UI thread, the song loaded: its player (paused), the judge on it, the highway on it, the count-in."""
        if self._phase != "loading":
            return  # quit while it loaded
        if view.get("error"):
            self._phase, self._status = "list", f"Couldn't start: {view['error']}"
            self._changed()
            return
        if not view.get("tab"):
            self._phase, self._status = "list", view.get("status") or "No tab for this song yet"
            self._changed()
            return
        self.timings["loaded"] = self.clock() - self._t_press
        self._view = view
        speed = self._speed / 100.0
        end = float(view["section"]["end"])
        try:
            if self.player_factory is not None:
                self._player = self.player_factory(view, speed)
            elif self.no_rig:
                self._player = ClockPlayer(end, speed, clock=self.clock)
            else:
                self._player = MpvPlayer(view.get("backing") or view["record"], end, speed, float(view.get("gain_db") or 0.0))
        except Exception as e:  # noqa: BLE001 - said
            self._phase, self._status = "list", f"The record didn't start: {e}"
            self._changed()
            return
        if not view.get("backing"):
            self._status = "No Backing yet: the record plays with its own guitar (STUDIO makes one)"
        self._run = GigRun(self._player, view, speed, self.grids_dir, notify=self._notify)
        self._run_no += 1
        self._phase = "countin"  # from here the judge's practice() is this run (its level is saved under the song)
        # the song's preset, as a Section's (D100). Its pitch is only said: the rig's is the owner's (D124, D138)
        snd = g.song_sound(view["song"]) if self.player_factory is None and not self.no_rig else {}
        if snd.get("sound"):
            self.sound(snd["sound"], None, view.get("title", ""))
        st, rig = snd.get("pitch_st"), self.shift()
        if st is not None and rig is not None and (note := retune.record_note(int(st), rig)):
            self._status = f"{self._status}. {note}" if self._status else note
        # the highway over the whole song, at the level chosen, on the judge
        if self.hwy is not None:
            built = view.pop("_built", None)
            self.hwy.load = lambda: view
            self.hwy._saved.setdefault("level", {})[view["id"]] = self._level
            if built is not None and built[0].get("level") == self._level:
                self.hwy.adopt(view, built)
            else:
                self.hwy.refresh()
        self._attach_feed()
        self._beat = g.beat_period(view)
        self.timings["countin"] = self.clock() - self._t_press
        self._count_in()

    def _count_in(self):
        """COUNT_IN beats at the song's tempo (at the speed chosen): big on screen, and heard when cues are on."""
        speed = self._speed / 100.0
        self._count_n = self._count = g.COUNT_IN
        self._phase = "countin"
        self._changed()
        if self.count_sound is not None and cues_on():
            try:
                sound, level = self.metronome() if self.metronome else ("wood", 0.0)
                name = g.count_in_file(self._beat / speed, self.dir / "count", sound=sound, level_db=level)
                self.count_sound(self.dir / "count", name)
            except Exception:  # noqa: BLE001 - the count is on screen too
                pass
        self._countTimer.setInterval(max(150, int(round(1000 * self._beat / speed))))
        self._countTimer.start()

    def _attach_feed(self):
        """The judge listens to this run: LEARN's highway lets go of it, GIG's takes it at GIG's level."""
        feed = self._feed or self.live
        if feed is None:
            return
        if self._feed is None and self.learn_hwy is not None and getattr(self.learn_hwy, "live", None) is feed:
            self._learn_live = feed
            self.learn_hwy.set_live(None)
        hold = getattr(feed, "hold", None)
        if hold is not None:
            hold(True)  # the song's clock holds at 0 through the count-in (the player is paused)
        if self.hwy is not None:
            self.hwy.set_live(feed)  # tells the judge the highway's level (saved for this song before its build)
            if getattr(self.hwy, "wait", False):
                self.hwy.setWait(False)
        elif hasattr(feed, "setLevel"):
            feed.setLevel(self._level)
        feed.noteJudged.connect(self._judged)
        if hasattr(feed, "passEnded"):
            feed.passEnded.connect(self._pass_ended)
        if self._feed is None and hasattr(feed, "start") and not getattr(feed, "listening", True) and not self.no_rig:
            feed.start()  # live mode on for the song (and off again after, as it was)
            self._started_live = True

    def _detach_feed(self):
        feed = self._feed or self.live
        if feed is None:
            return
        for sig, slot in ((getattr(feed, "noteJudged", None), self._judged), (getattr(feed, "passEnded", None), self._pass_ended)):
            if sig is not None:
                try:
                    sig.disconnect(slot)
                except (RuntimeError, TypeError):
                    pass
        hold = getattr(feed, "hold", None)
        if hold is not None:
            hold(False)
        if self.hwy is not None:
            self.hwy.set_live(None)
        if self._started_live:
            feed.stop()
            self._started_live = False
        if self._learn_live is not None and self.learn_hwy is not None:
            self.learn_hwy.set_live(self._learn_live)  # LEARN's level and wait mode back on the judge
            self._learn_live = None

    def _count_tick(self):
        if self._phase != "countin":
            self._countTimer.stop()
            return
        self._count -= 1
        if self._count > 0:
            self._changed()
            return
        self._countTimer.stop()
        self._go()

    def _go(self):
        """The count is over: the record plays and the song clock runs."""
        self._phase = "playing"
        if self._player is not None:
            self._player.play()
        hold = getattr(self._feed or self.live, "hold", None)
        if hold is not None:
            hold(False)
        self.timings.setdefault("playing", self.clock() - self._t_press)
        self._changed()
        if self._watch is None:
            self._start_watch()

    def _start_watch(self):
        self._watch_stop.clear()
        self._ending = False
        player, end = self._player, float(self._view["section"]["end"]) if self._view else 0.0
        stop = self._watch_stop

        def loop():
            while not stop.wait(WATCH_S):
                try:
                    alive = player.alive()
                    pos = player.position() if alive else None
                except Exception:  # noqa: BLE001 - a player gone is the end
                    alive, pos = False, None
                if not alive or (pos is not None and pos >= end - END_EARLY_S):
                    self._watchEnd.emit()
                    return
        self._watch = threading.Thread(target=loop, daemon=True, name="gig-watch")
        self._watch.start()

    def _stop_watch(self):
        self._watch_stop.set()
        w, self._watch = self._watch, None
        if w is not None and w is not threading.current_thread():
            w.join(1)

    def _notify(self, text):
        self._say.emit(str(text))  # any thread (the live judge's)

    def _set_status(self, text):
        self._status = text
        self._changed()

    # ---------------------------------------------------------------- what the judge says
    def _judged(self, e):
        if self._phase not in RUNNING:
            return
        r = self._tally.add(dict(e or {}))
        if r is None:
            return
        if r["stepped"]:
            self._last_step = {"mult": r["mult"], "at": round(self.clock(), 3), "streak": r["streak"]}
        if r["milestone"] and self.play_sound is not None and cues_on():
            self.play_sound(g.SOUND_STREAK)  # one short sound per × step (and every 50 after), never per note
        self._changed()

    def _pass_ended(self, s):
        if self._phase in RUNNING:
            self._stats = dict(s or {})

    @Slot()
    def finishNow(self):
        """Tests and the bench: the song's end, now (as the watcher sees it)."""
        self._song_end()

    def _song_end(self):
        if self._phase not in ("playing", "paused") or self._ending:
            return
        self._ending = True
        feed = self._feed or self.live
        fin = getattr(feed, "finishPass", None) or getattr(feed, "finish", None)
        if fin is not None:
            try:
                fin()  # every note still open judged (a miss), then passEnded: the whole song as one pass
            except Exception:  # noqa: BLE001 - the tally has what was judged
                pass
        QTimer.singleShot(SETTLE_MS, self._final)

    def _final(self):
        if self._phase not in ("playing", "paused"):
            return
        view = self._view or {}
        total = int((self.hwy.view or {}).get("required") or 0) if self.hwy is not None else None
        self._teardown()
        card = self._card() or {"id": view.get("song", ""), "title": view.get("title", ""), "artist": view.get("artist", "")}
        source = "file" if view.get("source") == "file" else "auto"
        before = self.records.get(self._song, self._level, self._slowest, source)
        res = g.end_result(self._tally, self._stats, before, song={**card, "id": self._song}, level=self._level,
                           speed=self._slowest, source=source, bars=view.get("bars"), end=view.get("to"), notes=total or None)
        new, _ = self.records.offer(res)
        res["newRecord"] = new and before is not None
        res["firstRecord"] = new and before is None
        if res["newRecord"] and self.play_sound is not None and cues_on():
            self.play_sound(g.SOUND_RECORD)
        self._result = res
        self._phase = "done"
        if self._songs_read:
            self._songs = self.songs_loader(self.records, self._speed)
            self.songsChanged.emit()
        self._changed()

    def _teardown(self):
        self._countTimer.stop()
        self._stop_watch()
        self._run = None  # the judge's practice() is LEARN's again before LEARN's highway takes the judge back
        self._detach_feed()
        p, self._player = self._player, None
        if p is not None:
            try:
                p.close()
            except Exception:  # noqa: BLE001
                pass
        self._run = None

    def current_run(self):
        """app.py's practice(): this run while a song plays (the live judge hears it), else None."""
        return self._run

    # ---------------------------------------------------------------- the pedal's other jobs
    @Slot()
    def pause(self):
        if self._phase == "countin":
            self._countTimer.stop()
            self._phase = "paused"
            self._changed()
            return
        if self._phase != "playing":
            return
        if self._player is not None:
            self._player.pause()
        hold = getattr(self._feed or self.live, "hold", None)
        if hold is not None:
            hold(True)
        self._phase = "paused"
        self._changed()

    @Slot()
    def resume(self):
        """Play on: a 4-beat count first, so the hands are ready (the record holds where it stopped)."""
        if self._phase != "paused":
            return
        self._count_in()

    @Slot()
    def togglePause(self):
        self.resume() if self._phase == "paused" else self.pause()

    @Slot()
    def restart(self):
        if self._phase not in RUNNING:
            return
        self._teardown()
        self._phase = "list"
        self.start()

    @Slot()
    def quit(self):
        """Back to the songs: a run that didn't reach the end keeps no record."""
        if self._phase in RUNNING:
            self._teardown()
        self._phase, self._result = "list", {}
        self._changed()

    @Slot()
    def back(self):
        """The end screen's BACK TO THE SONGS."""
        if self._phase == "done":
            self._phase, self._result = "list", {}
            self._changed()

    @Slot()
    def practise(self):
        """The end screen's PRACTICE: the hardest stretch as a LEARN Section (the library's when one covers it, else
        a new one), then LEARN's stage on it."""
        h = (self._result or {}).get("hardest")
        if not h or self._phase != "done":
            return
        try:
            sid = self._section_for(h)
        except Exception as e:  # noqa: BLE001 - said on the end screen
            self._status = f"Couldn't make the Section: {e}"
            self._changed()
            return
        self.act("select", sid)
        self.practiseIn.emit(sid)

    def _section_for(self, h):
        from .board import qr  # noqa: F401
        import studio
        t0, t1 = float(h["t0"]), float(h["t1"])
        for s in studio.sections_of(self._song):
            a, b = float(s.get("first_note", s["cue"])), float(s["end"])
            if a <= t0 + 0.05 and b >= t1 - 0.05 and (b - a) <= 3 * (t1 - t0) + 1.0:
                return s["id"]
        title = (self._card() or {}).get("title") or self._song
        bpm = 60.0 / self._beat if self._beat else None
        s = studio.save_section(self._song, f"{title} {g.bars_words(h).lower()} (gig)", t0, t1, bpm=bpm)
        return s["id"]

    # ---------------------------------------------------------------- tests, the audit, the bench
    def demo(self, feed, song=None, phase="playing", at=None, result=None):
        """A run on a replayed judge (tests/fixtures/fake_live.py): no record plays, no sound. phase "playing"
        (at: song s, everything judged by then), "done" (the whole song, then the end screen), "countin"."""
        if song:
            self._song = song
        self._feed = feed
        self.player_factory = self.player_factory or (lambda view, speed: ClockPlayer(view["section"]["end"], speed, clock=self.clock))
        view = self.view_loader(self._song, self._speed / 100.0)
        write_grid(view, self.grids_dir)
        self._t_press = self.clock()
        self._phase = "loading"
        self._tally, self._stats = g.Tally(), None
        self._begin(view)
        return view

    def shutdown(self):
        if self._phase in RUNNING:
            self._teardown()
