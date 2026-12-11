"""GuitarMood's NOTES view: the current Section's guitar part as a seven-string tab (notes.py,
experiments D61), its bars and loop, and a playhead on Practice's player.

notes.py's transcription needs basic-pitch, which lives in its own uv environment: the first time
a song is opened, `uv run notes.py transcribe` runs (off the UI thread, nice 19) and the view
fills in when it's done. Reading the cache and fingering it are plain Python, done here.
"""

import re
import subprocess
import threading
from pathlib import Path

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from .board import qr  # noqa: F401 - puts the rig repo on sys.path

import notes  # noqa: E402
import practice  # noqa: E402

ROOT = Path(notes.__file__).resolve().parent
LEAD = 1.0  # s shown before the Section's first note


def default_part(section):
    """A solo's or a lead's rhythm part under it isn't what you're learning: show its top line."""
    return "top" if re.search(r"\b(solo|lead)", section.get("name", ""), re.I) else "all"


MARK_NEAR = 0.05  # s: a tab note this close to a missed note of the scorer's is marked (two transcriptions, D61)


def section_view(section, coach, part="all"):
    """The view's data for one Section: notes (or None), bars and loop, and the weak spots (D71):
    the worst bars' levels and the notes missed in at least half of the last passes, plain values."""
    sn = notes.section_notes(section, lead=LEAD, part=part)
    bars = list(coach.get("bars") or [])
    loop = coach.get("loop")
    span = None
    if loop and bars:
        i, j = int(loop[0]), int(loop[1])
        if 0 <= i <= j < len(bars):
            span = [bars[i], bars[j + 1] if j + 1 < len(bars) else float(section["end"])]
    weak = coach.get("weak") or {}
    marks = sorted(float(m["t"]) for m in weak.get("marks") or [])
    tab = sn["notes"] if sn else None
    if tab is not None:
        tab = [{**x, "missed": any(abs(x["t"] - t) <= MARK_NEAR for t in marks)} for x in tab]
    levels = {b["bar"]: b["level"] for b in weak.get("bars") or [] if b.get("ready")}
    return {"id": section.get("id", ""), "name": section.get("name", ""),
            "from": float(section.get("first_note", section["cue"])) - LEAD, "to": float(section["end"]),
            "first_note": float(section.get("first_note", section["cue"])),
            "notes": tab, "bars": bars, "loop": span, "speed": coach.get("speed") or 0,
            "marks": marks, "weak": [{"bar": b, "level": levels[b], "rank": k + 1} for k, b in enumerate(weak.get("top") or [])
                                     if b in levels], "weak_passes": weak.get("passes") or 0}


class Notes(QObject):
    changed = Signal()
    posChanged = Signal()
    _done = Signal(str, str)  # song id, error ("" = transcribed)

    def __init__(self, position=None, parent=None):
        """position: () -> Practice's player position in the Record (s), or None when it isn't playing."""
        super().__init__(parent)
        self.position = position or (lambda: None)
        self._state = {"section": None, "status": "", "busy": False, "part": "all"}
        self._parts = {}  # Section id -> the part picked for it this session
        self._pos = -1.0
        self._running = set()
        self._clock = QTimer(self, interval=33, timeout=self._tick)
        self._done.connect(self._transcribed)

    @Property("QVariantMap", notify=changed)
    def state(self):
        return self._state

    @Property(float, notify=posChanged)
    def pos(self):
        return self._pos

    def _set(self, **kw):
        self._state = {**self._state, **kw}
        self.changed.emit()

    @Slot()
    def open(self):
        self.refresh()
        self._clock.start()

    @Slot()
    def close(self):
        self._clock.stop()

    @Slot()
    def refresh(self):
        """Read the current Section again (the SHORTS panel or SW5 may have moved on)."""
        try:
            s = practice.load_section(practice.SECTION)
        except practice.SectionError:
            self._set(section=None, status="No Section yet: make one in the STUDIO")
            return
        cur = practice.current_id(s)
        s = {**s, "id": cur or ""}
        try:
            coach = practice.coach_status()
        except Exception:  # noqa: BLE001 - the notes show without bars
            coach = {}
        part = self._parts.get(s["id"]) or default_part(s)
        view = section_view(s, coach, part)
        song = notes.song_of(s)
        status = ""
        if view["notes"] is None:
            if not (notes.studio.stems_dir(song) / "guitar.flac").is_file():
                status = "No guitar stem for this song yet: its Backing (STUDIO) makes one"
            else:
                status = "Transcribing the guitar part (the first time also installs the note model: a few minutes)"
                self._transcribe(song)
        self._set(section=view, status=status, busy=song in self._running, part=part)

    @Slot(str)
    def setPart(self, part):
        """"all" or "top" (the top line), for the current Section."""
        sec = self._state.get("section") or {}
        if part in ("all", "top") and sec:
            self._parts[sec.get("id", "")] = part
            self.refresh()

    def follow(self):
        """The current Section, Practice's speed or its bars changed: read them again if open."""
        if self._clock.isActive():
            self.refresh()

    def _transcribe(self, song):
        if song in self._running:
            return
        self._running.add(song)

        def run():
            out = subprocess.run(["nice", "-n", "19", "uv", "run", "--quiet", str(ROOT / "notes.py"), "transcribe", song],
                                 capture_output=True, text=True, timeout=1800)
            err = ""
            if out.returncode != 0:
                lines = [x for x in (out.stderr or "").strip().splitlines() if "WARNING" not in x and "Warning" not in x]
                err = lines[-1] if lines else "notes.py failed"
            self._done.emit(song, err)
        threading.Thread(target=run, daemon=True, name="notes-transcribe").start()

    def _transcribed(self, song, err):
        self._running.discard(song)
        if err:
            self._set(status=f"Couldn't transcribe it: {err}", busy=False)
            return
        self.refresh()

    def _tick(self):
        try:
            p = self.position()
        except Exception:  # noqa: BLE001 - the player is coming or going
            p = None
        p = -1.0 if p is None else float(p)
        if abs(p - self._pos) > 1e-4:
            self._pos = p
            self.posChanged.emit()
