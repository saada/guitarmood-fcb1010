import QtQuick
import QtQuick.Layouts

// One song in GIG's list (D119): its picture, title, artist and length, and at the level chosen its stars and best score.
// The chosen one is lit; a click chooses, a double click plays.
//   GigSongRow { song: modelData; chosen: …; level: 3; onPicked: gig.select(song.id); onPlayed: gig.start() }
FxPanel {
    id: row
    property var song: ({})
    property bool chosen: false
    property int level: 3
    readonly property var here: (song.best || {})[String(level)] || null
    readonly property bool roomy: width >= Ui.dp(400)
    signal picked()
    signal played()

    hue: Ui.c.orange
    selected: chosen
    hot: hit.containsMouse || activeFocus
    pressed: hit.pressed
    implicitHeight: Math.round(Math.max(Ui.touchLarge, Ui.dp(58)))
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: (song.title || "") + (chosen ? ", chosen" : "")
    Keys.onReturnPressed: row.chosen ? row.played() : row.picked()

    MouseArea { id: hit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                onClicked: row.picked(); onDoubleClicked: { row.picked(); row.played() } }
    RowLayout {
        anchors { fill: parent; margins: Ui.gapXs; rightMargin: Ui.gapM }
        spacing: Ui.gapM
        GigArt { Layout.fillHeight: true; Layout.preferredWidth: height; name: row.song.title || ""; cover: row.song.cover || "" }
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 0
            UiText { objectName: "gigCardTitle"; Layout.fillWidth: true; role: "bodyLarge"; font.bold: true
                     color: row.chosen ? Ui.c.bright_foreground : Ui.c.light_foreground; text: row.song.title || "" }
            UiText { Layout.fillWidth: true; role: "body"
                     text: [row.song.artist, row.song.tab === "file" ? "real tab" : row.song.tab === "auto" ? "guessed tab" : "no tab yet"].filter(x => x).join(" · ") }
        }
        ColumnLayout {  // the best at the level chosen
            spacing: Ui.gapXs / 2
            GigStars { objectName: "gigCardStars"; Layout.alignment: Qt.AlignRight; stars: row.here ? row.here.stars : 0; size: row.roomy ? Ui.title : Ui.bodyLarge }
            UiText { objectName: "gigCardBest"; Layout.alignment: Qt.AlignRight; role: "body"; elide: Text.ElideNone; font.bold: !!row.here
                     color: row.here ? Ui.c.bright_foreground : Ui.c.foreground; text: row.here ? row.here.scoreText : "not played" }
        }
    }
}
