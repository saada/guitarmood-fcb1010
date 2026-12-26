"""TONE: the playing preset's sound, by words, heard in a fraction of a second (experiments D102).

The words are the repo's rigs/vocab.csv ("brighter", "less fizz", "more gain"…), the same moves
`uv run tone3000.py tune STEM WORD` makes: tone3000.tune_cells says which tone.csv cells a word
writes, so a tap here and the CLI write the same numbers. What GuitarMood adds is hearing it:

- A word on the playing preset writes its cells (knobs.write_cells: those cells and no other byte),
  kept first in HISTORY as kind "tone" with the cells' old text (history.py), so Ctrl+Z, HISTORY
  and the view's UNDO put back exactly those cells, then play them.
- Heard: the touched presets are rebuilt from tone.csv (tone3000.build_preset_and_tails; a word
  never changes an IR, so the rebuild is ~20-45 ms, D102) and written over their live files. The
  playing one reloads: its own Program Change re-reads the file (D90), and the TONE3000 switches
  flipped since its load are pressed again. A High Cut move is its CC (D91), a reverb the build moved
  to the DAW its rigd tail-mix CC (turns.tail_messages). A word that changes only those needs no
  reload. A preset not playing (the harmony voice of a heavy preset) is heard when it next loads.
- A/B: A is the sound before this sitting's first word on that preset, B is now. tone.csv always
  holds B. Hearing A writes A's build over the live file and reloads; B puts tone.csv's back. A
  marker file names the preset while A is live, so a crash never leaves A behind: the next start
  rebuilds it from tone.csv (`recover`).
- Reset: every cell a word can move goes back as shipped, i.e. as committed at HEAD of this checkout
  (the knobs' D92 rule), as one undoable HISTORY entry.

Words that can't change this preset (no reverb for "drier", a column its presets disagree on) show
disabled with the reason, found by resolving each word once when the preset changes (~0.2 s).
"""

import json
import math
import os
import subprocess
import threading
import time
from pathlib import Path

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from . import turns
from .board import qr, t3k

import history  # noqa: E402 - the repo's, on the path board.py set up
import knobs as kb  # noqa: E402

# What a tone.csv column is called on screen, and its unit for a change ("+1.5 dB").
COLUMN_WORDS = {
    "eq_100": ("100 Hz", "dB"), "eq_250": ("250 Hz body", "dB"), "eq_650": ("650 Hz mids", "dB"),
    "eq_1k6": ("1.6 kHz", "dB"), "eq_3k5": ("3.5 kHz presence", "dB"), "eq_8k": ("8 kHz shelf", "dB"),
    "in_db": ("drive into the amp", "dB"), "out_db": ("level", "dB"), "tight_db": ("low-B tightening", "dB"),
    "gate_hold": ("gate hold", "ms"), "gate_release": ("gate release", "ms"), "gate_db": ("gate threshold", "dB"),
    "hicut_hz": ("High Cut", "Hz"), "verb_db": ("room level", "dB"),
}
SHORT_WORDS = {  # the button's one-line "what it moves"
    "eq_100": "100", "eq_250": "250", "eq_650": "650", "eq_1k6": "1.6k", "eq_3k5": "3.5k", "eq_8k": "8k",
    "in_db": "drive", "out_db": "level", "gate_hold": "hold", "gate_release": "release", "hicut_hz": "hi-cut",
    "verb_db": "room", "tight_db": "low B",
}
WAIT_S = 2.5  # how long a reload waits for TONE3000's "Loaded preset:" before pressing the switches anyway


def say_value(col, v):
    unit = COLUMN_WORDS.get(col, (col, ""))[1]
    if v is None:
        return "—"
    if isinstance(v, list):
        return "/".join(say_value(col, x) for x in v)
    if unit == "Hz":
        return f"{v / 1000:g} kHz" if v >= 1000 else f"{v:g} Hz"
    return f"{v:+g} {unit}" if unit == "dB" else f"{v:g} {unit}"


