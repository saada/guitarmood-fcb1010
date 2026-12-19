import QtQuick

// A long list (D93): a ListView with the ScrollMark bar in its own right-hand lane (reserved, so rows
// never reflow when the bar appears). Use it for many rows; UiScroll for a page of mixed content.
//
//   UiList {
//       Layout.fillWidth: true; Layout.fillHeight: true      // in a UiModal with scrollBody: false
//       model: panel.rows
//       delegate: Rectangle { required property var modelData; width: ListView.view.width; … }
//   }
//
// Delegates: width: ListView.view.width (the lane is already taken off).
Item {
    id: root
    property alias model: list.model
    property alias delegate: list.delegate
    property alias spacing: list.spacing
    property alias header: list.header
    property alias footer: list.footer
    readonly property alias view: list
    property real gutter: Math.max(Ui.dp(14), 12)
    implicitHeight: list.contentHeight

    ListView {
        id: list
        anchors { fill: parent; rightMargin: root.gutter }
        clip: true
        spacing: Ui.gapS
        boundsBehavior: Flickable.StopAtBounds
    }
    ScrollMark {
        flick: list
        u: Ui.scale
        color: Ui.c.foreground
        x: root.width - root.gutter / 2 - width / 2
        height: root.height
    }
}
