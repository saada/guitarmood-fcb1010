"""Run by test_fx in its own process (D119): the effect kit on a bare window, offscreen. Prints one JSON object of what
each piece did with motion on, then with Fx.off, then how many frames a resting window drew."""

import json
import sys
from pathlib import Path

from PySide6.QtCore import QMetaObject, QObject, QTimer, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine

QML = Path(__file__).resolve().parents[1] / "src/guitarmood/qml"
SRC = """
import QtQuick
import "icons.js" as Icons
Window {
    id: w
    width: 800; height: 500; visible: true; color: Ui.c.background
    property bool dim: true
    property var names: Object.keys(Icons.paths)
    function check() { const bad = []; for (const n of names) { probe.name = n; if (!probe.known) bad.push(n) } return JSON.stringify(bad) }
    function setOff(v) { Fx.off = v }
    function setPlaying(v) { Fx.playing = v }
    function ambient() { return Fx.ambient }
    function boom() { sparks.burst(100, 100, "red", 40); sparks.burst(200, 100, "red", 40); knock.go(1); count.value = 500; card.visible = false; card.visible = true }
    function look() {
        return JSON.stringify({ alive: sparks.alive, sparks: sparks.running, shake: knock.running, shown: count.shown,
            counting: count.counting, enter: enter.running, opacity: card.opacity, scale: card.scale, y: card.y,
            at: card.mapToItem(null, 0, 0).y, ambient: Fx.ambient })
    }
    UiIcon { id: probe; name: "gear" }
    FxBackdrop { anchors.fill: parent; energy: 0.5 }
    FxPanel { id: card; x: 50; y: 60; width: 200; height: 80; selected: true; opacity: w.dim ? 0.5 : 0.9
              FxEnter { id: enter; order: 2 } FxShake { id: knock; target: card } }
    FxCount { id: count; value: 10 }
    FxBurst { id: sparks; anchors.fill: parent; most: 60 }
    UiButton { x: 50; y: 200; text: "PLAY"; icon: "play"; primary: true }
}
"""

app = QGuiApplication([])
eng = QQmlApplicationEngine()
eng.addImportPath(str(QML))
eng.loadData(SRC.encode(), QUrl.fromLocalFile(str(QML / "_fx.qml")))
win = eng.rootObjects()[0]
out, frames = {}, [0]
win.frameSwapped.connect(lambda: frames.__setitem__(0, frames[0] + 1))


def look():
    return json.loads(win.look())


def running():
    """Every animation or timer of the window that is running now."""
    return [o.metaObject().className() for o in win.findChildren(QObject)
            if o.metaObject().className().split("_QML")[0] in ANIMS and o.property("running")]


ANIMS = {"QQuickNumberAnimation", "QQuickSequentialAnimation", "QQuickParallelAnimation", "QQuickColorAnimation",
         "QQuickPropertyAnimation", "QQuickRotationAnimation", "QQmlTimer", "QQuickFrameAnimation", "QQuickPauseAnimation"}


def after(ms, fn):
    QTimer.singleShot(ms, fn)


def start():
    out["unknown"] = json.loads(win.check())
    out["first"] = look()
    win.boom()
    out["boom"] = look()
    after(250, lambda: (out.__setitem__("early", look()), win.setProperty("dim", False)))
    after(1800, settled)


def settled():
    out["settled"], out["running"] = look(), running()
    frames[0] = 0
    after(700, rested)


def rested():
    out["restFrames"] = frames[0]
    win.setPlaying(True)
    out["ambientPlaying"] = win.ambient()
    win.setPlaying(False)
    win.boom()  # a new round (the count goes nowhere: it's at 500), stopped half way by the switch
    win.setOff(True)
    out["cut"] = look()
    win.boom()
    out["off"], out["offRunning"] = look(), running()
    print(json.dumps(out), flush=True)
    app.exit(0)


after(600, start)
app.exec()
