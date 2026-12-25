import QtQuick
import QtQuick.Layouts

// MINI-GAMES (D111): NOTE HUNT, POCKET and SHAPE SHIFTER, played on the guitar and the pedal, read from 2 m.
// A page (LEARN's: win.open("games")) with four faces, from games.state.phase (minigames_bridge.Games):
//   pick   the games as cards (MiniGameCard), the lit one is SW1's
//   card   one game's start screen: its picture, your best, Start (and NOTE HUNT's ANYWHERE / ON A STRING)
//   count  3 · 2 · 1 (POCKET counts in with its click instead)
//   round  the target in hero type (a note, the click's BPM, a chord and its notes), time, score, combo, the last verdict
//   end    the score counting up, a new best's moment, what happened in words; Play again, Next game. Any press shows
//          it all at once
// Each game has its own hue and picture (MiniGameArt). A hit sparks, a wrong note knocks the target, the last ten seconds
// beat once each.
// The pedal: LEARN's bank (9), its bottom row while this page is up (games.state.pedal, the router's table): SW1 START /
// AGAIN, SW2 / SW3 the game before / after, SW4 STOP, SW5 QUIT. Keys: Space or Enter START / AGAIN, ← → the game, Esc.
//
// Root API: close() (its Back: Main.qml calls win.back(), which asks back() first), leave() (the pedal's QUIT: off
// the page), back() -> bool (Esc: a round stops, a card goes back to the picker; false on the picker). Data: the `games` context property. Nothing here runs per frame
// but the target's timer bar (one NumberAnimation per target) and a 4 Hz clock while a round is on screen.
UiModal {
    id: view
    objectName: "miniGames"
    readonly property var g: typeof games !== "undefined" && games ? games.state : ({})
    readonly property string phase: g.phase || "pick"
    readonly property var info: g.info || ({})
    readonly property var rd: g.round || ({})
    readonly property var target: rd.target || null
    readonly property var end: g.end || ({})
    readonly property bool playing: phase === "round" || phase === "count"
    readonly property bool tight: height < Ui.dp(470)  // a short tile: the HUD on one line, no rule line

    title: phase === "pick" ? "Mini-games" : (info.name || "")
    subtitle: phase === "card" ? (info.rule || "") : ""
    readonly property color hue: tint.hue
    MiniGameArt { id: tint; visible: false; game: view.g.game || "hunt" }  // (its hue)
    FxBackdrop {  // the game's own light on its screen; none under a round
        parent: view.card
        z: -1
        anchors.fill: parent
        visible: view.phase === "card" || view.phase === "end"
        hue: view.phase === "end" && view.end.newBest ? Ui.c.yellow : view.hue
        energy: view.phase === "end" ? 0.7 : 0.4
    }
    page: true
    scrollBody: false
    accent: phase === "pick" ? Ui.c.accent : hue
    signal leave()  // the pedal's QUIT: off the page at once (Back and Esc step back one face first: back())
    onVisibleChanged: if (typeof games !== "undefined" && games) games.setShown(visible)
    Component.onCompleted: if (typeof games !== "undefined" && games && visible) games.setShown(true)

    readonly property string tone: g.game === "pocket" ? "orange" : g.game === "shapes" ? "magenta" : "cyan"
    // what a note does: sparks at the target for a right one, red and a knock for a wrong one; the line under it says which
    function answer(e) {
        if (!visible || phase !== "round" || !e) return
        const p = targetText.mapToItem(sparks, targetText.width / 2, targetText.height / 2)
        if (e.kind === "hit" || e.kind === "shape") sparks.burst(p.x, p.y, view.hue, 16)
        else if (e.kind === "tight") sparks.burst(p.x, p.y, view.hue, 6)
        else if (e.kind === "wrong") { knock.go(0.6); slip.restart() }
        if (e.kind !== "note") sayIn.restart()
    }
    function toneOf(kind) {
        return kind === "hit" || kind === "tight" || kind === "shape" ? "good"
             : kind === "ok" || kind === "note" ? "info" : kind === "miss" ? "warn" : "bad"
    }
    Timer { id: slip; interval: 260 }  // the target is red this long after a wrong note
    function skip() { if (endSeq.running) { endSeq.stop(); endScore.skip(); view.toldBest = true; view.celebrate() } }
    property bool toldBest: false
    property int celebrated: 0
    onPhaseChanged: {
        endSeq.stop()
        toldBest = Fx.off
        if (phase === "end" && Fx.on) { endScore.play(0); endSeq.start() }
    }
    function celebrate() {
        if (phase !== "end" || !end.newBest || Fx.off) return
        celebrated++
        const p = bestLine.mapToItem(sparks, bestLine.width / 2, bestLine.height / 2)
        const side = bestLine.width / 2 + Ui.gapXl  // beside the words, not on them
        sparks.burst(p.x - side, p.y, Ui.c.yellow, 24)
        sparks.burst(p.x + side, p.y, view.hue, 24)
    }
    SequentialAnimation {
        id: endSeq
        PauseAnimation { duration: Fx.show }
        ScriptAction { script: { view.toldBest = true; view.celebrate() } }
    }
    FxCount { id: endScore; value: view.end.score || 0 }
    FxBurst { id: sparks; parent: view.card; anchors.fill: parent; z: 6; property var audit: "exempt" }
    FxShake { id: knock; target: targetText }
    PointHandler { parent: view.card; acceptedButtons: Qt.AllButtons; onActiveChanged: if (active) view.skip() }  // passive: a button pressed still gets it
    readonly property int presses: typeof rig !== "undefined" && rig && rig.state ? (rig.state.presses || 0) : 0
    onPressesChanged: skip()

    function back() { return typeof games !== "undefined" && games ? games.back() : false }

    Connections {
        target: typeof games !== "undefined" ? games : null
        function onQuit() { view.leave() }
        function onVerdict(e) { view.answer(e) }
    }

    Shortcut { sequences: ["Space", "Return", "Enter"]; enabled: view.visible && !view.playing; onActivated: endSeq.running ? view.skip() : games.go() }
    Shortcut { sequence: "Right"; enabled: view.visible && !view.playing; onActivated: games.next() }
    Shortcut { sequence: "Left"; enabled: view.visible && !view.playing; onActivated: games.prev() }

    actions: [
        UiButton { visible: view.phase === "card"; text: "Start"; icon: "play"; hint: Ui.level >= 2 ? "Space" : ""
                   size: "l"; primary: true; tone: view.tone; action: true; onClicked: games.go() },
        UiButton { visible: view.phase === "end"; text: "Play again"; icon: "restart"; hint: Ui.level >= 2 ? "Space" : ""
                   size: "l"; primary: true; tone: view.tone; action: true; onClicked: games.go() },
        UiButton { visible: view.phase === "card" || view.phase === "end"; text: Ui.narrow ? "" : "Next game"; icon: "arrow-right"
                   size: "l"; action: true; Accessible.name: "Next game"; onClicked: games.next() },
        UiButton { visible: view.playing; text: "Stop"; icon: "stop"; action: true; onClicked: games.stop() }
    ]

    // ---------------------------------------------------------------- the picker
    UiGrid {
        id: pickGrid
        visible: view.phase === "pick"
        // a card's own height decides its face: the full card (rule, a big best) when its cell has the room, else a row
        readonly property real cellH: (height - (Math.ceil(3 / Math.max(1, columns)) - 1) * rowSpacing) / Math.ceil(3 / Math.max(1, columns))
        Layout.fillWidth: true
        Layout.fillHeight: true
        minCell: 260; maxColumns: 3
        Repeater {
            model: view.phase === "pick" ? (view.g.games || []) : []
            MiniGameCard {
                Layout.fillWidth: true; Layout.fillHeight: true
                game: modelData
                compact: pickGrid.cellH < Ui.dp(170)
                onPlay: id => { games.pick(id) }
                FxEnter { order: index; from: "pop" }
            }
        }
    }

    // ---------------------------------------------------------------- a game's start card
    ColumnLayout {
        visible: view.phase === "card"
        Layout.fillWidth: true
        Layout.fillHeight: true
        spacing: Ui.gapM
        RowLayout {  // NOTE HUNT's variant
            visible: view.g.game === "hunt"
            Layout.fillWidth: true
            spacing: Ui.gapS
            UiText { role: "bodyLarge"; elide: Text.ElideNone; text: "Find it" }
            UiButton { size: "s"; text: "Anywhere"; checked: !(view.g.options || {}).string; onClicked: games.setOption("string", false) }
            UiButton { size: "s"; text: "On one string"; checked: !!(view.g.options || {}).string; onClicked: games.setOption("string", true) }
            Item { Layout.fillWidth: true }
        }
        UiText {
            Layout.fillWidth: true
            visible: !!view.g.error
            role: "bodyLarge"; tone: "bad"; wrapMode: Text.WordWrap; maximumLineCount: 2
            text: view.g.error || ""
        }
        MiniGameArt {
            Layout.fillWidth: true; Layout.fillHeight: true
            Layout.minimumHeight: 0; Layout.preferredHeight: 1
            game: view.g.game || "hunt"
        }
        UiStageText {
            Layout.fillWidth: true; Layout.preferredWidth: 1
            horizontalAlignment: Text.AlignHCenter
            max: Ui.stage; min: Ui.title
            text: view.g.best ? "Best " + view.g.best : "No score yet"
            color: view.g.best ? Ui.c.yellow : Ui.c.foreground
        }
    }

    // ---------------------------------------------------------------- 3 · 2 · 1
    ColumnLayout {
        visible: view.phase === "count"
        Layout.fillWidth: true
        Layout.fillHeight: true
        spacing: Ui.gapS
        UiStageText {
            id: countNum
            Layout.fillWidth: true; Layout.preferredWidth: 1
            Layout.fillHeight: true; Layout.preferredHeight: 1
            fitHeight: true
            horizontalAlignment: Text.AlignHCenter
            max: Math.round(Ui.hero * 4); min: Ui.title
            text: String(view.g.count || "")
            color: view.hue
            onTextChanged: if (Fx.on && view.phase === "count") countIn.restart()
            NumberAnimation { id: countIn; target: countNum; property: "scale"; from: 1.35; to: 1; duration: Fx.quick; easing.type: Fx.out }
        }
    }

    // ---------------------------------------------------------------- the round
    ColumnLayout {
        id: roundCol
        visible: view.phase === "round"
        Layout.fillWidth: true
        Layout.fillHeight: true
        spacing: view.tight ? Ui.gapXs : Ui.gapS

        // the time left, ticking on screen from the state's stamp (no Python per tick)
        property real nowS: Date.now() / 1000
        Timer { interval: 250; repeat: true; running: view.visible && view.phase === "round"; onTriggered: roundCol.nowS = Date.now() / 1000 }
        readonly property real leftS: Math.max(0, (view.rd.left || 0) - Math.max(0, roundCol.nowS - (view.g.stamp || roundCol.nowS)))
        readonly property string clock: Math.floor(leftS / 60) + ":" + String(Math.floor(leftS % 60)).padStart(2, "0")

        FxCount { id: roundScore; value: view.rd.score || 0; duration: Fx.quick }

        component Hud: ColumnLayout {
            id: hud
            property string label: ""
            property string value: ""
            property string tone: ""
            property int beat: 0      // it pops each time this goes up
            property int beatWas: 0
            onBeatChanged: { if (beat > beatWas && Fx.on && view.phase === "round") hudPop.restart(); beatWas = beat }
            spacing: 0
            UiText { Layout.fillWidth: true; role: "body"; text: hud.label; horizontalAlignment: Text.AlignHCenter }
            UiStageText {
                id: hudValue
                objectName: "gameHud"
                Layout.fillWidth: true; Layout.preferredWidth: 1
                horizontalAlignment: Text.AlignHCenter
                max: Ui.stage; min: Ui.title
                text: hud.value
                tone: hud.tone
                NumberAnimation { id: hudPop; target: hudValue; property: "scale"; from: 1.22; to: 1; duration: Fx.quick; easing.type: Fx.out }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.gapL
            Hud { Layout.fillWidth: true; Layout.preferredWidth: 1; label: view.g.game === "pocket" ? "Beats left" : "Time"
                  value: view.g.game === "pocket" ? (view.target ? String(Math.max(0, view.target.of - view.target.beat)) : "")
                                                  : roundCol.clock
                  tone: view.g.game !== "pocket" && roundCol.leftS < 10 ? "warn" : ""
                  beat: view.g.game !== "pocket" && roundCol.leftS < 10 ? 10 - Math.floor(roundCol.leftS) : 0 }
            Hud { Layout.fillWidth: true; Layout.preferredWidth: 1; label: "Score"; value: String(Math.round(roundScore.shown)) }
            Hud { Layout.fillWidth: true; Layout.preferredWidth: 1; label: "Combo"
                  value: (view.rd.combo || 0) + ((view.rd.mult || 1) > 1 ? " ×" + view.rd.mult : "")
                  tone: (view.rd.mult || 1) > 1 ? view.tone : ""; beat: view.rd.mult || 1 }
        }

        // the target: what to play now, in hero type
        Item {
            id: stageBox
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: Ui.dp(60)
            ColumnLayout {
                anchors.fill: parent
                spacing: 0
                UiText {
                    Layout.fillWidth: true
                    visible: !view.tight && view.g.game === "pocket"
                    role: "bodyLarge"; horizontalAlignment: Text.AlignHCenter
                    text: view.target && view.target.count ? "Listen" : "Pick on the click"
                    color: Ui.c.foreground
                }
                UiStageText {  // the one thing read from 2 m: as tall as the box lets it (D111 follow-up)
                    id: targetText
                    objectName: "gameTarget"
                    onTextChanged: if (Fx.on && view.phase === "round" && view.g.game !== "pocket") targetIn.restart()  // a new one to find
                    NumberAnimation { id: targetIn; target: targetText; property: "scale"; from: 0.8; to: 1; duration: Fx.quick; easing.type: Fx.pop }
                    Layout.fillWidth: true; Layout.preferredWidth: 1
                    Layout.fillHeight: true; Layout.preferredHeight: 6
                    fitHeight: true
                    horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                    max: Math.round(Ui.hero * 4); min: Ui.headline
                    text: view.target ? view.target.text : ""
                    color: slip.running ? Ui.c.red : Ui.c.bright_foreground
                }
                UiStageText {  // the other spelling, the string, the BPM, the chord's notes
                    Layout.fillWidth: true; Layout.preferredWidth: 1
                    Layout.fillHeight: true; Layout.preferredHeight: 1
                    Layout.maximumHeight: Math.round(Ui.stage * 1.1)
                    fitHeight: true
                    visible: view.g.game !== "shapes" && text !== ""
                    horizontalAlignment: Text.AlignHCenter
                    max: Math.round(Ui.stage * 0.7); min: Ui.bodyLarge
                    text: !view.target ? "" : view.g.game === "hunt" ? (view.target.alt ? "or " + view.target.alt + "  " : "") + view.target.sub
                                                                     : view.target.sub || ""
                    color: view.hue
                }
                RowLayout {  // SHAPE SHIFTER: the chord's notes, the ones played lit, the next ringed
                    visible: view.g.game === "shapes" && !!view.target
                    Layout.fillWidth: true
                    Layout.fillHeight: true; Layout.preferredHeight: 2
                    Layout.maximumHeight: Math.round(Ui.stage * 1.4)
                    spacing: Ui.gapM
                    Item { Layout.fillWidth: true }
                    Repeater {
                        model: view.g.game === "shapes" && view.target ? view.target.notes : []
                        Rectangle {
                            Layout.fillHeight: true
                            Layout.maximumHeight: Ui.stage * 1.4
                            Layout.preferredWidth: Math.min(Ui.stage * 2.2, (stageBox.width - 6 * Ui.gapM) / 4)
                            radius: Ui.radiusM
                            color: modelData.done ? Qt.alpha(Ui.c.green, 0.28) : "transparent"
                            border.width: modelData.next ? Math.max(3, 3 * Ui.line) : Ui.line
                            border.color: modelData.done ? Ui.c.green : modelData.next ? view.hue : Ui.c.selection
                            UiStageText {
                                anchors { fill: parent; margins: Ui.gapXs }
                                fitHeight: true
                                horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                                max: Ui.stage; min: Ui.bodyLarge
                                text: modelData.n
                                color: modelData.done ? Ui.c.green : modelData.next ? Ui.c.bright_foreground : Ui.c.foreground
                            }
                        }
                    }
                    Item { Layout.fillWidth: true }
                }
                RowLayout {  // POCKET: the bar's four beats, the one just played lit
                    visible: view.g.game === "pocket" && !!view.target
                    Layout.alignment: Qt.AlignHCenter
                    Layout.preferredHeight: Ui.stage * 0.5
                    spacing: Ui.gapL
                    Repeater {
                        model: 4
                        Rectangle {
                            readonly property bool on: !!view.target && view.target.bar === index
                            Layout.preferredWidth: Ui.stage * 0.5; Layout.preferredHeight: Ui.stage * 0.5
                            radius: width / 2
                            color: on ? (index === 0 ? Ui.c.yellow : view.hue) : "transparent"
                            border.width: Math.max(2, 2 * Ui.line)
                            border.color: index === 0 ? Ui.c.yellow : view.hue
                        }
                    }
                }
            }
        }

        // NOTE HUNT: this target's time, a bar that runs down
        Rectangle {
            id: timerBar
            visible: view.g.game === "hunt"
            Layout.fillWidth: true
            Layout.preferredHeight: Math.max(Ui.dp(10), Ui.stage * 0.18)
            radius: height / 2
            color: Ui.c.darker_background
            border.width: Ui.line; border.color: Ui.c.selection
            property real frac: 1
            Rectangle {
                width: parent.width * timerBar.frac; height: parent.height; radius: parent.radius
                color: timerBar.frac < 0.3 ? Ui.c.red : timerBar.frac < 0.6 ? Ui.c.yellow : Ui.c.green
            }
            NumberAnimation on frac { id: drain; running: false; to: 0 }
            function restart() {
                const t = view.target
                drain.stop()
                if (!t || view.phase !== "round" || view.g.game !== "hunt" || !t.limit) return
                frac = Math.max(0, Math.min(1, t.left / t.limit))
                if (view.g.pinned) return  // a demo state holds still
                drain.duration = Math.max(1, t.left * 1000)
                drain.start()
            }
            Component.onCompleted: restart()
            onVisibleChanged: restart()
            Connections {
                target: typeof games !== "undefined" ? games : null
                function onStateChanged() { timerBar.restart() }
            }
        }

        // the last verdict, in words and color
        UiStageText {
            id: lastLine
            Layout.fillWidth: true; Layout.preferredWidth: 1
            horizontalAlignment: Text.AlignHCenter
            max: Math.round(Ui.stage * 0.8); min: Ui.bodyLarge
            readonly property var e: view.rd.last || null
            text: !e ? (view.g.game === "shapes" ? "Low to high, any octave" : " ")
                 : (e.text || "") + (e.points ? "  +" + e.points : "")
            tone: !e ? "" : view.toneOf(e.kind)
            NumberAnimation { id: sayIn; target: lastLine; property: "scale"; from: Fx.on ? 1.2 : 1; to: 1; duration: Fx.quick; easing.type: Fx.out }
        }
    }

    // ---------------------------------------------------------------- the end card
    ColumnLayout {
        visible: view.phase === "end"
        Layout.fillWidth: true
        Layout.fillHeight: true
        spacing: Ui.gapS
        UiStageText {
            Layout.fillWidth: true; Layout.preferredWidth: 1
            Layout.fillHeight: true; Layout.preferredHeight: 3
            fitHeight: true
            horizontalAlignment: Text.AlignHCenter
            max: Ui.hero; min: Ui.headline
            objectName: "gameFinalScore"
            text: String(Math.round(endScore.counting ? endScore.shown : view.end.score || 0))
            Accessible.name: "Score " + (view.end.score || 0)
            color: view.end.newBest && view.toldBest ? Ui.c.yellow : Ui.c.bright_foreground
        }
        RowLayout {
            id: bestLine
            objectName: "gameBest"
            Layout.alignment: Qt.AlignHCenter
            Layout.fillWidth: false  // (a layout fills by default) as wide as its words, in the middle
            Layout.maximumWidth: parent.width
            spacing: Ui.gapM
            opacity: view.toldBest ? 1 : 0
            onOpacityChanged: if (opacity === 1 && view.end.newBest && Fx.on) bestIn.restart()
            NumberAnimation { id: bestIn; target: bestLine; property: "scale"; from: 1.25; to: 1; duration: Fx.swap; easing.type: Fx.pop }
            UiIcon { visible: !!view.end.newBest; name: "trophy"; size: Math.round(Ui.stage * 0.7); color: Ui.c.yellow }
            UiText {
                Layout.fillWidth: true
                role: "headline"
                font.pixelSize: Math.max(Ui.title, Math.round(Ui.stage * 0.6))
                text: view.end.newBest ? (view.end.before ? "New best! It was " + view.end.before : "Your first best") : "Best " + (view.end.best || 0)
                color: view.end.newBest ? Ui.c.yellow : Ui.c.foreground
            }
        }
        Repeater {
            model: view.phase === "end" && !view.tight ? (view.end.lines || []) : (view.end.lines || []).slice(0, 1)
            UiText { Layout.fillWidth: true; role: "bodyLarge"; horizontalAlignment: Text.AlignHCenter; text: String(modelData).replace(/ · /g, ", ") }
        }
    }
}
