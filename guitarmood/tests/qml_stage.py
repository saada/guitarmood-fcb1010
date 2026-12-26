"""The PLAY / TONE / Tuner / Guitars screens alone, offscreen, on a fake rig (D119). No rig, no display, nothing of the
owner's read or written: rig.setKnob, tone.say and the rest are recorded, never carried out.

  python qml_stage.py SCENARIO            what tests/test_stage.py reads (JSON on the last line)
  python qml_stage.py bench [QML_DIR]     ms per update + frame of each screen (another checkout's qml/ for a baseline)
"""

import json
import os
import sys
import time
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"  # forced: a desktop session exports its own, and this must never open a window there
for name in ("QT_SCALE_FACTOR", "QT_SCREEN_SCALE_FACTORS", "WAYLAND_DISPLAY", "DISPLAY"):
    os.environ.pop(name, None)
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))

from PySide6.QtCore import Property, QObject, QPoint, QPointF, Qt, QUrl, Signal, Slot  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQml import QQmlExpression  # noqa: E402
from PySide6.QtQuick import QQuickView  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from guitarmood import gear, theme  # noqa: E402

QML = HERE.parent / "src/guitarmood/qml"
STRINGS = [("B", 61.74), ("E", 82.41), ("A", 110.0), ("D", 146.83), ("G", 196.0), ("B", 246.94), ("E", 329.63)]


class Fake(QObject):
    """A context property: its values by name, and every slot call the screen makes, in `calls`. Each kind has its own
    `changed` signal."""

    def __init__(self, **values):
        super().__init__()
        self.values, self.calls = values, []

    def put(self, **values):
        self.values.update(values)
        self.changed.emit()


def prop(name, default, changed):
    return Property("QVariant", lambda self: self.values.get(name, default), notify=changed)


def slot(name, *types):
    def call(self, *a):
        self.calls.append([name, *[round(x, 4) if isinstance(x, float) else x for x in a]])
    return Slot(*types, name=name)(call)


class FakeRig(Fake):
    changed = Signal()
    colors, font = prop("colors", theme.palette(), changed), prop("font", "monospace", changed)
    status, state, pedals = prop("status", {"knob": {}}, changed), prop("state", {}, changed), prop("pedals", {}, changed)
    pressSwitch, setKnob, previewKnob = slot("pressSwitch", int), slot("setKnob", str, float), slot("previewKnob", str, float)
    resetKnobs = slot("resetKnobs", "QVariantList")
    toggleTuner, setA4 = slot("toggleTuner"), slot("setA4", float)
    selectGuitar, selectVoice, deleteGuitar = slot("selectGuitar", str), slot("selectVoice", str, str), slot("deleteGuitar", str)
    startCalibration, finishCalibration, cancelCalibration = slot("startCalibration", str), slot("finishCalibration"), slot("cancelCalibration")
    applyCalibration, saveToneReference = slot("applyCalibration", str, str), slot("saveToneReference")
    measureNoise, cancelNoise = slot("measureNoise", str), slot("cancelNoise")


class FakeTone(Fake):
    changed = Signal()
    state = prop("state", {}, changed)
    say, ab, reset, undoLast = slot("say", str), slot("ab", str), slot("reset"), slot("undoLast")
    setShown, show, hide = slot("setShown", bool), slot("show"), slot("hide")


# ---------------------------------------------------------------- the data
def entry(role, on, sw=0, daw=None, name="", **block):
    return {"role": role, "name": name or role.title(), "label": block.get("label", ""), "detail": "", "on": on, "daw": False,
            "sw": sw, "side": "", "gear": gear.describe({"role": role, "label": block.get("label", ""),
                                                          "_block": {"role": role, **block}}, {}, daw)}


