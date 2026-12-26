import QtQuick

// GIG's five stars (D119): `stars` of them lit. On the end screen they land one by one: set `landed` (how many are down so
// far) and each one drops into its place as it's counted. Everywhere else they just stand (`landed` follows `stars`).
//   GigStars { stars: card.stars; size: Ui.title }
Row {
    id: row
    property int stars: 0
    property int landed: stars
    property real size: Ui.title
    property color hue: Ui.c.yellow
    property bool drop: false      // the ones that land come down with a pop
    function centre(i, item) { const s = rep.itemAt(i); return s ? s.mapToItem(item, s.width / 2, s.height / 2) : Qt.point(0, 0) }
    spacing: Math.round(size * 0.12)
    Accessible.role: Accessible.StaticText
    Accessible.name: stars + " stars of 5"
    Repeater {
        id: rep
        model: 5
        Item {
            id: slot
            required property int index
            readonly property bool lit: index < Math.min(row.stars, row.landed)
            width: row.size; height: row.size
            UiIcon { anchors.fill: parent; name: "star-empty"; size: row.size; color: Ui.c.muted; visible: !slot.lit || land.running }
            UiIcon {
                id: full
                anchors.fill: parent
                name: "star"; size: row.size; color: row.hue
                visible: slot.lit
            }
            onLitChanged: if (lit && row.drop && Fx.on) land.restart()
            ParallelAnimation {
                id: land
                NumberAnimation { target: full; property: "scale"; from: 2.1; to: 1; duration: Fx.swap; easing.type: Fx.pop }
                NumberAnimation { target: full; property: "opacity"; from: 0; to: 1; duration: Fx.tap }
                NumberAnimation { target: full; property: "rotation"; from: -40; to: 0; duration: Fx.swap; easing.type: Fx.out }
                onStopped: { full.scale = 1; full.opacity = 1; full.rotation = 0 }
            }
        }
    }
}
