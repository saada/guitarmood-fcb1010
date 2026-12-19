import QtQuick
import QtQuick.Layouts

// Drops and cuts: every click, crackle and silence the rig had, when, and the likely cause
// (health.py, drops.py). Passive: journals, sysfs, /proc and pw-top. Nothing is added to the audio graph.
//
// On the responsive primitives (D95, qml/README-UI.md): a UiModal whose tools are the rig's state right
// now, and a UiList of incidents. A row keeps its kind and time in a left column with room, and moves
// them onto one line over the text on a narrow window.
UiModal {
    id: panel
    readonly property var h: health ? health.state : ({})
    readonly property var events: health ? health.events : []

    title: "DROPS & CUTS"
    subtitle: "Every click, crackle and silence the rig had, when, and the likely cause"
    maxWidth: 1100
    scrollBody: false
    accent: Ui.c.orange
    actions: [
        UiButton { text: "Clear log"; action: true; visible: panel.events.length > 0; onClicked: health.clearEvents() }
    ]
    tools: [
        Repeater {  // right now
            model: [{ k: "audio", t: "Audio" }, { k: "usb", t: "USB" }, { k: "preset", t: "Preset" }, { k: "disk", t: "Disk" }]
            UiChip {
                required property var modelData
                readonly property var part: panel.h[modelData.k] || {}
                text: "● " + modelData.t + (part.detail ? ": " + part.detail : part.level === "off" ? ": rig off" : "")
                hue: panel.levelHue(part.level)
                bold: false
                // a long detail elides; a short window keeps all four on one line
                width: Math.min(implicitWidth, !parent ? implicitWidth : Ui.short ? (parent.width - 3 * Ui.gapS) / 4 : parent.width)
            }
        }
    ]

    function hue(kind) {
        return kind === "cut" ? "red" : kind === "silence" ? "magenta" : kind === "drop" ? "orange" : kind === "usb" ? "yellow" : "cyan"
    }
    function levelHue(level) {
        return level === "bad" ? Ui.c.red : level === "warn" ? Ui.c.orange : level === "ok" ? Ui.c.green : Ui.c.dark_foreground
    }

    Rectangle {  // the doctor's verdict first: this log explains the past, the doctor names what to do now
        readonly property var d: typeof doctor !== "undefined" ? doctor : null
        readonly property color hue: !d ? Ui.c.green : d.level === "stop" ? Ui.c.red : d.level === "warn" ? Ui.c.orange : Ui.c.green
        visible: !!d
        Layout.fillWidth: true
        implicitHeight: verdictRow.implicitHeight + 2 * Ui.gapS
        radius: Ui.radiusM
        color: Qt.alpha(hue, 0.12)
        border.width: Ui.line; border.color: hue
        RowLayout {
            id: verdictRow
            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: Ui.gapS }
            spacing: Ui.gapS
            UiText {
                Layout.fillWidth: true
                role: "bodyLarge"; font.bold: true
                text: parent.parent.d ? (parent.parent.d.level === "stop" ? "■ " : parent.parent.d.level === "warn" ? "▲ " : "● ") + parent.parent.d.headline : ""
                color: parent.parent.hue
            }
            UiButton { size: "s"; text: "OPEN THE DOCTOR"; tone: "accent"; onClicked: { parent.parent.d.setOpen(true); panel.close() } }
        }
    }
    UiText {
        Layout.fillWidth: true
        visible: !Ui.short
        role: "caption"
        wrapMode: Text.WordWrap
        maximumLineCount: Ui.narrow ? 4 : 2
        text: "A drop is a click or crackle: the rig missed its deadline (an xrun). A cut is silence: the audio interface "
              + "left USB or PipeWire lost it. Each one is logged with what was going on, from the system's own logs."
    }
    UiText {
        visible: panel.events.length === 0
        Layout.fillWidth: true
        Layout.topMargin: Ui.gapXl
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WordWrap
        role: "bodyLarge"
        color: Ui.c.dark_foreground
        text: "Nothing logged: no drops or cuts since the log began."
    }
    UiList {
        Layout.fillWidth: true
        Layout.fillHeight: true
        visible: panel.events.length > 0
        model: panel.events
        delegate: Rectangle {
            id: row
            required property var modelData
            readonly property string tone: panel.hue(modelData.kind)
            width: ListView.view.width
            height: body.implicitHeight + 2 * Ui.gapM
            radius: Ui.radiusM
            color: Ui.c.lighter_background
            border.width: Ui.line
            border.color: Qt.alpha(Ui.tone(tone), 0.5)

            RowLayout {
                id: body
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: Ui.gapM }
                spacing: Ui.gapM
                ColumnLayout {  // when, and what kind: a column of its own with room
                    visible: !Ui.narrow
                    Layout.alignment: Qt.AlignTop
                    Layout.preferredWidth: Ui.dp(130)
                    Layout.maximumWidth: Ui.dp(130)
                    spacing: Ui.gapXs
                    UiChip { Layout.maximumWidth: parent.width; text: row.modelData.kind.toUpperCase(); tone: row.tone; filled: true; size: "s" }
                    UiText { Layout.fillWidth: true; role: "body"; text: row.modelData.when }
                    UiText { Layout.fillWidth: true; role: "caption"; text: row.modelData.ago + " ago" }
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.alignment: Qt.AlignTop
                    spacing: Ui.gapXs
                    RowLayout {  // a narrow window: kind and time on one line over the text
                        visible: Ui.narrow
                        Layout.fillWidth: true
                        spacing: Ui.gapS
                        UiChip { text: row.modelData.kind.toUpperCase(); tone: row.tone; filled: true; size: "s" }
                        UiText { Layout.fillWidth: true; role: "caption"; text: row.modelData.when + "  ·  " + row.modelData.ago + " ago" }
                    }
                    UiText {
                        Layout.fillWidth: true
                        role: "bodyLarge"
                        font.bold: true
                        color: Ui.c.bright_foreground
                        wrapMode: Text.WordWrap
                        text: row.modelData.title + (row.modelData.count > 1 && row.modelData.kind !== "cut" ? "  ×" + row.modelData.count : "")
                              + (row.modelData.length ? "  ·  " + row.modelData.length : "")
                    }
                    Repeater {  // the likely cause first, then the other clues
                        model: row.modelData.clues
                        UiText {
                            required property var modelData
                            required property int index
                            Layout.fillWidth: true
                            wrapMode: Text.WordWrap
                            text: (index === 0 ? "Likely: " : "Also: ") + modelData
                            color: index === 0 ? Ui.c.foreground : Ui.c.dark_foreground
                        }
                    }
                    Repeater {  // the rest of an incident: a hub takes its devices with it
                        model: row.modelData.parts
                        UiText {
                            required property var modelData
                            Layout.fillWidth: true
                            role: "caption"
                            wrapMode: Text.WordWrap
                            text: "· " + modelData
                        }
                    }
                    UiText {
                        visible: !!row.modelData.context
                        Layout.fillWidth: true
                        role: "caption"
                        wrapMode: Text.WordWrap
                        text: row.modelData.context || ""
                    }
                }
            }
        }
    }
}
