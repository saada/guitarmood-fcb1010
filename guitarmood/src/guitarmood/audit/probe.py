"""The layout audit's probe: inside a running GuitarMood, resize the window through a list of sizes and,
at each one, save a PNG and a JSON dump of every visible QML item's scene geometry (D93).

app.py attaches it when GUITARMOOD_AUDIT is set (tools/layout_audit.py does that, one process per panel):

  GUITARMOOD_AUDIT=OUTDIR              where <tag>@<W>x<H>[@<dpr>x].png / .json go
  GUITARMOOD_AUDIT_SIZES=640x400,...   the logical window sizes, in order
  GUITARMOOD_AUDIT_TAG=history         the file names' prefix (the panel)
  GUITARMOOD_SNAPSHOT_MS=2500          how long the app settles before the first size

The dump is raw geometry, not judgement: audit/lint.py reads it (so the rules are testable on their own).
Each item: its paint-order index, parent, QML type, objectName, kind, scene rect, effective opacity, clip,
and per kind: a Text's text, font pixel size, elide, wrap, content size and ink rect; a Rectangle's fill
alpha, border and radius; a Flickable's content size, origin and interactivity; a MouseArea's enabled
and accepted buttons. An item may carry `property var audit: "exempt"` (or a list of rule names, or
"action") to opt out of rules or mark a modal's action button; the dump records it.
"""

import json
import os
from pathlib import Path

from PySide6.QtCore import Q_ARG, Q_RETURN_ARG, QMetaObject, Qt, QTimer, QUrl
from PySide6.QtQml import QQmlComponent, QQmlEngine

_WALKER = r"""
import QtQuick
import QtQuick.Layouts
QtObject {
    function typeName(o) { return String(o).replace(/\(.*$/, "").replace(/_QML(TYPE)?_\d+$/, "") }
    function kind(o) {
        if (o instanceof Text) return "text"
        if (o instanceof TextInput || o instanceof TextEdit) return "input"
        if (o instanceof MouseArea) return "mouse"
        if (o instanceof Flickable) return "flick"
        if (o instanceof Rectangle) return "rect"
        if (o instanceof Image) return "image"
        if (o instanceof Row || o instanceof Column || o instanceof Flow || o instanceof Grid
            || o instanceof RowLayout || o instanceof ColumnLayout || o instanceof GridLayout) return "layout"
        return "item"
    }
    function r1(v) { return Math.round(v * 10) / 10 }
    function sceneRect(o, x, y, w, h) {
        const p = o.mapToItem(null, x, y)
        return [r1(p.x), r1(p.y), r1(w), r1(h)]
    }
    function dump(root) {
        const items = []
        function walk(o, parent, depth, opacity, scroll) {
            if (!o.visible) return
            const op = opacity * o.opacity
            if (op < 0.02) return
            const k = kind(o)
            const rec = { i: items.length, parent: parent, depth: depth, type: typeName(o), name: o.objectName || "",
                          kind: k, rect: sceneRect(o, 0, 0, o.width, o.height), opacity: r1(op * 100) / 100,
                          clip: !!o.clip, z: o.z, scroll: scroll }
            if (o.audit !== undefined && o.audit !== null) rec.audit = o.audit
            if (k === "text") {
                rec.text = String(o.text || "").replace(/<[^>]+>/g, "").replace(/\s+/g, " ").trim().slice(0, 120)
                rec.px = o.font.pixelSize > 0 ? o.font.pixelSize : r1(o.font.pointSize * 96 / 72)
                rec.elide = o.elide; rec.wrap = o.wrapMode; rec.fit = o.fontSizeMode; rec.minPx = o.minimumPixelSize
                rec.truncated = !!o.truncated; rec.lines = o.lineCount; rec.maxLines = o.maximumLineCount
                const cw = o.contentWidth, ch = o.contentHeight
                rec.content = [r1(cw), r1(ch)]
                const ha = o.effectiveHorizontalAlignment, va = o.verticalAlignment
                const lp = o.leftPadding, rp = o.rightPadding, tp = o.topPadding, bp = o.bottomPadding
                let x = lp, y = tp
                if (ha & Text.AlignRight) x = o.width - rp - cw
                else if (ha & Text.AlignHCenter) x = lp + (o.width - lp - rp - cw) / 2
                if (va & Text.AlignBottom) y = o.height - bp - ch
                else if (va & Text.AlignVCenter) y = tp + (o.height - tp - bp - ch) / 2
                rec.ink = sceneRect(o, x, y, cw, ch)
            } else if (k === "input") {
                rec.text = String(o.text || "").slice(0, 80); rec.px = o.font.pixelSize
                rec.enabled = !!o.enabled; rec.readOnly = !!o.readOnly
            } else if (k === "mouse") {
                rec.enabled = !!o.enabled; rec.buttons = o.acceptedButtons
            } else if (k === "rect") {
                rec.fill = o.gradient ? 1 : r1(o.color.a * 100) / 100
                rec.border = o.border.color.a > 0.05 ? o.border.width : 0
                rec.radius = r1(o.radius)
            } else if (k === "flick") {
                rec.contentSize = [r1(o.contentWidth), r1(o.contentHeight)]
                rec.origin = [r1(o.originX), r1(o.originY)]
                rec.contentPos = [r1(o.contentX), r1(o.contentY)]
                rec.interactive = !!o.interactive
                rec.contentOrigin = sceneRect(o.contentItem, o.originX, o.originY,
                                              Math.max(o.contentWidth, o.width), Math.max(o.contentHeight, o.height))
            }
            items.push(rec)
            const me = rec.i
            const kids = []
            for (let n = 0; n < o.children.length; n++) kids.push([o.children[n], n])
            kids.sort((a, b) => (a[0].z - b[0].z) || (a[1] - b[1]))
            for (const [ch] of kids) walk(ch, me, depth + 1, op, k === "flick" ? me : scroll)
        }
        const kids = []
        for (let n = 0; n < root.children.length; n++) kids.push([root.children[n], n])
        kids.sort((a, b) => (a[0].z - b[0].z) || (a[1] - b[1]))
        for (const [ch] of kids) walk(ch, null, 0, 1, null)
        return JSON.stringify(items)
    }
}
"""


