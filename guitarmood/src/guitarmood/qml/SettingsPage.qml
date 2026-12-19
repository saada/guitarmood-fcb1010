import QtQuick
import QtQuick.Layouts

// SETUP (experiments D105): the things done once or rarely, as a page behind the mode bar's ⚙ instead of
// chips and buttons on the board. Its body is the one checklist (SetupView.qml, D103: to play, to learn,
// to film, each step ticked from the machine); the footer keeps what isn't a step: the history, the pitch
// shift, the doctor, and the keys. Main.qml routes `open` (a step's panel, or history, pitch, doctor).
//
//   SettingsPage { anchors.fill: parent; keys: win.keyList; onOpen: what => win.openFromGuide(what); onClose: win.back() }
UiModal {
    id: settings
    objectName: "settingsPage"
    property var keys: []                 // [{ k, t }]: every shortcut, Main.qml's list
    property string pitchText: "off"
    signal open(string what)

    title: "SETUP"
    subtitle: Ui.short ? "" : "Done once, or now and then: one checklist, each step ticked from what's on this machine"
    page: true
    scrollBody: false
    accent: Ui.c.accent
    footerText: "Keys: " + keys.map(k => k.k + " " + k.t).join(" · ")
    actions: [
        UiButton { text: "HISTORY"; hint: "H"; onClicked: settings.open("history") },
        UiButton { text: settings.pitchText === "off" ? "PITCH SHIFT" : "PITCH " + settings.pitchText; onClicked: settings.open("pitch") },
        UiButton { text: "DOCTOR"; hint: "D"; onClicked: settings.open("doctor") }
    ]

    SetupView {
        id: view
        objectName: "setupView"
        Layout.fillWidth: true
        Layout.fillHeight: true
        onOpen: action => settings.open(action)
    }
    onVisibleChanged: {
        if (visible) view.reset()
        if (typeof getStarted !== "undefined" && getStarted) getStarted.setOpen(visible)  // marks SETUP seen (D103)
    }
}
