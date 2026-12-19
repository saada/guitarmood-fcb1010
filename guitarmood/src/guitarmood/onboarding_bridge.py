"""SETUP's bridge (experiments D70, one checklist since the doctor and setup rethink): onboarding.steps()
for QML, re-read every few seconds (faster while the panel is open), and the owner's flags: the chip
hidden, the steps skipped, SETUP seen (the first run lands there)."""

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from . import onboarding

OPEN_MS, CLOSED_MS = 3000, 20000


class GetStarted(QObject):
    changed = Signal()

    def __init__(self, paths=None, phones=lambda: 0, parent=None):
        """paths: onboarding.Paths (None = the real ones); phones: () -> phones on the remote now."""
        super().__init__(parent)
        self.paths, self.phones = paths, phones
        self._rows, self._sum, self._dismissed = [], {"done": 0, "total": 0, "complete": False, "skipped": 0}, False
        self._first = False
        self._timer = QTimer(self, interval=CLOSED_MS, timeout=self.refresh)
        self._timer.start()
        self.refresh()

    @Slot()
    def refresh(self):
        try:
            clients = int(self.phones() or 0)
        except Exception:  # noqa: BLE001 - the remote's state is a nicety here
            clients = 0
        rows = onboarding.steps(self.paths or onboarding.Paths.default(), live_clients=clients)
        summ, dis = onboarding.summary(rows), onboarding.dismissed(self.paths)
        first = onboarding.first_run(rows, self.paths)
        if (rows, summ, dis, first) != (self._rows, self._sum, self._dismissed, self._first):
            self._rows, self._sum, self._dismissed, self._first = rows, summ, dis, first
            self.changed.emit()

    @Slot(bool)
    def setOpen(self, is_open):
        self._timer.setInterval(OPEN_MS if is_open else CLOSED_MS)
        if is_open:
            onboarding.set_seen(self.paths)  # shown once: the first run never lands here again
            self.refresh()

    @Property(bool, notify=changed)
    def firstRun(self):
        """A new install that never saw SETUP: app.py opens it at start."""
        return self._first

    @Property(int, notify=changed)
    def skipped(self):
        return self._sum.get("skipped", 0)

    @Property("QVariantList", constant=True)
    def groups(self):
        return [{"id": k, "title": v} for k, v in onboarding.GROUPS.items()]

    @Slot(str, bool)
    def setSkipped(self, step_id, on):
        onboarding.set_skipped(step_id, on, self.paths)
        self.refresh()

    @Property("QVariantList", notify=changed)
    def steps(self):
        return self._rows

    @Property("QVariantList", constant=True)
    def goodToKnow(self):
        return onboarding.GOOD_TO_KNOW

    @Property(int, notify=changed)
    def done(self):
        return self._sum["done"]

    @Property(int, notify=changed)
    def total(self):
        return self._sum["total"]

    @Property(bool, notify=changed)
    def complete(self):
        return self._sum["complete"]

    @Property(bool, notify=changed)
    def dismissed(self):
        return self._dismissed

    @Property(bool, notify=changed)
    def chip(self):
        """The footer's GET STARTED chip: until every required step is done, unless hidden."""
        return not self._sum["complete"] and not self._dismissed

    @Slot(bool)
    def setDismissed(self, on):
        onboarding.set_dismissed(on, self.paths)
        self.refresh()
