import QtQuick
import QtQuick.Layouts

// The status light (audit IA: the mode bar's way into the doctor): the doctor's level as a drawn shape (a tick, a
// warning triangle, a stop square: never colour alone), and the headline beside it when there's room and a cause.
// A click opens the doctor (doctor.setOpen(true)) unless `clicked` is handled with openOnClick: false.
//
//   DoctorLight { showHeadline: Ui.level >= 2 }
Item {
    id: light
    readonly property var d: typeof doctor !== "undefined" ? doctor : null
    readonly property string level: d ? d.level : "ok"
    property bool showHeadline: true
    property bool openOnClick: true
    property bool idle: false          // the rig is off: nothing wrong, and nothing to call good
    property bool framed: true         // its own pill (off where the parent draws one)
    readonly property color hue: level === "stop" ? Ui.c.red : level === "warn" ? Ui.c.orange : idle ? Ui.c.foreground : Ui.c.green
    signal clicked()

    implicitWidth: row.implicitWidth + 2 * Ui.gapS
    implicitHeight: Math.max(Ui.minTouch, row.implicitHeight)
    Accessible.role: Accessible.Button
    Accessible.name: "Doctor: " + (d ? d.headline : "")

    Rectangle {
        anchors.fill: parent
        radius: height / 2
        color: !light.framed ? "transparent" : light.level !== "ok" ? Qt.alpha(light.hue, 0.18) : hit.containsMouse ? Ui.c.lighter_background : "transparent"
    }
    RowLayout {
        id: row
        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: Ui.gapS; rightMargin: Ui.gapS }
        spacing: Ui.gapS
        UiIcon { name: light.level === "stop" ? "stop" : light.level === "warn" ? "warn" : light.idle ? "minus" : "check"; size: Ui.title; color: light.hue }
        UiText {
            Layout.fillWidth: true
            visible: light.showHeadline && light.level !== "ok"
            role: "body"
            font.bold: true
            color: light.hue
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