def say_step(col, step):
    unit = COLUMN_WORDS.get(col, (col, ""))[1]
    if unit == "Hz":
        return f"{step / 1000:+g}k" if abs(step) >= 1000 else f"{step:+g} Hz"
    return f"{step:+g}" + (" ms" if unit == "ms" else "")


def does(moves):
    """A word's moves in a few characters each: "8k +1.5 · 3.5k +1"."""
    return " · ".join(f"{SHORT_WORDS.get(c, c)} {say_step(c, s)}" for c, s in moves)


def vocab():
    """[(word, [(column, step)], why)] in vocab.csv's order."""
    v, errors = t3k.read_vocab()
    if errors:
        raise t3k.TuneError("\n".join(errors))
    return [(w, moves, why) for w, (moves, why) in v.items()]


def word_columns():
    return sorted({c for _, moves, _ in vocab() for c, _ in moves})


def diff(before, after):
    """[{col, label, was, now, text}] of the columns a change moved (tone_settings before/after)."""
    out = []
    for col, now in after.items():
        was = before.get(col)
        if now == was:
            continue
        label = COLUMN_WORDS.get(col, (col, ""))[0]
        out.append({"col": col, "label": label, "was": was, "now": now,
                    "text": f"{label} {say_value(col, was)} → {say_value(col, now)}"})
    return out


# TONE's faders (D119), left to right: into the amp, the tone low to high, then the room, the gate and the level.
FADERS = ["in_db", "eq_100", "eq_250", "eq_650", "eq_1k6", "eq_3k5", "eq_8k", "hicut_hz", "verb_db", "gate_hold",
          "gate_release", "out_db"]
FADER_DB = 12.0  # a dB fader's reach each way: wider than any word's few dB, so a word's step is easy to see
FADER_RANGE = {"verb_db": (-24.0, 12.0)}  # a room sits well under the dry sound


def fader(col, v):
    """Where a column's value sits on its fader, 0 (bottom) to 1; None when this sound has no such setting."""
    if isinstance(v, list):  # a dual rig whose sides differ: between them
        v = [x for x in v if x is not None]
        v = sum(v) / len(v) if v else None
    if v is None:
        return None
    lo, hi = t3k.TONE_COLUMNS[col][2:4]
    unit = COLUMN_WORDS.get(col, (col, ""))[1]
    if unit == "dB":
        lo, hi = FADER_RANGE.get(col, (-FADER_DB, FADER_DB))
        at = (v - lo) / (hi - lo)
    elif unit == "Hz":
        at = math.log(max(v, lo) / lo) / math.log(hi / lo)
    else:
        at = (v - lo) / (hi - lo)
    return round(max(0.0, min(1.0, at)), 4)


def fader_columns():
    """The columns the words move, in FADERS' order (one it doesn't know yet goes last)."""
    cols = word_columns()
    return [c for c in FADERS if c in cols] + [c for c in cols if c not in FADERS]


def resolve(text, stem):
    """The preset `stem` (and every rig) as tone.csv `text` resolves it -> (rig, {name: rig})."""
    rigs = t3k.load_rigs(t3k.tone_sheet(text=text))
    by = {r["name"]: r for r in rigs}
    rig = next((r for r in rigs if t3k.rig_stem(r) == stem), None)
    if rig is None:
        raise ValueError(f"no preset {stem}")
    return rig, by


