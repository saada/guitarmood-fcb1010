import QtQuick
import QtQuick.Layouts

// History: every change GuitarMood made, newest first, each one undoable (history.py, D69).
// Sections and guitar profiles go back in place at once; a tone install is undone by a revert PR
// and the same restart as an install.
//
// The reference migration onto the responsive primitives (D93, qml/README-UI.md): a UiModal (header
// and actions always on screen, full-window on a small tile), its body a UiList of rows that put
// their button under the text on a narrow window. No n * u sizes: Ui's tokens only.
UiModal {
    id: panel
    objectName: "historyPanel"
    readonly property var rows: undoHistory ? undoHistory.entries : []
    readonly property bool busy: !!undoHistory && !!undoHistory.busy

    title: "History"
    maxWidth: 1000
    scrollBody: false
    onVisibleChanged: if (visible && undoHistory) undoHistory.refresh()
    footerText: undoHistory ? (undoHistory.busy || undoHistory.message || "") : ""
    footerTone: undoHistory && undoHistory.busy ? "warn" : /couldn't|gone/i.test(footerText) ? "bad" : "good"
    actions: [
        UiButton { text: "Undo"; hint: "Ctrl+Z"; primary: true; tone: "accent"; action: true
                   enabled: !!undoHistory && !!undoHistory.undoTitle && !panel.busy
                   onClicked: undoHistory.undoLast() },
        UiButton { text: "Redo"; hint: "Ctrl+Shift+Z"; action: true
                   enabled: !!undoHistory && !!undoHistory.redoTitle && !panel.busy
                   onClicked: undoHistory.redoLast() }
    ]

    component UndoButton: UiButton {  // a row's own undo (or redo)
        property var entry: ({})
        text: (entry.action || "") + (entry.restarts ? " and restart the rig" : "")
        enabled: !panel.busy
        onClicked: undoHistory.undo(entry.id)
    }

    function icon(kind) {
        return ({ section: "metronome", guitar: "guitar", tone: "sliders", tab: "note", knob: "pedal" })[kind] || "clock"
    }

    UiText {
        visible: panel.rows.length === 0
        Layout.fillWidth: true
        Layout.topMargin: Ui.gapXl
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WordWrap
        role: "bodyLarge"
        color: Ui.c.dark_foreground
        text: "Nothing to take back yet. Turn a knob or say a word in Tone and it shows up here."
    }
    UiList {
        id: list
        Layout.fillWidth: true
        Layout.fillHeight: true
        model: panel.rows
        delegate: Rectangle {
            id: row
            required property var modelData
            readonly property bool undone: !!modelData.undone
            width: ListView.view.width
            height: body.implicitHeight + 2 * Ui.gapS
            radius: Ui.radiusM
            color: Ui.c.lighter_background

            RowLayout {
                id: body
                anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: Ui.gapM }
                spacing: Ui.gapM
                UiIcon {
                    Layout.alignment: Qt.AlignTop
                    Layout.topMargin: Ui.gapXs
                    name: panel.icon(row.modelData.kind); size: Ui.title
                    color: row.undone ? Ui.c.dark_foreground : Ui.c.foreground
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: Ui.gapXs / 2
                    UiText {
                        Layout.fillWidth: true
                        role: "bodyLarge"
                        wrapMode: Text.WordWrap
                        maximumLineCount: 3
                        text: row.modelData.title
                        color: row.undone || row.modelData.isUndo ? Ui.c.foreground : Ui.c.bright_foreground
                        font.strikeout: row.undone
                    }
                    UiText {
                        Layout.fillWidth: true
                        role: "caption"
                        text: row.undone ? "Undone" : row.modelData.when + ", " + row.modelData.ago
                    }
                    UndoButton {  // a narrow window: the button under the text
                        entry: row.modelData
                        visible: Ui.narrow && !!row.modelData.action
                        Layout.maximumWidth: parent.width
                    }
                }
                UndoButton {
                    entry: row.modelData
                    visible: !Ui.narrow && !!row.modelData.action
                    Layout.maximumWidth: body.width * 0.5
                }
            }
        }
    }
}
