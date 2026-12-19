import QtQuick
import QtQuick.Layouts

// A vertical scrolling area (D93): put children in it as in a ColumnLayout (Layout.fillWidth etc.);
// it scrolls (wheel, drag, or the ScrollMark bar in its own right-hand lane) once they don't fit,
// and doesn't when they do. The lane is always reserved, so content never reflows as the bar comes.
//
//   UiScroll {
//       Layout.fillWidth: true; Layout.fillHeight: true
//       UiText { Layout.fillWidth: true; wrapMode: Text.WordWrap; text: help }
//       Repeater { model: rows; delegate: Card { Layout.fillWidth: true } }
//   }
//
// fill: true makes the body exactly as tall as the area and never scroll (children use
// Layout.fillHeight; bring your own ListView). UiModal uses that for its `scrollBody: false`.
// For a long list (hundreds of rows), use a ListView with a ScrollMark beside it instead.
Item {
    id: root
    default property alias content: body.data
    property alias spacing: body.spacing
    property bool fill: false
    property real gutter: Math.max(Ui.dp(14), 12)   // the bar's lane, right of the content
    property real bottomPadding: 2                    // a border on the last row stays whole
    readonly property alias flickable: flick
    readonly property alias body: body
    property alias contentY: flick.contentY
    readonly property bool scrolls: !fill && flick.contentHeight > flick.height + 1
    implicitHeight: fill ? 0 : body.implicitHeight + bottomPadding

    Flickable {
        id: flick
        anchors.fill: parent
        clip: true
        contentWidth: width
        contentHeight: root.fill ? height : body.implicitHeight + root.bottomPadding
        flickableDirection: Flickable.VerticalFlick
        boundsBehavior: Flickable.StopAtBounds
        interactive: root.scrolls
        onContentHeightChanged: if (contentY > Math.max(0, contentHeight - height)) contentY = Math.max(0, contentHeight - height)
        onHeightChanged: if (contentY > Math.max(0, contentHeight - height)) contentY = Math.max(0, contentHeight - height)
        ColumnLayout {
            id: body
            width: flick.width - root.gutter
            height: root.fill ? flick.height : implicitHeight
            spacing: Ui.gapM
        }
    }
    ScrollMark {
        flick: flick
        u: Ui.scale
        color: Ui.c.foreground
        x: root.width - root.gutter / 2 - width / 2
        height: root.height
    }
}
