"""Three short arcade games for the guitar (experiments D111), judged from the guitar's DI: NOTE HUNT,
POCKET and SHAPE SHIFTER. Pure Python, no Qt, no audio: minigames_bridge.py feeds each round the notes it
hears (live_judge's onsets, each with the pitch the judge's YIN read) and a clock.

  NOTE HUNT      a note name; play it anywhere on the neck (any octave) before its timer runs out. Each hit in
                 a row shortens the next timer. Variant: ON A STRING (the pitch must be one that string has).
  POCKET         a click that speeds up; pick on the beat. Judged like LEARN's live judge: within 25 ms TIGHT,
                 within 60 ms OK, else OFF (D108's tolerances).
  SHAPE SHIFTER  a chord's notes, played one at a time in order (an arpeggio), any octave. A strum is one onset
                 and one YIN pitch, so chords are never judged as chords (D111 says why).

A round: Round.begin(now), then onset(ev, now) for each note heard and tick(now) when next_deadline() comes;
both return the verdicts ({"kind": ..., ...}) for the screen. view(now) is the screen's state; over, result().
Times are monotonic seconds; POCKET's onsets also carry "t", their place on the click track's clock (s).

Scores: Store, a JSON file in GuitarMood's config dir (GUITARMOOD_MINIGAMES overrides): each game's best and
its recent rounds, and POCKET's sync (the median offset of the last rounds' beats).
"""

import json
import math
import os
import random
from pathlib import Path

# ---------------------------------------------------------------- the games
GAMES = [
    {"id": "hunt", "name": "NOTE HUNT", "seconds": 60,
     "rule": "A note name appears: play it anywhere on the neck before its timer runs out.",
     "short": "find the note anywhere on the neck"},
    {"id": "pocket", "name": "POCKET", "seconds": 75,
     "rule": "Pick or strum on every click. The click speeds up; stay in the pocket.",
     "short": "on the beat as the click speeds up"},
    {"id": "shapes", "name": "SHAPE SHIFTER", "seconds": 75,
     "rule": "Play the chord's notes one at a time, low to high, in any octave.",
     "short": "a chord's notes, one at a time, in order"},
]
IDS = [g["id"] for g in GAMES]
BY_ID = {g["id"]: g for g in GAMES}

# The pedal while a game is on screen (the router's table, D111): LEARN's bottom row (bank 9) plays these
# instead of Practice's. Layout changes are live: GuitarMood tells the router, nothing is flashed.
SWITCHES = {1: "game-go", 2: "game-prev", 3: "game-next", 4: "game-stop", 5: "game-quit"}
JOB_WORDS = {"game-go": ("START", "start the round"), "game-prev": ("PREV GAME", "the game before"),
             "game-next": ("NEXT GAME", "the next game"), "game-stop": ("STOP", "end the round now"),
             "game-quit": ("QUIT", "back to LEARN")}

# ---------------------------------------------------------------- notes and names
SHARPS = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
FLATS = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
# how a guitarist names each pitch class first (the other spelling is shown under it)
NAMES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
LETTERS = "CDEFGAB"
NATURAL = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
STANDARD7 = "B E A D G B E"


def pc_of(name):
    """"F#" / "Gb" / "E" -> 6 / 6 / 4."""
    n = NATURAL[name[0].upper()]
    for a in name[1:]:
        n += 1 if a == "#" else -1 if a == "b" else 0
    return n % 12


def other_name(pc):
    """The other spelling of a black key ("Gb" for F#), "" for a natural note."""
    a, b = SHARPS[pc], FLATS[pc]
    if a == b:
        return ""
    return b if NAMES[pc] == a else a


def open_strings(tuning=STANDARD7):
    """[{"n": 1 (the highest) .. N, "name", "midi"}] from a guitar profile's tuning ("B E A D G B E", low to high)."""
    from . import tuner
    targets = tuner.string_targets(tuning or STANDARD7)
    n = len(targets)
    return [{"n": n - k, "name": s["name"], "midi": s["midi"]} for k, s in enumerate(targets)][::-1]


