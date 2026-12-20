import QtQuick
import QtQuick.Layouts

// One mini-game as a card (D111): its name, its rule in a line, your best as a big number, the round's length and the
// switch that starts it, and PLAY. It fills the height it's given (the picker's cells): the rule and the best grow into
// it, so a tall card is read from across the room, not a small line at the top of an empty box (D111 follow-up).
// For any row of games: the mini-games page's picker, or another page's slot (README-UI.md "Mini-games").
//
//   Repeater { model: games.state.games
//              MiniGameCard { game: modelData; Layout.fillWidth: true; Layout.fillHeight: true
//                             onPlay: id => { games.pick(id); win.open("games") } } }
//
// game: one of games.state.games ({id, name, rule, short, seconds, best, current}). current lights it (the pedal's
// SW2/SW3 move it). compact: a slim row (name, best, PLAY). startWords: the pedal's way to it ("SW1 STARTS IT").
Rectangle {
    id: card
    property var game: ({})
    property bool compact: false
    property string startWords: lit ? "SW1 STARTS IT" : ""
    signal play(string id)

    readonly property bool lit: !!game.current
    implicitWidth: Ui.dp(260)
    implicitHeight: compact ? row.implicitHeight + 2 * Ui.gapS : col.implicitHeight + 2 * Ui.gapM
    radius: Ui.radiusM
    color: lit ? Qt.alpha(Ui.c.cyan, 0.10) : Ui.c.darker_background
    border.width: lit ? Math.max(2, 2 * Ui.line) : Ui.line
    border.color: lit ? Ui.c.cyan : Ui.c.selection
    Accessible.name: (game.name || "") + ": " + (game.rule || "")

    MouseArea { anchors.fill: parent; onClicked: card.play(card.game.id) }

    // ---------------------------------------------------------------- a slim row (a short window)
    RowLayout {
        id: row
        visible: card.compact
        anchors { fill: parent; margins: Ui.gapS }
        spacing: Ui.gapM
        UiStageText {
            objectName: "cardName"
            Layout.fillWidth: true; Layout.preferredWidth: 3
            max: Math.round(Ui.stage * 0.6); min: Ui.bodyLarge
            text: card.game.name || ""
            color: card.lit ? Ui.c.cyan : Ui.c.bright_foreground
        }
        UiStageText {
            objectName: "cardBest"
            Layout.fillWidth: true; Layout.preferredWidth: 1
            horizontalAlignment: Text.AlignRight
            max: Math.round(Ui.stage * 0.6); min: Ui.bodyLarge
            text: card.game.best ? String(card.game.best) : "—"
            color: card.game.best ? Ui.c.yellow : Ui.c.foreground
        }
        UiButton { text: "PLAY"; icon: "▶"; size: "s"; primary: card.lit; tone: "cyan"; onClicked: card.play(card.game.id) }
    }

    // ---------------------------------------------------------------- the card
    ColumnLayout {
        id: col
        visible: !card.compact
        anchors { fill: parent; margins: Ui.gapM }
        spacing: Ui.gapS
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.gapS
            UiStageText {
                objectName: "cardName"
                Layout.fillWidth: true; Layout.preferredWidth: 1
                max: Math.round(Ui.stage * 0.8); min: Ui.title
                text: card.game.name || ""
                color: card.lit ? Ui.c.cyan : Ui.c.bright_foreground
            }
            UiButton { text: "PLAY"; icon: "▶"; size: "s"; primary: card.lit; tone: "cyan"; onClicked: card.play(card.game.id) }
        }
        UiStageText {  // the rule in a line (two on a narrow card), as big as the card's width lets it
            objectName: "cardRule"
            Layout.fillWidth: true; Layout.preferredWidth: 1
            Layout.fillHeight: true; Layout.preferredHeight: 2
            Layout.maximumHeight: Math.round(Ui.stage * 1.3)
            fitHeight: true; lines: 2
            verticalAlignment: Text.AlignTop
            max: Math.round(Ui.stage * 0.5); min: Ui.bodyLarge
            text: card.game.short || ""
            color: Ui.c.foreground
        }
        UiText { Layout.fillWidth: true; role: "label"; text: "YOUR BEST" }
        UiStageText {
            objectName: "cardBest"
            Layout.fillWidth: true; Layout.preferredWidth: 1
            Layout.fillHeight: true; Layout.preferredHeight: 3
            fitHeight: true
            verticalAlignment: Text.AlignVCenter
            max: Ui.hero; min: Ui.headline
            text: card.game.best ? String(card.game.best) : "—"
            color: card.game.best ? Ui.c.yellow : Ui.c.foreground
        }
        UiStageText {  // the round's length and the pedal's way to it
            objectName: "cardMeta"
            Layout.fillWidth: true; Layout.preferredWidth: 1
            max: Math.round(Ui.stage * 0.5); min: Ui.bodyLarge
            text: (card.game.seconds || 60) + " s" + (card.startWords ? " · " + card.startWords : "")
            color: card.lit ? Ui.c.cyan : Ui.c.foreground
        }
    }
}
