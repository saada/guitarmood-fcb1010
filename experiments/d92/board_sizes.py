"""Render GuitarMood's pedalboard (Pedalboard.qml) offscreen at many window sizes, with no rig: stress
chains (pedals with 1-6 knobs, long names, live knobs off their default) and a contact sheet per run.

  uv run --project guitarmood python experiments/d92/board_sizes.py OUT_DIR [--sizes 640x400,1920x1080@2 ...]
  uv run --project guitarmood python experiments/d92/board_sizes.py OUT_DIR --states
                                  the interactive states at 1280x800 and 800x500: a knob's readout at the
                                  scrolled board's right edge, a pedal's menu (states-<size>.png)
  uv run --project guitarmood python experiments/d92/board_sizes.py --app-sheet DIR OUT.png
                                  the whole window's snapshots (DIR/app-<size>.png, from GuitarMood's
                                  GUITARMOOD_SNAPSHOT, no rig) on one page, each scaled to 900 px wide

Each size runs in its own process (QT_SCALE_FACTOR is per process). The board gets the width and the
u that Main.qml gives it at that window size (Main's u formula; the card's width estimated from the
app's own render: W - 344 u, or W - 60 u when compact). OUT_DIR/<size>-<chain>.png per render,
OUT_DIR/sheet-<chain>.png the contact sheets (one row per size)."""

import csv
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
QML = HERE.parents[2] / "guitarmood/src/guitarmood/qml/Pedalboard.qml"
SIZES = ["640x400", "800x500", "960x1080", "1280x800", "1920x540", "1920x1080", "2560x1440", "1920x1080@2"]


def main_u(w, h):
    compact = w < 700 or h < 430
    wide = not compact and w > h * 1.45
    if compact:
        return min(1.6, max(0.55, min(w / 560, h / 380))), compact
    return min(1.6, max(0.45, min(w / (1760 if wide else 1320), h / 820))), compact


def chains():
    from guitarmood import gear, turns

    def live(knob, v, d, dial=None):
        s = turns.spec(knob, v, dial)
        s["def"] = d
        return s

    def stomp(model, knobs, brand="", body="#3c8d4f", ink="#f2f2e6", on=True, sw=0, sub=""):
        return {"role": "drive", "on": on, "sw": sw, "gear": {"type": "stomp", "brand": brand, "model": model, "sub": sub,
                                                              "body": body, "ink": ink, "knobs": knobs}}

    def k(name, v):
        return {"name": name, "value": v, "text": f"{v:g}"}

    guitar = {"role": "guitar", "on": True, "sw": 0, "gear": {"type": "jack", "model": "Boden Original N2.7", "sub": "+8.7 dB",
                                                               "look": {}, "image": "", "knobs": []}}
    amp = {"role": "amp", "on": True, "sw": 0, "gear": gear.describe({"role": "amp", "_block": {"label": "Marshall JCM800 2203, Gain 7, Bass 5, Mid 6, Treble 7, Presence 6"}})}
    amp6 = {"role": "amp", "on": True, "sw": 0, "gear": dict(amp["gear"], model="Mesa/Boogie Dual Rectifier Roadster",
                                                             knobs=[k("Gain", 7), k("Bass", 4), k("Middle", 6), k("Treble", 7), k("Presence", 6), k("Master", 3)])}
    cab = {"role": "cab", "on": True, "sw": 0, "gear": gear.describe({"role": "cab", "_block": {"label": "Cameron Webb's 4x12 Vintage 30s, SM57 and a Royer 121"}})}
    delay = {"role": "echo", "on": True, "sw": 8, "gear": gear.describe({"role": "echo", "_block": {"role": "echo", "type": "echo", "delay_ms": 380, "feedback": 0.3, "mix": 0.18}})}
    delay["gear"]["knobs"][2]["live"]["def"] = 0.12  # turned: off its default
    room = {"role": "ambience", "on": False, "sw": 9, "gear": gear.describe({"role": "ambience", "_block": {"role": "ambience", "type": "ir", "mix": 0.1, "trim_seconds": 2.2, "label": "Lexicon 480L Large Hall, long pre-delay"}})}
    room["gear"]["knobs"][0]["live"]["def"] = 0.1
    hicut = {"role": "hicut", "on": True, "sw": 0, "gear": gear.describe({"role": "hicut", "_block": {}}, daw_settings={"hz": 6000.0})}
    hicut["gear"]["knobs"][0]["live"]["def"] = 7000.0
    gate = {"role": "gate", "on": True, "sw": 0, "gear": gear.describe({"role": "gate", "_block": {}}, daw_settings={"threshold_db": -62, "measured": True})}
    wah = {"role": "wah", "on": False, "sw": 6, "gear": gear.describe({"role": "wah", "_block": {}})}
    one = stomp("Lift", [k("Level", 6)], body="#8a6d2b", ink="#fff4d6", sub="+3.8 dB")
    two = stomp("Octaver", [k("Sub", 6), k("Dry", 8)], brand="Boss", body="#e9e9e4", ink="#1d1d1d", sw=4)
    three = stomp("TS9", [k("Drive", 3), k("Tone", 6), k("Level", 8)], brand="Ibanez", sw=2)
    four = stomp("Big Muff Pi Triangle Reissue", [k("Volume", 7), k("Tone", 5), k("Sustain", 8), k("Blend", 4)], brand="Electro-Harmonix", body="#cfcfcf", ink="#b3262c", sw=3)
    five = stomp("SD-1", [k("Level", 7), k("Tone", 5), k("Drive", 2), k("Presence", 6), k("Bright", 3)], brand="Boss", body="#e5c32f", ink="#1d1d1d", sw=1)
    six = stomp("Fortin Grind Precision Boost", [k("Volume", 7), k("Gain", 5), k("Low", 6), k("Mid", 4), k("High", 6), k("Tight", 3)], brand="Fortin", body="#1e1e1e", ink="#d9d9d9", on=None, sw=5)
    return {
        "short": [guitar, gate, amp, cab, hicut],
        "knobs": [guitar, one, two, three, four, five, six, delay, room, hicut],
        "long": [guitar, gate, wah, three, four, amp6, cab, delay, room, six, five, two, one, hicut],
    }


