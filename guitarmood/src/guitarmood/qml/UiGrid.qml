import QtQuick
import QtQuick.Layouts

// A grid that reflows (D93): as many columns as fit cells of at least minCell (at Ui.scale 1),
// up to maxColumns and never more than it has visible items, every column the same width and,
// by default, every row the same height (equal-height cards).
//
//   UiGrid {
//       Layout.fillWidth: true          // it needs a width from outside: fillWidth or anchors
//       minCell: 240; maxColumns: 3
//       Repeater { model: cards; delegate: Card { Layout.fillWidth: true; Layout.fillHeight: true } }
//   }
//
// Children: Layout.fillWidth: true (and Layout.fillHeight: true for equal heights).
GridLayout {
    id: grid
    property real minCell: 220
    property int maxColumns: 6
    property bool equalHeights: true
    readonly property int count: {
        let n = 0
        for (let i = 0; i < children.length; i++)
            if (children[i].visible && !(children[i] instanceof Repeater)) n++
        return n
    }
    columns: Math.max(1, Math.min(maxColumns, Math.max(1, count),
                                  Math.floor((width + columnSpacing) / (Ui.dp(minCell) + columnSpacing))))
    columnSpacing: Ui.gapM
    rowSpacing: Ui.gapM
    uniformCellWidths: true
    uniformCellHeights: equalHeights
}
