import QtQuick

// The doctor's layer over every page (one line in Main.qml): the stage banner across the top while something
// stops the sound, and the DOCTOR sheet while `doctor.open`. It sits above the board, the panels and the
// start/stop overlay, so a failed start shows its cause and a RESTART THE RIG button, never only
// "Close the window to quit". It catches no clicks itself: only the banner and the open sheet do.
//
//   HelpLayer { anchors.fill: parent; onOpenPanel: name => win[name + "Open"] = true }
//
// openPanel(name): a panel the doctor points at ("drops": the full log); the sheet closes first.
Item {
    id: layer
    readonly property var d: typeof doctor !== "undefined" ? doctor : null
    signal openPanel(string name)
    z: 60

    DoctorBanner {
        anchors { left: parent.left; right: parent.right; top: parent.top }
        z: 1
        onOpenDoctor: layer.d.setOpen(true)
    }
    DoctorSheet {
        anchors.fill: parent
        z: 2
        visible: !!layer.d && layer.d.open
        onClose: layer.d.setOpen(false)
        onOpenPanel: function (name) { layer.d.setOpen(false); layer.openPanel(name) }
    }
    Shortcut { sequence: "Escape"; enabled: !!layer.d && layer.d.open; onActivated: layer.d.setOpen(false) }
}
