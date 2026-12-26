import QtQuick
import QtQuick.Layouts

// One mini-game as a cabinet's tile (D111, D119): its own picture and hue, its name, its rule in a line and your best. The
// whole tile is the button. It fills the height it's given (the picker's cells): the picture takes what the words leave.
// For any row of games: the mini-games page's picker, or another page's slot (README-UI.md "Mini-games").
//
//   Repeater { model: games.state.games
//              MiniGameCard { game: modelData; Layout.fillWidth: true; Layout.fillHeight: true
//                             onPlay: id => { games.pick(id); win.open("games") } } }
//
// game: one of games.state.games ({id, name, rule, short, seconds, best, current}). current lights it (the pedal's
// SW2/SW3 move it; quiet: not here). compact: a slim row (picture, name, best).
FxPanel {
    id: card
    property var game: ({})
    property bool compact: false
    property bool quiet: false
    signal play(string id)

    readonly property bool lit: !!game.current && !quiet
    implicitWidth: Ui.dp(260)
    implicitHeight: compact ? Math.max(Ui.touchLarge, Ui.dp(52)) : col.implicitHeight + 2 * Ui.gapM
    hue: art.hue
    selected: lit
    hot: hit.containsMouse || activeFocus
    pressed: hit.pressed
    border.width: lit || activeFocus ? 2 * Ui.line : 0
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: (game.name || "") + ": " + (game.rule || "")
    Keys.onReturnPressed: card.play(card.game.id)

    MouseArea { id: hit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: card.play(card.game.id) }

    // ---------------------------------------------------------------- a slim row
    RowLayout {
        visible: card.compact
        anchors { fill: parent; margins: Ui.gapS; rightMargin: Ui.gapM }
        spacing: Ui.gapM
        MiniGameArt { Layout.fillHeight: true; Layout.preferredWidth: Math.min(height * 1.35, card.width * 0.36); game: card.game.id || "" }
        GridLayout {  // the name with the best beside it, or under it when the row is tall
            Layout.fillWidth: true
            columns: card.height >= Ui.dp(80) ? 1 : 2
            columnSpacing: Ui.gapM; rowSpacing: Ui.gapXs
            UiStageText {
                objectName: "cardName"
                Layout.fillWidth: true; Layout.preferredWidth: 3
                max: Math.round(Ui.stage * 0.42); min: Ui.bodyLarge
                text: card.game.name || ""
                color: card.lit || card.hot ? card.hue : Ui.c.bright_foreground
            }
            UiText {
                objectName: "cardBest"
                role: "bodyLarge"; font.bold: true; elide: Text.ElideNone
                visible: !!card.game.best
                text: card.game.best ? "Best " + Number(card.game.best).toLocaleString(Qt.locale("en_US"), "f", 0) : ""
                color: Ui.c.yellow
            }
        }
    }

    // ---------------------------------------------------------------- the tile
    ColumnLayout {
        id: col
        visible: !card.compact
        anchors { fill: parent; margins: Ui.gapM }
        spacing: Ui.gapS
        MiniGameArt {
            id: art
            game: card.game.id || ""
            lit: card.lit || card.hot
            visible: card.height >= Ui.dp(200)
            Layout.fillWidth: true; Layout.fillHeight: true
            Layout.preferredHeight: 4; Layout.minimumHeight: 0
        }
        UiStageText {
            objectName: "cardName"
            Layout.fillWidth: true; Layout.preferredWidth: 1
            max: Math.round(Ui.stage * 0.8); min: Ui.title
            text: card.game.name || ""
            color: card.lit ? card.hue : Ui.c.bright_foreground
        }
        UiStageText {  // the rule in a line (two on a narrow card)
            objectName: "cardRule"
            Layout.fillWidth: true; Layout.preferredWidth: 1
            Layout.fillHeight: true; Layout.preferredHeight: 1; Layout.minimumHeight: Ui.bodyLarge * 1.4
            Layout.maximumHeight: Math.round(Ui.stage * 1.1)
            fitHeight: true; lines: 2
            verticalAlignment: Text.AlignTop
            max: Math.round(Ui.stage * 0.42); min: Ui.bodyLarge
            text: card.game.short ? card.game.short.charAt(0).toUpperCase() + card.game.short.slice(1) : ""
            color: Ui.c.foreground
        }
        UiStageText {
            objectName: "cardBest"
            Layout.fillWidth: true; Layout.preferredWidth: 1
            max: Math.round(Ui.stage * 0.7); min: Ui.title
            text: card.game.best ? "Best " + Number(card.game.best).toLocaleString(Qt.locale("en_US"), "f", 0) : "No score yet"
            color: card.game.best ? Ui.c.yellow : Ui.c.foreground
        }
    }
}
