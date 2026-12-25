"""The silence watch (experiments D64): the rig gone quiet while the guitar plays.

D62's log sees a cut only when the Scarlett leaves USB. A cut with the interface still up (a plugin,
a preset load, a mute nobody meant) needed ears on the sound, and an always-on capture had to be
measured first: a capture at its own quantum is what distorted every sound on 2026-11-29. D64 did:
these two taps on the running rig, 120 s against 120 s without, 0 xruns, the quantum held at 512, the
taps' CPU 0.5 %, and a 2 s cut made on purpose found to within 30 ms, with no false one.

While the rig runs, two `pw-record` nodes (autoconnect off, latency TAP_LATENCY: never below the rig's
quantum, so they can't pull the graph to a smaller one):
  - the guitar: linked from whatever feeds Qtractor's Guitar insert (the Scarlett's input);
  - the sound: linked from Qtractor:Rig/out_1+2 (the guitar's sound; Master carries the backing).
Each keeps its 50 ms RMS level. A stretch of at least CUT_S where the guitar is above IN_DB and the sound
below OUT_DB (or no sound blocks come at all) is a silence, unless the owner made it: `excused()` says
so (the tuner's mute, the volume pedal down). GUITARMOOD_SILENCE=0 turns the watch off.
"""

import os
import subprocess
import threading
import time

import numpy as np

SR, BLOCK = 48000, 2400                 # 50 ms blocks
IN_DB, OUT_DB, CUT_S = -40.0, -70.0, 0.5  # playing (the gates sit at -60), silent, for this long
STALE_S = 0.25                          # a tap with no block this long is silent
TAP_LATENCY = "1024/48000"
from .board import qr  # noqa: E402 - the rig repo's modules (rig_host: Qtractor's ports or rigd's)

GUITAR_IN = qr.rig_host.GUITAR_IN
RIG_OUT = qr.rig_host.RIG_OUT
RELINK_S = 3.0                          # Qtractor re-patches and devices come back: link again this often
PREFIX = "guitarmood-silence"
LONGEST_S = 60.0                        # a silence still going after this long is logged without waiting
RECENT_S = 10.0                         # the doctor's "is the guitar playing" window


def enabled():
    return os.environ.get("GUITARMOOD_SILENCE", "1") != "0"


