"""The PROGRESS panel's bridge (experiments D72): progress.summary() for QML, re-read only when the
pass log or its rescores changed (size and mtime; the reading is incremental), and the old-rule passes
scored again in the background while GuitarMood runs the rig and Practice is idle.

Rescoring is Practice's own quiet scorer (practice_coach.default_scorer: one math thread, idle
priority, D66), one pass at a time on a worker thread, never the UI's. It waits while Practice loops,
scores a pass or records a Take, and never runs without a router of GuitarMood's own: an offscreen
render or GUITARMOOD_NO_RIG only reads. GUITARMOOD_RESCORE=0 turns it off.
"""

import os
import threading
from datetime import date
from pathlib import Path

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from .board import qr  # noqa: F401 - puts the rig repo on sys.path

import plan as plans  # noqa: E402
import practice  # noqa: E402
import practice_coach  # noqa: E402
import progress  # noqa: E402

OPEN_MS, CLOSED_MS = 2000, 30000  # re-read the log (a stat when nothing changed)
RESCORE_FIRST_MS, RESCORE_MS = 30000, 120000  # look for old-rule passes to score again


class Progress(QObject):
    changed = Signal()
    _done = Signal()

    def __init__(self, log_path=None, router=lambda: None, scorer=None, parent=None):
        """router: () -> the fcb_router.Router GuitarMood runs, or None (no rescoring without one)."""
        super().__init__(parent)
        self.log_path = Path(log_path or practice.SECTION.with_name("practice-log.jsonl"))
        self.router = router
        self.scorer = scorer or practice_coach.default_scorer
        self._data, self._stamp = {}, None
        self._rescoring, self._worker = "", None
        self._done.connect(self._after_rescore)
        self._timer = QTimer(self, interval=CLOSED_MS, timeout=self.refresh)
        self._timer.start()
        self._rescorer = QTimer(self, interval=RESCORE_MS, timeout=self.rescore)
        if os.environ.get("GUITARMOOD_RESCORE", "1") != "0":
            QTimer.singleShot(RESCORE_FIRST_MS, self.rescore)
            self._rescorer.start()
        self.refresh()

    # ---------------------------------------------------------------- reading
    @Slot()
    def refresh(self):
        ps = progress.passes(self.log_path)
        today = date.today()
        stamp = (progress.reader(self.log_path).version, progress.reader(progress.rescore_path(self.log_path)).version,
                 today, self._rescoring)
        if stamp == self._stamp:
            return
        self._stamp = stamp
        try:  # old-rule passes whose DI is still kept (Practice prunes them only as it logs a new pass)
            waiting = len(progress.pending(self.log_path))
        except OSError:
            waiting = 0
        self._data = {**progress.summary(ps, today), "rescoring": self._rescoring, "waiting": waiting,
                      "guards": [g for g in plans.guard_lines(ps, today) if g["kind"] != "rest"]}  # load jumps (D104)
        self.changed.emit()

    @Slot(bool)
    def setOpen(self, is_open):
        self._timer.setInterval(OPEN_MS if is_open else CLOSED_MS)
        if is_open:
            self.refresh()

    @Property("QVariantMap", notify=changed)
    def data(self):
        return self._data

    # ---------------------------------------------------------------- old-rule passes, scored again
    def busy(self):
        """True while the owner is playing through Practice, or there's no rig of ours to ask."""
        r = self.router()
        if r is None:
            return True
        pr = getattr(r, "practice", None)
        if pr is None:
            return False
        scoring = getattr(pr, "_scoring", None)
        return bool(pr.on or pr.recording() or (scoring is not None and scoring.locked()))

    @Slot()
    def rescore(self):
        """Start the background rescoring if there's anything to score and nothing is playing."""
        if self._worker is not None and self._worker.is_alive():
            return
        if self.busy():
            return
        try:
            todo = len(progress.pending(self.log_path))
        except OSError:
            return
        if not todo:
            return
        self._rescoring = f"Scoring {todo} older {'pass' if todo == 1 else 'passes'} again under today's rule…"
        self.refresh()
        self._worker = threading.Thread(target=self._run, daemon=True, name="progress-rescore")
        self._worker.start()

    def _run(self):
        try:
            progress.rescore(self.log_path, self.scorer, busy=self.busy,
                             section_path=self.log_path.with_name("section.json"))
        finally:
            self._done.emit()  # queued onto the Qt thread

    def _after_rescore(self):
        self._rescoring = ""
        self.refresh()

    @Slot()
    def shutdown(self):
        self._timer.stop()
        self._rescorer.stop()