def audit(root):
    """Measured on the rendered items: every knob (an item with `spec` and `turns`), its pedal (the
    item its row sits in) and its label's painted text. -> {knobs, outside, overlaps, label_px_min,
    label_rows}: knobs drawn past their pedal's edge, neighbouring labels that overlap, the smallest
    knob label (px), and how many different label lines the stompboxes' knobs sit on."""
    from PySide6.QtCore import QPointF

    knobs = []

    def walk(item):
        mo = item.metaObject()
        if mo.indexOfProperty("spec") >= 0 and mo.indexOfProperty("turns") >= 0 and item.isVisible():
            knobs.append(item)
        for c in item.childItems():
            walk(c)
    walk(root)
    out = {"knobs": len(knobs), "outside": 0, "overlaps": 0, "label_px_min": 99.0, "label_rows": set()}
    rows = {}
    for k in knobs:
        label = next(c for c in k.childItems() if c.metaObject().className().startswith("QQuickText"))
        pedal = k.parentItem().parentItem()
        px = label.property("font").pixelSize()
        if label.property("contentWidth") > label.width() + 0.5:  # (a HorizontalFit label never is)
            pass
        out["label_px_min"] = min(out["label_px_min"], px)
        cw = label.property("contentWidth")
        c = label.mapToScene(QPointF(label.width() / 2, 0))
        left, right = c.x() - cw / 2, c.x() + cw / 2
        p0, p1 = pedal.mapToScene(QPointF(0, 0)), pedal.mapToScene(QPointF(pedal.width(), 0))
        d0, d1 = k.mapToScene(QPointF(0, 0)), k.mapToScene(QPointF(k.width(), 0))
        if min(left, d0.x()) < p0.x() - 0.5 or max(right, d1.x()) > p1.x() + 0.5:
            out["outside"] += 1
        rows.setdefault(id(k.parentItem()), []).append((left, right))
        if pedal.height() > 0.6 * root.height():  # a stompbox (not the amp head's panel)
            out["label_rows"].add(round(c.y() - pedal.mapToScene(QPointF(0, 0)).y(), 1))
    for spans in rows.values():
        spans.sort()
        out["overlaps"] += sum(1 for a, b in zip(spans, spans[1:]) if b[0] < a[1] - 0.5)
    out["label_px_min"] = round(out["label_px_min"], 1)
    out["label_rows"] = len(out["label_rows"])
    return out


