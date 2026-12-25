import QtQuick

// The guitar that's plugged in, next to TUNING: its name and voice, or "not matched" (the exception worth a word).
// Click (or G) opens the guitar panel.
Rectangle {
    id: chip
    required property var guitars  // rig.guitars
    required property var c
    required property real u
    required property string fontFamily
    property bool showLabel: true   // unused since D119 (the drawing says what it is); ModeBar still passes it
    signal clicked()

    readonly property var cur: guitars ? guitars.current : null
    readonly property bool listening: !!guitars && !!guitars.calibration && guitars.calibration.phase === "listening"
    readonly property bool unmatched: !!cur && !cur.calibrated && !cur.reference
    readonly property color hue: listening ? c.red : unmatched ? c.yellow : c.foreground

    implicitWidth: row.implicitWidth + 22 * u
    implicitHeight: Math.max(Ui.minTouch, row.implicitHeight + 12 * u)  // never under the touch minimum (D93)
    radius: Ui.radiusS
    color: Qt.alpha(Ui.c.foreground, hit.pressed ? 0.22 : hit.containsMouse ? 0.17 : 0.08)  // the plate UiButton has, no line

    Row {
        id: row
        anchors.centerIn: parent
        spacing: 8 * chip.u
        GuitarArt {  // the plugged-in guitar, on its side
            id: art
            anchors.verticalCenter: parent.verticalCenter
            width: 74 * chip.u; height: 24 * chip.u
            horizontal: true
            look: chip.cur && chip.cur.look ? chip.cur.look : ({})
            image: chip.cur && chip.cur.image ? chip.cur.image : ""
            FxEnter { id: arrive; from: "left" }
        }
        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: chip.cur && chip.cur.name ? chip.cur.name.replace(/^(Sterling|Strandberg) /, "") : "—"
            color: chip.c.bright_foreground
            font { family: chip.fontFamily; pixelSize: 16 * chip.u; bold: true }
        }
        Text {  // the voice it's on, or what it needs
            anchors.verticalCenter: parent.verticalCenter
            visible: text !== ""
            text: chip.listening ? "listening" : chip.unmatched ? "not matched"
                  : chip.cur && chip.cur.voices && chip.cur.voices.length > 1 ? (chip.cur.voices.find(v => v.id === chip.cur.voice) || {}).name || "" : ""
            color: chip.listening || chip.unmatched ? chip.hue : chip.c.foreground
            font { family: chip.fontFamily; pixelSize: Math.max(Ui.minFont, 13 * chip.u); bold: chip.listening }
        }
    }
    readonly property string picked: cur && cur.id ? cur.id : ""
    onPickedChanged: if (visible) arrive.play()
    MouseArea {
        id: hit
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: chip.clicked()
    }
}
