import QtQuick

// One measure over days, kept calm (PROGRESS, D72): a 2 px line with dots, or columns; hairline
// gridlines at 0, half and the top; the unit on the y labels; the day (and a second line, e.g. the
// speed) under each point; hover for the exact value. points: [{label, sub, v, tip}], v null = none.
//
// On Ui's tokens (D95): the axis text is Ui.caption (never under 11 px), the left gutter is as wide as
// the widest y label, the day labels thin out to what fits the width, and the plot is taller on a
// bigger screen (plotHeight).
Item {
    id: chart
    property string title
    property string unit: ""
    property var points: []
    property bool columns: false
    property real yMax: 100      // 0: a round number just above the data
    property color hue: Ui.c.cyan
    property string empty: "Nothing yet"
    property real plotHeight: Ui.dp(150)
    property int hover: -1
    readonly property bool hasData: (points || []).some(p => p.v !== null && p.v !== undefined)
    readonly property real yTop: yMax > 0 ? yMax : niceTop(Math.max.apply(null, [0].concat((points || []).map(p => p.v || 0))))
    readonly property real lineH: Math.ceil(axisFont.height)
    readonly property real gutterL: Math.ceil(yLabel.width) + Ui.gapS
    readonly property real gutterB: Ui.gapXs + ((points || []).some(p => !!p.sub) ? 2 * lineH + 2 : lineH) + Ui.gapXs
    readonly property real padT: Math.ceil(lineH / 2) + 2
    readonly property real padR: Math.max(Ui.gapM, Math.ceil(xLabel.width / 2) + 2)  // the newest day's label stays whole
    implicitHeight: titleText.implicitHeight + Ui.gapS + plotHeight

    function niceTop(v) {
        var steps = [5, 10, 15, 20, 30, 40, 60, 90, 120, 180, 240, 360, 480]
        for (var i = 0; i < steps.length; i++) if (v <= steps[i]) return steps[i]
        return Math.ceil(v / 120) * 120
    }
    function slot() { return (plot.width - gutterL - padR) / Math.max(1, points.length) }
    function xAt(i) { return gutterL + slot() * (i + 0.5) }
    function yAt(v) { return padT + (plot.height - padT - gutterB) * (1 - Math.max(0, Math.min(yTop, v)) / yTop) }
    function fmt(v) { return (Math.round(v * 10) / 10) + (unit ? " " + unit : "") }

    onPointsChanged: canvas.requestPaint()
    onHoverChanged: canvas.requestPaint()
    onYTopChanged: canvas.requestPaint()
    onGutterLChanged: canvas.requestPaint()
    onPadRChanged: canvas.requestPaint()

    FontMetrics { id: axisFont; font { family: Ui.font; pixelSize: Ui.caption } }
    TextMetrics { id: yLabel; font: axisFont.font; text: chart.fmt(chart.yTop) }  // the widest y label
    TextMetrics {  // the widest day (or second line) under the axis
        id: xLabel
        font: axisFont.font
        text: (chart.points || []).reduce((a, p) => [p.label || "", p.sub || ""].reduce((b, s) => s.length > b.length ? s : b, a), "")
    }

    UiText {
        id: titleText
        width: parent.width
        text: chart.title
        role: "body"
        font.bold: true
    }

    Item {
        id: plot
        anchors { left: parent.left; right: parent.right; top: titleText.bottom; topMargin: Ui.gapS; bottom: parent.bottom }

        Canvas {
            id: canvas
            anchors.fill: parent
            onWidthChanged: requestPaint()
            onHeightChanged: requestPaint()
            onPaint: {
                var g = getContext("2d"), s = Ui.scale, pts = chart.points || []
                g.reset()
                var x0 = chart.gutterL, x1 = width - chart.padR, yb = chart.yAt(0)
                g.font = Ui.caption + "px \"" + Ui.font + "\""
                // the gridlines and their values: 0, half, the top
                g.lineWidth = 1
                g.strokeStyle = Ui.c.selection
                g.fillStyle = Ui.c.dark_foreground
                g.textAlign = "right"; g.textBaseline = "middle"
                for (var k = 0; k <= 2 && chart.hasData; k++) {
                    var v = chart.yTop * k / 2, y = Math.round(chart.yAt(v)) + 0.5
                    g.beginPath(); g.moveTo(x0, y); g.lineTo(x1, y); g.stroke()
                    g.fillText(chart.fmt(v), x0 - Ui.gapS / 2, y)
                }
                if (!pts.length) return
                // the hovered day: a hairline
                if (chart.hover >= 0 && chart.hover < pts.length) {
                    var hx = Math.round(chart.xAt(chart.hover)) + 0.5
                    g.strokeStyle = Ui.c.muted
                    g.beginPath(); g.moveTo(hx, chart.padT); g.lineTo(hx, yb); g.stroke()
                }
                // the days under the axis, thinned so they never touch (the newest always shown)
                var every = Math.max(1, Math.ceil((xLabel.width + Ui.gapM) / chart.slot()))
                g.textAlign = "center"; g.textBaseline = "top"
                for (var i = 0; i < pts.length; i++) {
                    if ((pts.length - 1 - i) % every !== 0) continue
                    g.fillStyle = Ui.c.dark_foreground
                    g.fillText(pts[i].label || "", chart.xAt(i), yb + Ui.gapXs)
                    if (pts[i].sub) { g.fillStyle = Ui.c.muted; g.fillText(pts[i].sub, chart.xAt(i), yb + Ui.gapXs + chart.lineH + 2) }
                }
                if (chart.columns) {  // columns from the baseline, a 4 px rounded top
                    var w = Math.min(Ui.dp(24), chart.slot() * 0.62), r = Math.min(4 * s, w / 2)
                    g.fillStyle = chart.hue
                    for (i = 0; i < pts.length; i++) {
                        if (!pts[i].v) continue
                        var cx = chart.xAt(i) - w / 2, ty = chart.yAt(pts[i].v), rr = Math.min(r, (yb - ty) / 2)
                        g.globalAlpha = chart.hover === i || chart.hover < 0 ? 1 : 0.55
                        g.beginPath()
                        g.moveTo(cx, yb); g.lineTo(cx, ty + rr)
                        g.arcTo(cx, ty, cx + rr, ty, rr); g.lineTo(cx + w - rr, ty)
                        g.arcTo(cx + w, ty, cx + w, ty + rr, rr); g.lineTo(cx + w, yb)
                        g.closePath(); g.fill()
                    }
                    g.globalAlpha = 1
                    return
                }
                // a 2 px line through the days that have a value, then the dots with a ring of the surface
                g.strokeStyle = chart.hue; g.lineWidth = 2 * s; g.lineJoin = "round"; g.lineCap = "round"
                g.beginPath()
                var started = false
                for (i = 0; i < pts.length; i++) {
                    if (pts[i].v === null || pts[i].v === undefined) continue
                    if (!started) { g.moveTo(chart.xAt(i), chart.yAt(pts[i].v)); started = true }
                    else g.lineTo(chart.xAt(i), chart.yAt(pts[i].v))
                }
                g.stroke()
                for (i = 0; i < pts.length; i++) {
                    if (pts[i].v === null || pts[i].v === undefined) continue
                    g.fillStyle = Ui.c.background
                    g.beginPath(); g.arc(chart.xAt(i), chart.yAt(pts[i].v), (chart.hover === i ? 6 : 5) * s, 0, 2 * Math.PI); g.fill()
                    g.fillStyle = chart.hue
                    g.beginPath(); g.arc(chart.xAt(i), chart.yAt(pts[i].v), (chart.hover === i ? 4.5 : 3.5) * s, 0, 2 * Math.PI); g.fill()
                }
            }
        }

        UiText {
            anchors.centerIn: parent
            visible: !chart.hasData
            width: parent.width - chart.gutterL
            role: "caption"
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            text: chart.empty
        }

        MouseArea {
            anchors.fill: parent
            hoverEnabled: true
            acceptedButtons: Qt.NoButton  // hover only: the exact value
            onPositionChanged: function (m) {
                var n = (chart.points || []).length
                var i = Math.floor((m.x - chart.gutterL) / chart.slot())
                chart.hover = n && i >= 0 && i < n && chart.points[i].v !== null && chart.points[i].v !== undefined ? i : -1
            }
            onExited: chart.hover = -1
        }

        Rectangle {  // the hovered day's exact value
            visible: chart.hover >= 0
            readonly property var p: chart.hover >= 0 ? chart.points[chart.hover] : null
            width: Math.min(plot.width, tipText.implicitWidth + 2 * Ui.gapS)
            height: tipText.implicitHeight + Ui.gapS
            radius: Ui.radiusS
            color: Ui.c.darker_background
            border.width: Ui.line; border.color: Ui.c.selection
            x: p ? Math.max(0, Math.min(plot.width - width, chart.xAt(chart.hover) - width / 2)) : 0
            y: p && p.v !== null && p.v !== undefined ? Math.max(0, chart.yAt(p.v) - height - Ui.gapS) : 0
            UiText { id: tipText; anchors.centerIn: parent; width: Math.min(implicitWidth, plot.width - 2 * Ui.gapS)
                     role: "caption"; color: Ui.c.bright_foreground; text: parent.p ? (parent.p.tip || chart.fmt(parent.p.v)) : "" }
        }
    }
}
