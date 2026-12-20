"""LEARN's live judge, as the `live` context property (experiments D108): each tab note of the looped
range judged hit / early / late / wrong / miss while the pass plays, for the note highway.

The contract (shared with the highway view, which can be built on tests/fixtures/live-pass.jsonl):

  signals   noteJudged(e)   e = {id, t, string (1 = high E .. 7 = low B), fret, midi, verdict
                                 ("hit" | "early" | "late" | "wrong" | "miss"), dt_ms (played minus
                                 expected, song time; null on a miss), cents (null if unread),
                                 played_midi, at (monotonic s), pass}. Every note the level asks for
                                 in the looped range gets exactly one per pass; a miss comes once its
                                 window (60 ms song time) has closed and the DI past it is heard.
            heard(h)        h = {t (song time), midi, string_guess, level_db, at}: an onset no note
                                 took (an extra, or a wrong note while waiting).
            passEnded(s)    passStats at the pass's end, plus {pass, partial, level, latency_ms}.
  properties running        the judge is listening to a playing pass
            latencyMs       pluck -> noteJudged, ms (median of the last 20 judged onsets)
            passStats       {hit, early, late, wrong, miss, streak, best_streak, accuracy_pct,
                             score, notes, judged, mean_ms, extra}
            songTime        s, where a pluck made now lands (the highway's line): the player's
                            position + the capture's delay + the judge's latency. A pluck on the
                            line is judged dt 0; the owner hears the rig ~35 ms after it, the
                            calibrated latency carries how they play against the record.
            speed, level, levels (5), wait, auto, notes (the loop's tab notes, each with
            "required"), loop ([from, to] song s), calibrated (latency learned from this session),
            pitch ("tab": notes judged on pitch too; "off": an auto tab, onsets only, never "wrong"),
            shift (the Section's pitch_st: notes with no "di" are heard against their midi minus it)
  slots     start(), stop(), setWait(bool), setLevel(int), setAuto(bool)

How it hears, two ways that give the same onsets (D112):
  - rigd's ears, when the rig's host offers them (rig_ears.path(), rig_host.ears): rigd reads the guitar
    in its own cycle and runs the same detector (rig-host/src/detect.rs, a line-for-line port), and
    sends onsets with the sample clock ("c": the cycle's index and the moment it reached rigd). No
    recorder, no worker process, no audio through GuitarMood.
  - else (Qtractor, a rigd without ears, RIG_EARS=0): the same capture as the after-pass scorer
    (practice_coach.Capture on the guitar's dry input, one PipeWire node, never a second), tapped chunk
    by chunk into a worker process (live_judge.py serve, idle class and nice 19, D66).
This side maps onsets to song time and runs live_judge.Judge (tab matching stays here: it costs
microseconds an onset, D112): light Python on two threads, and nothing at all runs while live mode is off.
"""

import collections
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from .board import qr  # noqa: F401 - puts the rig repo on sys.path

import live_judge as lj  # noqa: E402
import live_levels  # noqa: E402
import notes  # noqa: E402
import practice_coach as pc  # noqa: E402
import rig_ears  # noqa: E402

ROOT = Path(lj.__file__).resolve().parent
POLL_S = 0.025        # the player's position, read this often while live
CLOCK_HZ = 30         # songTime's notify rate for the highway
DECIDE_S = lj.PITCH_Z + 0.08  # an onset leaves the worker at most this long after its sample: windows close after it
QUEUE_MAX = 400       # audio chunks waiting for the worker (~4 s): past it, drop and restart the stream
CALIBRATE_MIN = 8     # attacks a pass needs before the judge learns its latency from it
CALIBRATE_FIT = 0.45  # and the fit (live_judge.latency_fit) it must reach
ONSET_BIAS = 0.0126   # s: coach's onset time sits this long after the attack (D65); for latencyMs
STATE_NAME = "live-state.json"


def default_part(section):
    return "top" if re.search(r"\b(solo|lead)", section.get("name", ""), re.I) else "all"