def child(size, out):
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQuick import QQuickView
    from PySide6.QtCore import QObject, Property, Signal, Slot

    from guitarmood import theme

    class FakeRig(QObject):
        changed = Signal()

        @Property("QVariantMap", notify=changed)
        def status(self):
            return {"knob": {}}

        @Property("QVariantMap", notify=changed)
        def pedals(self):
            return {}

        @Slot(str, float)
        def setKnob(self, *a):
            pass

        @Slot("QVariantList")
        def resetKnobs(self, *a):
            pass

        @Slot(int)
        def pressSwitch(self, *a):
            pass

    wh = size.split("@")[0]
    w, h = map(int, wh.split("x"))
    u, compact = main_u(w, h)
    board_w = w - (60 if compact else 344) * u
    app = QGuiApplication(sys.argv)
    rig = FakeRig()
    for name, chain in chains().items():
        view = QQuickView()
        view.rootContext().setContextProperty("rig", rig)
        view.setInitialProperties({"chain": chain, "c": theme.palette(), "u": u, "fontFamily": "JetBrainsMono Nerd Font",
                                   "width": board_w})
        view.setSource(QUrl.fromLocalFile(str(QML)))
        if view.status() != QQuickView.Ready:
            sys.exit("\n".join(e.toString() for e in view.errors()))
        root = view.rootObject()
        root.setHeight(root.implicitHeight())
        view.setColor(theme.palette()["background"] if "background" in theme.palette() else "#1a1b26")
        view.resize(int(board_w), int(root.implicitHeight()))
        view.show()
        app.processEvents()
        from PySide6.QtTest import QTest
        QTest.qWait(250)
        view.grabWindow().save(str(Path(out) / f"{size}-{name}.png"))
        print(json.dumps({"size": size, "chain": name, "u": round(u, 3), "board_w": round(board_w),
                          "board_h": round(root.height()), **audit(root)}))
        view.close()


def states(size, out):
    """Hover the last live knob with the board scrolled to its end, then right-click a pedal."""
    from PySide6.QtCore import QObject, Property, QPoint, QPointF, QUrl, Qt, Signal, Slot
    from PySide6.QtGui import QGuiApplication, QImage, QPainter
    from PySide6.QtQuick import QQuickView
    from PySide6.QtTest import QTest

    from guitarmood import theme

    class FakeRig(QObject):
        changed = Signal()

        @Property("QVariantMap", notify=changed)
        def status(self):
            return {"knob": {}}

        @Property("QVariantMap", notify=changed)
        def pedals(self):
            return {}

        @Slot(str, float)
        def setKnob(self, *a):
            pass

        @Slot("QVariantList")
        def resetKnobs(self, *a):
            pass

        @Slot(int)
        def pressSwitch(self, *a):
            pass

    w, h = map(int, size.split("x"))
    u, compact = main_u(w, h)
    board_w = w - (60 if compact else 344) * u
    app = QGuiApplication(sys.argv)
    rig = FakeRig()
    view = QQuickView()
    view.rootContext().setContextProperty("rig", rig)
    view.setInitialProperties({"chain": chains()["knobs"], "c": theme.palette(), "u": u,
                               "fontFamily": "JetBrainsMono Nerd Font", "width": board_w})
    view.setSource(QUrl.fromLocalFile(str(QML)))
    root = view.rootObject()
    root.setHeight(root.implicitHeight())
    view.resize(int(board_w), int(root.implicitHeight()))
    view.show()
    QTest.qWaitForWindowExposed(view)

    def find(item, name):
        if item.objectName() == name:
            return item
        return next((hit for c in item.childItems() if (hit := find(c, name))), None)

    flick = next(c for c in root.childItems() if c.metaObject().className().startswith("QQuickFlickable"))
    flick.setProperty("contentX", flick.property("contentWidth") - flick.width())
    QTest.qWait(100)
    shots = []
    knob = find(root, "knob-hicut.freq")
    QTest.mouseMove(view, knob.mapToScene(QPointF(knob.width() / 2, knob.width() / 2)).toPoint())
    QTest.qWait(150)
    shots.append(view.grabWindow())
    knob = find(root, "knob-delay.mix")
    QTest.mouseMove(view, knob.mapToScene(QPointF(knob.width() / 2, knob.width() / 2)).toPoint())
    QTest.qWait(150)
    shots.append(view.grabWindow())
    QTest.mouseMove(view, QPoint(2, 2))
    QTest.mouseClick(view, Qt.RightButton, Qt.NoModifier, knob.mapToScene(QPointF(knob.width() / 2, knob.height() * 2.2)).toPoint())
    QTest.qWait(150)
    shots.append(view.grabWindow())
    page = QImage(shots[0].width(), sum(i.height() + 6 for i in shots), QImage.Format_RGB32)
    page.fill(0x0e0f14)
    p = QPainter(page)
    y = 0
    for i in shots:
        p.drawImage(0, y, i)
        y += i.height() + 6
    p.end()
    page.save(str(Path(out) / f"states-{size}.png"))


