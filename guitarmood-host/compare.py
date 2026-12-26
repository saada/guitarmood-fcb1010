"""Panels under Python and under guitarmood-host, pixel by pixel, on the same made-up data.

    PYTHONPATH=.:guitarmood/src:guitarmood/tests python guitarmood-host/compare.py HOST LIB.so OUT_DIR [PANEL..]

To add a panel: a function below that makes its data and gives the Python bridges, and its row in PANELS. Each shot is a new
process: --python for one side, the host for the other. Prints the pixels that differ.
"""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
QML = HERE.parent / "guitarmood/src/guitarmood/qml"
sys.path[:0] = [str(HERE.parent / "blood/golden/window"), str(HERE.parent / "guitarmood/tests"), str(HERE.parent / "guitarmood/tests/fixtures")]
import folder  # noqa: E402

os.environ |= folder.ENV  # no panel reads the owner's own files


# ---- made-up data: written before each shot. -> {name: QML file} the host gets with --with
def history_data(out):
    """Eight entries, two weeks old, so "ago" reads the same in both runs."""
    root = out / "made-up"
    shutil.rmtree(root, ignore_errors=True)
    root.mkdir(parents=True)
    from guitarmood.board import qr  # noqa: F401
    import history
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
    return {}


def setup_data(out):
    folder.fresh()
    folder.put({"fcb.json": '{"how": "guide"}', "guitars/active": "mine", "guitars/mine.json": '{"name": "My guitar"}', "records/Song.mp3": "x",
                "shorts/practice-log.jsonl": '{"score": 71}\n{"score": 88.25}\n', "sys/3-1.4": ["Scarlett 2i2 USB", "01"]})
    return {}


def world():
    """A Section of four bars and a judged pass over it."""
    import random
    import qml_highway as q
    tab, bars, beats = q.riff_tab(bars=4)
    section = {"id": "s", "name": "Test riff", "from": tab[0]["t"] - 1, "to": bars[-1] + 2, "first_note": tab[0]["t"], "bars": bars, "beats": beats,
               "loop": None, "loop_bars": None, "speed": 0.85, "tab": tab, "status": "", "tuning": None, "source": "auto"}
    rnd = random.Random(5)
    events = [{"id": n["id"], "t": n["t"], "string": n["string"], "fret": n["fret"], "verdict": (v := rnd.choice(["hit"] * 6 + ["early", "late", "miss"])),
               "dt_ms": None if v == "miss" else rnd.randrange(-40, 40), "cents": 0, "pass": 1} for n in tab]
    return section, events


def highway_data(out):
    shutil.rmtree(folder.ROOT, ignore_errors=True)
    (folder.ROOT / "shorts").mkdir(parents=True)
    section, events = world()
    (out / "Section.qml").write_text(f"import QtQml\nQtObject {{ property var map: ({json.dumps(section)}) }}\n")
    (out / "Live.qml").write_text(f"""import QtQml
QtObject {{
    property bool running: false
    property real songTime: 0
    property real latencyMs: 38
    property int level: 0
    property var passStats: ({{}})
    signal noteJudged(var e)
    signal heard(var h)
    signal passEnded(var s)
    function setLevel(n) {{}}
    function setWait(on) {{}}
    readonly property var events: ({json.dumps(events)})
    function play(to) {{ for (const e of events) if (e.t <= to) noteJudged(e); songTime = to }}
}}
""")
    return {"live": out / "Live.qml", "section": out / "Section.qml"}


# ---- the Python side of each panel: {name: object} for QML
def history_python():
    from guitarmood.history_bridge import History
    return {"undoHistory": History()}


def setup_python():
    from guitarmood import drops, onboarding
    from guitarmood.onboarding_bridge import GetStarted
    onboarding.interfaces = lambda: drops.usb_audio_devices(folder.ROOT / "sys")
    return {"getStarted": GetStarted()}


def highway_python():
    from PySide6.QtCore import Property, QObject, Signal, Slot
    from guitarmood.highway_bridge import Highway
    section, events = world()

    class Live(QObject):
        noteJudged = Signal("QVariantMap", arguments=["e"])
        heard = Signal("QVariantMap", arguments=["h"])
        passEnded = Signal("QVariantMap", arguments=["s"])
        moved = Signal()
        at = 0.0
        running = Property(bool, lambda self: False, notify=moved)
        songTime = Property(float, lambda self: self.at, notify=moved)
        latencyMs = Property(float, lambda self: 38.0, notify=moved)
        passStats = Property("QVariantMap", lambda self: {}, notify=moved)
        level = Property(int, lambda self: 0, notify=moved)

        @Slot(float)
        def play(self, to):
            for e in events:
                if e["t"] <= to:
                    self.noteJudged.emit(e)
            self.at = to
            self.moved.emit()

    live = Live()
    return {"live": live, "highway": Highway(live=live, load=lambda: section)}


