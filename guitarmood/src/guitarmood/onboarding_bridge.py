"""The GET STARTED panel's bridge (experiments D70): onboarding.steps() for QML, re-read every few
seconds (faster while the panel is open), and the chip's one flag."""

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from . import onboarding

OPEN_MS, CLOSED_MS = 3000, 20000


class GetStarted(QObject):
    changed = Signal()

    def __init__(self, paths=None, phones=lambda: 0, parent=None):
        """paths: onboarding.Paths (None = the real ones); phones: () -> phones on the remote now."""
        super().__init__(parent)
        self.paths, self.phones = paths, phones
        self._rows, self._sum, self._dismissed = [], {"done": 0, "total": 0, "complete": False}, False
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
        if (rows, summ, dis) != (self._rows, self._sum, self._dismissed):
            self._rows, self._sum, self._dismissed = rows, summ, dis
            self.changed.emit()

    @Slot(bool)
    def setOpen(self, is_open):
        self._timer.setInterval(OPEN_MS if is_open else CLOSED_MS)
        if is_open:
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
