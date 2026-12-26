"""The metronome (experiments D116) as the `metronome` context property: a click on the record's own beats, at
whatever speed it plays, in LEARN and GIG.

The click is struck by `rigd metronome` (rig-host/src/metronome.rs), a small audio client beside the record, never
mixed into it: the record is time-stretched, and a stretched click smears (D116). This thread reads where the record
is 40 times a second (live_judge.SongClock: the median of the polls, so the player's few ms of jitter average out)
and asks for each beat AHEAD_S before it's due, at its exact time.

  on, sound, level     kept in practice-state.json as "click" (on / count-in / off, Practice's own), "click_sound"
                       and "click_level", so LEARN's CLICK, the phone and `practice.py` see the same switch
  playing              a record plays and is being clicked

Nothing runs while it's off or no record plays: the thread sleeps on an event, and the audio client is stopped.
"""

import bisect
import os
import subprocess
import tempfile
import threading
import time
import wave
from pathlib import Path

from PySide6.QtCore import Property, QObject, Signal, Slot

POLL_S = 0.025
IDLE_S = 0.25        # no record: looked for this often, while the metronome is on
AHEAD_S = 0.15       # a beat is asked for this long before it's due
SETTLE_POLLS = 3     # polls of a fresh stretch (a start, a loop's wrap, a new speed) before it's trusted
HELD_POLLS = 4       # the same position this many polls running: the record is paused
WRAP_S = 0.45        # mpv says it's back at a loop's start up to this long before the loop's end is heard
# how far mpv's time-pos runs behind what's heard, by speed (ms, experiments/d116/sync.csv: +-0.3 between runs)
POSITION_LAG_MS = ((0.5, 50.0), (0.6, 36.0), (0.7, 34.5), (0.85, 32.0), (0.95, 30.0), (1.0, 15.4), (1.1, 3.2), (1.2, 4.5))
SR = 48000


def position_lag(speed):
    """Seconds (heard time) mpv's position is behind the sound at this speed."""
    t = POSITION_LAG_MS
    if speed <= t[0][0]:
        return t[0][1] / 1000
    for (s0, l0), (s1, l1) in zip(t, t[1:]):
        if speed <= s1:
            return (l0 + (l1 - l0) * (speed - s0) / (s1 - s0)) / 1000
    return t[-1][1] / 1000


def beats_of(pm, mode="on"):
    """(beats, beat 1s, the loop (a, b) or None, wanted) for what `pm` plays (practice.Practice or GIG's run), on
    the played file's own clock. The count-in's beats come first; mode "count-in" stops there."""
    import practice
    import practice_coach as pc
    now = pm.now
    s = now["section"]
    grid = pc.cached_grid(s, pm.grids_dir) or {}
    beats = list(grid.get("beats") or [])
    if not beats or not grid.get("steady", True):
        return [], set(), None
    downs = {round(b, 3) for b in grid.get("downbeats") or []}
    a, first, b = float(now["a"]), float(now["first"]), float(now["b"])
    if grid.get("gig"):  # GIG counts in by itself, before the record starts
        out = [x for x in beats if a <= x <= b] if mode == "on" else []
        return out, downs, None
    counts, anchor = practice.count_in(grid, a, first)
    if len(counts) == practice.COUNT_IN:
        downs.add(round(counts[0], 3))
    out = list(counts)
    if mode == "on":
        start = (anchor if anchor is not None else first) - 0.05
        out += [x for x in beats if start <= x < b - 0.02]
    return out, downs, (a, b)


def lag_of(pm):
    """How late the played file runs against the beats' clock (a Backing's encoder delay, D60)."""
    lag = getattr(pm, "click_lag", None)
    return float(lag() if callable(lag) else lag or 0.0)


