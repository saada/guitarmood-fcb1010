"""D76: render the real FilmItPanel.qml offscreen in the states a session goes through, at any size,
from a fake `filming` (no rig, no camera: the thumbnails are fixture.py's JPEGs).

  QT_QPA_PLATFORM=offscreen uv run --project guitarmood experiments/d76/shots.py FIXTURE OUTDIR [WxH ...]
writes OUTDIR/<state>-<W>x<H>.png for the states ready, recording, between, done.
"""

import sys
from pathlib import Path

from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow  # noqa: F401 - the root object comes back a QQuickWindow (grabWindow)

from guitarmood import theme

QML = Path(__file__).resolve().parents[2] / "guitarmood/src/guitarmood/qml"


def checks(shots):
    def cam(name, level, detail, fix="", thumb=True):
        return {"id": f"camera:{name}", "label": f"{name.title()} camera", "level": level, "detail": detail, "fix": fix,
                "angle": name, "thumb": QUrl.fromLocalFile(str(shots / f"{name}.jpg")).toString() if thumb else ""}
    return [
        {"id": "section", "label": "Section", "level": "ok", "detail": "Metropolis solo: a 42 s Short, from the first note", "fix": ""},
        {"id": "rig", "label": "Rig", "level": "ok", "detail": "Live · no Take waiting", "fix": ""},
        cam("fretboard", "warn", "Picture · brightness 128 · the framing changed since the last keeper (31 %)",
            "Check the phone's framing against the last Short (or go on, if it moved on purpose)"),
        cam("picking", "ok", "Picture · brightness 121 · framed as the last keeper"),
        cam("wide", "ok", "Picture · brightness 140 · framed as the last keeper"),
        {"id": "disk", "label": "Disk", "level": "ok", "detail": "212.4 GB free · 3 Takes and the render need ~3.9 GB", "fix": ""},
        {"id": "drops", "label": "Dropouts", "level": "warn", "detail": "2 dropout / silences in the last 10 min (the last 3 min ago)",
         "fix": "Close what's busy (a browser tab, a game), or film anyway: a Take with a drop scores lower"},
        {"id": "tuning", "label": "Tuning", "level": "ok", "detail": "All 7 strings within ±5 cents (worst: the low B +3)", "fix": ""},
        {"id": "di", "label": "Guitar input", "level": "ok", "detail": "Peak -6.0 dBFS, playing at -19 dBFS (a pass 21 min ago)", "fix": ""},
        {"id": "remote", "label": "Phone remote", "level": "ok", "detail": "On · 1 phone connected", "fix": ""},
    ]


def take(n, state, score=None, clean=False, within=None):
    return {"n": n, "state": state, "score": score, "clean": clean, "within_25ms": within, "dropped": []}


def states(shots):
    base = {"open": True, "song": "metropolis", "section": "metropolis-pt-1-the-solo", "name": "Metropolis solo",
            "sections": [{"id": "metropolis-pt-1-the-solo", "name": "Metropolis solo", "seconds": 42.0, "keeper": True},
                         {"id": "metropolis-pt-1-unison", "name": "Metropolis unison", "seconds": 38.0, "keeper": False}],
            "checks": checks(shots), "checking": False, "message": "", "handoff_in": None,
            "verdict": {"can_start": True, "fails": 0, "warns": 2, "worst": "warn", "line": "Ready · 2 warnings"}}
    sess = {"section": base["section"], "name": base["name"], "of": 3, "keeper": None, "message": "", "job": None, "live": True}
    return {
        "ready": {**base, "view": "preflight", "session": None},
        "recording": {**base, "view": "session", "session": {**sess, "state": "recording", "n": 2, "left_s": None,
                      "takes": [take(1, "done", 64, False, 0.71), take(2, "recording")],
                      "message": "FILM IT · take 2 of 3 · recording"}},
        "between": {**base, "view": "session", "session": {**sess, "state": "between", "n": 3, "left_s": 6.2,
                    "takes": [take(1, "done", 64, False, 0.71), take(2, "done", 71, True, 0.84)],
                    "message": "Take 3 of 3 in 7 s · SW4 now · SW1 stops"}},
        "done": {**base, "view": "session", "handoff_in": 3, "session": {**sess, "state": "done", "n": 3, "left_s": None,
                 "takes": [take(1, "done", 64, False, 0.71), take(2, "done", 71, True, 0.84), take(3, "done", 80, False, 0.88)],
                 "keeper": {"n": 2, "score": 71, "clean": True, "dir": "/x"},
                 "job": {"state": "waiting", "progress": 0.0, "note": "", "short": False},
                 "message": "Kept take 2 (score 71, clean) · rendering"}},
    }


class FakeFilm(QObject):
    changed = Signal()

    def __init__(self, st):
        super().__init__()
        self._st = st

    @Property("QVariantMap", notify=changed)
    def state(self):
        return self._st

    @Slot()
    def check(self): pass

    @Slot()
    def start(self): pass

    @Slot()
    def stop(self): pass

    @Slot()
    def next(self): pass

    @Slot()
    def close(self): pass

    @Slot()
    def handoff(self): pass

    @Slot(str)
    def choose(self, sid): pass

    @Slot(str)
    def filmSection(self, sid): pass


def main():
    fixture, out = Path(sys.argv[1]), Path(sys.argv[2])
    sizes = [tuple(int(x) for x in s.split("x")) for s in sys.argv[3:]] or [(900, 600), (1920, 1080)]
    out.mkdir(parents=True, exist_ok=True)
    app = QGuiApplication([])
    jobs = [(name, st, w, h) for name, st in states(fixture / "shots").items() for (w, h) in sizes]
    colors = theme.palette()
    keep = []

    def one():
        if not jobs:
            app.exit(0)
            return
        name, st, w, h = jobs.pop(0)
        film = FakeFilm(st)
        eng = QQmlApplicationEngine()
        eng.rootContext().setContextProperty("filming", film)
        eng.rootContext().setContextProperty("colors", colors)
        eng.loadData(f"""import QtQuick
import QtQuick.Window
import "{QML.as_uri()}"
Window {{
    id: win; width: {w}; height: {h}; visible: true; color: colors.background
    readonly property bool compact: width < 700 || height < 430
    readonly property bool wide: !compact && width > height * 1.45
    readonly property real u: Math.min(1.6, compact ? Math.max(0.55, Math.min(width / 560, height / 380))
                                                    : Math.max(0.45, Math.min(width / (wide ? 1760 : 1320), height / 820)))
    FilmItPanel {{ anchors.fill: parent; c: colors; u: win.compact ? win.u * 0.85 : win.u; fontFamily: "monospace" }}
}}""".encode(), QUrl.fromLocalFile(str(QML / "inline.qml")))
        wins = eng.rootObjects()
        assert wins, "QML didn't load"
        keep.append((eng, film))

        def grab():
            path = out / f"{name}-{w}x{h}.png"
            wins[0].grabWindow().save(str(path))
            print(path)
            one()
        QTimer.singleShot(700, grab)

    QTimer.singleShot(0, one)
    app.exec()


if __name__ == "__main__":
    main()