class ToneCore:
    """The words on one preset, without Qt: plan a word, write it, reset, and build what's heard.
    `path`: tone.csv (t3k.TONE_CSV, patched in tests), `presets`: the live preset folder."""

    def __init__(self, path=None, presets=None):
        self._path, self._presets = path, presets

    @property
    def path(self):
        return Path(self._path or t3k.TONE_CSV)

    @property
    def presets(self):
        return Path(self._presets or t3k.PRESETS)

    def text(self):
        return self.path.read_text()

    # ---------------------------------------------------------------- what a word would do
    def plan(self, stem, word, text=None):
        """-> {"word", "cells": {col: new text}, "old": {col: old text or None}, "names", "notes",
        "text": tone.csv after it, "diff": [...] on this preset}. ValueError / TuneError / ToneError if
        it can't be made (the reason is the message)."""
        text = self.text() if text is None else text
        key, cells, names, notes = t3k.tune_cells(stem, word, 1, text, self.path)
        if not cells:
            raise t3k.TuneError("; ".join(notes) or "nothing to move here")
        new = kb.cells_text(text, key, cells, self.path.name)
        before, _ = resolve(text, stem)
        try:
            after, _ = resolve(new, stem)
        except t3k.ToneError as e:
            raise t3k.TuneError(plain_tone_error(e)) from None
        d = diff(t3k.tone_settings(before), t3k.tone_settings(after))
        if not d:
            raise t3k.TuneError("changes nothing on this sound")
        old = kb.rows(text).get(key, {})
        return {"word": t3k.vocab_word(word, dict.fromkeys(w for w, _, _ in vocab())), "stem": key, "cells": cells,
                "old": {c: old.get(c) for c in cells}, "names": names, "notes": notes, "text": new, "diff": d}

    def words(self, stem, stop=lambda: False):
        """Every word for this preset: [{word, why, does, ok, reason, diff}] (each one resolved), or None
        when stop() says a tap is waiting (a word heard first, its list after: D102 bench)."""
        text, cols = self.text(), set(word_columns())
        out = []
        for w, moves, why in vocab():
            if stop():
                return None
            row = {"word": w, "why": why, "does": does(moves), "ok": True, "reason": "", "diff": [], "to": {}}
            try:
                d = self.plan(stem, w, text)["diff"]
                row["diff"] = [x["text"] for x in d]
                # where its faders would go (D119); what follows from them (a make-up cab level, a room's mix) has none
                row["to"] = {x["col"]: fader(x["col"], x["now"]) for x in d if x["col"] in cols}
            except (t3k.TuneError, t3k.ToneError, ValueError) as e:
                row.update(ok=False, reason=str(e).splitlines()[0] if str(e) else "not here")
            out.append(row)
        return out

    def shape(self, stem, base=None, text=None):
        """The sound as faders (D119): [{col, label, name, at, a, shipped, text}], one per column the words move that this
        sound has. at: now; a: before this sitting's words (`base`, its cells then); shipped: as committed (None: unknown)."""
        text = self.text() if text is None else text

        def settings(cells=None):
            return t3k.tone_settings(resolve(kb.cells_text(text, stem, cells, self.path.name) if cells else text, stem)[0])
        now = settings()
        a = settings(base) if base else now
        try:
            ship = settings(self.shipped(stem))
        except (kb.NoHead, OSError, ValueError):
            ship = {}
        return [{"col": c, "label": SHORT_WORDS.get(c, c), "name": COLUMN_WORDS.get(c, (c, ""))[0], "at": fader(c, now[c]),
                 "a": fader(c, a.get(c)), "shipped": fader(c, ship.get(c)), "text": say_value(c, now[c])}
                for c in fader_columns() if fader(c, now.get(c)) is not None]

    # ---------------------------------------------------------------- writing
    def write(self, plan):
        """The plan's cells into tone.csv (only those). On a broken result tone.csv goes back."""
        before = self.path.read_bytes()
        try:
            kb.write_cells(plan["stem"], plan["cells"], self.path)
            t3k.load_rigs(t3k.tone_sheet(self.path))
        except BaseException:
            t3k.atomic_write(self.path, before)
            raise

    def shipped(self, stem):
        """{col: HEAD's cell text or None} for every column a word moves (kb.NoHead outside a checkout)."""
        head = kb.rows(kb.head_text(self.path)).get(stem, {})
        return {c: head.get(c) for c in word_columns()}

    def current(self, stem, text=None):
        row = kb.rows(self.text() if text is None else text).get(stem, {})
        return {c: row.get(c) for c in word_columns()}

    def reset_plan(self, stem):
        """The cells that put this preset's words back as shipped -> plan, or None if it is already."""
        text = self.text()
        ship, now = self.shipped(stem), self.current(stem, text)
        cells = {c: v for c, v in ship.items() if (now.get(c) or None) != (v or None)}
        if not cells:
            return None
        new = kb.cells_text(text, stem, cells, self.path.name)
        before, _ = resolve(text, stem)
        after, by = resolve(new, stem)
        names = [n for n in t3k.affected(stem, t3k.tone_sheet(text=new))]
        return {"word": "reset", "stem": stem, "cells": cells, "old": {c: now.get(c) for c in cells}, "names": names,
                "notes": [], "text": new, "diff": diff(t3k.tone_settings(before), t3k.tone_settings(after))}

    # ---------------------------------------------------------------- what's heard
    def build(self, stem, text=None):
        """The live files a tone.csv text makes for this preset and the presets that follow it:
        -> {name: {"bytes", "stages", "rig"}}."""
        text = self.text() if text is None else text
        sheet = t3k.tone_sheet(text=text)
        rigs = {r["name"]: r for r in t3k.load_rigs(sheet)}
        out = {}
        for name in t3k.affected(stem, sheet):
            node, stages = t3k.build_preset_and_tails(rigs[name])
            out[name] = {"bytes": t3k.dump_preset(node), "stages": stages, "rig": rigs[name]}
        return out

    def put_live(self, built):
        """Write the builds over their live files where they differ. -> (names written, names not live
        yet: no file there, `build` makes them)."""
        wrote, missing = [], []
        for name, b in built.items():
            path = self.presets / f"{t3k.preset_id(name)}.t3kpreset"
            if not path.exists():
                missing.append(name)
                continue
            if path.read_bytes() != b["bytes"]:
                t3k.atomic_write(path, b["bytes"])
                wrote.append(name)
        return wrote, missing