def walker(engine):
    """The QML object whose dump(root) walks the tree in JS, where every property reads as a plain value."""
    comp = QQmlComponent(engine)
    comp.setData(_WALKER.encode(), QUrl("audit-walker.qml"))
    obj = comp.create()
    if obj is None:
        raise RuntimeError(comp.errorString())
    QQmlEngine.setObjectOwnership(obj, QQmlEngine.CppOwnership)  # the JS collector must not take it
    obj.setParent(engine)
    obj._component = comp
    return obj


def dump(engine_walker, win):
    """Every visible item under the window's content item, in paint order, as plain dicts."""
    out = QMetaObject.invokeMethod(engine_walker, "dump", Qt.DirectConnection,
                                   Q_RETURN_ARG("QVariant"), Q_ARG("QVariant", win.contentItem()))
    return json.loads(out)


def attach(app, engine, win, out):
    """Resize through GUITARMOOD_AUDIT_SIZES, dumping each; then app.exit(0)."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    tag = os.environ.get("GUITARMOOD_AUDIT_TAG", "board")
    sizes = [tuple(map(int, s.lower().split("x"))) for s in os.environ.get("GUITARMOOD_AUDIT_SIZES", "1280x800").split(",") if s]
    settle = int(os.environ.get("GUITARMOOD_AUDIT_SETTLE_MS", "450"))
    jobs = list(sizes)
    walk = walker(engine)

    def name(w, h):
        dpr = win.devicePixelRatio()
        return f"{tag}@{w}x{h}" + (f"@{dpr:g}x" if abs(dpr - 1) > 0.01 else "")

    def resize():
        if not jobs:
            app.exit(0)
            return
        w, h = jobs[0]
        win.setWidth(w)
        win.setHeight(h)
        QTimer.singleShot(settle, lambda: settle_then(w, h))

    def settle_then(w, h):
        win.grabWindow()  # a frame: polish runs, Layouts and Flows take their final sizes
        QTimer.singleShot(settle // 2, lambda: record(w, h))

    def record(w, h):
        jobs.pop(0)
        try:
            img = win.grabWindow()
            stem = name(w, h)
            img.save(str(out / f"{stem}.png"))
            data = {"panel": tag, "size": [w, h], "window": [win.width(), win.height()],
                    "dpr": win.devicePixelRatio(), "items": dump(walk, win)}
            (out / f"{stem}.json").write_text(json.dumps(data))
        except Exception as e:  # noqa: BLE001 - one bad size must not lose the rest
            (out / f"{tag}@{w}x{h}.error").write_text(repr(e))
        resize()

    QTimer.singleShot(int(os.environ.get("GUITARMOOD_SNAPSHOT_MS", "2500")), resize)
