import QtQuick

// The rig's tuning in semitones from the guitar's own: − and + step it, the number is the shift
// (0 = the shifter off; click it to go back there). Each change restarts the rig, so presses add
// up in `pending` and Main.qml applies the total once they settle; meanwhile, and while the rig
// restarts, the number pulses.
Row {
    id: picker
    required property var pitch  // rig.status.pitch: {st, name, phase, detail, lowest, highest}
    property var pending: null  // the shift the presses so far add up to, not applied yet
    required property var c
    required property real u
    required property string fontFamily
    property bool showLabel: true
    readonly property bool busy: !!pitch && pitch.phase === "applying"
    readonly property int shown: pending !== null ? pending : pitch ? pitch.st : 0
    readonly property bool moving: busy || pending !== null
    signal stepped(int delta)
    signal reset()

    spacing: 6 * u

    Text {
        visible: picker.showLabel
        anchors.verticalCenter: parent.verticalCenter
        rightPadding: 4 * picker.u
        text: "TUNING"
        color: picker.c.dark_foreground
        font { family: picker.fontFamily; pixelSize: 13 * picker.u; bold: true; letterSpacing: 2 * picker.u }
    }

    component Step: Rectangle {
        id: step
        property int delta
        readonly property bool can: !picker.busy && !!picker.pitch
                                    && picker.shown + delta >= picker.pitch.lowest && picker.shown + delta <= picker.pitch.highest
        width: Math.max(sign.implicitWidth + 18 * picker.u, 36 * picker.u)
        height: Math.max(Ui.minTouch, sign.implicitHeight + 12 * picker.u)  // the touch minimum (D93)
        radius: 8 * picker.u
        color: hit.containsMouse && step.can ? picker.c.lighter_background : "transparent"
        border.width: Math.max(1, picker.u)
        border.color: picker.c.selection
        opacity: step.can ? 1 : 0.35
        Text {
            id: sign
            anchors.centerIn: parent
            text: step.delta < 0 ? "−" : "+"
            color: picker.c.foreground
            font { family: picker.fontFamily; pixelSize: 16 * picker.u; bold: true }
        }
        MouseArea {
            id: hit
            anchors.fill: parent
            hoverEnabled: true
            enabled: step.can
            cursorShape: Qt.PointingHandCursor
            onClicked: picker.stepped(step.delta)
        }
    }

    Step { delta: -1 }

    Rectangle {  // the shift: accent at 0 (off), yellow when shifted; click for 0
        id: value
        readonly property color hue: picker.shown === 0 ? picker.c.accent : picker.c.yellow
        width: Math.max(num.implicitWidth + 18 * picker.u, 64 * picker.u)
        height: Math.max(Ui.minTouch, num.implicitHeight + 12 * picker.u)
        radius: 8 * picker.u
        color: Qt.rgba(hue.r, hue.g, hue.b, valueHit.containsMouse && picker.shown !== 0 ? 0.35 : 0.2)
        border.width: Math.max(1, 2 * picker.u)
        border.color: hue
        property real pulse: 1
        opacity: picker.moving ? pulse : 1

        SequentialAnimation on pulse {
            running: picker.moving
            loops: Animation.Infinite
            alwaysRunToEnd: true
            NumberAnimation { to: 0.35; duration: 450 }
            NumberAnimation { to: 1; duration: 450 }
        }

        Text {
            id: num
            anchors.centerIn: parent
            text: (picker.shown > 0 ? "+" : picker.shown < 0 ? "−" : "") + Math.abs(picker.shown) + " st"
            color: picker.c.bright_foreground
            font { family: picker.fontFamily; pixelSize: 16 * picker.u; bold: true }
        }
        MouseArea {
            id: valueHit
            anchors.fill: parent
            hoverEnabled: true
            enabled: !picker.busy && picker.shown !== 0
            cursorShape: Qt.PointingHandCursor
            onClicked: picker.reset()
        }
    }

    Step { delta: 1 }
}
