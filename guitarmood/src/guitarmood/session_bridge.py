"""DONE FOR TODAY's bridge (experiments D104): stop the rig, keep GuitarMood open while the queue
(Backings, renders and their QC) finishes with its progress on screen, then the session recap. Starting
to play again (a pedal press, or PLAY AGAIN) brings the rig back; the queue pauses again by itself.

Phases (state.phase):
  idle       nothing shown
  arming     the pedal gesture (session.Gesture: the tuner tapped 3 times in 2 s) counts down ARM_S s;
             any other press, or KEEP PLAYING, cancels it; STOP NOW skips the wait
  stopping   the rig is closing (Engine.stop, off the UI thread)
  finishing  the rig is off; the queue's jobs run, with progress (polled every POLL_MS)
  recap      every job done: the recap (session.recap), UPLOAD (PRIVATE) per Short ready
  starting   PLAY AGAIN or a press: the rig is coming back; idle once it's live

While the rig is off, a light `aseqdump` on the FCB's port (nothing else reads it then) turns the
first switch press into PLAY AGAIN, and a preset switch (SW1-5 of banks 0-7) is pressed again once
the rig is live, so the first note sounds like the switch said. GUITARMOOD_NO_RIG never watches.
"""

import json
import os
import subprocess
import threading
import time
from datetime import date
from pathlib import Path

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from . import session as sess
from .board import qr
from .state import parse

import practice  # noqa: E402
import render  # noqa: E402
import studio  # noqa: E402

POLL_MS = 1000


def queue_jobs():
    """studio.jobs(), or GUITARMOOD_SESSION_JOBS's JSON list (the layout audit's SIMULATED queue)."""
    if path := os.environ.get("GUITARMOOD_SESSION_JOBS"):
        try:
            return json.loads(Path(path).read_text())
        except (OSError, ValueError):
            return []
    return studio.jobs()


