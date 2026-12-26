"""GuitarMood: open it and the rig starts; close it and the rig is saved and shut down.

  uv run guitarmood                 start (or join) the rig and show the board
  uv run guitarmood install         add GuitarMood to the Omarchy launcher (+ Hyprland rules)
  uv run guitarmood uninstall       take it out again
  uv run guitarmood covers          fetch the presets' album covers (Cover Art Archive; kept locally)

Environment, for testing without the rig:
  GUITARMOOD_NO_RIG=1               display only: never start or stop the rig
  GUITARMOOD_MIDI_SOURCE="cmd ..."  read aseqdump-format lines from a command (a replayed log)
  GUITARMOOD_CAPTURE_SOURCE="cmd"   calibrate from a command's raw float32 mono 48 kHz (not pw-record)
  GUITARMOOD_GUITARS=DIR            saved guitars and the active one here (not ~/.config/guitarmood/guitars)
  GUITARMOOD_PANEL=NAME             open that place (Main.qml open(), D105): a mode (play|learn|film|tone,
                                    learn-home, learn-stage), a page (shorts = practice options, studio, notes,
                                    progress, pipeline, takes, cameras, setup = getstarted, drops, fcb, games), doctor (its sheet),
                                    or a sheet (guitars|history|pitch|setlist|plan|phone); GUITARMOOD_HIGHWAY=1 the note highway in
                                    LEARN's stage with no loop playing (tests, snapshots; GUITARMOOD_FAKE_LIVE, tests/fixtures/fake_live.py);
                                    GUITARMOOD_GAMES_DEMO=round:hunt (with PANEL=games): a mini-game's pinned state (D111)
  GUITARMOOD_CALIBRATE=1  start calibrating
  GUITARMOOD_SHORT=TAKE_DIR         open TAKES on that Take's SHORT preview (QC and UPLOAD, D77); with
                                    GUITARMOOD_SHORT_CONFIRM=1 show its "upload anyway?" (never uploads)
  GUITARMOOD_YOUTUBE_STATUS="..."   youtube.py status's answer, without asking Google (snapshots)
  GUITARMOOD_FILM_SHOTS=DIR         FILM IT's camera snapshots are DIR/<angle>.jpg (no camera is opened)
  GUITARMOOD_NOISE=1                measure the active guitar's noise for its gate (with the panel)
  GUITARMOOD_TUNER=1                press the tuner switch at start (the tuner reads GUITARMOOD_CAPTURE_SOURCE)
  GUITARMOOD_FRETWISE=1             SW10 opens the Fretwise bar panel instead of GuitarMood's own tuner
  GUITARMOOD_VIBE_INSTALL=<job id>  press a finished vibe's "Install & play it" once the rig is live
  GUITARMOOD_REMOTE=1               turn the phone remote on at start (remote.py: _HOST, _PORT, _CACHE)
  GUITARMOOD_AUDIT=DIR              the layout audit's probe (audit/probe.py; run tools/layout_audit.py, D93)
"""

import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import Property, QObject, QSocketNotifier, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QFont, QGuiApplication, QIcon
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow  # noqa: F401 - root objects come back as QQuickWindow

from . import calibrate, covers, retune, theme, tuner, turns, vibe
from .board import TOGGLES, Board, peek, qr, t3k
from .engine import Engine, pedal_event
from .state import RigState, learn_view
from .cameras_bridge import Cameras
from .takes_bridge import Takes, needs_confirm
from .remote import Remote
from .notes_bridge import Notes
from .live_bridge import Live
from .highway_bridge import Highway
from .minigames_bridge import Games
from .fcb_setup import FcbSetup
from .health import Health
from .filming_bridge import FilmIt
from .history_bridge import History
from .onboarding_bridge import GetStarted
from .doctor_bridge import Doctor
from .progress_bridge import Progress
from .pipeline_bridge import Pipeline
from .studio_bridge import Studio
from .session_bridge import Session

APP_ID = "guitarmood"
# The board takes the pedals' stream (EXP A/B, the whammy's glide) at most this often (D47), and a
# press at once: nothing polls, a change arms one timer (D98).
FLUSH_MS = 33
LAND_MS = 2  # a press's burst (its address, then what the rig got) lands before the board redraws
HERE = Path(__file__).resolve().parent


def views(qml=None):
    """Which mountable views are in qml/ (D105): Main.qml loads ToneView, SessionRecap, HighwayView and
    MiniGamesView when their file is there, and falls back to VIBE, nothing and LearnStage when it isn't. (The doctor,
    D103, is always there: HelpLayer.qml.)"""
    qml = Path(qml or HERE / "qml")
    return {"doctor": (qml / "DoctorView.qml").is_file(), "tone": (qml / "ToneView.qml").is_file(),
            "recap": (qml / "SessionRecap.qml").is_file(), "highway": (qml / "HighwayView.qml").is_file(),
            "minigames": (qml / "MiniGamesView.qml").is_file(),  # D111: NOTE HUNT, POCKET, SHAPE SHIFTER
            "gig": (qml / "GigView.qml").is_file()}


def make_gig(bridge, live, learn_highway):
    """GIG (D110): its own highway over the whole song, the live judge, the cues, the pedal hook."""
    from .gig_bridge import Gig
    from . import gig as gig_mod
    gdir = gig_mod.gig_dir()
    ghwy = Highway(live=None, act=lambda action, arg: None, load=lambda: {}, store=gdir / "highway.json")
    no_rig = bool(bridge.engine.no_rig)
    play = count = None
    if not no_rig:  # the cues: only with the rig (never in a snapshot, the audit or a test)
        import cues
        play = cues.play
        count_players = {}

        def count(folder, name):
            p = count_players.setdefault(str(folder), cues.Player(cues_dir=folder))
            p(name)

    def stop_learn():
        r = bridge.engine.router
        if r is not None and r.practice is not None and r.practice.on:
            r.inject(("shorts", "stop"))

    def sound(snd, pitch, name):  # (pitch is None: GIG says the record's itself)
        r = bridge.engine.router
        if r is not None:
            r.inject(("sound", snd, pitch, name))

    gig = Gig(live=live, highway=ghwy, learn_highway=learn_highway, act=bridge.shortsAction, stop_learn=stop_learn,
              sound=sound, play_sound=play, count_sound=count, no_rig=no_rig, shift=bridge.pitch_st)
    gig.setParent(bridge)
    bridge.gig = gig
    bridge.engine.gig = gig.pedal
    if bridge.engine.router is not None:
        bridge.engine.router.gig = gig.pedal

    def foot():  # the foot strip's SW1-5 follow GIG's phase (state.py reads practice_ctx["gig"])
        ctx = gig.foot_ctx()
        if bridge.rig.practice_ctx.get("gig") != ctx:
            bridge.rig.practice_ctx = {**bridge.rig.practice_ctx, "gig": ctx}
            bridge._dirty = True
    gig.changed.connect(foot)
    return gig


def current_preset(st):
    """(a short name, the tune agent's description) of the preset the owner is playing."""
    clean = st.clean_pc is not None and st.select > 63
    pc = st.clean_pc if clean else st.heavy_pc
    r = st.board.rigs.get(pc) or {}
    if not r:
        return "", ""
    stem = Path(r.get("_file", "")).stem
    where = f"bank {st.bank}" + (f" SW{st.song_sw}" if st.song_sw else "")
    on = [k for k, v in st.daw.items() if v]
    desc = (f'"{r["name"]}" (rigs/{Path(r.get("_file", "")).name}, its tone.csv row "{stem}", PC {pc}, {where}; '
            f'{"its clean channel" if clean else "the heavy channel"}'
            + (f", scene {st.scene}" if st.scene else "") + (f"; on now in the DAW: {', '.join(on)}" if on else "") + ")")
    return r["name"], desc


def ab_seek(player, pos, tries=40, wait=0.025):
    """Move a just-started player to pos: mpv refuses a seek until the file has loaded (~25 ms here)."""
    for _ in range(tries):
        try:
            player.command("seek", pos, "absolute")
            return True
        except (RuntimeError, OSError, ValueError):
            if not player.alive():
                return False
            time.sleep(wait)
    return False


def practice_level_db(lufs, target=-16.0):
    """The gain that puts a render at Practice's level (-16 LUFS, D54); 0 dB of change if unknown,
    from the house level (-14) the presets are made at."""
    try:
        return round(target - float(lufs), 2)
    except (TypeError, ValueError):
        return target - (-14.0)


