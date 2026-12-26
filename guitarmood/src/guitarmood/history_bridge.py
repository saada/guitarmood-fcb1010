"""The HISTORY panel's bridge (experiments D69): every edit GuitarMood made, newest first, each
one undoable. Sections, guitar profiles and tab corrections (D78) are files put back in place (history.py); a VIBE install
is a revert PR, merged, then the same restart as an install. A pedalboard knob turned or reset (D92) is
its tone.csv cells put back, then played live (`after_knob`, which gets the entry), and so is a TONE word
("tone" with cells, D102: `after_tone`)."""

import threading
import time

from PySide6.QtCore import Property, QObject, Signal, Slot

from . import vibe
from .board import qr  # noqa: F401 - puts the rig repo on sys.path

import history  # noqa: E402

KIND_LABEL = {"section": "SECTION", "guitar": "GUITAR", "tone": "TONE", "tab": "TAB", "knob": "KNOB"}


def ago(t, now=None):
    s = max(0, int((now or time.time()) - t))
    if s < 60:
        return "just now"
    if s < 3600:
        return f"{s // 60} min ago"
    if s < 86400:
        return f"{s // 3600} h ago"
    return f"{s // 86400} d ago"


class History(QObject):
    changed = Signal()
    said = Signal(str)  # what an undo did, for the toast when the panel is closed
    _done = Signal(object)

    def __init__(self, after_sections=lambda: None, after_guitars=lambda: None, restart=lambda: None,
                 after_knob=lambda m: None, after_tone=lambda m: None):
        super().__init__()
        self.after = {"section": after_sections, "guitar": after_guitars}
        self.after_knob = after_knob  # an undone knob turn or reset: play the cells put back (gets the entry)
        self.after_tone = after_tone  # an undone TONE word or reset (D102): the same, through tone_bridge
        self.restart = restart  # an undone install: close the rig, update the checkout, start again
        self._rows, self._busy, self._message = [], "", ""
        self._done.connect(self._on_done)
        self.refresh()

    def _row(self, m, now):
        undone = bool(m.get("undone_by"))
        return {"id": m["id"], "kind": m["kind"], "label": KIND_LABEL.get(m["kind"], m["kind"].upper()),
                "title": m["title"], "when": time.strftime("%a %H:%M", time.localtime(m["t"])), "ago": ago(m["t"], now),
                "undone": undone, "isUndo": bool(m.get("is_undo")),
                "action": "" if undone else ("Redo" if m.get("is_undo") else "Undo"),
                "pr": str(m.get("pr") or ""),
                "restarts": not history.cell_or_file(m)}  # only a VIBE install; a TONE word goes back live

    @Slot()
    def refresh(self):
        now = time.time()
        self._rows = [self._row(m, now) for m in history.entries()]
        self.changed.emit()

    @Property("QVariantList", notify=changed)
    def entries(self):
        return self._rows

    @Property(str, notify=changed)
    def busy(self):
        return self._busy

    @Property(str, notify=changed)
    def message(self):
        return self._message

    @Property(str, notify=changed)
    def undoTitle(self):
        m = history.last_undoable()
        return m["title"] if m else ""

    @Property(str, notify=changed)
    def redoTitle(self):
        m = history.last_redoable()
        return m["title"].removeprefix("Undo: ") if m else ""

    def _say(self, text, busy=""):
        self._message, self._busy = text, busy
        self.refresh()
        if text or busy:
            self.said.emit(text or busy)

    @Slot(str)
    def undo(self, entry_id):
        if self._busy:
            return
        m = history.get(entry_id)
        if not m:
            return self._say("That entry is gone.")
        if not history.cell_or_file(m):  # a VIBE install
            self._say("", "undoing the install: a revert PR, merged…")

            def run():
                try:
                    vibe.revert_install(entry_id)
                except Exception as e:  # noqa: BLE001 - shown in the panel
                    return self._done.emit({"error": f"{e}"})
                self._done.emit({"restart": True})
            threading.Thread(target=run, daemon=True, name="history-revert").start()
            return
        try:
            history.undo_files(entry_id)
        except (OSError, ValueError) as e:
            return self._say(f"Couldn't undo: {e}")
        if m["kind"] == "knob":
            self.after_knob(m)
        elif m["kind"] == "tone":
            self.after_tone(m)
        else:
            self.after.get(m["kind"], lambda: None)()
        verb = "Redone" if m.get("is_undo") else "Undone"
        self._say(f"{verb}: {m['title'].removeprefix('Undo: ')}")

    def _on_done(self, r):
        if r.get("error"):
            return self._say(f"Couldn't undo the install: {r['error']}")
        self._say("Undone. Restarting the rig on the previous presets…", "restarting…")
        self.restart()

    @Slot()
    def undoLast(self):
        m = history.last_undoable()
        if m:
            self.undo(m["id"])
        else:
            self._say("Nothing to undo.")

    @Slot()
    def redoLast(self):
        m = history.last_redoable()
        if m:
            self.undo(m["id"])
        else:
            self._say("Nothing to redo.")
