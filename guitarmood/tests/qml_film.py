"""FILM's and STUDIO's screens on made-up data (D119): the states the layout audit's fixtures don't reach (a session
recording, between Takes, a keeper chosen; every empty state), each in its own window with no rig, camera or token.

  uv run python tests/qml_film.py snap SCENE WxH OUT.png [--at MS]   one PNG (--at: motion on, caught MS after the change)
  uv run python tests/qml_film.py bench SCENE WxH                    ms per rendered frame, still and as its state ticks
  uv run python tests/qml_film.py events                             what test_film_ui.py checks, as JSON

SCENE: a key of scenes(). Every bridge is a stand-in that writes down the slots called on it.
"""

import json
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))

from PySide6.QtCore import QObject, QPointF, Property, QUrl, Signal, Slot, Qt, QPoint  # noqa: E402
from PySide6.QtGui import QColor, QGuiApplication, QImage, QLinearGradient, QPainter  # noqa: E402
from PySide6.QtQml import QQmlApplicationEngine  # noqa: E402
from PySide6.QtQuick import QQuickWindow  # noqa: E402, F401 - the root comes back as one
from PySide6.QtTest import QTest  # noqa: E402

QML = HERE.parent / "src/guitarmood/qml"


def bridge(slots, **props):
    """A stand-in context property: its values (all on one `changed` signal) and slots that only note their call.
    slots: {name: (argument types)}."""
    made = {"changed": Signal(), "calls": None}
    for k in props:
        def getter(self, k=k):
            return self.values[k]
        made[k] = Property("QVariant", getter, notify=made["changed"])
    for name, types in slots.items():
        def call(self, *a, name=name):
            self.calls.append([name, *a])
        made[name] = _slot(call, name, len(types), types)

    def init(self):
        QObject.__init__(self)
        self.values, self.calls = dict(props), []

    def put(self, **kw):
        for k, v in kw.items():
            self.values[k] = {**self.values[k], **v} if isinstance(self.values[k], dict) and isinstance(v, dict) else v
        self.changed.emit()
    made.update(__init__=init, put=put)
    return type("Fake", (QObject,), made)()


def _slot(call, name, n, types):
    fns = {0: lambda self: call(self), 1: lambda self, a: call(self, a), 2: lambda self, a, b: call(self, a, b),
           3: lambda self, a, b, c: call(self, a, b, c)}
    f = fns[n]
    f.__name__ = name
    return Slot(*types, name=name)(f)


def frame(folder, name, hue):
    """A made-up 9:16 frame (a gradient): what a camera or a Short's thumbnail would show."""
    img = QImage(270, 480, QImage.Format_RGB32)
    p = QPainter(img)
    g = QLinearGradient(0, 0, 270, 480)
    g.setColorAt(0, QColor.fromHsv(hue, 120, 150))
    g.setColorAt(1, QColor.fromHsv((hue + 60) % 360, 160, 40))
    p.fillRect(img.rect(), g)
    p.end()
    path = Path(folder) / f"{name}.png"
    img.save(str(path))
    return QUrl.fromLocalFile(str(path)).toString()


def check(id_, label, level="ok", detail="", fix="", **kw):
    angle = {"angle": id_[7:]} if id_.startswith("camera:") else {}
    return {"id": id_, "label": label, "level": level, "detail": detail, "fix": fix, **angle, **kw}


def checks(folder, level="ok"):
    bad = level == "fail"
    return [check("section", "The Section", detail="In the Name of God unison: 42 s, a Short"),
            check("rig", "The rig", detail="Live, no Take waiting"),
            check("camera:fretboard", "Fretboard camera", detail="Picture · bright enough", thumb=frame(folder, "fretboard", 210)),
            check("camera:picking", "Picking camera", detail="Picture · framed as last time", thumb=frame(folder, "picking", 20)),
            check("camera:wide", "Wide camera", "fail" if bad else "ok", "No picture: not plugged in" if bad else "Picture",
                  "Plug it in, or remove it in CAMERAS" if bad else "", thumb="" if bad else frame(folder, "wide", 120)),
            check("disk", "Disk", detail="212 GB free: 3 Takes need 4 GB"),
            check("drops", "Dropouts", "warn" if level != "ok" else "ok", "2 drops in the last 10 minutes" if level != "ok" else "None in the last 10 minutes",
                  "Close the browser" if level != "ok" else ""),
            check("tuning", "Tuning", detail="All 7 strings within ±4 cents (worst: B −2)"),
            check("di", "Guitar input", detail="Peak -6.1 dBFS, playing at -18 dBFS (a pass 4 min ago)")]


