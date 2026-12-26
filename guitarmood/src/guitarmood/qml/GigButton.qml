import QtQuick

// GIG's big button (D119): the one thing to press on a screen (Play, Resume, Play again) as a solid slab in its hue, or a
// quiet one beside it (`solid: false`, no frame until it's pointed at). A view has one solid button. The press answers in
// Fx.tap. The pedal's way to it is on the foot strip, so it isn't repeated here.
//   GigButton { text: "Play"; icon: "play"; onClicked: gig.start() }
Item {
    id: btn
    property string text: ""
    property string icon: ""      // a UiIcon's name
    property color hue: Ui.c.orange
    property bool solid: true
    readonly property int px: Math.round(Math.max(Ui.bodyLarge, Math.min(Ui.stage * 0.55, height * 0.46)))
    property var audit: "action"  // the audit checks it's on screen
    readonly property color ink: solid ? (0.299 * hue.r + 0.587 * hue.g + 0.114 * hue.b > 0.5 ? "#101014" : "#ffffff") : Ui.c.light_foreground
    signal clicked()

    implicitHeight: Math.round(Math.max(Ui.touchLarge, Math.min(Ui.dp(64), Ui.stage * 0.85)))
    implicitWidth: row.implicitWidth + 2 * Ui.gapL
    opacity: enabled ? 1 : 0.55
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: text
    Accessible.onPressAction: btn.clicked()
    Keys.onReturnPressed: btn.clicked()
    Keys.onSpacePressed: btn.clicked()

    Rectangle {
        anchors.fill: parent
        radius: Ui.radiusM
        color: btn.solid ? (hit.containsMouse && btn.enabled ? Qt.lighter(btn.hue, 1.1) : btn.hue)
             : hit.containsMouse ? Ui.c.lighter_background : Ui.c.dark_background
        border.width: btn.activeFocus ? Math.max(3, 3 * Ui.line) : 0
        border.color: Ui.c.bright_foreground
        scale: hit.pressed ? 0.97 : 1
        Behavior on scale { enabled: Fx.on; NumberAnimation { duration: Fx.tap; easing.type: Fx.out } }
        Row {
            id: row
            anchors.centerIn: parent
            spacing: Ui.gapS
            UiIcon { visible: btn.icon !== ""; anchors.verticalCenter: parent.verticalCenter; name: btn.icon; size: btn.px; color: btn.ink }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                width: Math.min(implicitWidth, Math.max(1, btn.width - 2 * Ui.gapS - (btn.icon !== "" ? btn.px + Ui.gapS : 0)))
                text: btn.text
                elide: Text.ElideRight
                color: btn.ink
                font { family: Ui.font; pixelSize: btn.px; bold: true }
            }
        }
    }
    MouseArea { id: hit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: btn.clicked() }
}
