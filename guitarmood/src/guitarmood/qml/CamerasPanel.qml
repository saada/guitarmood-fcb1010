import QtQuick
import QtQuick.Layouts

// CAMERAS: the Angles a Take records (angles.json). Add the USB cameras found here or a phone
// (Moblin streams SRT to the address shown), give each its job in the edit, turn and frame it
// as the Short will show it, save. A dropped camera mid-Take beeps twice in the headphones.
//
// On the responsive primitives (D95, qml/README-UI.md): a UiModal (Back and Save always on screen),
// the add buttons in its tools row, and the cards in a UiGrid that fits as many previews across as
// the width takes. A preview is never taller than about half the window, so a short tile still shows
// a card's buttons under it. cameras.state is new with every frame (3 s): the Repeater counts the cards,
// so a name being typed isn't lost to the next frame.
UiModal {
    id: panel
    readonly property var st: cameras ? cameras.state : ({})  // null while the app shuts down
    readonly property var angles: st.angles || []
    readonly property bool typing: false

    title: "CAMERAS"
    accent: Ui.c.yellow
    maxWidth: 1100
    fitContent: true
    dismissOnScrim: true
    footerText: panel.st.message || ""
    footerTone: panel.st.message && panel.st.message.indexOf("Not saved") === 0 ? "bad" : ""
    footerRole: "body"
    footerInline: true
    actions: [
        UiButton { visible: panel.angles.length > 0 || !!panel.st.dirty; text: "Save"; primary: true; tone: "yellow"; action: true; enabled: !!panel.st.dirty; onClicked: cameras.save() }
    ]
    component AddUsb: UiButton {
        required property var modelData
        width: Math.min(implicitWidth, parent ? parent.width : implicitWidth)  // a long camera name elides
        text: "Add " + modelData.label
        onClicked: cameras.addUsb(modelData.device)
    }
    tools: [
        UiButton { visible: panel.angles.length > 0; text: "Add a phone"; onClicked: cameras.addPhone() },
        Repeater { model: panel.angles.length ? panel.st.devices || [] : []; AddUsb {} }
    ]

    ColumnLayout {  // no cameras: what one gives, and the way to add it
        visible: !panel.angles.length
        Layout.fillWidth: true
        Layout.topMargin: Ui.short ? 0 : Ui.gapXl
        spacing: Ui.gapM
        UiIcon { Layout.alignment: Qt.AlignHCenter; name: "camera"; size: Ui.display; color: Ui.c.yellow }
        UiText { Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter; role: "title"; text: "No cameras yet" }
        UiText { Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; role: "bodyLarge"
                 text: "Takes record sound only until you add one. A phone joins through the Moblin app." }
        UiButton { Layout.alignment: Qt.AlignHCenter; size: "l"; primary: true; tone: "yellow"; text: "Add a phone"; onClicked: cameras.addPhone() }
        Repeater { model: panel.angles.length ? [] : panel.st.devices || []
                   AddUsb { Layout.alignment: Qt.AlignHCenter; Layout.maximumWidth: panel.width * 0.9 } }
    }

    UiGrid {
        Layout.fillWidth: true
        visible: panel.angles.length > 0
        minCell: 260
        maxColumns: 4
        Repeater {
            model: panel.angles.length
            FxPanel {
                id: card
                required property int index
                readonly property var cam: panel.angles[index] || ({ name: "", kind: "", role: "", crop: "", rotate: 0, ok: false, why: "", thumb: "", url: "" })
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
                border.width: 0
                FxEnter { order: card.index }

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
                            color: nameIn.activeFocus ? Ui.c.selection : Ui.c.background
                            TextInput {
                                id: nameIn
                                anchors { fill: parent; leftMargin: Ui.gapS; rightMargin: Ui.gapS }
                                verticalAlignment: TextInput.AlignVCenter
                                clip: true
                                color: Ui.c.bright_foreground; selectByMouse: true
                                font { family: Ui.font; pixelSize: Ui.bodyLarge; bold: true }
                                Accessible.name: "This camera's name"
                                Binding on text { value: card.cam.name; when: !nameIn.activeFocus; restoreMode: Binding.RestoreNone }
                                onTextChanged: if (!activeFocus) cursorPosition = 0  // a long name shows its start
                                onEditingFinished: if (text !== card.cam.name) cameras.setField(card.index, "name", text)
                            }
                        }
                        UiButton {
                            // this camera's own remove: it scrolls with its card (the panel's Save and Back stay put)
                            audit: ["action-hidden"]
                            text: "Remove"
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
                            source: card.cam.thumb || ""
                            cache: false; retainWhileLoading: true
                            fillMode: Image.PreserveAspectFit
                            visible: card.cam.ok && status !== Image.Error
                        }
                        ColumnLayout {
                            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: Ui.gapM }
                            visible: !card.cam.ok
                            spacing: Ui.gapS
                            UiIcon { Layout.alignment: Qt.AlignHCenter; name: card.cam.kind === "srt" ? "phone" : "camera"; size: Ui.headline; color: "white" }
                            UiText {
                                Layout.fillWidth: true
                                color: "white"
                                wrapMode: Text.WordWrap
                                horizontalAlignment: Text.AlignHCenter
                                text: card.cam.why ? card.cam.why.charAt(0).toUpperCase() + card.cam.why.slice(1) : ""
                            }
                        }
                    }
                    UiText {
                        Layout.row: card.beside ? 1 : 2; Layout.column: card.beside ? 1 : 0
                        Layout.fillWidth: true
                        visible: text !== ""
                        wrapMode: Text.WrapAnywhere
                        maximumLineCount: 2
                        text: card.cam.kind === "srt" ? "Moblin's URL: " + card.cam.url : card.cam.audio ? "" : "No microphone, so it syncs less exactly"
                    }
                    Flow {  // its job in the edit
                        Layout.row: card.beside ? 2 : 3; Layout.column: card.beside ? 1 : 0
                        Layout.fillWidth: true
                        spacing: Ui.gapXs
                        Repeater {
                            model: [["fretboard", "Fretboard"], ["picking", "Picking"], ["wide", "Wide"]]
                            UiButton { required property var modelData; size: "s"; text: modelData[1]; checked: card.cam.role === modelData[0]
                                       tone: checked ? "yellow" : "neutral"; onClicked: cameras.setField(card.index, "role", modelData[0]) }
                        }
                    }
                    Flow {  // how it sits in the frame
                        Layout.row: card.beside ? 3 : 4; Layout.column: card.beside ? 1 : 0
                        Layout.fillWidth: true
                        spacing: Ui.gapXs
                        Repeater {
                            model: [["left", "Left"], ["center", "Center"], ["right", "Right"]]
                            UiButton { required property var modelData; size: "s"; text: modelData[1]; checked: card.cam.crop === modelData[0]
                                       tone: checked ? "cyan" : "neutral"; onClicked: cameras.setField(card.index, "crop", modelData[0]) }
                        }
                        UiButton { size: "s"; text: "Turn"; onClicked: cameras.turn(card.index) }
                    }
                    Item { visible: card.beside; Layout.row: 4; Layout.column: 1; Layout.fillHeight: true }  // controls stay at the top
                }
            }
        }
    }
}
