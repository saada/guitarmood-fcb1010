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

    title: "HISTORY"
    subtitle: "Every change made here is kept, so any of them can be taken back"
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
        text: (entry.action || "") + (entry.kind === "tone" ? " · restarts the rig" : "")
        enabled: !panel.busy
        onClicked: undoHistory.undo(entry.id)
    }

    function hue(kind) {
        return kind === "section" ? "info" : kind === "guitar" ? "good" : kind === "tone" ? "magic" : kind === "tab" ? "warn" : kind === "knob" ? "orange" : "neutral"
    }

    UiText {
        Layout.fillWidth: true
        visible: !Ui.short
        role: "caption"
        wrapMode: Text.WordWrap
        maximumLineCount: Ui.narrow ? 3 : 2
        text: "Sections and guitars go back at once, and an undo can be redone. A tone from VIBE is undone by a "
              + "pull request that reverts it, then the rig restarts on the presets from before, as after an install."
    }
    UiText {
        visible: panel.rows.length === 0
        Layout.fillWidth: true
        Layout.topMargin: Ui.gapXl
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WordWrap
        role: "bodyLarge"
        color: Ui.c.dark_foreground
        text: "Nothing yet. Saving a Section, calibrating a guitar or installing a tone from VIBE shows up here."
    }
    UiList {
        id: list
        Layout.fillWidth: true
        Layout.fillHeight: true
        model: panel.rows
        delegate: Rectangle {
            id: row
            required property var modelData
            readonly property string tone: panel.hue(modelData.kind)
            width: ListView.view.width
            height: body.implicitHeight + 2 * Ui.gapS
            radius: Ui.radiusM
            color: Ui.c.lighter_background
            opacity: modelData.undone ? 0.55 : 1
            border.width: Ui.line
            border.color: Qt.alpha(Ui.tone(tone), modelData.undone ? 0.2 : 0.5)

            RowLayout {
                id: body
                anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: Ui.gapS }
                spacing: Ui.gapM
                UiChip {
                    Layout.preferredWidth: Ui.dp(84)
                    Layout.alignment: Qt.AlignTop
                    text: row.modelData.label
                    tone: row.tone; filled: true; size: "s"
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
                        color: row.modelData.isUndo ? Ui.c.foreground : Ui.c.bright_foreground
                        font.bold: !row.modelData.isUndo
                        font.strikeout: !!row.modelData.undone
                    }
                    UiText {
                        Layout.fillWidth: true
                        role: "caption"
                        text: row.modelData.when + "  ·  " + row.modelData.ago
                              + (row.modelData.pr ? "  ·  PR #" + row.modelData.pr : "")
                              + (row.modelData.undone ? "  ·  undone" : "")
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
                    Layout.maximumWidth: body.width * 0.4
                }
            }
        }
    }
}
