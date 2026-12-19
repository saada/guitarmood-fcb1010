"""D92's pedalboard stress chains (pedals with 1-6 knobs, long names, a 6-knob amp, knobs off their default)
rendered in the slot Main.qml gives the Pedalboard since D93: the slot's height sets s (s = height / 140).
Measures every knob (D92's audit: drawn past its pedal, overlapping labels, smallest label) and every
visible Text on the board (the smallest font, the 11 px floor), and writes a contact sheet per chain.

  uv run --project guitarmood python experiments/d96/board_slots.py OUT_DIR [--qml DIR]

--qml: another checkout's qml/ folder (the before: `git archive` of main's guitarmood/src/guitarmood/qml).
Heights: 108 (dp(120) at Ui.scale 0.9, the slot's floor), 123 (1920x540), 154 (1024x640), 189 (1280x800,
960x1080), 210 (1440x900) and 252 px (1920x1080); the board 1000 px wide (it scrolls sideways past that)."""

import csv
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
REPO = HERE.parents[2]
HEIGHTS = [108, 123, 154, 189, 210, 252]
WIDTH = 1000


def d92():
    spec = importlib.util.spec_from_file_location("d92_board_sizes", REPO / "experiments/d92/board_sizes.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def child(qml_dir, out):
    from PySide6.QtCore import QObject, Property, Signal, Slot, QUrl
    from PySide6.QtGui import QGuiApplication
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

    bench = d92()
    app = QGuiApplication(sys.argv)
    rig = FakeRig()

    def texts(item, acc):
        if item.isVisible() and item.metaObject().className().startswith("QQuickText") and item.property("text"):
            acc.append(item.property("font").pixelSize())
        for c in item.childItems():
            texts(c, acc)
        return acc

    for h in HEIGHTS:
        for name, chain in bench.chains().items():
            view = QQuickView()
            view.rootContext().setContextProperty("rig", rig)
            view.setInitialProperties({"chain": chain, "c": theme.palette(), "u": 1.0,
                                       "fontFamily": "JetBrainsMono Nerd Font"})
            view.setSource(QUrl.fromLocalFile(str(Path(qml_dir) / "Pedalboard.qml")))
            if view.status() != QQuickView.Ready:
                sys.exit("\n".join(e.toString() for e in view.errors()))
            view.setResizeMode(QQuickView.SizeRootObjectToView)
            view.setColor("#1a1b26")
            view.resize(WIDTH, h)
            view.show()
            QTest.qWait(200)
            root = view.rootObject()
            view.grabWindow().save(str(Path(out) / f"{h}-{name}.png"))
            fonts = texts(root, [])
            flick = next(c for c in root.childItems() if c.metaObject().className().startswith("QQuickFlickable"))
            print(json.dumps({"height": h, "s": round(h / 140, 3), "chain": name, **bench.audit(root),
                              "font_min": round(min(fonts), 1), "under_11": sum(1 for f in fonts if f < 11),
                              "texts": len(fonts), "chain_w": round(flick.property("contentWidth"))}))
            view.close()


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    qml = Path(sys.argv[sys.argv.index("--qml") + 1]) if "--qml" in sys.argv else REPO / "guitarmood/src/guitarmood/qml"
    r = subprocess.run([sys.executable, str(HERE), "--child", str(qml), str(out)], capture_output=True, text=True,
                       env=dict(os.environ, QT_QPA_PLATFORM="offscreen", OMP_NUM_THREADS="1"))
    rows = [json.loads(line) for line in r.stdout.splitlines() if line.startswith("{")]
    if not rows:
        sys.exit(r.stderr[-2000:])
    with open(out / "board-slots.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    bench = d92()
    for name in bench.chains():
        sheet(out, name)
    for row in rows:
        print(row)


def sheet(out, name):
    from PySide6.QtCore import QRect, Qt
    from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter
    QGuiApplication.instance() or QGuiApplication([])
    imgs = [(h, QImage(str(out / f"{h}-{name}.png"))) for h in HEIGHTS]
    imgs = [(h, i) for h, i in imgs if not i.isNull()]
    label_h = 22
    page = QImage(WIDTH, sum(i.height() + label_h + 8 for _, i in imgs), QImage.Format_RGB32)
    page.fill(QColor("#0e0f14"))
    p = QPainter(page)
    p.setFont(QFont("monospace", 11))
    y = 0
    for h, i in imgs:
        p.setPen(QColor("#e0e0e0"))
        p.drawText(QRect(6, y, WIDTH, label_h), Qt.AlignVCenter, f"slot {h} px  (s = {h / 140:.2f})")
        p.drawImage(0, y + label_h, i)
        y += i.height() + label_h + 8
    p.end()
    page.save(str(out / f"sheet-{name}.png"))


if __name__ == "__main__":
    if sys.argv[1] == "--child":
        sys.path.insert(0, str(REPO / "guitarmood/src"))
        child(sys.argv[2], sys.argv[3])
    else:
        main()
