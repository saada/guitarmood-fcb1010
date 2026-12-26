import QtQuick
import QtQuick.Effects

// The game's panel (D119): one frame for cards, HUD boxes and menu tiles. Content goes inside as children.
//   FxPanel { hue: Ui.c.yellow; selected: true; hot: hovered; Column { … } }
// What's chosen glows in its hue; what's under the pointer or has the focus lights up; pressed, it goes in a little.
// At rest it has no border: its fill is its edge, so panels never nest boxes.
// The panel never moves on hover, so it can't slide out from under the pointer.
Rectangle {
    id: root
    property color hue: Ui.c.accent
    property bool selected: false   // the one chosen: lit in its hue
    property bool hot: false        // hovered or focused
    property bool pressed: false
    radius: Ui.radiusM
    color: selected ? Qt.tint(Ui.c.darker_background, Qt.alpha(hue, 0.18)) : hot ? Ui.c.lighter_background : Ui.c.darker_background
    border.width: selected ? 2 * Ui.line : Ui.line
    border.color: selected ? hue : hot ? Qt.tint(Ui.c.selection, Qt.alpha(hue, 0.55)) : "transparent"
    scale: pressed ? 0.98 : 1
    Behavior on color { enabled: Fx.on; ColorAnimation { duration: Fx.tap } }
    Behavior on border.color { enabled: Fx.on; ColorAnimation { duration: Fx.tap } }
    Behavior on scale { enabled: Fx.on; NumberAnimation { duration: Fx.tap; easing.type: Fx.out } }

    RectangularShadow {  // its light on what's around it
        z: -1
        anchors.fill: parent
        visible: opacity > 0
        opacity: root.selected ? 0.42 : 0
        radius: root.radius
        blur: Ui.dp(18)
        color: root.hue
        Behavior on opacity { enabled: Fx.on; NumberAnimation { duration: Fx.quick; easing.type: Fx.out } }
    }
}
