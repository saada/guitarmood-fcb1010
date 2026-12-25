import QtQuick
import QtQuick.Layouts
import "words.js" as Words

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
    title: phase === "arming" ? "Done for today?" : phase === "starting" ? "Starting the rig" : "Done for today"
    subtitle: phase === "stopping" ? "Closing the rig" : phase === "finishing" ? "Finishing " + Words.count(st.active || 0, "job") + " in the background" : ""
    accent: phase === "arming" ? Ui.c.yellow : Ui.c.green
    maxWidth: phase === "arming" ? 620 : (Ui.level >= 3 ? 1100 : 900)
    fitContent: true
    closable: phase === "arming"
    closeText: "Keep playing"
    onClose: if (session) session.cancel()
    footerInline: true
    footerText: phase === "arming" ? "Any switch keeps playing."
              : phase === "finishing" || phase === "recap" ? "Any switch on the pedal brings the rig back."
              : ""

    actions: [
        UiButton { visible: rc.phase === "arming"; text: "Stop now"; primary: true; tone: "green"; action: true
                   onClicked: session.stopNow() },
        UiButton { visible: rc.phase === "finishing" || rc.phase === "recap"; text: "Play again"; icon: "play"
                   primary: true; tone: "green"; action: true; onClicked: session.playAgain() },
        UiButton { visible: rc.phase === "finishing" || rc.phase === "recap"; text: "Close GuitarMood"; action: true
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
        text: rc.st.countdown || 0
    }
    UiText {
        visible: rc.phase === "arming"
        Layout.fillWidth: true; wrapMode: Text.WordWrap; horizontalAlignment: Text.AlignHCenter; role: "bodyLarge"
        text: "The rig stops, then your Shorts and Backings finish."
    }
    UiText {
        visible: rc.phase === "stopping" || rc.phase === "starting"
        Layout.fillWidth: true; wrapMode: Text.WordWrap; role: "bodyLarge"
        text: rc.phase === "stopping" ? "Saving and closing the rig. Renders and Backings start as soon as it's off."
              : (rc.st.message || "You can play in a few seconds.")
    }

    // ------------------------------------------------ the queue
    ColumnLayout {
        visible: (rc.phase === "finishing" || rc.phase === "recap") && rc.jobs.length > 0
        Layout.fillWidth: true
        spacing: Ui.gapS
        Heading { text: rc.st.active ? "Finishing your Shorts and Backings" : "Your Shorts and Backings are finished" }
        Rectangle {  // all of it
            visible: !!rc.st.active
            Layout.fillWidth: true; implicitHeight: Ui.dp(10); radius: height / 2; color: Ui.c.selection
            Rectangle { width: parent.width * Math.max(0, Math.min(1, rc.st.progress || 0)); height: parent.height; radius: parent.radius
                        color: Ui.c.cyan
                        Behavior on width { enabled: Fx.on; NumberAnimation { duration: Fx.swap; easing.type: Fx.out } } }
        }
        Repeater {
            model: rc.jobs
            RowLayout {
                required property var modelData
                Layout.fillWidth: true
                spacing: Ui.gapM
                UiText { Layout.fillWidth: true; Layout.preferredWidth: 5; text: modelData.name }
                UiText { Layout.fillWidth: true; Layout.preferredWidth: 4
                         tone: modelData.state === "failed" ? "bad" : modelData.state === "done" ? "good" : ""
                         text: modelData.state === "done" ? "done" : modelData.state === "failed" ? "failed: " + modelData.error
                               : modelData.state === "waiting" ? "next" : Math.round(100 * modelData.progress) + " %" + (modelData.note ? ", " + modelData.note : "") }
            }
        }
    }

    // ------------------------------------------------ the day
    component Heading: UiText { Layout.fillWidth: true; Layout.topMargin: Ui.gapM; role: "title" }
    component Fact: RowLayout {  // something that got better today, with its mark
        id: fact
        property string icon: "check"
        property string text: ""
        property color hue: Ui.c.green
        Layout.fillWidth: true
        spacing: Ui.gapS
        UiIcon { name: fact.icon; size: Ui.title; color: fact.hue; Layout.alignment: Qt.AlignTop }
        UiText { Layout.fillWidth: true; role: "bodyLarge"; wrapMode: Text.WordWrap; color: Ui.c.bright_foreground; text: fact.text }
    }
    readonly property bool day: !!r && (phase === "finishing" || phase === "recap")
    onDayChanged: if (day) Qt.callLater(() => { played.play(0); if (r.gains.length) glad.restart() })

    Item {  // the day in one number, counting up; faster than ever on something: sparks
        visible: rc.day
        Layout.fillWidth: true
        implicitHeight: dayCol.implicitHeight
        FxCount { id: played; value: rc.r ? rc.r.minutes : 0 }
        ColumnLayout {
            id: dayCol
            anchors { left: parent.left; right: parent.right }
            spacing: Ui.gapS
            UiStageText { Layout.fillWidth: true; Layout.preferredWidth: 1; max: Math.round(Ui.hero * 0.8); min: Ui.headline
                          text: Words.minutes(Math.round(played.shown)) + " played"; Accessible.name: Words.minutes(played.value) + " played" }
            Fact { visible: !!rc.r && rc.r.clean > 0; text: rc.r ? Words.count(rc.r.clean, "clean pass", "clean passes") + " of " + rc.r.passes : "" }
            Repeater { model: rc.day ? rc.r.gains : []
                       Fact { required property var modelData; icon: "trophy"; text: modelData.text } }
            Fact { visible: !!rc.r && rc.r.kept > 0; icon: "camera"; text: rc.r ? Words.count(rc.r.kept, "take") + " kept" : "" }
        }
        FxBurst { id: sparks; anchors.fill: parent }
        Timer { id: glad; interval: Fx.show * 0.6; onTriggered: sparks.burst(dayCol.width * 0.2, Ui.hero * 0.4, Ui.c.green, 26) }
    }
    Repeater {  // a jump in practice minutes: gently (plan.py guard_lines)
        model: rc.day ? rc.r.guards : []
        UiText { required property var modelData; Layout.fillWidth: true; wrapMode: Text.WordWrap; tone: modelData.tone
                 font.bold: true; text: modelData.text }
    }

    Heading { text: "Sections"; visible: !!rc.r && rc.r.sections.length > 0 && rc.phase !== "arming" }
    Repeater {
        model: rc.r && rc.phase !== "arming" ? rc.r.sections : []
        RowLayout {
            required property var modelData
            Layout.fillWidth: true
            spacing: Ui.gapM
            UiText { Layout.fillWidth: true; Layout.preferredWidth: 5; font.bold: true; text: modelData.name }
            UiText { Layout.fillWidth: true; Layout.preferredWidth: 4
                     text: Words.count(modelData.passes, "pass", "passes") + (modelData.clean ? ", " + modelData.clean + " clean" : "") }
            UiText { Layout.fillWidth: true; Layout.preferredWidth: 3; color: modelData.best_clean ? Ui.c.green : Ui.c.dark_foreground
                     text: modelData.best_clean ? "clean at " + modelData.best_clean : "top score " + Math.round(modelData.top) }
        }
    }
    Repeater {  // the camera gap of today's takes (D104)
        model: rc.r && rc.phase !== "arming" ? rc.r.gap : []
        UiText { required property var modelData; Layout.fillWidth: true; wrapMode: Text.WordWrap
                 tone: modelData.gap >= 5 ? "warn" : "good"; text: modelData.text }
    }

    // ------------------------------------------------ the Shorts ready to go up
    Heading { text: "Shorts ready to upload"; visible: !!rc.r && rc.r.ready.length > 0 && rc.phase === "recap" }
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
                             text: shortRow.modelData.name + ", take " + shortRow.modelData.take }
                    UiText { Layout.fillWidth: true; role: "caption"
                             tone: shortRow.modelData.qc === "ok" ? "good" : shortRow.modelData.qc === "fail" ? "bad" : "warn"
                             text: shortRow.busy ? shortRow.busy : shortRow.modelData.line }
                }
                UiButton { text: "Open"; property var audit: ["action-hidden"]; onClicked: rc.openShort(shortRow.modelData.dir) }
                UiButton { text: shortRow.asking ? "Upload anyway" : "Upload (private)"; tone: shortRow.asking ? "warn" : "neutral"
                           enabled: !shortRow.busy; property var audit: ["action-hidden"]
                           onClicked: takes.upload(shortRow.modelData.dir, shortRow.asking) }
            }
        }
    }
    // ------------------------------------------------ tomorrow
    readonly property bool planned: !!r && !!r.tomorrow && r.tomorrow.steps.length > 0 && phase !== "arming"
    Heading { text: rc.planned ? "Tomorrow, " + Words.minutes(rc.r.tomorrow.minutes) + " on " + (rc.r.tomorrow.main || "your Section") : ""; visible: rc.planned; wrapMode: Text.WordWrap }
    LearnQuest { Layout.fillWidth: true; visible: rc.planned; steps: rc.planned ? rc.r.tomorrow.steps : [] }
}