class Bridge(QObject):
    stateChanged = Signal()
    statusChanged = Signal()
    themeChanged = Signal()
    finished = Signal()
    _event = Signal(object)
    _status = Signal(object)
    _adopt = Signal(object)
    guitarsChanged = Signal()
    pedalsChanged = Signal()
    tunerChanged = Signal()
    vibeChanged = Signal()
    _vibePatch = Signal(object)
    _restartNow = Signal()
    _calib = Signal(object)
    _noise = Signal(object)
    _tuned = Signal(object)
    shortsChanged = Signal()
    _wake = Signal()  # something the board shows changed (any thread): arm the flush (D98)

    def __init__(self):
        super().__init__()
        # Event-driven, not a 33 ms poll (D98): setting _dirty / _pedal_dirty, or the engine holding a
        # new pedal value, arms one single-shot timer; idle, nothing wakes the app.
        self._flusher = QTimer(self, singleShot=True, timeout=self._flush)
        self._flusher.setTimerType(Qt.PreciseTimer)
        self._last_flush, self._flushing = 0.0, False
        self._wake.connect(self._arm)
        self.board = Board()
        self.rig = RigState(self.board)
        self._state = self.rig.snapshot()
        self._pedalsv = {k: self._state[k] for k in ("expA", "expB")}
        self._pedal_dirty = False
        self._statusv = {"knob": {}, "engine": "starting", "detail": "", "fcb": None, "fcbDetail": "", "warning": "",
                         "pitch": self._pitch_at_start()}
        self._colors, self._stamp = theme.palette(), theme.stamp()
        self._font = theme.font_family()
        self._dirty = False
        self._restore = None  # (bank, switch) to press again after a retune restarts the rig
        self._peek = None  # a bank looked at from the setlist or ↑/↓, not played (D100)
        self.closing = False
        self._event.connect(self._on_event)
        self.fcb_setup = None  # main() sets it (fcb_setup.FcbSetup)
        self.health = None  # main() sets it (health.Health): the footer's health strip
        self.film = None  # main() sets it (filming_bridge.FilmIt): FILM IT (D76)
        self.session = None  # main() sets it (session_bridge.Session): DONE FOR TODAY and the recap (D104)
        self.games = None  # main() sets it (minigames_bridge.Games): the mini-games (D111)
        self._games_table = None
        self._status.connect(self._on_status)
        self._adopt.connect(self._on_adopt)
        self._calib.connect(self._on_calib)
        self._noise.connect(self._on_noise)
        self._tuned.connect(self._on_tuned)
        self._vibePatch.connect(self._on_vibe_patch)
        self._restartNow.connect(self.shutdown)
        self._vibev = {"jobs": [], "selected": "", "log": [], "t3k": {"phase": "unknown"}, "busy": ""}
        self.restart_to = None  # (bank, switch): set by an install; run() re-executes GuitarMood there
        self._goto = os.environ.pop("GUITARMOOD_GOTO", "")  # after a restart: press this once live
        self._vibeTimer = QTimer(self, interval=1000, timeout=self._vibe_poll)
        self._vibeTimer.start()
        threading.Thread(target=self._t3k_check, daemon=True, name="t3k-check").start()
        self.tuner = None  # the running tuner.Tuner while SW10 is on
        self._tunerv = {"on": False}
        self.calibration = None  # the running / last calibrate.Calibration
        self.noise = None  # the running / last calibrate.NoiseMeasure
        self._noisev = None
        self._calibv = None  # what the panel shows about it
        self._guitarsv = {}
        self._refresh_guitars()
        self._shortsv = {}
        self._refresh_shorts()
        self.engine = Engine(self._status.emit, self._event.emit, self._adopt.emit,
                             no_rig=bool(os.environ.get("GUITARMOOD_NO_RIG")),
                             source=os.environ.get("GUITARMOOD_MIDI_SOURCE"))
        self.engine.on_pedals = self._wake.emit  # a held pedal value: flush within FLUSH_MS (D47, D98)
        self._themer = QTimer(self, interval=2000, timeout=self._check_theme)
        self._themer.start()

    # ---------------------------------------------------------------- QML API
    @Property("QVariantMap", notify=stateChanged)
    def state(self):
        return self._state

    @Property("QVariantMap", notify=statusChanged)
    def status(self):
        return self._statusv

    def pitch_st(self):
        """The rig's pitch shift now, in semitones (0: off): what the tabs' frets fit (D115)."""
        return int((self._statusv.get("pitch") or {}).get("st") or 0)

    @Property("QVariantMap", notify=themeChanged)
    def colors(self):
        return self._colors

    @Property(str, notify=themeChanged)
    def font(self):
        return self._font

    # ---------------------------------------------------------------- Shorts (practice.py)
    @Property("QVariantMap", notify=shortsChanged)
    def shorts(self):
        """The SHORTS panel: the Section library, the current one, song or Backing, the last word."""
        return self._shortsv

    def _refresh_shorts(self, text=None):
        pm = qr.fcb_router.practice_mod
        try:
            lib = pm.library()
        except OSError:
            lib = []
        sections = [{"id": x["id"], "name": x["name"], "seconds": round(x["end"] - x.get("first_note", x["cue"]), 1),
                     "backing": bool(x.get("backing_record"))} for x in lib]
        cur = pm.current_id()
        try:
            coach = pm.coach_status()
        except Exception:  # noqa: BLE001 - the panel shows the rest
            coach = {}
        router = getattr(getattr(self, "engine", None), "router", None)  # (none yet while __init__ runs)
        try:  # TODAY'S PLAN (D74): the live run in the router's Practice, else the saved one, else today's
            plan = pm.plan_status(practice=getattr(router, "practice", None))
        except Exception as e:  # noqa: BLE001 - the panel shows the rest
            plan = {"state": "error", "plan": {"steps": [], "note": f"Plan: {e}"}, "states": [], "step": -1}
        try:  # what LEARN's and FILM's bottom rows mean now (D100), for the foot strip
            pedal = pm.pedal_status()
        except Exception:  # noqa: BLE001 - the panel shows the rest
            pedal = {}
        self._shortsv = {"sections": sections, "current": cur or "", "hear": pm.hearing(), "coach": coach, "plan": plan,
                         "pedal": pedal, "playing": bool(getattr(router, "practice", None) and router.practice.on), "name": next((x["name"] for x in sections if x["id"] == cur), ""),
                         "text": text if text is not None else self._shortsv.get("text", "")}
        self._shortsv["stage"] = learn_view(self._shortsv)  # LEARN's practice stage, read from 2 m (D99)
        p = getattr(router, "practice", None)  # what changes a practice switch's job right now (the foot strip)
        if (rs := getattr(self, "rig", None)) is not None:
            rs.practice_ctx = {"plan": plan.get("state"), "playing": bool(p and p.on), "take": bool(p and p.take),
                               "recording": bool(p and p.take),
                               # D100: LEARN SW4's mode and FILM SW1's session, for their words in the strip
                               "drill": pedal.get("drill", "whole"), "film": getattr(getattr(p, "film", None), "state", ""),
                               "gig": self.gig.foot_ctx() if getattr(self, "gig", None) is not None else None}  # D110
            self._dirty = True
        self.shortsChanged.emit()

    @Slot(str, str)
    def shortsAction(self, action, arg):
        """The SHORTS panel: ("select", id), ("hear", "song"/"backing"), ("next", ""), ("practice", "").
        Through the router (its thread owns Practice); with no router, the files only."""
        if self.engine.router:
            self.engine.router.inject(("shorts", action, arg or None))
            return
        pm = qr.fcb_router.practice_mod
        try:
            if action == "select":
                pm.select(arg)
            elif action == "hear":
                pm.save_hearing(arg)
        except (pm.SectionError, OSError) as e:
            self._refresh_shorts(f"Shorts: {e}")
            return
        self._refresh_shorts("")

    @Slot(str)
    def filmIt(self, song_id):
        """FILM IT for a song that's Ready to film (the pipeline board, D75): the pre-flight opens on
        its Sections, then 3 Takes keep the best one (filming_bridge.FilmIt, D76)."""
        if self.film is not None:
            self.film.filmIt(song_id)

    # ---------------------------------------------------------------- tuner (SW10)
    @Property("QVariantMap", notify=tunerChanged)
    def tunerState(self):
        return self._tunerv

    def _tuner(self, on):
        """SW10 went on or off: run GuitarMood's own tuner on the dry input while it's on."""
        if not self.engine.in_app_tuner:
            return
        if on and self.tuner is None and not self.closing:
            tuning = (calibrate.guitars.active().get("tuning") or "B E A D G B E")
            self._tunerv = {"on": True, "pitched": False, "a4": tuner.load_a4(),
                            "strings": [dict(s, cents=None, tuned=False, near=False) for s in tuner.string_targets(tuning, tuner.load_a4())],
                            "guitar": calibrate.guitars.active().get("name", "")}
            self.tuner = tuner.Tuner(self._tuned.emit, tuning=tuning).start()
        elif not on and self.tuner is not None:
            self.tuner.stop()
            self.tuner = None
            self._tunerv = {"on": False}
        self.tunerChanged.emit()

    def _on_tuned(self, reading):
        if self.film is not None:  # FILM IT's tuning check hears SW10's tuner too (D76)
            self.film.tuner_reading(reading)
        if self.tuner is None:
            return
        self._tunerv = {**self._tunerv, **reading, "on": True}
        self.tunerChanged.emit()

    @Slot(float)
    def setA4(self, a4):
        if self.tuner:
            self.tuner.set_a4(a4)
            self._tunerv = {**self._tunerv, "a4": self.tuner.a4}
        else:
            tuner.save_a4(max(tuner.A4_RANGE[0], min(tuner.A4_RANGE[1], a4)))
        self.tunerChanged.emit()

    @Slot()
    def toggleTuner(self):
        """T on the keyboard: press this bank's tuner switch (SW10 in every bank)."""
        sw = next((s["sw"] for s in self.rig.snapshot()["switches"] if s["key"] == "tuner"), None)
        if sw:
            self.press(self.rig.bank, sw)

    # ---------------------------------------------------------------- vibe (presets from a prompt)
    @Property("QVariantMap", notify=vibeChanged)
    def vibeState(self):
        return self._vibev

    def _on_vibe_patch(self, patch):
        if "t3k" in patch:
            patch = {**patch, "t3k": {**self._vibev.get("t3k", {}), **patch["t3k"]}}
        self._vibev = {**self._vibev, **patch}
        self.vibeChanged.emit()

    def _vibe_poll(self):
        """Once a second: the jobs and the selected job's log (jobs run detached, in their own process)."""
        try:
            jobs = vibe.jobs()[:12]
        except Exception as e:  # noqa: BLE001
            return self._on_vibe_patch({"error": f"{type(e).__name__}: {e}"})
        sel = self._vibev.get("selected") or (jobs[0]["id"] if jobs else "")
        rows = [{"id": j["id"], "prompt": j["prompt"], "kind": j["kind"], "state": j["state"],
                 "elapsed": round(j.get("elapsed") or 0), "cost": j.get("cost") or 0,
                 "result": j.get("result") or {}, "error": j.get("error", ""),
                 "ab": [k for k in ("before", "after") if k in vibe.ab_files(j.get("result"))] if j["kind"] in vibe.NEEDS_CURRENT else []} for j in jobs]
        patch = {"jobs": rows, "selected": sel, "log": vibe.log(sel) if sel else [], "current": self._current_preset()[0]}
        if any(self._vibev.get(k) != v for k, v in patch.items()):  # unchanged: no redraw (D44)
            self._on_vibe_patch(patch)
        # every second while a job runs or the panel is open, else every 15 s (the top-bar badge)
        busy = self.vibe_open or any(r["state"] == "running" for r in rows)
        self._vibeTimer.setInterval(1000 if busy else 15000)

    def _current_preset(self):
        return current_preset(self.rig)

    @Slot(str, str, str)
    def vibeStart(self, prompt, kind, where=""):
        """where: "bank,switch" of the empty switch a new song was asked for from the board, or ""."""
        prompt = prompt.strip()
        if not prompt:
            return
        current = self._current_preset()[1] if kind in vibe.NEEDS_CURRENT else ""
        b, _, sw = where.partition(",")
        at = (int(b), int(sw)) if b.isdigit() and sw.isdigit() else None
        def run():
            self._vibePatch.emit({"busy": "starting…", "error": ""})
            try:
                job = vibe.start(prompt, kind, current=current, where=at)
                self._vibePatch.emit({"selected": job["id"], "busy": ""})
            except Exception as e:  # noqa: BLE001
                self._vibePatch.emit({"busy": "", "error": f"{type(e).__name__}: {e}"})
        threading.Thread(target=run, daemon=True, name="vibe-start").start()

    vibe_open = False

    @Slot(bool)
    def setVibeOpen(self, is_open):
        self.vibe_open = is_open
        if is_open:
            self._vibe_poll()
        else:
            self.vibeABStop()

    _ab_player = None

    @Slot(str, str)
    def vibeAB(self, job_id, which):
        """A tune's before or after render in the headphones, looping, both at -16 LUFS (from the
        renders' own LUFS), and the other one picks up where this one was."""
        try:
            st = vibe.status(job_id)
        except (OSError, ValueError):
            return
        files = vibe.ab_files(st.get("result"))
        if which not in files:
            return
        ab = (st.get("result") or {}).get("ab") or {}
        lufs = ab.get(f"lufs_{which}")
        gain = practice_level_db(lufs)
        pos = 0.0
        if self._ab_player is not None:
            try:
                pos = float(self._ab_player.position() or 0.0)
            except (TypeError, ValueError):
                pos = 0.0
        self.vibeABStop()
        self.shortsAction("stop", "")  # one thing in the headphones at a time
        pm = qr.fcb_router.practice_mod
        try:
            secs = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                         files[which]], capture_output=True, text=True, timeout=10).stdout.strip())
            self._ab_player = pm.Mpv(files[which], 0.0, secs, 1.0, gain, ao=pm.jack_ao(), loop=True)
            if pos > 0.05:
                threading.Thread(target=ab_seek, args=(self._ab_player, pos), daemon=True, name="vibe-ab-seek").start()
        except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as e:
            self._on_vibe_patch({"error": f"A/B: {e}"})
            return
        self._on_vibe_patch({"ab": {"job": job_id, "playing": which}})

    @Slot()
    def vibeABStop(self):
        p, self._ab_player = self._ab_player, None
        if p is not None:
            p.close()
        if (self._vibev.get("ab") or {}).get("playing"):
            self._on_vibe_patch({"ab": {}})

    @Slot(str)
    def vibeSelect(self, job_id):
        self._on_vibe_patch({"selected": job_id, "log": vibe.log(job_id)})

    @Slot(str)
    def vibeCancel(self, job_id):
        vibe.cancel(job_id)

    @Slot(str)
    def vibeDiscard(self, job_id):
        threading.Thread(target=lambda: (vibe.discard(job_id), self._vibePatch.emit({"busy": ""})), daemon=True).start()
        self._on_vibe_patch({"busy": "discarding…"})

    @Slot(str)
    def vibeInstall(self, job_id):
        """Merge the job's PR, then close the rig, update this checkout and come back on the new
        preset: run() re-executes GuitarMood, whose fresh start rebuilds presets and session."""
        def run():
            self._vibePatch.emit({"busy": "merging the PR…", "error": ""})
            try:
                bank, sw = vibe.install_steps(job_id)
            except Exception as e:  # noqa: BLE001
                return self._vibePatch.emit({"busy": "", "error": f"{type(e).__name__}: {e}"})
            self.restart_to = (bank, sw)
            self._vibePatch.emit({"busy": "restarting the rig on the new preset…"})
            self._restartNow.emit()
        threading.Thread(target=run, daemon=True, name="vibe-install").start()

    # TONE3000 sign-in (device flow): downloads of new captures need it (tone3000.api_download)
    def _t3k_check(self):
        try:
            ok = qr.t3k.access_token() is not None
        except Exception:  # noqa: BLE001 - offline
            ok = False
        self._vibePatch.emit({"t3k": {"phase": "connected" if ok else "disconnected"}})

    @Slot(str)
    def t3kConnect(self, client_id):
        client_id = client_id.strip()
        if not client_id:
            return
        def run():
            t3k = qr.t3k
            try:
                dev = t3k.device_start(client_id)
            except Exception as e:  # noqa: BLE001
                return self._vibePatch.emit({"t3k": {"phase": "error", "detail": str(e)}})
            self._vibePatch.emit({"t3k": {"phase": "code", "code": dev["user_code"], "uri": dev["verification_uri"],
                                          "uriComplete": dev.get("verification_uri_complete") or dev["verification_uri"]}})
            subprocess.Popen(["xdg-open", dev.get("verification_uri_complete") or dev["verification_uri"]],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            interval, deadline = float(dev.get("interval", 5)), time.time() + float(dev.get("expires_in", 600))
            while time.time() < deadline:
                time.sleep(interval)
                r = t3k.device_poll(client_id, dev["device_code"])
                if r == "ok":
                    return self._vibePatch.emit({"t3k": {"phase": "connected"}})
                if r == "slow_down":
                    interval += 5
                elif r != "pending":
                    return self._vibePatch.emit({"t3k": {"phase": "error", "detail": r}})
            self._vibePatch.emit({"t3k": {"phase": "error", "detail": "the code expired: connect again"}})
        threading.Thread(target=run, daemon=True, name="t3k-connect").start()

    # ---------------------------------------------------------------- guitars
    @Property("QVariantMap", notify=guitarsChanged)
    def guitars(self):
        return self._guitarsv

    def _refresh_guitars(self):
        g = calibrate.guitars
        try:
            items, active, error = g.load_all(), g.active_id(), ""
        except Exception as e:  # noqa: BLE001 - a broken folder: say so, never fail to open
            items, active, error = [g.active()], g.REFERENCE, f"{type(e).__name__}: {e}"
        tone_ref = calibrate.gm.tone_reference() is not None
        rows = []
        for it in items:
            cal = it.get("calibration") or {}
            rows.append({"id": it["id"], "name": it.get("name", it["id"]), "setting": it.get("setting", ""),
                         "summary": g.summary(it), "reference": it["id"] == g.REFERENCE,
                         "calibrated": bool(cal) or it["id"] == g.REFERENCE, "quality": cal.get("quality", ""),
                         "at": (cal.get("at") or "").replace("T", " ")[:16], "mode": cal.get("mode", ""),
                         "saved": it.get("origin") == "saved", "shipped": bool(it.get("shipped")),
                         "eq": it["match"]["eq_db"], "gain": it["match"]["gain_db"], "error": it.get("error", ""),
                         "look": it.get("look") or {},
                         "voices": [{"id": v["id"], "name": v.get("name", v["id"])} for v in it.get("voices") or []],
                         "voice": it.get("voice", ""),
                         "gate": g.gate_threshold(it), "gateMeasured": bool(it.get("gate")),
                         "gateFloor": (it.get("gate") or {}).get("floor_db"),
                         "image": (lambda img: img.as_uri() if img else "")(g.image_for(it) if not it.get("error") else None)})
        cur = next((r for r in rows if r["id"] == active), rows[0] if rows else {})
        if hasattr(self, "rig"):
            self.rig.guitar = g.active()
            self._dirty = True
        self._guitarsv = {"active": active, "current": cur, "items": rows, "toneReference": tone_ref,
                          "calibration": self._calibv, "instructions": calibrate.INSTRUCTIONS, "error": error,
                          "noise": self._noisev, "noiseInstructions": calibrate.NOISE_INSTRUCTIONS,
                          "bands": calibrate.guitars.BAND_LABELS}
        self.guitarsChanged.emit()

    @Slot(str)
    def selectGuitar(self, gid):
        """A guitar in the list: it's the one plugged in now. The match stage follows live."""
        try:
            calibrate.guitars.set_active(gid)
        except KeyError as e:
            return self._on_status({"warning": str(e)})
        self.engine.set_guitar(calibrate.guitars.active())
        self._refresh_guitars()

    @Slot(str, str)
    def selectVoice(self, gid, voice_id):
        """The guitar's voice knob (one instrument, several sounds): its own match follows live."""
        try:
            calibrate.guitars.set_voice(gid, voice_id)
        except KeyError as e:
            return self._on_status({"warning": str(e)})
        if calibrate.guitars.active_id() == gid:
            self.engine.set_guitar(calibrate.guitars.active())
        self._refresh_guitars()

    @Slot(str)
    def deleteGuitar(self, gid):
        try:
            calibrate.guitars.delete(gid)
        except KeyError as e:
            return self._on_status({"warning": str(e)})
        self.engine.set_guitar(calibrate.guitars.active())
        self._refresh_guitars()

    @Slot(str)
    def startCalibration(self, gid):
        """Listen to the guitar input and measure `gid` (the guitar plugged in) against the JP70."""
        if self.closing or (self.calibration and self.calibration.thread.is_alive()):
            return
        gid = gid or calibrate.guitars.active_id()
        self._calibv = {"phase": "listening", "guitar": gid, "played": 0, "target": calibrate.PLAY_SECONDS,
                        "level_db": -120, "peak_db": -120, "note": ""}
        self.calibration = calibrate.Calibration(gid, self._calib.emit).start()
        self._refresh_guitars()

    @Slot()
    def finishCalibration(self):
        if self.calibration:
            self.calibration.finish()

    @Slot()
    def cancelCalibration(self):
        if self.calibration and self.calibration.thread.is_alive():
            self.calibration.cancel()
        else:
            self._calibv = None
            self._refresh_guitars()

    @Slot(str, str)
    def applyCalibration(self, mode, name):
        """Keep the result: "level" or "tone" into the calibrated guitar, or a new guitar `name`."""
        cal = self.calibration
        if not cal or not self._calibv or self._calibv.get("phase") != "done":
            return
        guitar = calibrate.guitars.get(cal.guitar_id) or calibrate.guitars.active()
        try:
            saved = calibrate.apply(self._calibv["result"], guitar, mode, name.strip() or None)
            calibrate.guitars.set_active(saved["id"])
        except Exception as e:  # noqa: BLE001
            return self._on_status({"warning": f"saving the guitar: {e}"})
        self.engine.set_guitar(saved)
        self._calibv = None
        self._refresh_guitars()

    @Slot(str)
    def measureNoise(self, gid):
        """Listen to `gid` (the guitar plugged in, its selected voice) with the strings muted and
        set its Guitar Gate from that noise (D45). Saved and applied live when it worked."""
        if self.closing or (self.noise and self.noise.thread.is_alive()) or \
                (self.calibration and self.calibration.thread.is_alive()):
            return
        gid = gid or calibrate.guitars.active_id()
        self._noisev = {"phase": "listening", "guitar": gid, "elapsed": 0, "target": calibrate.NOISE_SECONDS,
                        "level_db": -120}
        self.noise = calibrate.NoiseMeasure(gid, self._noise.emit).start()
        self._refresh_guitars()

    @Slot()
    def cancelNoise(self):
        if self.noise and self.noise.thread.is_alive():
            self.noise.cancel()
        else:
            self._noisev = None
            self._refresh_guitars()

    def _on_noise(self, patch):
        if self._noisev is None:
            return
        if patch.get("phase") == "cancelled":
            self._noisev = None
            return self._refresh_guitars()
        self._noisev = {**self._noisev, **patch}
        if patch.get("phase") == "done":
            r = patch["result"]
            if r.get("ok"):
                g = calibrate.guitars
                try:
                    saved = calibrate.apply_gate(r, g.get(self._noisev["guitar"]) or g.active())
                except Exception as e:  # noqa: BLE001
                    self._noisev = {**self._noisev, "phase": "error", "detail": f"saving the gate: {e}"}
                    return self._refresh_guitars()
                if g.active_id() == saved["id"]:
                    self.engine.set_guitar(g.active())
                self._noisev = {**self._noisev, "phase": "saved"}
            else:
                self._noisev = {**self._noisev, "phase": "error", "detail": r.get("warning", "")}
            return self._refresh_guitars()
        self._guitarsv = {**self._guitarsv, "noise": self._noisev}
        self.guitarsChanged.emit()

    @Slot()
    def saveToneReference(self):
        """The reference guitar's take becomes the phrase other guitars' tone is matched against."""
        cal = self.calibration
        if cal and cal.fingerprint and cal.guitar_id == calibrate.guitars.REFERENCE:
            calibrate.gm.save_tone_reference(cal.fingerprint)
            self._calibv = {**self._calibv, "toneSaved": True}
            self._refresh_guitars()

    def _on_calib(self, patch):
        if self._calibv is None:
            return
        if patch.get("phase") == "done":
            r = patch["result"]
            g = calibrate.guitars
            patch = {**patch, "summaryLevel": g.summary({"match": r["matches"]["level"]}),
                     "summaryTone": g.summary({"match": r["matches"]["tone"]}) if "tone" in r["matches"] else "",
                     "toneEq": r["matches"]["tone"]["eq_db"] if "tone" in r["matches"] else [],
                     "isReference": self.calibration.guitar_id == g.REFERENCE}
        elif patch.get("phase") == "cancelled":
            self._calibv = None
            return self._refresh_guitars()
        self._calibv = {**self._calibv, **patch}
        self._refresh_guitars()

    @Slot(result="QVariantList")
    def searchIndex(self):
        """Every scene and song across the banks (Board.index), for the search panel."""
        return self.board.index()

    @Slot(int, int)
    def pressAt(self, bank, sw):
        """Search: load that bank and press that switch (the same messages as the pedal)."""
        self.press(bank, sw)

    @Slot(int)
    def pressSwitch(self, sw):
        """Click or key: press that switch in the bank on screen (a bank only looked at, too: D100)."""
        self.press(self._peek if self._peek is not None else self.rig.bank, sw)

    @Slot(int)
    def loadBank(self, bank):
        """Setlist, UP/DOWN tile or arrow key: show that bank and play nothing (D100: look, don't play);
        a switch press (click, 1-0, or the pedal) plays from it. The playing bank itself ends the look."""
        if bank not in self.board.banks or self.closing:
            return
        self._peek = None if bank == self.rig.bank else bank
        self._dirty = True

    def _snapshot(self):
        """The board's snapshot, or the bank being looked at over it (board.peek)."""
        snap = self.rig.snapshot()
        return peek(self.rig, self._peek, snap) if self._peek is not None else snap

    def playing_sound(self):
        """The preset playing now as a Section keeps it (D100: STUDIO's USE WHAT'S PLAYING), or None."""
        w = self.where()
        if w is None:
            return None
        bank, sw = w
        s = self.board.banks[bank].switches.get(sw)
        pc = int(s.key) if s is not None and s.kind == "song" else self.rig.heavy_pc
        rig = self.board.rigs.get(pc) or {}
        return {"bank": bank, "switch": sw, "pc": pc, "name": rig.get("name") or (s.label if s else "")}

    def _record_pitch(self, st, name):
        """A Section started whose record is st semitones from the guitar's tuning: a note when the rig is elsewhere. It never
        moves the rig's pitch, which is the owner's one setting (D124, D138)."""
        note = retune.record_note(st, self.pitch_st())
        if note:
            said = self._shortsv.get("text", "")  # its preset isn't on the board: said just before, and kept
            self._refresh_shorts(f"{said}. {note}" if said.startswith(f"{name}: its sound") else note)

    @Slot(int)
    def setTuning(self, st):
        """TUNING − / + (or [ / ]), once the presses settle: shift the whole rig st semitones from the
        guitar's own tuning (0 = off). It restarts the rig, so Main.qml sends the total, not each step."""
        pitch = self._statusv["pitch"]
        if self.closing or pitch["phase"] == "applying" or not retune.LOWEST <= st <= retune.HIGHEST:
            return
        if st == pitch["st"] and pitch["phase"] == "live":
            return
        self._restore = self.where()  # the restart starts the session over: come back here after
        self._on_status({"pitch": {**pitch, "st": st, "name": retune.name(st), "phase": "applying",
                                   "detail": f"retuning to {retune.name(st)}…"}})
        self.engine.retune(st)

    def _playing(self):
        """The playing preset for a knob: (resolved rig, stem, pc, channel, flipped TONE3000 switch CCs)."""
        rig = self.rig
        clean = rig.select > 63
        pc = rig.clean_pc if clean else rig.heavy_pc
        r = self.board.rigs.get(pc)
        stem = r and t3k.rig_stem(r)
        cc_of = {tid: cc for cc, (tid, where) in TOGGLES.items() if where == "t3k"}
        flipped = [] if clean or not rig.t3k_known else [cc_of[t] for t, n in sorted(rig.flips.items()) if n % 2 and t in cc_of]
        return r, stem, pc, 1 if clean else 0, flipped

    def _show_knob(self, r, knob, value):
        """The board shows a knob's new value at once; the rig's answer (knobRig) replaces it."""
        field = t3k.TONE_COLUMNS[turns.kb.column(knob)][7]
        if turns.is_fx(knob):  # rigd's effects section: the preset's `fx`
            if at := t3k.fx_block(r, field):
                turns.fx.set_time(at[0], round(value, 1)) if field == "delay.time" else at[0].__setitem__(at[1], round(value, 4))
            return
        if not turns.kb.targets(r, knob):  # a DAW knob: what it shows until the rig answers
            r.setdefault("daw", {})[field] = value
        for _, _, b in turns.kb.targets(r, knob):
            b[field] = round(value, 4)

    @Slot(str, float)
    def setKnob(self, knob, value):
        """A knob turned on the pedalboard (turns.py; the repo's knobs.py, which Vibe turns too): the
        playing preset's setting, live, kept in tone.csv and HISTORY. The board shows it at once; the
        engine makes it heard."""
        r, stem, pc, channel, flipped = self._playing()
        if self.closing or not stem or turns.how(knob) is None:
            return
        value = turns.kb.clamp(knob, value)
        self._show_knob(r, knob, value)
        self._dirty = True
        self.engine.set_knob(stem, knob, value, pc, channel, flipped, r.get("name", ""), fx=self.rig.fx_state())

    @Slot(str, float)
    def previewKnob(self, knob, value):
        """A knob still turning (Pedalboard.qml, ~30 Hz while it moves, D97): heard now where that
        needs no reload (the High Cut's CC, rigd's tail mix), nothing written. setKnob at the
        release keeps it, as before."""
        r, stem, pc, channel, flipped = self._playing()
        if self.closing or not stem or pc is None:
            return
        if events := turns.preview_messages(r, knob, value, channel, state=self.rig.fx_state() if qr.rig_host.RIGD else None):
            self.engine.preview_knob(knob, events)

    @Slot("QVariantList")
    def resetKnobs(self, knobs):
        """Double-click a knob, or a pedal's menu (Pedalboard.qml): knobs of the playing preset back
        as shipped (their tone.csv cells as committed at HEAD, D92), heard like a turn, kept in HISTORY."""
        r, stem, pc, channel, flipped = self._playing()
        knobs = [k for k in knobs if turns.how(k) is not None and turns.kb.value(r or {}, k) is not None] if r else []
        if self.closing or not stem or not knobs:
            return
        for k, d in turns.defaults(stem).items():
            if k in knobs:
                self._show_knob(r, k, d)
        self._dirty = True
        self.engine.reset_knobs(stem, knobs, pc, channel, flipped, r.get("name", ""), fx=self.rig.fx_state())

    def knobs_undone(self, m):
        """HISTORY put a knob entry's tone.csv cells back: play them. The playing preset reloads (or
        takes its CC); another preset only gets its live file patched, heard when it next loads."""
        r, stem, pc, channel, flipped = self._playing()
        if self.closing or not m.get("stem") or not m.get("knobs"):
            return
        here = m["stem"] == stem
        self.engine.apply_knobs(m["stem"], m["knobs"], pc if here else None, channel, flipped if here else [], fx=self.rig.fx_state())

    def where(self):
        """(bank, switch) of the scene or song playing now, or None if the board doesn't know."""
        rig = self.rig
        if not rig.synced:
            return None
        bank = self.board.banks[rig.bank]
        if bank.kind == "scenes" and rig.scene:
            return rig.bank, next(sw for sw, s in bank.switches.items() if s.key == rig.scene)
        return (rig.bank, rig.song_sw) if rig.song_sw else None

    def press(self, bank, sw):
        events = self.rig.resolve(self.board.messages(bank, sw, self.rig.heavy_pc))
        if not events or self.closing:
            return
        self._peek = None  # a press plays: the look is over
        if sw <= 5:  # a sound picked on screen: the screen goes back to PLAY (D99); a stomp keeps the mode
            self.rig.went_to(bank)
        self.engine.send(events)  # queued before the helper's reaction to them
        if sw <= 5 and any(e[0] == "pc" for e in events):
            self._tell_preset_bank(bank)
        for ev in events:
            self._on_event(ev)
        self.rig.via = "screen"
        self._flush()

    def _tell_preset_bank(self, bank):
        """A preset picked on screen (or found at start) skips the router's translator: tell it the
        bank, so the Shorts bank's top row (SW6-10, the tuner) plays that bank's switches."""
        if bank is None or bank in qr.fcb_router.PRACTICE_BANKS:
            return
        self.engine.preset_bank = bank  # a router made later picks it up
        if self.engine.router:
            self.engine.router.inject(("preset_bank", bank))

    @Slot()
    def shutdown(self):
        """Window closed, SIGTERM or SIGINT: stop the rig off the UI thread, then quit."""
        if self.closing:
            return
        self.closing = True
        if self.calibration and self.calibration.thread.is_alive():
            self.calibration.cancel()  # stops its pw-record
        if self.noise and self.noise.thread.is_alive():
            self.noise.cancel()
        if self.tuner:
            self.tuner.stop()

        def run():
            self.engine.stop()
            self.finished.emit()

        threading.Thread(target=run, daemon=True, name="rig-stop").start()

    # ---------------------------------------------------------------- done for today (D104)
    def rest(self):
        """DONE FOR TODAY's UI part, before the rig stops: the tuner and any measurement off."""
        if self.calibration and self.calibration.thread.is_alive():
            self.calibration.cancel()
        if self.noise and self.noise.thread.is_alive():
            self.noise.cancel()
        self._tuner(False)
        self.rig.tuning = False
        self.shortsAction("stop", "")  # Practice and a Take stop before the router goes
        self._dirty = True

    def stop_rig(self):
        """Blocking (session_bridge's thread): the rig closes as on quit, and GuitarMood stays open."""
        self.engine.stop()
        self._status.emit({"engine": "off", "detail": "Rig off: done for today. PLAY AGAIN or any switch brings it back."})

    def start_rig(self, press=None):
        """PLAY AGAIN: the rig starts again; a preset switch that woke it is pressed once it's live."""
        if press:
            self._goto = f"{press[0]},{press[1]}"
        self._status.emit({"engine": "starting", "detail": f"Starting {qr.rig_host.NAME} again…"})
        if not self.engine.restart():
            self._status.emit({"engine": "live" if not self.engine.no_rig else "demo"})

    def games_pedal(self, table, words):
        """The mini-games' page is up ({sw: job}, their words) or not (None): the router's table and the foot strip (D111)."""
        if table != self._games_table:
            self._games_table = table
            self.engine.set_games(table)
        if (table, words) != (self.rig.games_jobs, self.rig.games_words):
            self.rig.games_jobs, self.rig.games_words = table, dict(words or {}) if table else {}
            self._dirty = True

    # ---------------------------------------------------------------- internals
    def _on_event(self, ev, via="pedal"):
        # the pedals' stream (EXP A/B, the whammy's pitch bend, WET/DRY and status) only moves the
        # pedal readouts; WET/DRY used to rebuild the whole board at 30 Hz while it glided (D47)
        pedal = pedal_event(ev) or (ev[0] == "cc" and ev[2] in self.rig.exp)
        if not pedal:  # rocking a pedal isn't a press
            self.rig.via = via
        if ev[0] == "addr" and via == "pedal" and self.fcb_setup is not None:  # the pedal speaks the universal map
            self.fcb_setup.pressed_live()
        if ev[0] == "addr" and self.session is not None:  # a press cancels DONE FOR TODAY's countdown (D104)
            self.session.pressed()
        if ev[0] == "pc" and self.health is not None and (r := self.board.rigs.get(ev[2])):
            self.health.preset_sent(r["name"])  # TONE3000 should log it loading
        armed = self.rig.whammy["armed"]
        if ev[0] == "games":  # a mini-game's switch (D111): ("games", "press", job), never the rig's
            if self.games is not None and len(ev) == 3:
                self.games.press(ev[2])
            return
        if ev[0] == "sound":  # a Section started, and its record's pitch is known: ("sound", st, name)
            self._record_pitch(ev[1], ev[2])
            return
        if ev[0] == "addr":  # the pedal pressed: the screen shows its bank again (D100)
            self._peek = None
        if ev[0] == "shorts" and len(ev) == 2:  # Practice said something: the panel re-reads the library
            self._refresh_shorts(ev[1])
        if action := self.rig.feed(ev):
            self.engine.act(action)
            if action[0] == "tuner":
                self._tuner(action[1])
                if self.session is not None:  # the tuner tapped 3 times in 2 s: DONE FOR TODAY (D104)
                    self.session.tuner_tapped()
        if pedal and self.rig.whammy["armed"] == armed:
            self._pedal_dirty = True  # only the pedal readouts move: no board rebuild (D44)
        else:
            self._dirty = True

    @staticmethod
    def _pitch_at_start():
        try:
            st, phase, detail = retune.current(), "live", ""
        except Exception as e:  # noqa: BLE001 - a broken tone.csv: say so, never fail to open
            st, phase, detail = 0, "error", f"tone.csv: {e}"
        return {"st": st, "name": retune.name(st), "phase": phase, "detail": detail,
                "lowest": retune.LOWEST, "highest": retune.HIGHEST, "instant": qr.rig_host.RIGD}

    def _on_status(self, patch):
        if patch.pop("knobHistory", None) and getattr(self, "history", None) is not None:
            self.history.refresh()  # a knob turn or reset was kept: HISTORY lists it (D92)
            if not patch:
                return
        if (r := patch.pop("knobRig", None)) is not None:  # a knob turn landed: the board plays that rig now
            self.board.rigs[r["pc"]] = r
            self._dirty = True
            if not patch:
                return
        if any(self._statusv.get(k, self) != v for k, v in patch.items()):  # the router watch repeats itself every 3 s
            self._statusv = {**self._statusv, **patch}
            self.statusChanged.emit()
        if "engine" in patch and self.session is not None:
            self.session.engine_changed()
        if self._goto and patch.get("engine") in ("live", "demo"):  # back from an install: land on the new preset
            bank, _, sw = self._goto.partition(",")
            self._goto = ""
            if bank.isdigit() and sw.isdigit():
                QTimer.singleShot(1500, lambda: self.press(int(bank), int(sw)))
        if "retunedLive" in patch:  # rigd retuned in place (D89): nothing restarted, nothing to go back to
            self._restore = None
        if "rigRestarted" in patch:  # a fresh session: fresh board state, then back to where we were
            self.rig = RigState(self.board)
            self._dirty = True
            if back := getattr(self, "_restore", None):
                self._restore = None
                self.press(*back)

    def _on_adopt(self, daw):
        self.rig.adopt(daw)
        self._tell_preset_bank(self.rig.bank)  # the preset the rig was left on
        self._tuner(self.rig.tuning)  # a rig that was left in tuner mode
        self._dirty = True

    # The flags every handler sets (any thread: the covers fetch sets _dirty too). Setting one arms
    # the flush, so a change can't wait on a poll and an idle board never wakes (D98).
    @property
    def _dirty(self):
        return self.__dict__.get("_dirtyv", False)

    @_dirty.setter
    def _dirty(self, v):
        self.__dict__["_dirtyv"] = v
        if v:
            self._wake.emit()

    @property
    def _pedal_dirty(self):
        return self.__dict__.get("_pedal_dirtyv", False)

    @_pedal_dirty.setter
    def _pedal_dirty(self, v):
        self.__dict__["_pedal_dirtyv"] = v
        if v:
            self._wake.emit()

    def _arm(self):
        """Flush soon: a press after a quiet spell in LAND_MS, a stream at most every FLUSH_MS."""
        if self._flushing or self._flusher.isActive():
            return
        since = (time.monotonic() - self._last_flush) * 1000
        self._flusher.start(max(LAND_MS, int(FLUSH_MS - since)))

    def _flush(self):
        self._flusher.stop()
        self._last_flush, self._flushing = time.monotonic(), True
        try:
            for ev in self.engine.take_pedals():  # the pedals' newest values, at most every FLUSH_MS (D47)
                self._on_event(ev)
            if self._dirty:
                self._dirty = self._pedal_dirty = False
                state = self._snapshot()
                if state != self._state:  # a change that changed nothing on the board redraws nothing (D98)
                    self._state = state
                    self.stateChanged.emit()
                pedals = {k: state[k] for k in ("expA", "expB")}
                if pedals != self._pedalsv:
                    self._pedalsv = pedals
                    self.pedalsChanged.emit()
            elif self._pedal_dirty:
                self._pedal_dirty = False
                pedals = self.rig.pedals()
                if pedals != self._pedalsv:
                    self._pedalsv = pedals
                    self.pedalsChanged.emit()
        finally:
            self._flushing = False
        if self._dirty or self._pedal_dirty:  # set by a slot the redraw called: once more, later
            self._arm()

    @Property("QVariantMap", notify=pedalsChanged)
    def pedals(self):
        """EXP A / EXP B (and the whammy's live pitch): the fast channel."""
        return self._pedalsv

    def _check_theme(self):
        if (s := theme.stamp()) != self._stamp:
            self._stamp, self._colors = s, theme.palette()
            self.themeChanged.emit()


def make_tone(bridge, hist):
    """TONE (tone_bridge, D102): the words act on the preset the board says is playing, write only while
    GuitarMood's own rig runs, and play through the rig's port; HISTORY's undo replays them."""
    from .tone_bridge import ToneBridge

    def playing():
        r, stem, pc, channel, flipped = bridge._playing()
        return {"stem": stem, "name": r.get("name", ""), "pc": pc, "channel": channel, "toggles": flipped, "fx": bridge.rig.fx_state()} if stem else None

    def live():
        if bridge.engine.no_rig:
            return False, "Display only"
        if bridge.status.get("engine") != "live":
            return False, "The rig isn't running"
        return True, ""
    tone = ToneBridge(playing=playing, live=live, port=lambda: qr.qtractor_port() or bridge.engine.port, hist=hist,
                      on_rig=lambda r: bridge._status.emit({"knobRig": r}))
    hist.after_tone = tone.after_undo
    if not bridge.engine.no_rig:
        threading.Thread(target=tone.recover, daemon=True, name="tone-recover").start()  # A left by a crash
    if os.environ.get("GUITARMOOD_PANEL") == "tone":  # tests / snapshots
        tone.setShown(True)
    return tone


def run():
    QGuiApplication.setDesktopFileName(APP_ID)  # Wayland app_id = Hyprland class "guitarmood"
    app = QGuiApplication(sys.argv)
    app.setApplicationName("GuitarMood")
    app.setWindowIcon(QIcon(str(HERE / "guitarmood.svg")))
    bridge = Bridge()
    app.setFont(QFont(bridge.font))
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("rig", bridge)
    # no motion in a still picture: a snapshot and the layout audit judge every item in its final place (Fx.off, D119);
    # GUITARMOOD_FX=1 keeps it (a bench of the motion itself)
    engine.rootContext().setContextProperty("still", bool(os.environ.get("GUITARMOOD_SNAPSHOT") or os.environ.get("GUITARMOOD_AUDIT"))
                                            and os.environ.get("GUITARMOOD_FX") != "1")
    engine.rootContext().setContextProperty("views", views())  # the other agents' views Main.qml mounts, when there (D105)
    studio = Studio(stop_practice=lambda: bridge.shortsAction("stop", ""), after_save=lambda: bridge._refresh_shorts(""),
                    playing=bridge.playing_sound)
    engine.rootContext().setContextProperty("studio", studio)

    def restart_after_undo():  # an undone install: the same restart as an install (vibeInstall)
        bridge.restart_to = (None, None)
        bridge._restartNow.emit()
    hist = History(after_sections=lambda: (bridge._refresh_shorts(""), studio._refresh()),
                   after_guitars=lambda: (bridge.engine.set_guitar(calibrate.guitars.active()), bridge._refresh_guitars()),
                   restart=restart_after_undo, after_knob=bridge.knobs_undone)
    bridge.history = hist  # a knob turn or reset lists itself (D92)
    engine.rootContext().setContextProperty("undoHistory", hist)
    tone = make_tone(bridge, hist)  # TONE words on the playing preset, heard live (D102)
    engine.rootContext().setContextProperty("tone", tone)
    app.aboutToQuit.connect(tone.shutdown)  # A never outlives the window
    app.aboutToQuit.connect(studio.close)  # its preview player never outlives the window
    cams = Cameras(reload_practice=lambda: bridge.shortsAction("angles", ""))
    engine.rootContext().setContextProperty("cameras", cams)
    app.aboutToQuit.connect(cams.close)
    tk = Takes(stop_practice=lambda: bridge.shortsAction("stop", ""))
    engine.rootContext().setContextProperty("takes", tk)
    app.aboutToQuit.connect(tk.shutdown)
    rm = Remote(bridge, tk, router=lambda: bridge.engine.router)  # the phone remote: off until SHORTS → PHONE (D67)
    rm.set_tone(tone)  # the phone's TONE tab: the same words (D102)
    engine.rootContext().setContextProperty("remote", rm)
    app.aboutToQuit.connect(rm.shutdown)

    def practice_pos():  # Practice's player, read from the UI thread (its IPC is locked)
        r = bridge.engine.router
        pm = r.practice if r is not None else None
        pl = pm.player if pm is not None else None
        return pl.position() if pl is not None and pl.alive() else None
    nv = Notes(position=practice_pos, act=bridge.shortsAction)
    hist.after["tab"] = nv.refresh  # an undone tab correction (D78)
    engine.rootContext().setContextProperty("notesView", nv)
    app.aboutToQuit.connect(nv.close)
    bridge.shortsChanged.connect(nv.follow)
    fs = FcbSetup(live_router=lambda: bridge.engine.router is not None)
    bridge.fcb_setup = fs
    engine.rootContext().setContextProperty("fcbSetup", fs)
    app.aboutToQuit.connect(fs.shutdown)
    app.aboutToQuit.connect(bridge.vibeABStop)  # a tune's A/B in the headphones
    gs = GetStarted(phones=lambda: rm.state.get("clients", 0))  # GET STARTED: the steps, from what's on disk (D70)
    engine.rootContext().setContextProperty("getStarted", gs)
    pg = Progress(router=lambda: bridge.engine.router)  # PROGRESS: the pass log, read as trends and bests (D72)
    engine.rootContext().setContextProperty("progressView", pg)
    app.aboutToQuit.connect(pg.shutdown)

    def plan_hint():  # TODAY'S PLAN's main Section and state, for the PIPELINE's practice action
        p = (bridge.shorts or {}).get("plan") or {}
        return {"main": (p.get("plan") or {}).get("main"), "state": p.get("state")}
    pl = Pipeline(plan=plan_hint)  # PIPELINE: every song toward a public Short (D75); FILM IT sets pl.film (D76)
    engine.rootContext().setContextProperty("pipeline", pl)
    app.aboutToQuit.connect(pl.shutdown)
    rm.pipeline = pl.rows  # the phone's list of songs
    hs = Health()
    bridge.health = hs
    # a silence the owner made isn't a cut: SW10's tuner mutes the rig, EXP B at the heel (D64)
    hs.excused = lambda: bool(bridge.rig.tuning) or bridge.rig.volume_db is None or bridge.rig.volume_db < -40
    engine.rootContext().setContextProperty("health", hs)
    app.aboutToQuit.connect(hs.shutdown)  # its pw-top
    hs.start()
    def practice_now():  # the router's Practice (its player, capture and loop), for the live judge; GIG's run first
        run = bridge.gig.current_run() if getattr(bridge, "gig", None) is not None else None
        if run is not None:
            return run
        r = bridge.engine.router
        return r.practice if r is not None else None
    lv = Live(practice=practice_now, round_trip=lambda: (hs.state or {}).get("latency_ms"))  # LEARN's live judge (D108)
    engine.rootContext().setContextProperty("live", lv)
    app.aboutToQuit.connect(lv.shutdown)
    doc = Doctor(health=hs, bridge=bridge)  # DOCTOR: one cause, one fix, from everything the health strip knows
    engine.rootContext().setContextProperty("doctor", doc)
    # LEARN's note highway (D106): the gems, each pass's card, the levels (live_levels); it listens to the live judge
    hwy = Highway(live=lv, act=bridge.shortsAction)
    engine.rootContext().setContextProperty("highway", hwy)
    hwy.pinned = os.environ.get("GUITARMOOD_HIGHWAY") == "1"  # tests / snapshots: LEARN's stage with no loop playing
    if os.environ.get("GUITARMOOD_FAKE_LIVE"):  # tests / the layout audit: a judged pass replayed (tests/fixtures/fake_live.py)
        import importlib.util
        spec = importlib.util.spec_from_file_location("fake_live", HERE.parents[1] / "tests/fixtures/fake_live.py")
        fake_live = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fake_live)
        app._fake_live = fake_live.attach_from_env(engine.rootContext(), hwy, os.environ)
    # the mini-games (D111): NOTE HUNT, POCKET, SHAPE SHIFTER, heard through the live judge's detector, from the pedal
    import cues as cues_mod
    gms = Games(cues=None if bridge.engine.no_rig else cues_mod.play, on_pedal=bridge.games_pedal, practice=practice_now,
                round_trip=lambda: (hs.state or {}).get("latency_ms"),
                tuning=lambda: calibrate.guitars.active().get("tuning") or "B E A D G B E")
    bridge.games = gms
    engine.rootContext().setContextProperty("games", gms)
    app.aboutToQuit.connect(gms.shutdown)
    if demo := os.environ.get("GUITARMOOD_GAMES_DEMO"):  # tests / the layout audit: a pinned state (minigames_bridge.demo)
        gms.demo(demo)
    import notes  # the suggested frets fit the rig's pitch shift, live (D115): a change redraws LEARN's lanes and NOTES
    notes.rig_shift = bridge.pitch_st
    fitted = [bridge.pitch_st()]

    def refit():
        st = bridge.pitch_st()
        if st != fitted[0]:
            fitted[0] = st
            hwy.refresh()
            nv.refresh()
    bridge.statusChanged.connect(refit)
    gig = make_gig(bridge, lv, hwy)  # GIG (D110): a whole song for fun, the score at the end
    engine.rootContext().setContextProperty("gig", gig)
    app.aboutToQuit.connect(gig.shutdown)
    from .metronome_bridge import Metronome  # the click on the record's beats, never stretched with it (D116)
    import metronome as metronome_sounds
    import practice as practice_mod

    def practice_state():
        try:
            return json.loads(practice_mod.SECTION.with_name("practice-state.json").read_text())
        except (OSError, ValueError):
            return {}

    if not bridge.engine.no_rig:
        practice_mod.Practice.outside_click = True  # LEARN's click is this one, not mixed into its player
    met = Metronome(practice=practice_now, act=bridge.shortsAction, state=practice_state, no_rig=bridge.engine.no_rig)
    engine.rootContext().setContextProperty("metronome", met)
    bridge.metronome = met
    bridge.shortsChanged.connect(met.refresh)
    gig.metronome = lambda: (met.sound, metronome_sounds.LEVELS[met.level])
    met.start()
    app.aboutToQuit.connect(met.shutdown)
    if os.environ.get("GUITARMOOD_GIG_DEMO"):  # tests / the layout audit / the bench: a run on a replayed judge
        import importlib.util
        spec = importlib.util.spec_from_file_location("fake_live_gig", HERE.parents[1] / "tests/fixtures/fake_live.py")
        fake_gig = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fake_gig)
        app._fake_gig = fake_gig.attach_gig_from_env(gig, os.environ)
    film = FilmIt(router=lambda: bridge.engine.router, health=hs, remote=rm)  # FILM IT: pre-flight, 3 Takes, the best kept (D76)
    bridge.film = film
    rm.set_film(film)
    engine.rootContext().setContextProperty("filming", film)
    pl.film = film.filmIt  # the PIPELINE's FILM IT opens D76's pre-flight on the song
    pl.preview = tk.openShort  # its CHECK / FIX / UPLOAD open D77's SHORT preview
    app.aboutToQuit.connect(film.shutdown)
    # DONE FOR TODAY (D104): the rig stops, GuitarMood stays to finish the queue, then the recap
    sess = Session(stop_rig=bridge.stop_rig, start_rig=bridge.start_rig, before_stop=bridge.rest,
                   engine_status=lambda: bridge.status, no_rig=bridge.engine.no_rig,
                   plan_played=lambda: ((bridge.shorts or {}).get("plan") or {}).get("played"))
    bridge.session = sess
    engine.rootContext().setContextProperty("session", sess)
    app.aboutToQuit.connect(sess.shutdown)
    engine.load(QUrl.fromLocalFile(str(HERE / "qml/Main.qml")))
    if not engine.rootObjects():
        sys.exit("GuitarMood: the window failed to load")
    bridge.finished.connect(lambda: app.exit(0))  # not quit(): it asks the window, which refuses until the rig is down
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, lambda *_: bridge.shutdown())
    # No 33 ms tick any more (D98): a signal wakes the event loop itself, never waiting on some other
    # timer. Python's C handler writes to this socket, Qt sees it readable, Python runs the handler.
    sig_r, sig_w = socket.socketpair()
    sig_r.setblocking(False)
    sig_w.setblocking(False)
    signal.set_wakeup_fd(sig_w.fileno(), warn_on_full_buffer=False)
    sig_note = QSocketNotifier(sig_r.fileno(), QSocketNotifier.Type.Read, app)
    sig_note.activated.connect(lambda *_: sig_r.recv(64))
    app._signal_wakeup = (sig_r, sig_w, sig_note)  # kept alive with the app
    # tests / snapshots: open a place by its name (Main.qml's open(): a mode, a page, a sheet; D105)
    panel = os.environ.get("GUITARMOOD_PANEL", "")
    if job := os.environ.pop("GUITARMOOD_VIBE_INSTALL", ""):  # scripted: press "Install & play it" for this job once live
        def install_when_live():
            if bridge.status.get("engine") in ("live", "demo"):
                bridge.vibeInstall(job)
            else:
                QTimer.singleShot(1000, install_when_live)
        QTimer.singleShot(1000, install_when_live)
    if os.environ.get("GUITARMOOD_REMOTE"):  # tests / snapshots / benches: the phone remote on
        rm.setOn(True)
    if panel == "film":  # FILM IT on the current Section: FILM comes up with it
        film.filmSection("")
    elif panel == "doctor":  # the DOCTOR sheet (HelpLayer.qml, D103)
        doc.setOpen(True)
    elif panel and panel not in ("done", "recap"):  # (those two: DONE FOR TODAY, above)
        engine.rootObjects()[0].setProperty("route", panel)
    landing = os.environ.get("GUITARMOOD_FIRST_RUN")  # 1: as a first run (tests); else never in a snapshot or audit
    if gs.firstRun and not panel and (landing == "1" or (
            landing is None and not os.environ.get("GUITARMOOD_SNAPSHOT") and not os.environ.get("GUITARMOOD_AUDIT"))):
        engine.rootObjects()[0].setProperty("route", "setup")  # a new install lands on SETUP, once (D103)
    if short_dir := os.environ.get("GUITARMOOD_SHORT"):  # tests / snapshots: a Take's SHORT preview (D77)
        tk.openShort(short_dir)
        if os.environ.get("GUITARMOOD_SHORT_CONFIRM") and tk.state.get("short") and needs_confirm(tk.state["short"]):
            tk.upload(short_dir, False)  # only ever asks: a Short that needs no confirmation isn't pressed
    if panel in ("done", "recap"):  # tests / snapshots: DONE FOR TODAY pressed at start (D104)
        QTimer.singleShot(int(os.environ.get("GUITARMOOD_DONE_MS", "200")), lambda: sess.done("button"))
    if panel == "studio":  # tests / snapshots: a song in STUDIO
        if song := os.environ.get("GUITARMOOD_STUDIO_SONG"):
            QTimer.singleShot(100, lambda: studio.selectSong(song))
    if os.environ.get("GUITARMOOD_SEARCH") is not None:  # tests / snapshots: open search with this query
        def search():
            win = engine.rootObjects()[0]
            win.openSearch()
            field = win.findChild(QObject, "searchField")
            if field is not None:
                field.setProperty("text", os.environ["GUITARMOOD_SEARCH"])
        QTimer.singleShot(400, search)
    if os.environ.get("GUITARMOOD_TUNER"):  # tests / snapshots: press the tuner switch
        QTimer.singleShot(300, bridge.toggleTuner)
    if os.environ.get("GUITARMOOD_NOISE"):  # tests / snapshots: measure the active guitar's noise
        QTimer.singleShot(0, lambda: bridge.measureNoise(""))
    if os.environ.get("GUITARMOOD_CALIBRATE"):  # tests / snapshots: start calibrating the active guitar
        QTimer.singleShot(0, lambda: bridge.startCalibration(""))
    if audit_out := os.environ.get("GUITARMOOD_AUDIT"):  # tools/layout_audit.py: geometry at each size, then quit (D93)
        from .audit import probe
        probe.attach(app, engine, engine.rootObjects()[0], audit_out)
    elif shot := os.environ.get("GUITARMOOD_SNAPSHOT"):  # tests: render offscreen at WxH, save a PNG, quit
        path, _, size = shot.partition(",")
        win = engine.rootObjects()[0]
        if size:
            w, h = map(int, size.lower().split("x"))
            win.setWidth(w)
            win.setHeight(h)

        def grab():
            try:
                win.grabWindow().save(path)
            finally:
                app.exit(0)

        QTimer.singleShot(int(os.environ.get("GUITARMOOD_SNAPSHOT_MS", "1500")), grab)
    bridge.engine.start()
    if not os.environ.get("GUITARMOOD_NO_COVERS") and covers.missing():  # fetch any missing album art, quietly
        def fetch():
            covers.fetch_missing(log=lambda *_: None)
            bridge._dirty = True
        threading.Thread(target=fetch, daemon=True, name="covers").start()
    code = app.exec()
    if bridge.restart_to is not None:  # an installed vibe: update this checkout and start again on it
        try:
            if getattr(bridge, "restart_pull", True):  # the doctor's RESTART THE RIG doesn't update the checkout
                vibe.update_launcher()
        except Exception as e:  # noqa: BLE001 - start anyway, on what's here
            print(f"GuitarMood: {e}", file=sys.stderr)
        bank, sw = bridge.restart_to
        if bank is not None and sw is not None:
            os.environ["GUITARMOOD_GOTO"] = f"{bank},{sw}"
        os.execv(sys.executable, [sys.executable, *sys.argv])
    for job in (bridge.calibration, bridge.noise):  # never leave a pw-record behind (a snapshot exits without shutdown())
        if job:
            job.cancel()
            job._stop_proc()
    if bridge.tuner:
        bridge.tuner.stop()
    sys.exit(code)


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "covers":  # fetch the presets' album covers into ~/.config/guitarmood/covers
        return covers.main()
    if cmd in ("install", "uninstall"):
        from . import install
        return getattr(install, cmd)()
    if cmd in ("-h", "--help", "help"):
        return print(__doc__)
    run()


if __name__ == "__main__":
    main()
