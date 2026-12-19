import QtQuick
import QtQuick.Layouts

// History: every change GuitarMood made, newest first, each one undoable (history.py, D69).
// Sections and guitar profiles go back in place at once; a tone install is undone by a revert PR
// and the same restart as an install.
Rectangle {
    id: panel
    required property var c
    required property real u
    required property string fontFamily
    readonly property var rows: undoHistory ? undoHistory.entries : []
    signal close()

    color: Qt.alpha(c.darker_background, 0.94)
    MouseArea { anchors.fill: parent }
    onVisibleChanged: if (visible && undoHistory) undoHistory.refresh()

    function hue(kind) {
        return kind === "section" ? c.cyan : kind === "guitar" ? c.green : kind === "tone" ? c.magenta : kind === "tab" ? c.yellow : kind === "knob" ? c.orange : c.foreground
    }

    component Btn: Rectangle {
        id: btn
        property string text
        property bool live: true
        signal hit()
        implicitWidth: label.implicitWidth + 26 * panel.u
        implicitHeight: label.implicitHeight + 14 * panel.u
        radius: 8 * panel.u
        opacity: live ? 1 : 0.4
        color: area.containsMouse && live ? panel.c.lighter_background : "transparent"
        border.width: Math.max(1, panel.u)
        border.color: panel.c.selection
        Text { id: label; anchors.centerIn: parent; text: btn.text; color: panel.c.foreground
               font { family: panel.fontFamily; pixelSize: 13 * panel.u; bold: true; letterSpacing: 0.8 * panel.u } }
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; enabled: btn.live
                    cursorShape: Qt.PointingHandCursor; onClicked: btn.hit() }
    }

    Rectangle {
        anchors.centerIn: parent
        width: Math.min(parent.width - 60 * panel.u, 1000 * panel.u)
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
                spacing: 10 * panel.u
                Text {
                    text: "HISTORY"
                    color: panel.c.bright_foreground
                    font { family: panel.fontFamily; pixelSize: 22 * panel.u; bold: true; letterSpacing: 2 * panel.u }
                }
                Item { Layout.fillWidth: true }
                Btn { text: "Undo  (Ctrl+Z)"; live: !!undoHistory && !!undoHistory.undoTitle && !undoHistory.busy
                      onHit: undoHistory.undoLast() }
                Btn { text: "Redo  (Ctrl+Shift+Z)"; live: !!undoHistory && !!undoHistory.redoTitle && !undoHistory.busy
                      onHit: undoHistory.redoLast() }
                Btn { text: "Close  (Esc)"; onHit: panel.close() }
            }
            Text {
                Layout.fillWidth: true; wrapMode: Text.WordWrap
                text: "Every change made here is kept, so any of them can be taken back. Sections and guitars go back at once, "
                      + "and an undo can be redone. A tone from VIBE is undone by a pull request that reverts it, then the rig "
                      + "restarts on the presets from before, as after an install."
                color: panel.c.dark_foreground; font { family: panel.fontFamily; pixelSize: 13 * panel.u }
            }
            Text {
                visible: !!undoHistory && !!(undoHistory.busy || undoHistory.message)
                Layout.fillWidth: true; wrapMode: Text.WordWrap
                text: undoHistory ? (undoHistory.busy || undoHistory.message) : ""
                color: undoHistory && undoHistory.busy ? panel.c.yellow
                     : /couldn't|gone/i.test(text) ? panel.c.red : panel.c.green
                font { family: panel.fontFamily; pixelSize: 14 * panel.u; bold: true }
            }
            Rectangle { Layout.fillWidth: true; height: Math.max(1, panel.u); color: panel.c.selection }

            Text {
                visible: panel.rows.length === 0
                Layout.fillWidth: true; Layout.topMargin: 30 * panel.u
                horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap
                text: "Nothing yet. Saving a Section, calibrating a guitar or installing a tone from VIBE shows up here."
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
                    spacing: 8 * panel.u
                    model: panel.rows
                    delegate: Rectangle {
                        id: row
                        required property var modelData
                        width: list.width
                        height: body.implicitHeight + 18 * panel.u
                        radius: 10 * panel.u
                        color: panel.c.lighter_background
                        opacity: modelData.undone ? 0.55 : 1
                        border.width: Math.max(1, panel.u)
                        border.color: Qt.alpha(panel.hue(modelData.kind), modelData.undone ? 0.2 : 0.5)

                        RowLayout {
                            id: body
                            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: 10 * panel.u }
                            spacing: 14 * panel.u
                            Rectangle {
                                Layout.preferredWidth: 84 * panel.u
                                implicitHeight: kind.implicitHeight + 6 * panel.u
                                radius: 5 * panel.u
                                color: Qt.alpha(panel.hue(row.modelData.kind), 0.22)
                                Text { id: kind; anchors.centerIn: parent; text: row.modelData.label
                                       color: panel.hue(row.modelData.kind)
                                       font { family: panel.fontFamily; pixelSize: 11 * panel.u; bold: true; letterSpacing: 1.2 * panel.u } }
                            }
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 2 * panel.u
                                Text {
                                    Layout.fillWidth: true; wrapMode: Text.WordWrap
                                    text: row.modelData.title
                                    color: row.modelData.isUndo ? panel.c.foreground : panel.c.bright_foreground
                                    font { family: panel.fontFamily; pixelSize: 15 * panel.u; bold: !row.modelData.isUndo
                                           strikeout: row.modelData.undone }
                                }
                                Text {
                                    text: row.modelData.when + "  ·  " + row.modelData.ago
                                          + (row.modelData.pr ? "  ·  PR #" + row.modelData.pr : "")
                                          + (row.modelData.undone ? "  ·  undone" : "")
                                    color: panel.c.dark_foreground
                                    font { family: panel.fontFamily; pixelSize: 12 * panel.u }
                                }
                            }
                            Btn {
                                visible: !!row.modelData.action
                                text: row.modelData.action + (row.modelData.kind === "tone" ? "  ·  restarts the rig" : "")
                                live: !!undoHistory && !undoHistory.busy
                                onHit: undoHistory.undo(row.modelData.id)
                            }
                        }
                    }
                }
            }
        }
    }
}
