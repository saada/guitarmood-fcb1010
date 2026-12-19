import QtQuick
import QtQuick.Layouts
import QtQuick.Window

Window {
    id: win
    width: 1400
    height: 820
    minimumWidth: 320
    minimumHeight: 220
    visible: true
    title: "GuitarMood"

    readonly property var c: rig.colors
    readonly property var st: rig.state
    readonly property var status: rig.status
    readonly property var sw: st.switches
    // The old single factor, for the panels not yet on the responsive primitives (Ui.qml, D93): they
    // still size in n * u. The board and the migrated panels use Ui's tokens instead.
    readonly property bool compact: Ui.compact
    readonly property bool wide: Ui.legacyWide
    readonly property real u: Ui.u
    readonly property var active: sw.find(s => s.on && (s.kind === "scene" || s.kind === "song"))
    readonly property string engine: status.engine || "starting"
    readonly property var pitch: status.pitch
    readonly property bool shifted: !!pitch && pitch.st !== 0
    property bool guitarsOpen: false
    property bool searchOpen: false
    property bool vibeOpen: false
    function openVibe(kind, where) { win.vibeOpen = true; vibePanel.openAs(kind, where) }
    property bool shortsOpen: false
    property bool pitchOpen: false  // PITCH SHIFT: the whole rig up or down, for a record tuned off standard (D99)
    // The screen follows the pedal (D99): bank 9 turns the board into LEARN's practice stage
    readonly property bool learnView: st.mode === "learn"
    property bool studioOpen: false
    property bool camerasOpen: false
    property bool takesOpen: false
    property bool notesOpen: false
    property bool fcbOpen: false
    property bool dropsOpen: false  // the drops & cuts log (health.py, drops.py)
    property bool historyOpen: false  // every change, undoable (history.py, D69)
    property bool getStartedOpen: false  // GET STARTED: the first steps, ticked from disk (onboarding.py, D70)
    property bool progressOpen: false  // PROGRESS: trends and personal bests from the pass log (progress.py, D72)
    property bool pipelineOpen: false  // PIPELINE: every song, from imported to a public Short (pipeline.py, D75)
    function pipelineGo(a) {  // a PIPELINE card's one next action (pipeline.next_action's kinds)
        if (!a || !a.enabled) return
        if (a.kind === "studio") { pipelineOpen = false; shortsOpen = false; studioOpen = true; if (a.song) studio.selectSong(a.song) }
        else if (a.kind === "backing") { studio.queueBacking(a.song); pipeline.refresh() }
        else if (a.kind === "plan") {
            pipelineOpen = false; shortsOpen = true; shortsPanel.planOpen = true
            if (a.state === "ready") rig.shortsAction("plan", "start")
            else if (a.state === "paused") rig.shortsAction("plan", "resume")
        }
        else if (a.kind === "practise") { rig.shortsAction("select", a.section); pipelineOpen = false; shortsOpen = true }
        else if (a.kind === "film") { pipelineOpen = false; pipeline.filmIt(a.song) }  // FILM IT's pre-flight (D76)
        else if (a.kind === "render") { takes.renderShort(a.take); pipeline.refresh() }
        else if (a.kind === "preview") { pipelineOpen = false; pipeline.openShort(a.take) }  // the Short's check and UPLOAD (D77)
        else if (a.kind === "url" && a.url) Qt.openUrlExternally(a.url)
    }
    Connections {  // only if FILM IT or the Short's preview isn't there (app.py sets pipeline.film / .preview)
        target: pipeline
        function onFilmFallback(song, section) {
            if (section) rig.shortsAction("select", section)
            win.pipelineOpen = false; win.shortsOpen = true
            toast.text = "FILM IT: SW4 records a Take at full speed, SW4 again keeps it"; toast.opacity = 1; toastTimer.restart()
        }
        function onPreviewFallback(take, folder) { win.pipelineOpen = false; win.takesOpen = true; takes.show(folder) }
    }
    function openFromGuide(action) {  // a GET STARTED step's button: its panel instead of the guide
        getStartedOpen = false
        if (action === "fcb") fcbOpen = true
        else if (action === "guitars") guitarsOpen = true
        else if (action === "studio") { shortsOpen = false; studioOpen = true }
        else if (action === "shorts") shortsOpen = true
        else if (action === "phone") { shortsOpen = true; shortsPanel.phoneOpen = true }
        else if (action === "takes") takesOpen = true
        else if (action === "cameras") camerasOpen = true
        else if (action === "history") historyOpen = true
        else if (action === "vibe") vibeOpen = true
        else if (action === "pipeline") pipelineOpen = true
    }
    readonly property bool typing: guitarPanel.typing || searchPanel.typing || vibePanel.typing || studioView.typing || takesPanel.typing || notesPanel.typing
                                   || (win.camerasOpen && !!win.activeFocusItem && win.activeFocusItem.cursorPosition !== undefined)
    function openSearch() { searchOpen = true; searchPanel.open() }
    // TUNING − / + and [ / ]: each press moves the shift a semitone, and the total goes to the rig
    // once the presses settle: within 200 ms on rigd, which retunes live (D89); after 900 ms on
    // Qtractor, where every change restarts the rig (so never one restart per press)
    property var pendingSt: null
    function retuneTo(st) {
        if (!pitch || pitch.phase === "applying") return
        pendingSt = Math.max(pitch.lowest, Math.min(pitch.highest, st))
        retuneTimer.restart()
    }
    function retune(step) { if (pitch) retuneTo((pendingSt !== null ? pendingSt : pitch.st) + step) }
    Timer {
        id: retuneTimer
        interval: win.pitch && win.pitch.instant ? 200 : 900
        onTriggered: {
            const st = win.pendingSt
            win.pendingSt = null
            if (st !== null && st !== win.pitch.st) rig.setTuning(st)
        }
    }
    function pitchWords(st) {  // a shift in the owner's words: "off", "down 1 semitone (E flat)", "up 2 semitones"
        if (!st) return "off"
        const n = Math.abs(st), unit = n === 1 ? " semitone" : " semitones"
        return (st < 0 ? "down " : "up ") + n + unit + (st === -1 ? " (E flat)" : st === -2 ? " (D standard)" : "")
    }
    function pitchLine() {
        if (!pitch) return ""
        if (pitch.phase === "error") return "⚠ pitch shift: " + pitch.detail
        if (pitch.phase === "applying" || pitch.phase === "saved") return pitch.detail
        return ""
    }

    color: c.background
    // The responsive tokens (Ui.qml, D93) follow the window: breakpoints, scale, type, spacing.
    Binding { target: Ui; property: "width"; value: win.width }
    Binding { target: Ui; property: "height"; value: win.height }
    // Palette values arrive as strings; typed colors expose .r/.g/.b for tints.
    readonly property color yellow: c.yellow
    readonly property color engineColor: engineHue()
    readonly property color dim: c.darker_background

    function hueFor(s) {
        if (!s) return c.accent
        if (s.kind === "scene")
            return ({ rhythm: c.red, solo: c.yellow, clean: c.bright_cyan, acoustic: c.green, crunch: c.orange })[s.key] || c.accent
        if (s.kind === "song") return c.accent
        return ({ tuner: c.yellow, harmony: c.bright_magenta, wah: c.magenta })[s.key] || c.green
    }
    function engineHue() {
        return ({ live: c.green, demo: c.cyan, starting: c.yellow, stopping: c.yellow, error: c.red })[engine] || c.muted
    }
    function engineText() {
        return ({ live: "RIG LIVE", demo: "VIEW ONLY · RIG OFF", starting: "STARTING", stopping: "STOPPING", error: "ERROR" })[engine] || engine.toUpperCase()
    }

    // Closing the window (SUPER+W, the launcher toggle, logout) turns the rig off cleanly.
    onClosing: function (close) {
        close.accepted = false
        rig.shutdown()
    }

    // Keys mirror the board: 1-9 and 0 are SW1-SW10, Up/Down step a bank (loading its SW1).
    Repeater {
        model: 10
        Item {
            Shortcut {
                sequence: String((index + 1) % 10)
                enabled: !win.typing
                onActivated: rig.pressSwitch(index + 1)
            }
        }
    }
    Shortcut { sequences: ["Up", "PgUp"]; enabled: !notesPanel.typing; onActivated: if (win.st.up) rig.loadBank(win.st.up.number) }
    Shortcut { sequences: ["Down", "PgDown"]; enabled: !notesPanel.typing; onActivated: if (win.st.down) rig.loadBank(win.st.down.number) }
    Shortcut { sequence: "["; enabled: !win.typing; onActivated: win.retune(-1) }
    Shortcut { sequence: "]"; enabled: !win.typing; onActivated: win.retune(1) }
    Shortcut {
        sequence: "G"; enabled: !win.typing
        onActivated: if (!win.guitarsOpen || !rig.guitars.calibration || rig.guitars.calibration.phase !== "listening") win.guitarsOpen = !win.guitarsOpen
    }
    Shortcut { sequence: "T"; enabled: !win.typing; onActivated: rig.toggleTuner() }
    Shortcut { sequences: ["/", "Ctrl+K", "Ctrl+F"]; enabled: !win.typing && !win.searchOpen; onActivated: win.openSearch() }
    Shortcut { sequence: "V"; enabled: !win.typing; onActivated: win.vibeOpen = !win.vibeOpen }
    Shortcut { sequence: "S"; enabled: !win.typing && !win.studioOpen; onActivated: win.shortsOpen = !win.shortsOpen }
    Shortcut { sequence: "Shift+S"; enabled: !win.typing; onActivated: { win.shortsOpen = false; win.studioOpen = !win.studioOpen } }
    Shortcut { sequence: "Escape"; enabled: win.shortsOpen && !win.studioOpen && !win.camerasOpen && !win.takesOpen && !win.notesOpen; onActivated: win.shortsOpen = false }
    Shortcut { sequence: "Escape"; enabled: win.takesOpen; onActivated: takesPanel.previewOpen ? takes.closeShort() : win.takesOpen = false }
    Shortcut { sequence: "Escape"; enabled: win.notesOpen && !notesPanel.typing; onActivated: win.notesOpen = false }
    Shortcut { sequence: "Escape"; enabled: win.fcbOpen; onActivated: win.fcbOpen = false }
    Shortcut { sequence: "F"; enabled: !win.typing && !win.studioOpen; onActivated: win.fcbOpen = !win.fcbOpen }
    Shortcut { sequence: "D"; enabled: !win.typing && !win.studioOpen; onActivated: win.dropsOpen = !win.dropsOpen }
    Shortcut { sequence: "Escape"; enabled: win.dropsOpen; onActivated: win.dropsOpen = false }
    Shortcut { sequence: "H"; enabled: !win.typing && !win.studioOpen; onActivated: win.historyOpen = !win.historyOpen }
    Shortcut { sequence: "Escape"; enabled: win.historyOpen; onActivated: win.historyOpen = false }
    Shortcut { sequences: ["?", "F1"]; enabled: !win.typing && !win.studioOpen; onActivated: win.getStartedOpen = !win.getStartedOpen }
    Shortcut { sequence: "Escape"; enabled: win.getStartedOpen; onActivated: win.getStartedOpen = false }
    Shortcut { sequence: "P"; enabled: !win.typing && !win.studioOpen; onActivated: { win.progressOpen = !win.progressOpen; if (win.progressOpen) win.shortsOpen = false } }
    Shortcut { sequence: "Escape"; enabled: win.progressOpen; onActivated: win.progressOpen = false }
    Shortcut { sequence: "I"; enabled: !win.typing && !win.studioOpen; onActivated: { win.pipelineOpen = !win.pipelineOpen; if (win.pipelineOpen) win.shortsOpen = false } }
    Shortcut { sequence: "Escape"; enabled: win.pipelineOpen; onActivated: win.pipelineOpen = false }
    Shortcut { sequences: ["Ctrl+Z"]; enabled: !win.typing; onActivated: undoHistory.undoLast() }
    Shortcut { sequences: ["Ctrl+Shift+Z", "Ctrl+Y"]; enabled: !win.typing; onActivated: undoHistory.redoLast() }
    Shortcut { sequence: "N"; enabled: !win.typing && !win.studioOpen; onActivated: { win.notesOpen = !win.notesOpen; if (win.notesOpen) win.shortsOpen = false } }
    Shortcut { sequence: "Escape"; enabled: win.camerasOpen && !win.typing; onActivated: win.camerasOpen = false }
    Shortcut { sequence: "Escape"; enabled: win.vibeOpen && !win.typing; onActivated: win.vibeOpen = false }
    Shortcut { sequence: "Escape"; enabled: win.guitarsOpen; onActivated: if (!rig.guitars.calibration || rig.guitars.calibration.phase !== "listening") win.guitarsOpen = false }

    // the pitch shift's way in (D99): beside the sound it changes, not in the header by the tuner
    component PitchChip: UiChip {
        clickable: true
        text: win.shifted ? "PITCH SHIFT · " + win.pitchWords(win.pitch.st).toUpperCase() : "PITCH SHIFT · OFF"
        tone: win.shifted ? "warn" : "neutral"
        filled: win.shifted
        outlined: !win.shifted
        bold: win.shifted
        Accessible.name: "Pitch shift"
        onClicked: win.pitchOpen = true
    }
    // the measured round trip, guitar in to headphones out, once the rig reports one (D99 keeps its slot)
    function latencyMs() {
        const h = health && health.state ? health.state : {}
        const l = h.latency || {}
        for (const v of [status.latencyMs, status.roundTripMs, h.latency_ms, l.ms, h.roundtrip_ms])
            if (typeof v === "number" && isFinite(v)) return v
        return null
    }

    // a bank in the setlist: its record, name and tagline; one click loads it
    component SetlistRow: Rectangle {
        id: srow
        property var bank: ({})
        property bool dense: false
        signal picked()
        implicitHeight: Math.max(Ui.touch, dense ? Ui.dp(48) : Ui.dp(64))
        radius: Ui.radiusM
        color: bank.current ? Ui.c.selection : rowHit.containsMouse ? Ui.c.lighter_background : "transparent"
        border.width: bank.current ? 2 * Ui.line : 0
        border.color: Ui.c.accent
        MouseArea {
            id: rowHit
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: { rig.loadBank(srow.bank.number); srow.picked() }
        }
        RowLayout {
            anchors { fill: parent; margins: Ui.gapS }
            spacing: Ui.gapM
            Image {  // the bank's record (its slot stays when there's none: the names line up)
                Layout.preferredWidth: Math.min(parent.height, Ui.dp(46)); Layout.preferredHeight: Layout.preferredWidth
                source: srow.bank.cover || ""
                fillMode: Image.PreserveAspectCrop
                asynchronous: true; smooth: true; mipmap: true
                sourceSize.width: 128
                opacity: !srow.bank.cover ? 0 : srow.bank.current ? 1 : 0.75
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 0
                UiText {
                    Layout.fillWidth: true
                    role: "bodyLarge"
                    font.bold: true
                    text: srow.bank.name || srow.bank.title || ""
                    color: srow.bank.current ? Ui.c.bright_foreground : Ui.c.foreground
                }
                UiText {
                    Layout.fillWidth: true
                    visible: srow.height >= Ui.dp(44)
                    role: "caption"
                    text: srow.bank.number + " · " + (srow.bank.tagline || srow.bank.subtitle || "")
                }
            }
        }
    }

    // ------------------------------------------------------------------ the board (D93)
    // One layout for every window, decided by Ui's breakpoints and the board's own room:
    //   tiny (xs, or short and under 1100 wide): the sound in big type, no pedalboard
    //   the setlist sits beside on a wide window (>= 1150), below the board on a tall narrow one
    //       (960x1080), and otherwise behind SETLIST (L) as a sheet
    //   the foot strip (FootStrip.qml, D99) along the bottom of every layout: the FCB's ten switches,
    //       UP / DOWN and EXP A / B when there's room beside them (the pedals still work without)
    //   with the pedal in bank 9 the hero card gives way to LEARN's practice stage (LearnStage.qml)
    // The pedalboard gets a slot of its own: the hero card's full width and pedalboardH tall
    // (Pedalboard fills it and takes its unit from the slot's height, D92).
    Item {
        id: board
        anchors.fill: parent
        anchors.margins: Ui.margin
        readonly property bool tiny: Ui.level === 0 || (Ui.short && width < 1100)
        readonly property real setlistW: Math.max(Ui.dp(230), Math.min(Ui.dp(340), width * 0.22))
        readonly property bool setlistBeside: Ui.wide && width >= 1150
        readonly property real mainW: setlistBeside ? width - setlistW - Ui.gapXl : width
        readonly property bool tall: !tiny && Ui.portrait && height >= 880
        readonly property bool setlistBelow: !setlistBeside && tall
        readonly property bool showRecord: !tiny && !Ui.short && height >= 680
        // (a fifth under 720 px of board: the foot strip below needs the room more, D99)
        readonly property real pedalboardH: Math.round(Math.max(Ui.dp(120), Math.min(Ui.dp(210), height * (Ui.short ? 0.24 : height < 720 ? 0.2 : 0.25))))
        // the foot strip (D99): two rows of switches read from 2 m, about a quarter of the board
        readonly property real footH: Math.round(Math.max(tiny ? 104 : Ui.dp(120), Math.min(Ui.dp(330), height * (tiny ? 0.34 : 0.26))))
        // the playing sound's size (D99): stage type, as big as the hero card can hold
        // (an eighth of the board's height, a tenth under 720 px, so a short window's foot strip keeps its words)
        readonly property int soundPx: tiny ? Ui.stage : Math.round(Math.min(Ui.hero * 0.75, Math.max(Ui.stage, height * (height >= 720 ? 0.127 : 0.105))))

        RowLayout {
            anchors.fill: parent
            spacing: Ui.gapXl

            ColumnLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: board.tiny ? Ui.gapS : Ui.gapM

                // ---------------------------------------------------- header: the bank, then the rig's buttons
                // One row when the buttons fit beside the bank's name (keeping it 260 px), else they
                // take a second row of their own, where they wrap.
                GridLayout {
                    id: header
                    Layout.fillWidth: true
                    readonly property bool inline: tools.natural <= width - badge.width - Ui.dp(260) - 2 * columnSpacing
                    columns: inline ? 3 : 2
                    columnSpacing: Ui.gapL
                    rowSpacing: Ui.gapS

                    Rectangle {  // bank badge
                        id: badge
                        readonly property real side: board.tiny ? Ui.dp(46) : Ui.short ? Ui.dp(58) : Ui.dp(72)
                        Layout.preferredWidth: side
                        Layout.preferredHeight: side
                        Layout.alignment: Qt.AlignVCenter
                        radius: Ui.radiusL
                        gradient: Gradient {
                            GradientStop { position: 0; color: win.c.lighter_background }
                            GradientStop { position: 1; color: win.c.dark_background }
                        }
                        border.width: 2 * Ui.line
                        border.color: win.st.synced ? win.c.accent : win.c.muted
                        ColumnLayout {
                            anchors.centerIn: parent
                            spacing: 0
                            UiText {
                                visible: !board.tiny
                                Layout.alignment: Qt.AlignHCenter
                                role: "label"; text: "BANK"
                                font.pixelSize: Ui.minFont
                            }
                            UiText {
                                Layout.alignment: Qt.AlignHCenter
                                text: win.st.synced ? win.st.bank : "?"
                                color: win.c.accent
                                font { pixelSize: Math.round(badge.side * (board.tiny ? 0.56 : 0.44)); bold: true }
                                lineHeight: 0.9
                            }
                        }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.alignment: Qt.AlignVCenter
                        spacing: 0
                        UiText {
                            Layout.fillWidth: true
                            role: "headline"
                            font.pixelSize: board.tiny ? Ui.title : Ui.short ? Math.round(Ui.headline * 0.85) : Ui.headline
                            text: win.st.name || win.st.title || ""
                        }
                        UiText {
                            Layout.fillWidth: true
                            role: board.tiny ? "caption" : "body"
                            text: win.st.tagline || win.st.subtitle || ""
                        }
                    }
                    Flow {
                        id: tools
                        readonly property real natural: {
                            let w = 0, n = 0
                            for (let i = 0; i < children.length; i++)
                                if (children[i].visible) { w += children[i].implicitWidth; n++ }
                            return w + Math.max(0, n - 1) * spacing
                        }
                        Layout.columnSpan: header.inline ? 1 : 2
                        Layout.fillWidth: !header.inline
                        Layout.preferredWidth: header.inline ? natural + 1 : -1
                        Layout.alignment: Qt.AlignVCenter | Qt.AlignRight
                        spacing: Ui.gapS

                        UiButton {  // LEARN: practise a Section of a song, song or Backing (S); bank 9 on the pedal brings it up too (D99)
                            icon: "▶"
                            text: board.tiny ? "" : "LEARN" + (rig.shorts.hear === "backing" ? " · BACKING" : "")
                            tone: "cyan"; primary: true
                            Accessible.name: "Learn"
                            onClicked: win.shortsOpen = true
                        }
                        UiButton {  // VIBE: new presets / albums / banks from a prompt (V)
                            id: vibeBtn
                            readonly property bool busy: !!rig.vibeState.jobs && rig.vibeState.jobs.some(j => j.state === "running")
                            readonly property bool ready: !!rig.vibeState.jobs && rig.vibeState.jobs.some(j => j.state === "done")
                            property int tick: 0  // while a vibe runs: one step a second (a smooth spin would redraw every frame for minutes)
                            icon: "✦"; iconRotation: tick * 45
                            text: board.tiny ? "" : busy ? "VIBING" : ready ? "READY" : "VIBE"
                            tone: "magenta"; primary: true
                            Accessible.name: "Vibe"
                            onClicked: win.vibeOpen = true
                            Timer { interval: 1000; repeat: true; running: vibeBtn.busy; onTriggered: vibeBtn.tick = (vibeBtn.tick + 1) % 8 }
                        }
                        UiButton {  // search every bank (/ or Ctrl+K)
                            icon: "⌕"; hint: "/"
                            Accessible.name: "Search"
                            onClicked: win.openSearch()
                        }
                        UiButton {  // the setlist, when it isn't on the board (L)
                            visible: !board.setlistBeside && !board.setlistBelow
                            icon: "☰"; text: board.tiny ? "" : "SETLIST"; hint: board.tiny ? "" : "L"
                            Accessible.name: "Setlist"
                            onClicked: win.setlistOpen = true
                        }
                        GuitarChip {
                            guitars: rig.guitars; c: win.c; u: Ui.scale; fontFamily: rig.font
                            showLabel: !board.tiny && !Ui.short
                            onClicked: win.guitarsOpen = true
                        }
                        Item {  // rig status (centred in a touch-high slot, like the buttons)
                            implicitWidth: statusPill.implicitWidth
                            implicitHeight: Ui.touch
                            UiChip {
                                id: statusPill
                                anchors.verticalCenter: parent.verticalCenter
                                width: parent.width
                                text: "● " + win.engineText()
                                hue: win.engineHue(); tone: "accent"; filled: true
                            }
                        }
                    }
                }

                // ---------------------------------------------------- now playing: the sound, its record, its signal path
                Rectangle {
                    id: heroCard
                    visible: !win.learnView
                    Layout.fillWidth: true
                    Layout.preferredHeight: hero.implicitHeight + 2 * hero.pad
                    Layout.minimumHeight: Layout.preferredHeight  // the foot strip gives way first on a tight window
                    radius: Ui.radiusL
                    readonly property color hh: win.hueFor(win.active)
                    gradient: Gradient {
                        orientation: Gradient.Horizontal
                        GradientStop { position: 0; color: Qt.rgba(heroCard.hh.r, heroCard.hh.g, heroCard.hh.b, win.active ? 0.14 : 0.04) }
                        GradientStop { position: 0.55; color: win.c.lighter_background }
                        GradientStop { position: 1; color: win.c.dark_background }
                    }
                    border.width: Ui.line
                    border.color: win.c.selection
                    Rectangle {  // accent bar in the sound's colour
                        anchors { left: parent.left; top: parent.top; bottom: parent.bottom; margins: Ui.gapM }
                        width: Math.max(3, Ui.dp(5)); radius: width / 2
                        color: parent.hh
                        opacity: win.active ? 1 : 0.3
                        Behavior on color { ColorAnimation { duration: 200 } }
                    }
                    ColumnLayout {
                        id: hero
                        readonly property real pad: board.tiny ? Ui.gapS : Ui.gapM
                        anchors { left: parent.left; right: parent.right; top: parent.top; margins: pad; leftMargin: Ui.gapXl + Ui.gapS }
                        spacing: board.tiny ? Ui.gapXs : Ui.gapS

                        RowLayout {  // NOW PLAYING, the preset's facts, and the last press
                            Layout.fillWidth: true
                            visible: !board.tiny && !Ui.short
                            spacing: Ui.gapM
                            UiFitRow {
                                Layout.fillWidth: true
                                implicitHeight: Ui.label * 1.8
                                UiText {
                                    role: "label"
                                    text: win.st.synced ? "NOW PLAYING" : "PRESS A SCENE OR SONG"
                                    font.letterSpacing: 2.5 * Ui.scale
                                }
                                PitchChip {}
                                Repeater {
                                    model: win.st.facts || []
                                    UiChip {
                                        required property var modelData
                                        text: modelData
                                        outlined: false
                                    }
                                }
                            }
                            UiText {
                                role: "caption"
                                text: "last · " + win.st.last
                                elide: Text.ElideLeft
                                horizontalAlignment: Text.AlignRight
                                Layout.fillWidth: true  // gives way first in a narrow window
                                Layout.maximumWidth: Math.min(implicitWidth, Ui.dp(420))
                            }
                        }
                        RowLayout {  // the record's cover and the sound
                            Layout.fillWidth: true
                            spacing: Ui.gapL
                            Rectangle {  // the record's cover (its slot stays when there's none: nothing jumps)
                                visible: !board.tiny
                                opacity: win.st.cover ? 1 : 0
                                Layout.preferredWidth: Ui.short ? Ui.dp(56) : Ui.dp(84); Layout.preferredHeight: Layout.preferredWidth
                                color: "#000"; radius: Ui.radiusS * 0.8
                                border.width: Ui.line; border.color: Qt.rgba(0, 0, 0, 0.6)
                                Image {
                                    anchors { fill: parent; margins: 1 }
                                    source: win.st.cover || ""
                                    fillMode: Image.PreserveAspectCrop
                                    asynchronous: true; smooth: true; mipmap: true
                                    sourceSize.width: 256
                                }
                            }
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 0
                                UiStageText {  // the playing sound, in stage type (D99): the biggest thing on the board
                                    Layout.fillWidth: true; Layout.preferredWidth: 1
                                    max: board.soundPx
                                    min: board.tiny ? Ui.title : Ui.headline
                                    text: win.st.tuning ? "TUNER" : win.active ? win.active.label : (win.st.synced ? "—" : "?")
                                    color: win.st.tuning ? win.c.yellow : win.active ? win.c.bright_foreground : win.c.muted
                                }
                                UiText {
                                    Layout.fillWidth: true
                                    visible: text.length > 0
                                    role: board.tiny ? "body" : "bodyLarge"
                                    text: win.st.reference || ""
                                }
                            }
                        }
                        Flow {  // tiny: no pedalboard (the foot strip below shows every switch); the pitch shift's way in
                            Layout.fillWidth: true
                            visible: board.tiny
                            spacing: Ui.gapS
                            PitchChip {}
                        }
                        Item {  // the pedalboard's slot: it fills this (see the size contract above)
                            id: pedalSlot
                            objectName: "pedalboardSlot"
                            visible: !board.tiny
                            Layout.fillWidth: true
                            Layout.preferredHeight: board.pedalboardH
                            Layout.topMargin: Ui.gapXs
                            Pedalboard {
                                anchors.fill: parent
                                chain: win.st.chain  // its unit comes from the slot's height (D92), palette and font from Ui (D96)
                                pulse: win.st.presses; lastSw: win.st.lastSw; tuning: win.st.tuning
                                onVibe: kind => win.openVibe(kind, "")
                                onSaid: t => { toast.text = t; toast.opacity = 1; toastTimer.restart() }  // a knob reset (D92)
                            }
                        }
                        // the record's own rig, which the pedalboard above stands in for: one line, as
                        // many of its pieces as fit (whole ones), so the card is one height in every bank
                        UiFitRow {
                            Layout.fillWidth: true
                            visible: board.showRecord && !!win.st.record
                            implicitHeight: Ui.caption * 2
                            spacing: Ui.gapXs
                            UiText { role: "label"; text: "THE RECORD"; font.pixelSize: Ui.caption; rightPadding: Ui.gapXs }
                            Repeater {
                                model: {
                                    const r = win.st.record
                                    if (!r) return []
                                    const out = r.guitar ? [{ name: r.guitar + " ›", sure: "guitar" }] : []
                                    return out.concat(r.chain || []).concat(r.right ? [{ name: "2nd guitar: " + r.right.chain.map(x => x.name).join(" › "), sure: "guitar" }] : [])
                                }
                                UiChip {
                                    // documented = solid; reported = outlined "?"; inferred = dim "~"
                                    required property var modelData
                                    readonly property string sure: modelData.sure || "inferred"
                                    size: "s"
                                    text: modelData.name + (modelData.detail ? " · " + modelData.detail : "")
                                          + (sure === "documented" || sure === "guitar" ? "" : sure === "reported" ? " ?" : " ~")
                                    outlined: sure !== "documented" && sure !== "guitar"
                                    bold: sure === "guitar"
                                    opacity: sure === "inferred" ? 0.7 : 1
                                }
                            }
                        }
                    }
                }

                // ---------------------------------------------------- LEARN: the board while the pedal is in bank 9 (D99)
                LearnStage {
                    visible: win.learnView
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.minimumHeight: Ui.dp(120)
                    onOpenPanel: win.shortsOpen = true
                }
                Item { visible: !win.learnView; Layout.fillHeight: true; Layout.fillWidth: true }  // the strip sits at the bottom, by the feet

                // ---------------------------------------------------- the board, as it sits under your feet (D99)
                // The FCB's 2x5 grid as it is right now (each switch's job and light, in the bank the pedal
                // is in), UP / DOWN and the expression pedals: the pedal's missing display, on every view.
                FootStrip {
                    Layout.fillWidth: true
                    Layout.fillHeight: true  // footH when there's room, down to two rows of a touch each when there isn't
                    Layout.preferredHeight: board.footH
                    Layout.maximumHeight: board.footH
                    Layout.minimumHeight: Math.max(2 * Ui.minTouch + Ui.caption * 2 + 4 * Ui.gapS, Math.min(Ui.dp(140), board.height * 0.22))
                    foot: win.st.foot; up: win.st.up; down: win.st.down; pedals: rig.pedals
                    pulse: win.st.presses; tuning: win.st.tuning
                    onStepTo: bank => rig.loadBank(bank)
                    onPressed: function (cell) {
                        if (cell.kind === "job") rig.shortsAction(cell.key, "")  // a practice switch, clicked: what the pedal's press does
                        else if (cell.kind === "empty") { if (cell.sw <= 5 && !win.learnView) win.openVibe("song", win.st.bank + "," + cell.sw) }  // ask VIBE for a song there
                        else rig.pressSwitch(cell.sw)
                    }
                }
                ColumnLayout {  // a tall narrow window: the setlist under the board, two banks a row
                    visible: board.setlistBelow
                    Layout.fillWidth: true
                    spacing: Ui.gapS
                    UiText { role: "label"; text: "SETLIST"; font.letterSpacing: 3 * Ui.scale }
                    UiGrid {
                        Layout.fillWidth: true
                        minCell: 280; maxColumns: 2
                        columnSpacing: Ui.gapM; rowSpacing: Ui.gapXs
                        Repeater {
                            model: win.st.banks
                            SetlistRow { required property var modelData; bank: modelData; dense: true; Layout.fillWidth: true }
                        }
                    }
                }

                // ---------------------------------------------------- until the pedal is set up (the one-time flash): offered, not forced
                Rectangle {
                    Layout.fillWidth: true
                    visible: !!fcbSetup && !fcbSetup.state.done
                    implicitHeight: setupRow.implicitHeight + 2 * Ui.gapXs
                    radius: Ui.radiusM
                    color: Qt.alpha(win.c.yellow, 0.12)
                    border.width: Ui.line; border.color: win.c.yellow
                    RowLayout {
                        id: setupRow
                        anchors { fill: parent; leftMargin: Ui.gapM; rightMargin: Ui.gapXs }
                        spacing: Ui.gapS
                        UiText { Layout.fillWidth: true
                                 text: "<b>New FCB1010?</b> Put GuitarMood's layout on it, once: a five-minute guide."
                                 textFormat: Text.StyledText; color: win.c.bright_foreground }
                        UiButton { size: "s"; text: "ALREADY DONE"; onClicked: fcbSetup.markDone() }
                        UiButton { size: "s"; text: "SET UP THE PEDAL"; tone: "warn"; primary: true; onClicked: win.fcbOpen = true }
                    }
                }

                // ---------------------------------------------------- footer: the FCB link, warnings, health, keys
                RowLayout {
                    Layout.fillWidth: true
                    spacing: Ui.gapM
                    UiChip {  // GET STARTED, until its steps are done (or the chip is hidden)
                        visible: !!getStarted && getStarted.chip
                        clickable: true
                        tone: "accent"; filled: true
                        text: board.tiny ? "? " + (getStarted ? getStarted.done + "/" + getStarted.total : "")
                                         : "GET STARTED " + (getStarted ? getStarted.done + "/" + getStarted.total : "")
                        onClicked: win.getStartedOpen = true
                    }
                    UiText {
                        // No router = the pedal does not reach the rig: the loudest thing in the footer.
                        role: "caption"
                        text: win.status.router === false ? "● FCB ROUTER DOWN: the pedal is not reaching the rig · " + (win.status.routerDetail || "")
                              : win.status.fcb === false ? "● FCB1010 not connected: " + win.status.fcbDetail
                              : win.status.fcb ? "● FCB1010 connected" + (win.status.router ? " · routed" : "") : "● waiting for the FCB1010"
                        color: win.status.router === false || win.status.fcb === false ? win.c.red
                               : win.status.fcb ? win.c.green : win.c.dark_foreground
                        font.bold: win.status.router === false
                        Layout.fillWidth: true
                        Layout.maximumWidth: implicitWidth
                        Layout.minimumWidth: Math.min(implicitWidth, Ui.dp(board.tiny ? 90 : 170))
                    }
                    UiText {
                        Layout.fillWidth: true
                        Layout.minimumWidth: Math.min(implicitWidth, Ui.dp(board.tiny ? 80 : 260))
                        Layout.preferredWidth: implicitWidth
                        role: "caption"
                        text: win.status.warning ? "⚠ " + win.status.warning
                              : win.status.routerWarning ? "⚠ " + win.status.routerWarning
                              : health.state.warning ? "⚠ " + health.state.warning
                              : healthStrip.hover ? healthStrip.hover
                              : win.pitchLine() || win.status.detail || ""
                        color: win.status.warning || win.status.routerWarning || health.state.warning || (win.pitch && win.pitch.phase === "error") ? win.c.orange
                               : win.pitch && win.pitch.phase === "applying" ? win.yellow : win.c.dark_foreground
                    }
                    Row {  // the health strip: audio dropouts and load, did the preset load, disk
                        id: healthStrip
                        readonly property var h: health.state
                        property string hover: ""  // a dot's detail while the mouse is on it
                        function tone(level) { return level === "bad" ? "bad" : level === "warn" ? "orange" : level === "ok" ? "good" : "dark_foreground" }
                        spacing: Ui.gapXs
                        visible: (h.rig && h.rig.level !== "off") || (h.disk && h.disk.level !== "ok")
                                 || (h.usb && h.usb.level !== "ok") || h.logged > 0
                        Repeater {
                            model: [
                                { k: "audio", t: healthStrip.h.audio && healthStrip.h.audio.load !== null && healthStrip.h.audio.load !== undefined
                                                 ? "AUDIO " + healthStrip.h.audio.load + "%" + (healthStrip.h.audio.xruns && !board.tiny ? " · " + healthStrip.h.audio.xruns + " drop" : "") : "AUDIO" },
                                { k: "usb", t: "USB" },
                                { k: "preset", t: "PRESET" },
                                { k: "disk", t: healthStrip.h.disk && healthStrip.h.disk.free_gb !== undefined ? "DISK " + Math.round(healthStrip.h.disk.free_gb) + " GB" : "DISK" }
                            ]
                            UiChip {
                                required property var modelData
                                readonly property var part: healthStrip.h[modelData.k] || {}
                                visible: modelData.k === "disk" || healthStrip.h.rig.level !== "off"
                                         || (modelData.k === "usb" && part.level !== "ok")
                                text: "● " + modelData.t
                                tone: healthStrip.tone(part.level)
                                outlined: false
                                bold: part.level === "bad"
                                size: "s"
                                clickable: true
                                onHoveredChanged: healthStrip.hover = hovered ? (part.detail || "") : ""
                                onClicked: win.dropsOpen = true
                            }
                        }
                        UiChip {  // the log: what happened today, one click (or D) away
                            visible: (healthStrip.h.logged || 0) > 0
                            text: "LOG " + healthStrip.h.logged
                            outlined: false; bold: false; size: "s"
                            clickable: true
                            onClicked: win.dropsOpen = true
                        }
                    }
                    UiChip {  // the round trip the rig measured (agent A's number, D99 keeps its slot): hidden until there is one
                        readonly property var ms: win.latencyMs()
                        visible: ms !== null
                        text: "LATENCY " + (ms === null ? "" : (ms < 10 ? ms.toFixed(1) : Math.round(ms)) + " ms")
                        tone: ms !== null && ms > 20 ? "orange" : "neutral"
                        outlined: false; bold: false; size: "s"
                        Accessible.name: "Round-trip latency"
                    }
                    UiKeyHints {  // whole hints, most useful first: they give way when the footer is crowded
                        Layout.fillWidth: true
                        Layout.preferredWidth: Ui.dp(900)
                        Layout.minimumWidth: 0
                        alignRight: true
                        hints: [{ k: "1–0", t: "switches" }, { k: "↑↓", t: "bank" }, { k: "/", t: "search" },
                                { k: "T", t: "tuner" }, { k: "S", t: "learn" }, { k: "G", t: "guitars" }, { k: "[ ]", t: "pitch shift" },
                                { k: "V", t: "vibe" }].concat(board.setlistBeside || board.setlistBelow ? [] : [{ k: "L", t: "setlist" }])
                               .concat([{ k: "D", t: "drops" }, { k: "H", t: "history" }, { k: "Ctrl+Z", t: "undo" },
                                        { k: "F", t: "pedal setup" }, { k: "?", t: "get started" }, { k: "close", t: "stops the rig" }])
                    }
                }
            }

            // ---------------------------------------------------- setlist: every bank, the current one lit (a wide window)
            ColumnLayout {
                visible: board.setlistBeside
                Layout.preferredWidth: board.setlistW
                Layout.maximumWidth: board.setlistW
                Layout.fillHeight: true
                spacing: Ui.gapS
                UiText { role: "label"; text: "SETLIST"; font.letterSpacing: 3 * Ui.scale }
                UiList {
                    id: setlist
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    // rows share the height there is (up to 82 px each), and scroll once they'd go under a touch
                    readonly property real rowH: Math.max(Ui.touch, Ui.dp(48),
                                                          Math.min(Ui.dp(82), (height - spacing * Math.max(0, count - 1)) / Math.max(1, count)))
                    readonly property int count: win.st.banks ? win.st.banks.length : 0
                    model: win.st.banks
                    delegate: SetlistRow {
                        required property var modelData
                        width: ListView.view.width
                        height: setlist.rowH
                        bank: modelData
                    }
                }
            }
        }
    }

    // ------------------------------------------------------------------ the setlist, as a sheet (L): when it isn't on the board
    property bool setlistOpen: false
    UiModal {
        id: setlistSheet
        objectName: "setlistSheet"
        anchors.fill: parent
        visible: win.setlistOpen
        title: "SETLIST"
        subtitle: "Every bank on the board: pick one to load its SW1"
        maxWidth: 900
        fitContent: true
        onClose: win.setlistOpen = false
        UiGrid {
            Layout.fillWidth: true
            minCell: 300; maxColumns: 2
            rowSpacing: Ui.gapXs
            Repeater {
                model: win.st.banks
                SetlistRow { required property var modelData; bank: modelData; Layout.fillWidth: true; onPicked: win.setlistOpen = false }
            }
        }
    }
    Shortcut { sequence: "L"; enabled: !win.typing && !win.studioOpen; onActivated: win.setlistOpen = !win.setlistOpen }

    // ------------------------------------------------------------------ PITCH SHIFT (D99): out of the header, in words
    UiModal {
        id: pitchSheet
        objectName: "pitchSheet"
        anchors.fill: parent
        visible: win.pitchOpen
        title: "PITCH SHIFT"
        subtitle: "The whole rig up or down, for a record tuned off standard"
        maxWidth: 760
        fitContent: true
        dismissOnScrim: true
        onClose: win.pitchOpen = false
        readonly property int shown: win.pendingSt !== null ? win.pendingSt : win.pitch ? win.pitch.st : 0
        readonly property bool busy: !!win.pitch && win.pitch.phase === "applying"
        function can(d) { return !busy && !!win.pitch && shown + d >= win.pitch.lowest && shown + d <= win.pitch.highest }
        footerText: win.pitchLine() || (win.pitch && win.pitch.instant ? "The rig retunes as you press, with no restart."
                                                                         : "The rig restarts once, when the presses settle.")
        footerTone: win.pitch && win.pitch.phase === "error" ? "warn" : ""
        actions: [ UiButton { text: "Done"; action: true; onClicked: win.pitchOpen = false } ]
        UiText {
            Layout.fillWidth: true
            role: "bodyLarge"
            wrapMode: Text.WordWrap
            text: "Your guitar stays in standard tuning and the rig plays it lower or higher. Down 1 semitone "
                  + "plays along with an E flat record. Keys: [ down, ] up."
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.gapL
            UiButton { text: "−"; size: "l"; Layout.preferredWidth: Ui.dp(96); enabled: pitchSheet.can(-1); Accessible.name: "Down a semitone"; onClicked: win.retune(-1) }
            UiStageText {
                Layout.fillWidth: true; Layout.preferredWidth: 1
                horizontalAlignment: Text.AlignHCenter
                max: Ui.stage; min: Ui.title
                text: pitchSheet.shown ? win.pitchWords(pitchSheet.shown) : "no shift"
                color: pitchSheet.shown ? Ui.c.yellow : Ui.c.bright_foreground
                opacity: pitchSheet.busy || win.pendingSt !== null ? 0.6 : 1
            }
            UiButton { text: "+"; size: "l"; Layout.preferredWidth: Ui.dp(96); enabled: pitchSheet.can(1); Accessible.name: "Up a semitone"; onClicked: win.retune(1) }
        }
        UiButton {
            Layout.alignment: Qt.AlignHCenter
            visible: pitchSheet.shown !== 0
            text: "BACK TO NO SHIFT"
            enabled: !pitchSheet.busy
            onClicked: win.retuneTo(0)
        }
    }
    Shortcut { sequence: "Escape"; enabled: win.pitchOpen; onActivated: win.pitchOpen = false }
    Shortcut { sequence: "Escape"; enabled: win.setlistOpen; onActivated: win.setlistOpen = false }


    // ------------------------------------------------------------------ vibe
    VibePanel {
        id: vibePanel
        anchors.fill: parent
        visible: win.vibeOpen
        onVisibleChanged: rig.setVibeOpen(visible)
        onClose: win.vibeOpen = false
    }

    ToneView { anchors.fill: parent; visible: tone.shown; onClose: tone.hide(); onAskClaude: { tone.hide(); win.openVibe("tune", "") } }  // TONE words (D102); agent F's TONE mode mounts it as a page
    // ------------------------------------------------------------------ shorts
    ShortsPanel {
        id: shortsPanel
        anchors.fill: parent
        visible: win.shortsOpen
        onClose: win.shortsOpen = false
        onOpenStudio: { win.shortsOpen = false; win.studioOpen = true }
        onOpenCameras: { win.shortsOpen = false; win.camerasOpen = true }
        onOpenTakes: { win.shortsOpen = false; win.takesOpen = true }
        onOpenNotes: { win.shortsOpen = false; win.notesOpen = true }
        onOpenProgress: { win.shortsOpen = false; win.progressOpen = true }
        onOpenFilm: { win.shortsOpen = false; filming.filmSection(rig.shorts && rig.shorts.current ? rig.shorts.current : "") }
        onOpenPipeline: { win.shortsOpen = false; win.pipelineOpen = true }
    }

    // ------------------------------------------------------------------ the Takes and their Shorts
    TakesPanel {
        id: takesPanel
        anchors.fill: parent
        visible: win.takesOpen
        onVisibleChanged: visible ? takes.open(rig.shorts && rig.shorts.current ? rig.shorts.current : "") : takes.close()
        onClose: win.takesOpen = false
    }
    Connections {  // takes.openShort (FILM IT's hand-off, TAKES' SHORT button): TAKES opens on the SHORT preview (D77)
        target: takes
        function onOpenRequested() { win.shortsOpen = false; win.camerasOpen = false; win.takesOpen = true }
    }

    // ------------------------------------------------------------------ the Section's notes, as tab
    NotesPanel {
        id: notesPanel
        anchors.fill: parent
        visible: win.notesOpen
        onVisibleChanged: visible ? notesView.open() : notesView.close()
        onClose: win.notesOpen = false
    }

    // ------------------------------------------------------------------ the one-time FCB1010 setup
    DropsPanel {
        anchors.fill: parent
        visible: win.dropsOpen
        onClose: win.dropsOpen = false
    }

    HistoryPanel {
        anchors.fill: parent
        visible: win.historyOpen
        onClose: win.historyOpen = false
    }

    ProgressPanel {
        anchors.fill: parent
        visible: win.progressOpen
        onClose: win.progressOpen = false
    }

    PipelinePanel {
        anchors.fill: parent
        visible: win.pipelineOpen
        onClose: win.pipelineOpen = false
        onGo: function (a) { win.pipelineGo(a) }
    }

    GetStartedPanel {
        anchors.fill: parent
        visible: win.getStartedOpen
        onClose: win.getStartedOpen = false
        onOpen: function (action) { win.openFromGuide(action) }
    }

    FcbSetupPanel {
        anchors.fill: parent
        visible: win.fcbOpen
        onVisibleChanged: visible ? fcbSetup.open() : fcbSetup.close()
        onClose: win.fcbOpen = false
    }

    // ------------------------------------------------------------------ FILM IT: pre-flight, 3 Takes, the best kept (D76)
    FilmItPanel {
        anchors.fill: parent
        visible: !!filming && !!filming.state.open
        onClose: filming.close()
    }
    Shortcut { sequence: "Escape"; enabled: !!filming && !!filming.state.open && !win.takesOpen; onActivated: filming.close() }
    Connections {  // the hand-off seam: the keeper goes to TAKES (render QC, preview and UPLOAD take over, D77)
        target: filming
        function onKeeperReady(takeDir, section) { filming.close(); takes.openShort(takeDir) }  // its SHORT preview: QC, then UPLOAD
    }

    // ------------------------------------------------------------------ the cameras (angles.json)
    CamerasPanel {
        anchors.fill: parent
        visible: win.camerasOpen
        onVisibleChanged: visible ? cameras.open() : cameras.close()
        onClose: win.camerasOpen = false
    }

    // ------------------------------------------------------------------ what Practice says, while its panel is closed
    Rectangle {
        id: toast
        property string text: ""
        readonly property bool bad: /dropped|didn't start|isn't reaching|failed|couldn't/i.test(text)
        readonly property bool best: /New best/.test(text)  // a personal best (progress.best_news, D72)
        anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: Ui.dp(40) }
        width: Math.min(parent.width - 2 * Ui.margin, toastText.implicitWidth + 2 * Ui.gapXl)
        height: toastText.height + 2 * Ui.gapM
        radius: Ui.radiusM
        visible: opacity > 0
        opacity: 0
        z: 50
        color: bad ? Qt.alpha(win.c.red, 0.92) : Qt.alpha(win.c.background, 0.95)
        border.width: 2 * Ui.line; border.color: bad ? win.c.bright_red : best ? win.c.green : win.c.cyan
        Behavior on opacity { NumberAnimation { duration: 180 } }
        Text { id: toastText; anchors.centerIn: parent; width: parent.width - 2 * Ui.gapXl; text: toast.text
               horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; maximumLineCount: 3; elide: Text.ElideRight
               color: toast.bad ? win.c.darker_background : win.c.bright_foreground
               font { family: Ui.font; pixelSize: Ui.bodyLarge; bold: true } }
        Timer { id: toastTimer; interval: toast.bad ? 7000 : 4000; onTriggered: toast.opacity = 0 }
        Connections {
            target: rig
            function onShortsChanged() {
                var t = rig.shorts && rig.shorts.text ? rig.shorts.text : ""
                // the LEARN panel and the practice stage (D99) show it themselves
                if (t && t !== toast.text && !win.shortsOpen && !win.learnView) { toast.text = t; toast.opacity = 1; toastTimer.restart() }
                else if (!t) toast.text = ""
            }
        }
        Connections {  // Ctrl+Z with the HISTORY panel closed: say what came back
            target: undoHistory
            function onSaid(t) {
                if (!win.historyOpen) { toast.text = t; toast.opacity = 1; toastTimer.restart() }
            }
        }
    }

    // ------------------------------------------------------------------ the song studio
    StudioView {
        id: studioView
        anchors.fill: parent
        visible: win.studioOpen
        onVisibleChanged: visible ? studio.open() : studio.close()
        onClose: win.studioOpen = false
        onPractice: function (id) { rig.shortsAction("select", id); win.studioOpen = false; win.shortsOpen = true }
    }

    // ------------------------------------------------------------------ search
    SearchPanel {
        id: searchPanel
        anchors.fill: parent
        visible: win.searchOpen
        onClose: win.searchOpen = false
    }

    // ------------------------------------------------------------------ the tuner (SW10)
    TunerView {
        anchors.fill: parent
        visible: !!rig.tunerState.on
        t: rig.tunerState
        opacity: visible ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 160 } }
    }

    // ------------------------------------------------------------------ guitars + calibration
    GuitarPanel {
        id: guitarPanel
        anchors.fill: parent
        visible: win.guitarsOpen
        guitars: rig.guitars
        onClose: win.guitarsOpen = false
    }

    HelpLayer { anchors.fill: parent; onOpenPanel: name => win[name + "Open"] = true }  // the doctor's banner and sheet, over everything (HelpLayer.qml)

    // ------------------------------------------------------------------ start / stop / error
    Rectangle {
        anchors.fill: parent
        visible: win.engine === "starting" || win.engine === "stopping" || win.engine === "error"
        color: Qt.rgba(win.dim.r, win.dim.g, win.dim.b, 0.88)
        MouseArea { anchors.fill: parent }  // the board under it waits
        ColumnLayout {
            anchors.centerIn: parent
            width: Math.min(parent.width - 2 * Ui.margin, Ui.dp(900))
            spacing: Ui.gapL
            Rectangle {  // a slow spinner, only while starting or stopping
                Layout.alignment: Qt.AlignHCenter
                visible: win.engine !== "error"
                implicitWidth: Ui.dp(54); implicitHeight: implicitWidth; radius: width / 2
                color: "transparent"
                border.width: Math.max(2, Ui.dp(5))
                border.color: win.c.selection
                Rectangle {
                    width: parent.border.width * 1.6; height: width; radius: width / 2
                    color: win.engineHue()
                    x: parent.width / 2 - width / 2 + (parent.width / 2 - parent.border.width / 2) * Math.cos(spin.angle)
                    y: parent.height / 2 - height / 2 + (parent.height / 2 - parent.border.width / 2) * Math.sin(spin.angle)
                }
                QtObject { id: spin; property real angle: 0 }
                NumberAnimation {
                    target: spin; property: "angle"; from: 0; to: 2 * Math.PI; duration: 1100
                    loops: Animation.Infinite
                    running: win.engine === "starting" || win.engine === "stopping"
                }
            }
            UiText {
                Layout.fillWidth: true
                horizontalAlignment: Text.AlignHCenter
                role: "headline"
                text: win.engineText()
                color: win.engineHue()
                font.letterSpacing: 3 * Ui.scale
            }
            UiText {
                Layout.fillWidth: true
                horizontalAlignment: Text.AlignHCenter
                role: "bodyLarge"
                wrapMode: Text.WordWrap
                maximumLineCount: Ui.short ? 4 : 10
                text: (win.status.detail || "") + (win.engine === "error" ? "\n\nClose the window to quit." : "")
            }
        }
    }
    SessionRecap { anchors.fill: parent }  // DONE FOR TODAY and the recap, over everything (session_bridge.py, D104)
}
