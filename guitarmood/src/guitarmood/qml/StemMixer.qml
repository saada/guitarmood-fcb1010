import QtQuick
import QtQuick.Layouts

// The stem mixer (experiments D102): under the Backing, the record's parts at their own levels, kept per
// Section: guitar (the guide's level), drums, bass & keys (the rest of the band), vocals. Each fader is a
// drag (or a tap) snapped to 5 %, sent when it lands; RESET puts the Backing back as it was made.
// Data: rig.shorts.coach.mix (practice.mix_brief). Actions: rig.shortsAction("mix", "drums=40" | "reset").
//
//   StemMixer { Layout.fillWidth: true; mix: coachBox.co.mix }
ColumnLayout {
    id: mixer
    objectName: "stemMixer"
    property var mix: ({})
    readonly property var parts: mix && mix.parts ? mix.parts : []
    readonly property bool on: !!(mix && mix.on)
    spacing: Ui.gapXs
    visible: !!(mix && mix.ok)

    RowLayout {
        Layout.fillWidth: true
        spacing: Ui.gapS
        UiText { role: "label"; text: "MIX"; elide: Text.ElideNone }
        UiText { Layout.fillWidth: true; role: "caption"; text: mixer.on ? "the record's parts under the Backing, kept for this Section" : (mixer.mix.why || "") }
        UiButton { size: "s"; text: "RESET"; visible: !!mixer.mix.custom; onClicked: rig.shortsAction("mix", "reset") }
    }
    GridLayout {
        Layout.fillWidth: true
        columns: Ui.narrow ? 1 : 2
        columnSpacing: Ui.gapL
        rowSpacing: Ui.gapXs
        opacity: mixer.on ? 1 : 0.5
        Repeater {
            model: mixer.parts
            RowLayout {
                id: fader
                required property var modelData
                property real shown: modelData.level
                Layout.fillWidth: true
                spacing: Ui.gapS
                UiText { Layout.preferredWidth: Ui.dp(96); role: "body"; text: fader.modelData.label }
                Item {
                    Layout.fillWidth: true
                    Layout.preferredHeight: Ui.minTouch
                    Accessible.role: Accessible.Slider
                    Accessible.name: fader.modelData.label
                    Rectangle {  // the track
                        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter }
                        height: Math.max(4, Ui.dp(6)); radius: height / 2
                        color: Ui.c.selection
                        Rectangle {
                            width: parent.width * fader.shown / 100; height: parent.height; radius: parent.radius
                            color: fader.modelData.part === "guitar" ? Ui.c.yellow : Ui.c.cyan
                        }
                    }
                    Rectangle {  // the knob
                        width: Ui.dp(14); height: width; radius: width / 2
                        x: (parent.width - width) * fader.shown / 100
                        anchors.verticalCenter: parent.verticalCenter
                        color: Ui.c.bright_foreground
                    }
                    MouseArea {
                        anchors.fill: parent
                        enabled: mixer.on
                        cursorShape: Qt.PointingHandCursor
                        function at(x) { return Math.max(0, Math.min(100, Math.round(x / width * 20) * 5)) }
                        onPressed: mouse => fader.shown = at(mouse.x)
                        onPositionChanged: mouse => fader.shown = at(mouse.x)
                        onReleased: rig.shortsAction("mix", fader.modelData.part + "=" + fader.shown)
                    }
                }
                UiText { Layout.preferredWidth: Ui.dp(48); horizontalAlignment: Text.AlignRight; role: "body"; text: Math.round(fader.shown) + " %" }
            }
        }
    }
}
