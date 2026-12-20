"""The mini-games (experiments D111) as the `games` context property: NOTE HUNT, POCKET and SHAPE SHIFTER
(minigames.py), heard from the guitar's DI, played from the pedal.

How it hears (Ear): the detection LEARN's live judge already has (D108). The guitar's dry input (practice_coach
.Capture, or Practice's own when one is running: never a second recorder while it plays) is tapped chunk by chunk
into live_judge's worker (`live_judge.py serve`, idle class and nice 19), which returns each onset about 75 ms
after its sample, with the pitch YIN reads 10-70 ms into the note. A note YIN can't read that early gets a
second look over 20-150 ms here, then a third: the partials new at the onset (new_pitch), since in an arpeggio the
note before still rings and YIN finds no period in the mix (a game asks for one pitch, so an unread note is worth
the wait). Nothing runs
between rounds: the capture and the worker start with the round and stop with it.

POCKET's click (Metronome) is a click track synthesised for the round (minigames.click_track), played by mpv
into the rig's output as Practice plays the Record, its position polled every 25 ms into live_judge.SongClock:
an onset lands on the click's clock exactly as LEARN's do on the Record's (live_bridge: position at the
sample's arrival + the judge's latency), and each round's median offset is kept as the next rounds' sync.

The contract (README-UI.md "Mini-games"):
  state     {shown, phase: "pick" | "card" | "count" | "round" | "end", game, games: [card], count, round, end,
             listening, error, pedal: {bank, jobs: [{sw, job, label, detail}]}, options, stamp}
  signals   verdict(e) (a hit, a miss, a wrong note: for the flash), quit() (leave the page)
  slots     setShown(bool), pick(id), go(), stop(), next(), prev(), back() -> bool, press(job), setOption(key, value)
"""

import collections
import json
import os
import queue
import random
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import numpy as np
from PySide6.QtCore import Property, QObject, Qt, QTimer, Signal, Slot

from . import minigames as mg
from .board import qr

import live_judge as lj  # noqa: E402 - the rig repo, on sys.path through .board
import practice_coach as pc  # noqa: E402

from . import live_bridge

LATE_A, LATE_Z, LATE_MIN = 0.020, 0.150, 0.035  # s after an onset: an unread note's second look
NEW_FLOOR_DB, NEW_BELOW_DB = -45.0, 20.0  # the third look only for an onset this loud, and within this of the loudest
NEW_N = 4096
NEW_MIDI = np.arange(33, 90)            # A1 .. F6
NEW_F0 = 440.0 * 2 ** ((NEW_MIDI - 69) / 12)
NEW_H = np.arange(1, 7)
NEW_W = 1 / NEW_H ** 0.6
NEW_BINS = np.rint(NEW_F0[:, None] * NEW_H[None, :] / (lj.SR / NEW_N)).astype(int)
RING_S = 1.0          # s of DI kept for it
POLL_S = 0.025        # the click's position, read this often during a POCKET round
QUEUE_MAX = 400


def second_look(get, i, nxt=None):
    """The pitch (midi float or None) of a note the worker's YIN left unread: YIN again over LATE_A..LATE_Z after its
    onset at sample i, cut 5 ms before the next onset (nxt). get(a, b) -> the DI samples [a, b) (or None)."""
    end = i + int(LATE_Z * lj.SR)
    if nxt is not None:
        end = min(end, nxt - int(0.005 * lj.SR))
    if end - i < int(LATE_MIN * lj.SR):
        return None
    x = get(i + int(LATE_A * lj.SR), end)
    if x is None or len(x) < int((LATE_MIN - LATE_A) * lj.SR):
        return None
    return lj.yin_midi(x)


def new_pitch(get, i, nxt=None):
    """The third look (D111): the pitch whose partials are new at the onset at sample i. The note before often still
    rings (an arpeggio across strings), so YIN on the mix finds no period; the spectrum 10-80 ms after the onset less
    the 60 ms before it keeps the new note's partials, and the candidate (A1..F6) whose six harmonics hold the most of
    that difference wins. Octave slips don't matter to a pitch class. -> midi float or None."""
    e = i + int(0.08 * lj.SR)
    if nxt is not None:
        e = min(e, nxt - int(0.005 * lj.SR))
    post = get(i + int(0.010 * lj.SR), e)
    if post is None or len(post) < 256:
        return None
    pre = get(i - int(0.065 * lj.SR), i - int(0.005 * lj.SR))

    def spec(x):
        x = np.asarray(x, np.float64)
        return np.abs(np.fft.rfft(x * np.hanning(len(x)), NEW_N)) / (len(x) / 2)
    d = spec(post)
    if pre is not None and len(pre) >= 256:
        d = np.maximum(d - spec(pre), 0.0)
    top = len(d) - 2
    b = np.minimum(NEW_BINS, top)
    dm = np.maximum(np.maximum(d[b - 1], d[b]), d[b + 1]) * (NEW_BINS < top)
    sal = (dm * NEW_W).sum(1)
    if sal.max() <= 0:
        return None
    return float(NEW_MIDI[int(np.argmax(sal))])


