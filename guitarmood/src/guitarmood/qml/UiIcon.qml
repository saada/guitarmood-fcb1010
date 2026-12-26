import QtQuick
import QtQuick.Shapes
import "icons.js" as Icons

// A drawn icon by name (D119, for D93's kit), instead of emoji and font glyphs that look different on every machine.
//   UiIcon { name: "gear"; size: Ui.bodyLarge; color: Ui.c.accent }
// names: gear search close check warn star star-empty play pause stop restart back menu note lock bolt trophy metronome
//        zoom-in zoom-out camera guitar pedal mic flame arrow-left arrow-right arrow-up arrow-down
//        and: record plus minus clock phone sliders
// The drawings are icons.js, vectors on a 24 px grid in one stroke weight: crisp at any size, tinted by `color`,
// geometry on the GPU that costs nothing while it rests. An unknown name draws nothing (`known` is false).
Item {
    id: root
    property string name: ""
    property real size: Ui.bodyLarge
    property color color: Ui.c.foreground
    property real weight: 2            // the stroke, on the 24 px grid
    readonly property bool known: Icons.nameOf(name) !== ""
    readonly property string drawn: Icons.nameOf(name)
    implicitWidth: size; implicitHeight: size

    // Qt's software renderer (offscreen renders) draws a Shape outside a list's clip: there, the same drawing as an image
    readonly property bool soft: GraphicsInfo.api === GraphicsInfo.Software
    Image {
        visible: root.soft && root.known
        anchors.centerIn: parent
        width: Math.min(root.width, root.height); height: width
        sourceSize: Qt.size(Math.max(1, Math.ceil(width)), Math.max(1, Math.ceil(width)))
        source: visible ? "data:image/svg+xml;utf8," + encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
            + path(Icons.line(root.drawn), 'fill="none" stroke="' + root.hex + '" stroke-width="' + root.weight + '" stroke-linecap="round" stroke-linejoin="round"')
            + path(Icons.solid(root.drawn), 'fill="' + root.hex + '"') + '</svg>') : ""
        function path(d, how) { return d ? '<path ' + how + ' d="' + d + '"/>' : "" }
        opacity: root.color.a
    }
    readonly property string hex: "#" + [color.r, color.g, color.b].map(v => ("0" + Math.round(v * 255).toString(16)).slice(-2)).join("")

    Shape {
        readonly property real k: Math.min(root.width, root.height) / 24
        visible: root.known && !root.soft
        width: 24; height: 24
        x: (root.width - 24 * k) / 2; y: (root.height - 24 * k) / 2
        scale: k
        transformOrigin: Item.TopLeft
        preferredRendererType: Shape.CurveRenderer
        ShapePath {
            strokeColor: root.color; strokeWidth: root.weight
            fillColor: "transparent"
            capStyle: ShapePath.RoundCap; joinStyle: ShapePath.RoundJoin
            PathSvg { path: Icons.line(root.drawn) }
        }
        ShapePath {
            strokeColor: "transparent"; strokeWidth: -1
            fillColor: root.color
            fillRule: ShapePath.WindingFill
            PathSvg { path: Icons.solid(root.drawn) }
        }
    }
}
