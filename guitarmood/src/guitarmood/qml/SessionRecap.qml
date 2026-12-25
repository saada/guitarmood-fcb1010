import QtQuick
import QtQuick.Layouts

// DONE FOR TODAY and the session recap (session_bridge.py, experiments D104). The rig stops, GuitarMood
// stays open: the queue (Backings, renders and their QC) finishes with its progress here, then the recap:
// minutes played, Sections practiced, clean passes, speed gains, takes kept, the camera gap, each Short
// ready to upload with its own UPLOAD (PRIVATE), the load guard and tomorrow's plan. PLAY AGAIN (or any
// switch on the pedal) brings the rig back; closing the window is safe from here.
//
// Root API (README-UI.md, "SessionRecap"): mount it full-window, `SessionRecap { anchors.fill: parent }`.
//   visible            follows session.state.phase (anything but "idle"); don't bind it
//   phase              "idle" | "arming" | "stopping" | "finishing" | "recap" | "starting" (read only)
//   done()             DONE FOR TODAY from a button in the shell (the same as session.done("button"))
//   openShort(dir)     signal: a Short's OPEN pressed; the default opens TAKES' SHORT preview on it
//   closeApp()         signal: CLOSE GUITARMOOD pressed; the default closes the window (the rig is off)
UiModal {
    id: rc
    objectName: "sessionRecap"
    readonly property var st: session ? session.state : ({})
    readonly property string phase: st.phase || "idle"
    readonly property var r: st.recap || null
    readonly property var jobs: st.jobs || []
    readonly property var tk: takes ? takes.state : ({})
    signal openShort(string dir)
    signal closeApp()
    function done() { if (session) session.done("button") }
    onOpenShort: dir => takes.openShort(dir)
    onCloseApp: if (Window.window) Window.window.close()

    visible: phase !== "idle"
    z: 50
    title: phase === "arming" ? "DONE FOR TODAY?" : "DONE FOR TODAY"
    subtitle: phase === "arming" ? "" : phase === "stopping" ? "Closing the rig…"
            : phase === "starting" ? (st.message || "The rig is starting")
            : phase === "finishing" ? "Rig off · finishing " + (st.active || 0) + " job" + ((st.active || 0) === 1 ? "" : "s") + " in the background"
            : (r ? r.head : "Rig off")
    accent: phase === "arming" ? Ui.c.yellow : Ui.c.green
    maxWidth: phase === "arming" ? 620 : (Ui.level >= 3 ? 1100 : 900)
    fitContent: true
    closable: phase === "arming"
    closeText: "Keep playing"
    onClose: if (session) session.cancel()
    footerInline: true
    footerText: phase === "arming" ? "Any switch keeps playing."
              : phase === "finishing" || phase === "recap" ? "Any switch on the pedal, or PLAY AGAIN, brings the rig back (the queue pauses while you play). Closing the window is safe."
              : ""

    actions: [
        UiButton { visible: rc.phase === "arming"; text: "STOP NOW"; primary: true; tone: "green"; action: true
                   onClicked: session.stopNow() },
        UiButton { visible: rc.phase === "finishing" || rc.phase === "recap"; text: "▶ PLAY AGAIN"; hint: "any switch"
                   primary: true; tone: "green"; action: true; onClicked: session.playAgain() },
        UiButton { visible: rc.phase === "finishing" || rc.phase === "recap"; text: "CLOSE GUITARMOOD"; action: true
                   onClicked: rc.closeApp() }
    ]

    Shortcut { sequence: "Escape"; enabled: rc.phase === "arming"; onActivated: session.cancel() }

    // ------------------------------------------------ the countdown (the pedal's gesture)
    UiStageText {
        visible: rc.phase === "arming"
        Layout.fillWidth: true; Layout.preferredWidth: 1
        max: Ui.hero; min: Ui.headline
        horizontalAlignment: Text.AlignHCenter
        color: Ui.c.yellow
        text: "in " + (rc.st.countdown || 0)
    }
    UiText {
        visible: rc.phase === "arming"
        Layout.fillWidth: true; wrapMode: Text.WordWrap; horizontalAlignment: Text.AlignHCenter; role: "bodyLarge"
        text: "The tuner tapped three times: the rig stops, GuitarMood stays to finish your Shorts and Backings, then shows the day."
    }
    UiText {
        visible: rc.phase === "stopping" || rc.phase === "starting"
        Layout.fillWidth: true; wrapMode: Text.WordWrap; role: "bodyLarge"
        text: rc.phase === "stopping" ? "Saving and closing the rig. Renders and Backings start as soon as it's off."
              : (rc.st.message || "The rig is starting.")
    }

    // ------------------------------------------------ the queue
    ColumnLayout {
        visible: (rc.phase === "finishing" || rc.phase === "recap") && rc.jobs.length > 0
        Layout.fillWidth: true
        spacing: Ui.gapS
        UiText { Layout.fillWidth: true; role: "label"; color: Ui.c.muted
                 text: rc.st.active ? "IN THE BACKGROUND · " + Math.round(100 * (rc.st.progress || 0)) + " %" : "FINISHED"
                       + (rc.st.finished_s !== null && rc.st.finished_s !== undefined ? " · in " + Math.round(rc.st.finished_s) + " s" : "") }
        Rectangle {  // all of it
            Layout.fillWidth: true; implicitHeight: Ui.dp(10); radius: height / 2; color: Ui.c.selection
            Rectangle { width: parent.width * Math.max(0, Math.min(1, rc.st.progress || 0)); height: parent.height; radius: parent.radius
                        color: rc.st.active ? Ui.c.cyan : Ui.c.green }
        }
        Repeater {
            model: rc.jobs
            RowLayout {
                required property var modelData
                Layout.fillWidth: true
                spacing: Ui.gapM
                UiText { Layout.fillWidth: true; Layout.preferredWidth: 5; text: modelData.name }
                Rectangle {
                    Layout.preferredWidth: 3; Layout.fillWidth: true; implicitHeight: Ui.dp(6); radius: height / 2; color: Ui.c.selection
                    Rectangle { width: parent.width * (modelData.progress || 0); height: parent.height; radius: parent.radius
                                color: modelData.state === "failed" ? Ui.c.red : modelData.state === "done" ? Ui.c.green : Ui.c.cyan }
                }
                UiText { Layout.fillWidth: true; Layout.preferredWidth: 3; role: "caption"
                         tone: modelData.state === "failed" ? "bad" : modelData.state === "done" ? "good" : ""
                         text: modelData.state === "done" ? "done" : modelData.state === "failed" ? "failed: " + modelData.error
                               : modelData.state === "waiting" ? "next" : Math.round(100 * modelData.progress) + " %" + (modelData.note ? " · " + modelData.note : "") }
            }
        }
    }

    // ------------------------------------------------ the day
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

    UiGrid {
        visible: !!rc.r && (rc.phase === "finishing" || rc.phase === "recap")
        Layout.fillWidth: true
        minCell: 170
        maxColumns: 4
        Tile { label: "PLAYED"; value: rc.r ? Math.round(rc.r.minutes) + " min" : ""
               sub: rc.r ? rc.r.passes + " scored pass" + (rc.r.passes === 1 ? "" : "es") + (rc.r.streak ? " · " + rc.r.streak + "-day streak" : "") : "" }
        Tile { label: "CLEAN PASSES"; value: rc.r ? String(rc.r.clean) : ""; hue: rc.r && rc.r.clean ? Ui.c.green : Ui.c.bright_foreground
               sub: rc.r ? rc.r.sections.length + " Section" + (rc.r.sections.length === 1 ? "" : "s") + " practiced" : "" }
        Tile { label: "SPEED GAINS"; value: rc.r ? String(rc.r.gains.length) : ""; hue: rc.r && rc.r.gains.length ? Ui.c.green : Ui.c.bright_foreground
               sub: rc.r && rc.r.gains.length ? rc.r.gains[0].to + " clean on " + rc.r.gains[0].name : "no faster clean pass today" }
        Tile { label: "TAKES KEPT"; value: rc.r ? String(rc.r.kept) : ""
               sub: rc.r ? rc.r.takes + " take" + (rc.r.takes === 1 ? "" : "s") + " scored (mock and filmed)" : "" }
    }
    Repeater {  // a jump in practice minutes: gently (plan.py guard_lines)
        model: rc.r && (rc.phase === "finishing" || rc.phase === "recap") ? rc.r.guards : []
        UiText { required property var modelData; Layout.fillWidth: true; wrapMode: Text.WordWrap; tone: modelData.tone
                 font.bold: true; text: "⚠ " + modelData.text }
    }

    Heading { text: "SECTIONS PRACTICED"; visible: !!rc.r && rc.r.sections.length > 0 && rc.phase !== "arming" }
    Repeater {
        model: rc.r && rc.phase !== "arming" ? rc.r.sections : []
        RowLayout {
            required property var modelData
            Layout.fillWidth: true
            spacing: Ui.gapM
            UiText { Layout.fillWidth: true; Layout.preferredWidth: 5; font.bold: true; text: modelData.name }
            UiText { Layout.fillWidth: true; Layout.preferredWidth: 4
                     text: modelData.passes + " pass" + (modelData.passes === 1 ? "" : "es") + " · " + modelData.clean + " clean · " + Math.round(modelData.minutes) + " min" }
            UiText { Layout.fillWidth: true; Layout.preferredWidth: 3; color: modelData.best_clean ? Ui.c.green : Ui.c.dark_foreground
                     text: modelData.best_clean ? "clean at " + modelData.best_clean : "top score " + Math.round(modelData.top) }
        }
    }
    Repeater {
        model: rc.r && rc.phase !== "arming" ? rc.r.gains : []
        UiText { required property var modelData; Layout.fillWidth: true; wrapMode: Text.WordWrap; color: Ui.c.green; font.bold: true
                 text: "▲ " + modelData.text }
    }
    Repeater {  // the camera gap of today's takes (D104)
        model: rc.r && rc.phase !== "arming" ? rc.r.gap : []
        UiText { required property var modelData; Layout.fillWidth: true; wrapMode: Text.WordWrap
                 tone: modelData.gap >= 5 ? "warn" : "good"; text: "● " + modelData.text }
    }

    // ------------------------------------------------ the Shorts ready to go up
    Heading { text: "SHORTS READY TO UPLOAD"; visible: !!rc.r && rc.r.ready.length > 0 && rc.phase === "recap" }
    UiText {
        visible: rc.phase === "recap" && !!rc.tk.message && rc.r && rc.r.ready.length > 0
        Layout.fillWidth: true; wrapMode: Text.WordWrap; role: "body"; tone: rc.tk.upload_confirm ? "warn" : ""
        text: rc.tk.message || ""
    }
    Repeater {
        model: rc.r && rc.phase === "recap" ? rc.r.ready : []
        Rectangle {
            id: shortRow
            required property var modelData
            readonly property bool asking: rc.tk.upload_confirm === modelData.dir
            readonly property string busy: (rc.tk.busy || {})[modelData.dir] || ""
            Layout.fillWidth: true
            implicitHeight: shortBody.implicitHeight + 2 * Ui.gapS
            radius: Ui.radiusM
            color: Ui.c.lighter_background
            property var audit: ["action-hidden"]  // a row's own buttons, reached by scrolling to it
            UiRow {
                id: shortBody
                anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: Ui.gapM }
                stackBelow: Ui.dp(560)
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 0
                    UiText { Layout.fillWidth: true; font.bold: true
                             text: shortRow.modelData.name + " · take " + shortRow.modelData.take + (shortRow.modelData.today ? " · today" : "") }
                    UiText { Layout.fillWidth: true; role: "caption"
                             tone: shortRow.modelData.qc === "ok" ? "good" : shortRow.modelData.qc === "fail" ? "bad" : "warn"
                             text: shortRow.busy ? shortRow.busy : shortRow.modelData.line }
                }
                UiButton { text: "OPEN"; property var audit: ["action-hidden"]; onClicked: rc.openShort(shortRow.modelData.dir) }
                UiButton { text: shortRow.asking ? "UPLOAD ANYWAY" : "UPLOAD (PRIVATE)"; primary: true; tone: shortRow.asking ? "warn" : "red"
                           enabled: !shortRow.busy; property var audit: ["action-hidden"]
                           onClicked: takes.upload(shortRow.modelData.dir, shortRow.asking) }
            }
        }
    }
    UiText {
        visible: rc.phase === "recap" && !!rc.r && rc.r.ready.length === 0
        Layout.fillWidth: true; wrapMode: Text.WordWrap; role: "caption"
        text: "No Short waiting to go up. FILM (bank 8) makes one; its render runs the next time you're done for today."
    }

    // ------------------------------------------------ tomorrow
    Heading { text: "TOMORROW'S PLAN"; visible: !!rc.r && !!rc.r.tomorrow && rc.r.tomorrow.steps.length > 0 && rc.phase !== "arming" }
    UiText {
        visible: !!rc.r && !!rc.r.tomorrow && rc.r.tomorrow.steps.length > 0 && rc.phase !== "arming"
        Layout.fillWidth: true; wrapMode: Text.WordWrap
        text: rc.r && rc.r.tomorrow ? "About " + Math.round(rc.r.tomorrow.minutes) + " minutes on " + (rc.r.tomorrow.main || "your Section") + ": "
                                      + rc.r.tomorrow.steps.map(s => s.title + (s.optional ? " (optional)" : "")).join(" → ") : ""
    }
}
