# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy"]
# ///
"""The live judge: each tab note of a LEARN pass judged hit / early / late / wrong / miss while the
pass plays, from the guitar's dry input, against the NOTES tab (experiments D108).

Three parts, so the heavy one runs where it can't hurt the rig or the board:

  - Detector (DSP, pure numpy): onsets and a pitch per onset from the DI, fed block by block. It
    runs in its own process (`serve`, idle class and nice 19 like every background job, D66): the
    rig's audio threads are realtime and always run first, and GuitarMood's UI thread never waits
    on it. The onset method is coach.py's (D59) made causal: the same mel spectral flux on the same
    window and hop (in seconds), the same peak picking, the same 45 dB gate, the same 30 ms minimum
    gap (song time), so an onset lands where the after-pass scorer puts it. The pitch is YIN
    (guitar_match.yin, the tuner's) on 5-65 ms after the onset: coach's CQT reads 20-120 ms and needs
    ~300 ms of signal at the low B, too late for a live mark; YIN needs two periods (32 ms at B1).
  - Judge (pure Python): the tab's notes grouped by attack (a chord is one attack), matched to the
    onsets in song time, one-to-one and in order, within coach.TOL (60 ms song time). A causal
    matcher can't wait for the whole pass like coach's dynamic programme, so it takes the earliest
    attack whose window is still open (earliest deadline first: the most matches an ordered causal
    matcher can make, which is coach's first criterion). Each note's mark is pass_marks.mark's:
    miss, wrong (pitch class), early / late past 25 ms, else hit. An attack's notes all get its
    mark; any note of a chord's pitch classes is right (coach's leniency for a power chord's root or
    fifth, read here from the tab instead of the stem's chroma). An unread pitch (a palm mute, a
    dead note) is given the benefit: right. Onsets matched to nothing are `heard`, never judged
    (extras cost nothing, D65).
  - Clocks: the DI's sample index -> monotonic time (the earliest-arrival line of the capture's
    chunks, over the last 10 s, so jitter and drift drop out), and monotonic time -> the record's
    position (mpv's time-pos polls, a robust line per stretch between wraps, pauses and speed
    changes). song time of a DI sample = position at its arrival + latency, exactly coach.py's
    mapping (cue + di_t * speed + latency), so a pinned after-pass latency means the same here.

  uv run live_judge.py serve                       the worker (GuitarMood starts it)
  uv run live_judge.py onsets DI.wav [SPEED]       the onsets it hears in a WAV, as JSON lines
  uv run live_judge.py replay DI.wav SECTION.json SPEED LATENCY_MS
                                                   a recorded pass judged live, block by block
"""

import bisect
import collections
import json
import math
import struct
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

SR = 48000
BLOCK = 512           # samples a block (the rig's quantum): how the capture arrives
# ---- onsets: coach.py's (SR 22050, N_FFT 1024, HOP 128) in seconds, at 48 kHz
N_FFT = 2048          # 42.7 ms (coach: 46.4 ms)
HOP = 256             # 5.33 ms (coach: 5.80 ms)
N_MELS, FMAX = 128, 11025.0  # coach's mel bands up to its Nyquist
ENV_SHIFT = 4 * 128 / 22050  # coach's onset time is its later frame's centre + this (librosa's centring pad)
TOP_DB = 80.0
DELTA = 0.10          # coach.DELTA: a peak this far over its local mean (env / its 98th percentile)
PRE_AVG, POST_AVG = 0.10, 0.05   # s: coach's local mean window
POST_MAX = 2          # frames: coach's post_max
MIN_GAP = 0.030       # s of song time between two DI onsets (coach.DI_MIN_GAP)
GATE_DB = 45.0        # coach.GATE_DB: onsets this far under the loudest recent moment are noise
FLOOR_DBFS = -60.0    # and none at all under this (the tuner's gate): silence between passes
NORM_S = 20.0         # s of envelope the 98th percentile is taken over (coach: the whole pass)
LOUD_S = 30.0         # s the loudest moment is remembered for the gate
AFTER = 0.06          # s after an onset its level is read over (coach's gate)
# ---- pitch
PITCH_A, PITCH_Z = 0.010, 0.070  # s after the onset: YIN's window (2 periods of B1 fit; the pick's click skipped)
YIN_THRESHOLD = 0.25  # guitar_match's 0.15 left half the attacks unread this early in the note (D108)
PITCH_MIN = 0.035     # a window cut short by the next onset still needs this
# ---- matching (coach.py / pass_marks.py)
TOL = 0.060           # s of song time: coach.TOL
TIME_OK = 0.025       # s: pass_marks.TIME_OK_MS, coach.CLEAN's within_25ms
CHORD_GAP = 0.03      # s: notes.CHORD_GAP, one attack
WRONG_PITCH_HIT = 0.25  # coach.WRONG_PITCH_HIT
TIMING_WEIGHT = 0.30    # coach.TIMING_WEIGHT
VERDICTS = ("hit", "early", "late", "wrong", "miss")


