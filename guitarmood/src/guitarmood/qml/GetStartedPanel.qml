import QtQuick
import QtQuick.Layouts

// GET STARTED: from nothing to a first scored pass and a kept Take (onboarding.py, D70). Each step
// is ticked from what's on disk; its button opens the panel where it's done (and closes this one).
Rectangle {
    id: panel
    required property var c
    required property real u
    required property string fontFamily
    readonly property var gs: getStarted
    readonly property var rows: gs ? gs.steps : []
    signal close()
    signal open(string action)

    color: Qt.alpha(c.darker_background, 0.94)
    MouseArea { anchors.fill: parent }
    onVisibleChanged: if (gs) gs.setOpen(visible)

    component Btn: Rectangle {
        id: btn
        property string text
        property color hue: panel.c.selection
        property bool primary: false
        signal hit()
        implicitWidth: label.implicitWidth + 26 * panel.u
        implicitHeight: label.implicitHeight + 14 * panel.u
        radius: 8 * panel.u
        color: primary ? Qt.alpha(hue, area.containsMouse ? 0.38 : 0.24) : area.containsMouse ? panel.c.lighter_background : "transparent"
        border.width: Math.max(1, panel.u)
        border.color: hue
        Text { id: label; anchors.centerIn: parent; text: btn.text; color: btn.primary ? panel.c.bright_foreground : panel.c.foreground
               font { family: panel.fontFamily; pixelSize: 13 * panel.u; bold: true; letterSpacing: 0.8 * panel.u } }
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: btn.hit() }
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
                    text: "GET STARTED"
                    color: panel.c.bright_foreground
                    font { family: panel.fontFamily; pixelSize: 22 * panel.u; bold: true; letterSpacing: 2 * panel.u }
                }
                Text {
                    text: panel.gs ? panel.gs.done + " of " + panel.gs.total : ""
                    color: panel.gs && panel.gs.complete ? panel.c.green : panel.c.dark_foreground
                    font { family: panel.fontFamily; pixelSize: 15 * panel.u; bold: true }
                }
                Item { Layout.fillWidth: true }
                Btn { text: "Close  (Esc)"; onHit: panel.close() }
            }
            Rectangle {  // progress
                Layout.fillWidth: true
                implicitHeight: Math.max(3, 6 * panel.u)
                radius: height / 2
                color: panel.c.lighter_background
                Rectangle {
                    width: panel.gs && panel.gs.total ? parent.width * panel.gs.done / panel.gs.total : 0
                    height: parent.height; radius: parent.radius
                    color: panel.gs && panel.gs.complete ? panel.c.green : panel.c.accent
                    Behavior on width { NumberAnimation { duration: 240 } }
                }
            }

            Item {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.minimumHeight: 80 * panel.u
                ScrollMark { flick: flick; u: panel.u; color: panel.c.foreground; x: parent.width + 11 * panel.u - width / 2; height: parent.height }
                Flickable {
                    id: flick
                    anchors.fill: parent
                    clip: true
                    contentWidth: width
                    contentHeight: body.implicitHeight
                    boundsBehavior: Flickable.StopAtBounds

                    ColumnLayout {
                        id: body
                        width: flick.width
                        spacing: 10 * panel.u

                        Text {
                            visible: !!panel.gs && !panel.gs.complete
                            Layout.fillWidth: true; wrapMode: Text.WordWrap
                            text: "From a new rig to your first scored pass and a Take you keep. Each step ticks itself off when "
                                  + "GuitarMood finds it done, so do them in any order, and come back with ? or F1."
                            color: panel.c.dark_foreground; font { family: panel.fontFamily; pixelSize: 13 * panel.u }
                        }

                        Rectangle {  // all done
                            visible: !!panel.gs && panel.gs.complete
                            Layout.fillWidth: true
                            implicitHeight: doneCol.implicitHeight + 24 * panel.u
                            radius: 10 * panel.u
                            color: Qt.alpha(panel.c.green, 0.12)
                            border.width: Math.max(1, panel.u); border.color: panel.c.green
                            ColumnLayout {
                                id: doneCol
                                anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: 14 * panel.u }
                                spacing: 8 * panel.u
                                Text {
                                    Layout.fillWidth: true; wrapMode: Text.WordWrap
                                    text: "You're all set. Nice playing!"
                                    color: panel.c.bright_foreground; font { family: panel.fontFamily; pixelSize: 19 * panel.u; bold: true }
                                }
                                Text {
                                    Layout.fillWidth: true; wrapMode: Text.WordWrap
                                    text: "The pedal, your guitar, a song with its Backing, a Section, a scored pass and a kept Take: "
                                          + "the whole loop works. From here SHORTS (S) is home: pick a Section, practise it, and keep the Takes you like."
                                    color: panel.c.foreground; font { family: panel.fontFamily; pixelSize: 14 * panel.u }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: 10 * panel.u
                                    Text {
                                        Layout.fillWidth: true; wrapMode: Text.WordWrap
                                        text: panel.gs && panel.gs.dismissed ? "The footer chip stays hidden for good. ? or F1 opens this again."
                                              : "The footer chip has gone. Hide it for good, and it stays gone even if a step un-ticks later (say you clear your songs)."
                                        color: panel.c.dark_foreground; font { family: panel.fontFamily; pixelSize: 12 * panel.u }
                                    }
                                    Btn { visible: !!panel.gs && !panel.gs.dismissed; text: "HIDE THE CHIP FOR GOOD"; hue: panel.c.green
                                          primary: true; onHit: panel.gs.setDismissed(true) }
                                }
                            }
                        }

                        Repeater {
                            model: panel.rows
                            Rectangle {
                                id: row
                                required property var modelData
                                required property int index
                                readonly property bool done: modelData.done
                                readonly property bool next: modelData.next
                                Layout.fillWidth: true
                                implicitHeight: stepRow.implicitHeight + 18 * panel.u
                                radius: 10 * panel.u
                                color: next ? Qt.alpha(panel.c.accent, 0.12) : panel.c.lighter_background
                                border.width: Math.max(1, (next ? 2 : 1) * panel.u)
                                border.color: next ? panel.c.accent : done ? Qt.alpha(panel.c.green, 0.45) : panel.c.selection

                                RowLayout {
                                    id: stepRow
                                    anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: 12 * panel.u }
                                    spacing: 14 * panel.u
                                    Rectangle {  // a tick, or the step's number
                                        Layout.alignment: Qt.AlignTop
                                        Layout.topMargin: 2 * panel.u
                                        implicitWidth: 30 * panel.u; implicitHeight: implicitWidth; radius: width / 2
                                        color: row.done ? Qt.alpha(panel.c.green, 0.25) : row.next ? Qt.alpha(panel.c.accent, 0.3) : "transparent"
                                        border.width: Math.max(1, 1.5 * panel.u)
                                        border.color: row.done ? panel.c.green : row.next ? panel.c.accent : panel.c.selection
                                        Text { anchors.centerIn: parent; text: row.done ? "✓" : String(row.index + 1)
                                               color: row.done ? panel.c.green : row.next ? panel.c.bright_foreground : panel.c.dark_foreground
                                               font { family: panel.fontFamily; pixelSize: 15 * panel.u; bold: true } }
                                    }
                                    ColumnLayout {
                                        Layout.fillWidth: true
                                        spacing: 3 * panel.u
                                        RowLayout {
                                            Layout.fillWidth: true
                                            spacing: 8 * panel.u
                                            Text {
                                                Layout.fillWidth: true; wrapMode: Text.WordWrap
                                                text: row.modelData.title
                                                color: row.done ? panel.c.foreground : panel.c.bright_foreground
                                                font { family: panel.fontFamily; pixelSize: 16 * panel.u; bold: true }
                                            }
                                            Text {
                                                visible: !row.modelData.required
                                                text: "OPTIONAL"
                                                color: panel.c.dark_foreground
                                                font { family: panel.fontFamily; pixelSize: 11 * panel.u; bold: true; letterSpacing: 1.2 * panel.u }
                                            }
                                        }
                                        Text {
                                            Layout.fillWidth: true; wrapMode: Text.WordWrap
                                            text: row.modelData.why
                                            color: panel.c.dark_foreground
                                            font { family: panel.fontFamily; pixelSize: 13 * panel.u }
                                        }
                                        Text {
                                            Layout.fillWidth: true; wrapMode: Text.WordWrap
                                            text: (row.done ? "done · " : "") + row.modelData.detail
                                            color: row.done ? panel.c.green : row.next ? panel.c.accent : panel.c.foreground
                                            font { family: panel.fontFamily; pixelSize: 12 * panel.u; bold: row.next }
                                        }
                                    }
                                    Btn {
                                        Layout.alignment: Qt.AlignVCenter
                                        text: row.modelData.label
                                        primary: row.next
                                        hue: row.next ? panel.c.accent : panel.c.selection
                                        onHit: panel.open(row.modelData.action)
                                    }
                                }
                            }
                        }

                        Text {
                            Layout.fillWidth: true; Layout.topMargin: 10 * panel.u
                            text: "GOOD TO KNOW"
                            color: panel.c.dark_foreground
                            font { family: panel.fontFamily; pixelSize: 13 * panel.u; bold: true; letterSpacing: 2 * panel.u }
                        }
                        Repeater {
                            model: panel.gs ? panel.gs.goodToKnow : []
                            RowLayout {
                                id: tip
                                required property var modelData
                                Layout.fillWidth: true
                                spacing: 12 * panel.u
                                Rectangle {
                                    implicitWidth: 30 * panel.u; implicitHeight: keyText.implicitHeight + 6 * panel.u
                                    radius: 5 * panel.u
                                    color: tip.modelData.key ? panel.c.lighter_background : "transparent"
                                    border.width: tip.modelData.key ? Math.max(1, panel.u) : 0; border.color: panel.c.selection
                                    Text { id: keyText; anchors.centerIn: parent; text: tip.modelData.key; color: panel.c.foreground
                                           font { family: panel.fontFamily; pixelSize: 13 * panel.u; bold: true } }
                                }
                                Text {
                                    Layout.fillWidth: true; wrapMode: Text.WordWrap
                                    text: "<b>" + tip.modelData.title + "</b>  " + tip.modelData.why
                                    textFormat: Text.StyledText
                                    color: panel.c.foreground
                                    font { family: panel.fontFamily; pixelSize: 13 * panel.u }
                                }
                                Btn { text: "OPEN"; onHit: panel.open(tip.modelData.action) }
                            }
                        }

                        RowLayout {  // hide the chip before the end, or bring it back
                            visible: !!panel.gs && !panel.gs.complete
                            Layout.fillWidth: true; Layout.topMargin: 8 * panel.u
                            spacing: 10 * panel.u
                            Text {
                                Layout.fillWidth: true; wrapMode: Text.WordWrap
                                text: panel.gs && panel.gs.dismissed ? "The footer chip is hidden. ? or F1 still opens this."
                                      : "Know your way around already? Hide the footer chip; ? or F1 still opens this."
                                color: panel.c.dark_foreground; font { family: panel.fontFamily; pixelSize: 12 * panel.u }
                            }
                            Btn { text: panel.gs && panel.gs.dismissed ? "SHOW THE CHIP" : "HIDE THE CHIP"
                                  onHit: panel.gs.setDismissed(!panel.gs.dismissed) }
                        }
                    }
                }
            }
        }
    }
}
