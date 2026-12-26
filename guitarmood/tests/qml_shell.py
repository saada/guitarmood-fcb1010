"""Run by test_fx in its own process (D119): the real GuitarMood, offscreen and display only, on the audit's fixture tree.
Walks the modes by click and by keyboard and prints JSON: what moved on a change, and what still ran or repainted at rest.

  python qml_shell.py       (env: the audit fixture's; GUITARMOOD_FX=1 for motion on)"""

import json
import sys

from PySide6.QtCore import QObject, QPoint, QPointF, Qt, QTimer
from PySide6.QtTest import QTest

import guitarmood.audit.probe as probe
from guitarmood import app as gm

ANIMS = ("QQuickNumberAnimation", "QQuickSequentialAnimation", "QQuickParallelAnimation", "QQuickColorAnimation",
         "QQuickPropertyAnimation", "QQuickFrameAnimation", "QQuickPauseAnimation")


def attach(app, engine, win, out):
    seen, frames = {"rest": {}, "frames": {}, "moved": {}}, [0]
    win.frameSwapped.connect(lambda: frames.__setitem__(0, frames[0] + 1))

    def items(root):
        yield root
        for ch in root.childItems():
            yield from items(ch)

    def find(name):
        return next((i for i in items(win.contentItem()) if i.objectName() == name), None)

    def running():
        """The animations running now (their names, with where they live)."""
        got = set()
        for it in items(win.contentItem()):
            for o in it.findChildren(QObject, options=Qt.FindDirectChildrenOnly):
                if o.metaObject().className().split("_QML")[0] in ANIMS and o.property("running"):
                    got.add(f"{it.metaObject().className().split('_QML')[0]}:{it.objectName()}")
        return sorted(got)

    def click(name):
        it = find(name)
        p = it.mapToScene(QPointF(it.width() / 2, it.height() / 2))
        QTest.mouseClick(win, Qt.LeftButton, Qt.NoModifier, QPoint(int(p.x()), int(p.y())))

    def slide():
        return round(find("modePlate").property("slide"), 1)

    def visit(modes, then):
        if not modes:
            then()
            return
        m, rest = modes[0], modes[1:]
        first = []  # the slide as it began: on a busy machine it can be over before the click returns
        plate = find("modePlate")
        began = lambda: first or not slide() or first.extend([slide(), running()])
        plate.slideChanged.connect(began)
        click(f"modeTab_{m}")
        plate.slideChanged.disconnect(began)
        seen["moved"][m] = [win.property("mode"), *(first or [0, []])]

        def settled():
            seen["rest"][m] = running()
            plate, tab = find("modePlate"), find(f"modeTab_{m}")
            seen["moved"][m] += [plate.x() == tab.x(), slide()]
            frames[0] = 0
            QTimer.singleShot(1000, lambda: (seen["frames"].__setitem__(m, frames[0]), visit(rest, then)))
        QTimer.singleShot(1500, settled)

    def keys():
        find("modeTab_play").forceActiveFocus(Qt.TabFocusReason)
        QTest.keyClick(win, Qt.Key_Tab)
        seen["tabbed"] = win.activeFocusItem().objectName()
        QTest.keyClick(win, Qt.Key_Return)
        seen["entered"] = win.property("mode")
        find("setupButton").forceActiveFocus(Qt.TabFocusReason)
        QTest.keyClick(win, Qt.Key_Space)
        seen["spaced"] = win.property("page")
        print(json.dumps(seen), flush=True)
        app.exit(0)

    QTimer.singleShot(3000, lambda: visit(["learn", "tone", "play"], keys))


probe.attach = attach
sys.argv = sys.argv[:1]
gm.main()
