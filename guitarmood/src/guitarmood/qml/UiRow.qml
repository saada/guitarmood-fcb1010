import QtQuick
import QtQuick.Layouts

// A row that becomes a column when it's too narrow (D93): side by side from stackBelow up, one
// under the other below it (default: on a narrow window, Ui.narrow).
//
//   UiRow {
//       Layout.fillWidth: true
//       stackBelow: 900                      // logical px of the row's own width
//       Preview { Layout.fillWidth: true }   // children: Layout.fillWidth, as in a RowLayout
//       Details { Layout.fillWidth: true }
//   }
GridLayout {
    id: row
    property real stackBelow: 0
    readonly property bool stacked: stackBelow > 0 ? width < stackBelow : Ui.narrow
    readonly property int count: {
        let n = 0
        for (let i = 0; i < children.length; i++)
            if (children[i].visible && !(children[i] instanceof Repeater)) n++
        return n
    }
    columns: stacked ? 1 : Math.max(1, count)
    columnSpacing: Ui.gapM
    rowSpacing: Ui.gapM
}
