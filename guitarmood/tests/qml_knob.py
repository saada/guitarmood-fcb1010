"""Run by test_turns in its own process (a QGuiApplication, offscreen): Pedalboard.qml with a
delay whose MIX knob turns (off its default), a room at its default and a High Cut. Prints the
rig.setKnob / rig.resetKnobs calls (and presses, VIBE asks and the board's toasts) as JSON."""

import json
import os
import sys
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"  # forced: a desktop session exports its own

from PySide6.QtCore import QObject, QPoint, QPointF, Property, QTimer, QUrl, Signal, Slot, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication, QWheelEvent  # noqa: E402
from PySide6.QtQuick import QQuickView  # noqa: E402

from guitarmood import gear, theme  # noqa: E402


class FakeRig(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.calls = []

    @Property("QVariantMap", notify=changed)
    def status(self):
        return {"knob": {}}

    @Slot(str, float)
    def setKnob(self, knob, value):
        self.calls.append((knob, round(value, 4)))

    @Slot(str, float)
    def previewKnob(self, knob, value):  # D97's previews while turning: tests/qml_knob_live.py checks them
        pass

    @Slot("QVariantList")
    def resetKnobs(self, knobs):
        self.calls.append(("reset", list(knobs)))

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
delay["gear"]["knobs"][2]["live"]["def"] = 0.10  # turned up from 10 %: off its default
room = {"role": "ambience", "name": "Room", "label": "", "detail": "", "on": True, "daw": False, "sw": 9,
        "gear": gear.describe({"role": "ambience", "_block": {"role": "ambience", "type": "ir", "mix": 0.1, "trim_seconds": 2}})}
room["gear"]["knobs"][0]["live"]["def"] = 0.1  # as shipped
hicut = {"role": "hicut", "name": "High Cut", "label": "", "detail": "", "on": True, "daw": True, "sw": 0,
         "gear": gear.describe({"role": "hicut", "_block": {}}, daw_settings={"hz": 7000.0})}
hicut["gear"]["knobs"][0]["live"]["def"] = 6000.0
view.setInitialProperties({"chain": [delay, room, hicut], "c": theme.palette(), "u": 1.0, "fontFamily": "monospace"})
view.setSource(QUrl.fromLocalFile(str(Path(__file__).parents[1] / "src/guitarmood/qml/Pedalboard.qml")))
if view.status() != QQuickView.Ready:
    sys.exit("\n".join(e.toString() for e in view.errors()))
view.resize(1000, 220)
view.rootObject().said.connect(lambda text: rig.calls.append(("said", text)))
view.show()
from PySide6.QtTest import QTest  # noqa: E402
QTest.qWaitForWindowExposed(view)


def find(item, name):
    if item.objectName() == name:
        return item
    return next((hit for c in item.childItems() if (hit := find(c, name))), None)


def wheel(name, notches, then):
    knob = find(view.rootObject(), "knob-" + name)
    if knob is None:
        print(f"no {name} knob", file=sys.stderr)
        app.exit(1)
        return
    centre = knob.mapToScene(QPointF(knob.width() / 2, knob.width() / 2))
    for _ in range(notches):
        ev = QWheelEvent(centre, view.mapToGlobal(centre.toPoint()), QPoint(), QPoint(0, 120),
                         Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
        QGuiApplication.sendEvent(view, ev)
    QTimer.singleShot(600, then)


def turn():
    knob = find(view.rootObject(), "knob-delay.mix")
    if knob is not None:
        centre = knob.mapToScene(QPointF(knob.width() / 2, knob.width() / 2))
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(int(centre.x()), 100))  # the pedal's body: a stomp
    wheel("delay.mix", 3, lambda: wheel("hicut.freq", 3, add_pedal))  # three notches up: +3 %, then +600 Hz


def add_pedal():  # the board's open end: + PEDAL asks VIBE for a pedal
    tile = find(view.rootObject(), "add-pedal")
    if tile is None:
        print("no + PEDAL tile", file=sys.stderr)
        app.exit(1)
        return
    view.rootObject().vibe.connect(lambda kind: rig.calls.append(("vibe", kind)))
    centre = tile.mapToScene(QPointF(tile.width() / 2 + 6, tile.height() / 2))
    QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, centre.toPoint())
    QTimer.singleShot(100, double_clicks)


def centre_of(name):
    knob = find(view.rootObject(), name)
    return knob.mapToScene(QPointF(knob.width() / 2, knob.width() / 2)).toPoint()


def double_clicks():  # double-click: back as shipped (one already is: it says so, and calls nothing)
    rig.calls.append(("marked", [n for n in ("delay.mix", "room.mix", "hicut.freq")
                                 if find(view.rootObject(), "knob-off-" + n).isVisible()]))
    for name in ("knob-delay.mix", "knob-room.mix"):
        QTest.mouseDClick(view, Qt.LeftButton, Qt.NoModifier, centre_of(name))
    QTimer.singleShot(400, menu)


def menu():  # right-click a pedal: its menu; "Reset all knobs on this preset"
    QTest.mouseClick(view, Qt.RightButton, Qt.NoModifier, QPoint(centre_of("knob-room.mix").x(), 120))
    m = find(view.rootObject(), "pedal-menu")
    rig.calls.append(("menu", m.isVisible()))
    item = find(view.rootObject(), "menu-reset-preset")
    QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint())
    rig.calls.append(("menu", m.isVisible()))
    QTimer.singleShot(450, keys)  # after the knobs' turn back


def keys():  # Backspace over a knob off its default puts it back; over none, nothing
    QTest.mouseMove(view, centre_of("knob-hicut.freq"))
    QTimer.singleShot(100, lambda: (QTest.keyClick(view, Qt.Key_Backspace), QTest.mouseMove(view, QPoint(5, 5)),
                                    QTimer.singleShot(100, lambda: (QTest.keyClick(view, Qt.Key_Backspace), done()))))


def done():
    print(json.dumps(rig.calls))
    app.exit(0)


QTimer.singleShot(300, turn)
app.exec()
