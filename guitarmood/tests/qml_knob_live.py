"""Run by test_turns in its own process (offscreen): Pedalboard.qml's knobs while they turn (D97).
A drag on the High Cut's FREQ over ~0.5 s, then a release; a wheel flick on the delay's MIX. Prints
{"calls": [...], "previews": [[t_ms, knob, value]...], "release_ms": t, "release_end_ms": t, "wheel_ms": t,
"settle_350_ms": t} as JSON, the times from the harness's own clock. The hand holds still 60 ms (two
throttle intervals) before letting go, and a 350 ms timer started with the wheel marks when a knob that
doesn't reload would have been kept: timers fire in deadline order however late a loaded machine runs
them, so what the test checks doesn't hang on the machine being idle (D98)."""

import json
import os
import sys
import time
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"  # forced: a desktop session exports its own

from PySide6.QtCore import QObject, QPoint, QPointF, Property, QTimer, QUrl, Signal, Slot, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication, QWheelEvent  # noqa: E402
from PySide6.QtQuick import QQuickView  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from guitarmood import gear, theme  # noqa: E402

T0 = time.monotonic()


def ms():
    return round((time.monotonic() - T0) * 1000, 1)


class FakeRig(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.calls, self.previews = [], []

    @Property("QVariantMap", notify=changed)
    def status(self):
        return {"knob": {}}

    @Slot(str, float)
    def setKnob(self, knob, value):
        self.calls.append([ms(), knob, round(value, 4)])

    @Slot(str, float)
    def previewKnob(self, knob, value):
        self.previews.append([ms(), knob, round(value, 4)])

    @Slot("QVariantList")
    def resetKnobs(self, knobs):
        self.calls.append([ms(), "reset", list(knobs)])

    @Slot(int)
    def pressSwitch(self, sw):
        pass


app = QGuiApplication(sys.argv)
rig = FakeRig()
view = QQuickView()
view.setResizeMode(QQuickView.SizeRootObjectToView)
view.rootContext().setContextProperty("rig", rig)
delay = {"role": "echo", "name": "Delay", "label": "", "detail": "", "on": True, "daw": False, "sw": 8,
         "gear": gear.describe({"role": "echo", "_block": {"role": "echo", "type": "echo", "delay_ms": 300,
                                                            "feedback": 0.3, "mix": 0.12}})}
hicut = {"role": "hicut", "name": "High Cut", "label": "", "detail": "", "on": True, "daw": True, "sw": 0,
         "gear": gear.describe({"role": "hicut", "_block": {}}, daw_settings={"hz": 7000.0})}
view.setInitialProperties({"chain": [delay, hicut], "c": theme.palette(), "u": 1.0, "fontFamily": "monospace"})
view.setSource(QUrl.fromLocalFile(str(Path(__file__).parents[1] / "src/guitarmood/qml/Pedalboard.qml")))
if view.status() != QQuickView.Ready:
    sys.exit("\n".join(e.toString() for e in view.errors()))
view.resize(1000, 220)
view.show()
QTest.qWaitForWindowExposed(view)
out = {}


def find(item, name):
    if item.objectName() == name:
        return item
    return next((hit for c in item.childItems() if (hit := find(c, name))), None)


def centre(name):
    k = find(view.rootObject(), name)
    return k.mapToScene(QPointF(k.width() / 2, k.width() / 2)).toPoint()


def drag():
    """Up 60 px in 20 steps of 3 px, one every 25 ms: 0.2 notch per px = 12 notches = +2400 Hz."""
    c = centre("knob-hicut.freq")
    QTest.mousePress(view, Qt.LeftButton, Qt.NoModifier, c)
    steps = iter(range(1, 21))

    def step():
        i = next(steps, None)
        if i is None:
            out["release_ms"] = ms()
            QTest.mouseRelease(view, Qt.LeftButton, Qt.NoModifier, QPoint(c.x(), c.y() - 60))
            out["release_end_ms"] = ms()
            QTimer.singleShot(400, wheel)
            return
        QTest.mouseMove(view, QPoint(c.x(), c.y() - 3 * i))
        QTimer.singleShot(60 if i == 20 else 25, step)  # still for a moment before the release
    QTimer.singleShot(25, step)


def wheel():
    c = QPointF(centre("knob-delay.mix"))
    out["wheel_ms"] = ms()
    QTimer.singleShot(350, lambda: out.setdefault("settle_350_ms", ms()))
    for _ in range(2):
        ev = QWheelEvent(c, view.mapToGlobal(c.toPoint()), QPoint(), QPoint(0, 120),
                         Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
        QGuiApplication.sendEvent(view, ev)
    QTimer.singleShot(600, done)


def done():
    print(json.dumps({"calls": rig.calls, "previews": rig.previews, **out}))
    app.exit(0)


QTimer.singleShot(300, drag)
app.exec()
