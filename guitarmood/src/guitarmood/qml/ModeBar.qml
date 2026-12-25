import QtQuick
import QtQuick.Layouts

// The mode bar (experiments D105): one row along the top of every screen, read from 2 m. Four modes,
// PLAY · LEARN · FILM · TONE, as big tabs; the one on screen is filled in its colour with a bar under it,
// so it can't be mistaken. A status light on the left opens the doctor; Find, the guitar and SETUP sit
// on the right. It replaces the board's header of buttons and chips (LEARN, VIBE, search, the rig pill)
// and the footer's health dots.
//
// The pedal drives the mode (Main.qml follows rig.state.mode: the LEARN and FILM banks come from the
// router's tables, so nothing here names a bank). A tab the pedal is in but the screen isn't gets a
// "● PEDAL" caption, so a screen looked at by hand never hides where the feet are. Clicking a tab
// switches the screen only: it never presses a switch or changes the sound.
//
//   ModeBar { mode: win.mode; pedalMode: rig.state.mode; banks: { learn: 9, film: 8, play: 6 }
//             statusLevel: "good"; statusText: "LIVE"; onPicked: m => win.go(m, "") }
Rectangle {
    id: bar
    objectName: "modeBar"
    property string mode: "play"
    property string pedalMode: "play"
    property var banks: ({})              // { play: the preset bank, learn: n, film: n } for the tabs' captions
    property string statusLevel: "off"    // good | warn | bad | busy | off: the light's colour
    property string statusText: ""        // LIVE, VIEW ONLY, STARTING, ERROR (and why, when it's bad)
    property var busy: ({})               // { learn: true, film: true, tone: true }: a dot on a tab with something going on
    property string setupBadge: ""        // GET STARTED's n/m until it's done
    property bool setupOn: false          // SETUP is the page on screen
    property bool doctorOn: false
    property var guitars: null            // rig.guitars, for the chip (only with room)
    property bool gigTab: false           // GIG (D110): the fifth mode, when GigView.qml is there
    property int pitchSt: 0               // the rig's pitch shift: a chip on every screen while it isn't 0 (D115)
    signal pitch()
    signal picked(string mode)
    signal status()
    signal find()
    signal setup()
    signal guitar()

    readonly property var modes: [
        { key: "play", word: "PLAY", tone: "accent", keys: "Ctrl+1" },
        { key: "learn", word: "LEARN", tone: "cyan", keys: "Ctrl+2" },
        { key: "film", word: "FILM", tone: "red", keys: "Ctrl+3" },
        { key: "tone", word: "TONE", tone: "magenta", keys: "Ctrl+4" }
    ].concat(gigTab ? [{ key: "gig", word: "GIG", tone: "orange", keys: "Ctrl+5" }] : [])
    readonly property bool tight: Ui.level === 0 || Ui.short
    readonly property bool captions: !tight && Ui.level >= 2      // "bank 9 · ● PEDAL" under a tab's word
    readonly property real barH: tight ? Math.max(Ui.minTouch + 8, Ui.dp(40)) : Math.max(Ui.touchLarge + Ui.gapS, Ui.dp(58))
    readonly property int wordPx: tight ? Ui.bodyLarge : Ui.level >= 3 ? Math.round(Ui.title * 1.2) : Ui.title
    function hueOf(t) { return Ui.tone(t) }
    function lightHue() {
        return ({ good: Ui.c.green, warn: Ui.c.yellow, bad: Ui.c.red, busy: Ui.c.cyan })[statusLevel] || Ui.c.muted
    }

    implicitHeight: barH
    color: "transparent"

    Rectangle {  // the line under the bar, in the mode's colour: the second cue after the filled tab
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        height: Math.max(2, Ui.line * 2)
        color: bar.hueOf((bar.modes.find(m => m.key === bar.mode) || { tone: "selection" }).tone)
        opacity: bar.setupOn || bar.doctorOn ? 0.25 : 0.7
    }

    RowLayout {
        anchors { fill: parent; bottomMargin: Math.max(2, Ui.line * 2) + Ui.gapXs }
        spacing: bar.tight ? Ui.gapXs : Ui.gapS

        // ---- the status light: the rig, the pedal's link and the health dots in one, a click away from the doctor
        Rectangle {
            id: light
            objectName: "statusLight"
            Layout.fillHeight: true
            Layout.preferredWidth: lightRow.implicitWidth + 2 * Ui.gapS
            Layout.maximumWidth: Ui.dp(docLight.level === "ok" ? 260 : 420)
            radius: Ui.radiusM
            color: bar.doctorOn ? Qt.alpha(bar.lightHue(), 0.22) : lightHit.containsMouse ? Ui.c.lighter_background : "transparent"
            border.width: docLight.level === "ok" ? Ui.line : 0  // DoctorLight rings itself when it isn't OK
            border.color: docLight.level === "stop" ? Ui.c.red : docLight.level === "warn" ? Ui.c.orange
                        : bar.statusLevel === "bad" ? bar.lightHue() : Ui.c.selection
            Accessible.role: Accessible.Button
            Accessible.name: "Status: " + bar.statusText + ". Opens the doctor."
            RowLayout {
                id: lightRow
                anchors { fill: parent; leftMargin: Ui.gapS; rightMargin: Ui.gapS }
                spacing: Ui.gapS
                DoctorLight {  // the doctor's level (● OK / ▲ LOOK / ■ STOP, D103) and its headline when there's room
                    id: docLight
                    Layout.fillHeight: true
                    Layout.maximumWidth: Ui.dp(360)
                    openOnClick: false
                    showHeadline: !bar.tight && Ui.level >= 2
                    onClicked: bar.status()
                }
                UiText {  // the rig's state: LIVE, VIEW ONLY, STARTING… (the doctor's headline says the rest)
                    visible: (!bar.tight || Ui.width >= 700) && docLight.level === "ok"
                    Layout.fillWidth: true
                    role: "label"
                    font.pixelSize: bar.tight ? Ui.label : Ui.bodyLarge
                    text: bar.statusText
                    color: bar.statusLevel === "bad" ? Ui.c.red : Ui.c.bright_foreground
                }
            }
            MouseArea { id: lightHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: bar.status() }
        }

        // ---- the four modes
        RowLayout {
            Layout.fillHeight: true
            Layout.fillWidth: true
            Layout.maximumWidth: Ui.dp(bar.modes.length * 230)
            spacing: bar.tight ? Ui.gapXs : Ui.gapS
            Repeater {
                model: bar.modes
                Rectangle {
                    id: tab
                    required property var modelData
                    readonly property bool on: bar.mode === modelData.key && !bar.setupOn && !bar.doctorOn
                    readonly property bool here: bar.mode === modelData.key
                    readonly property bool pedal: bar.pedalMode === modelData.key && modelData.key !== "tone"
                    readonly property color hue: bar.hueOf(modelData.tone)
                    objectName: "modeTab_" + modelData.key
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.preferredWidth: word.implicitWidth + 2 * Ui.gapM
                    Layout.minimumWidth: word.implicitWidth + 2 * Ui.gapS
                    radius: Ui.radiusM
                    color: on ? Qt.alpha(hue, 0.30) : here ? Qt.alpha(hue, 0.12) : tabHit.containsMouse ? Ui.c.lighter_background : "transparent"
                    border.width: on ? Math.max(2, 2 * Ui.line) : Ui.line
                    border.color: on || here ? hue : Ui.c.selection
                    Accessible.role: Accessible.PageTab
                    Accessible.name: modelData.word + (on ? ", on screen" : "") + (pedal ? ", the pedal is here" : "")
                    ColumnLayout {
                        anchors.centerIn: parent
                        width: parent.width - 2 * Ui.gapXs
                        spacing: 0
                        RowLayout {
                            Layout.alignment: Qt.AlignHCenter
                            spacing: Ui.gapXs
                            Text {
                                id: word
                                text: tab.modelData.word
                                color: tab.on ? Ui.c.bright_foreground : tab.here ? tab.hue : Ui.c.foreground
                                font { family: Ui.font; pixelSize: bar.wordPx; bold: true; letterSpacing: Ui.tracking }
                            }
                            Rectangle {  // something going on in that mode (a plan, a Take, a vibe): a dot, no words
                                visible: !!bar.busy[tab.modelData.key]
                                Layout.preferredWidth: Math.max(8, Ui.dp(9)); Layout.preferredHeight: Layout.preferredWidth
                                radius: width / 2
                                color: tab.hue
                            }
                        }
                        UiText {  // where the pedal is, and that mode's bank
                            visible: bar.captions && text !== ""
                            Layout.fillWidth: true
                            horizontalAlignment: Text.AlignHCenter
                            role: "caption"
                            font.bold: tab.pedal
                            color: tab.pedal && !tab.here ? tab.hue : Ui.c.dark_foreground
                            text: {
                                var b = bar.banks[tab.modelData.key]
                                var where = b === undefined || b === null ? "" : "bank " + b
                                if (tab.pedal && !tab.here) return "● PEDAL" + (where ? " · " + where : "")
                                return tab.modelData.key === "tone" ? "by hand" : where
                            }
                        }
                    }
                    Rectangle {  // a short window: the pedal's tab gets a corner dot instead of the caption
                        visible: !bar.captions && tab.pedal && !tab.here
                        anchors { right: parent.right; top: parent.top; margins: Ui.gapXs }
                        width: Math.max(8, Ui.dp(8)); height: width; radius: width / 2
                        color: tab.hue
                    }
                    MouseArea { id: tabHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: bar.picked(tab.modelData.key) }
                }
            }
        }

        Item { Layout.fillWidth: true; Layout.preferredWidth: 0 }

        // ---- the pitch shift while it's on (every note is off by it), Find, the guitar, SETUP
        UiButton {
            objectName: "pitchButton"
            visible: bar.pitchSt !== 0
            Layout.alignment: Qt.AlignVCenter
            size: bar.tight ? "m" : "l"
            tone: "warn"; checked: true
            text: (Ui.width >= 1100 ? "PITCH " : "") + (bar.pitchSt < 0 ? "−" : "+") + Math.abs(bar.pitchSt)
            Accessible.name: "Pitch shift, " + bar.pitchSt + " semitones"
            onClicked: bar.pitch()
        }
        UiButton {
            objectName: "findButton"
            Layout.alignment: Qt.AlignVCenter
            size: bar.tight ? "m" : "l"
            icon: "⌕"; text: Ui.level >= 2 && Ui.width >= 1100 ? "FIND" : ""; hint: Ui.level >= 3 ? "/" : ""
            Accessible.name: "Find a song or a sound"
            onClicked: bar.find()
        }
        GuitarChip {
            visible: !!bar.guitars && Ui.width >= 1180 && !bar.tight
            Layout.alignment: Qt.AlignVCenter
            guitars: bar.guitars; c: Ui.c; u: Ui.scale; fontFamily: Ui.font
            showLabel: Ui.level >= 3
            onClicked: bar.guitar()
        }
        UiButton {
            objectName: "setupButton"
            Layout.alignment: Qt.AlignVCenter
            size: bar.tight ? "m" : "l"
            icon: "⚙"
            text: (Ui.level >= 2 && Ui.width >= 1100 ? "SETUP" : "") + (bar.setupBadge ? (Ui.level >= 2 && Ui.width >= 1100 ? " " : "") + bar.setupBadge : "")
            checked: bar.setupOn
            tone: bar.setupBadge ? "accent" : "neutral"
            Accessible.name: "Setup"
            onClicked: bar.setup()
        }
    }
}