# ---------------------------------------------------------------- DSP
def _hz_to_mel(f):
    f = np.asarray(f, float)
    lin = f / (200.0 / 3)
    log = 15.0 + np.log(np.maximum(f, 1e-10) / 1000.0) / (np.log(6.4) / 27.0)
    return np.where(f >= 1000.0, log, lin)


def _mel_to_hz(m):
    m = np.asarray(m, float)
    lin = m * (200.0 / 3)
    log = 1000.0 * np.exp((np.log(6.4) / 27.0) * (m - 15.0))
    return np.where(m >= 15.0, log, lin)


def mel_filters(sr=SR, n_fft=N_FFT, n_mels=N_MELS, fmax=FMAX):
    """librosa's default (Slaney) mel filterbank, so the flux is coach.py's."""
    freqs = np.linspace(0, sr / 2, 1 + n_fft // 2)
    mel_f = _mel_to_hz(np.linspace(_hz_to_mel(0.0), _hz_to_mel(fmax), n_mels + 2))
    fdiff = np.diff(mel_f)
    ramps = mel_f[:, None] - freqs[None, :]
    lower = -ramps[:-2] / fdiff[:-1, None]
    upper = ramps[2:] / fdiff[1:, None]
    w = np.maximum(0, np.minimum(lower, upper))
    w *= (2.0 / (mel_f[2:n_mels + 2] - mel_f[:n_mels]))[:, None]
    return w


F0_MIN, F0_MAX = 55.0, 1100.0  # guitar_match's range: A1 .. C#6


def yin_midi(x, sr=SR, threshold=None):
    """(midi float, or None) of one window by YIN's cumulative-mean-normalised difference: the math
    of guitar_match.yin (the tuner's), with this module's threshold, since a note's first 70 ms is
    less periodic than the sustained string the tuner reads."""
    threshold = YIN_THRESHOLD if threshold is None else threshold
    x = np.asarray(x, np.float64)
    width = len(x)
    W = width // 2
    tmax = min(int(sr / F0_MIN) + 2, W)
    tmin = int(sr / F0_MAX)
    if tmax - tmin < 4:
        return None
    size = 2 * width
    r = np.fft.irfft(np.fft.rfft(x, size) * np.conj(np.fft.rfft(x[:W], size)), size)[:tmax]
    sq = np.concatenate([[0.0], np.cumsum(x ** 2)])
    taus = np.arange(tmax)
    d = np.maximum(sq[W] + sq[taus + W] - sq[taus] - 2 * r, 0)
    d[0] = 0
    dn = np.ones_like(d)
    dn[1:] = d[1:] / np.maximum(np.cumsum(d[1:]) / np.arange(1, tmax), 1e-20)
    seg = dn[tmin:tmax - 1]
    below = np.flatnonzero(seg < threshold)
    if not len(below):
        return None
    t = below[0]
    while t + 1 < len(seg) and seg[t + 1] < seg[t]:  # down to the dip's floor
        t += 1
    tau = t + tmin
    y0, y1, y2 = dn[tau - 1], dn[tau], dn[tau + 1]
    den = y0 - 2 * y1 + y2
    tau = tau + (0.5 * (y0 - y2) / den if abs(den) > 1e-12 else 0.0)
    return 69 + 12 * math.log2(sr / tau / 440.0)


class Detector:
    """Onsets and their pitch from a stream of DI blocks. feed(start, x) -> [onset dicts] as soon as
    each is decided: {"i": the onset's sample index (coach's onset time), "midi": float or None,
    "db": its level over the next 60 ms (dBFS), "env": its strength over the local mean}."""

    def __init__(self, sr=SR, speed=1.0):
        self.sr = sr
        self.mel = mel_filters(sr)
        self.win = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(N_FFT) / N_FFT)  # periodic Hann (librosa's)
        fps = sr / HOP
        self.pre_avg, self.post_avg = int(PRE_AVG * fps), int(POST_AVG * fps) + 1
        self.after = int(AFTER * fps) + 1
        self.norm_n, self.loud_n = int(NORM_S * fps), int(LOUD_S * fps)
        self.set_speed(speed)
        self.reset(0)

    def set_speed(self, speed):
        self.speed = max(0.25, float(speed))
        self.wait = max(1, int(round(MIN_GAP / self.speed * self.sr / HOP)))
        self.pre_max = max(1, self.wait // 2)

    def reset(self, start):
        """Start again at sample `start` (a gap in the stream)."""
        self.base = int(start)  # sample index of buf[0]
        self.buf = np.zeros(N_FFT // 2, np.float32)  # the centring pad, as librosa's stft
        self.base -= N_FFT // 2
        self.k = 0               # next frame to compute; frame k is centred on sample start + k * HOP
        self.start = int(start)
        self.prev_db = None
        self.env = collections.deque()   # (frame, raw flux)
        self.rms = collections.deque()   # (frame, dB)
        self.hist = collections.deque(maxlen=self.norm_n)  # raw flux for the 98th percentile
        self.loud = collections.deque()  # (frame, dB) a running max (monotone)
        self.scale, self.scale_at = 0.0, -10 ** 9
        self.top = -200.0
        self.last_peak = -10 ** 9
        self.next_pick = 1       # next frame to peak-pick
        self.pending = []        # onsets waiting for their pitch window: (frame, i, env, db)
        self.decided = []        # sample indices of recent onsets (the pitch window's cut)

    @property
    def processed(self):
        """The last sample index fed."""
        return self.base + len(self.buf)

    def frame_time_index(self, k):
        """The sample index coach.py would call frame k's onset time."""
        return self.start + k * HOP + int(round(ENV_SHIFT * self.sr))

    def feed(self, start, x):
        x = np.asarray(x, np.float32)
        if start != self.processed:
            self.reset(start)
        self.buf = np.concatenate([self.buf, x])
        out = []
        self._frames()
        self._pick(out)
        self._pitch(out)
        # keep what later frames and pitch windows still need
        keep_from = min(self.start + self.k * HOP - N_FFT // 2,
                        min([p[1] for p in self.pending], default=10 ** 18) - int(0.02 * self.sr),
                        self.processed - int(0.25 * self.sr))
        cut = keep_from - self.base
        if cut > 0:
            self.buf = self.buf[cut:]
            self.base += cut
        return out

    def _frames(self):
        """Every frame whose window is in: its mel flux and level (vectorised per call)."""
        first = self.k
        last = (self.processed - N_FFT // 2 - self.start) // HOP  # frame centred so its window ends by `processed`
        if last < first:
            return
        ks = np.arange(first, last + 1)
        offs = self.start + ks * HOP - N_FFT // 2 - self.base
        idx = offs[:, None] + np.arange(N_FFT)[None, :]
        fr = self.buf[idx].astype(np.float64)
        rms_db = 10 * np.log10(np.mean(fr ** 2, axis=1) + 1e-18)
        spec = np.abs(np.fft.rfft(fr * self.win, axis=1)) ** 2
        S = 10 * np.log10(np.maximum(1e-10, spec @ self.mel.T))  # power_to_db (ref 1)
        self.top = max(self.top, float(S.max()))
        S = np.maximum(S, self.top - TOP_DB)
        prev = self.prev_db
        for j, k in enumerate(ks):
            if prev is not None:
                flux = float(np.mean(np.maximum(0.0, S[j] - prev)))
            else:
                flux = 0.0
            prev = S[j]
            self.env.append((int(k), flux))
            self.hist.append(flux)
            self.rms.append((int(k), float(rms_db[j])))
            while self.loud and self.loud[-1][1] <= rms_db[j]:
                self.loud.pop()
            self.loud.append((int(k), float(rms_db[j])))
            while self.loud and self.loud[0][0] < k - self.loud_n:
                self.loud.popleft()
        self.prev_db = prev
        self.k = last + 1
        horizon = self.k - self.pre_avg - self.post_avg - self.after - 8
        while self.env and self.env[0][0] < horizon:
            self.env.popleft()
        while self.rms and self.rms[0][0] < horizon:
            self.rms.popleft()

    def _norm(self):
        if self.k - self.scale_at >= 32 or self.scale <= 0:
            h = np.fromiter(self.hist, float) if self.hist else np.zeros(1)
            self.scale = float(np.percentile(h, 98)) if len(h) else 0.0
            self.scale_at = self.k
        return self.scale

    def _pick(self, out):
        """librosa.util.peak_pick on the normalised flux, as coach.notes_of calls it, for every frame
        whose look-ahead (post_avg, post_max, the gate's 60 ms) is in."""
        if not self.env:
            return
        k0 = self.env[0][0]
        vals = np.array([v for _, v in self.env])
        lvl = np.array([v for _, v in self.rms])
        r0 = self.rms[0][0]
        upto = self.k - 1 - max(self.post_avg, POST_MAX, self.after)
        scale = self._norm()
        if scale <= 0:
            self.next_pick = max(self.next_pick, upto + 1)
            return
        loud = self.loud[0][1] if self.loud else -200.0
        for n in range(max(self.next_pick, k0 + 1), upto + 1):
            j = n - k0
            v = vals[j]
            if v <= 0:
                continue
            if v < vals[max(0, j - self.pre_max): j + POST_MAX].max():
                continue
            if v / scale < vals[max(0, j - self.pre_avg): j + self.post_avg].mean() / scale + DELTA:
                continue
            if n - self.last_peak <= self.wait:
                continue
            self.last_peak = n  # librosa's wait counts every peak, gated or not
            a = n - r0
            after = float(lvl[a: a + self.after].max()) if a >= 0 else float(lvl[: self.after].max())
            if after <= loud - GATE_DB or after <= FLOOR_DBFS:
                continue
            i = self.frame_time_index(n)
            mean = vals[max(0, j - self.pre_avg): j + self.post_avg].mean()
            self.pending.append((n, i, round(float((v - mean) / scale), 3), round(after, 1)))
        self.next_pick = max(self.next_pick, upto + 1)

    def _pitch(self, out):
        """Each pending onset once its pitch window is in."""
        a, z = int(PITCH_A * self.sr), int(PITCH_Z * self.sr)
        still = []
        for k, (n, i, env, db) in enumerate(self.pending):
            nxt = self.pending[k + 1][1] if k + 1 < len(self.pending) else None
            end = i + z if nxt is None else min(i + z, max(i + int(PITCH_MIN * self.sr), nxt - int(0.005 * self.sr)))
            if end > self.processed:
                still.append((n, i, env, db))
                continue
            lo, hi = i + a - self.base, end - self.base
            m = yin_midi(self.buf[max(0, lo):hi]) if hi > lo else None
            out.append({"i": int(i), "midi": None if m is None else round(m, 2), "db": db, "env": env})
        self.pending = still


# ---------------------------------------------------------------- clocks
class SampleClock:
    """Sample index -> monotonic time: the earliest-arrival line of the capture's chunks over the
    last `span` s (a chunk can arrive late, never early), so it ignores pipe jitter and follows the
    audio clock's drift against the monotonic one."""

    def __init__(self, sr=SR, span=10.0):
        self.sr, self.span = sr, span
        self.pts = collections.deque()  # (arrival, offset = arrival - end_index / sr), offsets kept min-monotone

    def add(self, arrival, end_index):
        off = arrival - end_index / self.sr
        while self.pts and self.pts[-1][1] >= off:
            self.pts.pop()
        self.pts.append((arrival, off))
        while len(self.pts) > 1 and self.pts[0][0] < arrival - self.span:
            self.pts.popleft()

    def time_of(self, index):
        if not self.pts:
            return None
        return self.pts[0][1] + index / self.sr


class SongClock:
    """Monotonic time -> the record's position, from (monotonic, position) polls of the player. Within
    a stretch (no wrap, pause or speed change) position = a + speed * (t - began), began the median
    of the polls' own estimates (time-pos jitters by a few ms). A jump of more than JUMP s from the
    line starts a new stretch; a paused player holds its position."""

    JUMP = 0.08

    def __init__(self, speed=1.0, keep=400):
        self.speed = float(speed)
        self.keep = keep
        self.stretches = []  # [start monotonic, began estimates (deque), paused position or None, speed]
        self.paused = False

    def set_speed(self, speed, at):
        self.speed = float(speed)
        self.stretches.append([at, collections.deque(maxlen=self.keep), None, self.speed])

    def pause(self, pos, at):
        self.paused = True
        self.stretches.append([at, collections.deque(maxlen=self.keep), float(pos), self.speed])

    def resume(self, at):
        self.paused = False
        self.stretches.append([at, collections.deque(maxlen=self.keep), None, self.speed])

    def _began(self, s):
        b = sorted(s[1])
        return b[len(b) // 2] if b else None

    def poll(self, at, pos):
        """A poll. -> True when it starts a new stretch (a wrap or a seek)."""
        if pos is None:
            return False
        if self.paused:
            if self.stretches and self.stretches[-1][2] is not None:
                self.stretches[-1][2] = float(pos)
            return False
        new = False
        if self.stretches and self.stretches[-1][2] is None and self.stretches[-1][1]:
            s = self.stretches[-1]
            if abs(self.position(at) - pos) > self.JUMP:
                new = True
        if not self.stretches or new or self.stretches[-1][2] is not None:
            self.stretches.append([at, collections.deque(maxlen=self.keep), None, self.speed])
        s = self.stretches[-1]
        s[1].append(at - pos / s[3])
        if len(self.stretches) > 64:
            del self.stretches[:-64]
        return new

    def position(self, at):
        """The position at monotonic `at` (the stretch it falls in), or None."""
        k = len(self.stretches) - 1
        while k > 0 and self.stretches[k][0] > at:
            k -= 1
        while k >= 0:
            s = self.stretches[k]
            if s[2] is not None:
                return s[2]
            b = self._began(s)
            if b is not None:
                return (at - b) * s[3]
            k -= 1
        return None

    def stretch_of(self, at):
        k = len(self.stretches) - 1
        while k > 0 and self.stretches[k][0] > at:
            k -= 1
        return k


# ---------------------------------------------------------------- the judge
def attacks_of(tab, gap=CHORD_GAP, shift=0):
    """Tab notes ({"id", "t", "midi", ...}) grouped by attack, in time order: [{"t", "notes", "classes"}].
    A note's midi is what the record sounds; classes are what the DI must sound: the note's "di" (the
    pitch the owner's guitar makes at its string and fret, notes.section_notes, D107), else midi - shift,
    where shift is the Section's pitch_st (the rig shifts the guitar after the DI tap, D100)."""
    out = []
    for x in sorted(tab, key=lambda x: (float(x["t"]), int(x.get("midi") or 0))):
        if out and float(x["t"]) - out[-1]["t"] <= gap:
            out[-1]["notes"].append(x)
        else:
            out.append({"t": float(x["t"]), "notes": [x]})
    for a in out:
        a["classes"] = {(int(n["di"]) if n.get("di") is not None else int(n["midi"]) - int(shift)) % 12
                        for n in a["notes"] if n.get("di") is not None or n.get("midi") is not None}
    return out


def mark(dt, ok, time_ok=TIME_OK):
    """pass_marks.mark in seconds and the live verdict names."""
    if dt is None:
        return "miss"
    if ok is False:
        return "wrong"
    if dt < -time_ok:
        return "early"
    if dt > time_ok:
        return "late"
    return "hit"


class Judge:
    """One pass of the looped range [lo, hi): the tab's attacks there, judged once each.

    onset(song_t, midi, at) -> events; advance(song_t, at) -> the misses whose window closed by
    song time song_t (the DI processed so far). Events are ("noteJudged", e) and ("heard", h).
    wait: wait mode, the attack at `waiting` takes any onset with the right pitch class, whatever
    its time (the player is paused on it), and nothing is ever missed."""

    def __init__(self, tab, lo, hi, tol=TOL, wait=False, shift=0, pitch="tab", tuning=None):
        """shift: the Section's pitch_st, for notes with no "di" (the DI sounds midi - shift). pitch: "tab" judges each
        onset's pitch class against the tab; "off" judges onsets only (an auto-transcribed tab, whose
        notes are often wrong: never "wrong"). tuning: the strings as the DI sounds them (low to high
        midi), for heard notes' string guess."""
        self.lo, self.hi, self.tol = float(lo), float(hi), tol
        self.shift, self.pitch = int(shift or 0), pitch
        self.tuning = tuple(tuning) if tuning else TUNING
        self.attacks = [a for a in attacks_of([x for x in tab if lo - 1e-6 <= float(x["t"]) < hi], shift=self.shift)]
        self.done = [None] * len(self.attacks)  # verdict per attack
        self.last = -1        # the last matched attack (order)
        self.next_open = 0    # attacks before this are all judged
        self.held = None      # (attack, dt, midi, at, level): an early or late match, held until its window closes
        self.wait = wait
        self.waiting = None   # the attack index the player is paused on
        self.wait_from = None  # and when it paused (monotonic): a note plucked before that doesn't end the wait
        self.counts = {v: 0 for v in VERDICTS}
        self.streak = self.best_streak = 0
        self.dts = []         # hits' dt (s), for T
        self.played = 0

    # ---- the pass's numbers
    def stats(self):
        c = dict(self.counts)
        judged = sum(c.values())
        right = c["hit"] + c["early"] + c["late"]
        N = (right + WRONG_PITCH_HIT * c["wrong"]) / judged if judged else 0.0
        T = float(np.mean([max(0.0, 1 - abs(d) / self.tol) for d in self.dts])) if self.dts else 0.0
        # score: coach.py's formula on these notes, 100 N (0.7 + 0.3 T), wrong notes a quarter (D59)
        return {**c, "pitch": self.pitch, "streak": self.streak, "best_streak": self.best_streak, "notes": self.n_notes(),
                "judged": judged, "accuracy_pct": round(100 * right / judged, 1) if judged else 0.0,  # notes right
                "score": round(100 * N * (1 - TIMING_WEIGHT + TIMING_WEIGHT * T), 1) if judged else 0.0,
                "mean_ms": round(1000 * float(np.mean(self.dts)), 1) if self.dts else None,
                "extra": self.played - (c["hit"] + c["early"] + c["late"] + c["wrong"])}

    def n_notes(self):
        return sum(len(a["notes"]) for a in self.attacks)

    def complete(self):
        return all(d is not None for d in self.done)

    # ---- events
    def _judge(self, k, verdict, dt, cents, at, played_midi=None, pluck=None):
        a = self.attacks[k]
        self.done[k] = verdict
        while self.next_open < len(self.done) and self.done[self.next_open] is not None:
            self.next_open += 1
        n = len(a["notes"])
        self.counts[verdict] += n
        if verdict in ("hit", "early", "late"):
            self.streak += n
            self.best_streak = max(self.best_streak, self.streak)
            self.dts += [dt] * n
        else:
            self.streak = 0
        out = []
        for x in a["notes"]:
            out.append(("noteJudged", {"id": x.get("id"), "t": round(float(x["t"]), 3), "string": int(x.get("string") or 0),
                                       "fret": int(x.get("fret") if x.get("fret") is not None else -1),
                                       "midi": x.get("midi"), "verdict": verdict,
                                       "dt_ms": None if dt is None else round(dt * 1000, 1),
                                       "cents": cents, "played_midi": played_midi, "at": round(at, 4),
                                       "pluck_at": None if pluck is None else round(pluck, 4),
                                       "pitch_judged": self.pitch == "tab"}))
        return out

    def _right(self, k, midi):
        if self.pitch == "off" or midi is None or not self.attacks[k]["classes"]:
            return True  # onsets only, or unread (a palm mute, a dead note): the benefit of the doubt
        return int(round(midi)) % 12 in self.attacks[k]["classes"]

    def onset(self, song_t, midi, at, level_db=None, pluck=None):
        """A DI onset at song time song_t. -> events. An on-time match (|dt| <= 25 ms) is judged at
        once; an early or late one is held until its window closes, and a closer onset in the window
        takes its place (the one it replaces is heard): coach.py's matching keeps the closest onset,
        where a matcher that takes the first one marks the pick's touch or a ring early (D108)."""
        self.played += 1
        cents = None if midi is None else round(100 * (midi - round(midi)), 1)
        heard = ("heard", {"t": round(song_t, 3), "midi": None if midi is None else round(midi, 2),
                           "string_guess": string_guess(midi, self.tuning), "level_db": level_db, "at": round(at, 4)})
        pm = None if midi is None else int(round(midi))
        if self.waiting is not None:
            k = self.waiting
            fresh = self.wait_from is None or pluck is None or pluck >= self.wait_from
            if fresh and self.done[k] is None and self._right(k, midi):
                self.last = k
                self.waiting = None
                self.held = None
                return self._judge(k, "hit", 0.0, cents, at, pm, pluck)
            return [heard]
        out = []
        if self.held is not None:
            k, hdt, hmidi, hat, hlvl, _ = self.held
            dt = song_t - self.attacks[k]["t"]
            if abs(dt) <= self.tol and abs(dt) < abs(hdt) and (not self.wait or self._right(k, midi)):
                self.held = None  # the closer onset is the note; the held one was an extra
                out.append(("heard", {"t": round(self.attacks[k]["t"] + hdt, 3), "midi": None if hmidi is None else round(hmidi, 2),
                                      "string_guess": string_guess(hmidi, self.tuning), "level_db": hlvl, "at": round(at, 4)}))
                return out + self._match(k, dt, midi, cents, at, level_db, pluck)
        best = None
        for k in range(max(self.last + 1, self.next_open), len(self.attacks)):
            t = self.attacks[k]["t"]
            if t - self.tol > song_t:
                break
            if self.done[k] is None and abs(song_t - t) <= self.tol:
                best = k  # the earliest open window: earliest deadline first
                break
            if self.wait and self.done[k] is None:
                break  # wait mode: the notes in order, none passed over
        if best is None:
            return [heard]
        ok = self._right(best, midi)
        if self.wait and not ok:  # wait mode: a wrong note doesn't use the note up
            return [heard]
        if self.held is not None:  # a later note's onset: the held match stands
            out += self._commit(at)
        return out + self._match(best, song_t - self.attacks[best]["t"], midi, cents, at, level_db, pluck)

    def _match(self, k, dt, midi, cents, at, level_db, pluck=None):
        self.last = k
        if abs(dt) <= TIME_OK:
            return self._judge(k, mark(dt, self._right(k, midi)), dt, cents, at, None if midi is None else int(round(midi)), pluck)
        self.held = (k, dt, midi, at, level_db, pluck)
        return []

    def _commit(self, at):
        if self.held is None:
            return []
        k, dt, midi, _, _, pluck = self.held
        self.held = None
        cents = None if midi is None else round(100 * (midi - round(midi)), 1)
        return self._judge(k, mark(dt, self._right(k, midi)), dt, cents, at, None if midi is None else int(round(midi)), pluck)

    def advance(self, song_t, at):
        """Close every window that ended by song time song_t: a held match is judged, an attack with
        none is missed (no misses in wait mode)."""
        out = []
        if self.held is not None and self.attacks[self.held[0]]["t"] + self.tol < song_t:
            out += self._commit(at)
        if self.wait:
            return out
        k = self.next_open
        while k < len(self.attacks) and self.attacks[k]["t"] + self.tol < song_t:
            if self.done[k] is None and not (self.held is not None and self.held[0] == k):
                out += self._judge(k, "miss", None, None, at)
            k += 1
        return out

    def finish(self, at):
        """The pass ended: every attack not judged yet is missed (exactly one judgement per note)."""
        out = self._commit(at)
        for k in range(len(self.attacks)):
            if self.done[k] is None:
                out += self._judge(k, "miss", None, None, at)
        return out

    def next_attack(self, song_t=None):
        """The first attack not judged yet (at or after song_t if given): its index, or None."""
        for k in range(self.next_open, len(self.attacks)):
            if self.done[k] is None and (song_t is None or self.attacks[k]["t"] >= song_t - self.tol):
                return k
        return None


TUNING = (35, 40, 45, 50, 55, 59, 64)  # notes.TUNING: string 7 (low B) .. string 1 (high E)


def string_guess(midi, tuning=TUNING):
    """The string a heard note most likely sits on (the highest string that has it within 5 frets,
    else the lowest that has it at all), 1 = the highest string; 0 when unread or off the neck.
    tuning: open strings low to high (midi), B standard seven-string unless the tab says otherwise."""
    if midi is None:
        return 0
    m = int(round(midi))
    near = [s for s, o in enumerate(tuning) if 0 <= m - o <= 5]
    anyw = [s for s, o in enumerate(tuning) if 0 <= m - o <= 24]
    pick = max(near) if near else (min(anyw) if anyw else None)
    return 0 if pick is None else len(tuning) - pick


# ---------------------------------------------------------------- latency, from a pass
def latency_fit(attacks, onsets, lat, tol=TOL, shift=0):
    """How well onsets ([(song_t without latency, midi)]) fit the attacks at latency `lat`: coach.py
    align()'s fit (right + wrong / 4) / (expected + extras / 2), on a fresh Judge."""
    if not attacks:
        return 0.0
    tab = [{**n, "t": n["t"]} for a in attacks for n in a["notes"]]
    lo, hi = attacks[0]["t"] - 1e-6, attacks[-1]["t"] + 1e-3
    j = Judge(tab, lo, hi, tol, shift=shift)
    for t, m in onsets:
        j.onset(t + lat, m, 0.0)
    j.finish(0.0)
    c = j.counts
    right = c["hit"] + c["early"] + c["late"]
    extra = j.played - (right + c["wrong"])
    n = sum(c.values())
    return (right + WRONG_PITCH_HIT * c["wrong"]) / max(1, n + 0.5 * extra)


def estimate_latency(attacks, onsets, search=0.4, step=0.001, n=5, shift=0):
    """The latency (s) that lines a pass's onsets up with the tab: coach.py's way (D63), on onset
    trains instead of envelopes. The strongest cross-correlation peaks within +-search, each judged
    with its pitches (latency_fit); the best wins. -> (latency, fit), or (None, 0) with too few notes."""
    if len(attacks) < 4 or len(onsets) < 4:
        return None, 0.0
    ref = np.array([a["t"] for a in attacks])
    got = np.array([t for t, _ in onsets])
    lo, hi = ref.min() - search - 0.1, ref.max() + search + 0.1
    grid = np.arange(lo, hi, step)

    def train(ts):
        x = np.zeros(len(grid))
        idx = np.clip(np.round((ts - lo) / step).astype(int), 0, len(grid) - 1)
        np.add.at(x, idx, 1.0)
        r = int(4 * 0.008 / step)
        k = np.exp(-0.5 * (np.arange(-r, r + 1) * step / 0.008) ** 2)
        return np.convolve(x, k, mode="same")
    r, d = train(ref), train(got)
    k = int(round(search / step))
    nfft = 1 << (2 * len(grid) - 1).bit_length()
    full = np.fft.irfft(np.fft.rfft(r, nfft) * np.conj(np.fft.rfft(d, nfft)), nfft)  # full[s] = sum r[i+s] d[i]
    lags = np.arange(-k, k + 1)
    xc = full[lags % nfft]
    peaks = [i for i in range(1, len(xc) - 1) if xc[i] >= xc[i - 1] and xc[i] >= xc[i + 1] and xc[i] > 0]
    peaks.sort(key=lambda i: -xc[i])
    cands = []
    for i in peaks:
        L = lags[i] * step
        if all(abs(L - c) >= 0.03 for c in cands):
            cands.append(float(L))
        if len(cands) >= n:
            break
    if not cands:
        return None, 0.0
    fits = [(latency_fit(attacks, onsets, L, shift=shift), L) for L in cands]
    fit, L = max(fits)
    return L - centre(attacks, onsets, L, shift), fit


REFINE = 0.030  # coach.REFINE: the most the hits' median may move the latency


def centre(attacks, onsets, lat, shift=0):
    """coach.py's refinement: the median offset of the right-pitch hits at latency lat (clamped to
    +-REFINE), so a pass's timing reads against the player's own average unless the latency is pinned."""
    tab = [n for a in attacks for n in a["notes"]]
    j = Judge(tab, attacks[0]["t"] - 1e-6, attacks[-1]["t"] + 1e-3, shift=shift)
    for t, m in onsets:
        j.onset(t + lat, m, 0.0)
    j.finish(0.0)
    return float(np.clip(np.median(j.dts), -REFINE, REFINE)) if len(j.dts) >= 3 else 0.0


# ---------------------------------------------------------------- the worker
HEADER = struct.Struct("<cqI")  # b"A", start index, samples; then that many float32
CONTROL = struct.Struct("<cd")  # b"S" speed | b"Q" quit


def serve(stdin=None, stdout=None):
    """The worker: audio blocks in (HEADER + float32), onsets out as JSON lines, plus a heartbeat
    {"p": samples processed, "cpu": process CPU s, "t": its monotonic time} every ~21 ms of audio."""
    stdin = stdin or sys.stdin.buffer
    stdout = stdout or sys.stdout
    det = Detector()
    beat_every, since = 2 * BLOCK, 0  # ~21 ms: wait mode pauses on what's decided, so it must hear soon
    while True:
        kind = stdin.read(1)
        if not kind:
            return 0
        if kind == b"A":
            rest = stdin.read(HEADER.size - 1)
            if len(rest) < HEADER.size - 1:
                return 0
            start, n = struct.unpack("<qI", rest)
            raw = stdin.read(4 * n)
            if len(raw) < 4 * n:
                return 0
            x = np.frombuffer(raw, dtype="<f4")
            ons = det.feed(start, x)
            since += n
            if ons:
                stdout.write(json.dumps({"o": ons}) + "\n")
            if ons or since >= beat_every:
                since = 0
                stdout.write(json.dumps({"p": det.processed, "cpu": round(time.process_time(), 4),
                                         "t": round(time.monotonic(), 4)}) + "\n")
                stdout.flush()
        elif kind == b"S":
            (speed,) = struct.unpack("<d", stdin.read(CONTROL.size - 1))
            det.set_speed(speed)
        elif kind == b"Q":
            return 0
        else:
            return 1


def frame_audio(start, x):
    x = np.asarray(x, "<f4")
    return HEADER.pack(b"A", int(start), len(x)) + x.tobytes()


def frame_speed(speed):
    return CONTROL.pack(b"S", float(speed))


# ---------------------------------------------------------------- offline (benches, tests)
def read_wav(path):
    """Mono float32 at 48 kHz (guitar_match.read_wav; resampled linearly if another rate)."""
    import guitar_match as gm
    x, sr = gm.read_wav(path)
    x = np.asarray(x, np.float64)
    if sr != SR:
        n = int(round(len(x) * SR / sr))
        x = np.interp(np.arange(n) * sr / SR, np.arange(len(x)), x)
    return x.astype(np.float32)


def onsets(x, speed=1.0, block=BLOCK):
    """Every onset of a DI signal, fed block by block as the capture would. -> (onsets, decided_at):
    decided_at[k] = the sample index fed when onset k came out (its judgement could leave then)."""
    det = Detector(speed=speed)
    out, when = [], []
    for s in range(0, len(x), block):
        got = det.feed(s, x[s:s + block])
        out += got
        when += [min(len(x), s + block)] * len(got)
    return out, when


def replay(x, tab, lo, hi, cue, speed, lat, block=BLOCK, wait=False, shift=0, pitch="tab"):
    """A recorded pass judged as live: the DI from the moment the player was at `cue`, song time of
    sample i = cue + i / SR * speed + lat (coach.py's mapping). -> (events, judge)."""
    j = Judge(tab, lo, hi, wait=wait, shift=shift, pitch=pitch)
    det = Detector(speed=speed)
    ev = []
    for s in range(0, len(x), block):
        e = min(len(x), s + block)
        for o in det.feed(s, x[s:e]):
            ev += j.onset(cue + o["i"] / SR * speed + lat, o["midi"], e / SR, o["db"], o["i"] / SR)
        ev += j.advance(cue + (e - int((PITCH_Z + 0.08) * SR)) / SR * speed + lat, e / SR)
    ev += j.finish(len(x) / SR)
    return ev, j


def main(argv):
    args = argv[1:]
    if args[:1] == ["serve"]:
        return serve()
    if args[:1] == ["onsets"] and len(args) >= 2:
        x = read_wav(args[1])
        ons, _ = onsets(x, float(args[2]) if len(args) > 2 else 1.0)
        for o in ons:
            print(json.dumps({**o, "t": round(o["i"] / SR, 4)}))
        return 0
    if args[:1] == ["replay"] and len(args) == 5:
        import notes
        s = json.loads(Path(args[2]).read_text())
        sn = notes.section_notes(s)
        if sn is None:
            print("not transcribed", file=sys.stderr)
            return 1
        tab = [n for n in sn["notes"] if n["string"]]
        ev, j = replay(read_wav(args[1]), tab, float(s.get("first_note", s["cue"])), float(s["end"]),
                       float(s["cue"]), float(args[3]), float(args[4]) / 1000)
        print(json.dumps(j.stats()))
        return 0
    print(__doc__.split("\n\n")[-1])
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