def spell(root, steps):
    """A chord tone's name: `root` ("Bb") and (semitones, letter steps) above it -> "D"."""
    semis, letters = steps
    li = (LETTERS.index(root[0]) + letters) % 7
    letter = LETTERS[li]
    acc = (pc_of(root) + semis - NATURAL[letter]) % 12
    return letter + {0: "", 1: "#", 2: "##", 11: "b", 10: "bb"}[acc]


QUALITIES = {  # name suffix -> chord tones (semitones, letter steps) above the root
    "": [(0, 0), (4, 2), (7, 4)], "m": [(0, 0), (3, 2), (7, 4)],
    "sus4": [(0, 0), (5, 3), (7, 4)], "sus2": [(0, 0), (2, 1), (7, 4)],
    "7": [(0, 0), (4, 2), (7, 4), (10, 6)], "maj7": [(0, 0), (4, 2), (7, 4), (11, 6)],
    "m7": [(0, 0), (3, 2), (7, 4), (10, 6)],
}
# SHAPE SHIFTER's chords by level: the open-position triads, then every root, then sevenths
SHAPE_LEVELS = [
    ["C", "Am", "G", "Em", "D", "Dm", "E", "A", "F"],
    ["Bb", "Eb", "F#m", "C#m", "Bm", "B", "Ab", "Gm", "Cm", "Fm", "Dsus4", "Asus2"],
    ["G7", "C7", "D7", "A7", "E7", "Cmaj7", "Fmaj7", "Am7", "Dm7", "Em7", "Bbmaj7", "F#m7"],
]
SHAPES_PER_LEVEL = 3   # chords completed before the next level's join the pool


def chord(name):
    """"F#m7" -> {"name", "notes": ["F#", "A", "C#", "E"], "classes": [6, 9, 1, 4]}."""
    root = name[:2] if len(name) > 1 and name[1] in "#b" else name[:1]
    q = QUALITIES[name[len(root):]]
    notes = [spell(root, s) for s in q]
    return {"name": name, "notes": notes, "classes": [pc_of(n) for n in notes]}


def pitch_class(midi):
    return None if midi is None else int(round(float(midi))) % 12


