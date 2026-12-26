import QtQuick
import QtQuick.Layouts

// A modal sheet over the board (D93): a header (title, subtitle, Close) and an action footer that
// always stay on screen, and a body between them that scrolls. It sizes itself from the window:
// a centred card up to maxWidth on a big screen, the whole window on a small or short one (xs, a
// narrow tile, under 560 px tall), so a button can never land outside it.
//
//   UiModal {
//       anchors.fill: parent
//       visible: win.historyOpen
//       title: "HISTORY"
//       subtitle: "Every change made here, undoable"
//       onClose: win.historyOpen = false
//       actions: [
//           UiButton { text: "Undo"; hint: "Ctrl+Z"; action: true; onClicked: undoHistory.undoLast() }
//       ]
//       UiText { Layout.fillWidth: true; wrapMode: Text.WordWrap; text: "…" }   // the body: a ColumnLayout
//   }
//
// Body: children go into a UiScroll (a ColumnLayout that scrolls): use Layout.fillWidth. With
// scrollBody: false the body is exactly the space between header and footer and never scrolls:
// put a ListView (with Layout.fillHeight) there for long lists.
// tools: items in a row under the title (tabs, a search field); they wrap on a narrow window.
// actions: the footer's buttons, right-aligned (the first is rightmost: put the main one first),
// wrapping onto more lines rather than escaping.
// footerText: a line at the footer's left (a status, a hint), elided.
// dismissOnScrim: a click on the dim backdrop outside the card closes it (a palette, a quick sheet).
// cardClicked(): a click on the card's own background (not on a control), e.g. to drop a selection.
// alignTop: the card sits near the top instead of centred (a search palette that grows as it fills).
// fitContent with scrollBody: false hugs the body's preferred height (a UiList with
// Layout.preferredHeight: its contentHeight), up to the window; the list scrolls beyond that.
// footerRole: the footer line's UiText role ("caption"; "body" for a question that must be read,
// an "upload anyway?"). footerInline: true puts the status line left of the actions on one row
// while they take under 60 % of it (a short window's height).
// page (D105): the panel is a mode's page, not a sheet. It fills the slot Main.qml gives it (between
// the mode bar and the foot strip) with no scrim and no card edge, and its Close reads "Back", since
// it goes back one level. closable: false on a mode's own root page (FILM's pre-flight, TONE).
// The Escape shortcut stays in Main.qml, next to the panel's open flag.
Rectangle {
    id: modal
    property string title: ""
    property string subtitle: ""
    property real maxWidth: 1000          // at Ui.scale 1
    property real maxHeight: 0            // 0: the window's height; else a cap (at Ui.scale 1)
    property bool fitContent: false       // a short body: the card hugs it (up to the window)
    property bool scrollBody: true
    property bool closable: true
    property string closeText: "Close"
    property string footerText: ""
    property string footerTone: ""
    property string footerRole: "caption"
    property bool footerInline: false     // the status line beside the actions when they leave it room
    property color accent: Ui.c.accent    // the light at the top of a sheet
    property bool dismissOnScrim: false   // a click outside the card closes it
    property bool alignTop: false         // the card near the top, not centred
    property bool page: false             // a mode's page (D105): fills its slot, no scrim, Close reads Back
    // the layout audit judges a page's actions as a panel's (audit/lint.py); a mode's root page has no Back
    property var audit: page ? (closable ? "page" : "page-root") : null
    default property alias body: scroll.content
    property alias tools: toolsFlow.data
    property alias actions: actionsFlow.data
    readonly property bool full: page || Ui.level === 0 || Ui.short || Ui.narrow
    readonly property alias card: card
    readonly property alias scroller: scroll
    signal close()
    signal cardClicked()

    // how it opens (D119): a sheet's card rises as the board dims; a page comes in with the shell (Main.qml)
    property real veil: 1
    color: page ? "transparent" : Qt.alpha(Ui.c.darker_background, 0.94 * veil)
    NumberAnimation { id: dim; target: modal; property: "veil"; from: 0; to: 1; duration: Fx.quick; easing.type: Fx.out }
    Connections { target: Fx; function onOffChanged() { if (Fx.off) dim.complete() } }
    onVisibleChanged: {
        if (!visible || page) return
        if (Fx.on) dim.restart()
        card.forceActiveFocus()  // Tab starts in the sheet, not on the board under it
    }
    MouseArea {  // the board under it stays put; outside the card, a click can close it
        anchors.fill: parent
        acceptedButtons: Qt.AllButtons
        onWheel: w => w.accepted = true
        onClicked: if (modal.dismissOnScrim) modal.close()
    }

    Rectangle {
        id: card
        readonly property real edge: modal.full ? 0 : Ui.dp(30)
        readonly property real roomH: modal.height - 2 * edge
        readonly property real capH: modal.maxHeight > 0 ? Math.min(roomH, Ui.dp(modal.maxHeight)) : roomH
        anchors.horizontalCenter: parent.horizontalCenter
        y: modal.alignTop && !modal.full ? Math.min(Math.round(modal.height * 0.08), modal.height - height - edge) : (modal.height - height) / 2
        width: modal.full ? modal.width : Math.min(modal.width - 2 * edge, Ui.dp(modal.maxWidth))
        height: modal.full ? modal.height
              : modal.fitContent ? Math.min(capH, col.implicitHeight + 2 * pad.y) : capH
        radius: modal.full ? 0 : Ui.radiusL
        color: modal.page ? "transparent" : Ui.c.background
        FxEnter { enabled: !modal.page }
        Rectangle {  // light from above, in the sheet's hue
            anchors { left: parent.left; right: parent.right; top: parent.top }
            visible: !modal.page
            height: Math.min(parent.height, Ui.dp(130))
            radius: parent.radius
            gradient: Gradient {
                GradientStop { position: 0; color: Qt.alpha(modal.accent, 0.13) }
                GradientStop { position: 1; color: Qt.alpha(modal.accent, 0) }
            }
        }
        MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; onClicked: modal.cardClicked() }  // a click on the card stays in it
        QtObject { id: pad  // a page sits inside the window's margin already
                   readonly property real x: modal.page ? 0 : modal.full ? Ui.margin : Ui.gapXl
                   readonly property real y: modal.page ? Ui.gapXs : modal.full ? Ui.margin : Ui.gapL }

        ColumnLayout {
            id: col
            anchors { fill: parent; leftMargin: pad.x; rightMargin: pad.x; topMargin: pad.y; bottomMargin: pad.y }
            spacing: Ui.gapM

            RowLayout {  // header: title (and subtitle), Close
                visible: modal.closable || modal.title !== "" || modal.subtitle !== ""
                Layout.fillWidth: true
                Layout.fillHeight: false
                spacing: Ui.gapM
                ColumnLayout {
                    id: heading
                    Layout.fillWidth: true
                    spacing: 0
                    UiText { Layout.fillWidth: true; role: "title"; font.pixelSize: Ui.short ? Ui.title : Math.round(Ui.title * 1.25); text: modal.title; visible: text !== "" }
                    UiText { Layout.fillWidth: true; role: "body"; text: modal.subtitle; visible: text !== ""
                             wrapMode: Text.WordWrap; maximumLineCount: Ui.short ? 1 : 2 }
                }
                UiButton {
                    visible: modal.closable
                    Layout.alignment: Qt.AlignTop
                    readonly property string word: modal.page ? "Back" : modal.closeText
                    text: Ui.narrow ? "" : word
                    icon: modal.page ? "back" : Ui.narrow ? "close" : ""
                    hint: "Esc"
                    action: true
                    Accessible.name: word
                    onClicked: modal.close()
                }
            }
            Flow {  // tools under the title
                id: toolsFlow
                Layout.fillWidth: true
                visible: children.length > 0 && childrenRect.height > 0  // a Repeater with nothing to show takes no row
                spacing: Ui.gapS
            }
            UiScroll {
                id: scroll
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.preferredHeight: !modal.fitContent ? -1 : modal.scrollBody ? implicitHeight : scroll.body.implicitHeight
                Layout.minimumHeight: Ui.dp(60)
                fill: !modal.scrollBody
            }

            GridLayout {  // footer: a status line, then the actions (right-aligned; they wrap, never escape)
                id: footer
                // the actions' width on one line (footerInline puts the status beside them when it's under 60 %)
                readonly property real actionsW: {
                    let w = 0, n = 0
                    for (let i = 0; i < actionsFlow.children.length; i++) {
                        const ch = actionsFlow.children[i]
                        if (ch.visible && !(ch instanceof Repeater)) { w += ch.implicitWidth; n++ }
                    }
                    return w + Math.max(0, n - 1) * actionsFlow.spacing
                }
                readonly property bool inline: modal.footerInline && modal.footerText !== "" && actionsW > 0 && actionsW <= width * 0.6
                Layout.fillWidth: true
                visible: modal.footerText !== "" || actionsFlow.children.length > 0
                columns: inline ? 2 : 1
                columnSpacing: Ui.gapL
                rowSpacing: Ui.gapS
                UiText {
                    visible: text !== ""
                    Layout.fillWidth: true
                    role: modal.footerRole; tone: modal.footerTone
                    text: modal.footerText
                    wrapMode: Text.WordWrap; maximumLineCount: modal.footerRole === "caption" ? 2 : 4
                }
                Flow {
                    id: actionsFlow
                    Layout.fillWidth: !footer.inline
                    Layout.preferredWidth: footer.inline ? Math.ceil(footer.actionsW) + 1 : -1
                    visible: children.length > 0
                    layoutDirection: Qt.RightToLeft  // the first action is the rightmost: put the main one first
                    spacing: Ui.gapS
                }
            }
        }
    }
}
