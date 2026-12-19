import QtQuick
import QtQuick.Layouts

// FILM IT (filming.py, experiments D76): the pre-flight (each check with its fix, every camera's
// fresh frame), START once nothing fails, then 3 Takes back to back with their scores as they come
// in, and the keeper chosen by itself. The pedal drives it too: armed, SW4 starts it; filming, SW1
// stops it, SW4 stops a Take (or starts the next now), SW5 discards one (it goes again).
//
// A UiModal (D94): START / STOP / OPEN IN TAKES in the footer with the verdict line, always on screen.
// The pre-flight puts the cameras' 9:16 frames beside the checks on a landscape card (as big as the
// height allows, in one or two rows), above them on a narrow or portrait one; a narrow check list
// puts each check's name over its words. The session's Take cards reflow into as many columns as fit.
UiModal {
    id: panel
    objectName: "filmPanel"
    readonly property var st: filming ? filming.state : ({})  // null while the app shuts down
    readonly property var checks: st.checks || []
    readonly property var cams: checks.filter(function (x) { return x.id.indexOf("camera:") === 0 })
    readonly property var v: st.verdict || ({})
    readonly property var se: st.session || null
    readonly property bool sessionView: st.view === "session" && !!se
    readonly property bool active: !!se && ["starting", "recording", "scoring", "between", "deciding"].indexOf(se.state) >= 0
    readonly property var takeList: se && se.takes ? se.takes.filter(function (t) { return t.state !== "discarded" }) : []

    function tone(level) { return level === "fail" ? "bad" : level === "warn" ? "warn" : "good" }
    function hue(level) { return Ui.tone(tone(level)) }
    function mark(level) { return level === "fail" ? "✕" : level === "warn" ? "!" : "✓" }
    function secs(x) { return x >= 60 ? Math.floor(x / 60) + ":" + String(Math.round(x % 60)).padStart(2, "0") : Math.round(x) + " s" }
    function takeLine(t) {
        if (!t) return ""
        var bits = t.score !== null && t.score !== undefined ? "score " + Math.round(t.score) : "unscored"
        return "take " + t.n + " (" + bits + (t.clean ? ", clean" : "") + ")"
    }
    readonly property string headline: {
        if (!se) return ""
        var n = se.n, of = se.of
        if (se.state === "starting") return "GETTING READY · " + of + " TAKES AT 100 %"
        if (se.state === "recording") return "TAKE " + n + " OF " + of + " · RECORDING"
        if (se.state === "scoring") return "TAKE " + n + " OF " + of + " · SCORING"
        if (se.state === "between") return "TAKE " + n + " OF " + of + (se.left_s !== null && se.left_s !== undefined ? " IN " + Math.ceil(se.left_s) + " S" : "")
        if (se.state === "deciding") return "CHOOSING THE BEST TAKE"
        if (se.state === "done") return "KEPT " + takeLine(se.keeper).toUpperCase()
        if (se.state === "failed") return "FILM IT STOPPED"
        return "STOPPED · NOTHING KEPT"
    }
    readonly property string renderLine: {
        var j = se && se.job
        if (!j) return ""
        if (j.short) return "rendered"
        if (j.state === "failed") return "render failed: " + (j.error || j.note || "see TAKES")
        if (j.state === "running") return "rendering " + Math.round((j.progress || 0) * 100) + " %"
        if (j.state === "paused") return "render paused while the rig plays"
        return "render queued · it runs when you're done for today"
    }

    title: "● FILM IT"
    subtitle: st.name || ""
    accent: Ui.c.red
    maxWidth: 1400
    scrollBody: false
    dismissOnScrim: true
    // the footer: what to do now
    footerText: sessionView ? "" : st.message ? st.message
              : st.checking && checks.length === 0 ? "Checking…"
              : (v.line || "") + (v.can_start ? " · START, or SW4 on the pedal (bank 9)" : "")
    footerTone: v.worst === "fail" ? "bad" : v.worst === "warn" ? "warn" : "good"
    footerRole: "body"
    footerInline: true
    actions: [
        UiButton { visible: !panel.sessionView; text: "● START"; hint: "SW4"; primary: true; tone: "bad"; action: true
                   enabled: !!panel.v.can_start && !panel.st.checking; onClicked: filming.start() },
        UiButton { visible: !panel.sessionView; text: panel.st.checking ? "CHECKING…" : "CHECK AGAIN"; action: true
                   enabled: !panel.st.checking; onClicked: filming.check() },
        UiButton { visible: panel.active; text: "■ STOP"; hint: "SW1"; primary: true; tone: "bad"; action: true; onClicked: filming.stop() },
        UiButton { visible: panel.active && !!panel.se && panel.se.state === "between"; text: "NEXT TAKE NOW"; hint: "SW4"; tone: "cyan"
                   action: true; onClicked: filming.next() },
        UiButton { visible: panel.sessionView && !!panel.se && panel.se.state === "done"; text: "OPEN IN TAKES ▸"; primary: true
                   tone: "good"; action: true; onClicked: filming.handoff() },
        UiButton { visible: panel.sessionView && !panel.active; text: "FILM AGAIN"; action: true; onClicked: filming.filmSection(panel.st.section) },
        // D104: the keeper renders once the rig is off; this stops it and keeps GuitarMood open to finish it
        UiButton { visible: panel.sessionView && !panel.active && !!panel.se && panel.se.state === "done" && !!session
                            && !(panel.se.job && panel.se.job.short)
                   text: "DONE FOR TODAY"; hint: "SW10 ×3"; tone: "green"; action: true; onClicked: session.done("button") }
    ]

    tools: Repeater {  // the song's Sections (the pipeline opens on a song)
        model: !panel.sessionView && (panel.st.sections || []).length > 1 ? panel.st.sections : []
        UiChip {
            required property var modelData
            width: Math.min(implicitWidth, parent ? parent.width : implicitWidth)
            text: modelData.name.toUpperCase() + " · " + panel.secs(modelData.seconds) + (modelData.keeper ? " · ★" : "")
            tone: "bad"; clickable: true
            checked: panel.st.section === modelData.id
            onClicked: filming.choose(modelData.id)
        }
    }

    // ---------------------------------------------------------- the pre-flight
    GridLayout {
        id: pre
        visible: !panel.sessionView
        Layout.fillWidth: true
        Layout.fillHeight: true
        // beside on a landscape card, and on any short one (640x400: a third of the height is too little to see a frame)
        readonly property bool side: panel.cams.length > 0 && !Ui.portrait && (!Ui.narrow || Ui.short)
        columns: side ? 2 : 1
        columnSpacing: Ui.gapL
        rowSpacing: Ui.gapM

        // every camera's frame, framed as the Short shows it: eyeball it before filming
        Item {
            id: thumbs
            visible: panel.cams.length > 0
            readonly property int n: panel.cams.length
            readonly property real gap: Ui.gapS
            readonly property real labelH: Ui.caption * 1.6 + 2  // (and the 2 px between a frame and its label)
            // the room: beside the checks, up to 42 % of the card's width and the body's height;
            // above them, the whole width and a third of the body
            readonly property real roomW: pre.side ? pre.width * 0.42 : pre.width
            // (from the body's own height, not the grid's: the grid grows to the frames, so it would feed back)
            readonly property real bodyH: Math.min(pre.height, panel.scroller.height)
            readonly property real roomH: pre.side ? bodyH : Math.min(bodyH - Ui.dp(120), Math.max(Ui.dp(150), bodyH * 0.36))
            function fit(rows) {  // a frame's height with the cameras in that many rows
                var per = Math.ceil(n / rows)
                var byW = (roomW - (per - 1) * gap) / per * 16 / 9
                var byH = (roomH - rows * labelH - (rows - 1) * gap) / rows
                return Math.max(Ui.dp(60), Math.min(byW, byH, Ui.dp(360)))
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
                    model: panel.cams
                    Column {
                        required property var modelData
                        spacing: 2
                        Rectangle {
                            width: thumbs.cellW; height: thumbs.cellH
                            radius: Ui.radiusS
                            color: "black"
                            border.width: 2 * Ui.line
                            border.color: panel.hue(modelData.level)
                            Image { anchors.fill: parent; anchors.margins: 2 * Ui.line; source: modelData.thumb || ""; cache: false
                                    fillMode: Image.PreserveAspectCrop; visible: status === Image.Ready }
                            UiText { anchors.centerIn: parent; width: parent.width - Ui.gapM; visible: !modelData.thumb
                                     horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; role: "caption"; font.bold: true
                                     text: "NO PICTURE"; tone: "bad" }
                        }
                        UiText { width: thumbs.cellW; height: thumbs.labelH - 2; role: "caption"; font.bold: true
                                 text: modelData.angle.toUpperCase(); tone: panel.tone(modelData.level) }
                    }
                }
            }
        }

        UiScroll {  // the checks: a short window scrolls them, never cuts them off
            id: checkScroll
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: Ui.dp(80)
            spacing: Ui.gapS
            readonly property bool stackLabel: width < Ui.dp(520)
            Repeater {
                model: panel.checks
                Rectangle {
                    required property var modelData
                    Layout.fillWidth: true
                    implicitHeight: checkRow.implicitHeight + 2 * Ui.gapS
                    radius: Ui.radiusS
                    color: modelData.level === "ok" ? "transparent" : Qt.alpha(panel.hue(modelData.level), 0.10)
                    border.width: Ui.line
                    border.color: modelData.level === "ok" ? Ui.c.selection : panel.hue(modelData.level)
                    RowLayout {
                        id: checkRow
                        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: Ui.gapS; rightMargin: Ui.gapS }
                        spacing: Ui.gapS
                        Rectangle {
                            Layout.alignment: Qt.AlignTop
                            implicitWidth: Math.max(20, Ui.dp(22)); implicitHeight: implicitWidth; radius: implicitWidth / 2
                            color: panel.hue(modelData.level)
                            Text { anchors.centerIn: parent; text: panel.mark(modelData.level); color: Ui.c.darker_background
                                   font { family: Ui.font; pixelSize: Ui.label; bold: true } }
                        }
                        GridLayout {
                            Layout.fillWidth: true
                            columns: checkScroll.stackLabel ? 1 : 2
                            columnSpacing: Ui.gapS
                            rowSpacing: 2
                            UiText { Layout.alignment: Qt.AlignTop; Layout.preferredWidth: checkScroll.stackLabel ? -1 : Ui.dp(170)
                                     Layout.fillWidth: checkScroll.stackLabel
                                     role: "label"; color: Ui.c.bright_foreground; text: modelData.label.toUpperCase() }
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 2
                                UiText { Layout.fillWidth: true; wrapMode: Text.WordWrap; text: modelData.detail }
                                UiText { Layout.fillWidth: true; wrapMode: Text.WordWrap; visible: modelData.level !== "ok" && !!modelData.fix
                                         role: "caption"; text: "→ " + modelData.fix; tone: panel.tone(modelData.level) }
                            }
                        }
                    }
                }
            }
            UiText { visible: panel.checks.length === 0; Layout.fillWidth: true; wrapMode: Text.WordWrap; role: "bodyLarge"
                     text: panel.st.message || "Checking the cameras, the rig, the disk, the tuning…"; color: Ui.c.dark_foreground }
        }
    }

    // ---------------------------------------------------------- the session
    UiScroll {
        id: session
        visible: panel.sessionView
        Layout.fillWidth: true
        Layout.fillHeight: true
        spacing: Ui.gapM
        // a Take card's height: half the room, so a big window shows big scores, a short one still all three
        readonly property real cardH: Math.max(Ui.dp(Ui.short ? 110 : 160), Math.min(Ui.dp(400), height * 0.5))

        UiText { Layout.fillWidth: true; role: "headline"; wrapMode: Text.WordWrap; text: panel.headline
                 font.letterSpacing: Ui.tracking
                 color: panel.se && panel.se.state === "done" ? Ui.c.green : panel.se && (panel.se.state === "recording") ? Ui.c.red : Ui.c.bright_foreground }
        UiText { Layout.fillWidth: true; role: "bodyLarge"; wrapMode: Text.WordWrap; visible: text !== ""
                 text: panel.se && panel.se.state === "done" ? panel.renderLine + (panel.st.handoff_in !== null && panel.st.handoff_in !== undefined ? " · opening TAKES in " + panel.st.handoff_in + " s" : "")
                       : panel.se ? panel.se.message || "" : "" }

        UiGrid {  // the Takes as they come in
            Layout.fillWidth: true
            minCell: 200
            maxColumns: panel.se ? panel.se.of : 3
            Repeater {
                model: panel.se ? panel.se.of : 0
                Rectangle {
                    id: takeCard
                    required property int index
                    readonly property var t: index < panel.takeList.length ? panel.takeList[index] : null
                    readonly property bool keeper: !!t && !!panel.se.keeper && panel.se.keeper.n === t.n
                    readonly property bool now: !!t && t.state === "recording"
                    readonly property bool scored: !!t && t.score !== null && t.score !== undefined
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    implicitHeight: Math.max(session.cardH, takeCol.implicitHeight + 2 * Ui.gapM)
                    radius: Ui.radiusL
                    color: keeper ? Qt.alpha(Ui.c.green, 0.14) : now ? Qt.alpha(Ui.c.red, 0.12) : Ui.c.darker_background
                    border.width: keeper || now ? 2 * Ui.line : Ui.line
                    border.color: keeper ? Ui.c.green : now ? Ui.c.red : Ui.c.selection
                    ColumnLayout {
                        id: takeCol
                        anchors { left: parent.left; right: parent.right; top: parent.top; margins: Ui.gapM }
                        spacing: Ui.gapXs
                        UiText { Layout.fillWidth: true; role: "label"; text: (takeCard.keeper ? "★ " : "") + "TAKE " + (takeCard.index + 1)
                                 color: takeCard.keeper ? Ui.c.green : Ui.c.dark_foreground }
                        UiText {
                            Layout.fillWidth: true
                            role: takeCard.scored ? "display" : "title"
                            // the score grows with its card (under the audit's 160 px ceiling)
                            font.pixelSize: takeCard.scored ? Math.max(Ui.display, Math.min(150, session.cardH * 0.4)) : Ui.title
                            text: !takeCard.t ? "—" : takeCard.t.state === "recording" ? "● REC" : takeCard.scored ? Math.round(takeCard.t.score)
                                  : takeCard.t.state === "done" ? "…" : takeCard.t.state === "stopped" ? "STOPPED" : takeCard.t.state === "failed" ? "FAILED" : "—"
                            color: !takeCard.t ? Ui.c.muted : takeCard.t.state === "recording" ? Ui.c.red : takeCard.t.clean ? Ui.c.green : Ui.c.bright_foreground
                        }
                        UiText {
                            readonly property var t: takeCard.t
                            Layout.fillWidth: true
                            wrapMode: Text.WordWrap
                            text: !t ? "waiting" : t.state === "recording" ? "playing to the end of the Section"
                                  : t.state === "stopped" ? "stopped before the end: never the keeper"
                                  : t.state === "done" ? (t.clean ? "clean" : t.score !== null && t.score !== undefined ? "not clean" : "scoring…")
                                    + (t.within_25ms !== null && t.within_25ms !== undefined ? " · " + Math.round(t.within_25ms * 100) + " % within 25 ms" : "")
                                    + (t.dropped && t.dropped.length ? " · " + t.dropped.join(", ") + " dropped" : "")
                                  : t.state
                            color: t && t.clean ? Ui.c.green : Ui.c.dark_foreground
                        }
                    }
                }
            }
        }

        UiText {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            role: "caption"
            text: panel.active ? "Pedal: SW1 stops (the best whole Take so far is kept) · SW4 stops this Take, or starts the next now · SW5 discards a Take (it goes again)"
                  : panel.se && panel.se.state === "done" ? "The best whole Take is kept and its Short renders while the rig is closed. The other Takes are deleted once it has rendered, never before."
                  : "Nothing was deleted: every Take is in TAKES."
        }
    }
}
