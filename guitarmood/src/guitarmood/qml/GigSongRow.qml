import QtQuick
import QtQuick.Layouts

// One song in GIG's list (D119): its picture, title and artist, and the stars it has at the level chosen. The chosen one is
// lit; a click chooses, a double click plays. A song without a real tab says so.
//   GigSongRow { song: modelData; chosen: …; level: 3; onPicked: gig.select(song.id); onPlayed: gig.start() }
FxPanel {
    id: row
    property var song: ({})
    property bool chosen: false
    property int level: 3
    property bool inView: true      // scrolled away: its stars aren't drawn (GigView)
    readonly property var here: (song.best || {})[String(level)] || null
    signal picked()
    signal played()

    hue: Ui.c.orange
    selected: chosen
    hot: hit.containsMouse || activeFocus
    pressed: hit.pressed
    border.width: chosen || activeFocus ? 2 * Ui.line : 0
    implicitHeight: Math.round(Math.max(Ui.touchLarge, Ui.dp(58)))
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: (song.title || "") + (chosen ? ", chosen" : "") + ", " + stars.stars + " stars of 5"
    Keys.onReturnPressed: row.chosen ? row.played() : row.picked()

    MouseArea { id: hit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                onClicked: row.picked(); onDoubleClicked: { row.picked(); row.played() } }
    RowLayout {
        anchors { fill: parent; margins: Ui.gapS; rightMargin: Ui.gapM }
        spacing: Ui.gapM
        GigArt { Layout.fillHeight: true; Layout.preferredWidth: height; name: row.song.title || ""; cover: row.song.cover || "" }
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 0
            UiText { objectName: "gigCardTitle"; Layout.fillWidth: true; role: "bodyLarge"; font.bold: true
                     color: row.chosen ? Ui.c.bright_foreground : Ui.c.light_foreground; text: row.song.title || "" }
            RowLayout {
                Layout.fillWidth: true
                spacing: Ui.gapM
                UiText { Layout.fillWidth: true; role: "body"; text: row.song.artist || "" }
                UiText { visible: row.song.tab !== "file"; role: "body"; tone: "warn"; elide: Text.ElideNone
                         text: row.song.tab === "auto" ? "Guessed tab" : "No tab yet" }
            }
        }
        GigStars { id: stars; opacity: row.inView ? 1 : 0; objectName: "gigCardStars"; stars: row.here ? row.here.stars : 0; size: Ui.bodyLarge }
    }
}
