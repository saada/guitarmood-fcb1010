import QtQuick

// A song's picture (D119): its record's cover when this machine has one, else a poster drawn from the song's own name: a lamp,
// seven strings and a run of notes, always the same for the same song, in one of the theme's hues.
//   GigArt { width: 200; height: 200; name: card.title; cover: card.cover || "" }
Rectangle {
    id: art
    property string name: ""
    property string cover: ""
    readonly property int seed: { let h = 7; for (let i = 0; i < name.length; i++) h = (h * 31 + name.charCodeAt(i)) % 99991; return h }
    readonly property var hues: [Ui.c.orange, Ui.c.cyan, Ui.c.magenta, Ui.c.green, Ui.c.accent, Ui.c.red, Ui.c.yellow]
    readonly property color hue: hues[seed % hues.length]
    readonly property bool drawn: photo.status !== Image.Ready
    function pick(i, n) { return Math.floor((((seed * (i + 3) * 7919) % 10007) / 10007) * n) }
    clip: true
    radius: Ui.radiusS
    color: Qt.tint(Ui.c.darker_background, Qt.alpha(hue, 0.30))
    Accessible.ignored: true

    Item {
        anchors.fill: parent
        visible: art.drawn
        Rectangle {  // the lamp
            readonly property real d: art.width * 0.78
            x: art.width * (0.12 + 0.12 * art.pick(1, 4)); y: -d * 0.18
            width: d; height: d; radius: d / 2
            color: Qt.alpha(art.hue, 0.75)
        }
        Repeater {  // the strings, thin to thick
            model: 7
            Rectangle {
                required property int index
                y: art.height * (0.42 + 0.08 * index) - height / 2
                width: art.width; height: Math.max(1, art.height * (0.004 + 0.0022 * index))
                color: Qt.alpha(Ui.c.background, 0.9)
            }
        }
        Repeater {  // the song's run
            model: 6
            Rectangle {
                required property int index
                width: art.width * 0.105; height: art.height * 0.066
                radius: height * 0.35
                x: art.width * (0.07 + 0.15 * index); y: art.height * (0.42 + 0.08 * art.pick(index + 2, 7)) - height / 2
                color: Ui.c.bright_foreground
            }
        }
    }
    Image {
        id: photo
        anchors.fill: parent
        source: art.cover
        sourceSize.width: 640
        fillMode: Image.PreserveAspectCrop
        asynchronous: true; smooth: true; mipmap: true
        visible: status === Image.Ready
    }
}