def sheet(out, sizes, name):
    from PySide6.QtCore import Qt, QRect
    from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter
    QGuiApplication.instance() or QGuiApplication([])
    imgs = [(s, QImage(str(Path(out) / f"{s}-{name}.png"))) for s in sizes]
    imgs = [(s, i) for s, i in imgs if not i.isNull()]
    W = 1800
    label_h = 22
    scaled = [(s, i.scaledToWidth(min(W, i.width()), Qt.SmoothTransformation) if i.width() > W else i) for s, i in imgs]
    H = sum(i.height() + label_h + 8 for _, i in scaled)
    page = QImage(W, H, QImage.Format_RGB32)
    page.fill(QColor("#0e0f14"))
    p = QPainter(page)
    p.setFont(QFont("monospace", 11))
    y = 0
    for s, i in scaled:
        p.setPen(QColor("#e0e0e0"))
        p.drawText(QRect(6, y, W, label_h), Qt.AlignVCenter, f"{s}  ({i.width()}px shown)")
        p.drawImage(0, y + label_h, i)
        y += i.height() + label_h + 8
    p.end()
    page.save(str(Path(out) / f"sheet-{name}.png"))


def app_sheet(folder, out, sizes=SIZES, w=900):
    from PySide6.QtCore import QRect, Qt
    from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter
    QGuiApplication.instance() or QGuiApplication([])
    shots = [(s, QImage(str(Path(folder) / f"app-{s}.png"))) for s in sizes]
    shots = [(s, i.scaledToWidth(w, Qt.SmoothTransformation)) for s, i in shots if not i.isNull()]
    cols = 2
    rows = [shots[i:i + cols] for i in range(0, len(shots), cols)]
    heights = [max(i.height() for _, i in r) + 26 for r in rows]
    page = QImage(w * cols + 10 * (cols - 1), sum(heights), QImage.Format_RGB32)
    page.fill(QColor("#0e0f14"))
    p = QPainter(page)
    p.setFont(QFont("monospace", 12))
    y = 0
    for r, h in zip(rows, heights):
        for n, (s, i) in enumerate(r):
            p.setPen(QColor("#e0e0e0"))
            p.drawText(QRect(n * (w + 10) + 4, y, w, 24), Qt.AlignVCenter, s)
            p.drawImage(n * (w + 10), y + 24, i)
        y += h
    p.end()
    page.save(str(out))


if __name__ == "__main__":
    if sys.argv[1] == "--app-sheet":
        app_sheet(sys.argv[2], sys.argv[3])
        sys.exit(0)
    if sys.argv[1] == "--child":
        child(sys.argv[2], sys.argv[3])
        sys.exit(0)
    if sys.argv[1] == "--states-child":
        states(sys.argv[2], sys.argv[3])
        sys.exit(0)
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    if "--states" in sys.argv:
        for s in ("1280x800", "800x500"):
            r = subprocess.run([sys.executable, str(HERE), "--states-child", s, str(out)],
                               env=dict(os.environ, QT_QPA_PLATFORM="offscreen"), capture_output=True, text=True)
            print(r.returncode, r.stderr.strip()[-1500:])
        sys.exit(0)
    sizes = SIZES
    if "--sizes" in sys.argv:
        sizes = sys.argv[sys.argv.index("--sizes") + 1].split(",")
    rows = []
    for s in sizes:
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
        if "@" in s:
            env["QT_SCALE_FACTOR"] = s.split("@")[1]
        r = subprocess.run([sys.executable, str(HERE), "--child", s, str(out)], env=env, capture_output=True, text=True)
        print(r.stdout.strip() or r.stderr.strip()[-2000:])
        rows += [json.loads(line) for line in r.stdout.splitlines() if line.startswith("{")]
    if rows:
        with open(out / "audit.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    for name in ("short", "knobs", "long"):
        sheet(out, sizes, name)