def capture_s(quantum=None, rigd=False):
    """s from a pluck to its samples reaching the judge's clock: PipeWire's capture latency (1.5 quanta,
    D97), plus, through practice_coach.Capture, the recorder's async quantum (perf baseline). rigd's ears
    stamp each cycle as it reaches rigd-front (D112): no recorder quantum."""
    q = quantum or getattr(qr, "QUANTUM", 512)
    return (1.5 if rigd else 2.5) * q / lj.SR


def default_latency(speed, round_trip_ms=None, out_s=None, quantum=None, rigd=False):
    """The judge's latency before any pass has calibrated it (song s): the owner lines their sound,
    heard round_trip after the pluck, up with the record as it leaves the player. The player's
    output delay out_s is 1.5 quanta + mpv's buffer (LIVE_OUT_MS overrides it)."""
    q = quantum or getattr(qr, "QUANTUM", 512)
    if out_s is None:
        out_s = float(os.environ.get("LIVE_OUT_MS", 1000 * 1.5 * q / lj.SR)) / 1000
    rt = (round_trip_ms if round_trip_ms else 35.0) / 1000
    return -(out_s + capture_s(q, rigd) - rt) * speed


def judging(section, sn, pm=None):
    """How a Section's notes are judged: (shift, pitch, tuning).
    Each note is judged against its "di" (notes.section_notes, D107: the pitch the owner's guitar makes at
    its string and fret, before the rig's pitch stage); a note without one against midi - shift.
    shift: the Section's pitch_st (practice.section_sound: the library's copy wins), the fallback's.
    pitch: "tab" when the tab is a real one (source "file"); an AUTO guess (basic-pitch, D61) gets notes
      and frets wrong too often to call a note wrong (owner, wave 4): onsets only ("off").
    tuning: the owner's strings as the DI sounds them, low to high (midi), for heard notes' string guess:
      B E A D G B E, with the plan's retune in "recorded" mode (tabs.as_recorded)."""
    shift = section.get("pitch_st")
    try:
        import practice
        shift = practice.section_sound(section).get("pitch_st", shift)
    except Exception:  # noqa: BLE001 - the Section's own copy
        pass
    try:
        shift = int(shift or 0)
    except (TypeError, ValueError):
        shift = 0
    sn = sn or {}
    pitch = "tab" if sn.get("source") == "file" else "off"
    if os.environ.get("LIVE_PITCH") in ("tab", "off"):  # benches
        pitch = os.environ["LIVE_PITCH"]
    tuning = None
    retune = ((sn.get("plan") or {}).get("retune") or []) if sn.get("mode") == "recorded" else []
    if retune:
        strings = list(lj.TUNING)  # low B .. high E
        for r in retune:
            try:
                string, to = int(r[0]), int(r[-1])
            except (TypeError, ValueError, IndexError):
                continue
            if 1 <= string <= len(strings):
                strings[len(strings) - string] = to
        tuning = strings
    return shift, pitch, tuning


def spawn_worker():
    """live_judge.py serve under GuitarMood's own Python (it needs numpy only), as quiet background work."""
    return subprocess.Popen(pc.quiet([sys.executable, str(ROOT / "live_judge.py"), "serve"]), stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=pc.quiet_env(), bufsize=0)


