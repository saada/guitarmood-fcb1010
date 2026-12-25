import QtQuick

// GIG's big button (D119): the one thing to press on a screen (PLAY, RESUME, AGAIN) as a solid slab in its hue, or a quieter
// one beside it (`solid: false`). The press answers in Fx.tap; `beckon` lets a ring breathe out of it now and then while
// nothing plays (Fx.ambient).
//   GigButton { text: "PLAY"; icon: "play"; hint: "SW1"; hue: Ui.c.orange; beckon: true; onClicked: gig.start() }
Item {
    id: btn
    property string text: ""
    property string icon: ""      // a UiIcon's name
    property string hint: ""      // the pedal switch that does it
    property color hue: Ui.c.orange
    property bool solid: true
    property bool beckon: false
    property int px: Math.round(Math.max(Ui.title, Math.min(Ui.stage * 0.62, height * 0.5)))
    property var audit: "action"  // the audit checks it's on screen
    readonly property color ink: solid ? (hue.hslLightness > 0.45 ? "#101014" : "#ffffff") : Ui.c.bright_foreground
    signal clicked()

    implicitHeight: Math.round(Math.max(Ui.touchLarge, Math.min(Ui.dp(72), Ui.stage * 0.95)))
    implicitWidth: row.implicitWidth + 2 * Ui.gapL
    opacity: enabled ? 1 : 0.55
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: text
    Accessible.onPressAction: btn.clicked()
    Keys.onReturnPressed: btn.clicked()
    Keys.onSpacePressed: btn.clicked()

    Rectangle {  // the ring that breathes out
        id: ring
        anchors.fill: parent
        radius: slab.radius
        color: "transparent"
        border { width: Math.max(2, 2 * Ui.line); color: btn.hue }
        opacity: 0
        visible: opacity > 0
        SequentialAnimation {
            running: btn.beckon && btn.enabled && btn.visible && Fx.ambient && Qt.application.state === Qt.ApplicationActive
            loops: Animation.Infinite
            onStopped: ring.opacity = 0
            PauseAnimation { duration: 2600 }
            ParallelAnimation {
                NumberAnimation { target: ring; property: "opacity"; from: 0.7; to: 0; duration: Fx.show; easing.type: Fx.out }
                NumberAnimation { target: ring; property: "scale"; from: 1; to: 1.06; duration: Fx.show; easing.type: Fx.out }
            }
        }
    }
    Rectangle {
        id: slab
        anchors.fill: parent
        radius: Ui.radiusM
        color: btn.solid ? (hit.containsMouse && btn.enabled ? Qt.lighter(btn.hue, 1.1) : btn.hue)
             : hit.containsMouse ? Ui.c.lighter_background : Ui.c.dark_background
        border.width: btn.activeFocus ? Math.max(3, 3 * Ui.line) : btn.solid ? 0 : Ui.line
        border.color: btn.activeFocus ? Ui.c.bright_foreground : Ui.c.selection
        scale: hit.pressed ? 0.97 : 1
        Behavior on scale { enabled: Fx.on; NumberAnimation { duration: Fx.tap; easing.type: Fx.out } }
        Row {
            id: row
            anchors.centerIn: parent
            spacing: Ui.gapS
            UiIcon { visible: btn.icon !== ""; anchors.verticalCenter: parent.verticalCenter; name: btn.icon; size: btn.px; color: btn.ink }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                width: Math.min(implicitWidth, btn.width - 2 * Ui.gapS - (btn.icon !== "" ? btn.px + Ui.gapS : 0) - (tag.visible ? tag.width + Ui.gapS : 0))
                text: btn.text
                elide: Text.ElideRight
                color: btn.ink
                font { family: Ui.font; pixelSize: btn.px; bold: true }
            }
            Text {
                id: tag
                visible: btn.hint !== "" && btn.width >= Ui.dp(150)
                anchors.verticalCenter: parent.verticalCenter
                text: btn.hint
                color: btn.solid ? btn.ink : Ui.c.foreground
                font { family: Ui.font; pixelSize: Ui.label; bold: true }
            }
        }
    }
    MouseArea { id: hit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: btn.clicked() }
}