def eruption(boost=False, delay=True, tuner=False, mix=0.12):
    return [entry("guitar", True, label="JP70"), entry("tuner", tuner, 10), entry("gate", True, daw={"threshold_db": -66.0}),
            entry("wah", False, 6), entry("boost", boost, 8, label="Ibanez TS9 clean push, D0 T6 L10"),
            entry("amp", True, label="Marshall 1959HW Plexi, 180 V, dimed"), entry("cab", True, label="Marshall 1960TV 4x12 G12H"),
            entry("echo", delay, 9, type="echo", delay_ms=300, feedback=0.3, mix=mix),
            entry("ambience", True, type="ir", mix=0.1, trim_seconds=2), entry("hicut", True, daw={"hz": 7000.0})]


def clean():  # another sound: fewer pieces, other pieces
    return [entry("guitar", True, label="JP70"), entry("gate", True, daw={"threshold_db": -66.0}),
            entry("amp", True, label="Fender Twin Reverb, V4 T6 M5 B4"), entry("cab", True, label="Fender Twin 2x12 Jensen"),
            entry("chorus", True, 7, daw={"rate_hz": 0.8, "depth_ms": 2.0, "mix": 0.4})]


def reading(cents=None, si=2, held=False, tuned=(), hz=109.4):
    near = cents is not None
    return {"on": True, "pitched": near, "live": near, "note": STRINGS[si][0], "octave": 2, "cents": cents or 0.0, "hz": hz,
            "held": held, "inTune": near and abs(cents) <= 2, "level_db": -20.0, "a4": 440.0, "guitar": "Sterling JP70",
            "string": si if near else -1, "stringCents": cents,
            "strings": [{"name": n, "hz": h, "cents": cents if near and i == si else None, "near": near and i == si,
                         "tuned": i in tuned} for i, (n, h) in enumerate(STRINGS)]}


FADERS = [("in_db", "drive", 0.5), ("eq_100", "100", 0.5), ("eq_250", "250", 0.5), ("eq_3k5", "3.5k", 0.5), ("eq_8k", "8k", 0.5)]


def tone_state(live=True, busy="", on="b", moved=False, **more):
    """ToneBridge.state for a sound with three words; `moved`: "fatter" has been said."""
    at = {"eq_100": 0.5417, "eq_250": 0.5625, "eq_3k5": 0.4792} if moved else {}
    word = lambda w, ok=True, **to: {"word": w, "why": f"why {w}", "does": "", "ok": ok, "reason": "" if ok else "already at its limit", "to": to}  # noqa: E731
    return {"stem": "27-eruption", "name": "Eruption", "live": live, "why": "" if live else "display only", "busy": busy, "error": "",
            "shape": [{"col": c, "label": s, "name": s, "at": at.get(c, v), "a": v, "shipped": v, "text": ""} for c, s, v in FADERS],
            "vocab": ["fatter", "brighter", "wetter"],
            "words": [word("fatter", eq_100=0.5417, eq_250=0.5625, eq_3k5=0.4792), word("brighter", eq_3k5=0.5417, eq_8k=0.5625),
                      word("wetter", ok=False)],
            "last": {}, "ab": {"ok": moved, "on": on}, "shipped": not moved, "changes": [], "canUndo": moved, **more}


def guitars(active="boden", cal=None, noise=None):
    """rig.guitars: the JP70, a matched guitar with two voices, one not matched yet."""
    base = {"error": "", "setting": "", "summary": "", "reference": False, "calibrated": True, "quality": "", "at": "", "mode": "tone",
            "saved": True, "shipped": True, "voices": [], "voice": "", "gate": -61.0, "gateMeasured": True, "gateFloor": -70.0,
            "image": "", "look": {}, "eq": [-2, 0.2, 1.4, 0.5, -1, 2], "gain": -5.1}
    items = [{**base, "id": "jp70", "name": "Sterling JP70", "reference": True, "saved": False},
             {**base, "id": "boden", "name": "Strandberg Boden", "voice": "2", "voices": [{"id": "1", "name": "Voice 1"}, {"id": "2", "name": "Voice 2"}]},
             {**base, "id": "strat", "name": "Player Strat", "calibrated": False, "shipped": False}]
    return {"active": active, "current": next(i for i in items if i["id"] == active), "items": items, "toneReference": True,
            "calibration": cal, "noise": noise, "instructions": "Pick each open string 4 times.", "noiseInstructions": "Mute the strings.",
            "bands": ["100", "250", "650", "1.6k", "3.5k", "8k"], "error": ""}