class Player:
    """`rigd metronome` as a child: struck through its stdin, gone when that closes."""

    def __init__(self, outs=None, binary=None):
        import qtractor_rig as qr
        outs = outs or [":".join(p) for p in ((qr.OUTPUT, "playback_FL"), (qr.OUTPUT, "playback_FR"))]
        self.dir = tempfile.TemporaryDirectory(prefix="guitarmood-metronome-")
        self.p = subprocess.Popen([str(binary or qr.RIGD_BIN), "metronome", *outs], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, text=True, env={**os.environ, "PIPEWIRE_QUANTUM": f"{qr.QUANTUM}/{SR}"})
        if self.p.stdout.readline().strip() != "ready":
            self.close()
            raise RuntimeError("the metronome didn't start")

    def _say(self, line):
        self.p.stdin.write(line + "\n")
        self.p.stdin.flush()

    def sound(self, name):
        import metronome
        paths = []
        for accent in (False, True):
            path = Path(self.dir.name) / f"{name}-{int(accent)}.wav"
            y = (metronome.hit(name, accent, SR) * 32767).astype("<i2")
            with wave.open(str(path), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(SR)
                w.writeframes(y.tobytes())
            paths.append(str(path))
        self._say("sound\t" + "\t".join(paths))

    def hit(self, t, accent, gain):
        self._say(f"hit\t{t:.6f}\t{int(accent)}\t{gain:.4f}")

    def clear(self):
        self._say("clear")

    def close(self):
        try:
            self.p.stdin.close()
            self.p.wait(2)
        except (OSError, subprocess.TimeoutExpired):
            self.p.kill()
            self.p.wait(2)
        self.dir.cleanup()


class Follower:
    """Which beats to strike and when, from polls of the player: no threads, no audio, so it's tested on numbers."""

    def __init__(self, speed=1.0):
        import live_judge as lj
        self.clock = lj.SongClock(speed)
        self.asked = {}      # beat -> the monotonic time it was asked for: never struck twice in one lap
        self.polls = 0
        self.behind = 0.0    # a hit is struck this long before its time here (position_lag)

    def moved(self, speed=None, at=0.0):
        """A new speed, or another song or loop: start over."""
        if speed is not None:
            self.clock.set_speed(speed, at)
        self._forget(at)

    def set_off(self, at):
        """The position moves again after it stood at a loop's start: only polls from here on count. What was asked for stands."""
        self.clock.set_speed(self.clock.speed, at)
        self.polls = 0

    def _forget(self, at):
        """The hits not struck yet are asked for again (the caller clears them); the ones just struck are not."""
        self.asked = {b: t for b, t in self.asked.items() if at - 0.2 < t - self.behind <= at + (0 if self.behind else 0.005)}
        self.polls = 0

    def poll(self, at, pos, beats, loop=None, ahead=AHEAD_S):
        """-> (jumped, [(monotonic time, the beat)]) to strike now. beats: sorted, on the played file's clock."""
        speed = self.clock.speed
        was = self.clock.position(at) if self.clock.stretches else None
        jumped = self.clock.poll(at, pos)
        if jumped and loop is not None and was is not None and pos < was and loop[1] - was < WRAP_S * speed:
            # round the loop: its last beats are still to be heard, on the line it was on (nothing to clear)
            self.polls = 0
            hits = self._ask(at, was, speed, self._between(beats, was - 0.005, loop[1] - 1e-6))
            return False, hits + self._next_round(at, was, speed, beats, loop, loop[1] + ahead * speed)
        if jumped:
            self._forget(at)
        if pos is None or not beats:
            return jumped, []
        self.polls += 1
        here = self.clock.position(at)
        if here is None:
            return jumped, []
        # a fresh stretch: only what can't wait for a better estimate
        reach = (ahead if self.polls >= SETTLE_POLLS else 1.5 * POLL_S + self.behind) * speed
        near = self._between(beats, here - 0.005, here + reach)
        if loop is None:
            return jumped, self._ask(at, here, speed, near)
        hits = self._ask(at, here, speed, [b for b in near if b < loop[1]])
        return jumped, hits + (self._next_round(at, here, speed, beats, loop, here + reach) if here < loop[1] else [])

    def _next_round(self, at, here, speed, beats, loop, to):
        """The next round's beats up to `to`, asked for before the player is back at the start: it says nothing useful until that's heard."""
        lap = loop[1] - loop[0]
        return self._ask(at, here - lap, speed, self._between(beats, loop[0] - 1e-6, to - lap))

    def _ask(self, at, here, speed, beats):
        out = []
        for b in beats:
            t = at + (b - here) / speed
            if t - self.asked.get(b, -1e9) > 0.2:
                self.asked[b] = t
                out.append((t, b))
        return out

    @staticmethod
    def _between(beats, lo, hi):
        return beats[bisect.bisect_left(beats, lo):bisect.bisect_right(beats, hi)]


class Metronome(QObject):
    changed = Signal()

    def __init__(self, practice=None, act=None, state=None, player=None, no_rig=False, parent=None):
        """practice: () -> what plays (the live judge's practice()); act(action, arg): Practice's actions, which keep
        the choices; state(): practice-state.json's dict; player: () -> a Player-like."""
        super().__init__(parent)
        self.practice = practice or (lambda: None)
        self.act = act or (lambda action, arg: None)
        self.state = state or (lambda: {})
        self.player = player or Player
        self.no_rig = bool(no_rig)
        self._mode, self._sound, self._level = self._read()
        self._playing = False
        self._chosen = -1e9
        self._error = ""
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread = None

    # ---------------------------------------------------------------- the choices
    def _read(self):
        import metronome
        st = self.state() or {}
        mode = st.get("click", "off")
        sound = st.get("click_sound")
        try:
            level = int(st.get("click_level", metronome.LEVEL_START))
        except (TypeError, ValueError):
            level = metronome.LEVEL_START
        return (mode if mode in ("off", "count-in", "on") else "off", sound if sound in metronome.SOUNDS else metronome.DEFAULT,
                max(1, min(max(metronome.LEVELS), level)))

    @Property(bool, notify=changed)
    def on(self):
        return self._mode == "on"

    @Property(str, notify=changed)
    def sound(self):
        return self._sound

    @Property(int, notify=changed)
    def level(self):
        return self._level

    @Property("QVariantList", constant=True)
    def sounds(self):
        import metronome
        return [{"key": s, "word": metronome.WORDS[s]} for s in metronome.SOUNDS]

    @Property(int, constant=True)
    def levels(self):
        import metronome
        return max(metronome.LEVELS)

    @Property(bool, notify=changed)
    def playing(self):
        return self._playing

    @Property(str, notify=changed)
    def error(self):
        return self._error

    def _choose(self, action, arg, **now):
        for k, v in now.items():
            setattr(self, k, v)
        self.act(action, arg)
        self._chosen = time.monotonic()
        self._wake.set()
        self.changed.emit()

    @Slot()
    def toggle(self):
        self.setOn(not self.on)

    @Slot(bool)
    def setOn(self, on):
        mode = "on" if on else "off"
        self._choose("click", mode, _mode=mode)

    @Slot(str)
    def setSound(self, name):
        import metronome
        if name in metronome.SOUNDS:
            self._choose("click-sound", name, _sound=name)

    @Slot(int)
    def setLevel(self, n):
        n = max(1, min(self.levels, int(n)))
        self._choose("click-level", str(n), _level=n)

    @Slot()
    def refresh(self):
        """The choices as kept (LEARN's CLICK or the phone changed them)."""
        if time.monotonic() - self._chosen < 1.5:
            return  # just chosen here: Practice may not have written it yet
        got = self._read()
        if got != (self._mode, self._sound, self._level):
            self._mode, self._sound, self._level = got
            self._wake.set()
            self.changed.emit()

    # ---------------------------------------------------------------- the thread
    def start(self):
        if self._thread is None and not self.no_rig:
            self._thread = threading.Thread(target=self._loop, daemon=True, name="metronome")
            self._thread.start()

    def shutdown(self):
        self._stop.set()
        self._wake.set()
        t, self._thread = self._thread, None
        if t is not None:
            t.join(3)

    def _now_playing(self):
        pm = self.practice()
        pl = getattr(pm, "player", None) if pm is not None else None
        if pl is None or not getattr(pm, "now", None) or not pl.alive():
            return None, None
        return pm, pl

    def _set_playing(self, on, error=None):
        if on != self._playing or (error is not None and error != self._error):
            self._playing = on
            if error is not None:
                self._error = error
            self.changed.emit()

    def _loop(self):
        while not self._stop.is_set():
            if self._mode == "off":
                self._wake.wait()
                self._wake.clear()
                continue
            pm, pl = self._now_playing()
            if pm is None:
                self._stop.wait(IDLE_S)
                continue
            try:
                self._click(pm)
            except Exception as e:  # noqa: BLE001 - said on the switch; the record plays on
                self._set_playing(False, f"The metronome stopped: {e}")
                self._stop.wait(2.0)
            self._set_playing(False)

    def _click(self, pm):
        """One record's worth: until it stops, or the metronome is switched off."""
        import metronome
        out = self.player()
        try:
            sound = speed = key = None
            beats, downs, loop, lag = [], set(), None, 0.0
            f = Follower()
            held, still, resting = None, 0, None
            while not self._stop.is_set() and self._mode != "off":
                cur, pl = self._now_playing()
                if cur is None:
                    return
                if sound != self._sound:
                    sound = self._sound
                    out.sound(sound)
                t0 = time.monotonic()
                pos = pl.position()
                at = (t0 + time.monotonic()) / 2  # when mpv answered, not when it was asked
                now = cur.now
                k = (id(cur), now.get("key"), now["a"], now["b"], self._mode)
                sp = float(getattr(cur, "speed", 1.0) or 1.0)
                if k != key or sp != speed:
                    if k != key:
                        beats, downs, loop = beats_of(cur, self._mode)
                        lag = lag_of(cur)
                        self._set_playing(bool(beats), "" if beats or self._mode != "on" else "No steady beat here to click on")
                    if speed is not None:
                        out.clear()
                    f.moved(sp, at)
                    f.behind = position_lag(sp)
                    resting = at if k != key else resting
                    key, speed = k, sp
                    held, still = None, 0
                if resting is not None and at - resting < WRAP_S:  # mpv stands at a loop's start until it's heard: no pause
                    if pos is None or held is None or held == pos:
                        held = pos if held is None else held
                        self._stop.wait(POLL_S)
                        continue
                    f.set_off(at)
                resting = None
                if pos is not None and held == pos:
                    still += 1
                    if still == HELD_POLLS:  # paused (GIG's pause, wait mode): what was asked for is taken back
                        out.clear()
                        f.moved(sp, at)
                    self._stop.wait(POLL_S)
                    continue
                if loop is not None and None not in (held, pos) and pos < held and loop[1] - held < 2 * WRAP_S * sp:
                    resting = at
                held, still = pos, 0
                jumped, hits = f.poll(at, None if pos is None else pos - lag, beats, loop)
                if jumped:
                    out.clear()
                gain = 10 ** (metronome.LEVELS[self._level] / 20)
                for t, b in hits:
                    out.hit(t - f.behind, round(b, 3) in downs, gain)
                self._stop.wait(POLL_S)
        finally:
            out.close()
