import QtQuick

// The keys, as a footer line (D93): whole hints, most important first, as many as fit; the rest
// give way (never a hint cut mid-word). hints: [{k: "1–0", t: "switches"}, …].
//
//   UiKeyHints {
//       Layout.fillWidth: true
//       alignRight: true
//       hints: [{ k: "1–0", t: "switches" }, { k: "/", t: "search" }, { k: "Esc", t: "close" }]
//   }
Item {
    id: keys
    property var hints: []
    property bool alignRight: false
    readonly property int shown: {
        let x = 0, n = 0
        for (let i = 0; i < hints.length; i++) {
            const w = bold.advanceWidth(hints[i].k) + Ui.gapXs + plain.advanceWidth(hints[i].t) + 2
            const next = x + (n > 0 ? Ui.gapM : 0) + w
            if (next > width + 0.5) break
            x = next; n++
        }
        return n
    }
    implicitHeight: Math.max(bold.height, plain.height)

    FontMetrics { id: bold; font { family: Ui.font; pixelSize: Ui.caption; bold: true } }
    FontMetrics { id: plain; font { family: Ui.font; pixelSize: Ui.caption } }

    Row {
        anchors.verticalCenter: parent.verticalCenter
        x: keys.alignRight ? keys.width - width : 0
        spacing: Ui.gapM
        Repeater {
            model: keys.hints.slice(0, keys.shown)
            Row {
                required property var modelData
                spacing: Ui.gapXs
                Text { text: modelData.k; color: Ui.c.light_foreground; font { family: Ui.font; pixelSize: Ui.caption; bold: true } }
                Text { text: modelData.t; color: Ui.c.dark_foreground; font { family: Ui.font; pixelSize: Ui.caption } }
            }
        }
    }
}
