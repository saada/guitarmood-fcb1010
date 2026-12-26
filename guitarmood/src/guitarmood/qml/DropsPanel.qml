import QtQuick
import QtQuick.Layouts

// Drops and cuts: every click, crackle and silence the rig had, when, and the likely cause
// (health.py, drops.py). Passive: journals, sysfs, /proc and pw-top. Nothing is added to the audio graph.
//
// On the responsive primitives (D95, qml/README-UI.md): a UiModal with the doctor's verdict (what to do now)
// over a UiList of incidents. A row is what happened, when, and its likely cause; press it for the rest.
UiModal {
    id: panel
    readonly property var h: health ? health.state : ({})
    readonly property var events: health ? health.events : []
    readonly property var doc: typeof doctor !== "undefined" ? doctor : null
    property string opened: ""  // the incident shown whole
    readonly property var troubles: [["audio", "Audio"], ["usb", "USB"], ["preset", "Preset"], ["disk", "Disk"]]  // right now
        .filter(function (p) { const x = panel.h[p[0]]; return !!x && (x.level === "warn" || x.level === "bad") })
        .map(function (p) { return p[1] + ": " + (panel.h[p[0]].detail || "needs a look") })

    title: "Dropouts"
    maxWidth: 1100
    scrollBody: false
    accent: Ui.c.orange
    actions: [
        UiButton { text: "Clear the log"; action: true; visible: panel.events.length > 0; onClicked: health.clearEvents() }
    ]

    function hue(kind) {
        return kind === "cut" ? "red" : kind === "silence" ? "magenta" : kind === "drop" ? "orange" : kind === "usb" ? "yellow" : "cyan"
    }
    function icon(kind) {
        return kind === "cut" ? "close" : kind === "silence" ? "mic" : kind === "drop" ? "bolt" : kind === "usb" ? "warn" : "sliders"
    }

    Rectangle {  // the doctor's verdict first: this log explains the past, the doctor names what to do now
        id: verdict
        readonly property string level: panel.doc ? panel.doc.level : "ok"
        readonly property color hue: level === "stop" ? Ui.c.red : level === "warn" ? Ui.c.orange : live ? Ui.c.green : Ui.c.foreground
        readonly property bool live: typeof rig === "undefined" || !rig || !rig.status || rig.status.engine !== "demo"  // off isn't "all good"
        visible: !!panel.doc
        Layout.fillWidth: true
        implicitHeight: verdictRow.implicitHeight + 2 * Ui.gapM
        radius: Ui.radiusM
        color: Qt.alpha(hue, 0.14)
        RowLayout {
            id: verdictRow
            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: Ui.gapM }
            spacing: Ui.gapM
            UiIcon { visible: verdict.level !== "ok" || verdict.live; name: verdict.level === "ok" ? "check" : "warn"; size: Ui.headline; color: verdict.hue }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 0
                UiText { Layout.fillWidth: true; role: Ui.short ? "bodyLarge" : "title"; font.bold: true; wrapMode: Text.WordWrap; maximumLineCount: 2
                         text: panel.doc ? panel.doc.headline : ""; color: verdict.hue }
                Repeater { model: Ui.short ? 0 : panel.troubles.length
                           UiText { required property int index; Layout.fillWidth: true; color: Ui.c.light_foreground; text: panel.troubles[index] || "" } }
            }
            UiButton { text: "Open the doctor"; primary: verdict.level !== "ok"; tone: verdict.level === "ok" ? "neutral" : verdict.level === "stop" ? "bad" : "orange"
                       onClicked: { panel.doc.setOpen(true); panel.close() } }
        }
    }
    ColumnLayout {  // an empty log is good news
        visible: panel.events.length === 0
        Layout.fillWidth: true
        Layout.topMargin: Ui.short ? 0 : Ui.gapXl
        spacing: Ui.gapM
        UiIcon { Layout.alignment: Qt.AlignHCenter; name: "check"; size: Ui.display; color: Ui.c.green }
        UiText { Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter; role: "title"; text: "No drops or cuts" }
        UiText { Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; role: "bodyLarge"
                 text: "A click, a crackle or a silence shows up here with its likely cause." }
    }
    Item { visible: panel.events.length === 0; Layout.fillHeight: true }
    UiList {
        Layout.fillWidth: true
        Layout.fillHeight: true
        visible: panel.events.length > 0
        model: panel.events
        delegate: Rectangle {
            id: row
            required property var modelData
            readonly property color hue: Ui.tone(panel.hue(modelData.kind))
            readonly property bool open: panel.opened !== "" && panel.opened === key
            readonly property string key: modelData.id || modelData.when + modelData.title
            readonly property bool more: modelData.clues.length > 1 || (modelData.parts || []).length > 0 || !!modelData.context
            width: ListView.view.width
            height: body.implicitHeight + 2 * Ui.gapM
            radius: Ui.radiusM
            color: rowArea.containsMouse && more ? Ui.c.lighter_background : Ui.c.darker_background
            MouseArea { id: rowArea; anchors.fill: parent; hoverEnabled: true; enabled: row.more; cursorShape: Qt.PointingHandCursor
                        onClicked: panel.opened = row.open ? "" : row.key }
            RowLayout {
                id: body
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: Ui.gapM }
                spacing: Ui.gapM
                UiIcon { Layout.alignment: Qt.AlignTop; name: panel.icon(row.modelData.kind); size: Ui.title; color: row.hue }
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.alignment: Qt.AlignTop
                    spacing: Ui.gapXs
                    UiText {
                        Layout.fillWidth: true
                        role: "bodyLarge"
                        font.bold: true
                        color: Ui.c.bright_foreground
                        wrapMode: Text.WordWrap
                        text: row.modelData.title + (row.modelData.count > 1 && row.modelData.kind !== "cut" ? ", " + row.modelData.count + " times" : "")
                              + (row.modelData.length ? " (" + row.modelData.length + ")" : "")
                    }
                    UiText { Layout.fillWidth: true; visible: row.modelData.clues.length > 0; wrapMode: Text.WordWrap
                             text: { const c = row.modelData.clues[0] || ""; return c.indexOf("no clear cause") === 0 ? "N" + c.slice(1) : c ? "Likely " + c : "" } }
                    UiText { Layout.fillWidth: true; visible: Ui.narrow; text: row.modelData.when }
                    Repeater {  // opened: the other clues, the devices a hub took with it, what was running
                        model: !row.open ? [] : row.modelData.clues.slice(1).map(function (c) { return "Or " + c }).concat(row.modelData.parts || [])
                                                   .concat(row.modelData.context ? [row.modelData.context] : [])
                        UiText { required property string modelData; Layout.fillWidth: true; wrapMode: Text.WordWrap; text: modelData }
                    }
                }
                UiText { visible: !Ui.narrow; Layout.alignment: Qt.AlignTop; elide: Text.ElideNone; text: row.modelData.when }
                UiIcon { Layout.alignment: Qt.AlignTop; opacity: row.more ? 1 : 0; name: row.open ? "arrow-up" : "arrow-down"; size: Ui.bodyLarge }
            }
        }
    }
}
