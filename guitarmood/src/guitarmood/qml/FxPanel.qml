import QtQuick
// The game's panel (D119): one frame for cards, HUD boxes and menu tiles. Content goes inside as children.
//   FxPanel { hue: Ui.c.yellow; selected: true; hot: hovered; Column { … } }
Rectangle {
    property color hue: Ui.c.accent
    property bool selected: false   // the one chosen: lit in its hue
    property bool hot: false        // hovered or focused
    radius: Ui.radiusM
    color: selected ? Qt.tint(Ui.c.darker_background, Qt.alpha(hue, 0.18)) : hot ? Ui.c.lighter_background : Ui.c.darker_background
    border.width: selected ? 2 * Ui.line : Ui.line
    border.color: selected ? hue : Ui.c.selection
}
