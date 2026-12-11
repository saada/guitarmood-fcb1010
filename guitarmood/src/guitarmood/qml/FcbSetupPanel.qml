import QtQuick
import QtQuick.Layouts

// The FCB1010 setup guide: the one-time flash of GuitarMood's universal address map, step by step
// (fcb_setup.py; README "FCB1010 side"). After it, every layout change is software: it's never needed again.
Rectangle {
    id: panel
    required property var c
    required property real u
    required property string fontFamily
    readonly property var st: fcbSetup ? fcbSetup.state : ({})
    readonly property string step: st.step || "port"
    readonly property var steps: ["port", "receive", "save", "calibrate", "test"]
    readonly property var titles: ({port: "Connect", receive: "Receive mode", save: "Save", calibrate: "Calibrate", test: "Test", done: "Done"})
    signal close()

    color: Qt.alpha(c.darker_background, 0.94)
    MouseArea { anchors.fill: parent }

    component Btn: Rectangle {
        id: btn
        property string text
        property color hue: panel.c.accent
        property bool primary: false
        property bool enabledB: true
        signal hit()
        implicitWidth: label.implicitWidth + 26 * panel.u
        implicitHeight: label.implicitHeight + 14 * panel.u
        radius: 8 * panel.u
        opacity: enabledB ? 1 : 0.4
        color: primary ? Qt.alpha(hue, area.containsMouse ? 0.4 : 0.26) : area.containsMouse ? panel.c.lighter_background : "transparent"
        border.width: Math.max(1, panel.u)
        border.color: primary ? hue : panel.c.selection
        Text { id: label; anchors.centerIn: parent; text: btn.text; color: btn.primary ? panel.c.bright_foreground : panel.c.foreground
               font { family: panel.fontFamily; pixelSize: 13 * panel.u; bold: true; letterSpacing: 0.8 * panel.u } }
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: if (btn.enabledB) btn.hit() }
    }

    component Para: Text {
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        textFormat: Text.StyledText
        color: panel.c.foreground
        lineHeight: 1.25
        font { family: panel.fontFamily; pixelSize: 15 * panel.u }
    }

    // The pedal as it sits on the floor: SW6-10 over SW1-5, UP over DOWN, then EXP A and EXP B.
    // marks: {"7": "tap", "down": "hold", ...} for this step; lit: the switches the test has heard.
    component Fcb: Item {
        id: fcb
        property var marks: ({})
        property var lit: []
        property var exp: ({a: [], b: []})
        property int bank: 0
        readonly property real s: Math.min(width / 15, height / 5.4)
        Item {  // the pedal itself, as large as fits, centred
        width: fcb.s * 15; height: fcb.s * 5.4
        anchors.centerIn: parent
        Rectangle { anchors.fill: parent; radius: fcb.s * 0.4; color: "#15161b"; border.width: Math.max(1, panel.u); border.color: panel.c.selection }
        Rectangle {  // the display
            x: fcb.s * 0.6; y: fcb.s * 0.45; width: fcb.s * 1.6; height: fcb.s * 0.8; radius: fcb.s * 0.1; color: "#2a0d0d"
            Text { anchors.centerIn: parent; text: fcb.bank; color: "#ff4d4d"; font { family: panel.fontFamily; pixelSize: fcb.s * 0.55; bold: true } }
        }
        Repeater {
            model: [{k: "6", r: 0, i: 0}, {k: "7", r: 0, i: 1}, {k: "8", r: 0, i: 2}, {k: "9", r: 0, i: 3}, {k: "10", r: 0, i: 4},
                    {k: "1", r: 1, i: 0}, {k: "2", r: 1, i: 1}, {k: "3", r: 1, i: 2}, {k: "4", r: 1, i: 3}, {k: "5", r: 1, i: 4},
                    {k: "up", r: 0, i: 5}, {k: "down", r: 1, i: 5}]
            Item {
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
                    color: parent.on ? panel.c.green : parent.mark ? Qt.alpha(panel.c.yellow, 0.3) : "#2b2d35"
                    border.width: Math.max(1, (parent.mark ? 3 : 1) * panel.u)
                    border.color: parent.on ? panel.c.green : parent.mark ? panel.c.yellow : "#4a4d57"
                    SequentialAnimation on opacity {
                        running: parent.parent.mark !== "" && !parent.parent.on; loops: Animation.Infinite
                        NumberAnimation { to: 0.55; duration: 600 } NumberAnimation { to: 1; duration: 600 }
                    }
                }
                Text { anchors.centerIn: parent; text: modelData.k.toUpperCase(); color: parent.on ? panel.c.background : panel.c.bright_foreground
                       font { family: panel.fontFamily; pixelSize: fcb.s * (modelData.k.length > 2 ? 0.3 : 0.42); bold: true } }
                Text { anchors { horizontalCenter: parent.horizontalCenter; top: parent.bottom; topMargin: fcb.s * 0.06 }
                       visible: parent.mark !== "" && parent.mark !== "led"; text: parent.mark; color: panel.c.yellow
                       font { family: panel.fontFamily; pixelSize: fcb.s * 0.26; bold: true } }
            }
        }
        Repeater {  // EXP A, EXP B: how far each has been rocked in the test
            model: ["a", "b"]
            Item {
                required property var modelData
                required property int index
                readonly property var range: fcb.exp[modelData] || []
                readonly property bool full: range.length === 2 && range[0] <= 3 && range[1] >= 124
                x: fcb.s * (11.6 + index * 1.6); y: fcb.s * 0.6
                width: fcb.s * 1.25; height: fcb.s * 4.3
                Rectangle {
                    anchors.fill: parent; radius: fcb.s * 0.2; color: "#202229"
                    border.width: Math.max(1, (fcb.marks["exp" + modelData] ? 3 : 1) * panel.u)
                    border.color: parent.full ? panel.c.green : fcb.marks["exp" + modelData] ? panel.c.yellow : "#4a4d57"
                }
                Rectangle {  // the swept range: toe at the top
                    visible: parent.range.length === 2
                    x: parent.width * 0.3; width: parent.width * 0.4; radius: width / 2
                    y: parent.height * (1 - (parent.range.length ? parent.range[1] : 0) / 127)
                    height: parent.height * ((parent.range.length ? parent.range[1] - parent.range[0] : 0) / 127)
                    color: parent.full ? panel.c.green : panel.c.cyan
                }
                Text { anchors { horizontalCenter: parent.horizontalCenter; top: parent.bottom; topMargin: fcb.s * 0.06 }
                       text: "EXP " + modelData.toUpperCase(); color: panel.c.dark_foreground
                       font { family: panel.fontFamily; pixelSize: fcb.s * 0.26; bold: true } }
            }
        }
        }
    }

    Rectangle {
        anchors.centerIn: parent
        width: Math.min(parent.width - 30 * panel.u, 1000 * panel.u)
        height: Math.min(parent.height - 30 * panel.u, 760 * panel.u)
        radius: 16 * panel.u
        color: panel.c.background
        border.width: Math.max(1, 2 * panel.u)
        border.color: panel.c.yellow

        Scroller {  // a short window scrolls the guide rather than cutting off its buttons
            id: scroll
            anchors { fill: parent; margins: 26 * panel.u }
            u: panel.u; barColor: panel.c.yellow; barOffset: 13 * panel.u
            contentHeight: guide.height
        ColumnLayout {
            id: guide
            width: parent.width
            height: Math.max(scroll.height, implicitHeight)
            spacing: 14 * panel.u

            RowLayout {
                Layout.fillWidth: true
                spacing: 10 * panel.u
                Text { text: "SET UP YOUR FCB1010"; color: panel.c.yellow
                       font { family: panel.fontFamily; pixelSize: 22 * panel.u; bold: true; letterSpacing: 3 * panel.u } }
                Item { Layout.fillWidth: true }
                Repeater {  // where you are
                    model: panel.steps
                    Text {
                        required property var modelData
                        required property int index
                        readonly property int at: panel.steps.indexOf(panel.step === "done" ? "test" : panel.step)
                        text: (index + 1) + " " + panel.titles[modelData]
                        color: index === at ? panel.c.yellow : index < at || panel.step === "done" ? panel.c.green : panel.c.muted
                        font { family: panel.fontFamily; pixelSize: 12 * panel.u; bold: index === at }
                    }
                }
                Btn { text: "✕"; onHit: panel.close() }
            }

            Fcb {
                Layout.fillWidth: true
                Layout.preferredHeight: 270 * panel.u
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

            ColumnLayout {  // what to do now
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 10 * panel.u

                Para {
                    visible: panel.step === "port"
                    text: "This puts GuitarMood's layout on the pedal, <b>once</b>. After it, every change to what a switch does happens "
                        + "in GuitarMood, never on the pedal.<br><br>Connect both MIDI cables: your interface's <b>MIDI OUT → the FCB1010's "
                        + "MIDI IN</b> (to send the layout) and the <b>FCB1010's MIDI OUT → the interface's MIDI IN</b> (to play)."
                }
                Flow {
                    visible: panel.step === "port"
                    Layout.fillWidth: true
                    spacing: 8 * panel.u
                    Repeater {
                        model: panel.st.ports || []
                        Btn { required property var modelData; text: modelData.split(":")[0]; primary: panel.st.port === modelData
                              hue: panel.c.yellow; onHit: fcbSetup.setPort(modelData) }
                    }
                    Btn { text: "LOOK AGAIN"; onHit: fcbSetup.scanPorts() }
                }

                Para {
                    visible: panel.step === "receive"
                    text: "<b>1.</b> Switch the FCB1010 off.<br>"
                        + "<b>2.</b> Hold <b>DOWN</b> while you switch it on, and keep holding about 2.5 s.<br>"
                        + "<b>3.</b> Tap <b>UP</b> with short taps (holding does nothing) until the green <b>CONFIGURATION</b> light next to the "
                        + "display comes on. The first taps land on the MIDI FUNCTION page: keep going.<br>"
                        + "<b>4.</b> Tap <b>switch 7</b> (SYSEX RCV). Its light stays on: the pedal is waiting. Then press SEND."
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
                    color: panel.c.green
                }

                Text {
                    Layout.fillWidth: true
                    visible: text !== ""
                    wrapMode: Text.Wrap
                    text: panel.st.foreign || panel.st.message || panel.st.busy || ""
                    color: panel.st.foreign || panel.st.message ? panel.c.red : panel.c.dark_foreground
                    font { family: panel.fontFamily; pixelSize: 14 * panel.u; bold: !!panel.st.foreign }
                }
                Item { Layout.fillHeight: true }
            }

            RowLayout {  // the way on
                Layout.fillWidth: true
                spacing: 10 * panel.u
                Btn { visible: panel.step === "port"; text: "MY PEDAL IS ALREADY SET UP: TEST IT"; onHit: fcbSetup.goto("test") }
                Btn { visible: ["receive", "save", "calibrate", "test"].indexOf(panel.step) >= 0; text: "BACK"
                      onHit: fcbSetup.goto(panel.step === "receive" ? "port" : panel.step === "save" ? "receive"
                                           : panel.step === "calibrate" ? "save" : "calibrate") }
                Btn { visible: panel.step === "save"; text: "THE LIGHT NEVER FLASHED"
                      onHit: fcbSetup.noFlash() }
                Item { Layout.fillWidth: true }
                Btn { visible: panel.step === "test" && !panel.st.passed; text: "SKIP THE TEST"; onHit: fcbSetup.goto("done") }
                Btn {
                    hue: panel.c.yellow; primary: true
                    enabledB: !panel.st.busy && (panel.step !== "port" || !!panel.st.port) && (panel.step !== "test" || !!panel.st.passed)
                    text: panel.step === "port" ? "NEXT" : panel.step === "receive" ? (panel.st.busy ? "SENDING…" : "SEND")
                        : panel.step === "save" ? "SAVED" : panel.step === "calibrate" ? "DONE" : panel.step === "test" ? "FINISH" : "CLOSE"
                    onHit: panel.step === "port" ? fcbSetup.goto("receive") : panel.step === "receive" ? fcbSetup.send()
                         : panel.step === "save" ? fcbSetup.goto("calibrate") : panel.step === "calibrate" ? fcbSetup.goto("test")
                         : panel.step === "test" ? fcbSetup.goto("done") : panel.close()
                }
            }
        }
        }
    }
}
