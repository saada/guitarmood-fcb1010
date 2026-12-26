import QtQuick
import QtQuick.Layouts

// The mode bar (experiments D105, D119): the game's main menu, one row along the top of every screen, read
// from 2 m. The modes are big words with their icon; a lit plate sits under the one on screen and slides to
// the next one picked. A status light on the left opens the doctor; Find, the guitar and Setup sit on the right.
// It says only what's unusual: a light with words when something is wrong or the rig is off, a pedal on the tab
// the feet are in when the screen is elsewhere, a dot on a mode with something going on.
//
// The pedal drives the mode (Main.qml follows rig.state.mode: the LEARN and FILM banks come from the
// router's tables, so nothing here names a bank). Clicking a tab switches the screen only: it never presses
// a switch or changes the sound.
//
//   ModeBar { mode: win.mode; pedalMode: rig.state.mode
//             statusLevel: "good"; statusText: "Live"; onPicked: m => win.go(m, "") }
Item {
    id: bar
    objectName: "modeBar"
    property string mode: "play"
    property string pedalMode: "play"
    property string statusLevel: "off"    // good | warn | bad | busy | off: the light's colour
    property string statusText: ""        // View only, Starting, Error…: shown unless all is well
    property var busy: ({})               // { learn: true, film: true, tone: true }: a dot on a tab with something going on
    property string setupBadge: ""        // setup's n/m until it's done: a dot (the page has the count)
    property bool setupOn: false          // Setup is the page on screen
    property bool doctorOn: false
    property var guitars: null            // rig.guitars, for the chip (only with room)
    property bool gigTab: false           // GIG (D110): the fifth mode, when GigView.qml is there
    property int pitchSt: 0               // the rig's pitch shift: a button on every screen while it isn't 0 (D115)
    signal pitch()
    signal picked(string mode)
    signal status()
    signal find()
    signal setup()
    signal guitar()

    readonly property var modes: [
        { key: "play", word: "Play", tone: "accent", icon: "guitar" },
        { key: "learn", word: "Learn", tone: "cyan", icon: "note" },
        { key: "film", word: "Film", tone: "red", icon: "camera" },
        { key: "tone", word: "Tone", tone: "magenta", icon: "sliders" }
    ].concat(gigTab ? [{ key: "gig", word: "Gig", tone: "orange", icon: "mic" }] : [])
    readonly property bool tight: Ui.level === 0 || Ui.short
    readonly property bool words: Ui.width >= 1240               // Find and Setup by name
    readonly property bool icons: Ui.width >= 900                // the modes with their icon
    readonly property real barH: tight ? Math.max(Ui.minTouch + 8, Ui.dp(40)) : Math.max(Ui.touchLarge + Ui.gapS, Ui.dp(58))
    readonly property int wordPx: tight ? Ui.bodyLarge : Math.round(Ui.title * (Ui.width >= 1240 ? 1.2 : 1))
    readonly property color hue: Ui.tone((modes.find(m => m.key === mode) || { tone: "accent" }).tone)
    readonly property bool away: setupOn || doctorOn             // a page over the modes: the plate dims
    function lightHue() {
        return ({ good: Ui.c.green, warn: Ui.c.yellow, bad: Ui.c.red, busy: Ui.c.cyan })[statusLevel] || Ui.c.foreground
    }

    implicitHeight: barH

    RowLayout {
        anchors.fill: parent
        spacing: bar.tight ? Ui.gapXs : Ui.gapM

        // ---- the status light: the rig, the pedal's link and the health in one, a click away from the doctor
        Item {
            id: light
            objectName: "statusLight"
            readonly property bool fine: docLight.level === "ok"
            readonly property bool said: fine && bar.statusLevel !== "good" && bar.statusText !== "" && (!bar.tight || Ui.width >= 700)
            Layout.fillHeight: true
            Layout.preferredWidth: lightRow.implicitWidth + 2 * Ui.gapS
            Layout.minimumWidth: Ui.minTouch
            Layout.maximumWidth: Ui.dp(fine ? 260 : 420)
            activeFocusOnTab: true
            Keys.onReturnPressed: bar.status()
            Keys.onSpacePressed: bar.status()
            Accessible.role: Accessible.Button
            Accessible.name: "Status: " + bar.statusText + ". Opens the doctor."
            Rectangle {
                anchors.fill: parent
                radius: Ui.radiusM
                color: bar.doctorOn ? Qt.alpha(docLight.hue, 0.22) : lightHit.containsMouse ? Qt.alpha(Ui.c.foreground, 0.12) : "transparent"
                border { width: light.activeFocus ? 2 * Ui.line : 0; color: Ui.c.accent }
                scale: lightHit.pressed ? 0.95 : 1
                Behavior on color { enabled: Fx.on; ColorAnimation { duration: Fx.tap } }
                Behavior on scale { enabled: Fx.on; NumberAnimation { duration: Fx.tap; easing.type: Fx.out } }
            }
            RowLayout {
                id: lightRow
                anchors { fill: parent; leftMargin: Ui.gapS; rightMargin: Ui.gapS }
                spacing: Ui.gapS
                DoctorLight {  // the doctor's level (D103), and its headline when there's a cause and room for it
                    id: docLight
                    visible: !light.said
                    Layout.fillHeight: true
                    Layout.fillWidth: !light.fine
                    Layout.maximumWidth: Ui.dp(360)
                    framed: false
                    idle: bar.statusLevel === "off"
                    openOnClick: false
                    showHeadline: !bar.tight && Ui.level >= 2
                    onClicked: bar.status()
                }
                UiText {  // the rig's state when it isn't simply live: view only, starting…
                    visible: light.said
                    Layout.fillWidth: true
                    role: "body"
                    text: bar.statusText
                    color: bar.statusLevel === "off" ? Ui.c.foreground : bar.lightHue()
                }
            }
            MouseArea { id: lightHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: bar.status() }
        }

        // ---- the modes, and the plate under the one on screen
        Item {
            id: menu
            Layout.fillHeight: true
            Layout.fillWidth: true
            Layout.maximumWidth: Ui.dp(bar.modes.length * 190)
            Layout.minimumWidth: tabs.implicitWidth

            FxPanel {
                id: plate
                objectName: "modePlate"
                property Item at: null     // the tab on screen
                property real slide: 0     // how far it still has to come (0 at rest: it's exactly under its tab)
                visible: !!at
                x: (at ? at.x : 0) + slide; y: 0
                width: at ? at.width : 0; height: menu.height
                hue: bar.hue
                selected: !bar.away
                color: Qt.alpha(bar.hue, bar.away ? 0.10 : 0.26)
                border.color: bar.away ? "transparent" : bar.hue
                NumberAnimation { id: glide; target: plate; property: "slide"; to: 0; duration: Fx.swap; easing.type: Easing.OutQuint }
                function goTo(tab) {
                    const from = x
                    glide.stop()
                    const had = at !== null
                    at = tab
                    slide = had && Fx.on ? from - tab.x : 0
                    if (slide !== 0) glide.start()
                }
                Connections { target: Fx; function onOffChanged() { if (Fx.off) { glide.stop(); plate.slide = 0 } } }
            }
            RowLayout {
                id: tabs
                anchors.fill: parent
                spacing: bar.tight ? 0 : Ui.gapXs
                Repeater {
                    model: bar.modes
                    Item {
                        id: tab
                        required property var modelData
                        readonly property bool here: bar.mode === modelData.key
                        readonly property bool on: here && !bar.away
                        readonly property bool pedal: bar.pedalMode === modelData.key && !here   // the feet are there, the screen isn't
                        readonly property color hue: Ui.tone(modelData.tone)
                        readonly property bool lit: tabHit.containsMouse || activeFocus
                        objectName: "modeTab_" + modelData.key
                        onHereChanged: if (here) plate.goTo(tab)
                        Component.onCompleted: if (here) plate.goTo(tab)
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.preferredWidth: tabRow.implicitWidth + 2 * Ui.gapM
                        Layout.minimumWidth: tabRow.implicitWidth + 2 * Ui.gapXs
                        activeFocusOnTab: true
                        Keys.onReturnPressed: bar.picked(modelData.key)
                        Keys.onSpacePressed: bar.picked(modelData.key)
                        Accessible.role: Accessible.PageTab
                        Accessible.name: modelData.word + (on ? ", on screen" : "") + (pedal ? ", the pedal is here" : "")
                        Rectangle {  // under the pointer, or the keyboard's ring
                            anchors.fill: parent
                            radius: Ui.radiusM
                            color: Qt.alpha(tab.hue, tab.lit && !tab.on ? 0.14 : 0)
                            border { width: tab.activeFocus ? 2 * Ui.line : 0; color: Ui.c.accent }
                            Behavior on color { enabled: Fx.on; ColorAnimation { duration: Fx.tap } }
                        }
                        RowLayout {
                            id: tabRow
                            anchors.centerIn: parent
                            spacing: Ui.gapS
                            scale: tabHit.pressed ? 0.93 : 1
                            Behavior on scale { enabled: Fx.on; NumberAnimation { duration: Fx.tap; easing.type: Fx.out } }
                            Loader {
                                active: bar.icons
                                visible: active
                                sourceComponent: UiIcon { name: tab.modelData.icon; size: Math.round(bar.wordPx * 1.15)
                                                          color: tab.here || tab.lit ? tab.hue : Ui.c.foreground }
                            }
                            Text {
                                text: tab.modelData.word
                                color: tab.on || tab.lit ? Ui.c.bright_foreground : Ui.c.foreground
                                font { family: Ui.font; pixelSize: bar.wordPx; bold: true }
                                Rectangle {  // something going on in that mode (a plan, a Take, a vibe)
                                    visible: !!bar.busy[tab.modelData.key]
                                    anchors { left: parent.right; top: parent.top; leftMargin: Ui.dp(2) }
                                    width: Math.max(8, Ui.dp(9)); height: width; radius: width / 2
                                    color: tab.hue
                                }
                                UiIcon {  // the pedal is in this mode's bank
                                    visible: tab.pedal
                                    anchors { left: parent.right; bottom: parent.bottom; leftMargin: Ui.dp(2) }
                                    name: "pedal"; size: Math.max(12, Ui.dp(15)); color: tab.hue
                                }
                            }
                        }
                        Rectangle {  // what a mark on the tab means, once the pointer rests there
                            objectName: "tabTip"
                            readonly property string why: tab.pedal ? "The pedal is on " + tab.modelData.word + "'s bank"
                                : bar.busy[tab.modelData.key] ? ({ learn: "Practice is running", film: "Filming", gig: "A song is playing",
                                                                   tone: "Claude's sound is ready, or on its way" })[tab.modelData.key] || "" : ""
                            visible: tab.tipped && why !== ""
                            anchors { top: parent.bottom; topMargin: Ui.gapXs; horizontalCenter: parent.horizontalCenter }
                            width: tipText.implicitWidth + 2 * Ui.gapM; height: tipText.implicitHeight + 2 * Ui.gapS
                            radius: Ui.radiusS; color: Ui.c.darker_background
                            UiText { id: tipText; anchors.centerIn: parent; role: "body"; text: parent.why; color: Ui.c.bright_foreground }
                        }
                        property bool tipped: false
                        Timer { running: tabHit.containsMouse; interval: 500; onTriggered: { tab.tipped = true; bar.z = 50 }
                                onRunningChanged: if (!tabHit.containsMouse) { tab.tipped = false; bar.z = 0 } }
                        MouseArea { id: tabHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                    onClicked: bar.picked(tab.modelData.key) }
                    }
                }
            }
        }

        Item { Layout.fillWidth: true; Layout.preferredWidth: 0 }

        // ---- the pitch shift while it's on (every note is off by it), Find, the guitar, Setup
        UiButton {
            objectName: "pitchButton"
            visible: bar.pitchSt !== 0
            Layout.alignment: Qt.AlignVCenter
            size: bar.tight ? "m" : "l"
            tone: "warn"; checked: true
            text: (bar.words ? "Pitch " : "") + (bar.pitchSt < 0 ? "−" : "+") + Math.abs(bar.pitchSt)
            Accessible.name: "Pitch shift, " + bar.pitchSt + " semitones"
            onClicked: bar.pitch()
        }
        UiButton {
            objectName: "findButton"
            Layout.alignment: Qt.AlignVCenter
            size: bar.tight ? "m" : "l"
            icon: "search"; text: bar.words ? "Find" : ""
            Accessible.name: "Find a song or a sound"
            onClicked: bar.find()
        }
        GuitarChip {
            visible: !!bar.guitars && Ui.width >= 1180 && !bar.tight
            Layout.alignment: Qt.AlignVCenter
            guitars: bar.guitars; c: Ui.c; u: Ui.scale; fontFamily: Ui.font
            onClicked: bar.guitar()
        }
        UiButton {
            objectName: "setupButton"
            Layout.alignment: Qt.AlignVCenter
            size: bar.tight ? "m" : "l"
            icon: "gear"
            text: bar.words ? "Setup" : ""
            checked: bar.setupOn; tone: bar.setupOn ? "accent" : "neutral"
            Accessible.name: "Setup" + (bar.setupBadge ? ", " + bar.setupBadge + " done" : "")
            onClicked: bar.setup()
            Rectangle {  // steps left to do
                visible: bar.setupBadge !== ""
                anchors { right: parent.right; top: parent.top; margins: -Ui.dp(2) }
                width: Math.max(8, Ui.dp(9)); height: width; radius: width / 2
                color: Ui.c.accent
            }
        }
    }
}
