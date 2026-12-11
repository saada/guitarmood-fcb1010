import QtQuick
import QtQuick.Layouts

// PROGRESS: is practice paying off? From Practice's pass log (progress.py, D72). Overall: the day
// streak, minutes a day for four weeks, each Section's personal bests. Per Section: its bests, and
// score, timing and pitch a day (the median at the speed most of that day's passes were played at).
// Scores compare only under one score rule; older passes are scored again from their kept DI.
Rectangle {
    id: panel
    required property var c
    required property real u
    required property string fontFamily
    readonly property var d: progressView ? progressView.data : ({})
    readonly property var sections: d.sections || []
    readonly property var totals: d.totals || ({})
    property string pick: ""
    readonly property var sec: {
        var want = pick || (rig.shorts && rig.shorts.current ? rig.shorts.current : "")
        for (var i = 0; i < sections.length; i++) if (sections[i].id === want) return sections[i]
        return sections.length ? sections[0] : null
    }
    readonly property bool wideCharts: card.width > 980 * u
    signal close()

    color: Qt.alpha(c.darker_background, 0.94)
    MouseArea { anchors.fill: parent; onClicked: panel.close() }
    onVisibleChanged: if (progressView) progressView.setOpen(visible)

    function mins(m) {
        if (m === undefined || m === null) return "0 min"
        return m >= 90 ? (Math.round(m / 6) / 10) + " h" : Math.round(m) + " min"
    }
    function plural(n, one, many) { return n + " " + (n === 1 ? one : (many || one + "s")) }
    function passes(n) { return plural(n, "pass", "passes") }
    // which passes the trends and bests use, and why the others don't (D72)
    function ruleNote() {
        var t = totals, w = d.waiting || 0
        var s = "Every scored pass of Practice, by day. Trends and bests compare passes scored under today's score rule only"
        s += t.rescored ? ": " + passes(t.rescored) + " from before it " + (t.rescored === 1 ? "was" : "were") + " scored again from " + (t.rescored === 1 ? "its" : "their") + " recording." : "."
        if (t.old && !w) {
            s += " " + passes(t.old) + " from an older rule, " + (t.old === 1 ? "its recording" : "their recordings") + " gone, count in minutes and the streak only."
        } else if (t.old) {
            s += " " + passes(t.old) + " from an older rule count in minutes and the streak only"
            if (w) s += ": " + (w === t.old ? (w === 1 ? "it is" : "all are") : w + " are") + " waiting to be scored again (with the rig up and Practice idle)"
            if (w < t.old) s += (w ? ", " : ": ") + (t.old - w) + " no longer " + (t.old - w === 1 ? "has its" : "have their") + " recording"
            s += "."
        }
        return s
    }

    component Btn: Rectangle {
        id: btn
        property string text
        property bool on: false
        signal hit()
        implicitWidth: label.implicitWidth + 26 * panel.u
        implicitHeight: label.implicitHeight + 14 * panel.u
        radius: 8 * panel.u
        color: on ? Qt.alpha(panel.c.cyan, 0.22) : area.containsMouse ? panel.c.lighter_background : "transparent"
        border.width: Math.max(1, panel.u)
        border.color: on ? panel.c.cyan : panel.c.selection
        Text { id: label; anchors.centerIn: parent; text: btn.text; color: btn.on ? panel.c.bright_foreground : panel.c.foreground
               font { family: panel.fontFamily; pixelSize: 13 * panel.u; bold: true; letterSpacing: 0.8 * panel.u } }
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: btn.hit() }
    }

    component Tile: Rectangle {
        id: tile
        property string label
        property string value
        property string sub
        property color hue: panel.c.bright_foreground
        implicitWidth: Math.max(150 * panel.u, tileCol.implicitWidth + 28 * panel.u)
        implicitHeight: tileCol.implicitHeight + 20 * panel.u
        radius: 10 * panel.u
        color: panel.c.lighter_background
        Column {
            id: tileCol
            anchors { left: parent.left; verticalCenter: parent.verticalCenter; leftMargin: 14 * panel.u }
            spacing: 2 * panel.u
            Text { text: tile.label; color: panel.c.dark_foreground
                   font { family: panel.fontFamily; pixelSize: 11 * panel.u; bold: true; letterSpacing: 1.2 * panel.u } }
            Text { text: tile.value; color: tile.hue; font { family: panel.fontFamily; pixelSize: 24 * panel.u; bold: true } }
            Text { visible: !!tile.sub; text: tile.sub; color: panel.c.dark_foreground; font { family: panel.fontFamily; pixelSize: 11 * panel.u } }
        }
    }

    component Heading: Text {
        Layout.fillWidth: true
        Layout.topMargin: 6 * panel.u
        color: panel.c.muted
        font { family: panel.fontFamily; pixelSize: 13 * panel.u; bold: true; letterSpacing: 1.5 * panel.u }
    }

    Rectangle {
        id: card
        anchors.centerIn: parent
        width: Math.min(parent.width - 40 * panel.u, 1180 * panel.u)
        height: parent.height - 40 * panel.u
        radius: 14 * panel.u
        color: panel.c.background
        border.width: Math.max(1, panel.u)
        border.color: panel.c.selection
        MouseArea { anchors.fill: parent }

        ColumnLayout {
            anchors { fill: parent; margins: 22 * panel.u }
            spacing: 10 * panel.u

            RowLayout {
                Layout.fillWidth: true
                spacing: 10 * panel.u
                Text {
                    Layout.fillWidth: true
                    text: "PROGRESS"
                    elide: Text.ElideRight
                    color: panel.c.bright_foreground
                    font { family: panel.fontFamily; pixelSize: 22 * panel.u; bold: true; letterSpacing: 2 * panel.u }
                }
                Btn { text: "Close  (Esc)"; onHit: panel.close() }
            }

            Scroller {
                Layout.fillWidth: true
                Layout.fillHeight: true
                u: panel.u; barColor: panel.c.foreground
                contentHeight: col.implicitHeight
                ColumnLayout {
                    id: col
                    width: parent.width
                    spacing: 12 * panel.u

                    Text {
                        Layout.fillWidth: true; wrapMode: Text.WordWrap
                        text: panel.totals.passes ? panel.ruleNote()
                              : "Nothing practised yet. Each pass Practice scores shows up here: SHORTS, pick a Section, ▶ PRACTICE (SW1)."
                        color: panel.c.dark_foreground
                        font { family: panel.fontFamily; pixelSize: 13 * panel.u }
                    }
                    Text {
                        visible: !!panel.d.rescoring
                        Layout.fillWidth: true; wrapMode: Text.WordWrap
                        text: panel.d.rescoring || ""
                        color: panel.c.yellow
                        font { family: panel.fontFamily; pixelSize: 13 * panel.u; bold: true }
                    }

                    // ------------------------------------------------ overall
                    Flow {
                        Layout.fillWidth: true
                        spacing: 10 * panel.u
                        Tile { label: "DAY STREAK"; value: panel.plural(panel.d.streak || 0, "day")
                               hue: (panel.d.streak || 0) > 0 ? panel.c.green : panel.c.bright_foreground
                               sub: "longest " + (panel.d.longest || 0) + (panel.d.today ? " · played today" : (panel.d.streak ? " · not yet today" : "")) }
                        Tile { label: "LAST 7 DAYS"; value: panel.mins(panel.totals.week_minutes); sub: "of scored passes" }
                        Tile { label: "ALL TIME"; value: panel.passes(panel.totals.passes || 0)
                               sub: panel.mins(panel.totals.minutes) + " over " + panel.plural(panel.totals.days || 0, "day") }
                    }
                    ProgressChart {
                        Layout.fillWidth: true
                        c: panel.c; u: panel.u; fontFamily: panel.fontFamily
                        title: "Minutes played a day, last 4 weeks"
                        unit: "min"; yMax: 0; columns: true
                        empty: "No passes in the last four weeks."
                        points: (panel.d.days || []).map(x => ({ label: x.label, v: x.minutes,
                                 tip: x.weekday + " " + x.label + ": " + panel.mins(x.minutes) + ", " + panel.passes(x.passes) }))
                    }

                    Heading { text: "PERSONAL BESTS"; visible: panel.sections.length > 0 }
                    Repeater {
                        model: panel.sections
                        RowLayout {
                            required property var modelData
                            Layout.fillWidth: true
                            spacing: 14 * panel.u
                            Text { Layout.fillWidth: true; Layout.preferredWidth: 3; text: modelData.name; elide: Text.ElideRight
                                   color: panel.c.foreground; font { family: panel.fontFamily; pixelSize: 14 * panel.u; bold: true } }
                            Text { Layout.fillWidth: true; Layout.preferredWidth: 2; elide: Text.ElideRight
                                   text: modelData.best_clean ? "clean at " + modelData.best_clean.pct + "  ·  " + modelData.best_clean.when : "no clean pass yet"
                                   color: modelData.best_clean ? panel.c.green : panel.c.dark_foreground
                                   font { family: panel.fontFamily; pixelSize: 13 * panel.u } }
                            Text { Layout.fillWidth: true; Layout.preferredWidth: 2; elide: Text.ElideRight
                                   text: modelData.best_score ? "best score " + Math.round(modelData.best_score.score) + " at " + modelData.best_score.pct + "  ·  " + modelData.best_score.when
                                                              : "no score under today's rule"
                                   color: modelData.best_score ? panel.c.foreground : panel.c.dark_foreground
                                   font { family: panel.fontFamily; pixelSize: 13 * panel.u } }
                        }
                    }

                    // ------------------------------------------------ one Section
                    Heading { text: "BY SECTION"; visible: panel.sections.length > 0 }
                    Flow {
                        Layout.fillWidth: true
                        visible: panel.sections.length > 1
                        spacing: 8 * panel.u
                        Repeater {
                            model: panel.sections
                            Btn { required property var modelData; text: modelData.name; on: !!panel.sec && panel.sec.id === modelData.id
                                  onHit: panel.pick = modelData.id }
                        }
                    }
                    Flow {
                        Layout.fillWidth: true
                        visible: !!panel.sec
                        spacing: 10 * panel.u
                        Tile { label: "BEST CLEAN SPEED"; value: panel.sec && panel.sec.best_clean ? panel.sec.best_clean.pct : "—"
                               hue: panel.sec && panel.sec.best_clean ? panel.c.green : panel.c.bright_foreground
                               sub: panel.sec && panel.sec.best_clean ? "first on " + panel.sec.best_clean.when : "no clean pass yet" }
                        Tile { label: "BEST SCORE"; value: panel.sec && panel.sec.best_score ? String(Math.round(panel.sec.best_score.score)) : "—"
                               sub: panel.sec && panel.sec.best_score ? "at " + panel.sec.best_score.pct + " · " + panel.sec.best_score.when : "none under today's rule" }
                        Tile { label: "PASSES"; value: panel.sec ? String(panel.sec.passes) : ""
                               sub: panel.sec ? panel.mins(panel.sec.minutes) + " · last " + panel.sec.last : "" }
                        Tile { visible: !!panel.sec && !!panel.sec.change; label: "SCORE SINCE THE FIRST DAY"
                               value: panel.sec ? panel.sec.change.split(" ")[0] : ""
                               sub: panel.sec ? panel.sec.change.split(" ").slice(1).join(" ") : "" }
                    }
                    GridLayout {
                        Layout.fillWidth: true
                        visible: !!panel.sec
                        columns: panel.wideCharts ? 3 : 1
                        columnSpacing: 22 * panel.u
                        rowSpacing: 12 * panel.u
                        readonly property var tr: panel.sec ? panel.sec.trend : []
                        readonly property string none: "No day yet with whole-Section passes scored under today's rule."
                        ProgressChart {
                            Layout.fillWidth: true; Layout.preferredWidth: 1
                            c: panel.c; u: panel.u; fontFamily: panel.fontFamily
                            title: "Score a day (0–100)"; empty: parent.none
                            points: parent.tr.map(p => ({ label: p.label, sub: Math.round(p.speed * 100) + " %", v: p.score,
                                     tip: p.label + " at " + Math.round(p.speed * 100) + " %: " + p.score + " (median of " + panel.passes(p.n) + ")" }))
                        }
                        ProgressChart {
                            Layout.fillWidth: true; Layout.preferredWidth: 1
                            c: panel.c; u: panel.u; fontFamily: panel.fontFamily
                            title: "Timing: notes within 25 ms (%)"; unit: "%"; empty: parent.none
                            points: parent.tr.map(p => ({ label: p.label, sub: Math.round(p.speed * 100) + " %", v: p.timing,
                                     tip: p.label + " at " + Math.round(p.speed * 100) + " %: " + Math.round(p.timing) + " % within 25 ms" }))
                        }
                        ProgressChart {
                            Layout.fillWidth: true; Layout.preferredWidth: 1
                            c: panel.c; u: panel.u; fontFamily: panel.fontFamily
                            title: "Pitch: hits on the right note (%)"; unit: "%"; empty: parent.none
                            points: parent.tr.map(p => ({ label: p.label, sub: Math.round(p.speed * 100) + " %", v: p.pitch,
                                     tip: p.label + " at " + Math.round(p.speed * 100) + " %: " + Math.round(p.pitch) + " % on the right note" }))
                        }
                    }
                    Text {
                        Layout.fillWidth: true; wrapMode: Text.WordWrap
                        visible: !!panel.sec
                        text: "One point a day: the median of that day's passes at the speed most of them were played at (under each day). "
                              + "Bar loops count in passes and minutes, not in these charts."
                              + (panel.sec && panel.sec.old ? " " + panel.passes(panel.sec.old) + " here from an older score rule " + (panel.sec.old === 1 ? "is" : "are") + " left out." : "")
                        color: panel.c.dark_foreground
                        font { family: panel.fontFamily; pixelSize: 12 * panel.u }
                    }
                }
            }
        }
    }
}
