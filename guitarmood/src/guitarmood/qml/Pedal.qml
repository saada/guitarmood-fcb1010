import QtQuick
import QtQuick.Layouts

// An expression pedal: live position, and whether it is doing anything right now. Its parts stack
// in a column that gives the travel bar whatever height is left (D93); a short slot drops the
// "what it does" line first.
Rectangle {
    id: pedal
    property string name: "EXP A"
    property var p: ({})
    property real u: 1  // unused since D93 (Ui's tokens); kept so an old caller still loads
    property color hue: Ui.c.accent
    readonly property var c: Ui.c
    readonly property bool moved: p.value !== null && p.value !== undefined
    readonly property real level: moved ? p.value : 0

    radius: Ui.radiusM
    color: c.lighter_background
    border.width: Ui.line
    border.color: c.selection

    ColumnLayout {
        anchors { fill: parent; margins: Ui.gapS }
        spacing: Ui.gapXs
        UiText {
            Layout.fillWidth: true
            horizontalAlignment: Text.AlignHCenter
            role: "label"
            text: pedal.name
            color: pedal.p.live ? pedal.hue : pedal.c.dark_foreground
        }
        UiText {
            Layout.fillWidth: true
            visible: pedal.height >= Ui.dp(150)
            horizontalAlignment: Text.AlignHCenter
            role: "caption"
            color: pedal.c.foreground
            text: (pedal.p.label || "") + (pedal.p.live ? "" : " (off)")
            wrapMode: Text.WordWrap
            maximumLineCount: 2
        }
        Item {  // the travel, heel at the bottom, toe at the top
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: Ui.dp(8)
            Rectangle {
                anchors { top: parent.top; bottom: parent.bottom; horizontalCenter: parent.horizontalCenter }
                width: Math.min(parent.width * 0.42, Ui.dp(46))
                radius: Ui.radiusS
                color: pedal.c.dark_background
                Rectangle {
                    anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
                    height: parent.height * pedal.level
                    radius: parent.radius
                    color: pedal.p.live ? pedal.hue : pedal.c.muted
                    // no Behavior: the pedal already streams at up to 100 Hz; an animation per value kept it redrawing every frame (D44)
                }
            }
        }
        UiText {  // a pedal with a readout (EXP B: the volume stage's dB) shows it under the travel %
            Layout.fillWidth: true
            horizontalAlignment: Text.AlignHCenter
            role: "title"
            text: pedal.moved ? Math.round(pedal.level * 100) + "%" : "—"
        }
        UiText {
            Layout.fillWidth: true
            visible: !!pedal.p.readout
            horizontalAlignment: Text.AlignHCenter
            role: "label"
            text: pedal.p.readout || ""
            color: pedal.p.live ? pedal.hue : pedal.c.foreground
        }
    }
}
