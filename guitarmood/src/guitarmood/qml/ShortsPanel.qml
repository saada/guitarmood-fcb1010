import QtQuick
import QtQuick.Layouts

// LEARN (was SHORTS; D99 names it for what it is): the Section library (practice.py). Click a Section to practice it next, pick the song or
// its Backing (the guitar removed). On the pedal, bank 9: SW1 practice, SW2/SW3 speed, SW4 Take,
// SW5 = the next Section whenever no Take is waiting to be kept or discarded.
//
// On the responsive primitives (D94, qml/README-UI.md): a UiModal whose body is laid out by room.
//   split    a roomy card (≥ 960 px at scale 1, 1920x540 included): the Sections list beside the
//            practice column, each scrolling on its own; the way to the other panels a toolbar under the title.
//   stacked  a tall, narrower card (960x1080): the Sections over the practice column.
//   tabs     a small tile (800x500, 640x400): SECTIONS · PRACTICE · MORE, one at a time, so the
//            practice controls get the whole width; MORE holds the way to the other panels.
// PRACTICE (SW1) and NEXT (SW5) are always in the footer, beside the status line when there's room.
// TODAY'S PLAN and the phone remote are their own sheets over it (PlanCard, RemoteCard).
Item {
    id: panel
    objectName: "shortsPanel"
    readonly property var s: rig.shorts
    readonly property var sections: s && s.sections ? s.sections : []
    readonly property string hear: s && s.hear ? s.hear : "song"
    property alias page: modal.page  // LEARN's PRACTICE OPTIONS page (Main.qml, D105), not a sheet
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

    function secs(x) { return x >= 60 ? Math.floor(x / 60) + ":" + String(Math.round(x % 60)).padStart(2, "0") : Math.round(x) + " s" }
    // weak spots (D71): a bar's missed notes in four steps, blue to vermillion (Okabe-Ito: apart for
    // every common colour blindness), and the tile filled a quarter more each step, so it reads in grey too
    readonly property var weakHues: ["#0072B2", "#56B4E9", "#E69F00", "#D55E00"]
    readonly property var weakNames: ["under 5 %", "5–15 %", "15–30 %", "30 % +"]
    function weakLevel(miss) { return miss >= 0.30 ? 3 : miss >= 0.15 ? 2 : miss >= 0.05 ? 1 : 0 }

    // ---------------------------------------------------------------- the layout by room (D94)
    readonly property string mode: Ui.narrow || modal.card.width < Ui.dp(960) ? "tabs"
                                 : Ui.portrait ? "stacked" : "split"
    property string tab: "practice"  // the tabs layout's page: sections | practice | more
    readonly property string currentName: {
        for (var i = 0; i < sections.length; i++) if (sections[i].id === (s ? s.current : "")) return sections[i].name
        return ""
    }
    // the way to the other panels: a toolbar under the title when there's room, the MORE tab when there isn't
    readonly property var nav: [
        { text: "STUDIO", hint: "⇧S", tone: "warn", go: "studio" },
        { text: "NOTES", hint: "N", tone: "info", go: "notes" },
        { text: "TAKES", hint: "", tone: "magic", go: "takes" },
        { text: "● FILM IT", hint: "", tone: "bad", go: "film", off: sections.length === 0 },
        { text: "PROGRESS", hint: "P", tone: "good", go: "progress" },
        { text: "PIPELINE", hint: "I", tone: "bad", go: "pipeline" },
        { text: "CAMERAS", hint: "", tone: "warn", go: "cameras" },
        { text: remote && remote.state.on ? "PHONE · ON" : "PHONE", hint: "", tone: "good", go: "phone", on: !!(remote && remote.state.on) }
    ]
    function go(where) {
        if (where === "studio") openStudio()
        else if (where === "notes") openNotes()
        else if (where === "takes") openTakes()
        else if (where === "film") openFilm()
        else if (where === "progress") openProgress()
        else if (where === "pipeline") openPipeline()
        else if (where === "cameras") openCameras()
        else if (where === "phone") phoneOpen = true
    }

    component NavButton: UiButton {
        required property var modelData
        text: modelData.text; hint: modelData.hint; tone: modelData.tone
        checked: !!modelData.on
        enabled: !modelData.off
        onClicked: panel.go(modelData.go)
    }
    component Group: Row {  // a CAPS label and its buttons, one setting of Practice
        property alias label: groupLabel.text
        default property alias buttons: groupRow.data
        spacing: Ui.gapS
        UiText { id: groupLabel; role: "label"; anchors.verticalCenter: parent.verticalCenter; elide: Text.ElideNone }
        Row { id: groupRow; spacing: Ui.gapXs }
    }

    UiModal {
        id: modal
        anchors.fill: parent
        title: "LEARN"
        subtitle: Ui.short ? "" : "Pick a Section, practice it, then film it. Bank 9 on the pedal brings it up on the board."
        accent: Ui.c.cyan
        maxWidth: 1500
        scrollBody: false
        dismissOnScrim: true
        onClose: panel.close()
        footerText: panel.s && panel.s.text ? panel.s.text : "Bank 9 on the pedal: SW2/SW3 change the speed."

        footerInline: true

        // under the title: TODAY'S PLAN's chip on the left; on the right the way to the other panels (a
        // toolbar: beside the chip when it fits, else on its own line, wrapping), or the tabs on a small tile
        tools: Item {
            id: toolbar
            width: parent ? parent.width : 0
            readonly property real chipW: planChip.show ? Math.min(planChip.implicitWidth, width) : 0
            readonly property real rightW: {
                let w = 0, n = 0
                for (let i = 0; i < rightFlow.children.length; i++) {
                    const ch = rightFlow.children[i]
                    if (!(ch instanceof Repeater)) { w += ch.implicitWidth; n++ }
                }
                return w + Math.max(0, n - 1) * rightFlow.spacing
            }
            readonly property bool beside: chipW === 0 || chipW + Ui.gapL + rightW <= width
            implicitHeight: beside ? Math.max(planChip.show ? planChip.height : 0, rightBox.height)
                                   : planChip.height + Ui.gapS + rightBox.height
            height: implicitHeight

            // TODAY'S PLAN (D74): a chip under the title, its card holds the rest
            Rectangle {
                id: planChip
                objectName: "planChip"
                readonly property bool show: panel.sections.length > 0 && panel.plan.steps.length > 0
                visible: show
                y: toolbar.beside ? (toolbar.height - height) / 2 : 0
                width: toolbar.chipW
                implicitWidth: chipRow.implicitWidth + Ui.gapM + Ui.gapXs
                implicitHeight: Math.max(Ui.minTouch + 2 * Ui.gapXs, chipRow.implicitHeight + Ui.gapXs * 2)
                height: implicitHeight
                radius: Ui.radiusS
                color: panel.planGoing ? Qt.alpha(Ui.c.cyan, 0.16) : planArea.containsMouse ? Ui.c.lighter_background : "transparent"
                border.width: Ui.line
                border.color: panel.planGoing ? Ui.c.cyan : Ui.c.selection
                MouseArea { id: planArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: panel.planOpen = true }
                RowLayout {
                    id: chipRow
                    anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: Ui.gapM; rightMargin: Ui.gapXs }
                    spacing: Ui.gapS
                    UiText {
                        Layout.fillWidth: true
                        role: "label"
                        text: panel.planLine
                        color: panel.planGoing ? Ui.c.bright_foreground : Ui.c.cyan
                    }
                    UiText { visible: text !== ""; role: "label"; elide: Text.ElideNone; text: panel.planLeft
                             color: panel.planSt.up ? Ui.c.yellow : Ui.c.bright_foreground }
                    UiButton {  // its one action: START, NEXT STEP, RESUME, or the summary
                        size: "s"; primary: true; tone: "cyan"
                        text: panel.planSt.state === "running" ? "NEXT STEP" : panel.planSt.state === "paused" ? "▶ RESUME"
                            : panel.planSt.state === "ready" ? "▶ START" : "SUMMARY"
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
            Item {
                id: rightBox
                visible: panel.sections.length > 0 || panel.mode !== "tabs"
                width: Math.min(toolbar.rightW + 1, toolbar.width)
                height: rightFlow.implicitHeight
                x: toolbar.beside ? toolbar.width - width : 0
                y: toolbar.beside ? (toolbar.height - height) / 2 : planChip.height + Ui.gapS
                Flow {
                    id: rightFlow
                    width: parent.width
                    spacing: panel.mode === "tabs" ? Ui.gapXs : Ui.gapS
                    Repeater {  // the tabs layout: one page at a time
                        model: panel.mode === "tabs" ? [["sections", "SECTIONS"], ["practice", "PRACTICE"], ["more", "MORE"]] : []
                        UiButton {
                            required property var modelData
                            size: "s"; tone: "cyan"
                            text: modelData[1]
                            checked: panel.tab === modelData[0]
                            onClicked: panel.tab = modelData[0]
                        }
                    }
                    Repeater {
                        model: panel.mode !== "tabs" ? panel.nav : []
                        NavButton { size: "s" }
                    }
                }
            }
        }

        actions: [
            UiButton { text: "▶ PRACTICE"; hint: "SW1"; primary: true; tone: "cyan"; action: true
                       onClicked: rig.shortsAction("practice", "") },
            UiButton { text: panel.planSt.state === "running" ? "NEXT STEP" : "NEXT"; hint: "SW5"; action: true
                       onClicked: rig.shortsAction("next", "") }
        ]

        UiText {
            Layout.fillWidth: true
            visible: panel.sections.length === 0
            role: "bodyLarge"
            wrapMode: Text.WordWrap
            color: Ui.c.dark_foreground
            text: "No Sections saved yet: open the STUDIO to add a song and mark one."
        }

        GridLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: panel.sections.length > 0
            columns: panel.mode === "split" ? 2 : 1
            columnSpacing: Ui.gapL
            rowSpacing: Ui.gapM

            // ------------------------------------------------ the Sections
            UiList {
                id: sectionList
                readonly property bool twoLine: width < Ui.dp(470)
                visible: panel.mode !== "tabs" || panel.tab === "sections"
                Layout.fillWidth: panel.mode !== "split"
                Layout.preferredWidth: panel.mode === "split" ? Math.max(Ui.dp(300), Math.min(Ui.dp(560), modal.card.width * 0.36)) : -1
                Layout.fillHeight: panel.mode !== "stacked"
                Layout.preferredHeight: panel.mode === "stacked" ? Math.min(view.contentHeight, modal.scroller.height * 0.4) : -1
                Layout.minimumHeight: Ui.dp(80)
                spacing: Ui.gapXs
                model: panel.sections
                function showCurrent() {
                    for (var i = 0; i < panel.sections.length; i++)
                        if (panel.sections[i].id === panel.s.current) { view.positionViewAtIndex(i, ListView.Contain); return }
                }
                onVisibleChanged: if (visible) Qt.callLater(showCurrent)
                Component.onCompleted: Qt.callLater(showCurrent)
                delegate: Rectangle {
                    id: secRow
                    required property var modelData
                    required property int index
                    readonly property bool current: modelData.id === panel.s.current
                    width: ListView.view.width
                    height: Math.max(Ui.touch, secBody.implicitHeight + 2 * Ui.gapS)
                    radius: Ui.radiusS
                    color: current ? Qt.alpha(Ui.c.cyan, 0.18) : rowArea.containsMouse ? Ui.c.lighter_background : "transparent"
                    border.width: Ui.line
                    border.color: current ? Ui.c.cyan : Ui.c.selection
                    RowLayout {
                        id: secBody
                        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: Ui.gapM; rightMargin: Ui.gapM }
                        spacing: Ui.gapM
                        UiText { Layout.preferredWidth: Ui.dp(24); text: secRow.index + 1; color: Ui.c.muted; font.bold: true }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 0
                            UiText {
                                Layout.fillWidth: true
                                role: "bodyLarge"
                                text: secRow.modelData.name
                                color: secRow.current ? Ui.c.bright_foreground : Ui.c.foreground
                                font.bold: secRow.current
                            }
                            UiText {  // a narrow list: the facts under the name
                                visible: sectionList.twoLine
                                Layout.fillWidth: true
                                role: "caption"
                                text: panel.secs(secRow.modelData.seconds) + (secRow.modelData.backing ? "" : " · no Backing yet")
                            }
                        }
                        UiText { visible: !sectionList.twoLine && !secRow.modelData.backing; role: "caption"; elide: Text.ElideNone
                                 text: "no Backing yet"; color: Ui.c.muted }
                        UiText { visible: !sectionList.twoLine; elide: Text.ElideNone; text: panel.secs(secRow.modelData.seconds)
                                 color: Ui.c.dark_foreground }
                    }
                    MouseArea {
                        id: rowArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            rig.shortsAction("select", secRow.modelData.id)
                            if (panel.mode === "tabs") panel.tab = "practice"
                        }
                    }
                }
            }

            // ------------------------------------------------ coaching (D59/D60): the practice column
            UiScroll {
                id: coachScroll
                visible: panel.mode !== "tabs" || panel.tab === "practice"
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.minimumHeight: Ui.dp(80)

                Rectangle {
                    id: coachBox
                    Layout.fillWidth: true
                    implicitHeight: coachCol.implicitHeight + 2 * Ui.gapM
                    radius: Ui.radiusM
                    color: Ui.c.darker_background
                    border.width: Ui.line
                    border.color: Ui.c.selection
                    readonly property var co: panel.s && panel.s.coach ? panel.s.coach : ({})
                    readonly property var bars: co.bars || []
                    readonly property var passes: co.passes || []
                    readonly property var last: passes.length ? passes[passes.length - 1] : null
                    property int pick: -1  // the first bar tapped of a new loop
                    readonly property var weak: co.weak || ({})
                    readonly property var weakTop: weak.top || []
                    readonly property bool weakReady: weakTop.length > 0
                    readonly property real tile: Math.max(Ui.minTouch + 2, Ui.dp(34))  // a bar's tile: a finger's target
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
                        anchors { left: parent.left; right: parent.right; top: parent.top; margins: Ui.gapM }
                        spacing: Ui.gapM

                        RowLayout {  // the Section that plays, and how fast
                            Layout.fillWidth: true
                            spacing: Ui.gapM
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 0
                                UiText { role: "label"; text: "PRACTICE"; color: Ui.c.cyan }
                                UiText { Layout.fillWidth: true; role: "bodyLarge"; font.bold: true; color: Ui.c.bright_foreground
                                         text: panel.currentName || "No Section picked" }
                            }
                            ColumnLayout {
                                visible: !!coachBox.co.speed
                                spacing: 0
                                UiText { Layout.alignment: Qt.AlignRight; role: "label"; text: "SPEED" }
                                UiText { Layout.alignment: Qt.AlignRight; role: "title"; elide: Text.ElideNone  // stage type (D99)
                                         font.pixelSize: Math.round(Ui.stage * 0.8); lineHeight: 0.9
                                         text: coachBox.co.speed ? Math.round(coachBox.co.speed * 100) + " %" : "" }
                            }
                        }

                        Flow {  // the settings: what plays, the click, the trainer, the guide; wraps on a narrow column
                            Layout.fillWidth: true
                            spacing: Ui.gapL
                            Group {
                                label: "PLAYS"
                                Repeater {
                                    model: [["song", "SONG"], ["backing", "BACKING"]]
                                    UiButton { required property var modelData; size: "s"; tone: "cyan"; text: modelData[1]
                                               checked: panel.hear === modelData[0]; onClicked: rig.shortsAction("hear", modelData[0]) }
                                }
                            }
                            Group {
                                label: "CLICK"
                                Repeater {
                                    model: [["off", "OFF"], ["count-in", "COUNT-IN"], ["on", "ON"]]
                                    UiButton { required property var modelData; size: "s"; tone: "cyan"; text: modelData[1]
                                               checked: coachBox.co.click === modelData[0]; onClicked: rig.shortsAction("click", modelData[0]) }
                                }
                            }
                            Group {
                                label: "TRAINER"
                                UiButton { size: "s"; tone: "good"; text: coachBox.co.trainer ? "ON" : "OFF"; checked: !!coachBox.co.trainer
                                           onClicked: rig.shortsAction("trainer", coachBox.co.trainer ? "off" : "on") }
                            }
                            Group {  // the record's guitar under the Backing, at a level (D79)
                                label: "GUIDE"
                                opacity: coachBox.co.guide_ok ? 1 : 0.5
                                Repeater {
                                    model: [[0, "OFF"], [25, "25 %"], [50, "50 %"], [100, "FULL"]]
                                    UiButton { required property var modelData; size: "s"; tone: "warn"; text: modelData[1]
                                               checked: (coachBox.co.guide || 0) === modelData[0]
                                               onClicked: rig.shortsAction("guide", String(modelData[0])) }
                                }
                            }
                            Group {  // one pass the record's guitar, the next yours (D79)
                                label: "HEAR, THEN PLAY"
                                opacity: coachBox.co.guide_ok ? 1 : 0.5
                                UiButton { size: "s"; tone: "warn"; text: coachBox.co.hear_first ? "ON" : "OFF"; checked: !!coachBox.co.hear_first
                                           onClicked: rig.shortsAction("hearfirst", coachBox.co.hear_first ? "off" : "on") }
                            }
                        }
                        UiText {
                            visible: !coachBox.co.guide_ok
                            Layout.fillWidth: true
                            role: "caption"
                            wrapMode: Text.WordWrap
                            text: "Guide and hear-then-play work with the Backing."
                        }
                        StemMixer { Layout.fillWidth: true; mix: coachBox.co.mix || ({}) }  // the record's parts, per Section (D102)

                        Rectangle { Layout.fillWidth: true; implicitHeight: Ui.line; color: Ui.c.selection }

                        // the bars: tap two to loop them; coloured by the last pass
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: Ui.gapS
                            UiText { role: "label"; text: "BARS"; elide: Text.ElideNone }
                            UiText {
                                Layout.fillWidth: true
                                role: "caption"
                                text: coachBox.bars.length === 0 ? (coachBox.co.grid ? "No bars found in this Section." : "The bars appear once the beat is found.")
                                    : coachBox.pick >= 0 ? "Now the last bar of the loop" : "Tap two bars to loop them"
                            }
                            UiButton { visible: coachBox.bars.length === 0 && !coachBox.co.grid; size: "s"; text: "FIND BARS"
                                       onClicked: rig.shortsAction("grid", "") }
                            UiButton { visible: !!coachBox.co.loop || coachBox.pick >= 0; size: "s"; text: "ALL"
                                       onClicked: { coachBox.pick = -1; rig.shortsAction("loop", "") } }
                        }
                        Flow {
                            Layout.fillWidth: true
                            visible: coachBox.bars.length > 0
                            spacing: Ui.gapXs
                            Repeater {
                                model: coachBox.bars
                                Rectangle {
                                    id: tileBox
                                    required property var modelData
                                    required property int index
                                    readonly property var lp: coachBox.co.loop
                                    readonly property bool inLoop: !!lp && index >= lp[0] && index <= lp[1]
                                    readonly property real miss: coachBox.missOf(index, modelData)
                                    readonly property int lvl: miss >= 0 ? panel.weakLevel(miss) : -1
                                    readonly property int rank: coachBox.weakTop.indexOf(index)
                                    readonly property real edge: inLoop || coachBox.pick === index ? 2 * Ui.line : Ui.line
                                    width: coachBox.tile; height: coachBox.tile
                                    radius: Ui.radiusS * 0.7
                                    color: Ui.c.background
                                    border.width: edge
                                    border.color: coachBox.pick === index ? Ui.c.yellow : inLoop ? Ui.c.cyan : Ui.c.selection
                                    Rectangle {  // notes missed here: the colour and how full the tile is (D71)
                                        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: tileBox.edge }
                                        height: (parent.height - 2 * tileBox.edge) * (tileBox.lvl + 1) / 4
                                        radius: parent.radius * 0.6
                                        visible: tileBox.lvl >= 0
                                        opacity: 0.8
                                        color: tileBox.lvl >= 0 ? panel.weakHues[tileBox.lvl] : "transparent"
                                    }
                                    Text {  // the bar's number, top left (a calendar's day), clear of the rank
                                        anchors { left: parent.left; top: parent.top; leftMargin: Ui.gapXs; topMargin: 1 }
                                        text: tileBox.index + 1
                                        color: Ui.c.bright_foreground
                                        style: Text.Outline; styleColor: Ui.c.background
                                        font { family: Ui.font; pixelSize: Ui.caption; bold: tileBox.inLoop || tileBox.rank >= 0 }
                                    }
                                    Text {  // the worst three, ranked, bottom right (on the fill, outlined)
                                        visible: tileBox.rank >= 0
                                        anchors { right: parent.right; bottom: parent.bottom; rightMargin: Ui.gapXs; bottomMargin: 1 }
                                        text: "#" + (tileBox.rank + 1)
                                        color: Ui.c.bright_foreground
                                        style: Text.Outline; styleColor: Ui.c.background
                                        font { family: Ui.font; pixelSize: Ui.minFont; bold: true }
                                    }
                                    MouseArea {
                                        anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                                        onClicked: {
                                            if (coachBox.pick < 0) { coachBox.pick = tileBox.index; return }
                                            var a = Math.min(coachBox.pick, tileBox.index), b = Math.max(coachBox.pick, tileBox.index)
                                            coachBox.pick = -1
                                            rig.shortsAction("loop", a + "-" + b)
                                        }
                                    }
                                }
                            }
                        }
                        Flow {  // the legend (D71): notes missed, across the last passes once a bar has enough
                            Layout.fillWidth: true
                            visible: coachBox.bars.length > 0
                            spacing: Ui.gapM
                            Repeater {
                                model: 4
                                Row {
                                    required property int index
                                    spacing: Ui.gapXs
                                    Rectangle {
                                        anchors.verticalCenter: parent.verticalCenter
                                        width: Ui.dp(14); height: width; radius: Ui.radiusS * 0.5
                                        color: Ui.c.background; border.width: Ui.line; border.color: Ui.c.selection
                                        Rectangle { anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: Ui.line }
                                                    height: (parent.height - 2 * Ui.line) * (index + 1) / 4; opacity: 0.8
                                                    color: panel.weakHues[index] }
                                    }
                                    UiText { role: "caption"; elide: Text.ElideNone; text: panel.weakNames[index]; color: Ui.c.foreground }
                                }
                            }
                            UiText { role: "caption"; elide: Text.ElideNone; text: "missed" }
                        }

                        // progress: each pass's score, newest right; green = clean
                        Rectangle { visible: coachBox.passes.length > 0; Layout.fillWidth: true; implicitHeight: Ui.line; color: Ui.c.selection }
                        UiRow {
                            Layout.fillWidth: true
                            visible: coachBox.passes.length > 0
                            stackBelow: Ui.dp(640)
                            columnSpacing: Ui.gapL
                            ColumnLayout {  // the last pass in plain words: what it's made of and what counts as clean (D63)
                                id: verdict
                                Layout.alignment: Qt.AlignTop
                                Layout.fillWidth: true
                                Layout.preferredWidth: Ui.dp(360)
                                spacing: Ui.gapXs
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
                                RowLayout {
                                    spacing: Ui.gapM
                                    UiText { role: "headline"; elide: Text.ElideNone; text: verdict.p ? Math.round(verdict.p.score) : ""
                                             font.pixelSize: Math.round(Ui.stage * 0.8); lineHeight: 0.9  // stage type (D99)
                                             color: verdict.p && verdict.p.clean ? Ui.c.green : Ui.c.bright_foreground }
                                    ColumnLayout {
                                        spacing: 0
                                        UiText { role: "label"; elide: Text.ElideNone; text: verdict.p ? (verdict.p.clean ? "CLEAN" : "SCORE") : ""
                                                 color: verdict.p && verdict.p.clean ? Ui.c.green : Ui.c.dark_foreground }
                                        UiText { role: "caption"; elide: Text.ElideNone
                                                 text: verdict.p ? "at " + Math.round(verdict.p.speed * 100) + " % speed" : "" }
                                    }
                                }
                                UiText { Layout.fillWidth: true; wrapMode: Text.WordWrap
                                         text: verdict.p ? verdict.line("NOTES ", verdict.p.hit + " of " + verdict.p.expected + " hit (" + verdict.hitPct + " %)", verdict.hitPct >= 100 * verdict.rule.hit_share) : "" }
                                UiText { Layout.fillWidth: true; wrapMode: Text.WordWrap; visible: text !== ""
                                         text: verdict.p && verdict.p.timing ? verdict.line("TIMING", verdict.onBeat + " % within 25 ms of the beat", verdict.onBeat >= 100 * verdict.rule.within_25ms) : "" }
                                UiText { Layout.fillWidth: true; wrapMode: Text.WordWrap
                                         visible: !!verdict.p && verdict.p.extra !== undefined && verdict.p.extra !== null
                                         text: !verdict.p ? "" : verdict.extrasJudged
                                               ? verdict.line("EXTRAS", verdict.p.extra + " notes the record doesn't have", verdict.p.extra <= verdict.extraMax)
                                               : "EXTRAS  ~" + verdict.p.extra + " beyond the record's · rough: pick and mute noise counts too, not scored"
                                         color: verdict.extrasJudged ? Ui.c.foreground : Ui.c.dark_foreground }
                                UiText { Layout.fillWidth: true; wrapMode: Text.WordWrap
                                         visible: !!verdict.p && verdict.p.pitch_ok !== undefined && verdict.p.pitch_ok !== null
                                         text: verdict.p && verdict.p.pitch_ok !== null && verdict.p.pitch_ok !== undefined ? "PITCH   " + Math.round(100 * verdict.p.pitch_ok) + " % of hits on the right note" : "" }
                                UiText { Layout.fillWidth: true; wrapMode: Text.WordWrap; visible: !!verdict.p && !!verdict.p.best
                                         text: verdict.p && verdict.p.best ? verdict.p.best : ""; color: Ui.c.green; font.bold: true }
                                UiText { Layout.fillWidth: true; wrapMode: Text.WordWrap; visible: verdict.next !== ""
                                         text: verdict.next; color: Ui.c.cyan }
                                UiText { Layout.fillWidth: true; wrapMode: Text.WordWrap; role: "caption"
                                         text: "Score: notes hit (a wrong note counts a quarter), scaled by timing. Clean = NOTES and TIMING ✓." }
                            }
                            ColumnLayout {
                                Layout.alignment: Qt.AlignTop
                                Layout.fillWidth: true
                                spacing: Ui.gapS
                                Canvas {
                                    id: spark
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: Ui.dp(64)
                                    property var points: coachBox.passes
                                    onPointsChanged: requestPaint()
                                    onWidthChanged: requestPaint()
                                    onHeightChanged: requestPaint()
                                    onPaint: {
                                        var g = getContext("2d"), w = width, h = height, d = points || []
                                        g.reset()
                                        if (!d.length) return
                                        var x = function (i) { return d.length < 2 ? w / 2 : 6 + i * (w - 12) / (d.length - 1) }
                                        var y = function (v) { return h - 4 - (h - 8) * Math.max(0, Math.min(100, v)) / 100 }
                                        g.globalAlpha = 0.35
                                        g.strokeStyle = Ui.c.muted
                                        g.lineWidth = 1
                                        g.beginPath()
                                        for (var i = 0; i < d.length; i++) {  // speed, as a step line
                                            var sy = y((d[i].speed - 0.5) * 200)
                                            if (i === 0) g.moveTo(x(i), sy); else { g.lineTo(x(i), y((d[i - 1].speed - 0.5) * 200)); g.lineTo(x(i), sy) }
                                        }
                                        g.stroke()
                                        g.globalAlpha = 1
                                        g.strokeStyle = Ui.c.cyan
                                        g.lineWidth = 2 * Ui.scale
                                        g.beginPath()
                                        for (i = 0; i < d.length; i++) { if (i === 0) g.moveTo(x(i), y(d[i].score)); else g.lineTo(x(i), y(d[i].score)) }
                                        g.stroke()
                                        for (i = 0; i < d.length; i++) {
                                            g.fillStyle = d[i].clean ? Ui.c.green : Ui.c.red
                                            g.beginPath(); g.arc(x(i), y(d[i].score), 3.5 * Ui.scale, 0, 2 * Math.PI); g.fill()
                                        }
                                    }
                                }
                                UiText {  // the weak spots (D71) and what DRILL does
                                    Layout.fillWidth: true
                                    wrapMode: Text.WordWrap
                                    textFormat: Text.StyledText
                                    text: (coachBox.weakReady ? "<b>NOTES MISSED, LAST " + coachBox.weak.passes + " PASSES</b> · " : "")
                                          + coachBox.weakText + (coachBox.drillText ? " <font color='" + Ui.c.dark_foreground + "'>" + coachBox.drillText + "</font>" : "")
                                    color: coachBox.weakReady ? Ui.c.foreground : Ui.c.dark_foreground
                                }
                                UiButton { text: "DRILL WEAK SPOTS"; primary: coachBox.weakReady; enabled: !!coachBox.weak.drill; tone: panel.weakHues[3]
                                           Layout.maximumWidth: parent.width
                                           onClicked: { coachBox.pick = -1; rig.shortsAction("drill", "") } }
                            }
                        }
                    }
                }
            }

            // ------------------------------------------------ MORE (the tabs layout): the other panels
            UiScroll {
                visible: panel.mode === "tabs" && panel.tab === "more"
                Layout.fillWidth: true
                Layout.fillHeight: true
                UiText { Layout.fillWidth: true; role: "caption"; wrapMode: Text.WordWrap
                         text: "The rest of practice and filming. A bigger window shows these under the title." }
                UiGrid {
                    Layout.fillWidth: true
                    minCell: 180; maxColumns: 4
                    Repeater {
                        model: panel.nav
                        NavButton { Layout.fillWidth: true; size: "l" }
                    }
                }
            }
        }
    }

    PlanCard {
        anchors.fill: parent
        visible: panel.planOpen
        onClose: panel.planOpen = false
    }

    RemoteCard {
        anchors.fill: parent
        visible: panel.phoneOpen
        onClose: panel.phoneOpen = false
    }
}
