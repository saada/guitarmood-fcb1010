import QtQuick
import QtQuick.Layouts

// One mini-game as a card (D111): its name, its rule in a line, your best, and PLAY. For any row of games:
// the mini-games page's picker, or another page's slot (agent G's song list), README-UI.md "Mini-games".
//
//   Repeater { model: games.state.games
//              MiniGameCard { game: modelData; Layout.fillWidth: true; Layout.fillHeight: true
//                             onPlay: id => { games.pick(id); win.open("games") } } }
//
// game: one of games.state.games ({id, name, rule, short, seconds, best, current}). current lights it (the
// pedal's SW2/SW3 move it). compact: one line of rule, the best beside the name (a slim row).
Rectangle {
    id: card
    property var game: ({})
    property bool compact: false
    signal play(string id)

    readonly property bool lit: !!game.current
    implicitWidth: Ui.dp(260)
    implicitHeight: col.implicitHeight + 2 * Ui.gapM
    radius: Ui.radiusM
    color: lit ? Qt.alpha(Ui.c.cyan, 0.10) : Ui.c.darker_background
    border.width: lit ? Math.max(2, 2 * Ui.line) : Ui.line
    border.color: lit ? Ui.c.cyan : Ui.c.selection
    Accessible.name: (game.name || "") + ": " + (game.rule || "")

    MouseArea { anchors.fill: parent; onClicked: card.play(card.game.id) }

    ColumnLayout {
        id: col
        anchors { fill: parent; margins: Ui.gapM }
        spacing: Ui.gapS
        UiStageText {
            Layout.fillWidth: true; Layout.preferredWidth: 1
            max: Math.round(Ui.stage * (card.compact ? 0.6 : 0.8))
            min: Ui.title
            text: card.game.name || ""
            color: card.lit ? Ui.c.cyan : Ui.c.bright_foreground
        }
        UiText {
            Layout.fillWidth: true
            Layout.fillHeight: true
            role: card.compact ? "body" : "bodyLarge"
            wrapMode: Text.WordWrap
            maximumLineCount: card.compact ? 1 : 3
            verticalAlignment: Text.AlignTop
            text: card.compact ? (card.game.short || "") : (card.game.rule || "")
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.gapM
            UiText { role: "label"; elide: Text.ElideNone; text: "BEST" }
            UiText {
                Layout.fillWidth: true
                role: "title"
                text: card.game.best ? String(card.game.best) : "—"
                color: card.game.best ? Ui.c.yellow : Ui.c.foreground
            }
            UiText { visible: !card.compact; role: "caption"; elide: Text.ElideNone; text: (card.game.seconds || 60) + " s" }
            UiButton { text: "PLAY"; icon: "▶"; size: "s"; primary: card.lit; tone: "cyan"; onClicked: card.play(card.game.id) }
        }
    }
}
