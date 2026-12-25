import QtQuick
import QtQuick.Layouts

// SETUP (experiments D105): the things done once or rarely, as a page behind the mode bar's gear instead of
// chips and buttons on the board. Its body is the one checklist (SetupView.qml, D103: to play, to learn,
// to film, each step ticked from the machine); the footer keeps what isn't a step: the history, the pitch
// shift, the doctor, and the keys (a page of their own over the checklist). Main.qml routes `open` (a step's panel, or history, pitch, doctor).
//
//   SettingsPage { anchors.fill: parent; keys: win.keyList; onOpen: what => win.openFromGuide(what); onClose: win.back() }
UiModal {
    id: settings
    objectName: "settingsPage"
    property var keys: []                 // [{ k, t }]: every shortcut, Main.qml's list
    property string pitchText: "off"
    signal open(string what)

    property bool keysOpen: false         // the shortcuts instead of the checklist

    title: keysOpen ? "Keys" : "Setup"
    page: true
    scrollBody: false
    actions: [
        UiButton { text: "History"; icon: "clock"; hint: "H"; onClicked: settings.open("history") },
        UiButton { text: settings.pitchText === "off" ? "Pitch shift" : "Pitch " + settings.pitchText; icon: "note"; onClicked: settings.open("pitch") },
        UiButton { text: "Doctor"; icon: "bolt"; hint: "D"; onClicked: settings.open("doctor") },
        UiButton { text: settings.keysOpen ? "Checklist" : "Keys"; icon: settings.keysOpen ? "check" : "menu"; onClicked: settings.keysOpen = !settings.keysOpen }
    ]

    UiScroll {
        visible: settings.keysOpen
        Layout.fillWidth: true
        Layout.fillHeight: true
        UiGrid {
            Layout.fillWidth: true
            minCell: 240; maxColumns: 4
            rowSpacing: Ui.gapS
            Repeater {
                model: settings.keysOpen ? settings.keys : []
                RowLayout {
                    required property var modelData
                    Layout.fillWidth: true
                    spacing: Ui.gapM
                    UiText { Layout.preferredWidth: Ui.dp(84); role: "bodyLarge"; font.bold: true; color: Ui.c.bright_foreground
                             horizontalAlignment: Text.AlignRight; text: modelData.k }
                    UiText { Layout.fillWidth: true; role: "bodyLarge"; text: modelData.t.charAt(0).toUpperCase() + modelData.t.slice(1) }
                }
            }
        }
    }
    SetupView {
        id: view
        objectName: "setupView"
        visible: !settings.keysOpen
        Layout.fillWidth: true
        Layout.fillHeight: true
        onOpen: action => settings.open(action)
    }
    onVisibleChanged: {
        if (visible) { view.reset(); keysOpen = false }
        if (typeof getStarted !== "undefined" && getStarted) getStarted.setOpen(visible)  // marks SETUP seen (D103)
    }
}
