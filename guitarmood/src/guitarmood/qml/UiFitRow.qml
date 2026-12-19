import QtQuick

// A row that shows its children in order while they fit its width and hides the rest, whole (D93):
// nothing is ever cut in half or pushed outside. `hidden` says how many didn't fit (say "+N").
//
//   UiFitRow {
//       Layout.fillWidth: true
//       Repeater { model: chain; delegate: UiChip { text: modelData.name } }
//   }
//
// It sets its children's `visible`, so a child must not bind `visible` itself: give the row a
// filtered model instead. alignRight: true packs them against the right edge (a footer).
Item {
    id: fit
    default property alias items: row.data
    property alias spacing: row.spacing
    property bool alignRight: false
    property int hidden: 0
    implicitHeight: row.implicitHeight
    implicitWidth: row.implicitWidth

    function relayout() {
        let x = 0, gone = 0, stop = false
        for (let i = 0; i < row.children.length; i++) {
            const ch = row.children[i]
            if (ch instanceof Repeater) continue
            const w = ch.implicitWidth > 0 ? ch.implicitWidth : ch.width
            const next = x + (x > 0 ? row.spacing : 0) + w
            if (!stop && next <= fit.width + 0.5) { ch.visible = true; x = next }
            else { stop = true; ch.visible = false; gone++ }
        }
        hidden = gone
    }
    onWidthChanged: relayout()
    Component.onCompleted: relayout()
    Timer { id: again; interval: 0; onTriggered: fit.relayout() }

    Row {
        id: row
        anchors.verticalCenter: parent.verticalCenter
        x: fit.alignRight ? fit.width - width : 0
        spacing: Ui.gapS
        onChildrenChanged: again.restart()
        onImplicitWidthChanged: again.restart()
    }
}