def _sh(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def links(text=None):
    """[(out port, in port)] from `pw-link -l`."""
    pairs, cur = [], None
    for line in (text if text is not None else _sh("pw-link", "-l")).splitlines():
        if not line.startswith(" "):
            cur = line.strip()
        elif "|->" in line and cur:
            pairs.append((cur, line.split("|->", 1)[1].strip()))
    return pairs


def find_silences(levels_in, levels_out, t0, t1, cut_s=CUT_S, step=BLOCK / SR):
    """Stretches in [t0, t1] where the guitar plays (>= IN_DB) and the sound is gone (< OUT_DB, or no
    block within STALE_S) for at least cut_s. levels_*: [(t, dBFS)] sorted. -> [(start, end)]."""
    out_t = np.array([t for t, _ in levels_out]) if levels_out else np.zeros(0)
    out_d = np.array([d for _, d in levels_out]) if levels_out else np.zeros(0)
    found, start = [], None
    t = t0
    for ti, d_in in levels_in:
        if ti < t0 or ti > t1:
            continue
        t = ti
        if len(out_t):
            k = np.searchsorted(out_t, ti)
            near = [j for j in (k - 1, k) if 0 <= j < len(out_t) and abs(out_t[j] - ti) <= STALE_S]
            d_out = max(out_d[j] for j in near) if near else -200.0
        else:
            d_out = -200.0
        bad = d_in >= IN_DB and d_out < OUT_DB
        if bad and start is None:
            start = ti
        elif not bad and start is not None:
            if ti - start >= cut_s:
                found.append((start, ti))
            start = None
    if start is not None and t + step - start >= cut_s:
        found.append((start, t + step))
    return found


def dead_now(levels_in, levels_out, now, excused_at=(), cut_s=CUT_S, step=BLOCK / SR):
    """Is the rig silent while the guitar plays, as of `now`? The newest cut_s worth of blocks the guitar
    played in the last RECENT_S (the owner's own silences left out) all had no sound beside them. The two
    are compared at the same moments: a guitar that has stopped, and a gate closed after it, is no fault
    (experiments D114)."""
    settled = now - STALE_S - step
    played = [t for t, d in levels_in if now - RECENT_S <= t <= settled and d >= IN_DB
              and not any(abs(t - e) <= 0.6 for e in excused_at)][-round(cut_s / step):]
    if len(played) < round(cut_s / step):
        return False
    return not any(d >= OUT_DB and any(abs(t - p) <= STALE_S for p in played) for t, d in levels_out)


class Tap(threading.Thread):
    """One pw-record node; keeps (monotonic t, dBFS) per 50 ms block."""

    def __init__(self, name, channels, clock=time.monotonic):
        super().__init__(daemon=True, name=name)
        self.node, self.ch, self._clock = name, channels, clock
        self.proc = subprocess.Popen(
            ["pw-record", "-P", f"{{ node.name = {name} node.autoconnect = false }}", "--latency", TAP_LATENCY,
             "--rate", str(SR), "--channels", str(channels), "--format", "f32", "--raw", "-"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
        self.levels, self.lock = [], threading.Lock()
        self.recent = []  # (t, dBFS) of the last RECENT_S, for the doctor's meters (take() never touches it)

    def run(self):
        n = BLOCK * self.ch * 4
        while True:
            raw = self.proc.stdout.read(n)
            if not raw:
                return
            x = np.frombuffer(raw[: len(raw) // 4 * 4], dtype="<f4").astype(np.float64)
            rms = float(np.sqrt(np.mean(x ** 2))) if len(x) else 0.0
            t, db = self._clock(), 20 * np.log10(rms + 1e-9)
            with self.lock:
                self.levels.append((t, db))
                self.recent.append((t, db))
                if self.recent[0][0] < t - RECENT_S - 1:
                    self.recent = [x for x in self.recent if x[0] >= t - RECENT_S]

    def level(self, now=None):
        """(the newest block's dBFS, the loudest of the last RECENT_S) or (None, None) if the tap is stale."""
        now = self._clock() if now is None else now
        with self.lock:
            rec = [d for t, d in self.recent if t >= now - RECENT_S]
            last = self.recent[-1] if self.recent else None
        if not rec or last is None or now - last[0] > 1.0:
            return None, None
        return float(last[1]), float(max(rec))

    def window(self):
        """The last RECENT_S of blocks, [(t, dBFS)]."""
        with self.lock:
            return list(self.recent)

    def take(self, before):
        """The levels older than `before`, removed; the rest stay."""
        with self.lock:
            k = next((i for i, (t, _) in enumerate(self.levels) if t >= before), len(self.levels))
            out, self.levels = self.levels[:k], self.levels[k:]
        return out

    def stop(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(3)
            except subprocess.TimeoutExpired:
                self.proc.kill()


class Watch(threading.Thread):
    """The two taps and the check, every half second over what's settled. on_silence(ev) gets each
    silence as a drop-log event; excused() is asked at the start and the end of each."""

    def __init__(self, on_silence, excused=lambda: False, clock=time.monotonic, wall=time.time):
        super().__init__(daemon=True, name="silence-watch")
        self.on_silence, self.excused, self._clock, self._wall = on_silence, excused, clock, wall
        self._stop = threading.Event()
        self.tin = self.tout = None
        self.carry_in, self.carry_out = [], []
        self.excused_at = []  # monotonic times excused() was true

    def _ports(self, tap):
        return sorted(p for p in _sh("pw-link", "-i").split() if p.startswith(tap.node + ":"))

    def _link(self):
        pairs = links()
        have = set(pairs)
        guitar = [a for a, b in pairs if b == GUITAR_IN and not a.startswith(PREFIX)]
        for tap, srcs in ((self.tin, guitar[:1]), (self.tout, list(RIG_OUT))):
            for src, dst in zip(srcs, self._ports(tap)):
                if (src, dst) not in have:
                    _sh("pw-link", src, dst)

    def run(self):
        try:
            self.tin, self.tout = Tap(f"{PREFIX}-in", 1, self._clock), Tap(f"{PREFIX}-out", 2, self._clock)
            self.tin.start()
            self.tout.start()
        except OSError:  # no pw-record: no watch
            return
        linked = 0.0
        while not self._stop.wait(0.5):
            now = self._clock()
            if now - linked >= RELINK_S:
                self._link()
                linked = now
            if self.excused():
                self.excused_at = [t for t in self.excused_at if now - t < 10] + [now]
            self.check(now)

    def check(self, now):
        """Look at what's at least STALE_S old; a stretch still running carries to the next look."""
        upto = now - STALE_S - 0.05
        lin = self.carry_in + self.tin.take(upto)
        lout = self.carry_out + self.tout.take(upto + STALE_S)
        if not lin:
            return
        found = find_silences(lin, lout, lin[0][0], upto, cut_s=0.0)
        ongoing = bool(found) and found[-1][1] >= lin[-1][0]
        if ongoing and found[-1][1] - found[-1][0] >= LONGEST_S:  # a dead rig: say so now, not when it's back
            ongoing = False
        done = [f for f in (found[:-1] if ongoing else found) if f[1] - f[0] >= CUT_S]
        for s, e in done:
            if any(s - 0.6 <= t <= e + 0.6 for t in self.excused_at) or self.excused():
                continue
            gone = e - s
            self.on_silence({"kind": "silence", "key": "silence", "t": self._wall() - (now - s),
                             "title": f"The rig went silent for {gone:.1f} s while you played",
                             "length_s": round(gone, 2)})
        if ongoing:  # keep the open stretch (and the sound around it) for the next look
            s = found[-1][0]
            self.carry_in = [x for x in lin if x[0] >= s]
            self.carry_out = [x for x in lout if x[0] >= s - STALE_S]
        else:
            self.carry_in, self.carry_out = [], [x for x in lout if x[0] >= upto - STALE_S]

    def levels(self):
        """The doctor's meters: {"in_db", "in_peak", "out_db"} (None where a tap has nothing fresh),
        and "silent": the rig is dead under a playing guitar right now (dead_now)."""
        i_now, i_peak = self.tin.level() if self.tin else (None, None)
        o_now, _ = self.tout.level() if self.tout else (None, None)
        return {"in_db": i_now, "in_peak": i_peak, "out_db": o_now,
                "silent": bool(self.tin and self.tout) and dead_now(
                    self.tin.window(), self.tout.window(), self._clock(), list(self.excused_at))}

    def stop(self):
        self._stop.set()
        for t in (self.tin, self.tout):
            if t is not None:
                t.stop()
