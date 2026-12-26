import QtQuick

// A mini-game's own picture and hue (D119): NOTE HUNT is a neck with one note lit, POCKET the rings a click lands in,
// SHAPE SHIFTER a chord's shape. Drawn from Rectangles; it stands still and costs nothing at rest.
//   MiniGameArt { width: 160; height: 120; game: "hunt" }        hue: the game's (its card, its round, its end)
Item {
    id: art
    property string game: "hunt"
    readonly property color hue: game === "pocket" ? Ui.c.orange : game === "shapes" ? Ui.c.magenta : Ui.c.cyan
    property bool lit: true
    clip: true
    Accessible.ignored: true

    Rectangle { anchors.fill: parent; radius: Ui.radiusS; color: Qt.tint(Ui.c.darker_background, Qt.alpha(art.hue, art.lit ? 0.30 : 0.16)) }

    Item {  // ---- NOTE HUNT: the neck
        anchors.fill: parent
        visible: art.game === "hunt"
        Repeater {  // frets
            model: 5
            Rectangle { required property int index
                x: art.width * (0.1 + 0.2 * index); width: Math.max(1, Ui.line); height: art.height; color: Qt.alpha(Ui.c.foreground, 0.35) }
        }
        Repeater {  // strings
            model: 6
            Rectangle { required property int index
                y: art.height * (0.14 + 0.145 * index); width: art.width; height: Math.max(1, art.height * (0.008 + 0.004 * index)); color: Qt.alpha(Ui.c.foreground, 0.5) }
        }
        Rectangle {  // the note's light, then the note
            readonly property real d: Math.min(art.width, art.height) * 0.62
            x: art.width * 0.6 - d / 2; y: art.height * 0.43 - d / 2; width: d; height: d; radius: d / 2; color: Qt.alpha(art.hue, 0.32) }
        Rectangle {
            readonly property real d: Math.min(art.width, art.height) * 0.32
            x: art.width * 0.6 - d / 2; y: art.height * 0.43 - d / 2; width: d; height: d; radius: d / 2; color: Ui.c.bright_foreground }
    }
    Item {  // ---- POCKET: rings round the beat
        anchors.fill: parent
        visible: art.game === "pocket"
        Repeater {
            model: 4
            Rectangle {
                required property int index
                readonly property real d: Math.min(art.width, art.height) * (1.5 - 0.36 * index)
                anchors.centerIn: parent
                width: d; height: d; radius: d / 2
                color: index === 3 ? Ui.c.bright_foreground : Qt.alpha(art.hue, 0.10 + 0.14 * index)
            }
        }
    }
    Item {  // ---- SHAPE SHIFTER: a shape on the grid
        id: grid
        visible: art.game === "shapes"
        height: art.height * 0.8; width: Math.min(art.width * 0.8, height * 1.15)
        anchors.centerIn: parent
        Repeater { model: 4
            Rectangle { required property int index; x: grid.width * index / 3 - width / 2; width: Math.max(1, 2 * Ui.line); height: grid.height; color: Qt.alpha(Ui.c.foreground, 0.5) } }
        Repeater { model: 4
            Rectangle { required property int index; y: grid.height * index / 3 - height / 2; height: Math.max(1, Ui.line); width: grid.width; color: Qt.alpha(Ui.c.foreground, 0.35) } }
        Repeater { model: [[0, 1], [1, 2], [2, 2], [3, 0]]  // string, fret
            Rectangle {
                required property var modelData
                readonly property real d: grid.height * 0.27
                x: grid.width * modelData[0] / 3 - d / 2; y: grid.height * (modelData[1] + 0.5) / 3 - d / 2
                width: d; height: d; radius: d * 0.28
                color: Ui.c.bright_foreground
            } }
    }
}
