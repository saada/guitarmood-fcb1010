import QtQuick
import QtQuick.Layouts

// One FCB1010 footswitch: number, what it does in this bank, and whether it is on.
// It adapts to the size it's given (D93): the record's sleeve only when there's room for it, the
// detail line under a roomy name, one line of name on a cramped tile; text elides, never spills.
Rectangle {
    id: tile
    property var s: ({})
    property real u: 1  // unused since D93 (Ui's tokens); kept so an old caller still loads
    property color hue: Ui.c.accent
    readonly property var c: Ui.c
    readonly property bool on: s.on === true
    readonly property bool known: s.known !== false
    readonly property bool empty: s.kind === "empty"
    readonly property bool isScene: s.kind === "scene" || s.kind === "song"
    readonly property bool cramped: height < Ui.dp(96) || width < Ui.dp(104)
    readonly property bool roomy: height >= Ui.dp(200) && width >= Ui.dp(130)
    readonly property bool sleeved: roomy && !!s.cover

    radius: Ui.radiusM
    signal clicked()
    scale: hit.pressed ? 0.97 : 1
    Behavior on scale { NumberAnimation { duration: 80 } }

    MouseArea {
        id: hit
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: tile.clicked()
    }
    Rectangle {  // hover sheen
        anchors.fill: parent
        radius: parent.radius
        color: tile.c.foreground
        opacity: hit.containsMouse ? 0.06 : 0
    }
    // Pressed (from the pedal or the screen): a flash in the switch's colour. `pulse` is the rig's
    // press counter, so every press flashes the switch it landed on, even the same one twice.
    property int pulse: 0
    onPulseChanged: if (s.last) flash.restart()
    Rectangle {
        id: glare
        anchors.fill: parent
        radius: parent.radius
        color: tile.hue
        opacity: 0
        z: 2
        NumberAnimation on opacity { id: flash; running: false; from: 0.45; to: 0; duration: 420; easing.type: Easing.OutCubic }
    }

    gradient: Gradient {
        GradientStop { position: 0; color: tile.on ? Qt.rgba(tile.hue.r, tile.hue.g, tile.hue.b, 0.30) : tile.c.lighter_background }
        GradientStop { position: 1; color: tile.on ? Qt.rgba(tile.hue.r, tile.hue.g, tile.hue.b, 0.08) : tile.c.dark_background }
    }
    Rectangle {  // lit: a bar along the bottom edge, like a lit stomp's LED strip
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: Ui.gapS; bottomMargin: Ui.gapXs }
        height: Math.max(3, Ui.dp(4))
        radius: height / 2
        color: tile.hue
        opacity: tile.on ? 0.9 : 0
        Behavior on opacity { NumberAnimation { duration: 160 } }
    }
    border.width: on ? Math.max(2, 2 * Ui.line) : Ui.line
    border.color: on ? hue : (known ? c.selection : c.muted)
    opacity: empty ? (hit.containsMouse ? 0.9 : 0.35) : 1  // an empty switch offers a new preset (VIBE)

    ColumnLayout {
        anchors { fill: parent; margins: tile.cramped ? Ui.gapS : Ui.gapM; bottomMargin: (tile.cramped ? Ui.gapS : Ui.gapM) + Ui.gapXs }
        spacing: Ui.gapXs

        RowLayout {  // the footswitch's number, like the silkscreen on the board, and its LED
            Layout.fillWidth: true
            spacing: Ui.gapXs
            UiText {
                Layout.fillWidth: true
                role: "label"
                text: "SW" + tile.s.sw
                color: tile.on ? tile.hue : tile.c.dark_foreground
            }
            Rectangle {  // LED: lit = on; hollow = the rig can't know until the next press
                Layout.preferredWidth: Math.max(10, Ui.dp(14)); Layout.preferredHeight: Layout.preferredWidth
                radius: width / 2
                color: tile.on ? tile.hue : "transparent"
                border.width: Math.max(1, 2 * Ui.line)
                border.color: tile.on ? tile.hue : tile.c.muted
                Rectangle {  // glow
                    anchors.centerIn: parent
                    visible: tile.on
                    width: parent.width * 2.2; height: width; radius: width / 2
                    color: Qt.rgba(tile.hue.r, tile.hue.g, tile.hue.b, 0.25)
                    z: -1
                }
                Text {
                    anchors.centerIn: parent
                    visible: !tile.known
                    text: "?"
                    color: tile.c.muted
                    font { family: Ui.font; pixelSize: Ui.minFont; bold: true }
                }
            }
        }
        Item {  // the record's sleeve, in the room above the name
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: tile.sleeved
            Rectangle {
                readonly property real side: Math.min(parent.width, parent.height)
                anchors.centerIn: parent
                width: side; height: side
                color: "#000"
                radius: Ui.radiusS * 0.7
                border.width: tile.on ? 2 * Ui.line : Ui.line
                border.color: tile.on ? tile.hue : Qt.rgba(0, 0, 0, 0.6)
                opacity: tile.on ? 1 : 0.82
                Behavior on opacity { NumberAnimation { duration: 160 } }
                Image {
                    anchors { fill: parent; margins: parent.border.width }
                    source: tile.s.cover || ""
                    fillMode: Image.PreserveAspectCrop
                    asynchronous: true; smooth: true; mipmap: true
                    sourceSize.width: 512
                }
            }
        }
        Item { Layout.fillHeight: true; visible: !tile.sleeved }  // no sleeve: the name sits at the bottom
        UiText {
            Layout.fillWidth: true
            text: tile.empty && hit.containsMouse ? "+ New preset" : tile.s.label || ""
            color: tile.on ? tile.c.bright_foreground : (tile.known ? tile.c.foreground : tile.c.dark_foreground)
            font.pixelSize: tile.cramped ? Ui.body : tile.roomy ? Ui.px(24) : Ui.title  // one size on every tile, every bank
            font.bold: true
            wrapMode: Text.WordWrap
            maximumLineCount: tile.cramped ? 1 : 2
            lineHeight: 0.95
        }
        UiText {
            Layout.fillWidth: true
            visible: !tile.cramped && text.length > 0
            text: tile.empty && hit.containsMouse ? "✦ describe it to VIBE" : tile.s.detail || ""
            color: tile.on ? tile.hue : tile.c.dark_foreground
            font.pixelSize: tile.roomy ? Ui.body : Ui.caption
            wrapMode: Text.WordWrap
            maximumLineCount: tile.roomy ? 2 : 1
        }
    }
}
