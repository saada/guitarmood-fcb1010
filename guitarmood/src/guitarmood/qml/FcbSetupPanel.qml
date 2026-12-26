import QtQuick
import QtQuick.Layouts

// The FCB1010 setup guide: the one-time flash of GuitarMood's universal address map, step by step
// (fcb_setup.py; README "FCB1010 side"). After it, every layout change is software: it's never needed again.
//
// On the responsive primitives (D93, qml/README-UI.md): a UiModal whose header (title, the five
// steps as chips, Close) and footer (the way on: Next / Send… and Previous step) always stay on screen;
// the drawing of the pedal and the step's words scroll between them on a short window. The drawing
// keeps a readable minimum height and its labels never go under Ui.minFont.
UiModal {
    id: panel
    readonly property var st: fcbSetup ? fcbSetup.state : ({})
    readonly property string step: st.step || "port"
    readonly property var steps: ["port", "receive", "save", "calibrate", "test"]
    readonly property var titles: ({port: "Connect", receive: "Receive mode", save: "Save", calibrate: "Calibrate", test: "Test", done: "Done"})
    readonly property int at: steps.indexOf(step === "done" ? "test" : step)

    title: "Set up your FCB1010"
    accent: Ui.c.yellow
    maxWidth: 1000
    fitContent: true  // the card hugs the step; a short window scrolls it
    footerText: st.foreign || st.message || st.busy || ""
    footerTone: st.foreign || st.message ? "bad" : ""

    tools: [
        Repeater {  // where you are
            model: panel.steps
            UiChip {
                required property var modelData
                required property int index
                readonly property bool now: index === panel.at && panel.step !== "done"
                readonly property bool past: index < panel.at || panel.step === "done"
                // a narrow window: the current step named, the others by number
                text: (index + 1) + (now || !Ui.narrow ? " " + panel.titles[modelData] : "")
                icon: past ? "check" : ""
                size: "s"
                tone: now ? "warn" : past ? "good" : "neutral"
                checked: now
                opacity: now || past ? 1 : 0.6
            }
        }
    ]

    actions: [
        UiButton {  // the way on (the first action is the rightmost)
            tone: "warn"; primary: true; action: true
            enabled: !panel.st.busy && (panel.step !== "port" || !!panel.st.port) && (panel.step !== "test" || !!panel.st.passed)
            text: panel.step === "port" ? "Next" : panel.step === "receive" ? (panel.st.busy ? "Sending…" : "Send the layout")
                : panel.step === "save" ? "It's saved" : panel.step === "calibrate" ? "Done" : panel.step === "test" ? "Finish" : "Close"
            onClicked: panel.step === "port" ? fcbSetup.goto("receive") : panel.step === "receive" ? fcbSetup.send()
                     : panel.step === "save" ? fcbSetup.goto("calibrate") : panel.step === "calibrate" ? fcbSetup.goto("test")
                     : panel.step === "test" ? fcbSetup.goto("done") : panel.close()
        },
        UiButton { visible: panel.step === "test" && !panel.st.passed; text: "Skip the test"; action: true; onClicked: fcbSetup.goto("done") },
        UiButton { visible: panel.step === "save"; text: "The light never flashed"; action: true; onClicked: fcbSetup.noFlash() },
        UiButton { visible: ["receive", "save", "calibrate", "test"].indexOf(panel.step) >= 0; text: "Previous step"; action: true
                   onClicked: fcbSetup.goto(panel.step === "receive" ? "port" : panel.step === "save" ? "receive"
                                            : panel.step === "calibrate" ? "save" : "calibrate") },
        UiButton { visible: panel.step === "port"; text: Ui.narrow ? "Test it" : "It's already set up, test it"
                   action: true; onClicked: fcbSetup.goto("test") }
    ]

    component Para: Text {
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        textFormat: Text.StyledText
        color: Ui.c.foreground
        lineHeight: 1.25
        font { family: Ui.font; pixelSize: Ui.body }
    }

    // The pedal as it sits on the floor: SW6-10 over SW1-5, UP over DOWN, then EXP A and EXP B.
    // marks: {"7": "tap", "down": "hold", ...} for this step; lit: the switches the test has heard.
    // Drawn in its own unit s (as large as fits); its labels never go under Ui.minFont.
    component Fcb: Item {
        id: fcb
        property var marks: ({})
        property var lit: []
        property var exp: ({a: [], b: []})
        property int bank: 0
        readonly property real s: Math.min(width / 15, height / 5.4)
        function fpx(k) { return Math.max(Ui.minFont, fcb.s * k) }
        Item {  // the pedal itself, as large as fits, centred
        width: fcb.s * 15; height: fcb.s * 5.4
        anchors.centerIn: parent
        Rectangle { anchors.fill: parent; radius: fcb.s * 0.4; color: "#15161b"; border.width: Ui.line; border.color: Ui.c.selection }
        Rectangle {  // the display
            x: fcb.s * 0.6; y: fcb.s * 0.45; width: fcb.s * 1.6; height: fcb.s * 0.8; radius: fcb.s * 0.1; color: "#2a0d0d"
            Text { anchors.centerIn: parent; text: fcb.bank; color: "#ff4d4d"; font { family: Ui.font; pixelSize: fcb.fpx(0.55); bold: true } }
        }
        Repeater {
            model: [{k: "6", r: 0, i: 0}, {k: "7", r: 0, i: 1}, {k: "8", r: 0, i: 2}, {k: "9", r: 0, i: 3}, {k: "10", r: 0, i: 4},
                    {k: "1", r: 1, i: 0}, {k: "2", r: 1, i: 1}, {k: "3", r: 1, i: 2}, {k: "4", r: 1, i: 3}, {k: "5", r: 1, i: 4},
                    {k: "up", r: 0, i: 5}, {k: "down", r: 1, i: 5}]
            Item {
                id: key
                required property var modelData
                readonly property string mark: fcb.marks[modelData.k] || ""
                readonly property bool on: fcb.lit.indexOf(modelData.k) >= 0
                x: fcb.s * (0.9 + modelData.i * 1.75); y: fcb.s * (1.75 + modelData.r * 1.75)
                width: fcb.s * 1.2; height: fcb.s * 1.2
                Rectangle {  // the switch's LED
                    anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.top; bottomMargin: fcb.s * 0.08 }
                    visible: modelData.k !== "up" && modelData.k !== "down"
                    width: fcb.s * 0.18; height: width; radius: width / 2
                    color: parent.on || parent.mark === "tap" || parent.mark === "led" ? "#ff3b3b" : "#3a1a1a"
                }
                Rectangle {
                    anchors.fill: parent; radius: width / 2
                    color: parent.on ? Ui.c.green : parent.mark ? Qt.alpha(Ui.c.yellow, 0.3) : "#2b2d35"
                    border.width: Math.max(1, (parent.mark ? 3 : 1) * Ui.scale)
                    border.color: parent.on ? Ui.c.green : parent.mark ? Ui.c.yellow : "#4a4d57"
                    SequentialAnimation on opacity {
                        // only a marked switch pulses, and only while shown: `parent` here was the drawing,
                        // so all 12 pulsed, hidden too, a 60 Hz tick on an idle board (D98)
                        running: Fx.ambient && key.visible && key.mark !== "" && !key.on; loops: Animation.Infinite; alwaysRunToEnd: true
                        NumberAnimation { to: 0.55; duration: 600 } NumberAnimation { to: 1; duration: 600 }
                        onStopped: parent.opacity = 1
                    }
                }
                // heard: the switch answers the foot with a ring (the test's reward)
                onOnChanged: if (on && Fx.on) heard.restart()
                Rectangle { id: halo; anchors.fill: parent; radius: width / 2; color: "transparent"; opacity: 0
                            border { width: Math.max(2, Ui.dp(3)); color: Ui.c.green } }
                ParallelAnimation {
                    id: heard
                    NumberAnimation { target: halo; property: "scale"; from: 1; to: 1.6; duration: Fx.swap; easing.type: Fx.out }
                    NumberAnimation { target: halo; property: "opacity"; from: 1; to: 0; duration: Fx.swap; easing.type: Fx.out }
                }
                Text { anchors.centerIn: parent; text: modelData.k.toUpperCase(); color: parent.on ? Ui.c.background : Ui.c.bright_foreground
                       font { family: Ui.font; pixelSize: fcb.fpx(modelData.k.length > 2 ? 0.3 : 0.42); bold: true } }
                Text { anchors { horizontalCenter: parent.horizontalCenter; top: parent.bottom; topMargin: fcb.s * 0.06 }
                       visible: parent.mark !== "" && parent.mark !== "led"; text: parent.mark; color: Ui.c.yellow
                       font { family: Ui.font; pixelSize: fcb.fpx(0.26); bold: true } }
            }
        }
        Repeater {  // EXP A, EXP B: how far each has been rocked in the test
            model: ["a", "b"]
            Item {
                required property var modelData
                required property int index
                readonly property var range: fcb.exp[modelData] || []
                readonly property bool full: range.length === 2 && range[0] <= 3 && range[1] >= 124
                x: fcb.s * (11.6 + index * 1.6); y: fcb.s * 0.45
                width: fcb.s * 1.25; height: fcb.s * 4.2
                Rectangle {
                    anchors.fill: parent; radius: fcb.s * 0.2; color: "#202229"
                    border.width: Math.max(1, (fcb.marks["exp" + modelData] ? 3 : 1) * Ui.scale)
                    border.color: parent.full ? Ui.c.green : fcb.marks["exp" + modelData] ? Ui.c.yellow : "#4a4d57"
                }
                Rectangle {  // the swept range: toe at the top
                    visible: parent.range.length === 2
                    x: parent.width * 0.3; width: parent.width * 0.4; radius: width / 2
                    y: parent.height * (1 - (parent.range.length ? parent.range[1] : 0) / 127)
                    height: parent.height * ((parent.range.length ? parent.range[1] - parent.range[0] : 0) / 127)
                    color: parent.full ? Ui.c.green : Ui.c.cyan
                }
                Text { anchors { horizontalCenter: parent.horizontalCenter; top: parent.bottom; topMargin: fcb.s * 0.04 }
                       text: "EXP " + modelData.toUpperCase(); color: Ui.c.dark_foreground
                       font { family: Ui.font; pixelSize: fcb.fpx(0.26); bold: true } }
            }
        }
        }
    }

    // ---------------------------------------------------------------- the body: the pedal, then what to do now
    Fcb {
        Layout.fillWidth: true
        // as wide as the card allows, but never so small its labels crowd (s >= ~37 px), nor taller than 270
        Layout.preferredHeight: Math.max(Ui.short ? 200 : 210, Math.min(Ui.dp(270), width / 15 * 5.4))
        bank: panel.step === "test" && (panel.st.pressed || []).some(k => k.indexOf("1-") === 0) ? 1 : 0
        marks: panel.step === "receive" ? {down: "hold at power-on", up: "tap", "7": "tap"}
             : panel.step === "save" ? {down: "hold 2.5 s", "7": "led"}
             : panel.step === "calibrate" ? {"1": "hold", "5": "hold", up: "tap", expa: true, expb: true}
             : panel.step === "test" ? {expa: true, expb: true}
             : ({})
        lit: panel.step === "test" ? (panel.st.pressed || []).filter(k => k.indexOf("0-") === 0).map(k => k.slice(2))
                                     .concat((panel.st.pressed || []).indexOf("1-1") >= 0 ? ["up"] : []) : []
        exp: panel.st.exp || ({a: [], b: []})
    }

    Para {
        visible: panel.step === "port"
        text: "This puts GuitarMood's layout on the pedal, <b>once</b>. After it, every change to what a switch does happens "
            + "in GuitarMood, never on the pedal.<br><br>Connect both MIDI cables: your interface's <b>MIDI OUT → the FCB1010's "
            + "MIDI IN</b> (to send the layout) and the <b>FCB1010's MIDI OUT → the interface's MIDI IN</b> (to play)."
    }
    Flow {
        visible: panel.step === "port"
        Layout.fillWidth: true
        spacing: Ui.gapS
        Repeater {
            model: panel.st.ports || []
            UiButton { required property var modelData; text: modelData.split(":")[0]; checked: panel.st.port === modelData
                       tone: "warn"; size: "s"; onClicked: fcbSetup.setPort(modelData) }
        }
        UiButton { text: "Look again"; icon: "restart"; size: "s"; onClicked: fcbSetup.scanPorts() }
    }

    Para {
        visible: panel.step === "receive"
        text: "<b>1.</b> Switch the FCB1010 off.<br>"
            + "<b>2.</b> Hold <b>DOWN</b> while you switch it on, and keep holding about 2.5 s.<br>"
            + "<b>3.</b> Tap <b>UP</b> with short taps (holding does nothing) until the green <b>CONFIGURATION</b> light next to the "
            + "display comes on. The first taps land on the MIDI FUNCTION page: keep going.<br>"
            + "<b>4.</b> Tap <b>switch 7</b> (SYSEX RCV). Its light stays on: the pedal is waiting. Then press Send the layout."
    }
    Para {
        visible: panel.step === "save"
        text: "Switch 7's light should have flashed, then gone out.<br><br>"
            + "Now <b>hold DOWN for about 2.5 s</b>. That saves the layout and leaves setup mode. Skip it and the pedal forgets it."
    }
    Para {
        visible: panel.step === "calibrate"
        text: "The upload resets the expression pedals, so teach them their travel:<br>"
            + "<b>1.</b> Switch the FCB1010 off.<br>"
            + "<b>2.</b> Hold <b>switches 1 and 5</b> while you switch it on.<br>"
            + "<b>3.</b> Rock <b>EXP A</b> fully back (heel), tap <b>UP</b>; fully forward (toe), tap <b>UP</b>.<br>"
            + "<b>4.</b> The same for <b>EXP B</b>: heel, UP, toe, UP."
    }
    Para {
        visible: panel.step === "test"
        text: "Check it: press <b>switches 1–10</b>, then <b>UP</b> and <b>switch 1</b> again (bank 1), and rock both pedals "
            + "heel to toe. Each lights green as GuitarMood hears it. (If the rig is running, it follows along.)"
    }
    Para {
        visible: panel.step === "done"
        text: "<b>Your FCB1010 is set up.</b> You won't need this again: GuitarMood changes what each switch does without "
            + "touching the pedal. (F opens this guide, should you ever reset the pedal.)"
        color: Ui.c.green
    }
}