def verdict(cs):
    fails, warns = (sum(c["level"] == k for c in cs) for k in ("fail", "warn"))
    return {"can_start": bool(cs) and not fails, "fails": fails, "warns": warns, "worst": "fail" if fails else "warn" if warns else "ok",
            "line": f"{fails} to fix before filming" if fails else f"Ready · {warns} warning{'s' if warns != 1 else ''}" if warns else "Ready to film"}


def take(n, score=None, clean=False, state="done", within=None, dropped=()):
    return {"n": n, "state": state, "score": score, "clean": clean, "dropped": list(dropped), "dir": f"/x/take-{n}", "take": n, "within_25ms": within}


ONE, TWO, THREE = take(1, 74, within=0.71), take(2, 91, True, within=0.9), take(3, 82, within=0.8)


def session(state, takes=(), n=1, left=None, keeper=None, message="", job=None):
    return {"state": state, "section": "s1", "name": "In the Name of God unison", "of": 3, "n": n, "takes": list(takes), "left_s": left,
            "keeper": keeper, "message": message, "job": job, "started": "", "live": True}


def film_state(folder, sess=None, cs=None, **kw):
    cs = checks(folder) if cs is None else cs
    return {"open": True, "song": "", "section": "s1", "name": "In the Name of God unison", "checks": cs, "verdict": verdict(cs),
            "sections": [{"id": "s1", "name": "Unison", "seconds": 42, "keeper": False}, {"id": "s2", "name": "Solo", "seconds": 55, "keeper": True}],
            "checking": False, "session": sess, "message": "", "handoff_in": None, "checked_ms": 800,
            "view": "session" if sess else "preflight", **kw}


def a_take(folder, n, **kw):
    return {"dir": f"/x/take-{n}", "name": "In the Name of God unison", "section": "s1", "take": n, "recorded": f"2026-12-{10 + n} 20:1{n}:00",
            "seconds": 42, "keeper": False, "kept": False, "angles": ["fretboard", "picking", "wide"], "dropped": [], "short": "",
            "thumb": "", "preview": True, "job": None, "warnings": [], "qc": None, "youtube": None, **kw}


def takes_state(takes=(), **kw):
    return {"takes": list(takes), "section": "s1", "playing": "", "busy": {}, "message": "", "youtube": {"signed_in": False, "client_secret": False, "channel": ""},
            "confirm": "", "short": {}, "upload_confirm": "", **kw}


def some_takes(folder):
    qc = {"state": "ok", "line": "all 12 checks passed"}
    return [a_take(folder, 6, job={"state": "running", "progress": 0.4, "note": "cutting"}),
            a_take(folder, 5, dropped=["picking"]),
            a_take(folder, 4, keeper=True, kept=True, short="/x/4.mp4", thumb=frame(folder, "t4", 210), qc=qc),
            a_take(folder, 3, short="/x/3.mp4", thumb=frame(folder, "t3", 20), qc={"state": "fail", "line": "2 problems: the wide camera froze"}),
            a_take(folder, 2, short="/x/2.mp4", thumb=frame(folder, "t2", 300), qc=qc, youtube={"url": "https://youtu.be/x", "privacy": "private", "comment": True, "thumbnail": True}),
            a_take(folder, 1, job={"state": "failed", "progress": 0, "note": "the disk was full"})]


