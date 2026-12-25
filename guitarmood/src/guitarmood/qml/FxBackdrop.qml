import QtQuick
// The stage behind a screen (D119): depth and light in the screen's hue, quiet enough that text on it keeps its contrast.
//   FxBackdrop { anchors.fill: parent; hue: Ui.c.cyan; energy: 0.4 }     energy 0..1: how lit it is (a combo raises it)
Rectangle {
    property color hue: Ui.c.accent
    property real energy: 0
    color: "transparent"
}
