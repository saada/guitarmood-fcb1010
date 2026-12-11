import QtQuick
import QtQuick.Layouts

// Drops and cuts: every click, crackle and silence the rig had, when, and the likely cause
// (health.py, drops.py). Passive: journals, sysfs, /proc and pw-top. Nothing is added to the audio graph.
Rectangle {
    id: panel
    required property var c
    required property real u
    required property string fontFamily
    readonly property var h: health ? health.state : ({})
    readonly property var events: health ? health.events : []
    signal close()

    color: Qt.alpha(c.darker_background, 0.94)
    MouseArea { anchors.fill: parent }

    function hue(kind) {
        return kind === "cut" ? c.red : kind === "silence" ? c.magenta : kind === "drop" ? c.orange : kind === "usb" ? c.yellow : c.cyan
    }
    function levelHue(level) {
        return level === "bad" ? c.red : level === "warn" ? c.orange : level === "ok" ? c.green : c.dark_foreground
    }

    component Btn: Rectangle {
        id: btn
        property string text
        property color hue: panel.c.accent
        signal hit()
        implicitWidth: label.implicitWidth + 26 * panel.u
        implicitHeight: label.implicitHeight + 14 * panel.u
        radius: 8 * panel.u
        color: area.containsMouse ? panel.c.lighter_background : "transparent"
        border.width: Math.max(1, panel.u)
        border.color: panel.c.selection
        Text { id: label; anchors.centerIn: parent; text: btn.text; color: panel.c.foreground
               font { family: panel.fontFamily; pixelSize: 13 * panel.u; bold: true; letterSpacing: 0.8 * panel.u } }
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: btn.hit() }
    }

    Rectangle {
        anchors.centerIn: parent
        width: Math.min(parent.width - 60 * panel.u, 1100 * panel.u)
        height: parent.height - 60 * panel.u
        radius: 14 * panel.u
        color: panel.c.background
        border.width: Math.max(1, panel.u)
        border.color: panel.c.selection

        ColumnLayout {
            anchors { fill: parent; margins: 22 * panel.u }
            spacing: 12 * panel.u

            RowLayout {
                Layout.fillWidth: true
                Text {
                    text: "DROPS & CUTS"
                    color: panel.c.bright_foreground
                    font { family: panel.fontFamily; pixelSize: 22 * panel.u; bold: true; letterSpacing: 2 * panel.u }
                }
                Item { Layout.fillWidth: true }
                Btn { text: "Clear log"; visible: panel.events.length > 0; onHit: health.clearEvents() }
                Btn { text: "Close  (Esc)"; onHit: panel.close() }
            }
            Text {
                Layout.fillWidth: true; wrapMode: Text.WordWrap
                text: "A drop is a click or crackle: the rig missed its deadline (an xrun). A cut is silence: the audio interface "
                      + "left USB or PipeWire lost it. Each one is logged with what was going on, from the system's own logs."
                color: panel.c.dark_foreground; font { family: panel.fontFamily; pixelSize: 13 * panel.u }
            }
            Flow {  // right now
                Layout.fillWidth: true
                spacing: 18 * panel.u
                Repeater {
                    model: [{ k: "audio", t: "Audio" }, { k: "usb", t: "USB" }, { k: "preset", t: "Preset" }, { k: "disk", t: "Disk" }]
                    Text {
                        required property var modelData
                        readonly property var part: panel.h[modelData.k] || {}
                        text: "● " + modelData.t + (part.detail ? ": " + part.detail : part.level === "off" ? ": rig off" : "")
                        color: panel.levelHue(part.level)
                        font { family: panel.fontFamily; pixelSize: 13 * panel.u }
                    }
                }
            }
            Rectangle { Layout.fillWidth: true; height: Math.max(1, panel.u); color: panel.c.selection }

            Text {
                visible: panel.events.length === 0
                Layout.fillWidth: true; Layout.topMargin: 30 * panel.u
                horizontalAlignment: Text.AlignHCenter
                text: "Nothing logged: no drops or cuts since the log began."
                color: panel.c.dark_foreground; font { family: panel.fontFamily; pixelSize: 16 * panel.u }
            }

            Item {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: 80 * panel.u
            ScrollMark { flick: list; u: panel.u; color: panel.c.foreground; x: parent.width + 11 * panel.u - width / 2; height: parent.height }
            ListView {
                id: list
                anchors.fill: parent
                clip: true
                spacing: 10 * panel.u
                model: panel.events
                delegate: Rectangle {
                    id: row
                    required property var modelData
                    width: list.width
                    height: body.implicitHeight + 20 * panel.u
                    radius: 10 * panel.u
                    color: panel.c.lighter_background
                    border.width: Math.max(1, panel.u)
                    border.color: Qt.alpha(panel.hue(modelData.kind), 0.5)

                    RowLayout {
                        id: body
                        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 10 * panel.u }
                        spacing: 14 * panel.u
                        ColumnLayout {  // when, and what kind
                            Layout.alignment: Qt.AlignTop
                            Layout.preferredWidth: 120 * panel.u
                            spacing: 4 * panel.u
                            Rectangle {
                                implicitWidth: kind.implicitWidth + 14 * panel.u; implicitHeight: kind.implicitHeight + 6 * panel.u
                                radius: 5 * panel.u
                                color: Qt.alpha(panel.hue(row.modelData.kind), 0.22)
                                Text { id: kind; anchors.centerIn: parent; text: row.modelData.kind.toUpperCase()
                                       color: panel.hue(row.modelData.kind)
                                       font { family: panel.fontFamily; pixelSize: 11 * panel.u; bold: true; letterSpacing: 1.2 * panel.u } }
                            }
                            Text { text: row.modelData.when; color: panel.c.foreground; font { family: panel.fontFamily; pixelSize: 13 * panel.u } }
                            Text { text: row.modelData.ago + " ago"; color: panel.c.dark_foreground; font { family: panel.fontFamily; pixelSize: 11 * panel.u } }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 4 * panel.u
                            Text {
                                Layout.fillWidth: true; wrapMode: Text.WordWrap
                                text: row.modelData.title + (row.modelData.count > 1 && row.modelData.kind !== "cut" ? "  ×" + row.modelData.count : "")
                                      + (row.modelData.length ? "  ·  " + row.modelData.length : "")
                                color: panel.c.bright_foreground; font { family: panel.fontFamily; pixelSize: 15 * panel.u; bold: true }
                            }
                            Repeater {  // the likely cause first, then the other clues
                                model: row.modelData.clues
                                Text {
                                    required property var modelData
                                    required property int index
                                    Layout.fillWidth: true; wrapMode: Text.WordWrap
                                    text: (index === 0 ? "Likely: " : "Also: ") + modelData
                                    color: index === 0 ? panel.c.foreground : panel.c.dark_foreground
                                    font { family: panel.fontFamily; pixelSize: 13 * panel.u }
                                }
                            }
                            Repeater {  // the rest of an incident: a hub takes its devices with it
                                model: row.modelData.parts
                                Text {
                                    required property var modelData
                                    Layout.fillWidth: true; wrapMode: Text.WordWrap
                                    text: "· " + modelData
                                    color: panel.c.dark_foreground; font { family: panel.fontFamily; pixelSize: 12 * panel.u }
                                }
                            }
                            Text {
                                visible: !!row.modelData.context
                                Layout.fillWidth: true; wrapMode: Text.WordWrap
                                text: row.modelData.context
                                color: panel.c.dark_foreground; font { family: panel.fontFamily; pixelSize: 11 * panel.u }
                            }
                        }
                    }
                }
            }
            }
        }
    }
}