# ---------------------------------------------------------------- what tests/test_stage.py reads
def slots(root):
    """Each piece on the board by its role: is it on, does the cable reach it, how lit is it."""
    out = {}
    for i, m in enumerate(js_list(root.property("chain"))):
        g = find(root, f"gear-{i}")
        out[m["role"]] = {k: g.property(k) for k in ("on", "through", "reached")} | {"glow": round(g.property("glow"), 2)}
    return out


def js_list(v):
    return v.toVariant() if hasattr(v, "toVariant") else v


NEW = ["double", "modulation", "delay", "reverb", "something-else"]  # blocks this app has no drawing for yet


def s_board():
    rig = FakeRig()
    v = open_view("Pedalboard", {"chain": eruption()}, (1600, 300), rig=rig)
    root, out = v.rootObject(), {}
    QTest.qWait(600)
    out["start"] = slots(root)
    boost = need(v, "gear-4")
    click(v, find(boost, "footswitch"))
    out["pressed"] = list(rig.calls)
    root.setProperty("chain", eruption(boost=True))
    out["same tick"] = slots(root)["boost"]
    QTest.qWait(500)
    out["on"] = slots(root)["boost"]
    out["kept"] = find(v.rootObject(), "gear-4") is boost
    root.setProperty("chain", eruption(tuner=True))
    root.setProperty("tuning", True)
    QTest.qWait(400)
    out["tuning"] = slots(root)
    root.setProperty("tuning", False)
    root.setProperty("chain", clean())
    QTest.qWait(700)
    out["clean"] = slots(root)
    js(v, "Fx.off = true")
    root.setProperty("chain", eruption(boost=True))
    QGuiApplication.processEvents()
    out["no motion"] = slots(root)["boost"]
    js(v, "Fx.off = false")
    new = [entry("guitar", True, label="JP70"), entry("amp", True, label="Marshall 1959HW Plexi")]
    new += [entry(r, r != "modulation", name=r.title()) for r in NEW]
    root.setProperty("chain", new)
    QTest.qWait(700)
    gear_ = [need(v, f"gear-{i}") for i in range(len(new))]
    out["any list"] = [[m["role"], g.property("through"), g.width() > 0] for m, g in zip(new, gear_)]
    out["left to right"] = all(a.x() + a.width() <= b.x() + 0.5 for a, b in zip(gear_, gear_[1:]))
    return out | {"warned": v.warned}


def s_tuner():
    v = open_view("TunerView", {"t": reading(-9.5)}, (1440, 900), rig=FakeRig())
    root, out = v.rootObject(), {"words": {}}
    QTest.qWait(300)
    needle, meter = need(v, "tunerNeedle"), need(v, "tunerMeter")
    at = lambda: round(needle.mapToItem(meter, QPointF(needle.width() / 2, 0)).x() / meter.width(), 4)  # noqa: E731
    out["at"] = []
    for cents in (-40, -9.5, 0, 25):
        root.setProperty("t", reading(cents))
        out["at"].append([cents, at()])      # read with no event loop in between
    QTest.qWait(400)
    out["later"] = at()
    for name, t in {"flat": reading(-9.5), "sharp": reading(12), "close": reading(0.5), "held": reading(0.5, held=True, tuned=(2,)),
                    "silent": reading(), "all": reading(0.5, si=6, held=True, tuned=range(7))}.items():
        root.setProperty("t", t)
        QGuiApplication.processEvents()
        out["words"][name] = need(v, "tunerWords").property("text")
    return out | {"warned": v.warned}


