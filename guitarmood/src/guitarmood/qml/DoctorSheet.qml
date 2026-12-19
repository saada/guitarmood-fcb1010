import QtQuick
import QtQuick.Layouts

// DOCTOR as a sheet (DoctorView.qml inside a UiModal): what HelpLayer.qml opens from the stage banner and
// from `doctor.setOpen(true)` anywhere (a status light, a health chip). Esc closes it (HelpLayer's Shortcut).
//
//   DoctorSheet { anchors.fill: parent; visible: doctor.open; onClose: doctor.setOpen(false) }
UiModal {
    id: sheet
    objectName: "doctorSheet"
    readonly property var d: typeof doctor !== "undefined" ? doctor : null
    signal openPanel(string name)

    title: "DOCTOR"
    subtitle: "One cause, one fix: from the rig, the audio graph, USB, the pedal and the rig's journal"
    maxWidth: 1100
    scrollBody: false
    accent: !d ? Ui.c.accent : d.level === "stop" ? Ui.c.red : d.level === "warn" ? Ui.c.orange : Ui.c.green

    DoctorView {
        Layout.fillWidth: true
        Layout.fillHeight: true
        onOpenPanel: name => sheet.openPanel(name)
    }
}
