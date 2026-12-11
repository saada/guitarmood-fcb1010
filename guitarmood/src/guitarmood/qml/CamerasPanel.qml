import QtQuick
import QtQuick.Layouts

// CAMERAS: the Angles a Take records (angles.json). Add the USB cameras found here or a phone
// (Moblin streams SRT to the address shown), give each its job in the edit, turn and frame it
// as the Short will show it, save. A dropped camera mid-Take beeps twice in the headphones.
Rectangle {
    id: panel
    required property var c
    required property real u
    required property string fontFamily
    readonly property var st: cameras ? cameras.state : ({})  // null while the app shuts down
    readonly property bool typing: false
    signal close()

    color: Qt.alpha(c.darker_background, 0.94)
    MouseArea { anchors.fill: parent; onClicked: panel.close() }

    component Btn: Rectangle {
        id: btn
        property string text
        property color hue: panel.c.accent
        property bool primary: false
        property bool on: false
        property bool enabledB: true
        signal hit()
        implicitWidth: label.implicitWidth + 22 * panel.u
        implicitHeight: label.implicitHeight + 12 * panel.u
        radius: 7 * panel.u
        opacity: enabledB ? 1 : 0.4
        color: primary || on ? Qt.rgba(hue.r, hue.g, hue.b, area.containsMouse ? 0.38 : 0.24) : area.containsMouse ? panel.c.lighter_background : "transparent"
        border.width: Math.max(1, panel.u)
        border.color: on || primary ? hue : panel.c.selection
        Text { id: label; anchors.centerIn: parent; text: btn.text; color: btn.primary || btn.on ? panel.c.bright_foreground : panel.c.foreground
               font { family: panel.fontFamily; pixelSize: 12 * panel.u; bold: true; letterSpacing: 0.8 * panel.u } }
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: if (btn.enabledB) btn.hit() }
    }

    Rectangle {
        anchors.centerIn: parent
        width: Math.min(parent.width - 30 * panel.u, 1100 * panel.u)
        height: Math.min(parent.height - 30 * panel.u, col.implicitHeight + 44 * panel.u)
        radius: 16 * panel.u
        color: panel.c.background
        border.width: Math.max(1, 2 * panel.u)
        border.color: panel.c.yellow
        MouseArea { anchors.fill: parent }

        Scroller {  // a short window scrolls the cards rather than cutting them off
            anchors { fill: parent; margins: 22 * panel.u }
            u: panel.u; barColor: panel.c.yellow
            contentHeight: col.implicitHeight
        ColumnLayout {
            id: col
            width: parent.width
            spacing: 14 * panel.u

            RowLayout {
                Layout.fillWidth: true
                spacing: 8 * panel.u
                Text { Layout.fillWidth: true; text: "CAMERAS"; color: panel.c.yellow
                       font { family: panel.fontFamily; pixelSize: 22 * panel.u; bold: true; letterSpacing: 3 * panel.u } }
                Btn { text: "+ PHONE"; hue: panel.c.yellow; onHit: cameras.addPhone() }
                Repeater {
                    model: panel.st.devices || []
                    Btn { required property var modelData; text: "+ " + modelData.label.toUpperCase(); hue: panel.c.yellow
                          onHit: cameras.addUsb(modelData.device) }
                }
                Btn { text: "✕"; onHit: panel.close() }
            }

            Text {
                Layout.fillWidth: true
                visible: !(panel.st.angles || []).length
                wrapMode: Text.Wrap
                text: "No cameras yet: Takes record the rig's audio only. Add the USB camera, and each phone running Moblin."
                color: panel.c.dark_foreground
                font { family: panel.fontFamily; pixelSize: 14 * panel.u }
            }

            Item {  // the cards wrap onto more rows in a narrow window
                Layout.fillWidth: true
                implicitHeight: cards.implicitHeight
                visible: (panel.st.angles || []).length > 0
                Flow {
                    id: cards
                    width: parent.width
                    spacing: 14 * panel.u
                    Repeater {
                        model: panel.st.angles || []
                        Rectangle {
                            id: card
                            required property var modelData
                            required property int index
                            width: 290 * panel.u
                            height: cardCol.implicitHeight + 20 * panel.u
                            radius: 10 * panel.u
                            color: panel.c.darker_background
                            border.width: Math.max(1, panel.u)
                            border.color: modelData.ok ? panel.c.green : panel.c.selection
                            Column {
                                id: cardCol
                                anchors { left: parent.left; right: parent.right; top: parent.top; margins: 10 * panel.u }
                                spacing: 8 * panel.u
                                RowLayout {
                                    width: parent.width
                                    Rectangle {
                                        Layout.fillWidth: true
                                        height: nameIn.implicitHeight + 10 * panel.u
                                        radius: 6 * panel.u; color: panel.c.background
                                        border.width: Math.max(1, panel.u); border.color: nameIn.activeFocus ? panel.c.yellow : panel.c.selection
                                        TextInput {
                                            id: nameIn
                                            anchors { fill: parent; margins: 5 * panel.u; leftMargin: 8 * panel.u }
                                            text: card.modelData.name; color: panel.c.bright_foreground; selectByMouse: true
                                            font { family: panel.fontFamily; pixelSize: 15 * panel.u; bold: true }
                                            onEditingFinished: if (text !== card.modelData.name) cameras.setField(card.index, "name", text)
                                        }
                                    }
                                    Btn { text: "✕"; hue: panel.c.red; onHit: cameras.remove(card.index) }
                                }
                                Rectangle {  // the frame, as the Short shows it
                                    width: parent.width
                                    height: width * 16 / 9 * 0.62
                                    radius: 6 * panel.u
                                    color: "black"
                                    Image {
                                        anchors.centerIn: parent
                                        height: parent.height; width: height * 9 / 16
                                        source: card.modelData.thumb
                                        cache: false
                                        fillMode: Image.PreserveAspectFit
                                        visible: status === Image.Ready
                                    }
                                    Text {
                                        anchors { fill: parent; margins: 10 * panel.u }
                                        visible: !card.modelData.ok
                                        wrapMode: Text.Wrap; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                                        text: card.modelData.why
                                        color: panel.c.dark_foreground; font { family: panel.fontFamily; pixelSize: 12 * panel.u }
                                    }
                                }
                                Text {
                                    width: parent.width; wrapMode: Text.WrapAnywhere
                                    text: card.modelData.kind === "srt" ? "Moblin → " + card.modelData.url : (card.modelData.size || "") + " · " + (card.modelData.audio ? "its mic syncs it" : "no mic")
                                    color: card.modelData.kind === "srt" ? panel.c.cyan : panel.c.dark_foreground
                                    font { family: panel.fontFamily; pixelSize: 12 * panel.u; bold: card.modelData.kind === "srt" }
                                }
                                Flow {
                                    width: parent.width; spacing: 5 * panel.u
                                    Repeater {
                                        model: [["fretboard", "FRETBOARD"], ["picking", "PICKING"], ["wide", "WIDE"]]
                                        Btn { required property var modelData; text: modelData[1]; on: card.modelData.role === modelData[0]; hue: panel.c.yellow
                                              onHit: cameras.setField(card.index, "role", modelData[0]) }
                                    }
                                }
                                Flow {
                                    width: parent.width; spacing: 5 * panel.u
                                    Btn { text: "⟳ " + card.modelData.rotate + "°"; onHit: cameras.turn(card.index) }
                                    Repeater {
                                        model: ["left", "center", "right"]
                                        Btn { required property var modelData; text: modelData.toUpperCase(); on: card.modelData.crop === modelData; hue: panel.c.cyan
                                              onHit: cameras.setField(card.index, "crop", modelData) }
                                    }
                                }
                            }
                        }
                    }
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 10 * panel.u
                Btn { text: "SAVE"; primary: true; hue: panel.c.yellow; enabledB: !!panel.st.dirty; onHit: cameras.save() }
                Text {
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    text: panel.st.message || "FRETBOARD gets fast runs, PICKING the picked riffs, WIDE the big moments. A camera that drops mid-Take beeps twice in your headphones."
                    color: panel.st.message && panel.st.message.indexOf("Not saved") === 0 ? panel.c.red : panel.c.dark_foreground
                    font { family: panel.fontFamily; pixelSize: 13 * panel.u }
                }
            }
        }
        }
    }
}
