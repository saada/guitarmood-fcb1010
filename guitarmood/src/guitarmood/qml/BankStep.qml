import QtQuick
import QtQuick.Layouts

// The FCB's UP / DOWN pedal: which bank one tap takes you to. On a short slot (D93) it's one line,
// "▲ 7  Arena Rock"; with room, the bank's number and its name under the arrow.
Rectangle {
    id: step
    property bool up: true
    property var target: null
    property real u: 1  // unused since D93 (Ui's tokens); kept so an old caller still loads
    readonly property var c: Ui.c
    readonly property bool oneLine: height < Ui.dp(100)

    radius: Ui.radiusM
    signal clicked()
    scale: hit.pressed ? 0.97 : 1
    Behavior on scale { NumberAnimation { duration: 80 } }

    MouseArea {
        id: hit
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: step.clicked()
    }
    Rectangle {  // hover sheen
        anchors.fill: parent
        radius: parent.radius
        color: step.c.foreground
        opacity: hit.containsMouse ? 0.06 : 0
    }
    color: c.dark_background
    border.width: Ui.line
    border.color: c.selection
    opacity: target ? 1 : 0.4

    RowLayout {  // a short slot: one line
        visible: step.oneLine
        anchors { fill: parent; leftMargin: Ui.gapS; rightMargin: Ui.gapS }
        spacing: Ui.gapXs
        UiText { role: "label"; text: (step.up ? "▲ " : "▼ ") + (step.target ? step.target.number : "end"); color: step.c.accent }
        UiText {
            Layout.fillWidth: true
            visible: !!step.target
            text: step.target ? (step.target.name || step.target.title) : ""
            font.bold: true
        }
    }
    ColumnLayout {
        visible: !step.oneLine
        anchors { fill: parent; margins: Ui.gapM }
        spacing: Ui.gapXs / 2
        UiText { Layout.fillWidth: true; role: "label"; text: step.up ? "▲ UP" : "▼ DOWN" }
        Item { Layout.fillHeight: true }
        UiText {
            Layout.fillWidth: true
            role: "label"
            text: step.target ? "Bank " + step.target.number : "end"
            color: step.c.accent
        }
        UiText {
            Layout.fillWidth: true
            visible: !!step.target
            role: "bodyLarge"
            font.bold: true
            text: step.target ? (step.target.name || step.target.title) : ""
            wrapMode: Text.WordWrap
            maximumLineCount: 2
        }
    }
}
