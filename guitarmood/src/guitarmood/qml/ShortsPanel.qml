import QtQuick
import QtQuick.Layouts

// SHORTS: the Section library (practice.py). Click a Section to practice it next, pick the song or
// its Backing (the guitar removed). On the pedal, bank 9: SW1 practice, SW2/SW3 speed, SW4 Take,
// SW5 = the next Section whenever no Take is waiting to be kept or discarded.
Rectangle {
    id: panel
    objectName: "shortsPanel"
    required property var c
    required property real u
    required property string fontFamily
    readonly property var s: rig.shorts
    readonly property var sections: s && s.sections ? s.sections : []
    readonly property string hear: s && s.hear ? s.hear : "song"
    property bool phoneOpen: false  // the phone remote's card (RemoteCard.qml)
    property bool planOpen: false   // TODAY'S PLAN's card (PlanCard.qml, D74)
    readonly property var planSt: s && s.plan ? s.plan : ({})
    readonly property var plan: planSt.plan && planSt.plan.steps ? planSt.plan : ({ steps: [] })
    readonly property bool planGoing: planSt.state === "running" || planSt.state === "paused"
    property real nowS: Date.now() / 1000
    Timer { interval: 1000; repeat: true; running: panel.visible && !!panel.planSt.counting; onTriggered: panel.nowS = Date.now() / 1000 }
    readonly property string planLeft: {
        if (!planGoing) return ""
        var left = planSt.counting && planSt.ends_at ? planSt.ends_at - nowS : planSt.left_s
        if (left === null || left === undefined) return ""
        if (left <= 0) return "time's up"
        left = Math.round(left)
        return Math.floor(left / 60) + ":" + String(left % 60).padStart(2, "0")
    }
    readonly property string planLine: {
        var st = planSt.state, steps = plan.steps
        if (st === "running" || st === "paused") {
            var cur = steps[planSt.step] || {}
            return "PLAN " + (planSt.step + 1) + "/" + steps.length + " · " + (st === "paused" ? "PAUSED" : cur.title)
        }
        if (st === "done" || st === "stopped")
            return "PLAN " + (st === "done" ? "DONE" : "STOPPED") + " · " + Math.round(planSt.played || 0) + " MIN"
        return "TODAY'S PLAN · ~" + Math.round(plan.minutes || 0) + " MIN"
    }
    signal close()
    signal openStudio()
    signal openCameras()
    signal openTakes()
    signal openNotes()
    signal openProgress()
    signal openFilm()  // FILM IT (D76)
    signal openPipeline()  // PIPELINE (D75)

    color: Qt.alpha(c.darker_background, 0.92)
    MouseArea { anchors.fill: parent; onClicked: panel.close() }

    function secs(x) { return x >= 60 ? Math.floor(x / 60) + ":" + String(Math.round(x % 60)).padStart(2, "0") : Math.round(x) + " s" }
    // weak spots (D71): a bar's missed notes in four steps, blue to vermillion (Okabe-Ito: apart for
    // every common colour blindness), and the tile filled a quarter more each step, so it reads in grey too
    readonly property var weakHues: ["#0072B2", "#56B4E9", "#E69F00", "#D55E00"]
    readonly property var weakNames: ["under 5 %", "5–15 %", "15–30 %", "30 % +"]
    function weakLevel(miss) { return miss >= 0.30 ? 3 : miss >= 0.15 ? 2 : miss >= 0.05 ? 1 : 0 }

    component Btn: Rectangle {
        id: btn
        property string text
        property color hue: panel.c.accent
        property bool primary: false
        property bool active: true
        signal hit()
        opacity: active ? 1 : 0.45
        implicitWidth: label.implicitWidth + 30 * panel.u
        implicitHeight: label.implicitHeight + 16 * panel.u
        radius: 8 * panel.u
        color: primary ? Qt.rgba(hue.r, hue.g, hue.b, area.containsMouse ? 0.38 : 0.24) : area.containsMouse ? panel.c.lighter_background : "transparent"
        border.width: Math.max(1, panel.u)
        border.color: hue
        Text { id: label; anchors.centerIn: parent; text: btn.text; color: btn.primary ? panel.c.bright_foreground : panel.c.foreground
               font { family: panel.fontFamily; pixelSize: 16 * panel.u; bold: true; letterSpacing: 1 * panel.u } }
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: btn.active; cursorShape: btn.active ? Qt.PointingHandCursor : Qt.ArrowCursor
                    onClicked: if (btn.active) btn.hit() }
    }

    Rectangle {
        anchors.centerIn: parent
        width: Math.min(parent.width - 40 * panel.u, 760 * panel.u)
        height: Math.min(parent.height - 24 * panel.u, col.implicitHeight + 48 * panel.u)  // a 1080p window holds it all (D71)
        radius: 16 * panel.u
        color: panel.c.background
        border.width: Math.max(1, 2 * panel.u)
        border.color: panel.c.cyan
        MouseArea { anchors.fill: parent }

        Scroller {  // too short a window: the Sections and buttons scroll, never cut off
            anchors { fill: parent; margins: 24 * panel.u }
            u: panel.u; barColor: panel.c.cyan
            contentHeight: col.implicitHeight
        ColumnLayout {
            id: col
            width: parent.width
            spacing: 16 * panel.u

            RowLayout {
                Layout.fillWidth: true
                spacing: 12 * panel.u
                Text {
                    text: "SHORTS"
                    color: panel.c.cyan
                    font { family: panel.fontFamily; pixelSize: 22 * panel.u; bold: true; letterSpacing: 3 * panel.u }
                }
                // TODAY'S PLAN (D74): a chip in the header, so it takes no height; the card holds the rest
                Rectangle {
                    id: planChip
                    objectName: "planChip"
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    readonly property bool show: panel.sections.length > 0 && panel.plan.steps.length > 0
                    opacity: show ? 1 : 0
                    enabled: show
                    implicitHeight: planGo.implicitHeight + 10 * panel.u
                    radius: 8 * panel.u
                    color: panel.planGoing ? Qt.alpha(panel.c.cyan, 0.16) : planArea.containsMouse ? panel.c.lighter_background : "transparent"
                    border.width: Math.max(1, panel.u)
                    border.color: panel.planGoing ? panel.c.cyan : panel.c.selection
                    MouseArea { id: planArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: panel.planOpen = true }
                    RowLayout {
                        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: 10 * panel.u; rightMargin: 5 * panel.u }
                        spacing: 8 * panel.u
                        Text {
                            Layout.fillWidth: true
                            elide: Text.ElideRight
                            text: panel.planLine
                            color: panel.planGoing ? panel.c.bright_foreground : panel.c.cyan
                            font { family: panel.fontFamily; pixelSize: 13 * panel.u; bold: true; letterSpacing: 1 * panel.u }
                        }
                        Text { visible: text !== ""; text: panel.planLeft; color: panel.planSt.up ? panel.c.yellow : panel.c.bright_foreground
                               font { family: panel.fontFamily; pixelSize: 13 * panel.u; bold: true } }
                        Rectangle {  // its one action: START, NEXT STEP, RESUME, or the summary
                            id: planGo
                            implicitWidth: goLabel.implicitWidth + 18 * panel.u
                            implicitHeight: goLabel.implicitHeight + 10 * panel.u
                            radius: 6 * panel.u
                            color: Qt.alpha(panel.c.cyan, planGoArea.containsMouse ? 0.38 : 0.24)
                            border.width: Math.max(1, panel.u)
                            border.color: panel.c.cyan
                            Text { id: goLabel; anchors.centerIn: parent; color: panel.c.bright_foreground
                                   text: panel.planSt.state === "running" ? "NEXT STEP" : panel.planSt.state === "paused" ? "▶ RESUME"
                                         : panel.planSt.state === "ready" ? "▶ START" : "SUMMARY"
                                   font { family: panel.fontFamily; pixelSize: 13 * panel.u; bold: true; letterSpacing: 1 * panel.u } }
                            MouseArea {
                                id: planGoArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: {
                                    var st = panel.planSt.state
                                    if (st === "running") rig.shortsAction("plan", "next")
                                    else if (st === "paused") rig.shortsAction("plan", "resume")
                                    else if (st === "ready") rig.shortsAction("plan", "start")
                                    else panel.planOpen = true
                                }
                            }
                        }
                    }
                }
                Row {  // what Practice plays
                    spacing: 0
                    Repeater {
                        model: [["song", "SONG"], ["backing", "BACKING"]]
                        Rectangle {
                            readonly property bool on: panel.hear === modelData[0]
                            width: hearLabel.implicitWidth + 28 * panel.u
                            height: hearLabel.implicitHeight + 14 * panel.u
                            radius: 8 * panel.u
                            color: on ? Qt.alpha(panel.c.cyan, 0.28) : hearArea.containsMouse ? panel.c.lighter_background : "transparent"
                            border.width: Math.max(1, panel.u)
                            border.color: on ? panel.c.cyan : panel.c.selection
                            Text { id: hearLabel; anchors.centerIn: parent; text: modelData[1]
                                   color: parent.on ? panel.c.bright_foreground : panel.c.dark_foreground
                                   font { family: panel.fontFamily; pixelSize: 14 * panel.u; bold: true; letterSpacing: 1.5 * panel.u } }
                            MouseArea { id: hearArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                        onClicked: rig.shortsAction("hear", modelData[0]) }
                        }
                    }
                }
                Btn { text: "✕"; hue: panel.c.selection; onHit: panel.close() }
            }

            Text {
                Layout.fillWidth: true
                visible: panel.sections.length === 0
                wrapMode: Text.Wrap
                text: "No Sections saved yet: open the STUDIO to add a song and mark one."
                color: panel.c.dark_foreground
                font { family: panel.fontFamily; pixelSize: 15 * panel.u }
            }

            Column {
                Layout.fillWidth: true
                spacing: 6 * panel.u
                Repeater {
                    model: panel.sections
                    Rectangle {
                        readonly property bool current: modelData.id === panel.s.current
                        width: parent.width
                        height: rowText.implicitHeight + 18 * panel.u
                        radius: 8 * panel.u
                        color: current ? Qt.alpha(panel.c.cyan, 0.18) : rowArea.containsMouse ? panel.c.lighter_background : "transparent"
                        border.width: Math.max(1, panel.u)
                        border.color: current ? panel.c.cyan : panel.c.selection
                        RowLayout {
                            id: rowText
                            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: 14 * panel.u }
                            spacing: 12 * panel.u
                            Text { text: (index + 1); color: panel.c.muted; font { family: panel.fontFamily; pixelSize: 15 * panel.u; bold: true } }
                            Text {
                                Layout.fillWidth: true
                                text: modelData.name
                                elide: Text.ElideRight
                                color: current ? panel.c.bright_foreground : panel.c.foreground
                                font { family: panel.fontFamily; pixelSize: 17 * panel.u; bold: current }
                            }
                            Text {
                                visible: !modelData.backing
                                text: "no Backing yet"
                                color: panel.c.muted
                                font { family: panel.fontFamily; pixelSize: 13 * panel.u }
                            }
                            Text { text: panel.secs(modelData.seconds); color: panel.c.dark_foreground; font { family: panel.fontFamily; pixelSize: 15 * panel.u } }
                        }
                        MouseArea { id: rowArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                    onClicked: rig.shortsAction("select", modelData.id) }
                    }
                }
            }

            // ---------------------------------------------------------------- coaching (D59/D60)
            Rectangle {
                id: coachBox
                Layout.fillWidth: true
                visible: panel.sections.length > 0
                implicitHeight: coachCol.implicitHeight + 24 * panel.u
                radius: 10 * panel.u
                color: panel.c.darker_background
                border.width: Math.max(1, panel.u)
                border.color: panel.c.selection
                readonly property var co: panel.s && panel.s.coach ? panel.s.coach : ({})
                readonly property var bars: co.bars || []
                readonly property var passes: co.passes || []
                readonly property var last: passes.length ? passes[passes.length - 1] : null
                property int pick: -1  // the first bar tapped of a new loop
                readonly property var weak: co.weak || ({})
                readonly property var weakTop: weak.top || []
                readonly property bool weakReady: weakTop.length > 0
                // bar index -> its weak-spot numbers (once ranked), else nothing
                readonly property var weakBars: {
                    var m = {}
                    var bs = weak.bars || []
                    for (var i = 0; i < bs.length; i++) if (bs[i].ready) m[bs[i].bar] = bs[i]
                    return m
                }
                // the share of notes missed in bar i: across passes once weak spots are ranked, else the last pass's
                function missOf(i, t) {
                    if (weakReady) return weakBars[i] ? weakBars[i].miss : -1
                    var h = hitAt(t)
                    return h >= 0 ? 1 - h : -1
                }
                function barName(lo, hi) { return lo === hi ? "bar " + (lo + 1) : "bars " + (lo + 1) + "–" + (hi + 1) }
                readonly property string weakText: {
                    if (!weakReady) {
                        var n = weak.passes || 0, need = weak.min_passes || 4
                        return (last ? "The bars show the last pass's missed notes. " : "")
                               + "Weak spots, across passes, once a bar has " + need + " scored passes (" + n + " so far)."
                               + ((weak.skipped || []).length ? " " + weak.skipped.length + " left out: aligned a note off." : "")
                    }
                    var parts = []
                    for (var k = 0; k < weakTop.length; k++) {
                        var b = weakBars[weakTop[k]]
                        if (!b) continue
                        parts.push("bar " + (b.bar + 1) + " " + Math.round(100 * b.miss) + (k === 0 ? " % missed" : " %")
                                   + (k === 0 && b.abs_ms !== null ? ", ±" + Math.round(b.abs_ms) + " ms"
                                      + (b.wrong !== null ? ", pitch off " + Math.round(100 * b.wrong) + " % (rough)" : "") : ""))
                    }
                    return "Weakest: " + parts.join(" · ")
                }
                readonly property string drillText: {
                    var d = weak.drill
                    if (!d) return ""
                    return "Drill: " + barName(d.loop[0], d.loop[1]) + " at " + Math.round(d.speed * 100) + " %"
                           + (d.clean_at ? ", clean there before" : d.played_at ? ", 10 % under your slowest there" : "")
                           + ", then the trainer speeds it up."
                }

                // the last pass's hit share in the bar starting nearest t, or -1
                function hitAt(t) {
                    if (!last || !last.bars) return -1
                    var best = -1, d = 1e9
                    for (var i = 0; i < last.bars.length; i++) {
                        var e = Math.abs(last.bars[i].start - t)
                        if (e < d) { d = e; best = i }
                    }
                    return best >= 0 && d < 0.4 ? last.bars[best].hit : -1
                }

                ColumnLayout {
                    id: coachCol
                    anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12 * panel.u }
                    spacing: 10 * panel.u

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8 * panel.u
                        Flow {  // wraps in a narrow window
                            Layout.fillWidth: true
                            spacing: 18 * panel.u
                        Row {
                        spacing: 8 * panel.u
                        Text { anchors.verticalCenter: parent.verticalCenter
                               text: "CLICK"; color: panel.c.muted; font { family: panel.fontFamily; pixelSize: 13 * panel.u; bold: true; letterSpacing: 1.5 * panel.u } }
                        Repeater {
                            model: [["off", "OFF"], ["count-in", "COUNT-IN"], ["on", "ON"]]
                            Btn { required property var modelData; text: modelData[1]; primary: coachBox.co.click === modelData[0]
                                  hue: panel.c.cyan; onHit: rig.shortsAction("click", modelData[0]) }
                        }
                        }
                        Row {
                        spacing: 8 * panel.u
                        Text { anchors.verticalCenter: parent.verticalCenter
                               text: "TRAINER"; color: panel.c.muted; font { family: panel.fontFamily; pixelSize: 13 * panel.u; bold: true; letterSpacing: 1.5 * panel.u } }
                        Btn { text: coachBox.co.trainer ? "ON" : "OFF"; primary: !!coachBox.co.trainer; hue: panel.c.green
                              onHit: rig.shortsAction("trainer", coachBox.co.trainer ? "off" : "on") }
                        }
                        Row {  // the record's guitar under the Backing, at a level (D79)
                        spacing: 8 * panel.u
                        Text { anchors.verticalCenter: parent.verticalCenter
                               text: "GUIDE"; color: panel.c.muted; font { family: panel.fontFamily; pixelSize: 13 * panel.u; bold: true; letterSpacing: 1.5 * panel.u } }
                        Repeater {
                            model: [[0, "OFF"], [25, "25 %"], [50, "50 %"], [100, "FULL"]]
                            Btn { required property var modelData; text: modelData[1]; primary: (coachBox.co.guide || 0) === modelData[0]
                                  hue: panel.c.yellow; opacity: coachBox.co.guide_ok ? 1 : 0.5
                                  onHit: rig.shortsAction("guide", String(modelData[0])) }
                        }
                        }
                        Row {  // one pass the record's guitar, the next yours (D79)
                        spacing: 8 * panel.u
                        Text { anchors.verticalCenter: parent.verticalCenter
                               text: "HEAR, THEN PLAY"; color: panel.c.muted; font { family: panel.fontFamily; pixelSize: 13 * panel.u; bold: true; letterSpacing: 1.5 * panel.u } }
                        Btn { text: coachBox.co.hear_first ? "ON" : "OFF"; primary: !!coachBox.co.hear_first; hue: panel.c.yellow
                              opacity: coachBox.co.guide_ok ? 1 : 0.5
                              onHit: rig.shortsAction("hearfirst", coachBox.co.hear_first ? "off" : "on") }
                        }
                        Text {
                            visible: !coachBox.co.guide_ok
                            text: "guide and hear-then-play: with the Backing"
                            color: panel.c.dark_foreground
                            font { family: panel.fontFamily; pixelSize: 11 * panel.u }
                        }
                        }
                        Text {
                            horizontalAlignment: Text.AlignRight
                            text: coachBox.co.speed ? Math.round(coachBox.co.speed * 100) + " %" : ""
                            color: panel.c.bright_foreground
                            font { family: panel.fontFamily; pixelSize: 22 * panel.u; bold: true }
                        }
                    }

                    // the bars: tap two to loop them; coloured by the last pass
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8 * panel.u
                        Text { text: "BARS"; color: panel.c.muted; font { family: panel.fontFamily; pixelSize: 13 * panel.u; bold: true; letterSpacing: 1.5 * panel.u } }
                        Flow {
                            Layout.fillWidth: true
                            spacing: 3 * panel.u
                            visible: coachBox.bars.length > 0
                            Repeater {
                                model: coachBox.bars
                                Rectangle {
                                    required property var modelData
                                    required property int index
                                    readonly property var lp: coachBox.co.loop
                                    readonly property bool inLoop: !!lp && index >= lp[0] && index <= lp[1]
                                    readonly property real miss: coachBox.missOf(index, modelData)
                                    readonly property int lvl: miss >= 0 ? panel.weakLevel(miss) : -1
                                    readonly property int rank: coachBox.weakTop.indexOf(index)
                                    width: 30 * panel.u; height: 30 * panel.u
                                    radius: 5 * panel.u
                                    color: panel.c.background
                                    Rectangle {  // notes missed here: the colour and how full the tile is (D71)
                                        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: Math.max(1, panel.u) }
                                        height: (parent.height - 2 * Math.max(1, panel.u)) * (parent.lvl + 1) / 4
                                        radius: parent.radius
                                        visible: parent.lvl >= 0
                                        opacity: 0.8
                                        color: parent.lvl >= 0 ? panel.weakHues[parent.lvl] : "transparent"
                                    }
                                    Text {  // the worst three, ranked
                                        visible: parent.rank >= 0
                                        anchors { right: parent.right; top: parent.top; margins: 1 * panel.u }
                                        text: parent.rank + 1
                                        color: panel.c.bright_foreground
                                        font { family: panel.fontFamily; pixelSize: 8 * panel.u; bold: true }
                                    }
                                    border.width: Math.max(1, (inLoop || coachBox.pick === index ? 2 : 1) * panel.u)
                                    border.color: coachBox.pick === index ? panel.c.yellow : inLoop ? panel.c.cyan : panel.c.selection
                                    Text { anchors.centerIn: parent; text: index + 1; color: panel.c.bright_foreground
                                           style: Text.Outline; styleColor: panel.c.background
                                           font { family: panel.fontFamily; pixelSize: 12 * panel.u; bold: parent.inLoop || parent.rank >= 0 } }
                                    MouseArea {
                                        anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                                        onClicked: {
                                            if (coachBox.pick < 0) { coachBox.pick = index; return }
                                            var a = Math.min(coachBox.pick, index), b = Math.max(coachBox.pick, index)
                                            coachBox.pick = -1
                                            rig.shortsAction("loop", a + "-" + b)
                                        }
                                    }
                                }
                            }
                            Row {  // the legend (D71): notes missed, across the last passes once a bar has enough
                                spacing: 8 * panel.u
                                height: 30 * panel.u
                                leftPadding: 10 * panel.u
                                Repeater {
                                    model: 4
                                    Row {
                                        required property int index
                                        anchors.verticalCenter: parent.verticalCenter
                                        spacing: 3 * panel.u
                                        Rectangle {
                                            anchors.verticalCenter: parent.verticalCenter
                                            width: 14 * panel.u; height: 14 * panel.u; radius: 3 * panel.u
                                            color: panel.c.background; border.width: Math.max(1, panel.u); border.color: panel.c.selection
                                            Rectangle { anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: Math.max(1, panel.u) }
                                                        height: (parent.height - 2 * Math.max(1, panel.u)) * (index + 1) / 4; opacity: 0.8
                                                        color: panel.weakHues[index] }
                                        }
                                        Text { anchors.verticalCenter: parent.verticalCenter; text: panel.weakNames[index]; color: panel.c.foreground
                                               font { family: panel.fontFamily; pixelSize: 11 * panel.u } }
                                    }
                                }
                                Text { anchors.verticalCenter: parent.verticalCenter; text: "missed"; color: panel.c.dark_foreground
                                       font { family: panel.fontFamily; pixelSize: 11 * panel.u } }
                            }
                        }
                        Text {
                            Layout.fillWidth: true
                            visible: coachBox.bars.length === 0
                            text: coachBox.co.grid ? "No bars found in this Section." : "The bars appear once the beat is found."
                            color: panel.c.dark_foreground
                            font { family: panel.fontFamily; pixelSize: 14 * panel.u }
                        }
                        Btn { visible: coachBox.bars.length === 0 && !coachBox.co.grid; text: "FIND BARS"; onHit: rig.shortsAction("grid", "") }
                        Btn { visible: !!coachBox.co.loop || coachBox.pick >= 0; text: "ALL"
                              onHit: { coachBox.pick = -1; rig.shortsAction("loop", "") } }
                    }

                    // progress: each pass's score, newest right; green = clean
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 12 * panel.u
                        visible: coachBox.passes.length > 0
                        Column {  // the last pass in plain words: what it's made of and what counts as clean (D63)
                            id: verdict
                            spacing: 2 * panel.u
                            readonly property var p: coachBox.last
                            readonly property var rule: coachBox.co.clean_rule || ({ hit_share: 0.93, extra_share: null, within_25ms: 0.75 })
                            readonly property bool extrasJudged: rule.extra_share !== null && rule.extra_share !== undefined
                            readonly property int hitPct: p && p.expected ? Math.round(100 * p.hit / p.expected) : 0
                            readonly property int onBeat: p && p.timing ? Math.round(100 * p.timing.within_25ms) : 0
                            readonly property int extraMax: p && p.expected && extrasJudged ? Math.floor(rule.extra_share * p.expected) : 0
                            // the clean rule's parts, worst first: what to work on next
                            readonly property string next: {
                                if (!p || p.clean) return ""
                                var gaps = []
                                if (hitPct < 100 * rule.hit_share) gaps.push([(100 * rule.hit_share - hitPct) / 100, "hit more of the notes (" + hitPct + " → " + Math.round(100 * rule.hit_share) + " %)"])
                                if (onBeat < 100 * rule.within_25ms) gaps.push([(100 * rule.within_25ms - onBeat) / 100, "tighten the timing (" + onBeat + " → " + Math.round(100 * rule.within_25ms) + " % on the beat)"])
                                if (extrasJudged && p.extra > extraMax) gaps.push([(p.extra - extraMax) / Math.max(1, p.expected), "cut the extra notes (" + p.extra + " → " + extraMax + " or fewer)"])
                                gaps.sort(function (a, b) { return b[0] - a[0] })
                                return gaps.length ? "Next: " + gaps.map(function (g) { return g[1] }).join(", then ") : ""
                            }
                            function line(label, value, ok) { return label + "  " + value + (ok ? "  ✓" : "") }
                            Row {
                                spacing: 10 * panel.u
                                Text { text: verdict.p ? Math.round(verdict.p.score) : ""; color: verdict.p && verdict.p.clean ? panel.c.green : panel.c.bright_foreground
                                       font { family: panel.fontFamily; pixelSize: 30 * panel.u; bold: true } }
                                Text { anchors.verticalCenter: parent.verticalCenter
                                       text: verdict.p ? (verdict.p.clean ? "CLEAN" : "SCORE") + "\nat " + Math.round(verdict.p.speed * 100) + " % speed" : ""
                                       color: verdict.p && verdict.p.clean ? panel.c.green : panel.c.muted; font { family: panel.fontFamily; pixelSize: 11 * panel.u } }
                            }
                            Text { text: verdict.p ? verdict.line("NOTES ", verdict.p.hit + " of " + verdict.p.expected + " hit (" + verdict.hitPct + " %)", verdict.hitPct >= 100 * verdict.rule.hit_share) : ""
                                   color: panel.c.foreground; font { family: panel.fontFamily; pixelSize: 12 * panel.u } }
                            Text { text: verdict.p && verdict.p.timing ? verdict.line("TIMING", verdict.onBeat + " % within 25 ms of the beat", verdict.onBeat >= 100 * verdict.rule.within_25ms) : ""
                                   color: panel.c.foreground; font { family: panel.fontFamily; pixelSize: 12 * panel.u } }
                            Text { visible: !!verdict.p && verdict.p.extra !== undefined && verdict.p.extra !== null
                                   text: !verdict.p ? "" : verdict.extrasJudged
                                         ? verdict.line("EXTRAS", verdict.p.extra + " notes the record doesn't have", verdict.p.extra <= verdict.extraMax)
                                         : "EXTRAS  ~" + verdict.p.extra + " beyond the record's · rough: pick and mute noise counts too, not scored"
                                   color: verdict.extrasJudged ? panel.c.foreground : panel.c.muted
                                   width: 360 * panel.u; wrapMode: Text.WordWrap; font { family: panel.fontFamily; pixelSize: 12 * panel.u } }
                            Text { visible: !!verdict.p && verdict.p.pitch_ok !== undefined && verdict.p.pitch_ok !== null
                                   text: verdict.p && verdict.p.pitch_ok !== null && verdict.p.pitch_ok !== undefined ? "PITCH   " + Math.round(100 * verdict.p.pitch_ok) + " % of hits on the right note" : ""
                                   color: panel.c.foreground; font { family: panel.fontFamily; pixelSize: 12 * panel.u } }
                            Text { visible: !!verdict.p && !!verdict.p.best; text: verdict.p && verdict.p.best ? verdict.p.best : ""
                                   color: panel.c.green; font { family: panel.fontFamily; pixelSize: 12 * panel.u; bold: true } }
                            Text { visible: verdict.next !== ""; text: verdict.next; width: 360 * panel.u; wrapMode: Text.WordWrap
                                   color: panel.c.cyan; font { family: panel.fontFamily; pixelSize: 12 * panel.u } }
                            Text { text: "Score: notes hit (a wrong note counts a quarter), scaled by timing. Clean = NOTES and TIMING ✓."
                                   width: 360 * panel.u; wrapMode: Text.WordWrap
                                   color: panel.c.dark_foreground; font { family: panel.fontFamily; pixelSize: 10 * panel.u } }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            Layout.alignment: Qt.AlignTop
                            spacing: 10 * panel.u
                            Canvas {
                                id: spark
                                Layout.fillWidth: true
                                height: 56 * panel.u
                                property var points: coachBox.passes
                                onPointsChanged: requestPaint()
                                onWidthChanged: requestPaint()
                                onPaint: {
                                    var g = getContext("2d"), w = width, h = height, d = points || []
                                    g.reset()
                                    if (!d.length) return
                                    var x = function (i) { return d.length < 2 ? w / 2 : 6 + i * (w - 12) / (d.length - 1) }
                                    var y = function (v) { return h - 4 - (h - 8) * Math.max(0, Math.min(100, v)) / 100 }
                                    g.globalAlpha = 0.35
                                    g.strokeStyle = panel.c.muted
                                    g.lineWidth = 1
                                    g.beginPath()
                                    for (var i = 0; i < d.length; i++) {  // speed, as a step line
                                        var sy = y((d[i].speed - 0.5) * 200)
                                        if (i === 0) g.moveTo(x(i), sy); else { g.lineTo(x(i), y((d[i - 1].speed - 0.5) * 200)); g.lineTo(x(i), sy) }
                                    }
                                    g.stroke()
                                    g.globalAlpha = 1
                                    g.strokeStyle = panel.c.cyan
                                    g.lineWidth = 2 * panel.u
                                    g.beginPath()
                                    for (i = 0; i < d.length; i++) { if (i === 0) g.moveTo(x(i), y(d[i].score)); else g.lineTo(x(i), y(d[i].score)) }
                                    g.stroke()
                                    for (i = 0; i < d.length; i++) {
                                        g.fillStyle = d[i].clean ? panel.c.green : panel.c.red
                                        g.beginPath(); g.arc(x(i), y(d[i].score), 3.5 * panel.u, 0, 2 * Math.PI); g.fill()
                                    }
                                }
                            }
                            Text {  // the weak spots (D71) and what DRILL does
                                Layout.fillWidth: true
                                wrapMode: Text.Wrap
                                textFormat: Text.StyledText
                                text: (coachBox.weakReady ? "<b>NOTES MISSED, LAST " + coachBox.weak.passes + " PASSES</b> · " : "")
                                      + coachBox.weakText + (coachBox.drillText ? " <font color='" + panel.c.dark_foreground + "'>" + coachBox.drillText + "</font>" : "")
                                color: coachBox.weakReady ? panel.c.foreground : panel.c.dark_foreground
                                font { family: panel.fontFamily; pixelSize: 12 * panel.u }
                            }
                            Btn { text: "DRILL WEAK SPOTS"; primary: coachBox.weakReady; active: !!coachBox.weak.drill; hue: panel.weakHues[3]
                                  onHit: { coachBox.pick = -1; rig.shortsAction("drill", "") } }
                        }
                    }
                }
            }

            Flow {  // wraps in a narrow window
                Layout.fillWidth: true
                spacing: 12 * panel.u
                Btn { text: "▶ PRACTICE  (SW1)"; primary: true; hue: panel.c.cyan; onHit: rig.shortsAction("practice", "") }
                Btn { text: panel.planSt.state === "running" ? "NEXT STEP  (SW5)" : "NEXT  (SW5)"; onHit: rig.shortsAction("next", "") }
                Btn { text: "STUDIO  (⇧S)"; hue: panel.c.yellow; onHit: panel.openStudio() }
                Btn { text: "NOTES"; hue: panel.c.cyan; onHit: panel.openNotes() }
                Btn { text: "TAKES"; hue: panel.c.magenta; onHit: panel.openTakes() }
                Btn { text: "● FILM IT"; hue: panel.c.red; active: panel.sections.length > 0; onHit: panel.openFilm() }
                Btn { text: "PROGRESS  (P)"; hue: panel.c.green; onHit: panel.openProgress() }
                Btn { text: "PIPELINE  (I)"; hue: panel.c.red; onHit: panel.openPipeline() }
                Btn { text: "CAMERAS"; hue: panel.c.yellow; onHit: panel.openCameras() }
                Btn { text: remote && remote.state.on ? "PHONE · ON" : "PHONE"; hue: panel.c.green
                      primary: !!(remote && remote.state.on); onHit: panel.phoneOpen = true }
            }
                Text {
                    Layout.fillWidth: true
                    text: panel.s && panel.s.text ? panel.s.text : "Bank 9 on the pedal: SW2/SW3 change the speed."
                    elide: Text.ElideRight
                    color: panel.c.dark_foreground
                    font { family: panel.fontFamily; pixelSize: 14 * panel.u }
                }
            }
        }
    }

    PlanCard {
        anchors.fill: parent
        visible: panel.planOpen
        c: panel.c; u: panel.u; fontFamily: panel.fontFamily
        onClose: panel.planOpen = false
    }

    RemoteCard {
        anchors.fill: parent
        visible: panel.phoneOpen
        c: panel.c; u: panel.u; fontFamily: panel.fontFamily
        onClose: panel.phoneOpen = false
    }
}
