import QtQuick

// A panel's content, scrolling (wheel, drag or the bar) once the window is too short for it.
// Set contentHeight to the content's height; give the content width: parent.width. The bar sits
// barOffset px right of the content, in the panel's margin, so it never covers or reflows it.
Item {
    id: root
    property real u: 1
    property color barColor: "#888"
    property real barOffset: 12 * u
    property alias contentHeight: flick.contentHeight
    property alias contentY: flick.contentY
    readonly property alias flickable: flick
    readonly property bool scrolls: flick.contentHeight > flick.height + 1
    default property alias content: flick.flickableData

    Flickable {
        id: flick
        anchors.fill: parent
        anchors.bottomMargin: -2  // the clip reaches into the margin: a border on the last row stays whole
        clip: true
        contentWidth: width
        flickableDirection: Flickable.VerticalFlick
        boundsBehavior: Flickable.StopAtBounds
        interactive: root.scrolls
        onContentHeightChanged: if (contentY > Math.max(0, contentHeight - height)) contentY = Math.max(0, contentHeight - height)
        onHeightChanged: if (contentY > Math.max(0, contentHeight - height)) contentY = Math.max(0, contentHeight - height)
    }
    ScrollMark {
        flick: flick
        u: root.u
        color: root.barColor
        x: root.width + root.barOffset - width / 2
        height: root.height
    }
}
