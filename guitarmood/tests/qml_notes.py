"""Run by test_notes in its own process (a QGuiApplication, offscreen): NotesPanel.qml on a fake
notesView, driven with real mouse clicks and keys. Since D96 a note has no MouseArea of its own: the
lane picks the nearest note on the string under the pointer. Prints the notesView calls and the
panel's selection after each step as JSON."""

import json
import sys
from pathlib import Path

from PySide6.QtCore import Property, QObject, QPoint, QPointF, QTimer, QUrl, Qt, Signal, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest

NOTES = [  # id, t, string (1 = high e), fret; two on the G string 0.1 s apart (24 px at 240 px/s)
    {"id": "a", "t": 1.0, "d": 0.2, "string": 3, "fret": 2},
    {"id": "b", "t": 1.1, "d": 0.2, "string": 3, "fret": 4},
    {"id": "c", "t": 1.5, "d": 0.2, "string": 1, "fret": 12},
    {"id": "d", "t": 2.2, "d": 0.2, "string": 6, "fret": 0},
]


class FakeNotes(QObject):
    changed = Signal()
    posChanged = Signal()

    def __init__(self):
        super().__init__()
        self.calls = []
        self._state = {"part": "all", "techs": [""], "status": "", "message": "", "listening": -1,
                       "section": {"name": "Test riff", "from": 0.0, "to": 4.0, "first_note": 1.0, "speed": 1.0,
                                   "bars": [0.0, 2.0], "verified": [False, False], "all_verified": False,
                                   "loop": None, "loop_bars": None, "weak": [], "marks": [], "weak_passes": 8,
                                   "pass": None, "notes": [dict(n, tech="", marks=[]) for n in NOTES]}}

    @Property("QVariantMap", notify=changed)
    def state(self):
        return self._state

    @Property(float, notify=posChanged)
    def pos(self):
        return -1.0

    def _call(self, *a):
        self.calls.append(list(a))

    @Slot(str)
    def setPart(self, part):
        self._call("setPart", part)

    @Slot()
    def loopAll(self):
        self._call("loopAll")

    @Slot(int)
    def tapBar(self, k):
        self._call("tapBar", k)

    @Slot(int)
    def listen(self, k):
        self._call("listen", k)

    @Slot()
    def stopListening(self):
        self._call("stopListening")

    @Slot(int)
    def toggleVerified(self, k):
        self._call("toggleVerified", k)

    @Slot(str, int, int)
    def setNote(self, nid, string, fret):
        self._call("setNote", nid, string, fret)

    @Slot(str, int)
    def movePitch(self, nid, step):
        self._call("movePitch", nid, step)

    @Slot(str, int)
    def moveString(self, nid, step):
        self._call("moveString", nid, step)

    @Slot(str, str)
    def setTech(self, nid, tech):
        self._call("setTech", nid, tech)

    @Slot(str)
    def deleteNote(self, nid):
        self._call("deleteNote", nid)

    @Slot(float, int, int, result=str)
    def addNote(self, t, string, fret):
        self._call("addNote", round(t, 2), string, fret)
        return ""


app = QGuiApplication(sys.argv)
fake = FakeNotes()
view = QQuickView()
view.setResizeMode(QQuickView.SizeRootObjectToView)
view.rootContext().setContextProperty("notesView", fake)
view.setSource(QUrl.fromLocalFile(str(Path(__file__).parents[1] / "src/guitarmood/qml/NotesPanel.qml")))
if view.status() != QQuickView.Ready:
    sys.exit("\n".join(e.toString() for e in view.errors()))
view.resize(1280, 800)
view.show()
QTest.qWaitForWindowExposed(view)
root = view.rootObject()
log = []


def find(item, name):
    if item.objectName() == name:
        return item
    return next((hit for c in item.childItems() if (hit := find(c, name))), None)


lane = find(root, "notes-lane")


def at(t, string, dx=0.0):
    """Where the note at time t on this string sits in the window (dx: px right of its centre)."""
    names_w, play_x = lane.property("namesW"), lane.property("playX")
    x = names_w + play_x + (t - root.property("viewT")) * root.property("pps") + dx
    y = lane.property("headH") + lane.property("gap") * (string - 0.5)
    return lane.mapToScene(QPointF(x, y)).toPoint()


def record(name, then):
    log.append({"step": name, "selected": root.property("selected"), "calls": list(fake.calls)})
    fake.calls.clear()
    then()


def click(p, name, then, double=False):
    (QTest.mouseDClick if double else QTest.mouseClick)(view, Qt.LeftButton, Qt.NoModifier, p)
    QTimer.singleShot(60, lambda: record(name, then))


def step1():  # a note's own glyph: it's picked
    click(at(1.0, 3), "step1", step2)


def step2():  # 10 px right of note c's glyph, nothing else near: still c (its reach is wider than its glyph)
    click(at(1.5, 1, 10), "step2", step3)


def step3():  # a click on the chosen note again: it's dropped
    click(at(1.5, 1), "step3", step4)


def step4():  # between a and b (24 px apart): the nearer one, b
    click(at(1.1, 3, -4), "step4", step5)


def step5():  # far from any note on that string: nothing (and the selection goes)
    click(at(1.7, 3), "step5", step6)


def step6():  # a double-click on an empty string adds a note there
    click(at(2.6, 5), "step6", step7, double=True)


def step7():  # a double-click on a note doesn't add one: the click picked it
    click(at(2.2, 6), "step7", step8, double=True)


def step8():  # a fret typed: the picked note takes it
    QTest.keyClick(view, Qt.Key_7)
    QTimer.singleShot(60, lambda: record("step8", step9))


def step9():  # bar 1's head: its number loops it, then ♪ and ✓ right by it
    head_y = lane.property("headH") / 2
    x0 = lane.property("namesW") + lane.property("playX") + (0.0 - root.property("viewT")) * root.property("pps")
    QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, lane.mapToScene(QPointF(x0 + 8, head_y)).toPoint())
    for name in ("bar-listen-0", "bar-verify-0"):
        b = find(root, name)
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, b.mapToScene(QPointF(b.width() / 2, b.height() / 2)).toPoint())
    QTimer.singleShot(60, lambda: record("step9", done))


def done():
    print(json.dumps(log))
    app.exit(0)


QTimer.singleShot(300, step1)
app.exec()