class Live(QObject):
    noteJudged = Signal("QVariantMap", arguments=["e"])
    heard = Signal("QVariantMap", arguments=["h"])
    passEnded = Signal("QVariantMap", arguments=["s"])
    changed = Signal()            # level, wait, auto, notes, loop, speed, calibrated
    runningChanged = Signal()
    passStatsChanged = Signal()
    latencyMsChanged = Signal()
    songTimeChanged = Signal()    # CLOCK_HZ while running

    def __init__(self, practice=None, round_trip=None, spawn=None, state_path=None, monotonic=time.monotonic,
                 parent=None, ears=None):
        """practice: () -> the running practice.Practice (its player, capture, now, speed), or None.
        round_trip: () -> guitar -> speakers in ms (health, D97), or None. spawn: () -> a worker
        (Popen-like: stdin, stdout, poll, terminate); tests pass an in-process one. ears: () -> rigd's
        ears socket or None (rig_ears.path; a test that passes `spawn` gets none unless it passes this)."""
        super().__init__(parent)
        self._practice = practice or (lambda: None)
        self._round_trip = round_trip or (lambda: None)
        self._spawn = spawn or spawn_worker
        self._ears = ears if ears is not None else ((lambda: None) if spawn else rig_ears.path)
        self._rigd = False         # hearing through rigd's ears (D112), else through a capture and a worker
        self._state_path = Path(state_path) if state_path else None
        self._now = monotonic
        self._lock = threading.RLock()
        self._on = False
        self._running = False
        self._worker = None
        self._capture = None       # the capture tapped
        self._own_capture = None   # one we started (Practice wasn't scoring)
        self._q = queue.Queue(maxsize=QUEUE_MAX)
        self._threads = []
        self._stop_ev = threading.Event()
        self._samples = lj.SampleClock()
        self._song = lj.SongClock()
        self._passes = []          # [{"start": monotonic, "judge": Judge, "n": pass number, "partial": bool}]
        self._pass_n = 0
        self._now_key = None       # (section key, loop, a, first, b, level) the judges are built for
        self._tab = []             # the loop's tab notes
        self._required = []
        self._grid = None
        self._shift = 0            # the Section's pitch_st: the DI sounds the tab's pitch minus it (D100)
        self._pitch = "off"        # "tab" for an imported tab ("source": "file"), else onsets only
        self._tuning = None        # the strings as the DI sounds them, low to high (the tab's, if it says)
        self._speed = 1.0
        self._lat = None           # the judge's latency (song s)
        self._calibrated = False
        self._lat_hist = collections.deque(maxlen=3)
        self._decide = collections.deque(maxlen=20)  # pluck -> judgement, s
        self._stats = {}
        self._level = live_levels.LEVELS
        self._wait = False
        self._auto = False
        self._acc_hist = collections.deque(maxlen=live_levels.STEADY)
        self._paused_at = None     # wait mode: the attack the player is paused on
        self._heard_to = None      # song time the DI is decided up to (no onset before it is still coming)
        self._last_pos = None
        self._dropped = 0
        self._cpu = (None, None)   # the worker's (cpu s, monotonic) at the last heartbeat, for benches
        self._ticker = QTimer(self, interval=int(1000 / CLOCK_HZ), timeout=self.songTimeChanged.emit)
        self._load_state()

    # ---------------------------------------------------------------- state kept between sessions
    def _state_file(self):
        if self._state_path is not None:
            return self._state_path
        import practice
        return practice.SECTION.with_name(STATE_NAME)

    def _load_state(self):
        try:
            st = json.loads(self._state_file().read_text())
        except (OSError, ValueError):
            st = {}
        self._saved = st
        self._wait = bool(st.get("wait", False))
        self._auto = bool(st.get("auto", False))

    def _save_state(self, **kw):
        self._saved = {**self._saved, **kw}
        try:
            p = self._state_file()
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._saved, indent=1))
            tmp.replace(p)
        except OSError:
            pass

    def _changed(self):
        for sig in (self.changed, self.runningChanged, self.passStatsChanged, self.latencyMsChanged):
            sig.emit()

    # ---------------------------------------------------------------- properties
    @Property(bool, notify=runningChanged)
    def running(self):
        return self._running

    @Property(bool, notify=runningChanged)
    def listening(self):
        """Live mode is on (start() called): it judges whenever a practice() run plays (GIG reads it, D110)."""
        return bool(self._on)

    @Property(float, notify=latencyMsChanged)
    def latencyMs(self):
        d = sorted(self._decide)
        return round(1000 * d[len(d) // 2], 1) if d else 0.0

    @Property("QVariantMap", notify=passStatsChanged)
    def passStats(self):
        return dict(self._stats)

    @Property(float, notify=songTimeChanged)
    def songTime(self):
        return self.song_time()

    @Property(float, notify=changed)
    def speed(self):
        return self._speed

    @Property(int, notify=changed)
    def level(self):
        return self._level

    @Property(int, constant=True)
    def levels(self):
        return live_levels.LEVELS

    @Property(bool, notify=changed)
    def wait(self):
        return self._wait

    @Property(bool, notify=changed)
    def auto(self):
        return self._auto

    @Property(str, notify=changed)
    def pitch(self):
        return self._pitch

    @Property(int, notify=changed)
    def shift(self):
        return self._shift

    @Property(bool, notify=changed)
    def calibrated(self):
        return self._calibrated

    @Property("QVariantList", notify=changed)
    def notes(self):
        req = {x.get("id") for x in self._required}
        return [{**{k: x.get(k) for k in ("id", "t", "d", "midi", "string", "fret", "tech")}, "required": x.get("id") in req}
                for x in self._tab]

    @Property("QVariantList", notify=changed)
    def loop(self):
        k = self._now_key
        return [k[3], k[4]] if k else []

    def song_time(self, at=None):
        """Where a pluck made at monotonic `at` (now) lands in song time: -1 when not running."""
        at = self._now() if at is None else at
        with self._lock:
            pos = self._song.position(at) if self._running else None
            if pos is None or self._lat is None:
                return -1.0
            return float(pos + self._cap() * self._speed + self._lat)

    def _cap(self):
        return capture_s(rigd=self._rigd)

    def _basis(self):
        """How much later a pluck's samples reach the judge through a capture than through rigd's ears (s):
        the latency kept in live-state.json is the capture's, so a latency learned on either path holds on both."""
        return capture_s() - self._cap()

    def _hear_through(self, rigd):
        """Switch the path: the latency moves by the difference in when a pluck's samples arrive."""
        if rigd == self._rigd:
            return
        old = self._basis()
        self._rigd = rigd
        d = self._basis() - old
        with self._lock:
            self._lat_hist = collections.deque((v + d for v in self._lat_hist), maxlen=self._lat_hist.maxlen)
            if self._lat is not None:
                self._lat += d * self._speed

    # ---------------------------------------------------------------- slots
    @Slot()
    def start(self):
        """Live mode on: listen whenever Practice plays (nothing runs until then)."""
        if self._on:
            return
        self._on = True
        self._stop_ev.clear()
        t = threading.Thread(target=self._clock_loop, daemon=True, name="live-clock")
        self._threads = [t]
        t.start()
        self._ticker.start()

    @Slot()
    def stop(self):
        self._on = False
        self._stop_ev.set()
        for t in self._threads:
            if t is not threading.current_thread():
                t.join(2)
        self._threads = []
        self._ticker.stop()
        self._detach()

    def shutdown(self):
        self.stop()

    @Slot(bool)
    def setWait(self, on):
        on = bool(on)
        with self._lock:
            self._wait = on
            for p in self._passes:
                p["judge"].wait = on
            if not on:
                self._resume()
        self._save_state(wait=on)
        self._changed()

    @Slot(int)
    def setLevel(self, level):
        level = max(1, min(live_levels.LEVELS, int(level)))
        with self._lock:
            self._level = level
            self._acc_hist.clear()
            key = self._key_now()
            self._saved.setdefault("levels", {})
            if key:
                self._saved["levels"][key] = level
        self._save_state(levels=self._saved.get("levels", {}))
        with self._lock:
            self._now_key = None  # the next tick rebuilds the tab, from the next pass
        self._changed()

    @Slot(bool)
    def setAuto(self, on):
        self._auto = bool(on)
        self._save_state(auto=self._auto)
        self._changed()

    @Slot(bool)
    def hold(self, on):
        """The player was paused (True) or let go (False) by its owner, not by wait mode: GIG's pause and its
        count-in (D110). The song clock holds its position meanwhile, so no window closes on a paused record."""
        at = self._now()
        with self._lock:
            if on and not self._song.paused:
                pos = self._song.position(at)
                self._song.pause(pos if pos is not None else (self._last_pos or 0.0), at)
            elif not on and self._song.paused and self._paused_at is None:
                self._song.resume(at)

    @Slot()
    def finishPass(self):
        """The record is about to stop on purpose at its end (GIG's whole song, D110): the pass playing now is
        judged to the end at once (any note still open is a miss) and passEnded says so, as a whole pass."""
        out, ended = [], []
        with self._lock:
            for p in self._passes:
                if not p["ended"]:
                    out += [(k, {**e, "pass": p["n"]}) for k, e in p["judge"].finish(self._now())]
                    p["ended"] = True
                    ended.append(p)
            if ended:
                self._stats = ended[-1]["judge"].stats()
            self._passes = [p for p in self._passes if p not in ended]
        self._emit(out)
        for p in ended:
            self._pass_done(p)

    # ---------------------------------------------------------------- attach / detach
    def _key_now(self):
        pm = self._practice()
        now = getattr(pm, "now", None) or {}
        return now.get("key")

    def _attach(self, pm):
        """Practice is playing: listen on rigd's ears if the rig offers them, else tap Practice's capture
        (or one of our own) into a worker."""
        try:
            sock = self._ears()
        except Exception:  # noqa: BLE001 - no rig state: the capture
            sock = None
        if sock:
            try:
                self._worker = rig_ears.JudgeWorker(sock, self._speed)
            except OSError:
                self._worker = None  # a rigd that just stopped: the capture
            if self._worker is not None:
                self._hear_through(True)
                self._capture = None
                self._samples = lj.SampleClock()
                self._q = queue.Queue(maxsize=QUEUE_MAX)
                w = threading.Thread(target=self._write_loop, daemon=True, name="live-write")  # the speed, nothing else
                r = threading.Thread(target=self._read_loop, daemon=True, name="live-read")
                self._threads += [w, r]
                w.start()
                r.start()
                return True
        self._hear_through(False)
        cap = getattr(pm, "capture", None)
        if cap is None or not cap.alive():
            try:
                self._own_capture = cap = pc.Capture()
            except (OSError, RuntimeError) as e:
                self._say(f"Live: can't hear the guitar ({e})")
                return False
        try:
            self._worker = self._spawn()
        except OSError as e:
            self._say(f"Live: the judge didn't start ({e})")
            if self._own_capture is not None:
                self._own_capture.close()
                self._own_capture = None
            return False
        self._capture = cap
        self._samples = lj.SampleClock()
        self._stream_base = cap.samples if hasattr(cap, "samples") else 0
        self._last_end = None
        self._q = queue.Queue(maxsize=QUEUE_MAX)
        w = threading.Thread(target=self._write_loop, daemon=True, name="live-write")
        r = threading.Thread(target=self._read_loop, daemon=True, name="live-read")
        self._threads += [w, r]
        w.start()
        r.start()
        cap.listen(self._tap)
        return True

    def _detach(self):
        with self._lock:
            was = self._running
            self._running = False
            if self._capture is not None:
                self._capture.unlisten(self._tap)
            self._capture = None
            w, self._worker = self._worker, None
            self._passes = []  # live mode stopped: a pass cut short isn't judged further
            self._now_key = None
            self._last_pos = None  # a restart mid-loop is a partial pass, not a wrap (D109)
            self._resume()
        try:
            self._q.put_nowait(None)
        except queue.Full:
            pass
        if w is not None:
            try:
                w.stdin.write(b"Q")
                w.stdin.close()
            except (OSError, ValueError):
                pass
            try:
                w.wait(2)
            except subprocess.TimeoutExpired:
                w.terminate()
                w.wait(2)
            except AttributeError:
                pass
        if self._own_capture is not None:
            self._own_capture.close()
            self._own_capture = None
        if was:
            self._changed()

    def _say(self, text):
        pm = self._practice()
        if pm is not None and getattr(pm, "notify", None):
            pm.notify(text)

    # ---------------------------------------------------------------- audio in -> worker
    def _tap(self, arrived, x, end):
        """The capture's reader thread: never waits."""
        try:
            self._q.put_nowait((arrived, x, end))
        except queue.Full:
            self._dropped += 1

    def _write_loop(self):
        w = self._worker
        while True:
            item = self._q.get()
            if item is None or w is None:
                return
            if item[0] == "speed":  # the one writer: control and audio never interleave
                try:
                    w.stdin.write(lj.frame_speed(item[1]))
                except (OSError, ValueError):
                    return
                continue
            arrived, x, end = item
            start = end - len(x)
            with self._lock:
                self._samples.add(arrived, end)
            try:
                w.stdin.write(lj.frame_audio(start, x))
            except (OSError, ValueError):
                return

    def _read_loop(self):
        w = self._worker
        if w is None:
            return
        try:
            for line in w.stdout:
                if self._stop_ev.is_set() and not self._on:
                    return
                self._line(line)
        except (OSError, ValueError):  # rigd's socket closed under us: live mode stopped, or the rig did
            return

    def _line(self, line):
        """One line from the worker or rigd's ears: onsets, a heartbeat, and (rigd) the sample clock."""
        try:
            msg = json.loads(line)
        except ValueError:
            return
        if "c" in msg:  # rigd's ears: the sample clock comes with the onsets (D112)
            with self._lock:
                self._samples.add(msg["c"][1], msg["c"][0])
        if "o" in msg:
            for o in msg["o"]:
                self._onset(o)
        if "p" in msg:
            self._heartbeat(msg)

    # ---------------------------------------------------------------- onsets -> judgements
    def _pass_at(self, t):
        for p in reversed(self._passes):
            if p["start"] <= t:
                return p
        return None

    def _onset(self, o):
        out = []
        with self._lock:
            t = self._samples.time_of(o["i"])
            if t is None or self._lat is None:
                return
            p = self._pass_at(t)
            pos = self._song.position(t)
            if p is None or pos is None:
                return
            now = self._now()
            ev = p["judge"].onset(pos + self._lat, o.get("midi"), now, o.get("db"), pluck=t - self._cap() - ONSET_BIAS)
            p["onsets"].append((pos, o.get("midi")))
            judged = [e for k, e in ev if k == "noteJudged"]
            if judged:
                self._stats = p["judge"].stats()
            if judged and self._paused_at is not None and p["judge"].waiting is None:
                self._resume()
            out = [(k, {**e, "pass": p["n"]}) for k, e in ev]
        self._emit(out)

    def _heartbeat(self, msg):
        out, ended = [], []
        with self._lock:
            self._cpu = (msg.get("cpu"), msg.get("t"))
            t = self._samples.time_of(msg["p"] - int(DECIDE_S * lj.SR))
            if t is None:
                return
            pos = self._song.position(t)
            th = self._samples.time_of(msg["p"] - int((lj.PITCH_Z + 0.012) * lj.SR))
            ph = self._song.position(th) if th is not None else None
            self._heard_to = None if ph is None or self._lat is None else ph + self._lat
            for k, p in enumerate(self._passes):
                last = k == len(self._passes) - 1
                if not last and t >= self._passes[k + 1]["start"] and not p["ended"]:
                    out += [(kk, {**e, "pass": p["n"]}) for kk, e in p["judge"].finish(self._now())]
                    p["ended"] = True
                    ended.append(p)
                elif last and pos is not None and self._lat is not None and t >= p["start"]:
                    # (a sample decided from before the wrap is the old stretch's: D109)
                    out += [(kk, {**e, "pass": p["n"]}) for kk, e in p["judge"].advance(pos + self._lat, self._now())]
            if out:
                cur = self._passes[-1] if self._passes else None
                if cur is not None:
                    self._stats = cur["judge"].stats()
            for p in ended:
                self._passes.remove(p)
        self._emit(out)
        for p in ended:
            self._pass_done(p)

    def _pass_done(self, p):
        st = p["judge"].stats()
        lat_ms = None if self._lat is None else round(self._lat * 1000, 1)
        self.passEnded.emit({**st, "pass": p["n"], "partial": p["partial"], "level": p["level"], "latency_ms": lat_ms,
                             "wait": p["judge"].wait})
        if not p["partial"] and not p["judge"].wait:
            self._calibrate(p)
            if self._auto and not getattr(self._practice(), "fixed_level", False):  # GIG's level stays put (D110)
                self._acc_hist.append(st["accuracy_pct"])
                nl = live_levels.next_level(self._level, self._acc_hist)
                if nl != self._level:
                    self.setLevel(nl)
                    self._say(f"Live: level {nl}")
        self._changed()

    def _calibrate(self, p):
        """The pass's onsets say where its notes line up: that latency for the passes after it."""
        atk = p["judge"].attacks
        if len(atk) < CALIBRATE_MIN:
            return
        lat, fit = lj.estimate_latency(atk, p["onsets"], shift=self._shift)
        if lat is None or fit < CALIBRATE_FIT:
            return
        with self._lock:
            self._lat_hist.append(lat / max(self._speed, 1e-3))  # real seconds: song seconds scale with speed
            v = sorted(self._lat_hist)[len(self._lat_hist) // 2]
            self._lat = v * self._speed
            self._calibrated = True
        self._save_state(latency_s_per_speed=v - self._basis())  # kept in the capture's terms

    def _emit(self, events):
        for k, e in events:
            if k == "noteJudged" and e.get("pluck_at") is not None:
                self._decide.append(e["at"] - e["pluck_at"])  # pluck -> judged, held matches included
            (self.noteJudged if k == "noteJudged" else self.heard).emit(e)
        if any(k == "noteJudged" for k, _ in events):
            self._changed()

    # ---------------------------------------------------------------- the clock thread
    def _clock_loop(self):
        said = None
        while not self._stop_ev.wait(POLL_S):
            try:
                self._clock_tick()
            except Exception as e:  # noqa: BLE001 - said once; live mode goes on (the player may be coming or going)
                if str(e) != said:
                    said = str(e)
                    self._say(f"Live: {e}")

    def _clock_tick(self):
        pm = self._practice()
        player = getattr(pm, "player", None) if pm is not None else None
        playing = player is not None and getattr(player, "alive", lambda: False)() and bool(getattr(pm, "now", None))
        if not playing:
            if self._running or self._worker is not None:
                self._detach()
            return
        if self._worker is None:
            if not self._attach(pm):
                return
        now_d = dict(pm.now)
        speed = float(getattr(pm, "speed", 1.0) or 1.0)
        at = self._now()
        pos = player.position()
        with self._lock:
            if speed != self._speed:
                self._speed = speed
                self._song.set_speed(speed, at)
                try:
                    self._q.put_nowait(("speed", speed))
                except queue.Full:
                    pass
                if self._lat_hist:
                    self._lat = sorted(self._lat_hist)[len(self._lat_hist) // 2] * speed
                elif self._lat is not None:
                    self._lat = self._initial_latency(speed)
            key = (now_d.get("key"), tuple(now_d.get("loop") or ()), float(now_d["a"]), float(now_d["first"]),
                   float(now_d["b"]), self._level)
            if key != self._now_key:
                self._build(pm, now_d, key)
            wrapped = self._last_pos is not None and pos is not None and pos < self._last_pos - 0.5
            self._song.poll(at, pos)
            if pos is not None:
                self._last_pos = pos
            if self._lat is None:
                self._lat = self._initial_latency(speed)
            if wrapped or not self._passes:
                self._new_pass(at, partial=not wrapped and pos is not None and pos > float(now_d["first"]) - 0.05)
            cur = self._passes[-1]
            if getattr(pm, "_turn", None) == "hear" and cur["judge"].attacks and not any(cur["judge"].done) \
                    and at - cur["start"] < 0.5:  # HEAR, THEN PLAY (D79): a turn the owner listens to isn't judged
                cur["judge"] = lj.Judge([], 0.0, 0.0)
                cur["partial"] = True
            if not self._running:
                self._running = True
                changed = True
            else:
                changed = False
            if self._wait:
                self._wait_tick(pm, player, at)
        if changed:
            self._changed()

    def _initial_latency(self, speed):
        """The judge's latency before this session calibrates: the last session's, else the physical default."""
        v = self._saved.get("latency_s_per_speed")
        if v is not None:
            self._calibrated = False
            return (float(v) + self._basis()) * speed
        return default_latency(speed, self._round_trip(), rigd=self._rigd)

    def _build(self, pm, now_d, key):
        """A new Section, loop or level: the loop's tab, the level's notes, a fresh pass from the next wrap."""
        s = now_d["section"]
        sn = notes.section_notes(s, lead=0.0, part=default_part(s))
        self._shift, self._pitch, self._tuning = judging(s, sn, pm)
        first, b = float(now_d["first"]), float(now_d["b"])
        tab = [x for x in (sn or {}).get("notes") or [] if x.get("string") and first - 1e-6 <= float(x["t"]) < b]
        try:
            self._grid = pc.cached_grid(s, pm.grids_dir) if hasattr(pm, "grids_dir") else None
        except Exception:  # noqa: BLE001 - levels guess a grid without one
            self._grid = None
        if key[0] != (self._now_key or (None,))[0]:
            lv = (self._saved.get("levels") or {}).get(now_d.get("key"))
            if lv:
                self._level = int(lv)
                key = key[:5] + (self._level,)
        self._tab = tab
        self._required = live_levels.notes_for(tab, self._level, self._grid)
        self._now_key = key
        cut = [p for p in self._passes if not p["ended"]]  # a pass the change cut short: its notes judged, as partial
        self._passes = [p for p in self._passes if p["ended"]]
        out = []
        for p in cut:
            out += [(k, {**e, "pass": p["n"]}) for k, e in p["judge"].finish(self._now())]
            p["partial"], p["ended"] = True, True
        self._emit(out)
        for p in cut:
            self._pass_done(p)
        self._changed()

    def _new_pass(self, at, partial):
        lo, hi = self._now_key[3], self._now_key[4]
        if partial:
            pos = self._song.position(at)
            lo = max(lo, (pos or lo) + self._cap() * self._speed + (self._lat or 0) + lj.TOL)
        self._pass_n += 1
        j = lj.Judge(self._required, lo, hi, wait=self._wait, shift=self._shift, pitch=self._pitch, tuning=self._tuning)
        for p in self._passes:
            p.setdefault("ended", False)
        self._passes.append({"start": at, "judge": j, "n": self._pass_n, "partial": partial, "ended": False,
                             "onsets": [], "level": self._level})
        self._stats = j.stats()
        self._paused_at = None
        self._heard_to = None

    # ---------------------------------------------------------------- wait mode
    def _wait_tick(self, pm, player, at):
        """The player pauses on the next note until it's played right (the judge resumes it)."""
        if not self._passes or self._paused_at is not None:
            return
        j = self._passes[-1]["judge"]
        k = j.next_attack()
        if k is None or (j.held is not None and j.held[0] == k):
            return
        # once its window has closed and the DI past it is decided with nothing played: pausing on the
        # note itself would stop the record at every note for the ~0.1 s a right one takes to be judged
        close = j.attacks[k]["t"] + lj.TOL
        if self.song_time(at) >= close and self._heard_to is not None and self._heard_to >= close:
            try:
                player.command("set_property", "pause", True)
            except (OSError, RuntimeError, ValueError):
                return
            self._song.pause(self._song.position(at), at)
            j.waiting, j.wait_from = k, at - self._cap()  # plucks from the pause on (their samples arrive later)
            self._paused_at = k
            passes = getattr(pm, "passes", None)
            if passes is not None:  # a paused pass isn't one the after-pass scorer can time
                passes.speed_changed(getattr(pm, "speed", 1.0))

    def _resume(self):
        if self._paused_at is None:
            return
        self._paused_at = None
        pm = self._practice()
        player = getattr(pm, "player", None) if pm is not None else None
        if player is not None:
            try:
                player.play()
            except (OSError, RuntimeError, ValueError):
                pass
        self._song.resume(self._now())
        for p in self._passes:
            p["judge"].waiting = None
