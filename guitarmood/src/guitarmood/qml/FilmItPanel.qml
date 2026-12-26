import QtQuick
import QtQuick.Layouts

// FILM IT (filming.py, experiments D76), a mission in three steps (D119): the ready checks light up one by
// one, 3 Takes roll back to back with a countdown between them, and the best one wins by itself. The pedal
// drives it too (bank 8 FILM, practice.py FILM_SWITCHES): SW1 starts it, and stops it keeping the best so far;
// SW2 records this Take again. The foot strip names them.
//
// A UiModal (D94): start / stop / open in TAKES in the footer, always on screen. The pre-flight puts the
// cameras' 9:16 frames beside the checks on a landscape card (as big as the height allows, in one or two
// rows), above them on a narrow or portrait one. What needs fixing comes first, each with its fix; what's
// fine is a lamp and a name. The session is one big sign (REC on solid red, the countdown's number, the
// winner), read from 2 m, over a card per Take that fills as its score lands.
//
// filming.state changes twice a second, five times while tuning: the Repeaters count rows (model: n) and
// read theirs by index, so a row lives as long as its place and only what changed is painted or moves.
UiModal {
    id: panel
    objectName: "filmPanel"
    readonly property var st: filming ? filming.state : ({})  // null while the app shuts down
    readonly property var checks: st.checks || []
    readonly property var cams: checks.filter(function (x) { return x.id.indexOf("camera:") === 0 })
    readonly property var fixes: checks.filter(function (x) { return x.level === "fail" }).concat(checks.filter(function (x) { return x.level === "warn" }))
    readonly property var fine: checks.filter(function (x) { return x.level === "ok" })
    readonly property var v: st.verdict || ({})
    readonly property var se: st.session || null
    readonly property bool sessionView: st.view === "session" && !!se
    readonly property bool active: !!se && ["starting", "recording", "scoring", "between", "deciding"].indexOf(se.state) >= 0
    readonly property bool done: sessionView && se.state === "done"
    readonly property var takeList: se && se.takes ? se.takes.filter(function (t) { return t.state !== "discarded" }) : []
    readonly property string bigButton: Ui.short ? "m" : "l"

    function tone(level) { return level === "fail" ? "bad" : level === "warn" ? "warn" : "good" }
    function hue(level) { return Ui.tone(tone(level)) }

    // the checks light up one by one, once per opening and Section: only their lamps wait, never the words or the button
    property int lit: 0
    property string rolledFor: "-"  // the Section they've had their turn for ("-": none yet)
    function roll() {
        if (!checks.length) { lit = 0; return }
        const had = rolledFor === (st.section || "")
        if (visible) rolledFor = st.section || ""
        if (had || Fx.off || !visible) { if (!rolling.running) lit = checks.length; return }
        lit = 0; rolling.restart()
    }
    onChecksChanged: roll()
    onVisibleChanged: { if (!visible) { rolling.stop(); rolledFor = "-" } else roll() }
    readonly property string section: st.section || ""
    Timer { id: rolling; interval: 2 * Fx.stagger; repeat: true
            onTriggered: { panel.lit++; if (panel.lit >= panel.checks.length) stop() } }
    Connections { target: Fx; function onOffChanged() { if (Fx.off) { rolling.stop(); panel.lit = panel.checks.length } } }

    readonly property string renderLine: {
        var j = se && se.job
        if (!j) return "Its Short comes next"
        if (j.short) return "Its Short is ready"
        if (j.state === "failed") return "Its Short failed to render: " + (j.error || j.note || "see Takes")
        if (j.state === "running") return "Rendering its Short: " + Math.round((j.progress || 0) * 100) + " %"
        if (j.state === "paused") return "Its Short waits while the rig plays"
        return "Its Short renders when you're done for today"
    }
    readonly property bool counting: !!se && se.state === "between" && se.left_s !== null && se.left_s !== undefined
    readonly property var sign: {  // the session's one big sign: its word, the line under it, its hue; solid while a Take records
        if (!se) return ({ word: "", line: "", hue: Ui.c.cyan, solid: false })
        var take = "Take " + se.n + " of " + se.of
        if (se.state === "starting") return { word: "Get ready", line: se.of + " Takes at full speed", hue: Ui.c.yellow, solid: false }
        if (se.state === "recording") return { word: "REC", line: take, hue: Ui.c.red, solid: true }
        if (se.state === "scoring") return { word: "Scoring", line: take, hue: Ui.c.cyan, solid: false }
        if (se.state === "between") return { word: counting ? String(Math.ceil(se.left_s)) : "Next", line: take, hue: Ui.c.yellow, solid: false }
        if (se.state === "deciding") return { word: "Choosing", line: "The best whole Take wins", hue: Ui.c.cyan, solid: false }
        if (se.state === "done") return { word: se.keeper && se.keeper.n ? "Take " + se.keeper.n + " wins" : "Kept", line: renderLine, hue: Ui.c.green, solid: false }
        if (se.state === "failed") return { word: "Stopped", line: se.message || "Something stopped the filming", hue: Ui.c.red, solid: false }
        return { word: "Nothing kept", line: "No Take ran to its end. They're all still in Takes.", hue: Ui.c.orange, solid: false }
    }

    title: Ui.short || !page ? "Film it" : ""  // else the lit tab above says it
    readonly property bool picker: !sessionView && (st.sections || []).length > 1  // its lit chip names the Section
    subtitle: picker ? "" : st.name || ""
    accent: Ui.c.red
    maxWidth: 1400
    scrollBody: false
    dismissOnScrim: true
    footerText: done ? (st.handoff_in !== null && st.handoff_in !== undefined ? "Takes opens in " + st.handoff_in + " s. " : "")
                       + "The other Takes go to the trash once its Short has passed its check, never before."
              : sessionView || !checks.length ? "" : st.message ? st.message : preHead.visible ? "" : headline
    footerTone: sessionView || st.message ? "" : v.can_start ? "good" : "bad"
    footerRole: "body"
    footerInline: true
    readonly property string headline: v.can_start ? "Ready to film" : v.fails + " to fix first"
    actions: [
        UiButton { visible: !panel.sessionView && !!panel.section; text: "Start filming"; icon: "record"; hint: "SW1"; primary: true; tone: "bad"; action: true
                   size: panel.bigButton; enabled: !!panel.v.can_start && !panel.st.checking; onClicked: filming.start() },
        UiButton { visible: !panel.sessionView && !!panel.section; text: panel.st.checking ? "Checking…" : "Check again"; action: true
                   size: panel.bigButton; enabled: !panel.st.checking; onClicked: filming.check() },
        UiButton { visible: panel.active; text: "Stop filming"; icon: "stop"; hint: "SW1"; primary: true; tone: "bad"; action: true
                   size: panel.bigButton; onClicked: filming.stop() },
        UiButton { visible: panel.active && !!panel.se && panel.se.state === "between"; text: "Start the next Take now"
                   size: panel.bigButton; action: true; onClicked: filming.next() },
        UiButton { visible: panel.done; text: "Open Takes"; primary: true
                   size: panel.bigButton; tone: "good"; action: true; onClicked: filming.handoff() },
        UiButton { visible: panel.sessionView && !panel.active; text: "Film again"; action: true; primary: !panel.done; tone: panel.done ? "neutral" : "bad"
                   size: panel.bigButton; onClicked: filming.filmSection(panel.st.section) },
        // D104: the keeper renders once the rig is off; this stops it and keeps GuitarMood open to finish it
        UiButton { visible: panel.done && !!session && !(panel.se.job && panel.se.job.short)
                   size: panel.bigButton
                   text: "Done for today"; hint: "SW10 ×3"; action: true; onClicked: session.done("button") }
    ]

    tools: Repeater {  // the song's Sections (the pipeline opens on a song)
        model: panel.picker ? panel.st.sections.length : 0
        UiChip {
            required property int index
            readonly property var sec: (panel.st.sections || [])[index] || ({ id: "", name: "" })
            width: Math.min(implicitWidth, parent ? parent.width : implicitWidth)
            text: sec.name + (sec.keeper ? " (filmed)" : "")
            clickable: true
            tone: checked ? "bad" : "neutral"
            checked: panel.st.section === sec.id
            onClicked: filming.choose(sec.id)
        }
    }

    FxBurst { id: sparks; parent: panel; anchors.fill: parent; z: 5 }
    function sparkle(item, hue, n) { const p = item.mapToItem(sparks, item.width / 2, item.height / 2); sparks.burst(p.x, p.y, hue, n) }

    component Lamp: Item {  // a check's light: off until its turn, then lit in what it found
        id: lamp
        property string level: "ok"
        property bool on: true
        implicitWidth: Math.max(20, Ui.dp(24)); implicitHeight: implicitWidth
        Rectangle { anchors.fill: parent; radius: width / 2; color: Ui.c.selection; visible: !lamp.on }
        Rectangle {
            anchors.fill: parent; radius: width / 2; color: panel.hue(lamp.level)
            opacity: lamp.on ? 1 : 0
            scale: lamp.on ? 1 : 0.4
            Behavior on opacity { enabled: Fx.on; NumberAnimation { duration: Fx.tap } }
            Behavior on scale { enabled: Fx.on; NumberAnimation { duration: Fx.quick; easing.type: Fx.pop } }
            UiIcon { anchors.centerIn: parent; size: parent.width * 0.62; weight: 3; color: Ui.c.darker_background
                     name: lamp.level === "fail" ? "close" : lamp.level === "warn" ? "warn" : "check" }
        }
    }

    // ---------------------------------------------------------- the pre-flight
    UiStageText {  // the one big thing: can it roll?
        id: preHead
        objectName: "filmHeadline"
        visible: !panel.sessionView && !Ui.short && panel.checks.length > 0
        Layout.fillWidth: true; Layout.preferredWidth: 1
        max: Math.min(Ui.stage, Ui.dp(46)); min: Ui.title
        text: panel.headline
        color: panel.v.can_start ? Ui.c.green : Ui.c.red
    }
    GridLayout {
        id: pre
        visible: !panel.sessionView
        Layout.fillWidth: true
        Layout.fillHeight: true
        // beside on a landscape card, and on any short one (640x400: a third of the height is too little to see a frame)
        readonly property bool side: panel.cams.length > 0 && !Ui.portrait && (!Ui.narrow || Ui.short)
        columns: side ? 2 : 1
        columnSpacing: Ui.gapXl
        rowSpacing: Ui.gapL

        // every camera's frame, framed as the Short shows it: eyeball it before filming
        Item {
            id: thumbs
            visible: panel.cams.length > 0
            readonly property int n: panel.cams.length
            readonly property real gap: Ui.gapM
            readonly property real labelH: Ui.body * 1.6 + 2  // (and the 2 px between a frame and its label)
            // the room: beside the checks, up to 42 % of the card's width and the body's height;
            // above them, the whole width and two fifths of the body
            readonly property real roomW: pre.side ? pre.width * 0.42 : pre.width
            // (from the body's own height, not the grid's: the grid grows to the frames, so it would feed back)
            readonly property real bodyH: panel.scroller.height - (preHead.visible ? preHead.height + Ui.gapM : 0)
            readonly property real roomH: pre.side ? bodyH : Math.min(bodyH - Ui.dp(120), Math.max(Ui.dp(150), bodyH * 0.42))
            function fit(rows) {  // a frame's height with the cameras in that many rows
                var per = Math.ceil(n / rows)
                var byW = (roomW - (per - 1) * gap) / per * 16 / 9
                var byH = (roomH - rows * labelH - (rows - 1) * gap) / rows
                return Math.max(Ui.dp(60), Math.min(byW, byH, Ui.dp(420)))
            }
            readonly property int rows: n > 1 && fit(2) > fit(1) * 1.15 ? 2 : 1
            readonly property real cellH: fit(rows)
            readonly property real cellW: Math.round(cellH * 9 / 16)
            Layout.alignment: Qt.AlignTop | (pre.side ? Qt.AlignLeft : Qt.AlignHCenter)
            Layout.preferredWidth: Math.ceil(n / rows) * (cellW + gap) - gap
            Layout.preferredHeight: rows * (cellH + labelH) + (rows - 1) * gap
            Flow {
                anchors.fill: parent
                spacing: thumbs.gap
                Repeater {
                    model: panel.cams.length
                    Column {
                        id: cam
                        required property int index
                        readonly property var check: panel.cams[index] || ({ level: "ok", angle: "" })
                        readonly property color hue: panel.hue(check.level)
                        spacing: 2
                        FxEnter { order: cam.index; from: "left" }
                        Rectangle {  // a viewfinder: the picture, and the frame's four corners in what the check found
                            width: thumbs.cellW; height: thumbs.cellH
                            radius: Ui.radiusS
                            color: "black"
                            Image { anchors.fill: parent; source: cam.check.thumb || ""; cache: false; retainWhileLoading: true
                                    fillMode: Image.PreserveAspectCrop; visible: !!cam.check.thumb && status !== Image.Error }
                            ColumnLayout {
                                anchors.centerIn: parent
                                width: parent.width - 2 * Ui.gapM
                                visible: !cam.check.thumb
                                UiIcon { Layout.alignment: Qt.AlignHCenter; name: "camera"; size: Ui.headline; color: Ui.c.red }
                                UiText { Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap
                                         text: "No picture"; tone: "bad" }
                            }
                            Repeater {
                                model: 4
                                Item {
                                    required property int index
                                    readonly property bool far: index % 2 === 1
                                    readonly property bool low: index > 1
                                    readonly property real thick: Math.max(2, Ui.dp(3))
                                    width: Math.max(10, thumbs.cellW * 0.16); height: width
                                    x: far ? parent.width - width - Ui.gapXs : Ui.gapXs
                                    y: low ? parent.height - height - Ui.gapXs : Ui.gapXs
                                    Rectangle { width: parent.width; height: parent.thick; y: parent.low ? parent.height - height : 0; color: cam.hue }
                                    Rectangle { height: parent.height; width: parent.thick; x: parent.far ? parent.width - width : 0; color: cam.hue }
                                }
                            }
                        }
                        UiText { width: thumbs.cellW; height: thumbs.labelH - 2; color: Ui.c.foreground; text: cam.check.angle || "" }
                    }
                }
            }
        }

        UiScroll {  // the checks: a short window scrolls them, never cuts them off
            id: checkScroll
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: Ui.dp(80)
            spacing: Ui.gapM
            Repeater {  // what stops it, then what to look at: each with its fix
                model: panel.fixes.length
                RowLayout {
                    id: fixRow
                    required property int index
                    readonly property var check: panel.fixes[index] || ({ level: "ok", label: "", detail: "", fix: "" })
                    Layout.fillWidth: true
                    spacing: Ui.gapM
                    Lamp { Layout.alignment: Qt.AlignTop; level: fixRow.check.level; on: panel.lit > fixRow.index }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2
                        UiText { Layout.fillWidth: true; role: "bodyLarge"; font.bold: true; tone: panel.tone(fixRow.check.level)
                                 wrapMode: Text.WordWrap; text: fixRow.check.label + ": " + fixRow.check.detail }
                        UiText { Layout.fillWidth: true; wrapMode: Text.WordWrap; visible: !!fixRow.check.fix; text: fixRow.check.fix }
                    }
                }
            }
            UiGrid {  // what's fine: a lamp and its name
                visible: panel.fine.length > 0
                Layout.fillWidth: true
                Layout.topMargin: panel.fixes.length ? Ui.gapM : 0
                minCell: 210
                maxColumns: 3
                rowSpacing: Ui.gapS
                Repeater {
                    model: panel.fine.length
                    RowLayout {
                        id: okRow
                        required property int index
                        readonly property var check: panel.fine[index] || ({ label: "" })
                        Layout.fillWidth: true
                        spacing: Ui.gapS
                        Lamp { on: panel.lit > panel.fixes.length + okRow.index }
                        UiText { Layout.fillWidth: true; role: "bodyLarge"; text: okRow.check.label }
                    }
                }
            }
            ColumnLayout {  // nothing checked yet, or nothing to film: what to do next
                visible: panel.checks.length === 0
                Layout.fillWidth: true
                Layout.topMargin: Ui.short ? 0 : Ui.gapXl
                spacing: Ui.gapM
                UiIcon { Layout.alignment: Qt.AlignHCenter; name: "camera"; size: Ui.display; color: Ui.c.red }
                UiText { Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; role: "title"
                         text: panel.st.message || "Checking the cameras, the rig, the disk and the tuning…" }
            }
        }
    }

    // ---------------------------------------------------------- the session
    UiScroll {
        id: takesRun
        objectName: "filmSession"
        visible: panel.sessionView
        Layout.fillWidth: true
        Layout.fillHeight: true
        spacing: Ui.gapM
        readonly property real room: height - spacing - bottomPadding - Ui.gapXs
        readonly property real signH: Math.max(Ui.dp(84), Math.min(Ui.dp(520), room * 0.55))
        readonly property real cardH: Math.max(Ui.dp(Ui.short ? 84 : 120), Math.min(Ui.dp(400), room - signH))

        Rectangle {  // the sign: what's happening, from across the room
            id: board
            objectName: "filmSign"
            Layout.fillWidth: true
            implicitHeight: takesRun.signH
            radius: Ui.radiusL
            color: rec ? panel.sign.hue : Qt.tint(Ui.c.darker_background, Qt.alpha(panel.sign.hue, 0.18))
            readonly property bool rec: panel.sign.solid
            readonly property color ink: rec ? Ui.c.darker_background : panel.sign.hue
            RowLayout {
                anchors { fill: parent; leftMargin: Ui.gapXl; rightMargin: Ui.gapXl; topMargin: Ui.gapS; bottomMargin: Ui.gapM }
                spacing: Ui.gapXl
                Rectangle {  // the camera's red light, the other way round
                    visible: board.rec
                    implicitWidth: board.height * 0.42; implicitHeight: implicitWidth; radius: width / 2
                    color: board.ink
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    spacing: 0
                    UiStageText {
                        id: signWord
                        objectName: "filmWord"
                        Layout.fillWidth: true; Layout.preferredWidth: 1
                        Layout.fillHeight: true; Layout.preferredHeight: 1
                        fitHeight: true
                        max: panel.counting || board.rec ? 320 : Ui.hero
                        min: Ui.title
                        horizontalAlignment: board.rec ? Text.AlignLeft : Text.AlignHCenter
                        text: panel.sign.word
                        color: board.ink
                        // each number of the countdown, and each new word, lands. Never while a Take records
                        onTextChanged: if (Fx.on && panel.visible && !board.rec) land.restart()
                        NumberAnimation { id: land; target: signWord; property: "scale"; from: panel.counting ? 1.35 : 0.85; to: 1
                                          duration: Fx.swap; easing.type: Fx.out }
                    }
                    UiText {
                        objectName: "filmLine"
                        Layout.fillWidth: true
                        horizontalAlignment: board.rec ? Text.AlignLeft : Text.AlignHCenter
                        role: "title"
                        font.pixelSize: board.rec && !Ui.short ? Ui.headline : Ui.title
                        wrapMode: Text.WordWrap; maximumLineCount: 2
                        color: board.rec ? board.ink : Ui.c.bright_foreground
                        text: panel.sign.line
                    }
                }
            }
        }

        UiGrid {  // the Takes: a slot each, filled as its score lands
            Layout.fillWidth: true
            minCell: Ui.narrow ? 150 : 200
            maxColumns: panel.se ? panel.se.of : 3
            Repeater {
                model: panel.se ? panel.se.of : 0
                FxPanel {
                    id: takeCard
                    objectName: "filmTake"
                    required property int index
                    readonly property var t: panel.takeList[index] || null
                    readonly property bool keeper: !!t && !!panel.se && !!panel.se.keeper && panel.se.keeper.n === t.n
                    readonly property bool now: !!t && t.state === "recording"
                    readonly property bool scored: !!t && t.score !== null && t.score !== undefined
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    implicitHeight: Math.max(takesRun.cardH, takeCol.implicitHeight + 2 * Ui.gapM)
                    radius: Ui.radiusL
                    border.width: selected ? 2 * Ui.line : 0
                    hue: keeper ? Ui.c.green : Ui.c.red
                    selected: keeper || now
                    onScoredChanged: if (scored && Fx.on && panel.visible) { arrive.restart(); if (t.clean) panel.sparkle(takeCard, Ui.c.green, 14) }
                    onKeeperChanged: if (keeper && Fx.on && panel.visible) { won.restart(); panel.sparkle(takeCard, Ui.c.green, 40) }
                    // (a Scale of its own: FxPanel's `scale` is its press)
                    transform: Scale { id: grow; origin.x: takeCard.width / 2; origin.y: takeCard.height / 2; property real k: 1; xScale: k; yScale: k }
                    NumberAnimation { id: arrive; target: grow; property: "k"; from: 0.9; to: 1; duration: Fx.swap; easing.type: Fx.pop }
                    SequentialAnimation {
                        id: won
                        NumberAnimation { target: grow; property: "k"; to: 1.05; duration: Fx.quick; easing.type: Fx.out }
                        NumberAnimation { target: grow; property: "k"; to: 1; duration: Fx.swap; easing.type: Fx.out }
                    }
                    FxCount { id: points; value: takeCard.scored ? takeCard.t.score : 0 }
                    ColumnLayout {
                        id: takeCol
                        anchors { fill: parent; margins: Ui.gapM }
                        spacing: Ui.gapXs
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: Ui.gapS
                            UiText { Layout.fillWidth: true; role: "bodyLarge"; font.bold: true; text: "Take " + (takeCard.index + 1)
                                     color: takeCard.keeper ? Ui.c.green : takeCard.t ? Ui.c.bright_foreground : Ui.c.foreground }
                            UiIcon { visible: takeCard.keeper; name: "trophy"; size: Ui.headline; color: Ui.c.green }
                        }
                        UiStageText {
                            objectName: "filmScore"
                            readonly property var t: takeCard.t
                            Layout.fillWidth: true; Layout.preferredWidth: 1
                            Layout.fillHeight: true; Layout.preferredHeight: 1; Layout.minimumHeight: Ui.headline
                            visible: !!t && text !== ""
                            fitHeight: true
                            max: takeCard.scored ? 150 : Ui.stage; min: Ui.bodyLarge
                            text: !t ? "" : takeCard.scored ? Math.round(points.shown) : t.state === "done" ? "…" : t.state === "stopped" ? "Stopped"
                                  : t.state === "failed" ? "Failed" : ""
                            color: t && t.clean ? Ui.c.green : Ui.c.bright_foreground
                        }
                        Item { visible: !takeCard.t || takeCard.now; Layout.fillHeight: true }
                        UiText {  // why it scored so, in one line
                            readonly property var t: takeCard.t
                            Layout.fillWidth: true
                            visible: text !== ""
                            wrapMode: Text.WordWrap; maximumLineCount: 2
                            text: !t ? "" : t.dropped && t.dropped.length ? "Lost the " + t.dropped.join(" and ") + " camera"
                                  : t.state === "done" && takeCard.scored ? (t.clean ? "Clean" : "Not clean") : ""
                            color: t && t.dropped && t.dropped.length ? Ui.c.orange : t && t.clean ? Ui.c.green : Ui.c.foreground
                        }
                    }
                }
            }
        }
    }
}