def scenes(folder):
    """{name: (QML file, {context property: values to put})}"""
    def film(*a, **kw):
        return "FilmItPanel", {"filming": {"state": film_state(folder, *a, **kw)}}

    def st(**kw):
        return "StudioView", {"studio": kw}
    song = {"id": "a", "title": "As I Am", "artist": "Dream Theater", "duration": 260.0, "backing": "ready", "backingText": "Backing ready", "progress": 1.0, "error": ""}
    return {
        "film-checking": film(cs=[], checking=True), "film-ready": film(), "film-warn": film(cs=checks(folder, "warn")),
        "film-fix": film(cs=checks(folder, "fail")), "film-none": film(cs=[], message="No Sections yet: make one in STUDIO", section="", name="", sections=[]),
        "film-starting": film(session("starting")),
        "film-recording": film(session("recording", [ONE, take(2, state="recording")], 2)),
        "film-scoring": film(session("scoring", [ONE, take(2)], 2)),
        "film-between": film(session("between", [ONE, TWO], 3, left=5.0)),
        "film-deciding": film(session("deciding", [ONE, TWO, THREE], 3)),
        "film-kept": film(session("done", [ONE, TWO, THREE], 3, keeper=TWO, job={"state": "waiting"}), handoff_in=6),
        "film-stopped": film(session("stopped", [take(1, state="stopped")], 2, message="No whole Take: nothing kept")),
        "film-failed": film(session("failed", [], 1, message="The recorder didn't start: the disk is full")),
        "takes": ("TakesPanel", {"takes": {"state": takes_state(some_takes(folder))}}),
        "takes-none": ("TakesPanel", {"takes": {"state": takes_state()}}),
        "cameras-none": ("CamerasPanel", {}), "drops-none": ("DropsPanel", {}), "pipeline-none": ("PipelinePanel", {}),
        "studio-none": st(), "studio-broken": st(songs=[song], song={**song, "sections": [], "backings": {}, "suggested": {}},
                                               wave={"id": "a", "rate": 20, "duration": 260.0, "peaks": [], "error": "This song's sound can't be read."}),
    }


def world():
    """Every context property the panels read, idle."""
    s, i, f, v = str, int, float, "QVariant"
    return {
        "rig": bridge({"shortsAction": (s, s)}, shorts={"sections": [{"id": "s1", "name": "Unison"}, {"id": "s2", "name": "Solo"}], "current": "s1"},
                      colors=None, font="monospace"),
        "session": bridge({"done": (s,)}, state={"phase": "idle"}),
        "filming": bridge({"start": (), "stop": (), "next": (), "check": (), "handoff": (), "close": (), "choose": (s,), "filmSection": (s,)}, state={}),
        "takes": bridge({"show": (s,), "hear": (s,), "watch": (s,), "watchFile": (s,), "stop": (), "keep": (s,), "remove": (s,), "cancelConfirm": (),
                         "renderShort": (s,), "renderWith": (s, s), "renderWithout": (s, s, bool), "openShort": (s,), "closeShort": (), "signIn": (),
                         "upload": (s, bool), "cancelUpload": (), "recheck": (s,), "setMeta": (s, s), "resetMeta": ()}, state=takes_state()),
        "cameras": bridge({"addPhone": (), "addUsb": (s,), "save": (), "remove": (i,), "turn": (i,), "setField": (i, s, s)},
                          state={"angles": [], "devices": [], "message": "", "dirty": False}),
        "pipeline": bridge({"setOpen": (bool,)}, data={"songs": [], "lanes": [], "next": None, "counts": {}}),
        "health": bridge({"clearEvents": ()}, state={k: {"level": "ok", "detail": ""} for k in ("audio", "usb", "preset", "disk")}, events=[]),
        "doctor": bridge({"setOpen": (bool,)}, level="ok", headline="Everything is fine"),
        "studio": bridge({"open": (), "close": (), "toggle": (), "selectSong": (s,), "addSong": (s,), "playFrom": (f,), "playRange": (f, f), "setSource": (s,),
                          "askClaude": (s,), "cancelAsk": (), "queueBacking": (s,), "cancelBacking": (s,), "deleteSection": (s,), "setSectionSound": (s, s),
                          "setSectionPitch": (s, i), "clearSectionPitch": (s,), "saveSection": (v,), "snap": (f,), "place": (f,)},
                         songs=[], song={}, wave={"id": "", "rate": 20, "duration": 0, "peaks": []}, grid={"id": "", "state": "none"},
                         play={"playing": False, "pos": 0.0, "source": "song"}, ask={}, message="", startSection=""),
    }


