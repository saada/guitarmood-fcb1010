import QtQuick

// The tuning the guitar is in: one button per standard (seven strings: A, A#, B, C, C#). Picking
// one saves it to the guitar's profile, so the tuner and FILM IT's check follow. It moves no
// sound. If the rig's pitch shifter is on (tone.csv's `*` row), a yellow chip says by how much
// and clicking it turns the shifter off (that restarts the rig, so it pulses meanwhile).
Row {
    id: picker
    required property var tuning  // rig.guitars.tuning: {st, name, tuning, strings, choices}
    required property var pitch  // rig.status.pitch: the shifter, {st, name, phase, detail}
    required property var c
    required property real u
    required property string fontFamily
    property bool showLabel: true
    readonly property bool busy: !!pitch && pitch.phase === "applying"
    readonly property bool shifted: !!pitch && pitch.st !== 0
    signal picked(int st)
    signal shiftOff()

    spacing: 6 * u

    Text {
        visible: picker.showLabel
        anchors.verticalCenter: parent.verticalCenter
        rightPadding: 4 * picker.u
        text: "TUNING"
        color: picker.c.dark_foreground
        font { family: picker.fontFamily; pixelSize: 13 * picker.u; bold: true; letterSpacing: 2 * picker.u }
    }

    Text {  // a tuning that isn't one of the standards (drop D…): say what it is
        visible: !!picker.tuning && picker.tuning.st == null
        anchors.verticalCenter: parent.verticalCenter
        rightPadding: 4 * picker.u
        text: picker.tuning ? picker.tuning.name : ""
        color: picker.c.accent
        font { family: picker.fontFamily; pixelSize: 14 * picker.u; bold: true }
    }

    Repeater {
        model: picker.tuning ? picker.tuning.choices : []
        Rectangle {
            id: chip
            readonly property bool current: picker.tuning.st === modelData.st
            readonly property color hue: picker.c.accent
            width: Math.max(label.implicitWidth + 18 * picker.u, 40 * picker.u)
            height: label.implicitHeight + 12 * picker.u
            radius: 8 * picker.u
            color: current ? Qt.rgba(hue.r, hue.g, hue.b, 0.25)
                           : hit.containsMouse ? picker.c.lighter_background : "transparent"
            border.width: Math.max(1, (current ? 2 : 1) * picker.u)
            border.color: current ? hue : picker.c.selection

            Text {
                id: label
                anchors.centerIn: parent
                text: modelData.note
                color: chip.current ? picker.c.bright_foreground : picker.c.foreground
                font { family: picker.fontFamily; pixelSize: 16 * picker.u; bold: chip.current }
            }
            MouseArea {
                id: hit
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: picker.picked(modelData.st)
            }
        }
    }

    Rectangle {  // the pitch shifter is on (or going off): click to turn it off
        id: shift
        visible: picker.shifted || picker.busy
        readonly property color hue: picker.c.yellow
        width: shiftLabel.implicitWidth + 18 * picker.u
        height: shiftLabel.implicitHeight + 12 * picker.u
        radius: 8 * picker.u
        color: Qt.rgba(hue.r, hue.g, hue.b, shiftHit.containsMouse && !picker.busy ? 0.35 : 0.2)
        border.width: Math.max(1, 2 * picker.u)
        border.color: hue
        property real pulse: 1
        opacity: picker.busy ? pulse : 1

        SequentialAnimation on pulse {
            running: picker.busy
            loops: Animation.Infinite
            alwaysRunToEnd: true
            NumberAnimation { to: 0.35; duration: 450 }
            NumberAnimation { to: 1; duration: 450 }
        }

        Text {
            id: shiftLabel
            anchors.centerIn: parent
            text: picker.busy ? "shifter…" : picker.pitch ? "shift " + (picker.pitch.st > 0 ? "+" : "") + picker.pitch.st + "  ✕" : ""
            color: picker.c.bright_foreground
            font { family: picker.fontFamily; pixelSize: 14 * picker.u; bold: true }
        }
        MouseArea {
            id: shiftHit
            anchors.fill: parent
            hoverEnabled: true
            enabled: !picker.busy
            cursorShape: Qt.PointingHandCursor
            onClicked: picker.shiftOff()
        }
    }
}
