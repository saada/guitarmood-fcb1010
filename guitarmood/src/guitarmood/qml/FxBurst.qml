import QtQuick
// Sparks from a point (D119). Fire and forget; draws nothing between bursts; does nothing when Fx.off.
//   FxBurst { id: sparks; anchors.fill: parent }   sparks.burst(x, y, Ui.c.green, 14)
Item {
    id: root
    enabled: false
    property int most: 120   // sparks alive at once, at most
    function burst(x, y, hue, n) {}
}
