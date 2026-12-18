"""Run by test_mixes in its own process (a QGuiApplication, offscreen): Pedalboard.qml with a
delay whose MIX knob turns. Prints the rig.setMix calls as JSON lines."""

import json
import sys
from pathlib import Path

from PySide6.QtCore import QObject, QPoint, QPointF, Property, QTimer, QUrl, Signal, Slot, Qt
from PySide6.QtGui import QGuiApplication, QWheelEvent
from PySide6.QtQuick import QQuickView

from guitarmood import gear, theme


class FakeRig(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.calls = []

    @Property("QVariantMap", notify=changed)
    def status(self):
        return {"mix": {}}

    @Slot(str, float)
    def setMix(self, role, mix):
        self.calls.append((role, round(mix, 4)))

    @Slot(int)
    def pressSwitch(self, sw):
        self.calls.append(("press", sw))


app = QGuiApplication(sys.argv)
rig = FakeRig()
view = QQuickView()
view.setResizeMode(QQuickView.SizeRootObjectToView)
view.rootContext().setContextProperty("rig", rig)
delay = {"role": "echo", "name": "Delay", "label": "", "detail": "", "on": True, "daw": False, "sw": 8,
         "gear": gear.describe({"role": "echo", "_block": {"role": "echo", "type": "echo", "delay_ms": 300,
                                                            "feedback": 0.3, "mix": 0.12}})}
view.setInitialProperties({"chain": [delay], "c": theme.palette(), "u": 1.0, "fontFamily": "monospace"})
view.setSource(QUrl.fromLocalFile(str(Path(__file__).parents[1] / "src/guitarmood/qml/Pedalboard.qml")))
if view.status() != QQuickView.Ready:
    sys.exit("\n".join(e.toString() for e in view.errors()))
view.resize(600, 220)
view.show()
from PySide6.QtTest import QTest  # noqa: E402
QTest.qWaitForWindowExposed(view)


def find(item, name):
    if item.objectName() == name:
        return item
    return next((hit for c in item.childItems() if (hit := find(c, name))), None)


def turn():
    knob = find(view.rootObject(), "mix-echo")
    if knob is None:
        print("no MIX knob", file=sys.stderr)
        app.exit(1)
        return
    centre = knob.mapToScene(QPointF(knob.width() / 2, knob.width() / 2))
    QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(int(centre.x()), 100))  # the pedal's body: a stomp
    for _ in range(3):  # three notches up: +3 %
        ev = QWheelEvent(centre, view.mapToGlobal(centre.toPoint()), QPoint(), QPoint(0, 120),
                         Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
        QGuiApplication.sendEvent(view, ev)
    QTimer.singleShot(600, done)


def done():
    print(json.dumps(rig.calls))
    app.exit(0)


QTimer.singleShot(300, turn)
app.exec()
