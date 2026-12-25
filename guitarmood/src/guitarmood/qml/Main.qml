import QtQuick
import QtQuick.Layouts
import QtQuick.Window

// GuitarMood's window (experiments D105): one bar, four modes, one strip.
//
//   ┌ ModeBar: ● status (→ the doctor) │ PLAY · LEARN · FILM · TONE │ ⌕ Find · guitar · ⚙ SETUP ┐
//   │ the banner slot: the one thing wrong right now (the pedal not reaching the rig, a warning)   │
//   │ the mode's page:                                                                            │
//   │   PLAY   the board (the sound, its pedalboard and record, the setlist)                       │
//   │   LEARN  LearnHome at the laptop; the stage (and the tab beside it on a big window) while    │
//   │          the pedal is in the LEARN bank or a loop plays: HighwayView while a loop plays when  │
//   │          it's there, else LearnStage; pages: options, studio, notes, progress, pipeline       │
//   │   FILM   FILM IT's pre-flight and Takes; pages: takes (and the Short), cameras              │
//   │   TONE   ToneView when it's there, else the pedalboard over VIBE                             │
//   │   pages over any mode: setup (SetupView's checklist), drops, fcb, cameras                   │
//   └ FootStrip: the FCB as it is under the feet (one height; hidden on a short window's hand pages)┘
// Sheets (search, history, guitars, pitch shift, the setlist, today's plan, the phone) open over the
// page, and Esc closes the top one; with none open it goes back one page. The doctor (D103) is its own
// sheet over everything (HelpLayer.qml: the stage banner and DOCTOR), opened by the status light or D.
// The pedal's bank picks the mode (rig.state.mode: the router's LEARN and FILM banks, any preset bank
// PLAY); a click on a mode changes the screen only, never the sound.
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

    // ------------------------------------------------------------------ the modes and their pages (D105)
    property string mode: "play"          // play | learn | film | tone: the page on screen
    property var trail: []                // pages over the mode's root, the one on screen last
    readonly property string page: trail.length ? trail[trail.length - 1] : ""
    // LEARN's root: the practice stage while the pedal is in the LEARN bank or a loop plays, its home otherwise.
    // Back from the stage picks the home; a click on ▶ PRACTICE picks the stage; the pedal arriving resets it.
    property string learnPick: "auto"     // auto | home | stage
    readonly property bool practicing: !!rig.shorts && (!!rig.shorts.playing || (!!rig.shorts.plan && rig.shorts.plan.state === "running"))
    readonly property bool learnStage: mode === "learn" && page === ""
                                       && (learnPick === "stage" || (learnPick === "auto" && (st.mode === "learn" || practicing)))
    readonly property bool learnView: learnStage  // (D99's name: the practice stage is on screen, so no toasts)
    // the note highway (D106) takes LEARN's stage while a loop plays, or while pinned (the audit's fixtures)
    readonly property bool highwayPinned: typeof highway !== "undefined" && !!highway && highway.pinned
    readonly property bool highwayOn: !!views.highway && (practicing || highwayPinned)
    // ... and the whole width of it: its gems are read from 2 m (D106 follow-up), so NOTES is a page then
    readonly property bool highwayWide: learnStage && highwayOn
    // a mini-game's round (D111): the target is read from 2 m, so the foot strip steps down to its one row, as for the highway
    readonly property bool gamesRound: page === "games" && typeof games !== "undefined" && !!games
                                       && (games.state.phase === "round" || games.state.phase === "count")
    // the tab beside the stage, on a window big enough for both (the audit: tab and score on screen together)
    property bool notesBeside: true
    readonly property bool notesRoom: Ui.level >= 3 && pageSlot.width >= Ui.dp(1500) && !highwayWide
    readonly property bool notesPane: learnStage && notesBeside && notesRoom
    // the pages and the mode each belongs to ("" = over whatever mode is on screen)
    readonly property var homeOf: ({ options: "learn", studio: "learn", notes: "learn", progress: "learn", pipeline: "learn",
                                     games: "learn", takes: "film", vibe: "tone", cameras: "", setup: "", drops: "", fcb: "" })
    // the doctor (D103): G's sheet over everything (HelpLayer.qml), opened by the status light, D, the banner
    readonly property var doc: typeof doctor !== "undefined" ? doctor : null
    readonly property bool doctorUp: !!doc && doc.open
    function showDoctor(on) { if (doc) doc.setOpen(on) }
    // sheets: over the page, never a page of their own
    property bool guitarsOpen: false
    property bool searchOpen: false
    property bool pitchOpen: false  // PITCH SHIFT: the whole rig up or down, for a record tuned off standard (D99)
    property bool historyOpen: false  // every change, undoable (history.py, D69)
    property bool setlistOpen: false
    property bool planOpen: false     // TODAY'S PLAN's whole card (PlanCard)
    property bool phoneOpen: false    // the phone remote's card (RemoteCard)
    // DONE FOR TODAY and the recap (D104, SessionRecap.qml): over everything while session.state.phase isn't idle
    readonly property bool recapUp: sessionRecap.visible
    readonly property bool anySheet: guitarsOpen || searchOpen || pitchOpen || historyOpen || setlistOpen || planOpen || phoneOpen
    // the old panels' names still open their place (app.py's GUITARMOOD_PANEL, a GET STARTED step, a key)
    property string route: ""
    onRouteChanged: if (route !== "") { const r = route; route = ""; win.open(r) }

    function go(m, p) {  // a mode, and a page in it ("" = its root)
        if (m === "learn" && !p) learnPick = "auto"
        mode = m
        trail = p ? [p] : []
    }
    function push(p) {  // a page over the one on screen (a mode's own page brings its mode along)
        const home = homeOf[p]
        if (home && home !== mode) { go(home, p); return }
        const t = trail.filter(x => x !== p)
        t.push(p)
        trail = t
    }
    function toggle(p) { if (page === p) back(); else push(p) }
    function pickMode(m) {  // a mode tab clicked: its root, the screen only
        if (m === "learn") learnPick = mode === "learn" && trail.length === 0 && learnStage ? "home" : "auto"
        go(m, "")
    }
    function back() {  // Esc and every Back: the top sheet, else one page, else LEARN's stage to its home
        if (doctorUp) { showDoctor(false); return }
        if (guitarsOpen) { if (!rig.guitars.calibration || rig.guitars.calibration.phase !== "listening") guitarsOpen = false; return }
        if (searchOpen) { searchOpen = false; return }
        if (pitchOpen) { pitchOpen = false; return }
        if (setlistOpen) { setlistOpen = false; return }
        if (historyOpen) { historyOpen = false; return }
        if (planOpen) { planOpen = false; return }
        if (phoneOpen) { phoneOpen = false; return }
        if (recapUp) { if (sessionRecap.phase === "arming") session.cancel(); return }  // its own buttons say the rest
        if (page === "options" && shortsPanel.planOpen) { shortsPanel.planOpen = false; return }
        if (page === "options" && shortsPanel.phoneOpen) { shortsPanel.phoneOpen = false; return }
        if (page === "takes" && takesPanel.previewOpen) { takes.closeShort(); return }
        if (page === "games" && gamesLoader.item && gamesLoader.item.back()) return  // a round stops, a card goes to the picker (D111)
        if (trail.length) { trail = trail.slice(0, -1); return }
        if (learnStage) { learnPick = "home"; return }
    }
    function open(name) {  // any place by name: a mode, a page, a sheet
        if (win.modeKeys.indexOf(name) >= 0) go(name, "")
        else if (name === "learn-home") { go("learn", ""); learnPick = "home" }
        else if (name === "learn-stage") { go("learn", ""); learnPick = "stage" }
        else if (name === "shorts") go("learn", "options")
        else if (name === "vibe") openVibe("song", "")
        else if (name === "film") { go("film", ""); if (filming && !filming.state.open) filming.filmSection("") }
        else if (name === "drops") push("drops")  // the full log
        else if (name === "doctor") showDoctor(true)
        else if (name === "getstarted") push("setup")  // GET STARTED is SETUP's checklist (D103)
        else if (name === "guitars") guitarsOpen = true
        else if (name === "history") historyOpen = true
        else if (name === "pitch") pitchOpen = true
        else if (name === "setlist") setlistOpen = true
        else if (name === "search") openSearch()
        else if (name === "plan") { go("learn", ""); learnPick = "home"; planOpen = true }
        else if (name === "phone") { go("learn", ""); learnPick = "home"; phoneOpen = true }
        else if (name === "done" || name === "recap") sessionRecap.done()  // DONE FOR TODAY (it asks first)
        else if (homeOf[name] !== undefined) push(name)
    }
    // VIBE (Claude, a new sound): TONE's root without ToneView, a page over ToneView with it
    function openVibe(kind, where) { go("tone", views.tone ? "vibe" : ""); vibePanel.openAs(kind, where) }

    // The pedal drives the mode: a press that crosses into another mode's bank brings that mode up,
    // with its root page (D99's rule, now for all three pedal modes).
    Connections {
        target: rig
        function onStateChanged() {
            if (rig.state.mode !== win.pedalMode) {
                const was = win.pedalMode
                win.pedalMode = rig.state.mode
                // GIG (D110) shares LEARN's bank: GIG on or off screen isn't the feet moving, and a song playing
                // keeps its screen whatever bank the feet step to (a preset bank changes the sound, not the page)
                if ((was === "gig" && rig.state.mode === "learn") || (was === "learn" && rig.state.mode === "gig")) return
                if (win.gigBusy && win.mode === "gig") return
                if (!(rig.state.mode === "learn" && win.page === "games")) win.go(rig.state.mode, "")  // the games play on LEARN's bank (D111)
            }
        }
    }
    // GIG (D110): the fifth mode when GigView.qml is there; it has the pedal's LEARN bank while it's on screen
    readonly property var modeKeys: views.gig ? ["play", "learn", "film", "tone", "gig"] : ["play", "learn", "film", "tone"]
    readonly property bool gigBusy: typeof gig !== "undefined" && !!gig && !!gig.state.busy
    Connections {
        target: typeof gig !== "undefined" ? gig : null; ignoreUnknownSignals: true
        function onPractiseIn(id) { win.go("learn", ""); win.learnPick = "stage" }  // the end screen's hardest stretch
    }
    property string pedalMode: "play"
    Component.onCompleted: { pedalMode = st.mode || "play"; mode = pedalMode }
    onPracticingChanged: if (practicing && learnPick === "home") learnPick = "auto"  // a loop started: onto the stage
    // FILM is FILM IT: entering it opens the pre-flight on the current Section; leaving it closes the
    // pre-flight (a session that's filming goes on, filming.py)
    readonly property bool filmingNow: !!filming && !!filming.state.session
                                       && ["starting", "recording", "scoring", "between", "deciding"].indexOf(filming.state.session.state) >= 0
    function filmFollow() {
        const root = mode === "film" && page === ""
        if (root && filming && !filming.state.open) filming.filmSection("")
        else if (!root && filming && filming.state.open && !filmingNow) filming.close()
    }
    onModeChanged: { filmFollow(); if (typeof gig !== "undefined" && gig) gig.setShown(mode === "gig") }  // GIG has the pedal while on screen (D110)
    onPageChanged: filmFollow()
    Connections {  // the pipeline, the phone or the pedal opened FILM IT: FILM comes up
        target: filming
        function onStateChanged() { if (filming.state.open && !(win.mode === "film" && win.page === "")) win.go("film", "") }
    }

    function pipelineGo(a) {  // a PIPELINE card's one next action (pipeline.next_action's kinds)
        if (!a || !a.enabled) return
        if (a.kind === "studio") { go("learn", "studio"); if (a.song) studio.selectSong(a.song) }
        else if (a.kind === "backing") { studio.queueBacking(a.song); pipeline.refresh() }
        else if (a.kind === "plan") {
            go("learn", ""); learnPick = "home"; planOpen = true
            if (a.state === "ready") rig.shortsAction("plan", "start")
            else if (a.state === "paused") rig.shortsAction("plan", "resume")
        }
        else if (a.kind === "practise") { rig.shortsAction("select", a.section); go("learn", ""); learnPick = "stage" }
        else if (a.kind === "film") pipeline.filmIt(a.song)  // FILM IT's pre-flight (D76): FILM comes up with it
        else if (a.kind === "render") { takes.renderShort(a.take); pipeline.refresh() }
        else if (a.kind === "preview") pipeline.openShort(a.take)  // the Short's check and UPLOAD (D77), in FILM
        else if (a.kind === "url" && a.url) Qt.openUrlExternally(a.url)
    }
    Connections {  // only if FILM IT or the Short's preview isn't there (app.py sets pipeline.film / .preview)
        target: pipeline
        function onFilmFallback(song, section) {
            if (section) rig.shortsAction("select", section)
            win.go("learn", "options")
            toast.text = "FILM IT: SW4 records a Take at full speed, SW4 again keeps it"; toast.opacity = 1; toastTimer.restart()
        }
        function onPreviewFallback(take, folder) { win.go("film", "takes"); takes.show(folder) }
    }
    function openFromGuide(action) {  // a GET STARTED step's button: its place instead of the guide
        if (action === "fcb") push("fcb")
        else if (action === "guitars") guitarsOpen = true
        else if (action === "studio") go("learn", "studio")
        else if (action === "shorts") go("learn", "options")
        else if (action === "phone") open("phone")
        else if (action === "takes") go("film", "takes")
        else if (action === "cameras") push("cameras")
        else if (action === "history") historyOpen = true
        else if (action === "vibe") go("tone", "")
        else if (action === "pipeline") go("learn", "pipeline")
        else if (action === "pitch") pitchOpen = true
        else if (action === "doctor") showDoctor(true)
    }
    readonly property bool typing: guitarPanel.typing || searchPanel.typing || vibePanel.typing || studioView.typing || takesPanel.typing || notesPanel.typing
                                   || (!!toneLoader.item && !!toneLoader.item.typing)
                                   || (win.page === "cameras" && !!win.activeFocusItem && win.activeFocusItem.cursorPosition !== undefined)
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
        return (st < 0 ? "down " : "up ") + n + unit + (st === -1 ? " (E flat)" : st === -2 ? " (D standard)" : st === -4 ? " (C standard)" : "")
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
    // the status light (D105): the rig, the pedal's link and the health dots in one colour; the doctor has the words
    readonly property string statusLevel: {
        const h = health && health.state ? health.state : {}
        const levels = ["audio", "usb", "preset", "disk"].map(k => (h[k] || {}).level)
        if (engine === "error" || status.router === false || status.fcb === false || levels.indexOf("bad") >= 0) return "bad"
        if (engine === "starting" || engine === "stopping") return "busy"
        if (status.warning || status.routerWarning || h.warning || levels.indexOf("warn") >= 0) return "warn"
        return engine === "live" ? "good" : "off"
    }
    readonly property string statusWord: {
        const ms = latencyMs()
        const base = ({ live: "LIVE", demo: "VIEW ONLY", starting: "STARTING", stopping: "STOPPING", error: "ERROR" })[engine] || engine.toUpperCase()
        const why = status.router === false ? " · PEDAL DOWN" : status.fcb === false ? " · NO PEDAL" : ""
        return base + why + (ms !== null && engine === "live" ? " · " + (ms < 10 ? ms.toFixed(1) : Math.round(ms)) + " ms" : "")
    }

    // Closing the window (SUPER+W, the launcher toggle, logout) turns the rig off cleanly.
    onClosing: function (close) {
        close.accepted = false
        rig.shutdown()
    }

    // ------------------------------------------------------------------ keys
    // 1-9 and 0 are SW1-SW10, Up/Down step a bank (a look: nothing plays until a switch, D100).
    // Ctrl+1-4 are the modes, Ctrl+Tab the next one, Ctrl+, SETUP; the old letters open their places.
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
    Repeater {
        model: win.modeKeys
        Item {
            required property string modelData
            required property int index
            Shortcut { sequence: "Ctrl+" + (index + 1); onActivated: win.pickMode(modelData) }
        }
    }
    Shortcut { sequence: "Ctrl+Tab"; onActivated: win.pickMode(win.modeKeys[(win.modeKeys.indexOf(win.mode) + 1) % win.modeKeys.length]) }
    Shortcut { sequence: "Ctrl+Shift+Tab"; onActivated: win.pickMode(win.modeKeys[(win.modeKeys.indexOf(win.mode) + win.modeKeys.length - 1) % win.modeKeys.length]) }
    Shortcut { sequence: "Ctrl+,"; enabled: !win.typing; onActivated: win.toggle("setup") }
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
    Shortcut { sequence: "V"; enabled: !win.typing; onActivated: win.mode === "tone" && win.page === "" ? win.go("play", "") : win.go("tone", "") }
    Shortcut { sequence: "S"; enabled: !win.typing && win.page !== "studio"; onActivated: win.toggle("options") }
    Shortcut { sequence: "Shift+S"; enabled: !win.typing; onActivated: win.toggle("studio") }
    Shortcut { sequence: "F"; enabled: !win.typing && win.page !== "studio"; onActivated: win.toggle("fcb") }
    Shortcut { sequence: "D"; enabled: !win.typing && win.page !== "studio"; onActivated: win.showDoctor(!win.doctorUp) }
    Shortcut { sequence: "H"; enabled: !win.typing && win.page !== "studio"; onActivated: win.historyOpen = !win.historyOpen }
    Shortcut { sequences: ["?", "F1"]; enabled: !win.typing && win.page !== "studio"; onActivated: win.toggle("setup") }
    Shortcut { sequence: "P"; enabled: !win.typing && win.page !== "studio"; onActivated: win.toggle("progress") }
    Shortcut { sequence: "I"; enabled: !win.typing && win.page !== "studio"; onActivated: win.toggle("pipeline") }
    Shortcut { sequence: "N"; enabled: !win.typing && win.page !== "studio"; onActivated: win.notesPane ? (win.notesBeside = false) : win.learnStage && win.notesRoom && !win.notesBeside ? (win.notesBeside = true) : win.toggle("notes") }
    Shortcut { sequence: "L"; enabled: !win.typing && win.page !== "studio"; onActivated: win.setlistOpen = !win.setlistOpen }
    Shortcut { sequences: ["Ctrl+Z"]; enabled: !win.typing; onActivated: undoHistory.undoLast() }
    Shortcut { sequences: ["Ctrl+Shift+Z", "Ctrl+Y"]; enabled: !win.typing; onActivated: undoHistory.redoLast() }
    // one Escape for everything: the top sheet, else back a page (STUDIO keeps its own, for its draft)
    // (not while the doctor's sheet is up: HelpLayer's own Esc closes it, and two enabled Escapes would cancel out)
    Shortcut { sequence: "Escape"; enabled: !win.typing && !win.doctorUp && !win.recapUp && !(win.page === "studio" && !win.anySheet); onActivated: win.back() }
    // every key, for SETUP's list (most useful first)
    readonly property var keyList: [{ k: "1–0", t: "switches" }, { k: "↑↓", t: "look at a bank" }, { k: views.gig ? "Ctrl+1–5" : "Ctrl+1–4", t: views.gig ? "PLAY · LEARN · FILM · TONE · GIG" : "PLAY · LEARN · FILM · TONE" },
                                    { k: "Esc", t: "back" }, { k: "/", t: "find" }, { k: "T", t: "tuner" }, { k: "S", t: "practice options" },
                                    { k: "N", t: "tab" }, { k: "G", t: "guitars" }, { k: "[ ]", t: "pitch shift" }, { k: "V", t: "tone" },
                                    { k: "L", t: "setlist" }, { k: "P", t: "progress" }, { k: "I", t: "songs" }, { k: "⇧S", t: "studio" },
                                    { k: "D", t: "doctor" }, { k: "H", t: "history" }, { k: "Ctrl+Z", t: "undo" }, { k: "F", t: "pedal setup" },
                                    { k: "?", t: "get started" }, { k: "Ctrl+,", t: "setup" }, { k: "close", t: "stops the rig" }]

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

    // ------------------------------------------------------------------ the shell: the bar, the page, the strip
    Item {
        id: shell
        anchors.fill: parent
        anchors.margins: Ui.margin
        readonly property bool tiny: Ui.level === 0 || (Ui.short && width < 1100)
        // the foot strip (D99): two rows of switches read from 2 m, about a quarter of the window, one height
        // everywhere it shows; on a short window only in the pedal's modes, where the page needs the room more
        // (FILM's pre-flight is a whole panel: a short window gives it the room, and its footer names SW4)
        readonly property bool footFull: win.page === "" && (win.mode === "play" || win.learnStage || (win.mode === "film" && !Ui.short) || win.mode === "gig")
        readonly property real footH: Math.round(Math.max(tiny ? 104 : Ui.dp(120), Math.min(Ui.dp(330), height * (tiny ? 0.34 : 0.26))))
        readonly property real footMin: Math.max(2 * Ui.minTouch + Ui.caption * 2 + 4 * Ui.gapS, Math.min(Ui.dp(140), height * 0.22))
        readonly property bool footShown: footFull || (!Ui.short && Ui.level >= 2)
        // while the note highway is up, the strip is one row (SW1-5, EXP B; FootStrip.compact) at about half
        // the height: the lanes' gems are what's read from 2 m then (D106 follow-up)
        readonly property bool footCompact: win.highwayWide || win.gamesRound || (win.mode === "gig" && win.page === "")  // GIG: SW1-5 are its jobs (D110)
        readonly property real footCompactH: Math.round(Math.max(Ui.minTouch + Ui.caption * 3 + 3 * Ui.gapS, footH * 0.5))

        ColumnLayout {
            anchors.fill: parent
            spacing: shell.tiny ? Ui.gapXs : Ui.gapS

            ModeBar {
                id: modeBar
                Layout.fillWidth: true
                Layout.preferredHeight: implicitHeight
                mode: win.mode
                pedalMode: win.st.mode || "play"
                banks: ({ play: win.st.bank, learn: (win.st.modeBanks || {}).learn, film: (win.st.modeBanks || {}).film, gig: (win.st.modeBanks || {}).gig })
                gigTab: views.gig
                statusLevel: win.statusLevel
                statusText: win.statusWord
                busy: ({ learn: win.practicing, film: win.filmingNow, gig: win.gigBusy,
                         tone: !!rig.vibeState.jobs && rig.vibeState.jobs.some(j => j.state === "running" || j.state === "done") })
                setupBadge: !!getStarted && getStarted.chip ? getStarted.done + "/" + getStarted.total : ""
                setupOn: win.page === "setup" || win.page === "fcb"
                doctorOn: win.doctorUp
                guitars: rig.guitars
                onPicked: m => win.pickMode(m)
                onStatus: win.showDoctor(!win.doctorUp)
                onFind: win.openSearch()
                onSetup: win.toggle("setup")
                onGuitar: win.guitarsOpen = true
                pitchSt: win.pitch ? win.pitch.st : 0
                onPitch: win.pitchOpen = true
            }

            // ---- the banner slot: the one thing wrong right now, in words, with where to look
            Rectangle {
                id: banner
                readonly property string text: win.status.router === false ? "THE PEDAL ISN'T REACHING THE RIG · " + (win.status.routerDetail || "check the FCB's USB cable") + " · the status light has more"
                    : win.status.warning ? "⚠ " + win.status.warning
                    : win.status.routerWarning ? "⚠ " + win.status.routerWarning
                    : win.pitchLine()  // (health's warnings are the doctor's: the status light's headline, D103)
                readonly property bool bad: win.status.router === false || (!!win.pitch && win.pitch.phase === "error")
                visible: text !== ""
                Layout.fillWidth: true
                implicitHeight: Math.max(Ui.minTouch, bannerText.implicitHeight + 2 * Ui.gapXs)  // a click target too
                radius: Ui.radiusS
                color: Qt.alpha(bad ? win.c.red : win.c.orange, 0.14)
                border.width: Ui.line; border.color: bad ? win.c.red : win.c.orange
                UiText {
                    id: bannerText
                    anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: Ui.gapM; rightMargin: Ui.gapM }
                    role: shell.tiny ? "body" : "bodyLarge"
                    font.bold: banner.bad
                    text: banner.text
                    color: banner.bad ? win.c.red : win.c.orange
                }
                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: win.showDoctor(true) }
            }

            Item {  // ---- the page slot: the mode's page, or a page over it
                id: pageSlot
                objectName: "pageSlot"
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.minimumHeight: Ui.dp(120)

                // ------------------------------------------------ PLAY: the board (D93), under the mode bar
                // One layout for every window, decided by Ui's breakpoints and the board's own room:
                //   tiny (xs, or short and under 1100 wide): the sound in big type, no pedalboard
                //   the setlist sits beside on a wide window (>= 1150), below the board on a tall narrow one
                //       (960x1080), and otherwise behind SETLIST (L) as a sheet
                // The pedalboard gets a slot of its own: the hero card's full width and pedalboardH tall
                // (Pedalboard fills it and takes its unit from the slot's height, D92).
                Item {
                    id: board
                    objectName: "playPage"
                    anchors.fill: parent
                    visible: win.mode === "play" && win.page === ""
                    readonly property bool tiny: shell.tiny
                    // the window's height as the board's rules know it: less the banner line while it shows (D105)
                    readonly property real sh: shell.height - (banner.visible ? banner.height + Ui.gapS : 0)
                    readonly property real setlistW: Math.max(Ui.dp(230), Math.min(Ui.dp(340), width * 0.22))
                    readonly property bool setlistBeside: Ui.wide && width >= 1150
                    readonly property bool tall: !tiny && Ui.portrait && board.sh >= 880
                    readonly property bool setlistBelow: !setlistBeside && tall
                    readonly property bool showRecord: !tiny && !Ui.short && board.sh >= 680
                    // (a fifth under 720 px of window: the foot strip below needs the room more, D99)
                    readonly property real pedalboardH: Math.round(Math.max(Ui.dp(120), Math.min(Ui.dp(210), board.sh * (Ui.short ? 0.24 : board.sh < 720 ? 0.2 : 0.25))))
                    // the playing sound's size (D99): stage type, as big as the hero card can hold
                    // (an eighth of the window's height, a tenth under 720 px, so a short window's foot strip keeps its words)
                    readonly property int soundPx: tiny ? Ui.stage : Math.round(Math.min(Ui.hero * 0.75, Math.max(Ui.stage, board.sh * (board.sh >= 720 ? 0.127 : 0.105))))

                    RowLayout {
                        anchors.fill: parent
                        spacing: Ui.gapXl

                        ColumnLayout {
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            spacing: board.tiny ? Ui.gapS : Ui.gapM

                            // ---------------------------------------- the bank: its number and name (the rig's buttons are in the mode bar now)
                            RowLayout {
                                id: header
                                Layout.fillWidth: true
                                visible: !Ui.short || board.sh >= 480
                                spacing: Ui.gapL
                                Rectangle {  // bank badge
                                    id: badge
                                    readonly property real side: board.tiny ? Ui.dp(40) : Ui.short ? Ui.dp(50) : Ui.dp(64)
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
                                        visible: !board.tiny || board.sh >= 360
                                        role: board.tiny ? "caption" : "body"
                                        text: win.st.tagline || win.st.subtitle || ""
                                    }
                                }
                                UiButton {  // the setlist, when it isn't on the board (L)
                                    visible: !board.setlistBeside && !board.setlistBelow
                                    icon: "☰"; text: board.tiny ? "" : "SETLIST"; hint: board.tiny ? "" : "L"
                                    Accessible.name: "Setlist"
                                    onClicked: win.setlistOpen = true
                                }
                            }

                            // ---------------------------------------------------- now playing: the sound, its record, its signal path
                            Rectangle {
                                id: heroCard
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
                            Item { Layout.fillHeight: true; Layout.fillWidth: true }  // the strip sits at the bottom, by the feet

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

                            // ---------------------------------------- until the pedal is set up (the one-time flash): offered, not forced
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
                                    UiButton { size: "s"; text: "SET UP THE PEDAL"; tone: "warn"; primary: true; onClicked: win.push("fcb") }
                                }
                            }
                        }

                        // ---------------------------------------- setlist: every bank, the current one lit (a wide window)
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


                // ------------------------------------------------ LEARN: its home, or the stage (and the tab beside it)
                LearnHome {
                    id: learnHome
                    anchors.fill: parent
                    visible: win.mode === "learn" && win.page === "" && !win.learnStage
                    learnBank: (win.st.modeBanks || {}).learn
                    onGo: a => win.pipelineGo(a)
                    onOpenPage: p => win.push(p)
                    onStage: win.learnPick = "stage"
                    onPlanSheet: win.planOpen = true
                    onPhone: win.phoneOpen = true
                }
                RowLayout {
                    anchors.fill: parent
                    visible: win.learnStage
                    spacing: Ui.gapL
                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.preferredWidth: 11
                        spacing: Ui.gapS
                        RowLayout {  // the way back to LEARN's home, and the tab (beside, or its own page)
                            Layout.fillWidth: true  // (the highway has both in its own controls: its lanes get the room)
                            visible: (!Ui.short || Ui.width >= 1100) && !win.highwayWide
                            spacing: Ui.gapS
                            UiButton { objectName: "learnHomeButton"; size: "s"; icon: "◂"; text: "LEARN HOME"; hint: Ui.level >= 2 ? "Esc" : ""
                                       onClicked: win.learnPick = "home" }
                            Item { Layout.fillWidth: true }
                            UiButton { size: "s"; text: win.notesPane ? "HIDE TAB" : "TAB"; hint: "N"; tone: "info"; checked: win.notesPane
                                       onClicked: win.notesPane ? (win.notesBeside = false) : win.notesRoom ? (win.notesBeside = true) : win.push("notes") }
                        }
                        // THE HIGHWAY SLOT (wave 4): HighwayView.qml, when the file is there (app.py views()), takes
                        // the stage while a loop plays; LearnStage is the stage otherwise, and the fallback.
                        // It has the stage's whole width (win.highwayWide: NOTES' pane steps aside, TAB opens its page).
                        // Its root API is its own (README-UI.md); signals it may send: openPanel(name), close().
                        Loader {
                            id: highwayLoader
                            objectName: "highwaySlot"
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            Layout.minimumHeight: Ui.dp(120)
                            active: win.highwayOn
                            visible: active
                            source: views.highway ? "HighwayView.qml" : ""
                            onLoaded: item.homeButton = true
                        }
                        Connections {
                            target: highwayLoader.item; ignoreUnknownSignals: true
                            function onOpenPanel(name) { win.open(name === "tab" ? "notes" : name) }  // its TAB: NOTES' page
                            function onClose() { win.learnPick = "home" }
                        }
                        LearnStage {
                            visible: !highwayLoader.active
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            Layout.minimumHeight: Ui.dp(120)
                            onOpenPanel: win.push("options")
                        }
                    }
                    Item {  // NOTES, beside the stage on a big window: the tab and the score on screen together
                        id: notesSlot
                        visible: win.notesPane
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.preferredWidth: 9
                    }
                }
                // LEARN's pages
                ShortsPanel {
                    id: shortsPanel
                    anchors.fill: parent
                    page: true
                    visible: win.page === "options"
                    onClose: win.back()
                    onOpenStudio: win.push("studio")
                    onOpenCameras: win.push("cameras")
                    onOpenTakes: win.go("film", "takes")
                    onOpenNotes: win.push("notes")
                    onOpenProgress: win.push("progress")
                    onOpenFilm: filming.filmSection(rig.shorts && rig.shorts.current ? rig.shorts.current : "")
                    onOpenPipeline: win.push("pipeline")
                }
                NotesPanel {
                    id: notesPanel
                    parent: win.notesPane ? notesSlot : pageSlot
                    anchors.fill: parent
                    page: true
                    visible: win.page === "notes" || win.notesPane
                    onVisibleChanged: visible ? notesView.open() : notesView.close()
                    onClose: win.notesPane ? (win.notesBeside = false) : win.back()
                }
                ProgressPanel {
                    anchors.fill: parent
                    page: true
                    visible: win.page === "progress"
                    onClose: win.back()
                }
                // MINI-GAMES (D111): MiniGamesView.qml when it's there (app.py views()); win.open("games"), README-UI.md
                Loader {
                    id: gamesLoader
                    anchors.fill: parent
                    active: !!views.minigames
                    visible: active && win.page === "games"
                    source: views.minigames ? "MiniGamesView.qml" : ""
                }
                Connections {
                    target: gamesLoader.item; ignoreUnknownSignals: true
                    function onClose() { win.back() }  // Back: one face, as Esc (a round stops, a card goes to the picker)
                    function onLeave() { win.trail = win.trail.filter(x => x !== "games") }  // the pedal's QUIT
                }
                PipelinePanel {
                    anchors.fill: parent
                    page: true
                    visible: win.page === "pipeline"
                    onClose: win.back()
                    onGo: function (a) { win.pipelineGo(a) }
                }
                StudioView {  // the song studio: a Song page in LEARN
                    id: studioView
                    anchors.fill: parent
                    visible: win.page === "studio"
                    onVisibleChanged: visible ? studio.open() : studio.close()
                    onClose: win.back()
                    onPractice: function (id) { rig.shortsAction("select", id); win.go("learn", ""); win.learnPick = "stage" }
                }

                // ------------------------------------------------ FILM: FILM IT's pre-flight and session, then the Takes
                ColumnLayout {
                    anchors.fill: parent
                    visible: win.mode === "film" && (win.page === "" || win.page === "takes")
                    spacing: Ui.gapS
                    RowLayout {  // the flow: film it, then the Takes and their Short (cameras are setup)
                        objectName: "filmSteps"
                        Layout.fillWidth: true
                        visible: !Ui.short
                        spacing: Ui.gapS
                        Repeater {
                            model: [{ p: "", t: "1 · FILM IT", tone: "red" }, { p: "takes", t: "2 · TAKES & THE SHORT", tone: "magic" }]
                            UiButton {
                                required property var modelData
                                size: "s"; text: modelData.t; tone: modelData.tone
                                checked: win.page === modelData.p
                                onClicked: win.go("film", modelData.p)
                            }
                        }
                        Item { Layout.fillWidth: true }
                        UiButton { size: "s"; text: "CAMERAS"; onClicked: win.push("cameras") }
                    }
                    Item {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        FilmItPanel {
                            anchors.fill: parent
                            page: true
                            closable: false
                            visible: win.mode === "film" && win.page === "" && !!filming && !!filming.state.open
                            onClose: filming.close()
                        }
                        ColumnLayout {  // FILM with the pre-flight closed: one button opens it again
                            anchors.centerIn: parent
                            width: Math.min(parent.width, Ui.dp(720))
                            visible: win.mode === "film" && win.page === "" && !(!!filming && !!filming.state.open)
                            spacing: Ui.gapM
                            UiText { Layout.fillWidth: true; role: "title"; wrapMode: Text.WordWrap; horizontalAlignment: Text.AlignHCenter
                                     text: "Film the Section you're practicing: the pre-flight checks the rig, the tuning and the cameras, then 3 Takes keep the best." }
                            UiButton { Layout.alignment: Qt.AlignHCenter; size: "l"; primary: true; tone: "red"; text: "● FILM IT"
                                       onClicked: filming.filmSection("") }
                        }
                        TakesPanel {
                            id: takesPanel
                            anchors.fill: parent
                            page: true
                            visible: win.page === "takes"
                            onVisibleChanged: visible ? takes.open(rig.shorts && rig.shorts.current ? rig.shorts.current : "") : takes.close()
                            onClose: win.back()
                        }
                    }
                }

                // ------------------------------------------------ GIG (D110): a whole song, the score at the end
                Loader {
                    id: gigLoader
                    objectName: "gigLoader"
                    anchors.fill: parent
                    active: views.gig && (win.mode === "gig" || win.gigBusy)
                    visible: active && win.mode === "gig" && win.page === ""
                    source: views.gig ? "GigView.qml" : ""
                    onLoaded: item.rigPitch = Qt.binding(() => win.pitch ? win.pitch.st : 0)
                }
                Connections {  // GIG's mini-games row (D110, D111's cards): the one mini-games page, on the game picked
                    target: gigLoader.item; ignoreUnknownSignals: true
                    function onMinigamePicked(id) { if (typeof games !== "undefined" && games) games.pick(id); win.open("games") }
                    function onPitchPicked(st) { win.retuneTo(st) }
                    function onPitchOpened() { win.pitchOpen = true }
                }

                // ------------------------------------------------ TONE: agent H's ToneView when it's there; else the pedalboard over VIBE
                Loader {
                    id: toneLoader
                    anchors.fill: parent
                    active: views.tone
                    visible: active && win.mode === "tone" && win.page === ""
                    source: views.tone ? "ToneView.qml" : ""
                    onLoaded: { if (item.page !== undefined) item.page = true; if (item.closable !== undefined) item.closable = false }
                }
                Connections {  // tone.show() from anywhere (VIBE's "say it in words", the phone): the TONE mode
                    target: typeof tone !== "undefined" ? tone : null; ignoreUnknownSignals: true
                    function onChanged() { if (tone.shown && views.tone && !(win.mode === "tone" && win.page === "")) win.go("tone", "") }
                }
                Connections {  // ToneView's root API (README-UI.md "TONE"): close, askClaude
                    target: toneLoader.item; ignoreUnknownSignals: true
                    function onClose() { win.go("play", "") }
                    function onAskClaude() { win.openVibe("tune", "") }
                }
                ColumnLayout {
                    anchors.fill: parent
                    visible: win.mode === "tone" && (views.tone ? win.page === "vibe" : win.page === "")
                    spacing: Ui.gapS
                    Item {  // the board's pedalboard: its knobs that turn, turned by hand (D90, D91)
                        Layout.fillWidth: true
                        Layout.preferredHeight: Math.round(Math.max(Ui.dp(120), Math.min(Ui.dp(230), pageSlot.height * 0.3)))
                        visible: pageSlot.height >= Ui.dp(420)
                        Loader {
                            anchors.fill: parent
                            // loaded on the first visit and kept (D105: TONE comes back in one frame)
                            readonly property bool here: win.mode === "tone" && (!views.tone || win.page === "vibe")
                            property bool kept: false
                            onHereChanged: if (here) kept = true
                            active: here || kept
                            sourceComponent: Pedalboard {
                                chain: win.st.chain
                                pulse: win.st.presses; lastSw: win.st.lastSw; tuning: win.st.tuning
                                onVibe: kind => vibePanel.openAs(kind, "")
                                onSaid: t => { toast.text = t; toast.opacity = 1; toastTimer.restart() }
                            }
                        }
                    }
                    VibePanel {
                        id: vibePanel
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        page: true
                        closable: views.tone  // over ToneView: Back to it
                        visible: win.mode === "tone" && (views.tone ? win.page === "vibe" : win.page === "")
                        onVisibleChanged: rig.setVibeOpen(visible)
                        onClose: win.back()
                    }
                }

                // ------------------------------------------------ pages over any mode: SETUP, the doctor, the guides, the cameras
                SettingsPage {
                    anchors.fill: parent
                    visible: win.page === "setup"
                    keys: win.keyList
                    pitchText: win.pitchWords(win.pitch ? win.pitch.st : 0)
                    onClose: win.back()
                    onOpen: function (what) { win.openFromGuide(what) }
                }
                DropsPanel {  // the full DROPS & CUTS log (the doctor's "full log")
                    anchors.fill: parent
                    page: true
                    visible: win.page === "drops"
                    onClose: win.back()
                }
                FcbSetupPanel {
                    anchors.fill: parent
                    page: true
                    visible: win.page === "fcb"
                    onVisibleChanged: visible ? fcbSetup.open() : fcbSetup.close()
                    onClose: win.back()
                }
                CamerasPanel {
                    anchors.fill: parent
                    page: true
                    visible: win.page === "cameras"
                    onVisibleChanged: visible ? cameras.open() : cameras.close()
                    onClose: win.back()
                }
            }

            // ---------------------------------------------------- the board, as it sits under your feet (D99)
            // The FCB's 2x5 grid as it is right now (each switch's job and light, in the bank the pedal
            // is in), UP / DOWN and the expression pedals: the pedal's missing display.
            FootStrip {
                visible: shell.footShown
                Layout.fillWidth: true
                // one height in every mode (D105: resizing it re-fits its stage-size words, 50-100 ms a switch)
                compact: shell.footCompact
                Layout.preferredHeight: compact ? shell.footCompactH : shell.footH
                Layout.maximumHeight: compact ? shell.footCompactH : shell.footH
                Layout.minimumHeight: compact ? shell.footCompactH : shell.footMin
                foot: win.st.foot; up: win.st.up; down: win.st.down; pedals: rig.pedals
                pulse: win.st.presses; tuning: win.st.tuning
                onStepTo: bank => rig.loadBank(bank)
                onPressed: function (cell) {
                    if (cell.kind === "job" && String(cell.key).indexOf("gig:") === 0) gig.job(cell.key)  // GIG's switch (D110)
                    else if (cell.kind === "job") rig.shortsAction(cell.key, "")  // a practice switch, clicked: what the pedal's press does
                    else if (cell.kind === "empty") { if (cell.sw <= 5 && win.st.mode === "play") win.openVibe("song", win.st.bank + "," + cell.sw) }  // ask VIBE for a song there
                    else rig.pressSwitch(cell.sw)
                }
            }
        }
    }

    // ------------------------------------------------------------------ sheets over the page
    UiModal {  // the setlist, as a sheet (L): when it isn't on the board
        id: setlistSheet
        objectName: "setlistSheet"
        anchors.fill: parent
        visible: win.setlistOpen
        title: "SETLIST"
        subtitle: "Every bank: pick one to look at it (nothing plays until a switch)"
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
                  + "plays along with an E flat record. It's on the tuner too (SW10 or T). Keys: [ down, ] up."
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

    PlanCard {  // TODAY'S PLAN, the whole card (LEARN's home shows its line and steps)
        anchors.fill: parent
        visible: win.planOpen
        onClose: win.planOpen = false
    }
    RemoteCard {  // the phone remote
        anchors.fill: parent
        visible: win.phoneOpen
        onClose: win.phoneOpen = false
    }
    HistoryPanel {
        anchors.fill: parent
        visible: win.historyOpen
        onClose: win.historyOpen = false
    }

    Connections {  // takes.openShort (FILM IT's hand-off, TAKES' SHORT button): FILM's Takes, on the SHORT preview (D77)
        target: takes
        function onOpenRequested() { win.go("film", "takes") }
    }
    Connections {  // the hand-off seam: the keeper goes to TAKES (render QC, preview and UPLOAD take over, D77)
        target: filming
        function onKeeperReady(takeDir, section) { filming.close(); takes.openShort(takeDir) }  // its SHORT preview: QC, then UPLOAD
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
                if (t && t !== toast.text && win.page !== "options" && !win.learnStage) { toast.text = t; toast.opacity = 1; toastTimer.restart() }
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
        pitchSt: win.pendingSt !== null ? win.pendingSt : win.pitch ? win.pitch.st : 0
        pitchWords: win.pitchWords(pitchSt)
        onPitchStep: step => win.retune(step)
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

    HelpLayer { anchors.fill: parent; onOpenPanel: name => win.open(name) }  // the doctor's banner and sheet, over everything (HelpLayer.qml)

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
    SessionRecap { id: sessionRecap; anchors.fill: parent }  // DONE FOR TODAY and the recap, over everything (session_bridge.py, D104)
}