# ---------------------------------------------------------------- scoring rules
def multiplier(combo, every=4, cap=4):
    """x1 for the first `every` in a row, then one more each `every`, up to `cap`."""
    return min(cap, 1 + max(0, combo - 1) // every)


HUNT_LIMIT = 6.0       # s for the first target, and after a miss
HUNT_STEP = 0.35       # s off the next target's limit per hit in a row
HUNT_MIN = 2.0         # s: the shortest a target gets
HUNT_FRETS = 24        # ON A STRING: the pitch must be on that string, open to this fret
POCKET_TIGHT = 0.025   # s: live_judge.TIME_OK (D108)
POCKET_OK = 0.060      # s: live_judge.TOL
POCKET_START_BPM, POCKET_STEP_BPM, POCKET_EVERY, POCKET_MAX_BPM = 80, 6, 8, 150
POCKET_COUNT_IN = 4
POCKET_MIN_DB = -45.0  # dBFS over the onset's 60 ms: quieter onsets aren't strokes (bridge's NEW_FLOOR_DB too)
POCKET_OFF_ENV = 0.20  # an onset between beats counts OFF only this strong (live_judge's env: over its local mean)
POCKET_RING_S, POCKET_RING_DB = 0.40, 2.0  # an off-beat onset this soon after the last, this much quieter, is a ring
POCKET_CLOSE_S = 0.30  # s after a beat's window closes before it's a miss: the DI there must be decided (DECIDE_S)
SYNC_MIN_HITS = 8      # beats a POCKET round needs before its median offset is kept
SYNC_KEEP = 3          # rounds the sync is the median of
SYNC_MAX = 0.080       # s: the most the sync may move the beat
COUNTDOWN_S = 3


class Round:
    """What every game's round shares: the clock, the score, the combo, the end."""

    kind = ""

    def __init__(self, seconds=None, rng=None, options=None):
        self.seconds = float(seconds or BY_ID[self.kind]["seconds"])
        self.rng = rng or random.Random()
        self.options = dict(options or {})
        self.started = self.ends = None
        self.over = False
        self.score = self.combo = self.best_combo = 0
        self.hits = self.misses = self.wrong = 0
        self.last = None          # the last verdict, for the screen
        self.latencies = []       # pluck -> verdict, s (the bench's number)
        self.events = []          # every verdict, in order

    def begin(self, now):
        self.started, self.ends = now, now + self.seconds
        return self._begin(now)

    def _begin(self, now):
        return []

    def left(self, now):
        return 0.0 if self.ends is None else max(0.0, self.ends - now)

    def _verdict(self, kind, now, ev=None, **kw):
        e = {"kind": kind, "at": round(now, 4), **kw}
        if ev is not None and ev.get("pluck_at") is not None:
            e["latency_ms"] = round(1000 * (now - ev["pluck_at"]), 1)
            self.latencies.append(now - ev["pluck_at"])
        self.last = e
        self.events.append(e)
        return e

    def _hit(self, points):
        self.combo += 1
        self.best_combo = max(self.best_combo, self.combo)
        self.hits += 1
        mult = multiplier(self.combo)
        self.score += points * mult
        return points * mult, mult

    def _break(self):
        self.combo = 0

    def tick(self, now):
        out = []
        if not self.over and self.ends is not None and now >= self.ends:
            out += self.finish(now)
        return out

    def finish(self, now):
        if self.over:
            return []
        self.over = True
        return [self._verdict("over", now)]

    def next_deadline(self):
        return None if self.over else self.ends

    def accuracy(self):
        n = self.hits + self.misses + self.wrong
        return round(100 * self.hits / n) if n else 0

    def result(self):
        return {"game": self.kind, "score": self.score, "hits": self.hits, "misses": self.misses,
                "wrong": self.wrong, "best_combo": self.best_combo, "accuracy": self.accuracy(),
                "seconds": round(self.seconds, 1), **self._result()}

    def _result(self):
        return {}

    def view(self, now):
        return {"left": round(self.left(now), 2), "seconds": self.seconds, "score": self.score, "combo": self.combo,
                "mult": multiplier(self.combo) if self.combo else 1, "hits": self.hits, "misses": self.misses,
                "wrong": self.wrong, "last": self.last, **self._view(now)}

    def _view(self, now):
        return {}


class Hunt(Round):
    """NOTE HUNT: a pitch class to find, anywhere (or on one string), before its own timer runs out."""

    kind = "hunt"

    def __init__(self, seconds=None, rng=None, options=None, tuning=STANDARD7):
        super().__init__(seconds, rng, options)
        self.strings = open_strings(tuning) if self.options.get("string") else []
        self.target = None    # {"pc", "since", "limit", "string": {n, name, midi} or None}
        self.streak = 0       # hits in a row (the timer's), not broken by a wrong note
        self.reactions = []

    def _limit(self):
        return max(HUNT_MIN, HUNT_LIMIT - HUNT_STEP * self.streak)

    def _new_target(self, now):
        last = self.target["pc"] if self.target else None
        pc = self.rng.choice([p for p in range(12) if p != last])
        string = None
        if self.strings:
            string = self.rng.choice(self.strings)
        self.target = {"pc": pc, "since": now, "limit": self._limit(), "string": string}

    def _begin(self, now):
        self._new_target(now)
        return []

    def _right(self, midi):
        t = self.target
        if pitch_class(midi) != t["pc"]:
            return False
        s = t["string"]
        return s is None or s["midi"] <= int(round(midi)) <= s["midi"] + HUNT_FRETS

    def onset(self, ev, now):
        if self.over or self.target is None or now < self.started:
            return []
        midi = ev.get("midi")
        pluck = ev.get("pluck_at", now)
        if midi is None or pluck < self.target["since"]:  # unread, or played before this target showed
            return []
        t = self.target
        name = NAMES[pitch_class(midi)]
        if self._right(midi):
            left = max(0.0, t["since"] + t["limit"] - pluck)
            self.streak += 1
            pts, mult = self._hit(100 + int(round(100 * left / t["limit"])))
            self.reactions.append(pluck - t["since"])
            e = self._verdict("hit", now, ev, text="FOUND " + NAMES[t["pc"]], played=name, points=pts, mult=mult,
                              reaction_ms=round(1000 * (pluck - t["since"])))
            self._new_target(now)
            return [e]
        self.wrong += 1
        self._break()
        why = "PLAYED " + name
        if pitch_class(midi) == t["pc"]:  # the right note, off that string
            why = name + " ISN'T ON THE " + t["string"]["name"] + " STRING THERE"
        return [self._verdict("wrong", now, ev, text=why, played=name)]

    def tick(self, now):
        out = []
        t = self.target
        if not self.over and t is not None and now >= t["since"] + t["limit"] and now < self.ends:
            self.misses += 1
            self.streak = 0
            self._break()
            out.append(self._verdict("miss", now, text="TIME · IT WAS " + NAMES[t["pc"]]))
            self._new_target(now)
        return out + super().tick(now)

    def next_deadline(self):
        if self.over:
            return None
        t = self.target
        return min(self.ends, t["since"] + t["limit"]) if t else self.ends

    def _view(self, now):
        t = self.target
        if t is None:
            return {"target": None}
        s = t["string"]
        return {"target": {"text": NAMES[t["pc"]], "alt": other_name(t["pc"]),
                           "sub": f"ON STRING {s['n']} · {s['name']}" if s else "ANYWHERE ON THE NECK",
                           "limit": round(t["limit"], 2), "left": round(max(0.0, t["since"] + t["limit"] - now), 2)},
                "streak": self.streak}

    def _result(self):
        r = sorted(self.reactions)
        return {"reaction_ms": round(1000 * r[len(r) // 2]) if r else None, "variant": "string" if self.strings else ""}


class Pocket(Round):
    """POCKET: every click is a beat; an onset within 60 ms of one takes it (TIGHT within 25 ms). The click
    speeds up by POCKET_STEP_BPM every POCKET_EVERY beats. Onsets carry "t", their place on the click's clock."""

    kind = "pocket"

    def __init__(self, seconds=None, rng=None, options=None, sync=0.0):
        super().__init__(seconds, rng, options)
        self.sync = float(sync or 0.0)  # s: the learned offset (the median of the last rounds), taken off every onset
        self.beats = beat_plan(self.seconds)  # [{"t", "bpm", "n", "count"}] on the click track's clock
        self.done = [None] * len(self.beats)
        self.next_open = 0
        self.offs = []  # dt (s) of every beat taken
        self.extra = 0
        self._prev = None  # (t, db) of the last onset: a ring is quieter than the stroke before it
        self.clock = None  # () -> (monotonic now, click track position now), from the bridge

    def track_s(self):
        """The click track's length: the last beat and a little."""
        return self.beats[-1]["t"] + 1.0

    def _first_scored(self):
        return next(k for k, b in enumerate(self.beats) if not b["count"])

    def onset(self, ev, now):
        if self.over or ev.get("t") is None:
            return []
        if ev.get("db") is not None and ev["db"] < POCKET_MIN_DB:
            return []  # under the floor: hiss, not a stroke (a hot hiss makes onsets of its own, D111)
        t = float(ev["t"]) - self.sync
        prev, self._prev = self._prev, (t, ev.get("db"))
        k = self._nearest(t)
        if k is None:
            return []
        b = self.beats[k]
        dt = t - b["t"]
        if abs(dt) > POCKET_OK:
            if b["count"] or t < self.beats[self._first_scored()]["t"] - POCKET_OK:
                return []  # the count-in is for listening
            if ev.get("env") is not None and ev["env"] < POCKET_OFF_ENV:
                return []  # a weak onset between beats (a string's beat): not a stroke (D111)
            if prev is not None and None not in (prev[1], ev.get("db")) and t - prev[0] < POCKET_RING_S \
                    and ev["db"] <= prev[1] - POCKET_RING_DB:
                return []  # quieter than the stroke just before: that string ringing on (D111)
            self.extra += 1
            self._break()
            return [self._verdict("off", now, ev, text=f"OFF · {_ms(dt)}", dt_ms=round(1000 * dt, 1))]
        if self.done[k] is not None:
            return []  # a second onset on a beat already taken (a strum's tail, a double pick)
        if b["count"]:
            self.done[k] = "count"
            return []
        kind = "tight" if abs(dt) <= POCKET_TIGHT else "ok"
        self.done[k] = kind
        self.offs.append(dt)
        pts, mult = self._hit(300 if kind == "tight" else 100)
        return [self._verdict(kind, now, ev, text=f"{'TIGHT' if kind == 'tight' else 'OK'} {_ms(dt)}",
                              dt_ms=round(1000 * dt, 1), points=pts, mult=mult, beat=b["n"])]

    def _nearest(self, t):
        best, bd = None, None
        lo = max(0, self.next_open - 2)
        for k in range(lo, len(self.beats)):
            d = abs(self.beats[k]["t"] - t)
            if bd is None or d < bd:
                best, bd = k, d
            elif self.beats[k]["t"] > t:
                break
        return best

    def advance(self, decided, now):
        """Every beat whose window closed by click-track time `decided` (the DI heard up to there) with no
        onset is a miss."""
        out = []
        while self.next_open < len(self.beats) and self.beats[self.next_open]["t"] + POCKET_OK < decided - self.sync:
            k = self.next_open
            if self.done[k] is None:
                if self.beats[k]["count"]:
                    self.done[k] = "count"
                else:
                    self.done[k] = "miss"
                    self.misses += 1
                    self._break()
                    out.append(self._verdict("miss", now, text="MISSED A BEAT", beat=self.beats[k]["n"]))
            self.next_open += 1
        if self.next_open >= len(self.beats) and not self.over:
            out += self.finish(now)
        return out

    def tick(self, now):
        out = []
        if self.clock is not None and not self.over:
            mono, pos = self.clock()
            if pos is not None:
                out += self.advance(pos - POCKET_CLOSE_S, now)
        return out  # a POCKET round ends with its last beat, not its seconds

    def next_deadline(self):
        """The next beat's miss, in monotonic time (from the bridge's clock), or None."""
        if self.over or self.clock is None or self.next_open >= len(self.beats):
            return None
        mono, pos = self.clock()
        if pos is None:
            return mono + 0.1
        due = self.beats[self.next_open]["t"] + POCKET_OK + self.sync + POCKET_CLOSE_S
        return mono + max(0.0, due - pos) + 0.005

    def left(self, now):
        if self.clock is None or self.over:
            return super().left(now) if not self.over else 0.0
        mono, pos = self.clock()
        return max(0.0, self.beats[-1]["t"] - (pos or 0.0))

    def current_beat(self, pos):
        k = next((k for k, b in enumerate(self.beats) if b["t"] > pos), len(self.beats)) - 1
        return self.beats[max(0, k)]

    def _view(self, now):
        pos = self.clock()[1] if self.clock is not None else None
        b = self.current_beat(pos if pos is not None else -1.0)
        scored = [x for x in self.beats if not x["count"]]
        tight = sum(1 for d in self.done if d == "tight")
        return {"target": {"text": f"{b['bpm']}", "sub": "BPM" if not b["count"] else "COUNT-IN · LISTEN",
                           "beat": b["n"], "of": len(scored), "bar": (b["n"] - 1) % 4 if b["n"] > 0 else -1,
                           "count": b["count"]},
                "tight": tight, "sync_ms": round(1000 * self.sync, 1)}

    def _result(self):
        offs = sorted(self.offs)
        n = len([b for b in self.beats if not b["count"]])
        tight = sum(1 for d in self.done if d == "tight")
        return {"beats": n, "tight": tight, "extra": self.extra,
                "median_ms": round(1000 * offs[len(offs) // 2], 1) if offs else None,
                "spread_ms": round(1000 * _sd(offs), 1) if len(offs) > 1 else None,
                "top_bpm": max((b["bpm"] for b in self.beats if self.done[self.beats.index(b)] in ("tight", "ok")),
                               default=None)}

    def accuracy(self):
        n = len([b for b in self.beats if not b["count"]])
        return round(100 * self.hits / n) if n else 0

    def sync_sample(self):
        """This round's median offset (s, on top of the sync it ran with), or None with too few beats."""
        if len(self.offs) < SYNC_MIN_HITS:
            return None
        o = sorted(self.offs)
        return o[len(o) // 2] + self.sync


def beat_plan(seconds, start=POCKET_START_BPM, step=POCKET_STEP_BPM, every=POCKET_EVERY, top=POCKET_MAX_BPM,
              count_in=POCKET_COUNT_IN, lead=0.5):
    """POCKET's clicks: a count-in at the start tempo, then `seconds` of beats speeding up. -> [{"t" (s on the
    click track), "bpm", "n" (1.. for scored beats, 0 in the count-in), "count"}]."""
    out, t = [], lead
    for _ in range(count_in):
        out.append({"t": round(t, 6), "bpm": start, "n": 0, "count": True})
        t += 60.0 / start
    t0, n = t, 0
    while t - t0 < seconds:
        bpm = min(top, start + step * (n // every))
        n += 1
        out.append({"t": round(t, 6), "bpm": bpm, "n": n, "count": False})
        t += 60.0 / bpm
    return out


def click_track(beats, sr=48000, level_db=-14.0):
    """The click as audio (float32 mono): a short blip per beat, higher on each bar's first and during the
    count-in. Synthesised here, never a downloaded sample."""
    import numpy as np
    end = beats[-1]["t"] + 1.0
    out = np.zeros(int(end * sr) + 1, np.float32)
    n = int(0.03 * sr)
    tt = np.arange(n) / sr
    env = np.exp(-tt / 0.006)
    hi = (np.sin(2 * np.pi * 2093.0 * tt) * env).astype(np.float32)   # C7: a bar's first beat
    lo = (np.sin(2 * np.pi * 1318.5 * tt) * env).astype(np.float32)   # E6: the others
    for b in beats:
        k = int(round(b["t"] * sr))
        first = b["count"] or (b["n"] - 1) % 4 == 0
        blip = hi if first else lo
        m = min(n, len(out) - k)
        out[k:k + m] += blip[:m]
    peak = float(np.abs(out).max()) or 1.0
    return out / peak * (10 ** (level_db / 20))


def write_wav(path, x, sr=48000):
    import wave
    import numpy as np
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return path


class Shapes(Round):
    """SHAPE SHIFTER: a chord's notes in order, one onset each, any octave. A wrong note breaks the combo and the
    chord waits for its next note; a note already played, picked again or ringing on, is let be."""

    kind = "shapes"

    def __init__(self, seconds=None, rng=None, options=None):
        super().__init__(seconds, rng, options)
        self.shape = None
        self.got = 0
        self.completed = 0
        self.since = None
        self.last_pc = None
        self.pool_level = 0

    def _new_shape(self, now):
        self.pool_level = min(len(SHAPE_LEVELS) - 1, self.completed // SHAPES_PER_LEVEL)
        pool = [c for lv in SHAPE_LEVELS[: self.pool_level + 1] for c in lv]
        last = self.shape["name"] if self.shape else None
        self.shape = chord(self.rng.choice([c for c in pool if c != last]))
        self.got, self.since, self.last_pc = 0, now, None

    def _begin(self, now):
        self._new_shape(now)
        return []

    def onset(self, ev, now):
        if self.over or self.shape is None:
            return []
        pc = pitch_class(ev.get("midi"))
        pluck = ev.get("pluck_at", now)
        if pc is None or pluck < self.since:
            return []
        s = self.shape
        want = s["classes"][self.got]
        name = NAMES[pc]
        if pc == want:
            self.got += 1
            self.last_pc = pc
            if self.got < len(s["classes"]):
                return [self._verdict("note", now, ev, text=s["notes"][self.got - 1], index=self.got - 1)]
            took = pluck - self.since
            pts, mult = self._hit(50 * len(s["classes"]) + max(0, int(round(100 - 10 * took))))
            self.completed += 1
            e = self._verdict("shape", now, ev, text=s["name"], points=pts, mult=mult, seconds=round(took, 2))
            self._new_shape(now)
            return [e]
        if pc == self.last_pc or pc in s["classes"][:self.got]:
            return []  # a note already played, picked again or ringing on
        if ev.get("read") == "new":
            return []  # the third look's guess may take the chord on, never cost the combo (a scrape reads as one, D111)
        self.wrong += 1
        self._break()  # the chord's progress stays: a scrape read as a note costs the combo, not the chord (D111)
        return [self._verdict("wrong", now, ev, text=f"PLAYED {name} · WANTED {s['notes'][want_index(s, want)]}",
                              played=name)]

    def _view(self, now):
        s = self.shape
        if s is None:
            return {"target": None}
        return {"target": {"text": s["name"], "notes": [{"n": n, "done": i < self.got, "next": i == self.got}
                                                         for i, n in enumerate(s["notes"])],
                           "sub": " · ".join(s["notes"])},
                "completed": self.completed, "level": self.pool_level + 1}

    def _result(self):
        return {"chords": self.completed}

    def accuracy(self):
        n = self.hits + self.wrong
        return round(100 * self.hits / n) if n else 0


def want_index(shape, pc):
    return shape["classes"].index(pc)


ROUNDS = {"hunt": Hunt, "pocket": Pocket, "shapes": Shapes}


def make_round(game, rng=None, options=None, tuning=STANDARD7, sync=0.0, seconds=None):
    if game == "hunt":
        return Hunt(seconds, rng, options, tuning=tuning)
    if game == "pocket":
        return Pocket(seconds, rng, options, sync=sync)
    return Shapes(seconds, rng, options)


def best_key(game, options=None):
    """A game's records are kept per variant: NOTE HUNT ON A STRING is its own board."""
    return game + (":string" if game == "hunt" and (options or {}).get("string") else "")


def _ms(dt):
    ms = int(round(1000 * dt))
    return "ON THE BEAT" if ms == 0 else f"{abs(ms)} ms {'LATE' if ms > 0 else 'EARLY'}"


def _sd(xs):
    m = sum(xs) / len(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1))


# ---------------------------------------------------------------- scores
def store_path():
    return Path(os.environ.get("GUITARMOOD_MINIGAMES") or Path.home() / ".config/guitarmood/minigames.json").expanduser()


class Store:
    """minigames.json: {"best": {key: {"score", "at", ...result}}, "rounds": [the last 100], "sync": [s, ...]}."""

    KEEP = 100

    def __init__(self, path=None):
        self.path = Path(path) if path else store_path()
        try:
            self.data = json.loads(self.path.read_text())
        except (OSError, ValueError):
            self.data = {}
        self.data.setdefault("best", {})
        self.data.setdefault("rounds", [])
        self.data.setdefault("sync", [])
        self.data.setdefault("options", {})

    def best(self, key):
        b = self.data["best"].get(key)
        return int(b["score"]) if b else 0

    def record(self, key, result, at):
        """A finished round: kept, and the best if it beat it. -> (new best?, the best before)."""
        before = self.best(key)
        row = {**result, "key": key, "at": at}
        self.data["rounds"] = (self.data["rounds"] + [row])[-self.KEEP:]
        new = result["score"] > before and result["score"] > 0
        if new:
            self.data["best"][key] = row
        self.save()
        return new, before

    def sync(self):
        s = sorted(self.data["sync"][-SYNC_KEEP:])
        return s[len(s) // 2] if s else 0.0

    def add_sync(self, value):
        v = max(-SYNC_MAX, min(SYNC_MAX, float(value)))
        self.data["sync"] = (self.data["sync"] + [round(v, 4)])[-SYNC_KEEP:]
        self.save()

    def option(self, key, default=None):
        return self.data["options"].get(key, default)

    def set_option(self, key, value):
        self.data["options"][key] = value
        self.save()

    def save(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, indent=1))
            tmp.replace(self.path)
        except OSError:
            pass