def read_pitch(get, i, nxt=None, db=None, loud=None, new=True):
    """An onset the worker's YIN left unread: YIN again over a longer window (the second look), then the new partials
    (the third), the latter only for an onset loud enough to be a played note. -> (midi or None, "late" | "new" | None)."""
    m = second_look(get, i, nxt)
    if m is not None:
        return m, "late"
    floor = NEW_FLOOR_DB if loud is None else max(NEW_FLOOR_DB, loud - NEW_BELOW_DB)
    if new and db is not None and db >= floor:
        m = new_pitch(get, i, nxt)
        if m is not None:
            return m, "new"
    return None, None


RING_DB = 2.0  # dB: an onset on the pitch still ringing is a new pick only if it's this much louder than the last one


def ringing(prev, ev):
    """True when onset ev is the note before still ringing, not a new pick: the same pitch class, no louder than the
    last onset (+RING_DB). A decaying string throws weak onsets of its own (the flux of its beating partials), each a
    little quieter; picking it again jumps its level. Both pitches must read, else it's a new note."""
    if prev is None or prev.get("midi") is None or ev.get("midi") is None:
        return False
    if int(round(prev["midi"])) % 12 != int(round(ev["midi"])) % 12:
        return False
    if prev.get("db") is None or ev.get("db") is None:
        return False
    return ev["db"] <= prev["db"] + RING_DB


# how each game reads a note's pitch (D111): NOTE HUNT asks for single notes and takes YIN's word only (a scrape or a
# pick tap never reads as a note); SHAPE SHIFTER's arpeggios ring into each other, so it adds the new partials;
# POCKET judges time only
PITCH = {"hunt": "yin", "shapes": "new", "pocket": False}


