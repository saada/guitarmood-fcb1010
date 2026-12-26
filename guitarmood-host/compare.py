"""The History panel under Python and under guitarmood-host, pixel by pixel, on the same made-up store.

    PYTHONPATH=.:guitarmood/src python guitarmood-host/compare.py HOST LIB.so OUT_DIR

Two sizes (wide and narrow), each as opened and after Undo. Prints the differing pixels and the text the properties hold.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
QML = HERE.parent / "guitarmood/src/guitarmood/qml"
SIZES = ("1200x700", "600x800")


def store(root):
    """Eight entries, two weeks old, so "ago" reads the same in both runs."""
    os.environ["GUITARMOOD_HISTORY"] = str(root / "store")
    shutil.rmtree(root, ignore_errors=True)
    root.mkdir(parents=True)
    from guitarmood.board import qr  # noqa: F401
    import history
    import time
    real, ns = time.time, time.time_ns
    t0 = ns() - 14 * 86400 * 10**9 - 7200 * 10**9
    for n, (kind, title) in enumerate([("section", "Bridge riff, bars 8 to 12"), ("guitar", "Calibrated the second guitar"),
                                       ("tab", "Moved a note to string 6"), ("tone", "Warmer lead"), ("knob", "Delay down 2 dB"),
                                       ("section", "Chorus, slower"), ("tab", "Naïve “quoted” title that is long enough to wrap on a narrow "
                                        "window and so shows whether both hosts break the line at the same word"), ("section", "Solo, first half")]):
        t = t0 + n * 3600 * 10**9
        time.time_ns, time.time = (lambda t=t: t), (lambda t=t: t / 1e9)
        if kind == "tone":
            history.record_install(title, 142, "abc")
        else:
            history.record(kind, title, [root / f"{n}.json"])
    time.time, time.time_ns = real, ns


def python_shot(size, undo, png):
    from PySide6.QtCore import QTimer, QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from PySide6.QtQuick import QQuickWindow  # noqa: F401 - or the window comes back as a plain QWindow
    from guitarmood.history_bridge import History
    app = QGuiApplication(sys.argv[:1])
    engine, hist = QQmlEngine(), History()
    engine.rootContext().setContextProperty("undoHistory", hist)
    engine.rootContext().setContextProperty("still", True)
    c = QQmlComponent(engine)
    c.setData((HERE / "Stage.qml").read_bytes(), QUrl.fromLocalFile(str(QML / "Stage.qml")))
    w, h = map(int, size.split("x"))
    win = c.createWithInitialProperties({"width": w, "height": h, "panel": "HistoryPanel.qml"})
    if undo:
        hist.undoLast()
    QTimer.singleShot(700, lambda: app.exit(0 if win.grabWindow().save(png) else 1))
    code = app.exec()
    win.deleteLater()
    os._exit(code)


def main():
    host, lib, out = sys.argv[1:4]
    from PySide6.QtGui import QImage
    out = Path(out)
    bad = 0
    for size in SIZES:
        for undo in (False, True):
            shots = []
            for who in ("python", "blood"):
                store(out / "made-up")
                png = str(out / f"{who}-{size}{'-undo' if undo else ''}.png")
                cmd = ([sys.executable, __file__, "--python", size, str(int(undo)), png] if who == "python" else
                       [host, lib, str(QML), "HistoryPanel.qml", "--size", size, "--shot", png] + (["--eval", "undoHistory.undoLast()"] if undo else []))
                r = subprocess.run(cmd, env={**os.environ, "QT_QPA_PLATFORM": "offscreen"}, capture_output=True, text=True, timeout=30)
                print(who, size, "undo" if undo else "open", "exit", r.returncode, (r.stdout + r.stderr).strip()[:600])
                shots.append(QImage(png).convertToFormat(QImage.Format.Format_RGB32))
            a, b = shots
            assert not a.isNull() and a.size() == b.size()
            diff = sum(a.pixel(x, y) != b.pixel(x, y) for y in range(a.height()) for x in range(a.width()))
            colors = len({a.pixel(x, y) for y in range(0, a.height(), 3) for x in range(0, a.width(), 3)})
            print(f"  {diff} of {a.width() * a.height()} pixels differ ({colors} colors in the picture)")
            bad += diff
    sys.exit(1 if bad else 0)


if sys.argv[1] == "--python":
    python_shot(sys.argv[2], sys.argv[3] == "1", sys.argv[4])
else:
    main()
