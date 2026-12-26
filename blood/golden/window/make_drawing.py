"""Writes drawing.json: where today's QML highway puts things, read from the running QML (made-up riff, no motion).

    PYTHONPATH=.:guitarmood/src:guitarmood/tests:guitarmood/tests/fixtures python blood/golden/window/make_drawing.py
    ... make_drawing.py --shot W H AT OUT.png    a picture of it instead
"""
import json
import os
import sys
from pathlib import Path

os.environ |= {"QT_QPA_PLATFORM": "offscreen", "GUITARMOOD_NO_RIG": "1"}
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "blood/screens/highway"))
import make_demo  # noqa: E402
from PySide6.QtCore import Property, QEasingCurve, QEventLoop, QObject, QTimer, QUrl, Signal  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQml import QQmlComponent, QQmlEngine, QQmlProperty  # noqa: E402
from PySide6.QtQuick import QQuickWindow  # noqa: E402,F401

SIZES = [(1200, 700), (700, 420), (2560, 1440), (900, 560)]
TIMES = [0.0, 2.0, 4.61, 9.98, 10.4, 14.07, 21.3]
app = QGuiApplication(sys.argv[:1])
sec = make_demo.section()
view = make_demo.view(sec)
view["loop"] = view["loop_bars"] = None
played = make_demo.events(sec)


class Live(QObject):
    noteJudged = Signal("QVariantMap", arguments=["e"])
    heard = Signal("QVariantMap", arguments=["h"])
    moved = Signal()
    at = 0.0
    running = Property(bool, lambda self: False, notify=moved)
    songTime = Property(float, lambda self: self.at, notify=moved)
    passStats = Property("QVariantMap", lambda self: make_demo.stats(played, self.at), notify=moved)


class Model(QObject):
    changed = Signal()
    viewChanged = Signal()
    resultsChanged = Signal()
    zoom = 0.0
    view = Property("QVariantMap", lambda self: view, notify=viewChanged)
    bars = Property(float, lambda self: self.zoom, notify=changed)
    speed = Property(float, lambda self: 1.0, notify=changed)


def box(i):
    c, line, ink = i.property("color"), QQmlProperty(i, "border.width").read(), QQmlProperty(i, "border.color").read()
    return {"on": i.isVisible(), "at": [i.x(), i.y(), i.width(), i.height()], "radius": i.property("radius"), "line": line,
            "fill": [c.redF(), c.greenF(), c.blueF(), c.alphaF()], "edge": [ink.redF(), ink.greenF(), ink.blueF(), ink.alphaF()] if line else None}


def walk(i):
    yield i
    for c in i.childItems():
        yield from walk(c)


def shown(w, h, zoom, at):
    """-> (window, HighwayView) at `at` seconds, everything before it judged."""
    live, model, engine = Live(), Model(), QQmlEngine()
    model.zoom = zoom
    for k, o in {"live": live, "highway": model, "still": True}.items():
        engine.rootContext().setContextProperty(k, o)
    c = QQmlComponent(engine)
    c.setData((REPO / "guitarmood-host/Stage.qml").read_bytes(), QUrl.fromLocalFile(str(REPO / "guitarmood/src/guitarmood/qml/Stage.qml")))
    win = c.createWithInitialProperties({"width": w, "height": h, "panel": "HighwayView.qml"})
    win.kept = (live, model, engine, c)
    hw = win.property("item")
    app.processEvents()
    for e in played:
        if e["t"] <= at:
            live.noteJudged.emit(e)
    live.at = at
    live.moved.emit()
    for _ in range(5):
        app.processEvents()
    return win, hw


def numbers(w, h, zoom, at):
    win, hw = shown(w, h, zoom, at)
    names = ["hudH", "ribbonH", "laneH", "gemH", "namePx", "namesW", "hitX", "barS", "barsShown", "pps", "gemW", "gemTall", "aheadVis", "behindVis", "nextT"]
    out = {"size": [w, h], "zoom": zoom, "at": at, "room": {n: hw.property(n) for n in names}, "gems": [], "chords": [], "hands": []}
    for i in walk(hw):
        if i.property("gi") is not None:
            tail, tick, body, tech = i.childItems()[:4]
            digit = body.childItems()[0]
            out["gems"].append({"gi": i.property("gi"), "at": [i.x(), i.y()], "alpha": i.opacity(), "dot": i.property("dot"), "next": i.property("next"),
                                "tail": box(tail), "tick": box(tick), "body": box(body), "tech": box(tech), "tech_ink": tech.childItems()[0].implicitWidth(),
                                "px": digit.property("font").pixelSize()})
        elif i.property("coming") is not None:
            out["hands"].append(box(i) | {"coming": i.property("coming")})
        elif i.property("lo") is not None and i.property("next") is not None:
            out["chords"].append(box(i) | {"t": i.property("t"), "next": i.property("next")})
    out["gems"].sort(key=lambda g: g["gi"])
    return out


def short(x):
    if isinstance(x, float):
        return round(x, 6)
    if isinstance(x, dict):
        return {k: short(v) for k, v in x.items()}
    return [short(v) for v in x] if isinstance(x, list) else x


def main():
    cases = [numbers(*size, [0.0, 1.0, 4.0][(n + k) % 3], at) for n, size in enumerate(SIZES) for k, at in enumerate(TIMES)]
    for c in cases:  # what isn't drawn needs no numbers
        for g in c["gems"]:
            for part in ("tail", "tick", "tech"):
                if not g[part]["on"]:
                    g[part] = None
    ease = {name: [QEasingCurve(kind).valueForProgress(k / 20) for k in range(21)] for name, kind in
            {"out_cubic": QEasingCurve.OutCubic, "out_quad": QEasingCurve.OutQuad, "out_back": QEasingCurve.OutBack}.items()}
    (HERE / "drawing.json").write_text(json.dumps(short({"cases": cases, "ease": ease}), separators=(",", ":")) + "\n")
    print(len(cases), "pictures,", sum(len(c["gems"]) for c in cases), "gems")


if len(sys.argv) > 1:
    w, h, at, png = int(sys.argv[2]), int(sys.argv[3]), float(sys.argv[4]), sys.argv[5]
    win, _ = shown(w, h, 0.0, at)
    loop = QEventLoop()
    QTimer.singleShot(600, loop.quit)
    loop.exec()
    win.grabWindow().save(png)
else:
    main()
sys.stdout.flush()
os._exit(0)
