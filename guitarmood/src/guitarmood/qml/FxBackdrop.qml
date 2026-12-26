import QtQuick
import QtQuick.Shapes

// The stage behind a screen (D119): depth and light in the screen's hue, quiet enough that text on it keeps its contrast.
//   FxBackdrop { anchors.fill: parent; hue: Ui.c.cyan; energy: 0.4 }     energy 0..1: how lit it is (a combo raises it)
// A lamp over the stage and its light on the floor: two gradients that stand still, so it costs one flat fill a frame and
// repaints only when hue or energy change. No shader over the window, no blur, no drift.
Rectangle {
    id: root
    property color hue: Ui.c.accent
    property real energy: 0
    readonly property real lit: Math.max(0, Math.min(1, energy))
    color: "transparent"

    Item {
        anchors.fill: parent
        opacity: 0.55 + 0.45 * root.lit
        Behavior on opacity { enabled: Fx.on; NumberAnimation { duration: Fx.swap; easing.type: Fx.out } }

        Shape {  // the lamp: a wide pool of light from the top edge
            id: lamp
            width: 100; height: 100
            transform: Scale { xScale: root.width / 100; yScale: root.height * 0.8 / 100 }
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
                strokeColor: "transparent"; strokeWidth: -1
                fillGradient: RadialGradient {
                    centerX: 50; centerY: 0; focalX: 50; focalY: 0; centerRadius: 62
                    GradientStop { position: 0; color: Qt.alpha(root.hue, 0.20) }
                    GradientStop { position: 0.45; color: Qt.alpha(root.hue, 0.08) }
                    GradientStop { position: 1; color: Qt.alpha(root.hue, 0) }
                }
                PathRectangle { width: 100; height: 100 }
            }
        }
        Rectangle {  // the floor
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
            height: parent.height * 0.3
            gradient: Gradient {
                GradientStop { position: 0; color: Qt.alpha(root.hue, 0) }
                GradientStop { position: 1; color: Qt.alpha(root.hue, 0.08) }
            }
        }
    }
}