def s_tone():
    tone = FakeTone(state=tone_state())
    v = open_view("ToneView", {"page": True}, (1440, 900), rig=FakeRig(), tone=tone)
    out = {}
    QTest.qWait(600)
    find_at = lambda: round(need(v, "fader-eq_250").property("at"), 4)  # noqa: E731
    fader = need(v, "fader-eq_250")
    word = need(v, "word-fatter")
    out["start"] = [find_at(), fader.property("moved"), fader.property("aimed")]
    click(v, need(v, "word-wetter"))          # at its limit: says so, does nothing
    out["at its limit"] = [c for c in tone.calls if c[0] == "say"]
    QTest.mouseMove(v, middle(word))
    QTest.qWait(60)
    out["aimed"] = [find_at(), fader.property("moved"), fader.property("aimed")]
    click(v, word)
    tone.put(state=tone_state(busy="fatter"))
    QTest.qWait(500)
    out["tapped"] = find_at()
    click(v, need(v, "word-brighter"))        # one at a time
    tone.put(state=tone_state(moved=True))
    QTest.qWait(400)
    out["landed"] = [find_at(), fader.property("moved")]
    click(v, need(v, "tone-a"))
    tone.put(state=tone_state(moved=True, on="a"))
    QTest.qWait(500)
    out["before"] = find_at()
    click(v, need(v, "tone-b"))
    tone.put(state=tone_state(moved=True))
    a = need(v, "tone-a")
    QTest.mousePress(v, Qt.LeftButton, Qt.NoModifier, middle(a))
    QTest.qWait(450)
    QTest.mouseRelease(v, Qt.LeftButton, Qt.NoModifier, middle(a))
    out["kept"] = need(v, "fader-eq_250") is fader
    out["calls"] = [c for c in tone.calls if c[0] != "setShown"]
    tone.put(state=tone_state(stem="28-panama", name="Panama", words=[], shape=[]))   # another sound, not worked out yet
    QGuiApplication.processEvents()
    out["next sound"] = [find(v.rootObject(), "word-fatter") is word, find(v.rootObject(), "fader-eq_250") is fader]
    tone.put(state=tone_state(live=False))
    tone.calls.clear()
    click(v, word)
    out["rig off"] = [c for c in tone.calls if c[0] != "setShown"]
    return out | {"warned": v.warned}


def s_guitars():
    rig = FakeRig()
    v = open_view("GuitarPanel", {"guitars": guitars()}, (1440, 900), rig=rig)
    root, out = v.rootObject(), {}
    QTest.qWait(600)
    click(v, need(v, "guitar-strat"))
    out["picked"] = list(rig.calls)
    out["steps"] = {}
    done = {"phase": "done", "result": {"level_db": 5.1, "warnings": []}, "summaryTone": "x", "toneEq": [0, 0, 0, 0, 0, 0]}
    for name, cal in {"resting": None, "listening": {"phase": "listening", "played": 12, "target": 30, "level_db": -18, "peak_db": -9, "note": "E2"},
                      "analysing": {"phase": "analysing"}, "done": done}.items():
        root.setProperty("guitars", guitars(cal=cal))
        QGuiApplication.processEvents()
        out["steps"][name] = [root.property("step"), root.property("closable"), need(v, "matchResult").isVisible()]
    rig.calls.clear()
    root.setProperty("guitars", guitars(cal={"phase": "listening", "played": 12, "target": 30, "level_db": -18, "peak_db": -9, "note": ""}))
    QTest.qWait(100)
    click(v, need(v, "guitar-jp70"))         # not while it listens
    out["while listening"] = list(rig.calls)
    return out | {"warned": v.warned}


KEEP = []  # a view and its fakes, until the process ends: a fake collected first reads as null in the view's bindings


