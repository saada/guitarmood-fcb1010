"""Run by test_modes in its own process (D105): the real GuitarMood, offscreen and display only, on the layout
audit's fixture tree, driven like the owner would: the pedal's banks from the fixture logs (each part
released by a file the driver drops, so nothing depends on timing), and clicks and keys on the window.

  python qml_modes.py GATE_DIR       (env: the audit fixture's, GUITARMOOD_MIDI_SOURCE waiting on GATE_DIR)

Prints one JSON list of steps: [name, {mode, page, learnStage, pedal, presses, playing, bank, filmOpen}]."""

import json
import sys
from pathlib import Path

from PySide6.QtCore import QPoint, QPointF, Qt, QTimer
from PySide6.QtTest import QTest

import guitarmood.audit.probe as probe
from guitarmood import app as gm

GATE = Path(sys.argv[1])
sys.argv = sys.argv[:1]  # app.main() reads argv[1] as its command
steps = []


def attach(app, engine, win, out):
    ctx = engine.rootContext()
    rig, filming, doctor = ctx.contextProperty("rig"), ctx.contextProperty("filming"), ctx.contextProperty("doctor")

    def look(name):
        st = rig.state
        steps.append([name, {"mode": win.property("mode"), "page": win.property("page"),
                             "learnStage": bool(win.property("learnStage")), "pedal": st.get("mode"),
                             "presses": st.get("presses"), "playing": st.get("playing"), "bank": st.get("bank"),
                             "filmOpen": bool(filming.state.get("open")), "doctor": bool(doctor.property("open"))}])

    def find(item, name):  # the visual tree (a Repeater's delegates aren't the window's QObject children)
        if item.objectName() == name:
            return item
        for ch in item.childItems():
            if (hit := find(ch, name)) is not None:
                return hit
        return None

    def click(name):
        item = find(win.contentItem(), name)
        p = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
        QTest.mouseClick(win, Qt.LeftButton, Qt.NoModifier, QPoint(int(p.x()), int(p.y())))

    def key(k, mod=Qt.NoModifier):
        QTest.keyClick(win, k, mod)

    def gate(n):
        (GATE / f"go{n}").touch()

    def until(cond, then, waited=0):  # poll every 100 ms, up to 8 s
        if cond() or waited > 80:
            then()
        else:
            QTimer.singleShot(100, lambda: until(cond, then, waited + 1))

    plan = [
        lambda nxt: (look("start"), nxt()),
        lambda nxt: (click("modeTab_learn"), QTimer.singleShot(300, lambda: (look("click LEARN"), nxt()))),
        lambda nxt: (click("modeTab_tone"), QTimer.singleShot(300, lambda: (look("click TONE"), nxt()))),
        lambda nxt: (gate(1), until(lambda: rig.state.get("mode") == "learn", lambda: QTimer.singleShot(300, lambda: (look("pedal bank 9"), nxt())))),
        lambda nxt: (key(Qt.Key_Escape), QTimer.singleShot(300, lambda: (look("Esc"), nxt()))),
        lambda nxt: (click("modeTab_play"), QTimer.singleShot(300, lambda: (look("click PLAY"), nxt()))),
        lambda nxt: (gate(2), until(lambda: rig.state.get("mode") == "film", lambda: QTimer.singleShot(500, lambda: (look("pedal bank 8"), nxt())))),
        lambda nxt: (click("setupButton"), QTimer.singleShot(300, lambda: (look("click SETUP"), nxt()))),
        lambda nxt: (key(Qt.Key_Escape), QTimer.singleShot(300, lambda: (look("Esc 2"), nxt()))),
        lambda nxt: (click("statusLight"), QTimer.singleShot(300, lambda: (look("click status"), nxt()))),
        lambda nxt: (key(Qt.Key_Escape), QTimer.singleShot(300, lambda: (look("Esc doctor"), nxt()))),
        lambda nxt: (gate(3), until(lambda: rig.state.get("mode") == "play", lambda: QTimer.singleShot(300, lambda: (look("pedal bank 6"), nxt())))),
        lambda nxt: (key(Qt.Key_2, Qt.ControlModifier), QTimer.singleShot(300, lambda: (look("Ctrl+2"), nxt()))),
        lambda nxt: (key(Qt.Key_4, Qt.ControlModifier), QTimer.singleShot(300, lambda: (look("Ctrl+4"), nxt()))),
        lambda nxt: (key(Qt.Key_S), QTimer.singleShot(300, lambda: (look("S"), nxt()))),
    ]

    def run(i=0):
        if i >= len(plan):
            print(json.dumps(steps), flush=True)
            app.exit(0)
            return
        try:
            plan[i](lambda: QTimer.singleShot(0, lambda: run(i + 1)))
        except Exception as e:  # noqa: BLE001 - say what broke and stop, never hang the test
            print(json.dumps(steps + [["error", {"at": i, "what": repr(e)}]]), flush=True)
            app.exit(1)

    QTimer.singleShot(2500, run)


probe.attach = attach
gm.main()
