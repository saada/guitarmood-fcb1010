import QtQuick
import QtQuick.Layouts

// PROGRESS: is practice paying off? From Practice's pass log (progress.py, D72). Overall: the day
// streak, minutes a day for four weeks, each Section's personal bests. Per Section: its bests, and
// score, timing and pitch a day (the median at the speed most of that day's passes were played at).
// Scores compare only under one score rule; older passes are scored again from their kept DI.
//
// On the responsive primitives (D95, qml/README-UI.md): a UiModal with a scrolling body. The tiles sit
// in a UiGrid (three or four across, two on a narrow window), the personal bests are a table that
// stacks each Section's facts under its name when narrow, and the three charts stand in a row with
// room and one under the other without. The charts grow with the screen.
UiModal {
    id: panel
    readonly property var d: progressView ? progressView.data : ({})
    readonly property var sections: d.sections || []
    readonly property var totals: d.totals || ({})
    property string pick: ""
    // a Section logged by its file name ("endless-sacrifice-solo") reads as words (D99)
    function plainName(n) {
        n = String(n || "")
        if (!/^[a-z0-9]+(-[a-z0-9]+)+$/.test(n)) return n
        n = n.replace(/-/g, " ")
        return n.charAt(0).toUpperCase() + n.slice(1)
    }
    readonly property var sec: {
        var want = pick || (rig.shorts && rig.shorts.current ? rig.shorts.current : "")
        for (var i = 0; i < sections.length; i++) if (sections[i].id === want) return sections[i]
        return sections.length ? sections[0] : null
    }
    readonly property bool wideCharts: panel.card.width > Ui.dp(900)   // the three charts side by side
    readonly property bool stackBests: panel.card.width < Ui.dp(860)   // a best's facts under its name
    readonly property real chartH: Math.max(Ui.dp(130), Math.min(Ui.dp(220), Ui.height * 0.2))

    title: "PROGRESS"
    subtitle: "Is practice paying off? Every scored pass, by day"
    maxWidth: 1180
    dismissOnScrim: true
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

    component Tile: Rectangle {
        id: tile
        property string label
        property string value
        property string sub
        property color hue: Ui.c.bright_foreground
        Layout.fillWidth: true
        Layout.fillHeight: true
        implicitHeight: tileCol.implicitHeight + 2 * Ui.gapM
        radius: Ui.radiusM
        color: Ui.c.lighter_background
        ColumnLayout {
            id: tileCol
            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: Ui.gapM; rightMargin: Ui.gapM }
            spacing: Ui.gapXs / 2
            UiText { Layout.fillWidth: true; role: "label"; font.pixelSize: Ui.caption; text: tile.label }
            UiText { Layout.fillWidth: true; role: "title"; font.pixelSize: Ui.px(24); color: tile.hue; text: tile.value }
            UiText { Layout.fillWidth: true; visible: !!tile.sub; role: "caption"; text: tile.sub }
        }
    }

    component Heading: UiText {
        Layout.fillWidth: true
        Layout.topMargin: Ui.gapS
        role: "label"
        color: Ui.c.muted
    }

    UiText {
        Layout.fillWidth: true
        role: "caption"
        wrapMode: Text.WordWrap
        text: panel.totals.passes ? panel.ruleNote()
              : "Nothing practiced yet. Each pass Practice scores shows up here: SHORTS, pick a Section, ▶ PRACTICE (SW1)."
    }
    Repeater {  // a jump in practice minutes (plan.py guard_lines, D104): said gently, never a block
        model: panel.d.guards || []
        UiText { required property var modelData; Layout.fillWidth: true; wrapMode: Text.WordWrap
                 tone: modelData.tone; font.bold: true; text: "⚠ " + modelData.text }
    }
    UiText {
        visible: !!panel.d.rescoring
        Layout.fillWidth: true
        wrapMode: Text.WordWrap
        tone: "warn"
        font.bold: true
        text: panel.d.rescoring || ""
    }

    // ------------------------------------------------ overall
    UiGrid {
        Layout.fillWidth: true
        minCell: 190
        maxColumns: 3
        Tile { label: "DAY STREAK"; value: panel.plural(panel.d.streak || 0, "day")
               hue: (panel.d.streak || 0) > 0 ? Ui.c.green : Ui.c.bright_foreground
               sub: "longest " + (panel.d.longest || 0) + (panel.d.today ? " · played today" : (panel.d.streak ? " · not yet today" : "")) }
        Tile { label: "LAST 7 DAYS"; value: panel.mins(panel.totals.week_minutes); sub: "of scored passes" }
        Tile { label: "ALL TIME"; value: panel.passes(panel.totals.passes || 0)
               sub: panel.mins(panel.totals.minutes) + " over " + panel.plural(panel.totals.days || 0, "day") }
    }
    ProgressChart {
        Layout.fillWidth: true
        plotHeight: panel.chartH
        title: "Minutes played a day, last 4 weeks"
        unit: "min"; yMax: 0; columns: true
        empty: "No passes in the last four weeks."
        points: (panel.d.days || []).map(x => ({ label: x.label, v: x.minutes,
                 tip: x.weekday + " " + x.label + ": " + panel.mins(x.minutes) + ", " + panel.passes(x.passes) }))
    }

    Heading { text: "PERSONAL BESTS"; visible: panel.sections.length > 0 }
    Repeater {
        model: panel.sections
        GridLayout {  // a row of three with room; the name over its two facts on a narrower card
            required property var modelData
            Layout.fillWidth: true
            columns: panel.stackBests ? 2 : 3
            columnSpacing: Ui.gapM
            rowSpacing: 0
            UiText { Layout.fillWidth: true; Layout.preferredWidth: 5; Layout.columnSpan: panel.stackBests ? 2 : 1
                     text: panel.plainName(modelData.name); font.bold: true }
            UiText { Layout.fillWidth: true; Layout.preferredWidth: 3
                     text: modelData.best_clean ? "clean at " + modelData.best_clean.pct + "  ·  " + modelData.best_clean.when : "no clean pass yet"
                     color: modelData.best_clean ? Ui.c.green : Ui.c.dark_foreground }
            UiText { Layout.fillWidth: true; Layout.preferredWidth: 4
                     text: modelData.best_score ? "best score " + Math.round(modelData.best_score.score) + " at " + modelData.best_score.pct + "  ·  " + modelData.best_score.when
                                                : "no score under today's rule"
                     color: modelData.best_score ? Ui.c.foreground : Ui.c.dark_foreground }
        }
    }

    // ------------------------------------------------ one Section
    Heading { text: "BY SECTION"; visible: panel.sections.length > 0 }
    Flow {
        Layout.fillWidth: true
        visible: panel.sections.length > 1
        spacing: Ui.gapS
        Repeater {
            model: panel.sections
            UiButton { required property var modelData
                       width: Math.min(implicitWidth, parent ? parent.width : implicitWidth)  // a long name elides
                       text: panel.plainName(modelData.name); checked: !!panel.sec && panel.sec.id === modelData.id; tone: "cyan"
                       // a Section's name, picked to chart it: not an action, though "Back in Black" starts with one
                       property var audit: ["action-hidden"]
                       onClicked: panel.pick = modelData.id }
        }
    }
    UiGrid {
        Layout.fillWidth: true
        visible: !!panel.sec
        minCell: 190
        maxColumns: 4
        Tile { label: "BEST CLEAN SPEED"; value: panel.sec && panel.sec.best_clean ? panel.sec.best_clean.pct : "—"
               hue: panel.sec && panel.sec.best_clean ? Ui.c.green : Ui.c.bright_foreground
               sub: panel.sec && panel.sec.best_clean ? "first on " + panel.sec.best_clean.when : "no clean pass yet" }
        Tile { label: "BEST SCORE"; value: panel.sec && panel.sec.best_score ? String(Math.round(panel.sec.best_score.score)) : "—"
               sub: panel.sec && panel.sec.best_score ? "at " + panel.sec.best_score.pct + " · " + panel.sec.best_score.when : "none under today's rule" }
        Tile { label: "PASSES"; value: panel.sec ? String(panel.sec.passes) : ""
               sub: panel.sec ? panel.mins(panel.sec.minutes) + " · last " + panel.sec.last : "" }
        Tile {  // the camera gap (D104): practice against takes, at the takes' speed
            readonly property var g: panel.sec && panel.sec.gap && panel.sec.gap.length ? panel.sec.gap[panel.sec.gap.length - 1] : null
            label: "CAMERA GAP"
            value: g ? (g.gap > 0 ? "−" + Math.round(g.gap) + " pts" : g.gap < 0 ? "+" + Math.round(-g.gap) + " pts" : "0") : "—"
            hue: !g ? Ui.c.bright_foreground : g.gap >= 5 ? Ui.c.yellow : Ui.c.green
            sub: g ? "take " + Math.round(g.take) + " vs practice " + Math.round(g.practice) + " at " + Math.round(g.speed * 100) + " % · " + g.label
                   : "no take yet: TODAY'S PLAN's MOCK TAKE or FILM makes one"
        }
        Tile { visible: !!panel.sec && !!panel.sec.change; label: "SCORE SINCE THE FIRST DAY"
               value: panel.sec && panel.sec.change ? panel.sec.change.split(" ")[0] : ""
               sub: panel.sec && panel.sec.change ? panel.sec.change.split(" ").slice(1).join(" ") : "" }
    }
    GridLayout {
        Layout.fillWidth: true
        visible: !!panel.sec
        columns: panel.wideCharts ? 3 : 1
        columnSpacing: Ui.gapXl
        rowSpacing: Ui.gapL
        uniformCellWidths: true
        readonly property var tr: panel.sec ? panel.sec.trend : []
        readonly property string none: "No day yet with whole-Section passes scored under today's rule."
        ProgressChart {
            Layout.fillWidth: true
            plotHeight: panel.chartH
            title: "Score a day (0–100)"; empty: parent.none
            points: parent.tr.map(p => ({ label: p.label, sub: Math.round(p.speed * 100) + " %", v: p.score,
                     tip: p.label + " at " + Math.round(p.speed * 100) + " %: " + p.score + " (median of " + panel.passes(p.n) + ")" }))
        }
        ProgressChart {
            Layout.fillWidth: true
            plotHeight: panel.chartH
            title: "Timing: notes within 25 ms (%)"; unit: "%"; empty: parent.none
            points: parent.tr.map(p => ({ label: p.label, sub: Math.round(p.speed * 100) + " %", v: p.timing,
                     tip: p.label + " at " + Math.round(p.speed * 100) + " %: " + Math.round(p.timing) + " % within 25 ms" }))
        }
        ProgressChart {
            Layout.fillWidth: true
            plotHeight: panel.chartH
            title: "Pitch: hits on the right note (%)"; unit: "%"; empty: parent.none
            points: parent.tr.map(p => ({ label: p.label, sub: Math.round(p.speed * 100) + " %", v: p.pitch,
                     tip: p.label + " at " + Math.round(p.speed * 100) + " %: " + Math.round(p.pitch) + " % on the right note" }))
        }
    }
    ProgressChart {  // the camera gap over time (D104): points lost when it's a take, so it can be trained away
        Layout.fillWidth: true
        visible: !!panel.sec && (panel.sec.takes || 0) > 0
        plotHeight: panel.chartH
        hue: Ui.c.yellow
        yMax: 0
        title: "Camera gap: points lost when it's a take (practice − take; 0 = none)"
        empty: "Takes so far have no practice passes at their speed to compare with (within 14 days)."
        points: (panel.sec ? panel.sec.gap || [] : []).map(p => ({ label: p.label, sub: Math.round(p.speed * 100) + " %", v: Math.max(0, p.gap),
                 tip: p.label + " at " + Math.round(p.speed * 100) + " %: take " + Math.round(p.take) + " (" + p.kinds.join(", ") + ") vs practice "
                      + Math.round(p.practice) + " (median of " + panel.passes(p.n_practice) + ")" }))
    }
    UiText {
        Layout.fillWidth: true
        visible: !!panel.sec
        role: "caption"
        wrapMode: Text.WordWrap
        text: "One point a day: the median of that day's passes at the speed most of them were played at (under each day). "
              + "Bar loops count in passes and minutes, not in these charts."
              + (panel.sec && panel.sec.old ? " " + panel.passes(panel.sec.old) + " here from an older score rule " + (panel.sec.old === 1 ? "is" : "are") + " left out." : "")
    }
}
