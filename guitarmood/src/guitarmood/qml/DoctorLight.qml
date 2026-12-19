import QtQuick
import QtQuick.Layouts

// The status light (audit IA: the stage bar's ● that opens DOCTOR): the doctor's level as a dot and a word,
// never colour alone (● OK / ▲ LOOK / ■ STOP), and the headline beside it when there's room and a cause.
// A click opens the doctor (doctor.setOpen(true)) unless `clicked` is handled with openOnClick: false.
//
//   DoctorLight { showHeadline: Ui.level >= 2 }
Item {
    id: light
    readonly property var d: typeof doctor !== "undefined" ? doctor : null
    readonly property string level: d ? d.level : "ok"
    property bool showHeadline: true
    property bool openOnClick: true
    signal clicked()

    implicitWidth: row.implicitWidth + 2 * Ui.gapS
    implicitHeight: Math.max(Ui.minTouch, row.implicitHeight)
    Accessible.role: Accessible.Button
    Accessible.name: "Doctor: " + (d ? d.headline : "")

    Rectangle {
        anchors.fill: parent
        radius: height / 2
        color: hit.containsMouse ? Ui.c.lighter_background : "transparent"
        border.width: light.level === "ok" ? 0 : Ui.line
        border.color: light.level === "stop" ? Ui.c.red : Ui.c.orange
    }
    RowLayout {
        id: row
        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: Ui.gapS; rightMargin: Ui.gapS }
        spacing: Ui.gapXs
        UiText {
            role: "label"
            text: light.level === "stop" ? "■ STOP" : light.level === "warn" ? "▲ LOOK" : "● OK"
            color: light.level === "stop" ? Ui.c.red : light.level === "warn" ? Ui.c.orange : Ui.c.green
        }
        UiText {
            Layout.fillWidth: true
            visible: light.showHeadline && light.level !== "ok"
            role: "body"
            text: light.d ? light.d.headline : ""
        }
    }
    MouseArea {
        id: hit
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: { light.clicked(); if (light.openOnClick && light.d) light.d.setOpen(true) }
    }
}
