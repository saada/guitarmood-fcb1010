import QtQuick
import QtQuick.Layouts
import QtQuick.Dialogs

// GIG (experiments D110): play a whole song start to finish, for fun, and get a big score at the end.
// The fifth mode (Main.qml mounts it when this file is there: app.views()["gig"]). From the `gig` context
// property (gig_bridge.Gig, rules in gig.py):
//   list      the songs as big cards (title, artist, tuning, REAL TAB or AUTO · GUESSED, the stars and best
//             score per level), the level (1-5) and the speed, ▶ PLAY IT; agent M's "minigames" row under them
//   countin   the highway over the whole song, a 4-beat count big over it
//   playing   the highway with the score and the multiplier in its heads-up row (HighwayView.game)
//   paused    the same, held, with RESUME · RESTART · QUIT
//   done      the end screen (GigEnd.qml)
// The pedal does all of it (the router's hook: LEARN's bank's SW1-5, gig.SWITCHES by phase); the buttons say
// which switch does each job.
//
// Root API: signal minigamePicked(string id) (a mini-game card pressed: Main.qml opens the mini-games page on it);
// property bool reducedMotion (the highway's setting).
Item {
    id: root
    objectName: "gigView"
    property var audit: "page-root"
    readonly property var s: typeof gig !== "undefined" && gig ? gig.state : ({})
    readonly property string phase: s.phase || "list"
    readonly property bool running: phase === "countin" || phase === "playing" || phase === "paused"
    readonly property var songs: typeof gig !== "undefined" && gig ? gig.songs : []
    readonly property bool reducedMotion: typeof gig !== "undefined" && !!gig && !!gig.model && !!gig.model.reducedMotion
    signal minigamePicked(string id)
    // the rig's pitch shift, and the one that puts a standard-tuned guitar in the chosen record's tuning (D115)
    property int rigPitch: 0
    signal pitchPicked(int st)
    signal pitchOpened()
    readonly property var wantPitch: s.card && s.card.pitchSt !== undefined && s.card.pitchSt !== null ? s.card.pitchSt : null
    readonly property bool pitchOff: wantPitch !== null && wantPitch !== rigPitch
    function st(n) { return n === 0 ? "OFF" : (n < 0 ? "−" : "+") + Math.abs(n) }
    // the song cards fill the page (D110 follow-up): about square columns, as many rows as the songs need, each card at
    // least a readable height (the rest scrolls), the mini-games row under them
    readonly property int cardCols: Math.max(1, Math.min(songs.length, 5, Math.floor((scroll.width + Ui.gapM) / (Ui.dp(290) + Ui.gapM))))
    readonly property int cardRows: Math.max(1, Math.ceil(songs.length / cardCols))
    readonly property real gamesH: minigamesTitle.visible ? minigamesTitle.height + minigames.implicitHeight + 2 * scroll.spacing : 0
    readonly property real cardH: Math.round(Math.max(Ui.dp(250), Math.min(Ui.dp(620),
                                  (scroll.height - gamesH - (cardRows - 1) * Ui.gapM - 4) / cardRows)))

    function clock(sec) { const m = Math.floor(sec / 60); const x = Math.round(sec % 60); return m + ":" + (x < 10 ? "0" : "") + x }
    function stars(n) { let out = ""; for (let i = 0; i < 5; i++) out += i < n ? "★" : "☆"; return out }
    function tabTone(t) { return t === "file" ? "good" : t === "auto" ? "warn" : "neutral" }

    // ------------------------------------------------------------------ the songs
    ColumnLayout {
        id: listPage
        anchors.fill: parent
        visible: root.phase === "list" || root.phase === "loading"
        spacing: Ui.short ? Ui.gapXs : Ui.gapS

        RowLayout {  // the song chosen, big, and the one button that starts it (SW1)
            Layout.fillWidth: true
            spacing: Ui.gapM
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 0
                UiText { Layout.fillWidth: true; role: "label"; color: Ui.c.orange
                         text: Ui.level >= 2 ? "GIG · THE WHOLE SONG, START TO FINISH · THE SCORE AT THE END" : "GIG · THE WHOLE SONG" }
                UiStageText {
                    objectName: "gigSongTitle"
                    Layout.fillWidth: true; Layout.preferredWidth: 1
                    max: Ui.short ? Ui.title : Math.round(Ui.stage * 0.7); min: Ui.bodyLarge
                    text: root.s.card ? root.s.card.title : (root.songs.length === 0 ? "NO SONGS WITH STEMS YET" : "")
                    color: Ui.c.bright_foreground
                }
            }
            UiButton {
                objectName: "gigStart"
                Layout.alignment: Qt.AlignVCenter
                size: "l"; primary: true; tone: "orange"
                text: root.phase === "loading" ? "GETTING READY…" : "▶ PLAY IT"
                hint: Ui.level >= 1 ? "SW1" : ""
                enabled: root.phase === "list" && !!root.s.card
                Accessible.name: "Play the whole song"
                onClicked: gig.start()
            }
        }

        // ---- the level and the speed (fixed once the song starts), and the record at them
        Flow {
            Layout.fillWidth: true
            spacing: Ui.gapS
            UiText { role: "label"; height: Ui.touch; text: "LEVEL" }
            Repeater {
                model: 5
                UiButton {
                    required property int index
                    size: "s"; tone: "orange"
                    text: Ui.level >= 3 ? (index + 1) + " " + (["ANCHORS", "OUTLINE", "ON THE BEAT", "EIGHTHS", "EVERY NOTE"][index]) : String(index + 1)
                    checked: root.s.level === index + 1
                    Accessible.name: "Level " + (index + 1)
                    onClicked: gig.setLevel(index + 1)
                }
            }
            UiText { role: "caption"; height: Ui.touch; visible: Ui.level >= 1; text: "SW2 −  SW3 +" }
            Item { width: Ui.gapM; height: 1 }
            UiText { role: "label"; height: Ui.touch; text: "SPEED" }
            UiButton { size: "s"; text: "−"; enabled: root.s.speed > root.s.speedMin; Accessible.name: "Slower"; onClicked: gig.nudgeSpeed(-1) }
            UiText { role: "bodyLarge"; height: Ui.touch; font.bold: true; color: Ui.c.bright_foreground; text: root.s.speed + " %" }
            UiButton { size: "s"; text: "+"; enabled: root.s.speed < root.s.speedTop; Accessible.name: "Faster"; onClicked: gig.nudgeSpeed(1) }
            UiText { role: "caption"; height: Ui.touch; visible: Ui.level >= 1; text: "SW4" }
        }
        Flow {  // the record's tuning against the rig's pitch shift, and where its tab comes from
            Layout.fillWidth: true
            spacing: Ui.gapS
            visible: !!root.s.card
            UiButton {
                objectName: "gigPitch"
                size: "s"; tone: "warn"; primary: root.pitchOff
                text: root.pitchOff ? (Ui.level >= 2 ? (root.s.card.tuning || "").toUpperCase() + " RECORD: " : "") + "SET PITCH " + root.st(root.wantPitch)
                                    : "PITCH " + root.st(root.rigPitch) + (root.wantPitch !== null && Ui.level >= 2 ? " ✓ FITS THIS RECORD" : "")
                onClicked: root.pitchOff ? root.pitchPicked(root.wantPitch) : root.pitchOpened()
            }
            UiButton {
                objectName: "gigAddTab"
                visible: !!root.s.guessed && !root.s.picker
                size: "s"; tone: "info"; enabled: !root.s.tabBusy && root.phase === "list"
                text: root.s.tabBusy ? "READING…" : "ADD REAL TAB…"
                onClicked: tabFile.item ? tabFile.item.open() : tabFile.active = true
            }
            UiChip {
                visible: !!root.s.guessed && !root.s.picker && !root.s.status
                size: Ui.short ? "s" : "m"; filled: true; tone: "warn"
                text: Ui.level >= 2 ? "GUESSED TAB: EXPECT WRONG NOTES · TIMING ONLY" : "GUESSED TAB"
            }
            UiText {
                visible: !root.s.picker && !!root.s.status
                role: "body"; tone: "warn"
                width: Math.min(implicitWidth, parent.width)
                text: root.s.status || ""
            }
            UiText { visible: !!root.s.picker; role: "body"; width: Math.min(implicitWidth, parent.width); text: "Which track is your part?" }
            Repeater {
                model: root.s.picker ? root.s.picker.tracks : []
                UiButton {
                    required property var modelData
                    size: "s"; tone: "info"
                    checked: modelData.index === root.s.picker.pick
                    text: (modelData.name || "Track " + (modelData.index + 1)) + " · " + modelData.tuning_name
                    onClicked: gig.chooseTrack(modelData.index)
                }
            }
            UiButton { visible: !!root.s.picker; size: "s"; text: "CANCEL"; onClicked: gig.cancelImport() }
        }
        Loader {  // made on the first press: the file dialog costs nothing until then
            id: tabFile
            active: false
            visible: false
            onLoaded: item.open()
            sourceComponent: FileDialog {
                title: "A tab of this song"
                nameFilters: ["Tabs (*.gp *.gp3 *.gp4 *.gp5 *.gpx *.musicxml *.xml *.mxl)", "All files (*)"]
                onAccepted: gig.importTab(selectedFile.toString())
            }
        }

        UiScroll {  // the songs, then agent M's mini-games
            id: scroll
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: Ui.gapM

            UiGrid {
                id: songGrid
                objectName: "gigSongs"
                Layout.fillWidth: true
                columns: root.cardCols
                Repeater {
                    model: root.songs
                    delegate: Rectangle {
                        id: card
                        required property var modelData
                        readonly property bool chosen: modelData.id === root.s.song
                        readonly property var here: (modelData.best || {})[String(root.s.level)]
                        objectName: "gigCard_" + modelData.id
                        Layout.fillWidth: true
                        Layout.preferredHeight: Math.max(root.cardH, cardCol.implicitHeight + 2 * Ui.gapM)
                        implicitHeight: Layout.preferredHeight
                        radius: Ui.radiusL
                        color: chosen ? Qt.alpha(Ui.c.orange, 0.18) : cardHit.containsMouse ? Ui.c.lighter_background : Ui.c.dark_background
                        border.width: chosen ? Math.max(3, Math.round(Ui.dp(4))) : Ui.line
                        border.color: chosen ? Ui.c.orange : Ui.c.selection
                        Accessible.role: Accessible.Button
                        Accessible.name: modelData.title + (chosen ? ", chosen" : "")
                        MouseArea { id: cardHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                    onClicked: gig.select(card.modelData.id); onDoubleClicked: { gig.select(card.modelData.id); gig.start() } }
                        ColumnLayout {
                            id: cardCol
                            anchors { fill: parent; margins: Ui.gapM }
                            spacing: Ui.gapXs
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: Ui.gapS
                                UiStageText {  // the song, read from the couch
                                    objectName: "gigCardTitle"
                                    Layout.fillWidth: true; Layout.preferredWidth: 1
                                    max: Math.round(Ui.stage * 0.7); min: Ui.title
                                    text: card.modelData.title
                                    color: card.chosen ? Ui.c.bright_foreground : Ui.c.light_foreground
                                }
                                UiChip { visible: card.chosen; size: "s"; filled: true; tone: "orange"; text: "▶ SW1" }
                            }
                            UiText {
                                Layout.fillWidth: true; role: "bodyLarge"
                                text: [card.modelData.artist, card.modelData.seconds > 0 ? root.clock(card.modelData.seconds) : "",
                                       card.modelData.tuning].filter(x => x).join(" · ")
                            }
                            Flow {
                                Layout.fillWidth: true
                                spacing: Ui.gapXs
                                UiChip { size: "s"; text: card.modelData.tabWords; tone: root.tabTone(card.modelData.tab); filled: card.modelData.tab !== "file" }
                                UiChip { size: "s"; visible: !card.modelData.backing; text: "NO BACKING YET"; tone: "neutral" }
                            }
                            UiText { Layout.fillWidth: true; role: "label"; color: Ui.c.dark_foreground
                                     text: "LEVEL " + root.s.level + " · " + root.s.speed + " %" }
                            ColumnLayout {  // the best at the level chosen: its stars and score, big
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                spacing: 0
                                UiStageText {
                                    objectName: "gigCardStars"
                                    Layout.fillHeight: true; Layout.preferredWidth: 1; Layout.fillWidth: true; Layout.preferredHeight: Ui.title * 1.3
                                    max: Math.round(Ui.stage * 0.9); min: Ui.title; fitHeight: true
                                    text: card.here ? root.stars(card.here.stars) : "☆☆☆☆☆"
                                    color: card.here ? Ui.c.yellow : Ui.c.selection
                                }
                                UiStageText {
                                    objectName: "gigCardBest"
                                    Layout.fillHeight: true; Layout.preferredWidth: 1; Layout.fillWidth: true; Layout.preferredHeight: Ui.title * 1.3
                                    max: Math.round(Ui.stage * 1.1); min: Ui.title; fitHeight: true
                                    text: card.here ? card.here.scoreText : "NO RECORD YET"
                                    color: card.here ? Ui.c.bright_foreground : Ui.c.dark_foreground
                                }
                            }
                            GridLayout {  // every level's stars and best (this speed, this tab)
                                Layout.fillWidth: true
                                columns: 5
                                columnSpacing: Ui.gapXs
                                rowSpacing: 0
                                uniformCellWidths: true
                                Repeater {
                                    model: 5
                                    ColumnLayout {
                                        id: lvCell
                                        required property int index
                                        readonly property var best: (card.modelData.best || {})[String(index + 1)]
                                        readonly property bool at: root.s.level === index + 1
                                        Layout.fillWidth: true
                                        Layout.preferredWidth: 1
                                        spacing: 0
                                        UiText { Layout.fillWidth: true; role: "label"; horizontalAlignment: Text.AlignHCenter
                                                 font.pixelSize: Math.max(Ui.label, Math.round(Ui.stage * 0.32))
                                                 text: "L" + (lvCell.index + 1)
                                                 color: lvCell.at ? Ui.c.orange : Ui.c.dark_foreground }
                                        UiText { Layout.fillWidth: true; role: "label"; horizontalAlignment: Text.AlignHCenter
                                                 font.pixelSize: Math.max(Ui.label, Math.round(Ui.stage * 0.32))
                                                 text: lvCell.best ? lvCell.best.stars + "★" : "—"
                                                 color: lvCell.best ? Ui.c.yellow : Ui.c.dark_foreground }
                                        UiText { Layout.fillWidth: true; role: "bodyLarge"; horizontalAlignment: Text.AlignHCenter
                                                 visible: !!lvCell.best
                                                 text: lvCell.best ? lvCell.best.scoreText : ""
                                                 color: lvCell.at ? Ui.c.bright_foreground : Ui.c.foreground }
                                    }
                                }
                            }
                        }
                    }
                }
            }

            // ---- "minigames" (D111): agent M's games as their own cards (MiniGameCard, from games.state.games). A card
            // opens the one mini-games page (LEARN's) on that game: GigView only says which (minigamePicked).
            UiText {
                id: minigamesTitle
                objectName: "minigamesTitle"
                Layout.fillWidth: true
                visible: mgRep.count > 0
                role: "label"; color: Ui.c.cyan
                text: "MINI-GAMES · A SHORT ROUND, NOT A SONG"
            }
            UiGrid {
                id: minigames
                objectName: "minigames"
                Layout.fillWidth: true
                visible: mgRep.count > 0  // the Repeater's count: the grid's own counts visible cells only
                minCell: 220
                maxColumns: 3
                Repeater {
                    id: mgRep
                    model: typeof games !== "undefined" && games && games.state ? (games.state.games || []) : []
                    delegate: MiniGameCard {
                        required property var modelData
                        objectName: "minigame_" + modelData.id
                        game: modelData
                        compact: true
                        startWords: ""
                        Layout.fillWidth: true
                        onPlay: id => root.minigamePicked(id)
                    }
                }
            }
        }
    }

    // ------------------------------------------------------------------ a song playing
    // GIG's one header line, in the highway's chips row (HighwayView.gameBar): the song small and elided, its level and
    // speed, how far in (a thin line under it), and PAUSE / RESTART / QUIT. The lanes get everything else.
    Component {
        id: gameBarComponent
        Item {
            RowLayout {
                anchors.fill: parent
                anchors.bottomMargin: progress.height + 1
                spacing: Ui.gapS
                UiText { objectName: "gigRunTitle"; Layout.fillWidth: true; Layout.minimumWidth: 0; role: "caption"
                         color: Ui.c.foreground; text: root.s.card ? root.s.card.title : "" }
                UiChip { size: "s"; visible: !!root.s.guessed && Ui.width >= 900; text: "AUTO · GUESSED"; tone: "warn"; filled: true }
                UiChip { size: "s"; text: "LEVEL " + root.s.level + (Ui.width >= 1100 ? " · " + (root.s.levelName || "") : ""); tone: "magic"; filled: true }
                UiChip { size: "s"; text: "SCORED AT " + root.s.slowest + " %"; tone: "info"
                         visible: Ui.width >= 900 && root.s.slowest !== root.s.speed }  // slowed down on the way: said
                UiButton { objectName: "gigPause"; size: "s"; visible: Ui.height >= 700; text: root.phase === "paused" ? "▶ RESUME" : "PAUSE"
                           hint: Ui.width >= 1100 ? "SW1" : ""; onClicked: gig.togglePause() }
                UiButton { size: "s"; text: "RESTART"; hint: Ui.width >= 1100 ? "SW4" : ""; visible: Ui.width >= 760 && Ui.height >= 700; onClicked: gig.restart() }
                UiButton { objectName: "gigQuit"; size: "s"; visible: Ui.height >= 700; text: "QUIT"; hint: Ui.width >= 1100 ? "SW5" : ""; onClicked: gig.quit() }
            }
            Rectangle {  // how far into the song
                id: progress
                objectName: "gigProgress"
                anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
                height: Math.max(2, Ui.dp(3))
                radius: height / 2
                color: Ui.c.selection
                readonly property real to: gig && gig.model && gig.model.view ? (gig.model.view.to || 1) : 1
                readonly property real at: gig && gig.feed ? Math.max(0, Number(gig.feed.songTime) || 0) : 0
                Rectangle { width: parent.width * Math.max(0, Math.min(1, parent.at / parent.to)); height: parent.height; radius: parent.radius; color: Ui.c.orange }
            }
        }
    }
    ColumnLayout {
        id: runPage
        anchors.fill: parent
        visible: root.running
        spacing: Ui.gapXs

        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Loader {
                id: gigHighway  // (not "highway": HighwayView reads that name as LEARN's model)
                anchors.fill: parent
                active: root.running || root.phase === "loading"  // made while the song loads: the count-in comes up at once
                source: "HighwayView.qml"
                onLoaded: {
                    item.model = Qt.binding(() => gig.model)
                    item.feed = Qt.binding(() => gig.feed)
                    item.game = Qt.binding(() => root.running ? root.s.run : null)
                    item.controls = false
                    item.showResults = false
                    item.homeButton = false
                    item.gameBar = gameBarComponent
                }
            }
            Rectangle {  // the count-in: one big beat at a time, over the lanes
                objectName: "gigCount"
                anchors.centerIn: parent
                visible: root.phase === "countin"
                width: Math.min(parent.width * 0.9, Math.max(countCol.implicitWidth + 2 * Ui.gapXl, Ui.hero * 2))
                height: Math.min(parent.height * 0.95, countCol.implicitHeight + 2 * Ui.gapL)
                radius: Ui.radiusL
                color: Qt.alpha(Ui.c.darker_background, 0.88)
                border.width: Math.max(2, 2 * Ui.line)
                border.color: Ui.c.orange
                ColumnLayout {
                    id: countCol
                    anchors.centerIn: parent
                    width: parent.width - 2 * Ui.gapL
                    spacing: 0
                    UiText { Layout.fillWidth: true; role: "label"; horizontalAlignment: Text.AlignHCenter; color: Ui.c.orange
                             text: "GET READY" }
                    UiStageText {
                        id: countNum
                        Layout.fillWidth: true; Layout.preferredWidth: 1
                        horizontalAlignment: Text.AlignHCenter
                        max: Math.min(Ui.hero, Math.round(runPage.height * 0.35)); min: Ui.title
                        text: String((root.s.run || {}).count || "")
                        color: Ui.c.bright_foreground
                    }
                }
            }
            Rectangle {  // paused: the song holds where it stopped
                objectName: "gigPaused"
                anchors.centerIn: parent
                visible: root.phase === "paused"
                width: Math.min(parent.width * 0.95, pauseCol.implicitWidth + 2 * Ui.gapXl)
                height: Math.min(parent.height * 0.95, pauseCol.implicitHeight + 2 * Ui.gapL)
                radius: Ui.radiusL
                color: Qt.alpha(Ui.c.darker_background, 0.92)
                border.width: Math.max(2, 2 * Ui.line)
                border.color: Ui.c.orange
                ColumnLayout {
                    id: pauseCol
                    anchors.centerIn: parent
                    spacing: Ui.gapS
                    UiStageText { Layout.alignment: Qt.AlignHCenter; Layout.preferredWidth: Math.min(Ui.dp(520), root.width * 0.8)
                                  horizontalAlignment: Text.AlignHCenter; max: Ui.stage; min: Ui.title; text: "PAUSED"; color: Ui.c.orange }
                    UiText { Layout.alignment: Qt.AlignHCenter; role: "body"; visible: runPage.height >= Ui.dp(260)
                             text: "Score " + ((root.s.run || {}).scoreText || "0") + " · it counts you back in" }
                    RowLayout {
                        Layout.alignment: Qt.AlignHCenter
                        spacing: Ui.gapS
                        UiButton { size: "l"; primary: true; tone: "orange"; text: "▶ RESUME"; hint: "SW1"; onClicked: gig.resume() }
                        UiButton { size: "l"; text: "RESTART"; hint: "SW4"; onClicked: gig.restart() }
                        UiButton { size: "l"; text: "QUIT"; hint: "SW5"; onClicked: gig.quit() }
                    }
                }
            }
        }
    }

    // ------------------------------------------------------------------ the end
    GigEnd {
        anchors.fill: parent
        visible: root.phase === "done"
        r: root.s.result || ({})
        lines: root.s.lines || []
        reducedMotion: root.reducedMotion
    }
}
