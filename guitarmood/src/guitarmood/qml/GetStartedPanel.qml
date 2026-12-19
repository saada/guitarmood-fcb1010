import QtQuick
import QtQuick.Layouts

// GET STARTED: from nothing to a first scored pass and a kept Take (onboarding.py, D70). Each step
// is ticked from what's on disk; its button opens the panel where it's done (and closes this one).
//
// On the responsive primitives (D95, qml/README-UI.md): a UiModal with the count and a progress bar
// under the title, the steps in a UiGrid (two across with room, one on a half tile), each step's
// button beside its text or under it on a narrow card, and hiding the footer chip in the footer, so
// it never scrolls away.
UiModal {
    id: panel
    readonly property var gs: getStarted
    readonly property var rows: gs ? gs.steps : []
    signal open(string action)

    title: "GET STARTED"
    subtitle: (panel.gs ? panel.gs.done + " of " + panel.gs.total + " done · " : "")
              + "from a new rig to your first scored pass and a Take you keep"
    accent: panel.gs && panel.gs.complete ? Ui.c.green : Ui.c.accent
    maxWidth: 1100
    onVisibleChanged: if (gs) gs.setOpen(visible)

    // the footer chip: hide it for good once done, or hide and show it before
    footerText: !panel.gs || Ui.short ? ""  // a short window: the button says it
              : panel.gs.complete ? (panel.gs.dismissed ? "The footer chip stays hidden for good. ? or F1 opens this again."
                                    : "The footer chip has gone. Hide it for good, and it stays gone even if a step un-ticks later (say you clear your songs).")
              : panel.gs.dismissed ? "The footer chip is hidden. ? or F1 still opens this."
              : "Know your way around already? Hide the footer chip; ? or F1 still opens this."
    actions: [
        UiButton {
            visible: !!panel.gs && !(panel.gs.complete && panel.gs.dismissed)
            text: !panel.gs ? "" : panel.gs.complete ? "HIDE THE CHIP FOR GOOD" : panel.gs.dismissed ? "SHOW THE CHIP" : "HIDE THE CHIP"
            primary: !!panel.gs && panel.gs.complete
            tone: panel.gs && panel.gs.complete ? "good" : "neutral"
            action: true
            onClicked: panel.gs.complete ? panel.gs.setDismissed(true) : panel.gs.setDismissed(!panel.gs.dismissed)
        }
    ]
    tools: [
        Rectangle {  // progress
            width: parent ? parent.width : 0
            height: Math.max(4, Ui.dp(6))
            radius: height / 2
            color: Ui.c.lighter_background
            Rectangle {
                width: panel.gs && panel.gs.total ? parent.width * panel.gs.done / panel.gs.total : 0
                height: parent.height; radius: parent.radius
                color: panel.gs && panel.gs.complete ? Ui.c.green : Ui.c.accent
                Behavior on width { NumberAnimation { duration: 240 } }
            }
        }
    ]

    UiText {
        visible: !!panel.gs && !panel.gs.complete && !Ui.short
        Layout.fillWidth: true
        role: "caption"
        wrapMode: Text.WordWrap
        text: "Each step ticks itself off when GuitarMood finds it done, so do them in any order, and come back with ? or F1."
    }

    Rectangle {  // all done
        visible: !!panel.gs && panel.gs.complete
        Layout.fillWidth: true
        implicitHeight: doneCol.implicitHeight + 2 * Ui.gapM
        radius: Ui.radiusM
        color: Qt.alpha(Ui.c.green, 0.12)
        border.width: Ui.line; border.color: Ui.c.green
        ColumnLayout {
            id: doneCol
            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: Ui.gapM }
            spacing: Ui.gapS
            UiText { Layout.fillWidth: true; role: "title"; wrapMode: Text.WordWrap; text: "You're all set. Nice playing!" }
            UiText { Layout.fillWidth: true; wrapMode: Text.WordWrap; visible: !Ui.short
                     text: "The pedal, your guitar, a song with its Backing, a Section, a scored pass and a kept Take: "
                           + "the whole loop works. From here SHORTS (S) is home: pick a Section, practise it, and keep the Takes you like." }
        }
    }

    UiGrid {
        id: steps
        Layout.fillWidth: true
        minCell: 470
        maxColumns: 2
        equalHeights: false  // a row's two cards still match (fillHeight); rows keep their own height
        // from the grid's width, not the card's: settled before the cards are laid out
        readonly property bool stack: (width - (columns - 1) * columnSpacing) / columns < Ui.dp(440)
        Repeater {
            model: panel.rows
            Rectangle {
                id: row
                required property var modelData
                required property int index
                readonly property bool done: modelData.done
                readonly property bool next: modelData.next
                readonly property bool stack: steps.stack  // the button under the text
                Layout.fillWidth: true
                Layout.fillHeight: true
                implicitHeight: stepRow.implicitHeight + 2 * Ui.gapM
                radius: Ui.radiusM
                color: next ? Qt.alpha(Ui.c.accent, 0.12) : Ui.c.lighter_background
                border.width: next ? Math.max(2, 2 * Ui.line) : Ui.line
                border.color: next ? Ui.c.accent : done ? Qt.alpha(Ui.c.green, 0.45) : Ui.c.selection

                RowLayout {
                    id: stepRow
                    anchors { left: parent.left; right: parent.right; top: parent.top; margins: Ui.gapM }
                    spacing: Ui.gapM
                    Rectangle {  // a tick, or the step's number
                        Layout.alignment: Qt.AlignTop
                        implicitWidth: Math.max(26, Ui.dp(30)); implicitHeight: implicitWidth; radius: width / 2
                        color: row.done ? Qt.alpha(Ui.c.green, 0.25) : row.next ? Qt.alpha(Ui.c.accent, 0.3) : "transparent"
                        border.width: Math.max(1, Ui.dp(1.5))
                        border.color: row.done ? Ui.c.green : row.next ? Ui.c.accent : Ui.c.selection
                        UiText { anchors.centerIn: parent; role: "bodyLarge"; font.bold: true
                                 text: row.done ? "✓" : String(row.index + 1)
                                 color: row.done ? Ui.c.green : row.next ? Ui.c.bright_foreground : Ui.c.dark_foreground }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: Ui.gapXs
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: Ui.gapS
                            UiText { Layout.fillWidth: true; role: "bodyLarge"; font.bold: true; wrapMode: Text.WordWrap
                                     text: row.modelData.title
                                     color: row.done ? Ui.c.foreground : Ui.c.bright_foreground }
                            UiChip { visible: !row.modelData.required; Layout.alignment: Qt.AlignTop; text: "OPTIONAL"; size: "s" }
                        }
                        UiText { Layout.fillWidth: true; role: "caption"; wrapMode: Text.WordWrap; text: row.modelData.why }
                        UiText {
                            Layout.fillWidth: true; wrapMode: Text.WordWrap
                            role: "caption"
                            font.bold: row.next
                            text: (row.done ? "done · " : "") + row.modelData.detail
                            color: row.done ? Ui.c.green : row.next ? Ui.c.accent : Ui.c.foreground
                        }
                        UiButton {  // a narrow card: under the text
                            visible: row.stack
                            Layout.alignment: Qt.AlignRight
                            Layout.maximumWidth: parent.width
                            text: row.modelData.label
                            primary: row.next
                            tone: row.next ? "accent" : "neutral"
                            onClicked: panel.open(row.modelData.action)
                        }
                    }
                    UiButton {
                        visible: !row.stack
                        Layout.alignment: Qt.AlignVCenter
                        Layout.maximumWidth: stepRow.width * 0.4
                        text: row.modelData.label
                        primary: row.next
                        tone: row.next ? "accent" : "neutral"
                        onClicked: panel.open(row.modelData.action)
                    }
                }
            }
        }
    }

    UiText {
        Layout.fillWidth: true
        Layout.topMargin: Ui.gapS
        role: "label"
        text: "GOOD TO KNOW"
    }
    UiGrid {
        Layout.fillWidth: true
        minCell: 470
        maxColumns: 2
        equalHeights: false
        Repeater {
            model: panel.gs ? panel.gs.goodToKnow : []
            RowLayout {
                id: tip
                required property var modelData
                Layout.fillWidth: true
                Layout.alignment: Qt.AlignTop
                spacing: Ui.gapM
                Rectangle {  // the key, if it has one
                    Layout.alignment: Qt.AlignTop
                    implicitWidth: Math.max(Ui.dp(34), keyText.implicitWidth + Ui.gapS); implicitHeight: keyText.implicitHeight + Ui.gapXs * 1.5
                    radius: Ui.radiusS
                    color: tip.modelData.key ? Ui.c.lighter_background : "transparent"
                    border.width: tip.modelData.key ? Ui.line : 0; border.color: Ui.c.selection
                    UiText { id: keyText; anchors.centerIn: parent; role: "body"; font.bold: true; text: tip.modelData.key || "" }
                }
                UiText {
                    Layout.fillWidth: true; wrapMode: Text.WordWrap
                    textFormat: Text.StyledText
                    text: "<b>" + tip.modelData.title + "</b>  " + tip.modelData.why
                }
                UiButton { Layout.alignment: Qt.AlignTop; size: "s"; text: "OPEN"; onClicked: panel.open(tip.modelData.action) }
            }
        }
    }
}