def open_view(name, props, size, qml=QML, **ctx):
    view = QQuickView()
    KEEP.append((view, ctx))
    view.setResizeMode(QQuickView.SizeRootObjectToView)
    view.warned = []
    view.engine().warnings.connect(lambda ws: view.warned.extend(w.toString() for w in ws))
    for k, v in ctx.items():
        view.rootContext().setContextProperty(k, v)
    view.setInitialProperties(props)
    view.resize(*size)
    view.setSource(QUrl.fromLocalFile(str(Path(qml) / f"{name}.qml")))
    if view.status() != QQuickView.Ready:
        sys.exit("\n".join(e.toString() for e in view.errors()))
    js(view, "Ui.width = %d; Ui.height = %d" % size)
    view.show()
    QTest.qWaitForWindowExposed(view)
    return view


def js(view, code):
    ex = QQmlExpression(view.engine().contextForObject(view.rootObject()), view.rootObject(), code)
    out = ex.evaluate()
    if ex.hasError():
        sys.exit(f"{code}: {ex.error().toString()}")
    return out[0] if isinstance(out, tuple) else out


def find(item, name):
    if item.objectName() == name:
        return item
    return next((hit for c in item.childItems() if (hit := find(c, name))), None)


def need(view, name):
    it = find(view.rootObject(), name)
    if it is None:
        sys.exit(f"no {name} on screen")
    return it


def middle(it, fy=0.5):
    return it.mapToScene(QPointF(it.width() / 2, it.height() * fy)).toPoint()


def click(view, it, fy=0.5):
    QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, middle(it, fy))


def ring(view, step, n=40):
    """CPU ms of one update and the frame it makes: median and 95th of n (CPU time: other work on the machine doesn't count)."""
    ms = []
    for i in range(n):
        t = time.process_time()
        step(i)
        QGuiApplication.processEvents()
        view.grabWindow()
        ms.append((time.process_time() - t) * 1000)
    ms.sort()
    return {"p50": round(ms[len(ms) // 2], 2), "p95": round(ms[int(len(ms) * 0.95)], 2)}


def bench(qml):
    out = {}
    rig = FakeRig()
    v = open_view("Pedalboard", {"chain": eruption()}, (1050, 210), qml, rig=rig)
    root = v.rootObject()
    QTest.qWait(700)
    out["board, a knob or a pedal changes"] = ring(v, lambda i: root.setProperty("chain", eruption(boost=bool(i % 2), mix=0.1 + i / 1000)))
    out["board, another preset"] = ring(v, lambda i: root.setProperty("chain", clean() if i % 2 else eruption()), 20)
    QTest.qWait(700)
    out["board, still"] = ring(v, lambda i: root.update())
    v.close()
    v = open_view("TunerView", {"t": reading(-9.5)}, (1440, 900), qml, rig=rig)
    root = v.rootObject()
    QTest.qWait(300)
    out["tuner, a reading"] = ring(v, lambda i: root.setProperty("t", reading(-9.5 + i / 10)))
    v.close()
    tone = FakeTone(state=tone_state())
    v = open_view("ToneView", {"page": True}, (1440, 900), qml, rig=rig, tone=tone)
    QTest.qWait(700)
    out["tone, a word lands"] = ring(v, lambda i: tone.put(state=tone_state(moved=bool(i % 2))))
    v.close()
    v = open_view("GuitarPanel", {"guitars": guitars()}, (1440, 900), qml, rig=rig)
    root = v.rootObject()
    QTest.qWait(700)
    out["guitars, listening"] = ring(v, lambda i: root.setProperty("guitars", guitars(cal={
        "phase": "listening", "played": i / 2, "target": 30, "level_db": -18 - i % 5, "peak_db": -9, "note": "E2"})))
    v.close()
    print(json.dumps(out))


app = QGuiApplication.instance() or QGuiApplication(sys.argv)
if __name__ == "__main__" and sys.argv[1] == "bench":
    bench(Path(sys.argv[2]) if len(sys.argv) > 2 else QML)
elif __name__ == "__main__":
    print(json.dumps(globals()["s_" + sys.argv[1]]()))
