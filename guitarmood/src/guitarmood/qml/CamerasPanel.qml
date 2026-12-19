import QtQuick
import QtQuick.Layouts

// CAMERAS: the Angles a Take records (angles.json). Add the USB cameras found here or a phone
// (Moblin streams SRT to the address shown), give each its job in the edit, turn and frame it
// as the Short will show it, save. A dropped camera mid-Take beeps twice in the headphones.
//
// On the responsive primitives (D95, qml/README-UI.md): a UiModal (Close and SAVE always on screen),
// the add buttons in its tools row, and the cards in a UiGrid that fits as many previews across as
// the width takes. A preview is never taller than about half the window, so a short tile still shows
// a card's buttons under it.
UiModal {
    id: panel
    readonly property var st: cameras ? cameras.state : ({})  // null while the app shuts down
    readonly property bool typing: false

    title: "CAMERAS"
    subtitle: "The Angles a Take records: give each camera its job and frame it as the Short shows it"
    accent: Ui.c.yellow
    maxWidth: 1100
    fitContent: true
    dismissOnScrim: true
    footerText: panel.st.message || (Ui.short ? "" : "FRETBOARD gets fast runs, PICKING the picked riffs, WIDE the big moments. A camera that drops mid-Take beeps twice in your headphones.")
    footerTone: panel.st.message && panel.st.message.indexOf("Not saved") === 0 ? "bad" : ""
    actions: [
        UiButton { text: "SAVE"; primary: true; tone: "yellow"; action: true; enabled: !!panel.st.dirty; onClicked: cameras.save() }
    ]
    tools: [
        UiButton { text: "+ PHONE"; tone: "yellow"; onClicked: cameras.addPhone() },
        Repeater {
            model: panel.st.devices || []
            UiButton {
                required property var modelData
                width: Math.min(implicitWidth, parent ? parent.width : implicitWidth)  // a long camera name elides
                text: "+ " + modelData.label.toUpperCase(); tone: "yellow"
                onClicked: cameras.addUsb(modelData.device)
            }
        }
    ]

    UiText {
        Layout.fillWidth: true
        visible: !(panel.st.angles || []).length
        role: "bodyLarge"
        wrapMode: Text.WordWrap
        color: Ui.c.dark_foreground
        text: "No cameras yet: Takes record the rig's audio only. Add the USB camera, and each phone running Moblin."
    }

    UiGrid {
        Layout.fillWidth: true
        visible: (panel.st.angles || []).length > 0
        minCell: 260
        maxColumns: 4
        Repeater {
            model: panel.st.angles || []
            Rectangle {
                id: card
                required property var modelData
                required property int index
                // the frame: as tall as the card is wide would make it (a 9:16 picture with room either
                // side), but never over about 0.4 of the window; a wide, short card puts it beside the controls
                readonly property real capH: Math.max(Ui.dp(140), Ui.height * 0.42)
                readonly property real besideH: Math.max(Ui.dp(140), Ui.height * 0.6)  // beside the controls it can be taller
                readonly property real inner: width - 2 * Ui.gapM
                readonly property bool beside: inner * 16 / 9 * 0.62 > capH && inner - besideH * 9 / 16 - Ui.gapM >= Ui.dp(300)
                readonly property real frameH: beside ? besideH : Math.min(inner * 16 / 9 * 0.62, capH)
                Layout.fillWidth: true
                Layout.fillHeight: true
                implicitHeight: cardGrid.implicitHeight + 2 * Ui.gapM
                radius: Ui.radiusM
                color: Ui.c.darker_background
                border.width: Ui.line
                border.color: modelData.ok ? Ui.c.green : Ui.c.selection

                GridLayout {
                    id: cardGrid
                    anchors { left: parent.left; right: parent.right; top: parent.top; margins: Ui.gapM }
                    columns: card.beside ? 2 : 1
                    columnSpacing: Ui.gapM
                    rowSpacing: Ui.gapS
                    RowLayout {
                        Layout.row: 0; Layout.column: card.beside ? 1 : 0
                        Layout.fillWidth: true
                        spacing: Ui.gapS
                        Rectangle {
                            Layout.fillWidth: true
                            implicitHeight: Ui.touch
                            radius: Ui.radiusS
                            color: Ui.c.background
                            border.width: Ui.line
                            border.color: nameIn.activeFocus ? Ui.c.yellow : Ui.c.selection
                            TextInput {
                                id: nameIn
                                anchors { fill: parent; leftMargin: Ui.gapS; rightMargin: Ui.gapS }
                                verticalAlignment: TextInput.AlignVCenter
                                clip: true
                                text: card.modelData.name; color: Ui.c.bright_foreground; selectByMouse: true
                                font { family: Ui.font; pixelSize: Ui.bodyLarge; bold: true }
                                onEditingFinished: if (text !== card.modelData.name) cameras.setField(card.index, "name", text)
                                Component.onCompleted: cursorPosition = 0  // a long name shows its start
                            }
                        }
                        UiButton {
                            // this camera's own remove: it scrolls with its card (the panel's SAVE and Close stay put)
                            audit: ["action-hidden"]
                            text: "✕"; tone: "red"
                            Accessible.name: "Remove this camera"
                            onClicked: cameras.remove(card.index)
                        }
                    }
                    Rectangle {  // the frame, as the Short shows it
                        Layout.row: card.beside ? 0 : 1; Layout.column: 0; Layout.rowSpan: card.beside ? 5 : 1
                        Layout.alignment: Qt.AlignTop
                        Layout.fillWidth: !card.beside
                        Layout.preferredWidth: card.beside ? card.frameH * 9 / 16 : -1
                        implicitHeight: card.frameH
                        radius: Ui.radiusS
                        color: "black"
                        Image {
                            anchors.centerIn: parent
                            height: parent.height; width: height * 9 / 16
                            source: card.modelData.thumb
                            cache: false
                            fillMode: Image.PreserveAspectFit
                            visible: status === Image.Ready
                        }
                        UiText {
                            anchors { fill: parent; margins: Ui.gapM }
                            visible: !card.modelData.ok
                            role: "caption"
                            wrapMode: Text.WordWrap
                            horizontalAlignment: Text.AlignHCenter
                            text: card.modelData.why || ""
                        }
                    }
                    UiText {
                        Layout.row: card.beside ? 1 : 2; Layout.column: card.beside ? 1 : 0
                        Layout.fillWidth: true
                        role: "caption"
                        wrapMode: Text.WrapAnywhere
                        maximumLineCount: 2
                        text: card.modelData.kind === "srt" ? "Moblin → " + card.modelData.url : (card.modelData.size || "") + " · " + (card.modelData.audio ? "its mic syncs it" : "no mic")
                        color: card.modelData.kind === "srt" ? Ui.c.cyan : Ui.c.dark_foreground
                        font.bold: card.modelData.kind === "srt"
                    }
                    Flow {
                        Layout.row: card.beside ? 2 : 3; Layout.column: card.beside ? 1 : 0
                        Layout.fillWidth: true
                        spacing: Ui.gapXs
                        Repeater {
                            model: [["fretboard", "FRETBOARD"], ["picking", "PICKING"], ["wide", "WIDE"]]
                            UiButton { required property var modelData; size: "s"; text: modelData[1]; checked: card.modelData.role === modelData[0]; tone: "yellow"
                                       onClicked: cameras.setField(card.index, "role", modelData[0]) }
                        }
                    }
                    Flow {
                        Layout.row: card.beside ? 3 : 4; Layout.column: card.beside ? 1 : 0
                        Layout.fillWidth: true
                        spacing: Ui.gapXs
                        UiButton { size: "s"; text: "⟳ " + card.modelData.rotate + "°"; onClicked: cameras.turn(card.index) }
                        Repeater {
                            model: ["left", "center", "right"]
                            UiButton { required property var modelData; size: "s"; text: modelData.toUpperCase(); checked: card.modelData.crop === modelData; tone: "cyan"
                                       onClicked: cameras.setField(card.index, "crop", modelData) }
                        }
                    }
                    Item { visible: card.beside; Layout.row: 4; Layout.column: 1; Layout.fillHeight: true }  // controls stay at the top
                }
            }
        }
    }
}
