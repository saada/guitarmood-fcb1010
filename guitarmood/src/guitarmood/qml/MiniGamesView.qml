import QtQuick
import QtQuick.Layouts

// MINI-GAMES (D111): NOTE HUNT, POCKET and SHAPE SHIFTER, played on the guitar and the pedal, read from 2 m.
// A page (LEARN's: win.open("games")) with four faces, from games.state.phase (minigames_bridge.Games):
//   pick   the games as cards (MiniGameCard), the lit one is SW1's
//   card   one game's start card: its rule in a line, your best, START (and NOTE HUNT's ANYWHERE / ON A STRING)
//   count  3 · 2 · 1 (POCKET counts in with its click instead)
//   round  the target in hero type (a note, the click's BPM, a chord and its notes), time, score, combo, the last verdict
//   end    the score, NEW BEST or the best, what happened in words; AGAIN, NEXT GAME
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

    title: phase === "pick" ? "MINI-GAMES" : (info.name || "")
    subtitle: phase === "pick" ? "Short rounds on the guitar, from the pedal. Your best is kept."
            : phase === "round" ? "" : (info.rule || "")
    page: true
    scrollBody: false
    accent: Ui.c.cyan
    signal leave()  // the pedal's QUIT: off the page at once (Back and Esc step back one face first: back())
    onVisibleChanged: if (typeof games !== "undefined" && games) games.setShown(visible)
    Component.onCompleted: if (typeof games !== "undefined" && games && visible) games.setShown(true)

    function back() { return typeof games !== "undefined" && games ? games.back() : false }

    Connections {
        target: typeof games !== "undefined" ? games : null
        function onQuit() { view.leave() }
        function onVerdict(e) { flash.show(e) }
    }

    Shortcut { sequences: ["Space", "Return", "Enter"]; enabled: view.visible && !view.playing; onActivated: games.go() }
    Shortcut { sequence: "Right"; enabled: view.visible && !view.playing; onActivated: games.next() }
    Shortcut { sequence: "Left"; enabled: view.visible && !view.playing; onActivated: games.prev() }

    // the pedal's bottom row in words: what SW1-5 do now
    footerText: {
        const p = g.pedal || ({})
        const jobs = (p.jobs || []).filter(j => j.label !== "—")
        return "PEDAL · BANK " + (p.bank !== undefined ? p.bank : 9) + " · " + jobs.map(j => "SW" + j.sw + " " + j.label).join(" · ")
    }
    footerInline: true
    actions: [
        UiButton { visible: view.phase === "card"; text: "START"; icon: "▶"; hint: Ui.level >= 2 ? "Space" : ""
                   primary: true; tone: "cyan"; action: true; onClicked: games.go() },
        UiButton { visible: view.phase === "end"; text: "AGAIN"; icon: "↻"; hint: Ui.level >= 2 ? "Space" : ""
                   primary: true; tone: "cyan"; action: true; onClicked: games.go() },
        UiButton { visible: view.phase === "card" || view.phase === "end"; text: Ui.narrow ? "" : "NEXT GAME"; icon: "▸"
                   hint: Ui.level >= 2 ? "→" : ""; action: true; Accessible.name: "Next game"; onClicked: games.next() },
        UiButton { visible: view.playing; text: "STOP"; icon: "■"; hint: "Esc"; tone: "red"; action: true; onClicked: games.stop() },
        UiButton { visible: view.phase === "card" || view.phase === "end"; text: Ui.narrow ? "" : "ALL GAMES"; icon: "☰"
                   action: true; Accessible.name: "All games"; onClicked: games.back() }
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
                startWords: modelData.current ? "SW1 STARTS IT" : "SW2 · SW3 TO PICK"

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
            UiText { role: "label"; elide: Text.ElideNone; text: "WHERE" }
            UiButton { size: "s"; text: "ANYWHERE"; checked: !(view.g.options || {}).string; onClicked: games.setOption("string", false) }
            UiButton { size: "s"; text: "ON A STRING"; checked: !!(view.g.options || {}).string; onClicked: games.setOption("string", true) }
            Item { Layout.fillWidth: true }
        }
        UiText {
            Layout.fillWidth: true
            visible: !!view.g.error
            role: "bodyLarge"; tone: "bad"; wrapMode: Text.WordWrap; maximumLineCount: 2
            text: view.g.error || ""
        }
        UiText { Layout.fillWidth: true; role: "label"; horizontalAlignment: Text.AlignHCenter; text: "YOUR BEST" }
        UiStageText {
            Layout.fillWidth: true; Layout.preferredWidth: 1
            Layout.fillHeight: true; Layout.preferredHeight: 1
            fitHeight: true
            horizontalAlignment: Text.AlignHCenter
            max: Ui.hero; min: Ui.title
            text: view.g.best ? String(view.g.best) : "—"
            color: view.g.best ? Ui.c.yellow : Ui.c.foreground
        }
        UiStageText {
            Layout.fillWidth: true; Layout.preferredWidth: 1
            horizontalAlignment: Text.AlignHCenter
            max: Math.round(Ui.stage * 0.7); min: Ui.bodyLarge
            text: (view.info.seconds || 60) + " SECONDS · SW1 TO START"
            color: Ui.c.cyan
        }
    }

    // ---------------------------------------------------------------- 3 · 2 · 1
    ColumnLayout {
        visible: view.phase === "count"
        Layout.fillWidth: true
        Layout.fillHeight: true
        spacing: Ui.gapS
        UiText { Layout.fillWidth: true; role: "title"; horizontalAlignment: Text.AlignHCenter; text: "GET READY" }
        UiStageText {
            Layout.fillWidth: true; Layout.preferredWidth: 1
            Layout.fillHeight: true; Layout.preferredHeight: 1
            fitHeight: true
            horizontalAlignment: Text.AlignHCenter
            max: Math.round(Ui.hero * 4); min: Ui.title
            text: String(view.g.count || "")
            color: Ui.c.cyan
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

        component Hud: ColumnLayout {
            id: hud
            property string label: ""
            property string value: ""
            property string tone: ""
            spacing: 0
            UiText { Layout.fillWidth: true; role: "label"; text: hud.label; horizontalAlignment: Text.AlignHCenter }
            UiStageText {
                objectName: "gameHud"
                Layout.fillWidth: true; Layout.preferredWidth: 1
                horizontalAlignment: Text.AlignHCenter
                max: Ui.stage; min: Ui.title
                text: hud.value
                tone: hud.tone
            }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.gapL
            Hud { Layout.fillWidth: true; Layout.preferredWidth: 1; label: view.g.game === "pocket" ? "BEATS LEFT" : "TIME"
                  value: view.g.game === "pocket" ? (view.target ? String(Math.max(0, view.target.of - view.target.beat)) : "")
                                                  : roundCol.clock
                  tone: view.g.game !== "pocket" && roundCol.leftS < 10 ? "warn" : "" }
            Hud { Layout.fillWidth: true; Layout.preferredWidth: 1; label: "SCORE"; value: String(view.rd.score || 0) }
            Hud { Layout.fillWidth: true; Layout.preferredWidth: 1; label: "COMBO"
                  value: (view.rd.combo || 0) + ((view.rd.mult || 1) > 1 ? " ×" + view.rd.mult : "")
                  tone: (view.rd.mult || 1) > 1 ? "magic" : "" }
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
                    visible: !view.tight && view.g.game !== "shapes"
                    role: "label"; horizontalAlignment: Text.AlignHCenter
                    text: view.g.game === "hunt" ? "FIND" : view.target && view.target.count ? "COUNT-IN · LISTEN" : "PICK ON THE CLICK"
                    color: Ui.c.foreground
                }
                UiStageText {  // the one thing read from 2 m: as tall as the box lets it (D111 follow-up)
                    objectName: "gameTarget"
                    Layout.fillWidth: true; Layout.preferredWidth: 1
                    Layout.fillHeight: true; Layout.preferredHeight: 6
                    fitHeight: true
                    horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                    max: Math.round(Ui.hero * 4); min: Ui.headline
                    text: view.target ? view.target.text : ""
                    color: Ui.c.bright_foreground
                }
                UiStageText {  // the other spelling, the string, the BPM, the chord's notes
                    Layout.fillWidth: true; Layout.preferredWidth: 1
                    Layout.fillHeight: true; Layout.preferredHeight: 1
                    Layout.maximumHeight: Math.round(Ui.stage * 1.1)
                    fitHeight: true
                    visible: view.g.game !== "shapes" && text !== ""
                    horizontalAlignment: Text.AlignHCenter
                    max: Math.round(Ui.stage * 0.7); min: Ui.bodyLarge
                    text: !view.target ? "" : view.g.game === "hunt" ? (view.target.alt ? "= " + view.target.alt + " · " : "") + view.target.sub
                                                                     : view.target.sub || ""
                    color: Ui.c.cyan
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
                            border.color: modelData.done ? Ui.c.green : modelData.next ? Ui.c.cyan : Ui.c.selection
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
                            color: on ? (index === 0 ? Ui.c.yellow : Ui.c.cyan) : "transparent"
                            border.width: Math.max(2, 2 * Ui.line)
                            border.color: index === 0 ? Ui.c.yellow : Ui.c.cyan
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

        // the last verdict, in words and colour (the flash shows it big for a moment)
        UiStageText {
            id: lastLine
            Layout.fillWidth: true; Layout.preferredWidth: 1
            horizontalAlignment: Text.AlignHCenter
            max: Math.round(Ui.stage * 0.8); min: Ui.bodyLarge
            readonly property var e: view.rd.last || null
            text: !e ? (view.g.game === "shapes" ? "LOW TO HIGH, ANY OCTAVE" : " ")
                 : (e.text || "") + (e.points ? "  +" + e.points : "")
            tone: !e ? "" : flash.toneOf(e.kind)
        }
    }

    // ---------------------------------------------------------------- the end card
    ColumnLayout {
        visible: view.phase === "end"
        Layout.fillWidth: true
        Layout.fillHeight: true
        spacing: Ui.gapS
        UiText { Layout.fillWidth: true; role: "label"; horizontalAlignment: Text.AlignHCenter; text: "SCORE" }
        UiStageText {
            Layout.fillWidth: true; Layout.preferredWidth: 1
            Layout.fillHeight: true; Layout.preferredHeight: 3
            fitHeight: true
            horizontalAlignment: Text.AlignHCenter
            max: Ui.hero; min: Ui.headline
            text: String(view.end.score || 0)
            color: view.end.newBest ? Ui.c.yellow : Ui.c.bright_foreground
        }
        UiStageText {
            Layout.fillWidth: true; Layout.preferredWidth: 1
            Layout.fillHeight: true; Layout.preferredHeight: 1
            fitHeight: true
            horizontalAlignment: Text.AlignHCenter
            max: Math.round(Ui.stage * 0.8); min: Ui.bodyLarge
            text: view.end.newBest ? (view.end.before ? "★ NEW BEST · WAS " + view.end.before : "★ NEW BEST")
                                   : "BEST " + (view.end.best || 0)
            color: view.end.newBest ? Ui.c.yellow : Ui.c.foreground
        }
        Repeater {
            model: view.phase === "end" && !view.tight ? (view.end.lines || []) : (view.end.lines || []).slice(0, 1)
            UiText { Layout.fillWidth: true; role: "title"; horizontalAlignment: Text.AlignHCenter; text: modelData }
        }
    }

    // ---------------------------------------------------------------- a verdict, big for a moment
    Item {
        id: flash
        // over the body, not in its layout (a moment's word over the target, never moving it)
        parent: view.card
        anchors.centerIn: parent
        width: parent ? parent.width * 0.8 : 0
        height: flashText.implicitHeight
        visible: opacity > 0
        opacity: 0
        z: 5
        property var audit: "exempt"  // a moment's overlay, gone in 0.6 s (it overlaps the target on purpose)
        function toneOf(kind) {
            return kind === "hit" || kind === "tight" || kind === "shape" ? "good"
                 : kind === "ok" || kind === "note" ? "info" : kind === "miss" ? "warn" : "bad"
        }
        function show(e) {
            if (!view.visible || !e || e.kind === "note") return
            flashText.text = e.kind === "hit" ? "✓ " + e.played : e.kind === "shape" ? "✓ " + e.text
                           : e.kind === "tight" ? "TIGHT" : e.kind === "ok" ? "OK" : e.kind === "miss" ? "MISS" : "✕"
            flashText.color = Ui.tone(toneOf(e.kind))
            fade.restart()
        }
        Text {
            id: flashText
            anchors.horizontalCenter: parent.horizontalCenter
            font.family: Ui.font; font.bold: true
            font.pixelSize: Ui.hero
        }
        SequentialAnimation on opacity {
            id: fade
            running: false
            NumberAnimation { to: 0.85; duration: 40 }
            PauseAnimation { duration: 260 }
            NumberAnimation { to: 0; duration: 300 }
        }
    }
}