class Session(QObject):
    changed = Signal()
    _stopped = Signal()
    _woke = Signal(int, int)
    _recapped = Signal(object)

    def __init__(self, stop_rig, start_rig, before_stop=lambda: None, engine_status=lambda: {}, no_rig=False,
                 log_path=None, plan_played=lambda: None, parent=None):
        """stop_rig(): blocking, closes the rig (Engine.stop, off the UI thread); start_rig(press): brings
        it back, then presses (bank, sw) once live if given; before_stop(): the UI's own part (the tuner
        off, a calibration cancelled); engine_status(): rig.status; plan_played(): today's plan minutes."""
        super().__init__(parent)
        self.stop_rig, self.start_rig, self.before_stop = stop_rig, start_rig, before_stop
        self.engine_status, self.no_rig, self.plan_played = engine_status, no_rig, plan_played
        self.log_path = log_path
        self.gesture = sess.Gesture()
        self._state = {"phase": "idle", "countdown": 0, "jobs": [], "active": 0, "progress": 1.0, "recap": None,
                       "since": 0.0, "finished_s": None, "message": "", "how": ""}
        self._t0 = None
        self._watch = None
        self._poll = QTimer(self, interval=POLL_MS, timeout=self._tick)
        self._arm = QTimer(self, interval=1000, timeout=self._count)
        self._stopped.connect(self._after_stop)
        self._woke.connect(self._wake_press)
        self._recapped.connect(self._show_recap)

    @Property("QVariantMap", notify=changed)
    def state(self):
        return self._state

    def _set(self, **kw):
        self._state = {**self._state, **kw}
        self.changed.emit()

    # ---------------------------------------------------------------- the pedal
    def tuner_tapped(self, now=None):
        """SW10 toggled the tuner (app.Bridge, on the UI thread). Three taps in two seconds arm it."""
        if self._state["phase"] != "idle":
            return
        if self.gesture.tap(now):
            self._set(phase="arming", countdown=sess.ARM_S, how="pedal", message="")
            self._arm.start()

    def pressed(self):
        """Any FCB press: it cancels the countdown (the tuner taps themselves come before it arms)."""
        if self._state["phase"] == "arming":
            self.cancel()

    def _count(self):
        n = self._state["countdown"] - 1
        if n <= 0:
            self._arm.stop()
            self.done("pedal")
        else:
            self._set(countdown=n)

    @Slot()
    def cancel(self):
        self._arm.stop()
        self.gesture.reset()
        if self._state["phase"] == "arming":
            self._set(phase="idle", countdown=0, message="")

    # ---------------------------------------------------------------- done for today
    @Slot()
    def stopNow(self):
        self.done("button")

    @Slot(str)
    def done(self, how="button"):
        """Stop the rig, keep the app: the queue runs, then the recap."""
        if self._state["phase"] not in ("idle", "arming"):
            return
        self._arm.stop()
        self._t0 = time.monotonic()
        self._set(phase="stopping", since=time.time(), finished_s=None, countdown=0, recap=None, how=how,
                  message="Closing the rig…")
        self.before_stop()

        def run():
            try:
                self.stop_rig()
            finally:
                self._stopped.emit()
        threading.Thread(target=run, daemon=True, name="session-stop").start()

    def _after_stop(self):
        try:  # a worker waiting for the rig looks now, and one is started if jobs wait with none alive (D104)
            if any(j.get("state") in sess.ACTIVE for j in queue_jobs()) and not os.environ.get("GUITARMOOD_SESSION_JOBS"):
                studio.ensure_worker()
            studio.wake()
        except OSError:
            pass
        self._set(phase="finishing", message="")
        self._watch_pedal()
        self._poll.start()
        self.refreshRecap()  # today's practice shows at once; the Shorts fill in as the queue finishes
        self._tick()

    def _tick(self):
        try:
            jv = sess.jobs_view(queue_jobs(), self._state["since"], studio)
        except OSError as e:
            jv = {"jobs": [], "active": 0, "progress": 1.0}
            self._set(message=f"Queue: {e}")
        self._set(**jv)
        if self._state["phase"] == "finishing" and not jv["active"] and self._state["finished_s"] is None:
            self._set(finished_s=round(time.monotonic() - self._t0, 2) if self._t0 else 0.0)
            self.refreshRecap()
        elif self._state["phase"] == "recap" and jv["active"]:
            self._set(phase="finishing", finished_s=None)  # a render asked for from the recap: its progress
            self._poll.setInterval(POLL_MS)

    @Slot()
    def refreshRecap(self):
        """Build the recap off the UI thread (it reads the log, the Takes and tomorrow's plan)."""
        def run():
            try:
                today = date.today()
                path = practice.SECTION
                tm = practice.today_plan(path, sess.tomorrow(today))
                r = sess.recap(self.log_path or path.with_name("practice-log.jsonl"), today, render.takes(), tm,
                               self.plan_played())
            except Exception as e:  # noqa: BLE001 - the recap says so; the rest of the view stays
                r = {"head": f"No recap: {type(e).__name__}: {e}", "sections": [], "gains": [], "ready": [], "gap": [],
                     "guards": [], "tomorrow": None, "minutes": 0, "passes": 0, "clean": 0, "takes": 0, "kept": 0, "streak": 0}
            self._recapped.emit(r)
        threading.Thread(target=run, daemon=True, name="session-recap").start()

    def _show_recap(self, r):
        if self._state["phase"] not in ("finishing", "recap"):
            return
        if self._state["phase"] == "finishing" and self._state["finished_s"] is not None:
            self._set(phase="recap", recap=r)
            self._poll.setInterval(3000)  # a render asked for from the recap still shows its progress
        else:
            self._set(recap=r)

    # ---------------------------------------------------------------- back to playing
    @Slot()
    def playAgain(self):
        self._again(None)

    def _wake_press(self, bank, sw):
        self._again((bank, sw) if bank >= 0 else None)

    def _again(self, press):
        if self._state["phase"] not in ("finishing", "recap"):
            return
        self._stop_watch()
        self._poll.stop()
        self._poll.setInterval(POLL_MS)
        self._set(phase="starting", message="The rig is starting: the queue pauses while you play")
        self.start_rig(press)

    def engine_changed(self):
        """rig.status moved (app.Bridge): back to idle once the rig is live again."""
        st = self.engine_status() or {}
        if self._state["phase"] == "starting" and st.get("engine") in ("live", "demo"):
            self._set(phase="idle", message="")
        elif self._state["phase"] == "starting" and st.get("engine") == "error":
            self._set(message=st.get("detail") or "The rig didn't start")

    # ---------------------------------------------------------------- the pedal while the rig is off
    def _watch_pedal(self):
        if self.no_rig or os.environ.get("GUITARMOOD_SESSION_NO_WATCH"):
            return
        try:
            proc = subprocess.Popen(["aseqdump", "-p", qr.FCB[0]], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                    text=True)
        except OSError:
            return
        self._watch = proc

        def run():
            decode = qr.fcb_router.decode
            for line in proc.stdout:
                ev = parse(line)
                addr = decode(ev) if ev else None
                if addr is None:
                    continue  # a pedal rocked, a stray message: not a press
                bank, sw = addr
                replay = sw <= 5 and bank not in qr.fcb_router.PRACTICE_BANKS
                self._woke.emit(bank if replay else -1, sw if replay else -1)
                return
        threading.Thread(target=run, daemon=True, name="session-pedal").start()

    def _stop_watch(self):
        p, self._watch = self._watch, None
        if p is not None and p.poll() is None:
            p.terminate()
            try:
                p.wait(2)
            except subprocess.TimeoutExpired:
                p.kill()

    @Slot()
    def shutdown(self):
        self._arm.stop()
        self._poll.stop()
        self._stop_watch()