class Ear:
    """Onsets with their pitch from the guitar's DI, for a round. on_note(ev) gets, on the Ear's reader thread,
    {"i" (sample index), "arrival" (monotonic, when that sample reached us), "pluck_at" (monotonic, the pluck:
    arrival - the capture's delay - coach's onset bias), "midi" (float or None), "db", "read": "onset" | "late"
    | "new" | None, "env", "at" (monotonic, now)}. pitch: "yin" (the worker's read, then a second look), "new" (and
    then the new partials), False: every onset at once (POCKET judges time only)."""

    def __init__(self, on_note, pitch=True, practice=None, capture=None, spawn=None, monotonic=time.monotonic):
        self.on_note = on_note
        self.pitch = pitch
        self._practice = practice or (lambda: None)
        self._capture_factory = capture or (lambda: pc.Capture())
        self._spawn = spawn or live_bridge.spawn_worker
        self._now = monotonic
        self._lock = threading.Lock()
        self._q = queue.Queue(maxsize=QUEUE_MAX)
        self._threads = []
        self._cap = self._own = self._worker = None
        self._samples = lj.SampleClock()
        self._ring = collections.deque()  # (start index, samples)
        self._ring_n = 0
        self._pending = []                # unread onsets waiting for their second look
        self._loud = None                 # the loudest onset this round (dBFS): the third look's floor follows it
        self._prev = None                 # the last onset sent or dropped (the ring rule follows the decay)
        self.rings = 0                    # onsets dropped as the note before still ringing
        self._recent = collections.deque(maxlen=16)  # recent onset indices (the second look stops at the next)
        self.dropped = 0
        self.cpu = None                   # the worker's CPU s at its last heartbeat (benches)
        self.running = False

    def start(self):
        if self.running:
            return True
        pm = self._practice()
        cap = getattr(pm, "capture", None)
        if cap is None or not cap.alive():
            self._own = cap = self._capture_factory()
        self._worker = self._spawn()
        self._cap = cap
        self.running = True
        for name, fn in (("games-write", self._write_loop), ("games-read", self._read_loop)):
            t = threading.Thread(target=fn, daemon=True, name=name)
            self._threads.append(t)
            t.start()
        cap.listen(self._tap)
        return True

    def stop(self):
        if not self.running:
            return
        self.running = False
        if self._cap is not None:
            self._cap.unlisten(self._tap)
        try:
            self._q.put_nowait(None)
        except queue.Full:
            pass
        w, self._worker = self._worker, None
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
        if self._own is not None:
            self._own.close()
            self._own = None
        self._cap = None
        for t in self._threads:
            if t is not threading.current_thread():
                t.join(2)
        self._threads = []

    # ---- audio in -> the worker
    def _tap(self, arrived, x, end):
        try:
            self._q.put_nowait((arrived, x, end))
        except queue.Full:
            self.dropped += 1

    def _write_loop(self):
        w = self._worker
        while True:
            item = self._q.get()
            if item is None or w is None:
                return
            arrived, x, end = item
            start = end - len(x)
            with self._lock:
                self._samples.add(arrived, end)
                if self.pitch:
                    self._ring.append((start, x))
                    self._ring_n += len(x)
                    while self._ring and self._ring_n - len(self._ring[0][1]) > RING_S * lj.SR:
                        self._ring_n -= len(self._ring.popleft()[1])
            try:
                w.stdin.write(lj.frame_audio(start, x))
            except (OSError, ValueError):
                return

    def _read_loop(self):
        w = self._worker
        if w is None:
            return
        for line in w.stdout:
            if not self.running:
                return
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            for o in msg.get("o", ()):
                self._onset(o)
            if "p" in msg:
                self.cpu = msg.get("cpu")
                self._second_looks(int(msg["p"]))

    def _onset(self, o):
        with self._lock:
            arrival = self._samples.time_of(o["i"])
            self._recent.append(int(o["i"]))
        if o.get("db") is not None:
            self._loud = max(self._loud if self._loud is not None else -200.0, float(o["db"]))
        if arrival is None:
            return
        ev = {"i": int(o["i"]), "arrival": arrival, "pluck_at": arrival - live_bridge.capture_s() - live_bridge.ONSET_BIAS,
              "midi": o.get("midi"), "db": o.get("db"), "env": o.get("env"), "read": "onset" if o.get("midi") is not None else None}
        if ev["midi"] is None and self.pitch:
            self._pending.append(ev)
            return
        self._send(ev)

    def _second_looks(self, processed):
        if not self._pending:
            return
        still = []
        for ev in self._pending:
            i = ev["i"]
            if processed < i + int(LATE_Z * lj.SR):
                still.append(ev)
                continue
            nxt = min((k for k in self._recent if k > i), default=None)
            m, how = read_pitch(self._slice, i, nxt, ev.get("db"), self._loud, new=self.pitch == "new")
            if m is not None:
                ev = {**ev, "midi": round(m, 2), "read": how}
            self._send(ev)
        self._pending = still

    def _slice(self, a, b):
        import numpy as np
        with self._lock:
            parts = [(s, x) for s, x in self._ring if s < b and s + len(x) > a]
        if not parts:
            return None
        s0 = parts[0][0]
        x = np.concatenate([x for _, x in parts])
        return x[max(0, a - s0): max(0, b - s0)]

    def _send(self, ev):
        prev, self._prev = self._prev, ev
        if self.pitch and ringing(prev, ev):  # POCKET wants every stroke, the same note or not
            self.rings += 1
            return
        ev["at"] = self._now()
        try:
            self.on_note(ev)
        except Exception:  # noqa: BLE001 - a game's bug never stops the ear
            pass


