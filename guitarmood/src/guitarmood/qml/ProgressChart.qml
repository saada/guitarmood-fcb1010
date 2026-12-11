import QtQuick

// One measure over days, kept calm (PROGRESS, D72): a 2 px line with dots, or columns; hairline
// gridlines at 0, half and the top; the unit on the y labels; the day (and a second line, e.g. the
// speed) under each point; hover for the exact value. points: [{label, sub, v, tip}], v null = none.
Item {
    id: chart
    required property var c
    required property real u
    required property string fontFamily
    property string title
    property string unit: ""
    property var points: []
    property bool columns: false
    property real yMax: 100      // 0: a round number just above the data
    property color hue: c.cyan
    property string empty: "Nothing yet"
    property int hover: -1
    readonly property bool hasData: (points || []).some(p => p.v !== null && p.v !== undefined)
    readonly property real yTop: yMax > 0 ? yMax : niceTop(Math.max.apply(null, [0].concat((points || []).map(p => p.v || 0))))
    readonly property real gutterL: 42 * u
    readonly property real gutterB: (points || []).some(p => !!p.sub) ? 30 * u : 18 * u
    readonly property real padT: 8 * u
    readonly property real padR: 10 * u
    implicitHeight: titleText.implicitHeight + 6 * u + 150 * u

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

    Text {
        id: titleText
        width: parent.width
        text: chart.title
        elide: Text.ElideRight
        color: chart.c.foreground
        font { family: chart.fontFamily; pixelSize: 13 * chart.u; bold: true }
    }

    Item {
        id: plot
        anchors { left: parent.left; right: parent.right; top: titleText.bottom; topMargin: 6 * chart.u; bottom: parent.bottom }

        Canvas {
            id: canvas
            anchors.fill: parent
            onWidthChanged: requestPaint()
            onHeightChanged: requestPaint()
            onPaint: {
                var g = getContext("2d"), u = chart.u, pts = chart.points || []
                g.reset()
                var x0 = chart.gutterL, x1 = width - chart.padR, yb = chart.yAt(0)
                g.font = Math.round(10 * u) + "px \"" + chart.fontFamily + "\""
                // the gridlines and their values: 0, half, the top
                g.lineWidth = 1
                g.strokeStyle = chart.c.selection
                g.fillStyle = chart.c.dark_foreground
                g.textAlign = "right"; g.textBaseline = "middle"
                for (var k = 0; k <= 2 && chart.hasData; k++) {
                    var v = chart.yTop * k / 2, y = Math.round(chart.yAt(v)) + 0.5
                    g.beginPath(); g.moveTo(x0, y); g.lineTo(x1, y); g.stroke()
                    g.fillText(chart.fmt(v), x0 - 6 * u, y)
                }
                if (!pts.length) return
                // the hovered day: a hairline
                if (chart.hover >= 0 && chart.hover < pts.length) {
                    var hx = Math.round(chart.xAt(chart.hover)) + 0.5
                    g.strokeStyle = chart.c.muted
                    g.beginPath(); g.moveTo(hx, chart.padT); g.lineTo(hx, yb); g.stroke()
                }
                // the days under the axis, thinned so they never touch (the newest always shown)
                var every = Math.max(1, Math.ceil(46 * u / chart.slot()))
                g.textAlign = "center"; g.textBaseline = "top"
                for (var i = 0; i < pts.length; i++) {
                    if ((pts.length - 1 - i) % every !== 0) continue
                    g.fillStyle = chart.c.dark_foreground
                    g.fillText(pts[i].label || "", chart.xAt(i), yb + 4 * u)
                    if (pts[i].sub) { g.fillStyle = chart.c.muted; g.fillText(pts[i].sub, chart.xAt(i), yb + 16 * u) }
                }
                if (chart.columns) {  // columns from the baseline, a 4 px rounded top
                    var w = Math.min(24 * u, chart.slot() * 0.62), r = Math.min(4 * u, w / 2)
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
                g.strokeStyle = chart.hue; g.lineWidth = 2 * u; g.lineJoin = "round"; g.lineCap = "round"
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
                    g.fillStyle = chart.c.background
                    g.beginPath(); g.arc(chart.xAt(i), chart.yAt(pts[i].v), (chart.hover === i ? 6 : 5) * u, 0, 2 * Math.PI); g.fill()
                    g.fillStyle = chart.hue
                    g.beginPath(); g.arc(chart.xAt(i), chart.yAt(pts[i].v), (chart.hover === i ? 4.5 : 3.5) * u, 0, 2 * Math.PI); g.fill()
                }
            }
        }

        Text {
            anchors.centerIn: parent
            visible: !chart.hasData
            text: chart.empty
            width: parent.width - chart.gutterL
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            color: chart.c.dark_foreground
            font { family: chart.fontFamily; pixelSize: 12 * chart.u }
        }

        MouseArea {
            anchors.fill: parent
            hoverEnabled: true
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
            width: tipText.implicitWidth + 14 * chart.u
            height: tipText.implicitHeight + 8 * chart.u
            radius: 6 * chart.u
            color: chart.c.darker_background
            border.width: Math.max(1, chart.u); border.color: chart.c.selection
            x: p ? Math.max(0, Math.min(plot.width - width, chart.xAt(chart.hover) - width / 2)) : 0
            y: p && p.v !== null && p.v !== undefined ? Math.max(0, chart.yAt(p.v) - height - 8 * chart.u) : 0
            Text { id: tipText; anchors.centerIn: parent; text: parent.p ? (parent.p.tip || chart.fmt(parent.p.v)) : ""
                   color: chart.c.bright_foreground; font { family: chart.fontFamily; pixelSize: 11 * chart.u } }
        }
    }
}