PANELS = {  # file, data, Python side, sizes, {what: JS run once it's open}, ms before the picture
    "history": ("HistoryPanel.qml", history_data, history_python, ("1200x700", "600x800"), {"open": "", "undo": "undoHistory.undoLast()"}, 700),
    "setup": ("GetStartedPanel.qml", setup_data, setup_python, ("1200x700", "600x800"),
              {"open": "", "skip": "getStarted.setOpen(true); getStarted.setSkipped('guitar', true)", "hidden": "getStarted.setDismissed(true)"}, 700),
    "highway": ("HighwayView.qml", highway_data, highway_python, ("1280x800", "700x420"),
                {"open": "live.play(0)", "mid": "live.play(5.3)", "level": "highway.setLevel(2); live.play(4)",
                 "card": "live.play(99); live.passEnded({partial: false})", "zoom": "highway.setBars(1); highway.setReducedMotion(true); live.play(4)"}, 1900),
}


def python_shot(panel, size, js, png):
    from PySide6.QtCore import QTimer, QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlComponent, QQmlEngine, QQmlExpression
    from PySide6.QtQuick import QQuickWindow  # noqa: F401 - or the window comes back as a plain QWindow
    file, _, objects, _, _, ms = PANELS[panel]
    app = QGuiApplication(sys.argv[:1])
    engine, kept = QQmlEngine(), objects()
    ctx = engine.rootContext()
    for name, o in {**kept, "still": True}.items():
        ctx.setContextProperty(name, o)
    c = QQmlComponent(engine)
    c.setData((HERE / "Stage.qml").read_bytes(), QUrl.fromLocalFile(str(QML / "Stage.qml")))
    w, h = map(int, size.split("x"))
    win = c.createWithInitialProperties({"width": w, "height": h, "panel": file})
    e = QQmlExpression(ctx, engine, js or "0")
    e.evaluate()
    assert not e.hasError(), e.error().toString()
    QTimer.singleShot(ms, lambda: app.exit(0 if win.grabWindow().save(png) else 1))
    code = app.exec()
    os._exit(code)


def main():
    host, lib, out = sys.argv[1], sys.argv[2], Path(sys.argv[3])
    os.environ["GUITARMOOD_HISTORY"] = str(out / "made-up/store")
    out.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "QT_FORCE_STDERR_LOGGING": "1"}
    from PySide6.QtGui import QImage
    bad = 0
    for panel in sys.argv[4:] or PANELS:
        file, data, _, sizes, states, ms = PANELS[panel]
        for size in sizes:
            before = None
            for what, js in states.items():
                shots = []
                for who in ("python", "blood"):
                    objects = data(out)
                    png = str(out / f"{panel}-{size}-{what}-{who}.png")
                    cmd = ([sys.executable, __file__, "--python", panel, size, js, png] if who == "python" else
                           [host, lib, str(QML), file, "--size", size, "--ms", str(ms), "--shot", png, "--eval", js or "0",
                            *[x for n, f in objects.items() for x in ("--with", f"{n}={f}")]])
                    r = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=30)
                    said = "\n".join(x for x in (r.stdout + r.stderr).splitlines() if not x.startswith("effect "))
                    if r.returncode or said:
                        print(f"{who} exit {r.returncode}: {said[:700]}")
                    shots.append(QImage(png).convertToFormat(QImage.Format.Format_RGB32))
                a, b = shots
                assert not a.isNull() and a.size() == b.size()
                diff = sum(a.pixel(x, y) != b.pixel(x, y) for y in range(a.height()) for x in range(a.width())) if a != b else 0
                print(f"{panel} {size} {what}: {diff} of {a.width() * a.height()} pixels differ" + (" (the same picture as before it)" if a == before else ""), flush=True)
                before, bad = a, bad + diff
    shutil.rmtree(folder.ROOT, ignore_errors=True)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    python_shot(*sys.argv[2:]) if sys.argv[1] == "--python" else main()