class Metronome:
    """POCKET's click track played by mpv into the rig's output; position(at) is where the click is at
    monotonic `at` (live_judge.SongClock over time-pos polls), None before it plays."""

    def __init__(self, wav, seconds, player=None, monotonic=time.monotonic, poll=POLL_S):
        self.wav, self.seconds = Path(wav), float(seconds)
        self._player_factory = player or self._mpv
        self._now = monotonic
        self._poll = poll
        self._song = lj.SongClock()
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None
        self.player = None

    def _mpv(self, wav, seconds):
        pm = qr.fcb_router.practice_mod
        runtime = Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp")
        return pm.Mpv(wav, 0.0, seconds, 1.0, 0.0, sock=runtime / f"guitarmood-games-{os.getpid()}.sock", loop=False)

    def start(self):
        self.player = self._player_factory(self.wav, self.seconds)
        self._thread = threading.Thread(target=self._loop, daemon=True, name="games-click")
        self._thread.start()

    def _loop(self):
        while not self._stop.wait(self._poll):
            p = self.player
            if p is None:
                return
            try:
                pos = p.position()
            except Exception:  # noqa: BLE001 - mpv went away: the round ends on its own clock
                return
            at = self._now()
            with self._lock:
                self._song.poll(at, pos)

    def position(self, at=None):
        at = self._now() if at is None else at
        with self._lock:
            return self._song.position(at)

    def stop(self):
        self._stop.set()
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(2)
        p, self.player = self.player, None
        if p is not None:
            try:
                p.close()
            except Exception:  # noqa: BLE001
                pass


def cues_on():
    """practice.py's headphone cues switch (`practice.py cues off`), which the games honour."""
    try:
        pm = qr.fcb_router.practice_mod
        return bool(json.loads(pm.SECTION.with_name("practice-state.json").read_text()).get("cues", True))
    except (OSError, ValueError, AttributeError):
        return True


