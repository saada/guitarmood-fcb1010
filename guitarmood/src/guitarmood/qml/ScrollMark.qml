import QtQuick

// A thin scroll bar for any Flickable or ListView: shown only while there is more than fits, and
// click or drag it to scroll. Place it beside the view (in the panel's margin), not over it.
Item {
    id: mark
    required property Flickable flick
    property real u: 1
    property color color: "#888"
    readonly property real ratio: flick ? flick.visibleArea.heightRatio : 1
    visible: !!flick && flick.contentHeight > flick.height + 1
    width: Math.max(8, 12 * u)

    Rectangle {  // the thumb
        readonly property real room: Math.max(0, mark.height - height)
        anchors.horizontalCenter: parent.horizontalCenter
        width: Math.max(3, 4 * mark.u)
        radius: width / 2
        height: Math.max(width * 5, mark.ratio * mark.height)
        y: mark.ratio < 1 ? Math.max(0, Math.min(room, mark.flick.visibleArea.yPosition / (1 - mark.ratio) * room)) : 0
        color: mark.color
        opacity: hit.pressed || hit.containsMouse ? 0.95 : 0.6
    }
    MouseArea {
        id: hit
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        function seek(py) {
            var f = mark.flick, span = f.contentHeight - f.height
            f.contentY = f.originY + Math.max(0, Math.min(span, py / Math.max(1, height) * span))
        }
        onPressed: m => seek(m.y)
        onPositionChanged: m => { if (pressed) seek(m.y) }
    }
}
