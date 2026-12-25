import QtQuick
import QtQuick.Layouts
import QtQuick.Dialogs

// GIG (experiments D110): play a whole song start to finish, for fun, and get a big score at the end.
// The fifth mode (Main.qml mounts it when this file is there: app.views()["gig"]). From the `gig` context
// property (gig_bridge.Gig, rules in gig.py):
//   list      song select (D119): the song chosen is the stage (its picture, title, stars and best score, the level's five
//             tiles, the speed, one PLAY), every song in a list beside it (GigSongRow), the mini-games under them.
//             Keys: ← → the song, Enter PLAY
//   countin   the highway over the whole song, a 4-beat count big over it
//   playing   the highway with the score and the multiplier in its heads-up row (HighwayView.game: hudGame)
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
    // the song chosen is the stage; the others wait beside it (a wide page) or under it
    readonly property bool split: width >= Ui.dp(860) && width > height * 1.15
    readonly property bool tight: height < Ui.dp(430)
    readonly property var best: s.record && s.record.score !== undefined ? s.record : null
    readonly property color comboHue: mult >= 4 ? Ui.c.magenta : mult >= 3 ? Ui.c.green : mult >= 2 ? Ui.c.cyan : Ui.c.orange

    function clock(sec) { const m = Math.floor(sec / 60); const x = Math.round(sec % 60); return m + ":" + (x < 10 ? "0" : "") + x }
    function group(n) { return String(Math.round(n)).replace(/\B(?=(\d{3})+$)/g, ",") }  // gig.group()

    FxBackdrop {  // the lamp over the menu and the end; a song playing has the lanes and nothing behind them
        anchors.fill: parent
        visible: !root.running
        hue: root.phase === "done" && root.s.result && root.s.result.newRecord ? Ui.c.yellow : Ui.c.orange
        energy: root.phase === "done" ? 0.7 : 0.4
    }

    // ------------------------------------------------------------------ the songs
    Shortcut { sequences: ["Return", "Enter"]; enabled: listPage.visible && root.phase === "list"; onActivated: gig.start() }
    Shortcut { sequence: "Right"; enabled: listPage.visible; onActivated: gig.nextSong() }
    Shortcut { sequence: "Left"; enabled: listPage.visible; onActivated: gig.prevSong() }
    readonly property string songNow: s.song || ""
    onSongNowChanged: { artIn.play(); titleIn.play(); Qt.callLater(songList.follow) }

    GridLayout {
        id: listPage
        anchors.fill: parent
        visible: root.phase === "list" || root.phase === "loading"
        columns: root.split ? 2 : 1
        columnSpacing: Ui.gapXl
        rowSpacing: root.tight ? Ui.gapS : Ui.gapM

        ColumnLayout {  // the stage: the song chosen, how hard, how fast, PLAY
            id: stage
            Layout.fillWidth: true
            Layout.fillHeight: root.split
            Layout.preferredWidth: 3
            spacing: root.tight ? Ui.gapS : Ui.gapM

            RowLayout {
                id: marquee
                Layout.fillWidth: true
                Layout.fillHeight: root.split
                Layout.minimumHeight: 0
                Layout.preferredHeight: root.split ? Ui.dp(200) : root.tight ? Ui.dp(76) : Ui.dp(230)
                Layout.maximumHeight: Ui.dp(400)
                spacing: Ui.gapL
                GigArt {
                    objectName: "gigArt"
                    readonly property real side: Math.min(marquee.height, stage.width * 0.36)
                    Layout.preferredWidth: side; Layout.preferredHeight: side
                    Layout.alignment: Qt.AlignVCenter
                    visible: !!root.s.card && !(root.tight && root.width < Ui.dp(560))
                    radius: Ui.radiusM
                    name: root.s.card ? root.s.card.title || "" : ""
                    cover: root.s.card ? root.s.card.cover || "" : ""
                    FxEnter { id: artIn; from: "pop" }
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    spacing: root.tight ? 0 : Ui.gapXs
                    UiStageText {
                        objectName: "gigSongTitle"
                        Layout.fillWidth: true; Layout.preferredWidth: 1
                        Layout.fillHeight: true; Layout.preferredHeight: 1; Layout.minimumHeight: Ui.bodyLarge * 1.4
                        fitHeight: true; lines: 2
                        max: Math.round(Ui.stage * 1.1); min: Ui.bodyLarge
                        verticalAlignment: Text.AlignBottom
                        text: root.s.card ? root.s.card.title || "" : (root.songs.length === 0 ? "No songs with stems yet" : "")
                        FxEnter { id: titleIn; from: "right" }
                    }
                    UiText {
                        Layout.fillWidth: true; role: root.tight ? "body" : "bodyLarge"; color: Ui.c.light_foreground
                        text: !root.s.card ? "" : [root.s.card.artist, root.s.card.seconds > 0 ? root.clock(root.s.card.seconds) : "", root.s.card.tuning,
                              root.s.card.backing === false ? "no backing yet" : ""].filter(x => x).join(" · ")
                    }
                    RowLayout {  // the best at this level and speed
                        Layout.fillWidth: true
                        visible: !!root.s.card
                        spacing: Ui.gapM
                        GigStars { objectName: "gigBestStars"; stars: root.best ? root.best.stars : 0; size: root.tight ? Ui.title : Math.round(Ui.stage * 0.62) }
                        UiStageText {
                            objectName: "gigBest"
                            Layout.fillWidth: true; Layout.preferredWidth: 1
                            max: root.tight ? Ui.title : Math.round(Ui.stage * 0.62); min: Ui.body
                            text: root.best ? root.best.scoreText : "No score yet"
                            color: root.best ? Ui.c.yellow : Ui.c.foreground
                        }
                    }
                }
                GigButton {  // a short tile: PLAY sits beside the title
                    visible: root.tight && !root.split
                    objectName: "gigStartShort"
                    text: root.phase === "loading" ? "LOADING" : "PLAY"; icon: "play"; hint: "SW1"
                    enabled: root.phase === "list" && !!root.s.card
                    onClicked: gig.start()
                }
            }

            RowLayout {  // the level and the speed (the level is fixed once the song starts)
                Layout.fillWidth: true
                spacing: Ui.gapXs
                Repeater {
                    model: 5
                    FxPanel {
                        id: lv
                        required property int index
                        readonly property var had: ((root.s.card || {}).best || {})[String(index + 1)] || null
                        objectName: "gigLevel" + (index + 1)
                        Layout.fillWidth: true; Layout.preferredWidth: 1
                        implicitHeight: lvCol.implicitHeight + (root.tight ? Ui.gapXs : 2 * Ui.gapXs)
                        Layout.minimumHeight: Ui.minTouch
                        hue: Ui.c.orange
                        selected: root.s.level === index + 1
                        hot: lvHit.containsMouse || activeFocus
                        pressed: lvHit.pressed
                        activeFocusOnTab: true
                        Keys.onReturnPressed: gig.setLevel(index + 1)
                        Accessible.role: Accessible.Button
                        Accessible.name: "Level " + (index + 1)
                        ColumnLayout {
                            id: lvCol
                            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: Ui.gapXs }
                            spacing: 0
                            RowLayout {
                                Layout.alignment: Qt.AlignHCenter
                                spacing: Ui.gapXs
                                UiText { role: root.tight ? "bodyLarge" : "headline"; font.bold: true; elide: Text.ElideNone
                                         text: (root.tight ? "L" : "") + (lv.index + 1); color: lv.selected ? Ui.c.bright_foreground : Ui.c.foreground }
                                UiIcon { visible: !!lv.had && lv.width >= Ui.dp(64); name: "star"; size: Ui.bodyLarge; color: Ui.c.yellow }
                                UiText { visible: !!lv.had && lv.width >= Ui.dp(64); role: "bodyLarge"; font.bold: true; elide: Text.ElideNone
                                         text: lv.had ? lv.had.stars : ""; color: Ui.c.yellow }
                            }
                            UiText { Layout.fillWidth: true; visible: !root.tight && lv.width >= Ui.dp(92); role: "caption"; horizontalAlignment: Text.AlignHCenter
                                     text: ["Anchors", "Outline", "On the beat", "Eighths", "Every note"][lv.index]
                                     color: lv.selected ? Ui.c.bright_foreground : Ui.c.foreground }
                        }
                        MouseArea { id: lvHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: gig.setLevel(lv.index + 1) }
                    }
                }
                Item { Layout.preferredWidth: Ui.gapS }
                UiButton { size: root.tight ? "s" : "m"; text: "−"; enabled: root.s.speed > root.s.speedMin; Accessible.name: "Slower"; onClicked: gig.nudgeSpeed(-1) }
                ColumnLayout {
                    spacing: 0
                    Layout.preferredWidth: Ui.headline * 2.7
                    UiText { objectName: "gigSpeed"; Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter; role: root.tight ? "bodyLarge" : "headline"; font.bold: true
                             color: Ui.c.bright_foreground; text: root.s.speed + " %" }
                    UiText { visible: !root.tight; Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter; role: "caption"; color: Ui.c.foreground; text: "speed" }
                }
                UiButton { size: root.tight ? "s" : "m"; text: "+"; enabled: root.s.speed < root.s.speedTop; Accessible.name: "Faster"; onClicked: gig.nudgeSpeed(1) }
            }
            UiText {  // the level in words
                Layout.fillWidth: true; role: "body"
                visible: !root.tight
                text: "Level " + root.s.level + " asks for " + (root.s.levelWords || "")
            }
            Flow {  // the record's tuning against the rig's pitch shift, and where its tab comes from
                Layout.fillWidth: true
                spacing: Ui.gapS
                visible: !!root.s.card
                UiButton {
                    objectName: "gigPitch"
                    size: "s"; tone: "warn"; primary: root.pitchOff
                    text: root.pitchOff ? (Ui.level >= 2 ? (root.s.card.tuning || "").toUpperCase() + " RECORD: " : "") + "SET PITCH " + root.st(root.wantPitch)
                                        : "PITCH " + root.st(root.rigPitch) + (root.wantPitch !== null && Ui.level >= 2 ? " · FITS THIS RECORD" : "")
                    onClicked: root.pitchOff ? root.pitchPicked(root.wantPitch) : root.pitchOpened()
                }
                UiButton {
                    objectName: "gigAddTab"
                    visible: !!root.s.guessed && !root.s.picker
                    size: "s"; tone: "info"; enabled: !root.s.tabBusy && root.phase === "list"
                    text: root.s.tabBusy ? "READING…" : "ADD REAL TAB…"
                    onClicked: tabFile.item ? tabFile.item.open() : tabFile.active = true
                }
                UiText {
                    visible: !!root.s.guessed && !root.s.picker && !root.s.status
                    role: "body"; tone: "warn"; height: Ui.minTouch
                    width: Math.min(implicitWidth, parent.width)
                    text: Ui.level >= 2 ? "Guessed tab: expect wrong notes, judged on timing only" : "Guessed tab: timing only"
                }
                UiText {
                    visible: !root.s.picker && !!root.s.status
                    role: "body"; tone: "warn"; height: Ui.minTouch
                    width: Math.min(implicitWidth, parent.width)
                    text: root.s.status || ""
                }
                UiText { visible: !!root.s.picker; role: "body"; height: Ui.minTouch; width: Math.min(implicitWidth, parent.width); text: "Which track is your part?" }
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
            GigButton {
                objectName: "gigStart"
                visible: !root.tight || root.split
                Layout.fillWidth: true
                Accessible.name: "Play the whole song"
                text: root.phase === "loading" ? "GETTING READY" : "PLAY"; icon: "play"; hint: "SW1"
                beckon: true
                enabled: root.phase === "list" && !!root.s.card
                onClicked: gig.start()
            }
        }
        Loader {  // made on the first press: the file dialog costs nothing until then
            id: tabFile
            parent: root
            active: false
            visible: false
            onLoaded: item.open()
            sourceComponent: FileDialog {
                title: "A tab of this song"
                nameFilters: ["Tabs (*.gp *.gp3 *.gp4 *.gp5 *.gpx *.musicxml *.xml *.mxl)", "All files (*)"]
                onAccepted: gig.importTab(selectedFile.toString())
            }
        }

        UiScroll {  // every song, then the mini-games
            id: songList
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.preferredWidth: 2
            Layout.minimumHeight: 0
            spacing: Ui.gapS
            function follow() {  // the pedal moved on: the chosen row stays in view
                for (let i = 0; i < songRep.count; i++) {
                    const it = songRep.itemAt(i)
                    if (!it || !it.chosen) continue
                    const y = it.mapToItem(body, 0, 0).y
                    if (y < contentY) contentY = Math.max(0, y - Ui.gapS)
                    else if (y + it.height > contentY + height) contentY = Math.min(flickable.contentHeight - height, y + it.height + Ui.gapS - height)
                    return
                }
            }
            ColumnLayout {
                objectName: "gigSongs"
                Layout.fillWidth: true
                spacing: Ui.gapS
                Repeater {
                    id: songRep
                    model: root.songs
                    GigSongRow {
                        required property var modelData
                        required property int index
                        objectName: "gigCard_" + modelData.id
                        Layout.fillWidth: true
                        song: modelData
                        level: root.s.level || 3
                        chosen: modelData.id === root.s.song
                        onPicked: gig.select(modelData.id)
                        onPlayed: { gig.select(modelData.id); gig.start() }
                        FxEnter { order: index; from: "right" }
                    }
                }
            }
            // ---- the mini-games (D111) as their own cards (MiniGameCard, from games.state.games). A card opens the one
            // mini-games page (LEARN's) on that game: GigView only says which (minigamePicked).
            UiText {
                id: minigamesTitle
                objectName: "minigamesTitle"
                Layout.fillWidth: true
                Layout.topMargin: Ui.gapS
                visible: mgRep.count > 0
                role: "title"
                text: "Mini-games"
            }
            UiGrid {
                id: minigames
                objectName: "minigames"
                Layout.fillWidth: true
                visible: mgRep.count > 0  // the Repeater's count: the grid's own counts visible cells only
                minCell: 300
                maxColumns: 3
                rowSpacing: Ui.gapS
                Repeater {
                    id: mgRep
                    model: typeof games !== "undefined" && games && games.state ? (games.state.games || []) : []
                    delegate: MiniGameCard {
                        required property var modelData
                        objectName: "minigame_" + modelData.id
                        game: modelData
                        compact: true
                        quiet: true
                        startWords: ""
                        Layout.fillWidth: true
                        onPlay: id => root.minigamePicked(id)
                    }
                }
            }
        }
    }

    // ------------------------------------------------------------------ a song playing
    // What a note does to the numbers over the lanes: the score rolls to its new value, the × grows with a burst and breaks
    // with a knock, a run of right notes is said. All of it sits in the rows above the lanes; nothing goes over them.
    readonly property var run: s.run || ({})
    readonly property int mult: run.mult || 1
    readonly property int streak: run.streak || 0
    property int multWas: 1
    property int streakWas: 0
    property string shout: ""       // the last thing the combo did, in words, for a moment (it takes the song's name's place)
    property color shoutHue: Ui.c.orange
    function say(words, hue) { shout = words; shoutHue = hue; shoutOver.restart() }
    Timer { id: shoutOver; interval: 1600; onTriggered: root.shout = "" }
    onStreakChanged: {
        const was = streakWas
        streakWas = streak
        if (phase !== "playing" || !run.judged) return  // (a restart isn't a slip)
        if (streak < was && was >= 10) say(was + " in a row, then a slip", Ui.c.red)
        else if (streak > was && streak >= 10 && (streak === 10 || streak === 25 || streak % 50 === 0)) say(streak + " in a row", comboHue)
    }
    onMultChanged: {
        if (phase === "playing" && run.judged) mult > multWas ? hudFx.grew() : hudFx.broke(multWas)
        multWas = mult
    }
    onPhaseChanged: if (phase === "loading" || phase === "list") { shout = ""; streakWas = 0; multWas = 1 }

    FxCount { id: roll; value: root.run.score || 0; duration: Fx.quick }
    QtObject {  // HighwayView.game: the run, with the score as it's drawn (a note repaints its number, not the rest)
        id: hudGame
        objectName: "gigHud"
        readonly property int score: root.run.score || 0
        readonly property string scoreText: roll.counting ? root.group(roll.shown) : root.run.scoreText || "0"
        readonly property int mult: root.mult
        readonly property int streak: root.streak
        readonly property var nextMult: root.run.nextMult || null
        readonly property var toNext: root.run.toNext || null
        readonly property int total: root.run.total || 0
        readonly property int count: root.run.count || 0
        readonly property int countOf: root.run.countOf || 4
        readonly property real beat: root.run.beat || 0.5
        readonly property int runNo: root.run.runNo || 0
    }

    // GIG's one header line, in the highway's chips row (HighwayView.gameBar): the song (or what the combo just did), its
    // level and speed, the climb to the next ×, PAUSE / RESTART / QUIT; under it a thin line, how far into the song.
    Component {
        id: gameBarComponent
        Item {
            RowLayout {
                anchors.fill: parent
                anchors.bottomMargin: progress.height + 1
                spacing: Ui.gapS
                Item {
                    Layout.fillWidth: true; Layout.fillHeight: true; Layout.minimumWidth: 0
                    UiText { objectName: "gigRunTitle"; anchors.fill: parent; role: "caption"; visible: root.shout === ""
                             color: Ui.c.foreground; text: root.s.card ? root.s.card.title || "" : "" }
                    UiText { id: shoutText; objectName: "gigShout"; anchors.fill: parent; role: "bodyLarge"; font.bold: true; visible: root.shout !== ""
                             font.pixelSize: Math.max(Ui.minFont, Math.min(Ui.bodyLarge, Math.floor(parent.height * 0.74)))
                             color: root.shoutHue; text: root.shout; FxEnter { from: "left" } }
                }
                Row {  // the climb: one step per right note to the next ×
                    objectName: "gigClimb"
                    visible: Ui.width >= 900 && !!root.run.nextMult
                    Layout.alignment: Qt.AlignVCenter
                    spacing: 2
                    readonly property int from: root.mult === 1 ? 0 : root.mult === 2 ? 10 : 25
                    readonly property int steps: root.mult === 1 ? 10 : root.mult === 2 ? 15 : 25
                    Repeater {
                        model: parent.steps
                        Rectangle {
                            required property int index
                            width: Math.max(3, Ui.dp(4)); height: Math.max(8, Ui.dp(11)); radius: 1
                            color: index < root.streak - parent.from ? root.comboHue : Ui.c.selection
                        }
                    }
                }
                UiChip { size: "s"; visible: !!root.s.guessed && Ui.width >= 900; text: "AUTO · GUESSED"; tone: "warn"; filled: true }
                UiChip { size: "s"; text: "LEVEL " + root.s.level + (Ui.width >= 1100 ? " · " + (root.s.levelName || "") : ""); tone: "magic"; filled: true }
                UiChip { size: "s"; text: "SCORED AT " + root.s.slowest + " %"; tone: "info"
                         visible: Ui.width >= 900 && root.s.slowest !== root.s.speed }  // slowed down on the way: said
                UiButton { objectName: "gigPause"; size: "s"; visible: Ui.height >= 700; text: root.phase === "paused" ? "RESUME" : "PAUSE"
                           hint: Ui.width >= 1100 ? "SW1" : ""; onClicked: gig.togglePause() }
                UiButton { size: "s"; text: "RESTART"; hint: Ui.width >= 1100 ? "SW4" : ""; visible: Ui.width >= 760 && Ui.height >= 700; onClicked: gig.restart() }
                UiButton { objectName: "gigQuit"; size: "s"; visible: Ui.height >= 700; text: "QUIT"; hint: Ui.width >= 1100 ? "SW5" : ""; onClicked: gig.quit() }
            }
            Rectangle {  // how far into the song
                id: progress
                objectName: "gigProgress"
                anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
                height: Math.max(3, Ui.dp(4))
                radius: height / 2
                color: Ui.c.selection
                readonly property real to: gig && gig.model && gig.model.view ? (gig.model.view.to || 1) : 1
                readonly property real at: gig && gig.feed ? Math.max(0, Number(gig.feed.songTime) || 0) : 0
                readonly property int px: Math.round(width * Math.max(0, Math.min(1, at / to)))  // whole px: it moves when there's one to move
                Rectangle { width: progress.px; height: parent.height; radius: parent.radius; color: Ui.c.orange }
                Rectangle { x: Math.min(progress.width - width, Math.max(0, progress.px - width / 2)); anchors.verticalCenter: parent.verticalCenter
                            width: parent.height * 2; height: width; radius: width / 2; color: Ui.c.bright_foreground }
            }
        }
    }
    Item {
        id: runPage
        anchors.fill: parent
        visible: root.running

        Rectangle {  // the light behind the numbers takes the combo's hue (behind the heads-up row, never the lanes)
            objectName: "gigGlow"
            anchors { left: parent.left; right: parent.right; top: parent.top }
            height: gigHighway.item ? gigHighway.item.hudH : 0
            radius: Ui.radiusM
            opacity: root.mult >= 2 ? 0.08 + 0.05 * root.mult : 0
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0; color: Qt.alpha(root.comboHue, 0) }
                GradientStop { position: 0.45; color: root.comboHue }
                GradientStop { position: 1; color: Qt.alpha(root.comboHue, 0) }
            }
            Behavior on opacity { enabled: Fx.on; NumberAnimation { duration: Fx.swap; easing.type: Fx.out } }
        }
        Loader {
            id: gigHighway  // (not "highway": HighwayView reads that name as LEARN's model)
            anchors.fill: parent
            active: root.running || root.phase === "loading"  // made while the song loads: the count-in comes up at once
            source: "HighwayView.qml"
            onLoaded: {
                item.model = Qt.binding(() => gig.model)
                item.feed = Qt.binding(() => gig.feed)
                item.game = Qt.binding(() => root.running ? hudGame : null)
                item.controls = false
                item.showResults = false
                item.homeButton = false
                item.gameBar = gameBarComponent
            }
        }
        Item {  // the heads-up row's sparks, clipped to it
            id: hudFx
            objectName: "gigHudFx"
            anchors { left: parent.left; right: parent.right; top: parent.top }
            height: gigHighway.item ? gigHighway.item.hudH : 0
            clip: true
            enabled: false
            property var audit: "exempt"  // sparks and a falling number, gone in a third of a second
            property int bursts: 0
            property int breaks: 0
            function find(it, name) {
                if (!it) return null
                if (it.objectName === name) return it
                for (let i = 0; i < it.children.length; i++) { const hit = find(it.children[i], name); if (hit) return hit }
                return null
            }
            function at() {  // where the × is drawn
                const m = find(gigHighway.item, "gigMult")
                return m ? m.mapToItem(hudFx, Math.min(m.width, m.contentWidth) / 2, m.height / 2) : Qt.point(width * 0.45, height / 2)
            }
            function grew() { bursts++; const p = at(); sparks.burst(p.x, p.y, root.comboHue, 10 + 4 * root.mult) }
            function broke(m) {
                breaks++
                if (Fx.off) return
                const p = at()
                lost.text = "×" + m
                lost.x = p.x - lost.width / 2; lost.y0 = p.y - lost.height / 2
                fall.restart()
            }
            FxBurst { id: sparks; anchors.fill: parent; most: 40 }
            Text {  // the × that broke drops out of the row
                id: lost
                property real y0: 0
                property real t: 0
                visible: fall.running
                y: y0 + hudFx.height * 0.7 * t
                rotation: 24 * t
                opacity: 1 - t
                color: Ui.c.red
                font { family: Ui.font; bold: true; pixelSize: Math.round(Ui.stage * 0.9) }
                NumberAnimation { id: fall; target: lost; property: "t"; from: 0; to: 1; duration: Fx.swap; easing.type: Easing.InQuad }
            }
        }

        // ---- the count-in: one big beat at a time, over the lanes that wait
        Rectangle {
            id: countBox
            objectName: "gigCount"
            anchors.centerIn: parent
            visible: root.phase === "countin"
            readonly property int left: root.run.count || 0
            readonly property int of: root.run.countOf || 4
            width: Math.min(parent.width * 0.9, Math.max(Ui.hero * 3, Ui.dp(380)))
            height: Math.min(parent.height * 0.95, countCol.implicitHeight + 2 * Ui.gapL)
            radius: Ui.radiusL
            color: Qt.alpha(Ui.c.darker_background, 0.88)
            onLeftChanged: if (visible && Fx.on) beatIn.restart()
            onVisibleChanged: if (visible && Fx.on) beatIn.restart()
            ColumnLayout {
                id: countCol
                anchors.centerIn: parent
                width: parent.width - 2 * Ui.gapL
                spacing: root.tight ? 0 : Ui.gapS
                UiText { Layout.fillWidth: true; role: "title"; horizontalAlignment: Text.AlignHCenter
                         text: countBox.left === 1 ? "Here it comes" : "Get ready" }
                UiStageText {
                    id: countNum
                    objectName: "gigCountNumber"
                    Layout.fillWidth: true; Layout.preferredWidth: 1
                    horizontalAlignment: Text.AlignHCenter
                    max: Math.min(Math.round(Ui.hero * 1.3), Math.round(runPage.height * 0.4)); min: Ui.title
                    text: String(countBox.left || "")
                    color: countBox.left === 1 ? Ui.c.orange : Ui.c.bright_foreground
                    ParallelAnimation {
                        id: beatIn
                        NumberAnimation { target: countNum; property: "scale"; from: 1.45; to: 1; duration: Fx.quick; easing.type: Fx.out }
                        NumberAnimation { target: countNum; property: "opacity"; from: 0.2; to: 1; duration: Fx.tap }
                        onStopped: { countNum.scale = 1; countNum.opacity = 1 }
                    }
                }
                Row {  // the bar being counted
                    Layout.alignment: Qt.AlignHCenter
                    spacing: Ui.gapM
                    Repeater {
                        model: countBox.of
                        Rectangle {
                            required property int index
                            width: Ui.dp(14); height: width; radius: width / 2
                            color: index <= countBox.of - countBox.left ? Ui.c.orange : Ui.c.selection
                        }
                    }
                }
            }
        }

        // ---- paused: the song holds where it stopped
        Rectangle {
            objectName: "gigPaused"
            anchors.fill: parent
            visible: root.phase === "paused"
            color: Qt.alpha(Ui.c.background, 0.86)
            MouseArea { anchors.fill: parent }  // what's under it waits
            Shortcut { sequences: ["Space", "Return", "Enter"]; enabled: root.visible && root.phase === "paused"; onActivated: gig.resume() }
            ColumnLayout {
                id: pauseCol
                anchors.centerIn: parent
                width: Math.min(parent.width - 2 * Ui.gapL, Ui.dp(row ? 760 : 420))
                readonly property bool row: runPage.height < Ui.dp(420)  // a short tile: the choices side by side
                spacing: row ? Ui.gapS : Ui.gapM
                UiStageText { Layout.fillWidth: true; Layout.preferredWidth: 1; horizontalAlignment: Text.AlignHCenter
                              max: Ui.stage; min: Ui.title; text: "Paused" }
                UiText { Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter; role: "bodyLarge"
                         text: (root.run.scoreText || "0") + " points · longest run " + (root.run.bestStreak || root.streak) + (pauseCol.row ? "" : "\nYou get a count-in back") }
                GridLayout {
                    Layout.fillWidth: true
                    columns: pauseCol.row ? 3 : 1
                    rowSpacing: Ui.gapS; columnSpacing: Ui.gapS
                    uniformCellWidths: true
                    GigButton { objectName: "gigResume"; Layout.fillWidth: true; text: "RESUME"; icon: "play"; hint: "SW1"; onClicked: gig.resume(); FxEnter { order: 0 } }
                    GigButton { Layout.fillWidth: true; solid: false; text: "RESTART"; icon: "restart"; hint: "SW4"; onClicked: gig.restart(); FxEnter { order: 1 } }
                    GigButton { Layout.fillWidth: true; solid: false; text: "QUIT"; icon: "close"; hint: "SW5"; onClicked: gig.quit(); FxEnter { order: 2 } }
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
        level: root.s.level || 0
        presses: typeof rig !== "undefined" && rig && rig.state ? (rig.state.presses || 0) : 0
    }
}