class Games(QObject):
    stateChanged = Signal()
    verdict = Signal("QVariantMap", arguments=["e"])
    quit = Signal()
    _noteIn = Signal("QVariantMap")  # the Ear's thread -> the UI thread

    def __init__(self, store=None, ear=None, metronome=None, cues=None, on_pedal=None, practice=None,
                 round_trip=None, tuning=None, monotonic=time.monotonic, rng=None, parent=None):
        """ear: (on_note, pitch) -> an Ear-like (start, stop); metronome: (wav, seconds) -> a Metronome-like
        (start, stop, position); cues: (*names) -> None, the headphone cues (None: silent); on_pedal: (table,
        words) the router's table and the foot strip's words while a game is on screen (None when it isn't);
        tuning: () -> the active guitar's tuning ("B E A D G B E")."""
        super().__init__(parent)
        self.store = store or mg.Store()
        self._ear_factory = ear or (lambda on_note, pitch: Ear(on_note, pitch=pitch, practice=practice))
        self._met_factory = metronome or (lambda wav, seconds: Metronome(wav, seconds))
        self._cues = cues
        self._on_pedal = on_pedal
        self._round_trip = round_trip or (lambda: None)
        self._tuning = tuning or (lambda: mg.STANDARD7)
        self._now = monotonic
        self._rng = rng or random.Random()
        self._shown = False
        self._phase = "pick"
        self._game = self.store.option("game", mg.IDS[0])
        if self._game not in mg.IDS:
            self._game = mg.IDS[0]
        self._round = None
        self._ear = None
        self._met = None
        self._wav = None
        self._count = 0
        self._end = None
        self._error = ""
        self._pinned = False   # a demo state (the audit's fixtures): nothing runs
        self._demo_opts = None  # a demo's options (never written to the store)
        self._state = {}
        self._deadline = QTimer(self, singleShot=True, timeout=self._tick)
        self._deadline.setTimerType(Qt.PreciseTimer)  # a beat's miss is due to the ms, not within 5 % (Qt's coarse default)
        self._counter = QTimer(self, interval=1000, timeout=self._count_tick)
        self._noteIn.connect(self._note)
        self._refresh()

    # ---------------------------------------------------------------- the state QML reads
    @Property("QVariantMap", notify=stateChanged)
    def state(self):
        return self._state

    def _options(self):
        if self._demo_opts is not None:
            return dict(self._demo_opts)
        return {"string": bool(self.store.option("hunt_string", False))}

    def _cards(self):
        out = []
        for g in mg.GAMES:
            key = mg.best_key(g["id"], self._options())
            out.append({**g, "best": self.store.best(key), "key": key, "current": g["id"] == self._game})
        return out

    def _pedal(self):
        jobs = [{"sw": sw, "job": job, "label": self._words(job)[0], "detail": self._words(job)[1]}
                for sw, job in sorted(mg.SWITCHES.items())]
        return {"bank": qr.fcb_router.practice_mod.SHORTS_BANK, "jobs": jobs}

    def _words(self, job):
        label, detail = mg.JOB_WORDS.get(job, (job.upper(), ""))
        if job == "game-go":
            if self._phase == "end":
                label, detail = "AGAIN", "the same game again"
            elif self._phase in ("count", "round"):
                label, detail = "—", "playing"
        if job == "game-stop" and self._phase not in ("count", "round"):
            label, detail = "—", "no round running"
        return label, detail

    def _refresh(self):
        now = self._now()
        rd = self._round.view(now) if self._round is not None and self._phase in ("round", "count") else None
        if self._round is not None and self._phase == "count":
            rd = {**rd, "target": None}
        self._state = {"shown": self._shown, "phase": self._phase, "game": self._game, "info": mg.BY_ID[self._game],
                       "games": self._cards(), "count": self._count, "round": rd, "end": self._end,
                       "best": self.store.best(mg.best_key(self._game, self._options())),
                       "listening": bool(self._ear is not None), "error": self._error, "pedal": self._pedal(),
                       "options": self._options(), "pinned": self._pinned, "stamp": time.time()}
        self.stateChanged.emit()
        if self._on_pedal is not None:
            self._on_pedal(dict(mg.SWITCHES) if self._shown else None,
                           {job: self._words(job) for job in mg.SWITCHES.values()})

    # ---------------------------------------------------------------- slots
    @Slot(bool)
    def setShown(self, on):
        on = bool(on)
        if on == self._shown or self._pinned:  # a demo state stays as built
            return
        self._shown = on
        if not on and self._phase in ("count", "round"):
            self._abandon()
        if not on and self._phase in ("end",):
            self._phase = "card"
        self._refresh()

    @Slot(str)
    def pick(self, game):
        if game not in mg.IDS or self._phase in ("count", "round") or self._pinned:
            return
        self._game = game
        self.store.set_option("game", game)
        self._phase = "card"
        self._end = None
        self._refresh()

    @Slot()
    def next(self):
        self._step(1)

    @Slot()
    def prev(self):
        self._step(-1)

    def _step(self, d):
        if self._phase in ("count", "round") or self._pinned:
            return
        i = (mg.IDS.index(self._game) + d) % len(mg.IDS)
        self._game = mg.IDS[i]
        self.store.set_option("game", self._game)
        if self._phase == "end":
            self._phase = "card"
            self._end = None
        self._refresh()

    @Slot(str, "QVariant")
    def setOption(self, key, value):
        if key == "string":
            self.store.set_option("hunt_string", bool(value))
        self._refresh()

    @Slot()
    def go(self):
        """START (a card, or the picker's highlighted game), AGAIN (the end card). Ignored mid-round."""
        if self._phase in ("count", "round") or self._pinned:
            return
        self._end = None
        self._error = ""
        opts = self._options() if self._game == "hunt" else {}
        tuning = self._tuning() or mg.STANDARD7
        self._round = mg.make_round(self._game, rng=self._rng, options=opts, tuning=tuning, sync=self.store.sync())
        try:
            self._ear = self._ear_factory(self._noteIn.emit, PITCH[self._game])
            self._ear.start()
        except Exception as e:  # noqa: BLE001 - on screen: no guitar, no round
            self._ear = None
            self._error = f"Can't hear the guitar: {e}"
            self._phase = "card"
            self._refresh()
            return
        if self._game == "pocket":
            self._start_pocket()
        else:
            self._phase, self._count = "count", mg.COUNTDOWN_S
            self._counter.start()
            self._cue("game-count")
        self._refresh()

    def _start_pocket(self):
        r = self._round
        try:
            fd, path = tempfile.mkstemp(prefix="guitarmood-click-", suffix=".wav")
            os.close(fd)
            self._wav = Path(path)
            mg.write_wav(self._wav, mg.click_track(r.beats))
            self._met = self._met_factory(self._wav, r.track_s())
            self._met.start()
        except Exception as e:  # noqa: BLE001
            self._error = f"The click didn't start: {e}"
            self._stop_listening()
            self._phase = "card"
            return
        self._lat = live_bridge.default_latency(1.0, self._round_trip())
        r.clock = lambda: (self._now(), self._met.position() if self._met is not None else None)
        r.begin(self._now())
        self._phase = "round"
        self._arm()

    def _count_tick(self):
        self._count -= 1
        if self._count > 0:
            self._refresh()
            return
        self._counter.stop()
        self._round.begin(self._now())
        self._phase = "round"
        self._cue("game-go")
        self._arm()
        self._refresh()

    @Slot()
    def stop(self):
        """STOP: the round ends now and is scored as it stands."""
        if self._phase == "count":
            self._abandon()
            self._phase = "card"
            self._refresh()
        elif self._phase == "round":
            self._emit(self._round.finish(self._now()))
            self._finish()

    @Slot(result=bool)
    def back(self):
        """Esc: a round stops (its end card), a card goes back to the picker; False on the picker (leave)."""
        if self._phase in ("count", "round"):
            self.stop()
            return True
        if self._phase in ("card", "end"):
            self._phase, self._end = "pick", None
            self._refresh()
            return True
        return False

    @Slot(str)
    def press(self, job):
        """A switch (the router's table, minigames.SWITCHES) or a key."""
        if self._pinned:  # a demo state (the audit replays a bank-9 press): it stays as built
            return
        if job == "game-go":
            self.go()
        elif job == "game-next":
            self.next()
        elif job == "game-prev":
            self.prev()
        elif job == "game-stop":
            self.stop()
        elif job == "game-quit":
            if self._phase in ("count", "round"):
                self.stop()
            self.quit.emit()

    # ---------------------------------------------------------------- the round
    def _note(self, ev):
        r = self._round
        if r is None or self._phase != "round" or r.over:
            return
        ev = dict(ev)
        if self._game == "pocket":
            pos = self._met.position(ev["arrival"]) if self._met is not None else None
            if pos is None:
                return
            ev["t"] = pos + self._lat - live_bridge.ONSET_BIAS  # coach's onset sits after the attack (D65)
        out = r.onset(ev, self._now())
        self._emit(out)
        if r.over:
            self._finish()
        elif out:
            self._arm()
            self._refresh()

    def _tick(self):
        r = self._round
        if r is None or self._phase != "round":
            return
        out = r.tick(self._now())
        self._emit(out)
        if r.over:
            self._finish()
            return
        self._arm()
        if out:
            self._refresh()

    def _arm(self):
        r = self._round
        due = r.next_deadline() if r is not None else None
        if due is None:
            self._deadline.stop()
            return
        self._deadline.start(max(1, int(1000 * (due - self._now()) + 1)))

    def _emit(self, events):
        for e in events:
            if e.get("kind") != "over":
                self.verdict.emit(e)

    def _finish(self):
        r = self._round
        self._deadline.stop()
        self._stop_listening()
        res = r.result()
        key = mg.best_key(r.kind, r.options)
        new, before = self.store.record(key, res, round(time.time()))
        if r.kind == "pocket" and (s := r.sync_sample()) is not None:
            self.store.add_sync(s)
        latencies = sorted(r.latencies)
        self._end = {**res, "best": max(before, res["score"]), "before": before, "newBest": new,
                     "latency_ms": round(1000 * latencies[len(latencies) // 2]) if latencies else None,
                     "lines": end_lines(res)}
        self._phase = "end"
        self._cue("new-best" if new else "game-over")
        self._refresh()

    def _abandon(self):
        """Leaving mid-round: nothing is kept."""
        self._counter.stop()
        self._deadline.stop()
        self._stop_listening()
        self._round = None
        self._phase = "card"

    def _stop_listening(self):
        ear, self._ear = self._ear, None
        met, self._met = self._met, None
        if ear is not None:
            ear.stop()
        if met is not None:
            met.stop()
        if self._wav is not None:
            self._wav.unlink(missing_ok=True)
            self._wav = None

    def _cue(self, name):
        if self._cues is not None and not self._pinned and cues_on():
            try:
                self._cues(name)
            except Exception:  # noqa: BLE001 - a cue is a nicety
                pass

    def shutdown(self):
        self._counter.stop()
        self._deadline.stop()
        self._stop_listening()

    # ---------------------------------------------------------------- demo states (tests, the layout audit)
    def demo(self, spec):
        """A pinned state built by the real rules on scripted notes (no ear, no click, nothing runs):
        "pick", "card:GAME", "count:GAME", "round:GAME", "end:GAME" (GAME: hunt, hunt-string, pocket, shapes)."""
        phase, _, game = spec.partition(":")
        string = game == "hunt-string"
        game = "hunt" if string else (game or self._game)
        self._rng = random.Random(111)
        self._pinned = True
        self._game = game if game in mg.IDS else mg.IDS[0]
        self._demo_opts = {"string": string}
        self._shown = True
        if phase in ("pick", "card"):
            self._phase = phase
            self._refresh()
            return
        t0 = 1000.0
        clock = {"now": t0}
        self._now = lambda: clock["now"]
        r = mg.make_round(self._game, rng=self._rng, options=self._options() if self._game == "hunt" else {},
                          tuning=self._tuning() or mg.STANDARD7, sync=0.012)
        self._round = r
        if phase == "count":
            self._phase, self._count = "count", 2
            self._refresh()
            return
        if self._game == "pocket":
            r.clock = lambda: (clock["now"], clock["now"] - t0)
        r.begin(t0)
        script = demo_script(r, clock, t0, end=phase == "end")
        for ev in script:
            clock["now"] = ev["at"]
            if hasattr(r, "advance") and r.clock is not None:
                r.advance(ev["at"] - t0 - mg.POCKET_CLOSE_S, ev["at"])
            r.tick(ev["at"])
            r.onset(ev, ev["at"])
        if phase == "end":
            clock["now"] = r.ends if r.kind != "pocket" else clock["now"] + 200
            r.tick(clock["now"])
            if r.kind == "pocket":
                r.advance(1e9, clock["now"])
            r.finish(clock["now"])
            res = r.result()
            before = self.store.best(mg.best_key(r.kind, r.options))
            self._end = {**res, "best": max(before, res["score"]), "before": before, "newBest": res["score"] > before,
                         "latency_ms": 124, "lines": end_lines(res)}
            self._phase = "end"
        else:
            self._phase = "round"
        self._refresh()


def demo_script(r, clock, t0, end=False):
    """Scripted notes for a demo state: a player who gets most right, with a wrong note and a miss."""
    rng = random.Random(7)
    out = []
    lat = 0.124
    if r.kind == "pocket":
        last = r.beats[-1]["t"] if end else r.beats[min(len(r.beats) - 1, 30)]["t"] + 0.2
        for k, b in enumerate(r.beats):
            if b["t"] > last:
                break
            if k % 11 == 7:
                continue  # a missed beat
            dt = rng.gauss(0.012, 0.018)
            at = t0 + b["t"] + dt + lat
            out.append({"t": b["t"] + dt + r.sync, "pluck_at": at - lat, "midi": None, "at": at})
        if not end:
            clock["now"] = t0 + last
        return out
    t = t0 + 0.8
    stop = r.ends - 0.5 if end else t0 + 21.3
    k = 0
    while t < stop:
        k += 1
        if r.kind == "hunt":
            pc = r.target["pc"] if k % 9 else (r.target["pc"] + 2) % 12
            midi = 48 + pc + (12 if r.target.get("string") else 0)
            if r.target.get("string"):
                s = r.target["string"]
                midi = s["midi"] + ((pc - s["midi"]) % 12)
        else:
            s = r.shape
            want = s["classes"][r.got] if r.got < len(s["classes"]) else s["classes"][0]
            pc = want if k % 13 else (want + 1) % 12
            midi = 48 + pc  # C3 and up
        out.append({"midi": midi + rng.uniform(-0.2, 0.2), "pluck_at": t, "at": t + lat})
        r.onset(out[-1], t + lat)
        r.tick(t + lat)
        t += rng.uniform(0.9, 1.9) if r.kind == "hunt" else rng.uniform(0.35, 0.7)
    clock["now"] = stop
    return []


def end_lines(res):
    """The end card's facts, in words (each one line)."""
    g = res["game"]
    out = []
    if g == "hunt":
        out.append(f"{res['hits']} found · {res['misses']} timed out · {res['wrong']} wrong")
        if res.get("reaction_ms"):
            out.append(f"found in {res['reaction_ms'] / 1000:.1f} s (median)")
    elif g == "pocket":
        out.append(f"{res['hits']} of {res['beats']} beats · {res['tight']} tight · {res['misses']} missed")
        if res.get("median_ms") is not None:
            ms = res["median_ms"]
            lean = "on the beat" if abs(ms) < 5 else f"{abs(ms):.0f} ms {'late' if ms > 0 else 'early'}"
            out.append(f"you sit {lean} · spread {res['spread_ms'] or 0:.0f} ms")
        if res.get("top_bpm"):
            out.append(f"held it up to {res['top_bpm']} BPM")
    else:
        out.append(f"{res['chords']} chords · {res['wrong']} wrong notes")
    out.append(f"best combo {res['best_combo']}")
    return out