class Stage:
    """One panel in a window over the stand-ins."""

    def __init__(self, scene, size, motion=False):
        self.folder = tempfile.mkdtemp(prefix="gm-film-", dir=os.environ.get("TMPDIR"))
        self.scenes, self.fakes, self.errors = scenes(self.folder), world(), []
        file, puts = self.scenes[scene]
        self.put(puts)
        self.engine = QQmlApplicationEngine()
        for k, v in self.fakes.items():
            self.engine.rootContext().setContextProperty(k, v)
        self.engine.warnings.connect(lambda ws: self.errors.extend(w.toString() for w in ws))
        w, h = (int(x) for x in size.split("x"))
        page = "" if file == "StudioView" else "page: true"
        self.engine.loadData(f"""
import QtQuick
import QtQuick.Window
Window {{
    id: win
    width: {w}; height: {h}; visible: true; color: Ui.c.background
    Binding {{ target: Ui; property: "width"; value: win.width }}
    Binding {{ target: Ui; property: "height"; value: win.height }}
    Component.onCompleted: Fx.off = {"false" if motion else "true"}
    {file} {{ objectName: "panel"; anchors.fill: parent; anchors.margins: Ui.margin; {page} }}
}}""".encode(), QUrl.fromLocalFile(str(QML / "FilmHarness.qml")))
        if not self.engine.rootObjects():
            sys.exit("\n".join(self.errors) or "the harness didn't load")
        self.win = self.engine.rootObjects()[0]
        self.panel = self.win.findChild(QObject, "panel")
        self.wait(250)

    def put(self, puts):
        for k, v in puts.items():
            self.fakes[k].put(**v)

    def scene(self, name):  # the state moves on, as the bridge would say it
        self.put(self.scenes[name][1])

    def wait(self, ms):
        QTest.qWait(ms)

    def items(self):
        def walk(it):
            for c in it.childItems():
                if c.isVisible() and c.opacity() > 0.02:
                    yield c
                    yield from walk(c)
        return walk(self.win.contentItem())

    def named(self, name):
        return [i for i in self.items() if i.objectName() == name]

    def texts(self):
        return [i.property("text") for i in self.items() if i.inherits("QQuickText") and i.property("text")]

    def buttons(self):
        return {i.property("text") or i.property("icon"): i for i in self.items() if i.metaObject().className().startswith("UiButton_")}

    def click(self, item):
        p = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
        QTest.mouseClick(self.win, Qt.LeftButton, Qt.NoModifier, QPoint(int(p.x()), int(p.y())))
        self.wait(30)

    def take_calls(self, name):
        calls, self.fakes[name].calls[:] = list(self.fakes[name].calls), []
        return calls


def snap(scene, size, out, at=None):
    before = {"film-kept": "film-deciding", "film-between": "film-scoring", "film-recording": "film-starting"}.get(scene, scene)
    s = Stage(before if at is not None else scene, size, motion=at is not None)
    if at is not None and before != scene:
        s.wait(1200)
        s.scene(scene)
        s.wait(at)
    s.wait(0 if at is not None else 300)
    s.win.grabWindow().save(out)
    print("\n".join(sorted(set(s.errors))) or out)


def bench(scene, size, n=60):
    """The offscreen render's cost: grabWindow() is one frame (polish, sync, render, read back). The software
    renderer paints only what changed, so the window's color changes a hair each time: the whole of it is painted."""
    s = Stage(scene, size, motion=True)
    s.wait(1500)
    swaps = []
    s.win.afterRendering.connect(lambda: swaps.append(1), Qt.DirectConnection)

    def run(tick):
        ts = []
        for i in range(n):
            t = time.perf_counter()
            if tick:
                s.scene(scene)
            s.win.setColor(QColor(26, 27, 38 + 20 * (i % 2)))
            s.win.grabWindow()
            ts.append((time.perf_counter() - t) * 1000)
        ts.sort()
        return {"median_ms": round(ts[n // 2], 2), "p95_ms": round(ts[int(n * 0.95)], 2)}
    still, ticking = run(False), run(True)
    swaps.clear()
    s.wait(2000)
    print(json.dumps({"scene": scene, "size": size, "still": still, "state_tick": ticking, "idle_frames_per_s": len(swaps) / 2}))


if __name__ == "__main__":
    app = QGuiApplication(sys.argv[:1])
    mode, *rest = sys.argv[1:]
    if mode == "snap":
        snap(*rest[:3], at=int(rest[rest.index("--at") + 1]) if "--at" in rest else None)
    elif mode == "bench":
        bench(*rest[:2])