def plain_tone_error(e):
    """tone3000's ToneError ("tone.csv line 22 (x), column verb_db: this preset has no verb block to
    set") in a few words."""
    msg = str(e.args[0][0] if e.args and isinstance(e.args[0], list) and e.args[0] else e)
    if "no verb block" in msg:
        return "this sound has no reverb to change"
    if "out of range" in msg or "range" in msg:
        return "already at its limit"
    return msg.split(": ", 1)[-1] if ": " in msg else msg


def ab_marker():
    """While A plays, this names the preset whose live file is A's (history's folder, so tests are isolated)."""
    return history.root().parent / "tone-ab.json"


# ======================================================================== the Qt side
class ToneBridge(QObject):
    """`tone` in QML (ToneView.qml) and the phone's TONE tab (remote.py).

    playing(): the preset playing now -> {stem, name, pc, channel, toggles} or None (app.py).
    live(): (True, "") when the rig runs and may be written, else (False, why).
    port(): the rig's MIDI port. hist: the HISTORY bridge (its undo puts the cells back, then
    calls after_undo). on_rig(rig): the board plays this resolved rig now."""
    changed = Signal()
    _done = Signal(object)

    def __init__(self, playing=lambda: None, live=lambda: (False, "display only"), port=lambda: None,
                 hist=None, on_rig=lambda r: None, core=None, parent=None):
        super().__init__(parent)
        self.playing, self.live, self.port, self.hist, self.on_rig = playing, live, port, hist, on_rig
        self.core = core or ToneCore()
        self.log_path = Path(os.environ.get("TONE3000_LOG", "~/.config/TONE3000/TONE3000.log")).expanduser()
        self._lock = threading.Lock()
        self._jobs = []
        self._wake = threading.Condition(self._lock)
        self._stem = None
        self._words = []
        try:
            self._vocab = [w for w, _, _ in vocab()]  # there from the start; what each does on this sound takes a moment
        except (t3k.ToneError, OSError, ValueError):
            self._vocab = []
        self._shape = []  # the sound as faders (ToneCore.shape)
        self._base = {}  # stem -> {col: cell text}: this sitting's A (before its first word)
        self._ab = "b"
        self._built = {}  # (stem, text hash) -> build, for A/B toggles
        self._busy = ""
        self._last = {}
        self._error = ""
        self._shown = False
        self._shipped = None  # is this preset's every word cell as committed at HEAD (None: unknown)
        self.timings = []  # every word/A/B heard: its stages in ms (the D102 bench reads them)
        self._state = {}
        self._done.connect(self._on_done)
        self._poll = QTimer(self, interval=300, timeout=self.follow)
        self._worker = threading.Thread(target=self._work, daemon=True, name="tone-words")
        self._worker.start()
        self._publish()

    # ---------------------------------------------------------------- QML API
    @Property("QVariantMap", notify=changed)
    def state(self):
        return self._state

    @Property(bool, notify=changed)
    def shown(self):
        return self._shown

    @shown.setter
    def shown(self, on):
        self.setShown(on)

    @Slot(bool)
    def setShown(self, on):
        """The view (or the phone's TONE tab) is open: follow the playing preset."""
        on = bool(on)
        if on == self._shown:
            return
        self._shown = on
        if on:
            self._poll.start()
            self.follow()
        else:
            self._poll.stop()
            if self._ab == "a":
                self.ab("b")  # leaving TONE never leaves the "before" sound playing
        self._publish()

    @Slot()
    def show(self):
        self.setShown(True)

    @Slot()
    def hide(self):
        self.setShown(False)

    @Slot()
    def follow(self):
        """Pick up the playing preset: its words, resolved for it, in the background."""
        p = self.playing() or {}
        stem = p.get("stem")
        if stem != self._stem:
            if self._ab == "a" and self._stem:  # another preset now: the old one's file back to B
                self._ab = "b"
                self._queue(("ab", self._stem, "b", {"stem": self._stem}))
            self._stem, self._words, self._shape, self._shipped = stem, [], [], None
            if stem:
                self._queue(("words", stem))
            self._publish()

    @Slot(str)
    def say(self, word):
        """A word tapped: on the playing preset, heard as soon as it's written."""
        p = self.playing() or {}
        if not p.get("stem"):
            return self._fail("No sound is playing yet: pick one on the pedal first")
        ok, why = self.live()
        if not ok:
            return self._fail(f"{why}: nothing was changed")
        self._busy = word
        self._ab = "b"  # a word lands on B: its build replaces A's in the live file
        self._publish()
        self._queue(("word", p, word, time.monotonic()))

    @Slot(str)
    def ab(self, which):
        """Hear A (before this sitting's words) or B (now)."""
        p = self.playing() or {}
        stem = p.get("stem")
        if which not in ("a", "b") or not stem or (which == "a" and stem not in self._base):
            return
        ok, why = self.live()
        if not ok:
            return self._fail(f"{why}: A/B plays on the rig")
        if which == self._ab:
            return
        self._ab = which
        self._publish()
        self._queue(("ab", stem, which, p, time.monotonic()))

    @Slot()
    def toggleAB(self):
        self.ab("b" if self._ab == "a" else "a")

    @Slot()
    def reset(self):
        """Every word on this preset back as shipped (HEAD), one undoable step."""
        p = self.playing() or {}
        if not p.get("stem"):
            return
        ok, why = self.live()
        if not ok:
            return self._fail(f"{why}: nothing was changed")
        self._busy = "reset"
        self._ab = "b"
        self._publish()
        self._queue(("reset", p, time.monotonic()))

    @Slot()
    def undoLast(self):
        """The newest word or reset on this preset, undone through HISTORY (so it can be redone there)."""
        m = self._undoable(self._stem)
        if m is None or self.hist is None:
            return self._fail("Nothing to undo on this sound")
        self.hist.undo(m["id"])

    def after_undo(self, m):
        """HISTORY put a tone entry's cells back: play them (history_bridge)."""
        p = self.playing() or {}
        here = p if p.get("stem") == m.get("stem") else {"stem": m.get("stem")}
        self._queue(("replay", here, time.monotonic()))

    def recover(self):
        """A crash while A played left A's build in the live file: put tone.csv's back (at start)."""
        try:
            stem = json.loads(ab_marker().read_text()).get("stem")
        except (OSError, ValueError):
            return
        if stem:
            try:
                self.core.put_live(self.core.build(stem))
            except Exception:  # noqa: BLE001 - the next build or word writes it anyway
                return
        ab_marker().unlink(missing_ok=True)

    def shutdown(self):
        """Closing: B back in the live file if A was playing, then stop the worker."""
        if self._ab == "a" and self._stem:
            try:
                self.core.put_live(self.core.build(self._stem))
                ab_marker().unlink(missing_ok=True)
            except Exception:  # noqa: BLE001
                pass
        self._queue(None)
        self._worker.join(10)  # never let a word land after the window (or a test) is gone

    def brief(self):
        """The phone's TONE tab (remote.py): the same state."""
        return self._state

    # ---------------------------------------------------------------- the worker
    def _queue(self, job):
        """A tap (word, A/B, reset, replay) goes ahead of the words lists still waiting; a words list
        replaces one already waiting for the same preset."""
        with self._wake:
            if job is not None and job[0] == "words":
                self._jobs = [j for j in self._jobs if not (j is not None and j[0] == "words" and j[1] == job[1])]
                self._jobs.append(job)
            elif job is not None:
                i = next((k for k, j in enumerate(self._jobs) if j is not None and j[0] == "words"), len(self._jobs))
                self._jobs.insert(i, job)
            else:
                self._jobs.append(job)
            self._wake.notify()

    def _work(self):
        while True:
            with self._wake:
                self._wake.wait_for(lambda: self._jobs)
                job = self._jobs.pop(0)
            if job is None:
                return
            try:
                res = getattr(self, f"_do_{job[0]}")(*job[1:])
            except Exception as e:  # noqa: BLE001 - shown in the view, the worker carries on
                res = {"error": plain_error(e)}
            try:
                self._done.emit({"kind": job[0], **(res or {})})
            except RuntimeError:  # the window (or a test) is gone
                return

    def _do_words(self, stem):
        try:
            ship = self.core.current(stem) == self.core.shipped(stem)
        except (kb.NoHead, OSError, ValueError):
            ship = None
        shape = self._shape_now(stem)
        words = self.core.words(stem, stop=self._tap_waiting)
        if words is None:  # a tap came in: it goes first, the list after it
            self._queue(("words", stem))
            return {"stem": stem, "skip": True}
        return {"stem": stem, "words": words, "shipped": ship, "shape": shape}

    def _shape_now(self, stem):
        """The faders as tone.csv has them now; [] when they can't be read (the words still work)."""
        try:
            return self.core.shape(stem, self._base.get(stem))
        except Exception:  # noqa: BLE001 - a picture of the sound, never a reason to fail a word
            return []

    def _tap_waiting(self):
        with self._lock:
            return any(j is not None and j[0] != "words" for j in self._jobs)

    def _do_word(self, p, word, t0):
        stem = p["stem"]
        t = {"tap": t0}
        plan = self.core.plan(stem, word)
        t["planned"] = time.monotonic()
        self._base.setdefault(stem, self.core.current(stem))
        title = f"{p.get('name') or stem}: {plan['word']} (" + ", ".join(x["text"] for x in plan["diff"]) + ")"
        entry = self._record(plan, title, p)
        self.core.write(plan)
        t["written"] = time.monotonic()
        heard = self._hear(p, t)
        return {"stem": stem, "word": plan["word"], "diff": plan["diff"], "notes": plan["notes"], "entry": entry,
                "shape": self._shape_now(stem), **heard}

    def _do_reset(self, p, t0):
        stem = p["stem"]
        t = {"tap": t0}
        plan = self.core.reset_plan(stem)
        if plan is None:
            return {"stem": stem, "word": "reset", "diff": [], "say": "Already as shipped"}
        self._base.setdefault(stem, self.core.current(stem))
        title = f"{p.get('name') or stem}: tone words reset (" + ", ".join(x["text"] for x in plan["diff"]) + ")"
        entry = self._record(plan, title, p)
        self.core.write(plan)
        t["planned"] = t["written"] = time.monotonic()
        return {"stem": stem, "word": "reset", "diff": plan["diff"], "entry": entry, **self._hear(p, t), "shape": self._shape_now(stem)}

    def _do_replay(self, p, t0):
        return {"stem": p["stem"], "word": "undo", "diff": [], **self._hear(p, {"tap": t0, "planned": t0, "written": t0})}

    def _do_ab(self, stem, which, p, t0=None):
        t = {"tap": t0 or time.monotonic()}
        t["planned"] = t["written"] = time.monotonic()
        text = None
        if which == "a":
            text = kb.cells_text(self.core.text(), stem, self._base.get(stem, {}), self.core.path.name)
            ab_marker().parent.mkdir(parents=True, exist_ok=True)
            ab_marker().write_text(json.dumps({"stem": stem, "t": time.time()}))
        heard = self._hear(p, t, text)
        return {"stem": stem, "word": "A · before" if which == "a" else "B · now", "ab": which, **heard}

    def _record(self, plan, title, p):
        path = str(self.core.path.resolve())
        cells = [{"path": path, "row": plan["stem"], "col": c, "text": plan["old"].get(c)} for c in plan["cells"]]
        return history.record("tone", title, [], cells=cells, stem=plan["stem"], word=plan["word"], pc=p.get("pc"),
                              diff=[x["text"] for x in plan["diff"]])

    def _built_for(self, stem, text):
        key = (stem, hash(text))
        b = self._built.get(key)
        if b is None:
            b = self.core.build(stem, text)
            if len(self._built) > 8:
                self._built.clear()
            self._built[key] = b
        return b

    def _hear(self, p, t, text=None):
        """Build what tone.csv (or `text`) makes, write it live, and make the playing preset play it."""
        stem = p["stem"]
        built = self._built_for(stem, text if text is not None else self.core.text())
        t["built"] = time.monotonic()
        wrote, missing = self.core.put_live(built)
        t["file"] = time.monotonic()
        if text is None:
            ab_marker().unlink(missing_ok=True)  # the live file is tone.csv's (B) again
        rig = next((b["rig"] for b in built.values() if t3k.rig_stem(b["rig"]) == stem), None)
        if rig is not None and text is None:
            self.on_rig(rig)
        notes, how = [], "saved"
        if missing:
            notes.append(f"not built yet: {', '.join(missing)} (the next rig start builds it)")
        port = self.port() if p.get("pc") is not None and rig is not None else None
        if port:
            reload = rig["name"] in wrote
            # absolute values, so sending them again is harmless: the High Cut's CC (D91) and the tail
            # mix of a reverb the build moved to rigd (D25); a reload never resets either (DAW stages)
            events = turns.cc_messages(rig, "hicut.freq", p.get("channel", 0)) + self._tail_events(rig, p) + turns.fx_messages(rig, p.get("fx"))
            if reload:  # one burst: the PC, then the DAW's CCs (a reload never touches those); the
                # flipped TONE3000 toggles only after it has loaded (a PC re-applies the preset's own, D8)
                mark = self.log_path.stat().st_size if self.log_path.exists() else 0
                self._send(port, [("pc", p.get("channel", 0), p["pc"])] + events)
                t["sent"] = time.monotonic()
                loaded = self._wait_loaded(mark)
                t["loaded"] = time.monotonic()
                events = [("cc", 0, cc, 127) for cc in p.get("toggles", [])] + \
                    (turns.fx.restore_messages(p["fx"]) if p.get("fx") and qr.rig_host.RIGD else [])
                if not loaded:
                    notes.append(f"TONE3000 logged no reload in {WAIT_S:g} s")
            if events:
                self._send(port, events)
                t.setdefault("sent", time.monotonic())
            how = "reload" if reload else "cc"
        elif p.get("pc") is not None:
            notes.append("the rig isn't answering: it plays when the preset next loads")
        t["done"] = time.monotonic()
        ms = {k: round((v - t["tap"]) * 1000, 1) for k, v in t.items() if k != "tap"}
        self.timings.append({"stem": stem, "how": how, **ms})
        return {"how": how, "ms": ms, "notes": notes, "wrote": wrote}

    def _tail_events(self, rig, p):
        """A reverb the build moved to the DAW (D25): rigd's tail-mix CC, its value as built."""
        if not qr.rig_host.RIGD:
            return []
        out = []
        for knob in ("room.mix", "delay.mix", "delay2.mix"):
            for ev in turns.tail_messages(rig, knob, p.get("channel", 0)) if kb.targets(rig, knob) else []:
                if ev not in out:
                    out.append(ev)
        return out

    def _send(self, port, events):
        from .engine import midi_hex
        subprocess.run(["aseqsend", "-p", port, *[b for ev in events for b in midi_hex(ev)]], check=True, timeout=5)

    def _wait_loaded(self, mark):
        end = time.monotonic() + WAIT_S
        while time.monotonic() < end:
            time.sleep(0.005)
            if self.log_path.exists():
                with open(self.log_path, "rb") as fh:
                    fh.seek(mark)
                    if b"Loaded preset:" in fh.read():
                        return True
        return False

    # ---------------------------------------------------------------- results (Qt thread)
    def _on_done(self, r):
        kind = r.get("kind")
        if r.get("error"):
            self._busy = ""
            self._error = r["error"]
            if kind == "ab":
                self._ab = "b"
        elif kind == "words":
            if r.get("stem") == self._stem and not r.get("skip"):
                self._words, self._shipped, self._shape = r.get("words", []), r.get("shipped"), r.get("shape", [])
        else:
            self._busy = ""
            self._error = ""
            if kind in ("word", "reset", "replay", "ab"):
                self._last = {k: r.get(k) for k in ("word", "diff", "how", "ms", "notes", "say")}
            if kind in ("word", "reset", "replay") and r.get("stem") == self._stem:
                self._queue(("words", self._stem))  # what each word does from here
            if r.get("shape") and r.get("stem") == self._stem:
                self._shape = r["shape"]  # the faders land with the sound, before the words list is worked out again
            if r.get("entry") and self.hist is not None:
                self.hist.refresh()
        self._publish()

    def _fail(self, text):
        self._error = text
        self._busy = ""
        self._publish()

    def _undoable(self, stem):
        if not stem:
            return None
        return next((m for m in history.entries() if m["kind"] == "tone" and m.get("cells") and m.get("stem") == stem
                     and not m.get("undone_by") and not m.get("is_undo")), None)

    def _changes(self, stem):
        from .history_bridge import ago
        out = []
        for m in history.entries(60):
            if m["kind"] != "tone" or not m.get("cells") or m.get("stem") != stem:
                continue
            out.append({"id": m["id"], "title": m["title"].split(": ", 1)[-1], "word": m.get("word", ""),
                        "lines": m.get("diff") or [], "ago": ago(m["t"]), "undone": bool(m.get("undone_by")),
                        "isUndo": bool(m.get("is_undo"))})
            if len(out) >= 8:
                break
        return out

    def _publish(self):
        p = self.playing() or {}
        ok, why = self.live()
        stem = self._stem
        last = dict(self._last)
        if last.get("ms"):
            heard = last["ms"].get("loaded") or last["ms"].get("sent") or last["ms"].get("done")
            last["heardS"] = round((heard or 0) / 1000, 2)
        self._state = {
            "stem": stem or "", "name": p.get("name", "") if p.get("stem") == stem else "", "pc": p.get("pc"),
            "live": ok, "why": "" if ok else why, "shown": self._shown,
            "vocab": self._vocab, "words": self._words, "shape": self._shape, "busy": self._busy, "error": self._error, "last": last,
            "ab": {"ok": bool(stem and stem in self._base), "on": self._ab},
            "shipped": self._shipped, "changes": self._changes(stem) if stem else [],
            "canUndo": self._undoable(stem) is not None,
        }
        self.changed.emit()


def plain_error(e):
    if isinstance(e, t3k.ToneError):
        return plain_tone_error(e)
    if isinstance(e, kb.NoHead):
        return "no shipped version to go back to (not a git checkout)"
    if isinstance(e, subprocess.CalledProcessError):
        return "the rig's MIDI port didn't take it"
    return str(e) or type(e).__name__
