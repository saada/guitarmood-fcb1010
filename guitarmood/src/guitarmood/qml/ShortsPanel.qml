import QtQuick
import QtQuick.Layouts

// SHORTS: the Section library (practice.py). Click a Section to practice it next, pick the song or
// its Backing (the guitar removed). On the pedal, bank 9: SW1 practice, SW2/SW3 speed, SW4 Take,
// SW5 = the next Section whenever no Take is waiting to be kept or discarded.
Rectangle {
    id: panel
    required property var c
    required property real u
    required property string fontFamily
    readonly property var s: rig.shorts
    readonly property var sections: s && s.sections ? s.sections : []
    readonly property string hear: s && s.hear ? s.hear : "song"
    signal close()
    signal openStudio()
    signal openCameras()

    color: Qt.rgba(c.darker_background.r, c.darker_background.g, c.darker_background.b, 0.92)
    MouseArea { anchors.fill: parent; onClicked: panel.close() }

    function secs(x) { return x >= 60 ? Math.floor(x / 60) + ":" + String(Math.round(x % 60)).padStart(2, "0") : Math.round(x) + " s" }

    component Btn: Rectangle {
        id: btn
        property string text
        property color hue: panel.c.accent
        property bool primary: false
        signal hit()
        implicitWidth: label.implicitWidth + 30 * panel.u
        implicitHeight: label.implicitHeight + 16 * panel.u
        radius: 8 * panel.u
        color: primary ? Qt.rgba(hue.r, hue.g, hue.b, area.containsMouse ? 0.38 : 0.24) : area.containsMouse ? panel.c.lighter_background : "transparent"
        border.width: Math.max(1, panel.u)
        border.color: hue
        Text { id: label; anchors.centerIn: parent; text: btn.text; color: btn.primary ? panel.c.bright_foreground : panel.c.foreground
               font { family: panel.fontFamily; pixelSize: 16 * panel.u; bold: true; letterSpacing: 1 * panel.u } }
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: btn.hit() }
    }

    Rectangle {
        anchors.centerIn: parent
        width: Math.min(parent.width - 40 * panel.u, 760 * panel.u)
        height: Math.min(parent.height - 40 * panel.u, col.implicitHeight + 48 * panel.u)
        radius: 16 * panel.u
        color: panel.c.background
        border.width: Math.max(1, 2 * panel.u)
        border.color: panel.c.cyan
        MouseArea { anchors.fill: parent }

        ColumnLayout {
            id: col
            anchors { fill: parent; margins: 24 * panel.u }
            spacing: 16 * panel.u

            RowLayout {
                Layout.fillWidth: true
                spacing: 12 * panel.u
                Text {
                    Layout.fillWidth: true
                    text: "SHORTS"
                    color: panel.c.cyan
                    font { family: panel.fontFamily; pixelSize: 22 * panel.u; bold: true; letterSpacing: 3 * panel.u }
                }
                Row {  // what Practice plays
                    spacing: 0
                    Repeater {
                        model: [["song", "SONG"], ["backing", "BACKING"]]
                        Rectangle {
                            readonly property bool on: panel.hear === modelData[0]
                            width: hearLabel.implicitWidth + 28 * panel.u
                            height: hearLabel.implicitHeight + 14 * panel.u
                            radius: 8 * panel.u
                            color: on ? Qt.rgba(panel.c.cyan.r, panel.c.cyan.g, panel.c.cyan.b, 0.28) : hearArea.containsMouse ? panel.c.lighter_background : "transparent"
                            border.width: Math.max(1, panel.u)
                            border.color: on ? panel.c.cyan : panel.c.selection
                            Text { id: hearLabel; anchors.centerIn: parent; text: modelData[1]
                                   color: parent.on ? panel.c.bright_foreground : panel.c.dark_foreground
                                   font { family: panel.fontFamily; pixelSize: 14 * panel.u; bold: true; letterSpacing: 1.5 * panel.u } }
                            MouseArea { id: hearArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                        onClicked: rig.shortsAction("hear", modelData[0]) }
                        }
                    }
                }
                Btn { text: "✕"; hue: panel.c.selection; onHit: panel.close() }
            }

            Text {
                Layout.fillWidth: true
                visible: panel.sections.length === 0
                wrapMode: Text.Wrap
                text: "No Sections saved yet: open the STUDIO to add a song and mark one."
                color: panel.c.dark_foreground
                font { family: panel.fontFamily; pixelSize: 15 * panel.u }
            }

            Column {
                Layout.fillWidth: true
                spacing: 6 * panel.u
                Repeater {
                    model: panel.sections
                    Rectangle {
                        readonly property bool current: modelData.id === panel.s.current
                        width: parent.width
                        height: rowText.implicitHeight + 18 * panel.u
                        radius: 8 * panel.u
                        color: current ? Qt.rgba(panel.c.cyan.r, panel.c.cyan.g, panel.c.cyan.b, 0.18) : rowArea.containsMouse ? panel.c.lighter_background : "transparent"
                        border.width: Math.max(1, panel.u)
                        border.color: current ? panel.c.cyan : panel.c.selection
                        RowLayout {
                            id: rowText
                            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: 14 * panel.u }
                            spacing: 12 * panel.u
                            Text { text: (index + 1); color: panel.c.muted; font { family: panel.fontFamily; pixelSize: 15 * panel.u; bold: true } }
                            Text {
                                Layout.fillWidth: true
                                text: modelData.name
                                elide: Text.ElideRight
                                color: current ? panel.c.bright_foreground : panel.c.foreground
                                font { family: panel.fontFamily; pixelSize: 17 * panel.u; bold: current }
                            }
                            Text {
                                visible: !modelData.backing
                                text: "no Backing yet"
                                color: panel.c.muted
                                font { family: panel.fontFamily; pixelSize: 13 * panel.u }
                            }
                            Text { text: panel.secs(modelData.seconds); color: panel.c.dark_foreground; font { family: panel.fontFamily; pixelSize: 15 * panel.u } }
                        }
                        MouseArea { id: rowArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                    onClicked: rig.shortsAction("select", modelData.id) }
                    }
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 12 * panel.u
                Btn { text: "▶ PRACTICE  (SW1)"; primary: true; hue: panel.c.cyan; onHit: rig.shortsAction("practice", "") }
                Btn { text: "NEXT  (SW5)"; onHit: rig.shortsAction("next", "") }
                Btn { text: "STUDIO  (⇧S)"; hue: panel.c.yellow; onHit: panel.openStudio() }
                Btn { text: "CAMERAS"; hue: panel.c.yellow; onHit: panel.openCameras() }
                Text {
                    Layout.fillWidth: true
                    text: panel.s && panel.s.text ? panel.s.text : "Bank 9 on the pedal: SW2/SW3 change the speed."
                    elide: Text.ElideRight
                    color: panel.c.dark_foreground
                    font { family: panel.fontFamily; pixelSize: 14 * panel.u }
                }
            }
        }
    }
}
