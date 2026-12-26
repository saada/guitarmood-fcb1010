import QtQuick
import QtQuick.Layouts

// LEARN's note highway: the Section's notes coming toward a line, read from 2 m with both hands on the
// seven-string. Seven string lanes drawn as NOTES draws its tab (high e on top, low B at the bottom, the
// same string colours), each note a solid gem with its fret in big type, a sustain's tail, a chord's notes
// held by one bracket, a quick repeat of the same fret as a small dot, bar lines numbered, beat ticks,
// the hand's position ahead ("FRETS 7–10"), and the line where a note should be played.
//
// It follows the record: `live.songTime` (latency-compensated) moves ONE strip, interpolated between
// updates by a FrameAnimation at the display's rate. No Python runs per frame and no binding per note
// changes per frame: a gem's place in the strip is fixed, and the strip holds only the gems near the
// line (a ListModel slid twice a second). Notes judged by `live.noteJudged` flash hit (green ring),
// early / late (a tick on the side the note was played, and the words in the callout), wrong (a slash,
// and "PLAYED 7 · WANTED 5" when `live.heard` gave the pitch), miss (fades). Okabe-Ito colours with
// words and shapes, so nothing depends on colour alone; reducedMotion keeps the colours and drops the motion.
//
// The game's feel (D119) is on top of that and never over a number: a note played right answers at the line (its
// string glows, a few sparks, the gem pops), a held one burns down to its end, the line breathes on the beat, and a
// streak lights the stage's edges. A miss only fades. Every one of these has a cause (a note, a beat, a streak).
//
// Root API (README-UI.md "LEARN's note highway"):
//   feed      the live bridge (default: the `live` context property; tests pass FakeLive)
//   model     the highway bridge (default: the `highway` context property, highway_bridge.Highway)
//   speed     the record's speed, 0..1 (default: the Section's, from the model)
//   reducedMotion, showResults (the card after each pass), backdrop; barsWanted (the zoom, in bars; 0 picks)
//   homeButton  a ◂ HOME button in its controls, sending close() (Main.qml's stage: its own row steps aside)
//   signal openPanel(string name)    "tab" (NOTES), "options" (practice options)
//   signal close()                   back to where it was mounted from (LEARN's home)
//   function judge(e), heardOne(h)   what the Connections call (tests may call them too)
Item {
    id: hw
    objectName: "highwayView"

    property var feed: typeof live !== "undefined" ? live : null
    property var model: typeof highway !== "undefined" ? highway : null
    readonly property var v: model && model.view ? model.view : ({})
    property real speed: model && model.speed > 0 ? model.speed : v.speed > 0 ? v.speed : 1
    property bool reducedMotion: !!model && !!model.reducedMotion
    readonly property bool moves: !reducedMotion && Fx.on
    property bool showResults: true
    // zoom, in bars ahead of the line (D116): the owner's (− / +, the wheel, a pinch), kept by the model; 0: picked here
    readonly property var barSteps: [0.5, 1, 1.5, 2, 3, 4, 6, 8]
    property real barsWanted: model && model.bars > 0 ? model.bars : 0
    readonly property var met: typeof metronome !== "undefined" ? metronome : null
    property color backdrop: "transparent"  // a fill under it all, when it's mounted over another view
    property bool homeButton: false
    // GIG (D110): {scoreText, mult, streak, toNext, nextMult} puts the score and the multiplier in the heads-up
    // row (the hand and the accuracy step aside); controls: false hides the level/wait/TAB buttons (fixed in a run)
    property var game: null
    property bool controls: true
    // gameBar: GIG's one header line (the song elided small, its level and speed, how far in, PAUSE/RESTART/QUIT) in the
    // chips' row, so the page above the lanes is LEARN's: the heads-up row and one line (D110 follow-up)
    property Component gameBar: null
    signal openPanel(string name)
    signal close()
    Rectangle { anchors.fill: parent; color: hw.backdrop; visible: hw.backdrop.a > 0 }

    // the Section moved on (another Section, loop, speed): read it again (once, not per frame)
    readonly property string sectionSig: {
        const s = typeof rig !== "undefined" && rig && rig.shorts && rig.shorts.stage ? rig.shorts.stage : null
        return s ? [s.name, s.speed, JSON.stringify(s.loop)].join("|") : ""
    }
    onSectionSigChanged: if (model && visible) model.refresh()
    onVisibleChanged: if (visible && model) model.refresh()
    Component.onCompleted: { if (model && (!v.notes || !v.notes.length)) model.refresh(); indexGems() }

    // ---- colours: NOTES' string hues and the live tab's Okabe-Ito marks (D78), so both views agree
    readonly property var hues: [Ui.c.red, Ui.c.yellow, Ui.c.green, Ui.c.cyan, Ui.c.accent, Ui.c.magenta, Ui.c.foreground]
    // the song's own tuning (agent L's notes model: 6 or 7 strings), string 1 = the highest; B standard by default
    readonly property int strings: v.strings > 0 ? v.strings : 7
    readonly property var names: v.names && v.names.length ? v.names : ["e", "B", "G", "D", "A", "E", "B"]
    readonly property var openMidi: v.openMidi && v.openMidi.length ? v.openMidi : [64, 59, 55, 50, 45, 40, 35]
    readonly property var markHue: ({ "hit": "#009E73", "early": "#56B4E9", "late": "#E69F00", "wrong": "#CC79A7", "miss": "#D55E00" })
    // the same hues as big words on the dark stage: the hit green lit, or it sinks into it
    readonly property var callHue: ({ "hit": "#2BD9A0", "early": "#56B4E9", "late": "#E69F00", "wrong": "#E28FC0", "miss": "#FF7A1A" })
    readonly property var gauge: [1, 1.2, 1.6, 2, 2.6, 3.2, 3.8, 4.4]  // a string's line, thin to thick, as on the guitar

    // ---- time: the song time at the line, interpolated between the feed's updates
    readonly property real t0: v.from || 0
    property real now: t0
    property real songAt: t0
    property real wallAt: 0
    property bool wrapped: false   // the loop went back since the last card
    property real lastJudgedT: -1
    function anchor() {
        if (!feed) return
        const t = Number(feed.songTime)
        if (!isFinite(t)) return
        if (t < songAt - 0.5) { wrapped = true; resetWindow(t) }
        songAt = t
        wallAt = Date.now()
        if (!feed.running) now = t
    }
    FrameAnimation {
        id: frames
        running: hw.visible && !!hw.feed && !!hw.feed.running
        // past the newest update by at most 0.25 s of wall time: a stopped or waiting player holds still
        onTriggered: hw.now = hw.songAt + Math.min(0.25, Math.max(0, (Date.now() - hw.wallAt) / 1000)) * hw.speed
    }
    Connections {
        target: hw.feed
        ignoreUnknownSignals: true
        function onSongTimeChanged() { hw.anchor() }
        function onRunningChanged() { hw.anchor() }
        function onNoteJudged(e) { hw.judge(e) }
        function onHeard(h) { hw.heardOne(h) }
    }
    Connections {
        target: hw.model
        ignoreUnknownSignals: true
        function onResultsChanged() { hw.resultsCame() }
        function onViewChanged() { hw.resetWindow(hw.now) }
    }

    // ---- the room: a heads-up row, the position ribbon, then the lanes
    // GIG's row is a touch taller: its SCORE reads at least as big as the foot strip's labels (D110 follow-up)
    readonly property real hudH: Math.round(Math.max(Ui.touch, Math.min(Ui.stage * (game ? 1.17 : 1.15), height * 0.17)))
    readonly property real ribbonH: Math.round(Math.max(Ui.caption + Ui.gapS, Math.min(Ui.label * (game ? 1.85 : 2.1), height * 0.06)))
    readonly property real laneH: Math.max(12, lanes.height / strings)
    readonly property real gemH: Math.max(Math.round(laneH * 0.8), Math.ceil(Ui.minFont * 1.45))  // never under its digit
    // the string names' column: as wide as the longest name needs (a real tab's C standard has "Eb", "Bb": D107)
    readonly property int namePx: Math.max(Ui.minFont, Math.min(Math.round(laneH * 0.5), Ui.stage * 0.6))
    readonly property int nameLen: Math.max(1, ...(names || []).map(n => String(n).length))
    readonly property real namesW: Math.round(Math.max(Ui.label * 1.6, laneH * 0.55, nameLen * namePx * 0.62 + Ui.gapS + Ui.gapXs + 2))
    readonly property real hitX: Math.round(namesW + Math.max(gemH * 1.2, (lanes.width - namesW) * 0.16))
    // the scale is musical: so many bars from the line to the right edge, whatever the speed, so a slower record
    // spreads nothing out and moves slower. Unset: two bars, or one where the notes come too tightly for two
    readonly property real barS: {
        const bs = v.barStarts || [], n = bs.length - 1, beats = v.beats || []
        const mid = (l, k) => { const d = []; for (let i = 0; i < k; i++) d.push(l[i + 1] - l[i]); d.sort((x, y) => x - y); return d[d.length >> 1] }
        const s = n > 0 ? mid(bs, Math.min(n, 64)) : beats.length > 1 ? 4 * mid(beats, Math.min(beats.length - 1, 64)) : 2
        return Math.max(0.6, Math.min(8, s))
    }
    readonly property real roadW: Math.max(1, lanes.width - hitX)
    readonly property real barsAuto: Math.max(0.05, v.dense || 1) * roadW / (2 * barS) >= gemH * 0.5 ? 2 : 1
    readonly property real barsShown: barsWanted > 0 ? barsWanted : barsAuto
    readonly property real ppsAim: roadW / (barsShown * barS)
    property real pps: ppsAim
    Behavior on pps { enabled: hw.moves && hw.visible; NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
    readonly property real aheadVis: roadW / ppsAim
    readonly property real behindVis: hitX / ppsAim
    onBarsShownChanged: rewindow()
    function zoomBy(d) {  // d > 0: more bars
        let i = 0
        while (i < barSteps.length - 1 && barSteps[i] < barsShown - 0.01) i++
        const to = barSteps[Math.max(0, Math.min(barSteps.length - 1, i + d))]
        if (model && to !== barsShown) model.setBars(to)
    }
    function barsWord(n) { return n === 0.5 ? "½" : n === 1.5 ? "1½" : String(n) }
    // the tempo heard here: the beats round the line, at the record's speed
    property int bpm: 0
    function bpmAt(t) {
        const bs = v.beats || []
        if (bs.length < 2) return 0
        let a = 0, b = bs.length
        while (a < b) { const m = (a + b) >> 1; if (bs[m] < t) a = m + 1; else b = m }
        const d = []
        for (let i = Math.max(0, a - 3); i < Math.min(bs.length - 1, a + 4); i++) d.push(bs[i + 1] - bs[i])
        d.sort((x, y) => x - y)
        return d.length ? Math.round(60 / d[d.length >> 1] * speed) : 0
    }
    onSpeedChanged: bpm = bpmAt(now)
    // every beat, the bars' first ones too (v.beats leaves those out: they're drawn as bar lines)
    readonly property var beatList: (v.barLines || []).map(b => ({ t: b.t, one: true })).concat((v.beats || []).map(t => ({ t: t, one: false })))
                                                      .sort((x, y) => x.t - y.t)
    property int beatAt: 0          // the next beat's index
    property real beatT: 1e9        // and its time: `now` is compared with one number a frame
    property real pulsedAt: 0
    property int moveIn: -1         // beats until the hand moves (its pips), -1: it stays
    function findBeat() { beatAt = lowerBound(beatList, now + 1e-4); beatT = beatAt < beatList.length ? beatList[beatAt].t : 1e9 }
    function beat() {
        const b = beatList[beatAt], w = Date.now()
        findBeat()
        countMove()
        if (!b || !moves || !feed || !feed.running || now - b.t > 0.1 || w - pulsedAt < 340) return  // at most 3 a second
        pulsedAt = w
        linePulse.from = b.one ? 0.75 : 0.4
        linePulse.restart()
    }
    function countMove() { moveIn = handNext ? Math.max(0, lowerBound(beatList, handNext.t0 - 0.02) - beatAt + 1) : -1 }
    onBeatListChanged: findBeat()

    // one gem size for the song, from its tightest runs at this zoom: numbers all alike are quicker to read
    readonly property real gemW: Math.max(Math.round(Ui.label * 1.7), Math.min(gemH * 1.12, Math.max(0.05, v.dense || 1) * ppsAim * 0.92))
    readonly property real gemTall: Math.min(gemH, Math.max(gemW * 1.5, Math.ceil(Ui.minFont * 1.45)))
    function laneY(s) { return laneH * (s - 0.5) }
    function fretPx(digits, w, h) { return Math.max(Ui.minFont, Math.floor(Math.min(h * 0.74, (w - Math.max(2, h * 0.12)) / (0.62 * digits)))) }

    // ---- the window of gems near the line: appended ahead, dropped behind, twice a second of song time
    readonly property var gemsAll: v.notes || []
    readonly property var chordsAll: v.chords || []
    property var idIndex: ({})
    property var verdicts: ({})   // gem index -> its judgement, this pass
    property var heardRecent: []
    property int gLo: 0
    property int gHi: 0
    property int cLo: 0
    property int cHi: 0
    readonly property int fillTick: Math.floor(now * 2)
    onFillTickChanged: fill()
    onAheadVisChanged: fill()
    onGemsAllChanged: indexGems()
    function indexGems() {
        const m = {}
        for (let i = 0; i < gemsAll.length; i++) m[gemsAll[i].id] = i
        idIndex = m
        resetWindow(now)
    }
    function lowerBound(list, t) {
        let a = 0, b = list.length
        while (a < b) { const m = (a + b) >> 1; if (list[m].t < t) a = m + 1; else b = m }
        return a
    }
    function resetWindow(t) {
        gems.clear(); chordModel.clear()
        verdicts = ({})
        gLo = gHi = lowerBound(gemsAll, t - behindVis - 4)
        cLo = cHi = lowerBound(chordsAll, t - behindVis - 1)
        fill()
        for (let i = 0; i < strings; i++) { const t = targets.itemAt(i); if (t) t.holdTo = -1e9 }
        findBeat()
        posTick()
        findNext()
    }
    function rewindow() {  // another zoom: the same moment and verdicts, more or fewer gems
        gems.clear(); chordModel.clear()
        gLo = gHi = lowerBound(gemsAll, now - behindVis - 4)
        cLo = cHi = lowerBound(chordsAll, now - behindVis - 1)
        fill()
        posTick()
    }
    // the notes to play now: the first asked for from the line on. They're ringed; what's before them steps back
    property real nextT: -1e9
    function findNext() {
        const from = now - 0.07 * speed
        for (let i = lowerBound(gemsAll, from); i < gemsAll.length; i++) if (gemsAll[i].req && !verdicts[i]) { nextT = gemsAll[i].t; return }
        nextT = 1e9
    }
    onNowChanged: {
        if (now - 0.07 * speed > nextT) findNext()
        if (now >= beatT) beat()
    }
    function fill() {
        const a = now - behindVis - 0.6, b = now + aheadVis + 1.2
        while (gems.count > 0 && gLo < gemsAll.length && gemsAll[gLo].t + gemsAll[gLo].d < a) { gems.remove(0); gLo++ }
        while (gHi < gemsAll.length && gemsAll[gHi].t < b) {
            const g = gemsAll[gHi], j = verdicts[gHi]
            gems.append({ gi: gHi, t: g.t, d: g.d, s: g.s, f: g.f, tech: g.tech || "", req: !!g.req, rep: !!g.rep,
                          ch: g.ch, room: g.room || 9, vd: j ? j.verdict : "", dt: j && j.dt_ms !== null && j.dt_ms !== undefined ? j.dt_ms : 0 })
            gHi++
        }
        while (chordModel.count > 0 && cLo < chordsAll.length && chordsAll[cLo].t < a) { chordModel.remove(0); cLo++ }
        while (cHi < chordsAll.length && chordsAll[cHi].t < b) { chordModel.append(chordsAll[cHi]); cHi++ }
    }
    ListModel { id: gems }
    ListModel { id: chordModel }

    // ---- judgements
    property var lastCall: null        // the newest judgement, for the callout
    property int stamp: 0              // bumps on every judgement (the callout's timer)
    property real cardAt: 0
    function judge(e) {
        if (!e) return
        const gi = idIndex[e.id]
        if (cardOpen && Date.now() - cardAt > 1000 && (!card.r || !card.r.partial || !feed || !feed.running)) cardOpen = false
        if (gi === undefined) return
        const vs = verdicts
        vs[gi] = e
        lastJudgedT = e.t
        if (e.t >= nextT - 0.012) findNext()
        if (gi >= gLo && gi < gHi) {
            gems.setProperty(gi - gLo, "dt", e.dt_ms !== null && e.dt_ms !== undefined ? Number(e.dt_ms) : 0)
            gems.setProperty(gi - gLo, "vd", String(e.verdict))
        }
        const g = gemsAll[gi]
        let played = ""
        if (e.verdict === "wrong" && e.played_midi !== undefined && e.played_midi !== null)
            played = playedWords(e.played_midi, g.s)  // the live judge says what it heard
        else if (e.verdict === "wrong") {
            for (let i = heardRecent.length - 1; i >= 0; i--) {
                const h = heardRecent[i]
                if (Math.abs(h.t - e.t) <= 0.12) { played = playedWords(h.midi, g.s); break }
            }
        }
        lastCall = { verdict: e.verdict, dt: e.dt_ms, s: g.s, f: g.f, t: e.t, req: g.req, played: played }
        stamp++
        if (e.verdict === "hit" || e.verdict === "early" || e.verdict === "late") {
            const tg = targets.itemAt(g.s - 1)
            tg.flash(e.verdict)
            if (g.req && g.d * pps > gemW * 0.75) tg.holdTo = g.t + g.d  // its tail burns down at the line
        }
    }
    function heardOne(h) {
        if (!h) return
        const r = heardRecent.slice(-7)
        r.push(h)
        heardRecent = r
        // the pitch can come just after the judgement (a late pluck): the callout learns what was played
        if (lastCall && lastCall.verdict === "wrong" && !lastCall.played && Math.abs(h.t - lastCall.t) <= 0.12)
            lastCall = Object.assign({}, lastCall, { played: playedWords(h.midi, lastCall.s) })
    }
    function noteName(m) { return ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"][((m % 12) + 12) % 12] }  // NOTES' spelling (highway.NAMES)
    function playedWords(midi, s) {  // a heard pitch on the wanted string as a fret, else its name
        const open = openMidi[s - 1]
        if (open === null || open === undefined) return noteName(Math.round(midi))
        const f = Math.round(midi) - open
        return f >= 0 && f <= 24 ? String(f) : noteName(Math.round(midi))
    }

    // ---- the hand's position: now and next, read four times a second of song time
    readonly property var handsAll: v.hands || []
    property var handNow: null
    property var handNext: null
    property bool waiting: false
    readonly property int posTickNo: Math.floor(now * 4)
    onPosTickNoChanged: posTick()
    Timer {  // the player waiting on a note (wait mode): the feed's songTime stops moving
        interval: 250; repeat: true
        running: hw.visible && !!hw.model && !!hw.model.wait && !!hw.feed && !!hw.feed.running
        onTriggered: hw.waiting = hw.feed.waiting !== undefined ? !!hw.feed.waiting : Date.now() - hw.wallAt > 400
        onRunningChanged: if (!running) hw.waiting = false
    }
    function posTick() {
        bpm = bpmAt(now)
        let k = -1
        for (let i = 0; i < handsAll.length; i++) { if (handsAll[i].t0 <= now + 0.05) k = i; else break }
        handNow = k >= 0 && now <= handsAll[k].t1 + 0.6 ? handsAll[k] : null
        const n = handsAll[k + 1]
        handNext = n && n.t0 - now <= aheadVis && (!handNow || Math.abs(n.lo - handNow.lo) >= 2 || Math.abs(n.hi - handNow.hi) >= 3) ? n : null
        countMove()
    }
    function frets(h) { return !h ? "" : h.lo === h.hi ? String(h.lo) : h.lo + "–" + h.hi }
    function span(h) { return !h ? "" : h.lo === h.hi ? "Fret " + h.lo : "Frets " + h.lo + "–" + h.hi }

    // ---- the results card after each pass
    property bool cardOpen: false
    function resultsCame() {
        const r = model ? model.results : null
        if (!r || !r.pass_no || r.dismissed) { cardOpen = false; return }
        if (!showResults) return
        if (r.partial && feed && feed.running) return  // a pass the loop cut short: only its line in the heads-up row
        cardOpen = true
        cardAt = Date.now()
        wrapped = false
    }

    // ---- the streak lights the stage: 10, 25, 50, 100 notes in a row, each its own light
    readonly property int streakNow: game ? (game.streak || 0) : (stats.streak || 0)
    readonly property int tier: streakNow >= 100 ? 4 : streakNow >= 50 ? 3 : streakNow >= 25 ? 2 : streakNow >= 10 ? 1 : 0
    readonly property var tierHues: [Ui.c.bright_foreground, Ui.c.cyan, Ui.c.green, Ui.c.yellow, Ui.c.magenta]
    property int tierSeen: 0
    property color tierHue: tierHues[1]   // kept while the light goes out
    onTierChanged: {
        if (tier > 0) tierHue = tierHues[tier]
        if (tier > tierSeen && moves) lightUp.restart()
        tierSeen = tier
    }

    // ---------------------------------------------------------------- the heads-up row
    readonly property var stats: feed && feed.passStats ? feed.passStats : ({})
    readonly property bool hasStats: stats.accuracy_pct !== null && stats.accuracy_pct !== undefined
    readonly property var last: model && model.results && model.results.pass_no ? model.results : null
    RowLayout {
        id: hud
        visible: !(hw.cardOpen && !card.inRoad)  // a short window: the card stands in for the heads-up row
        anchors { left: parent.left; right: parent.right; top: parent.top }
        height: hw.hudH
        spacing: hw.width >= Ui.dp(720) ? Ui.gapL : Ui.gapS

        ColumnLayout {  // GIG's score (D110): the biggest number on the row
            visible: !!hw.game
            Layout.fillWidth: true; Layout.fillHeight: true; Layout.preferredWidth: 6; Layout.minimumWidth: 0
            spacing: 0
            // no caption over the score: the number takes the row's whole height, bigger than the foot strip's labels
            UiStageText {
                objectName: "gigScore"
                Layout.fillWidth: true; Layout.preferredWidth: 1; Layout.fillHeight: true; Layout.preferredHeight: 1
                max: Math.round(Ui.stage * 2.2); min: Ui.label; fitHeight: true
                text: hw.game ? (hw.game.scoreText || "0") : ""
                Accessible.name: "Score " + text
                color: Ui.c.bright_foreground
            }
        }
        ColumnLayout {  // GIG's multiplier: it pops when it steps up (not with reduced motion)
            visible: !!hw.game
            Layout.fillHeight: true; Layout.preferredWidth: Math.round(Ui.stage * 2.2); Layout.maximumWidth: Math.round(Ui.stage * 2.2)
            Layout.minimumWidth: Ui.label * 4
            spacing: 0
            UiText { Layout.fillWidth: true; role: "label"; color: Ui.c.dark_foreground; visible: hw.hudH >= Ui.label * 3
                     text: hw.game && hw.game.nextMult ? "×" + hw.game.nextMult + " in " + hw.game.toNext : "Top" }
            UiStageText {
                id: multText
                objectName: "gigMult"
                Layout.fillWidth: true; Layout.preferredWidth: 1; Layout.fillHeight: true; Layout.preferredHeight: 1
                max: Math.round(Ui.stage * 1.3); min: Ui.label; fitHeight: true
                readonly property int m: hw.game ? (hw.game.mult || 1) : 1
                text: "×" + m
                color: m >= 4 ? Ui.c.magenta : m >= 3 ? Ui.c.green : m >= 2 ? Ui.c.cyan : Ui.c.foreground
                transformOrigin: Item.Left
                property int seen: 1
                onMChanged: { if (m > seen && hw.moves) multPop.restart(); seen = m }
                SequentialAnimation { id: multPop
                    NumberAnimation { target: multText; property: "scale"; to: 1.4; duration: 120; easing.type: Easing.OutQuad }
                    NumberAnimation { target: multText; property: "scale"; to: 1; duration: 320; easing.type: Easing.OutBack } }
            }
        }
        ColumnLayout {  // where the hand goes: now, and the next position when it moves (a narrow view: the ribbon says it)
            visible: hw.width >= Ui.dp(720) && !hw.game
            Layout.fillWidth: true; Layout.fillHeight: true; Layout.preferredWidth: 5
            spacing: 0
            UiStageText {
                objectName: "handNow"
                Layout.fillWidth: true; Layout.preferredWidth: 1; Layout.fillHeight: true; Layout.preferredHeight: 1
                max: Math.round(Ui.stage * 0.8); min: Ui.label; fitHeight: true
                text: hw.handNext ? (hw.handNow ? hw.frets(hw.handNow) + " → " : "→ ") + hw.frets(hw.handNext)
                                  : hw.handNow ? hw.span(hw.handNow) : hw.gemsAll.length ? "—" : ""
                Accessible.name: hw.handNext ? "Move the hand: frets " + hw.frets(hw.handNext) + (hw.moveIn > 0 ? " in " + hw.moveIn + " beats" : "") : text
                color: hw.handNext ? Ui.c.yellow : Ui.c.bright_foreground
            }
            Row {  // the beats left before the hand moves, one pip each
                objectName: "movePips"
                Layout.preferredHeight: Math.max(5, Ui.dp(8))
                spacing: Ui.gapXs
                opacity: hw.moveIn > 0 ? 1 : 0
                Repeater {
                    model: 8
                    Rectangle { required property int index
                                width: Math.max(12, Ui.dp(22)); height: Math.max(5, Ui.dp(8)); radius: height / 2
                                visible: index < Math.min(8, hw.moveIn); color: Ui.c.yellow }
                }
            }
        }
        ColumnLayout {  // what the last note was: the words, not just a colour
            Layout.fillWidth: true; Layout.fillHeight: true; Layout.preferredWidth: 5; Layout.minimumWidth: 0
            spacing: 0
            UiStageText {
                id: callout
                Layout.minimumWidth: 0
                objectName: "callout"
                Layout.fillWidth: true; Layout.preferredWidth: 1; Layout.fillHeight: true; Layout.preferredHeight: 1
                max: Ui.stage; min: Ui.label; fitHeight: true
                property bool fresh: false
                text: hw.waiting && hw.nextWanted ? "Play " + hw.nextWanted
                      : !hw.lastCall ? (hw.feed ? "" : "no live listening yet")
                      : hw.lastCall.verdict === "hit" ? "Hit"
                      : hw.lastCall.verdict === "early" ? "Early " + Math.abs(Math.round(hw.lastCall.dt || 0)) + " ms"
                      : hw.lastCall.verdict === "late" ? "Late " + Math.abs(Math.round(hw.lastCall.dt || 0)) + " ms"
                      : hw.lastCall.verdict === "wrong" ? (hw.lastCall.played ? "Played " + hw.lastCall.played + ", wanted " + hw.lastCall.f : "Wrong note, wanted " + hw.lastCall.f)
                      : "Missed " + hw.lastCall.f + " on " + hw.names[hw.lastCall.s - 1]
                color: hw.waiting ? Ui.c.cyan : !hw.lastCall ? Ui.c.dark_foreground : hw.callHue[hw.lastCall.verdict] || Ui.c.foreground
                opacity: fresh || hw.waiting ? 1 : 0.8
                Behavior on opacity { enabled: hw.moves; NumberAnimation { duration: 400 } }
                Timer { id: calloutTimer; interval: 1400; onTriggered: callout.fresh = false }
                Connections { target: hw; function onStampChanged() { callout.fresh = true; calloutTimer.restart() } }
            }
        }
        RowLayout {  // the streak: the number, big, and what it counts beside it
            Layout.fillHeight: true; Layout.preferredWidth: Math.round(Ui.stage * 2.7); Layout.maximumWidth: Math.round(Ui.stage * 2.7)
            Layout.minimumWidth: Ui.label * 5
            spacing: Ui.gapS
            UiIcon { visible: !hw.game && hw.hudH < Ui.label * 3; name: "flame"; size: Ui.title; color: hw.tierHues[hw.tier] }  // no room for "in a row"
            UiStageText {
                id: streakText
                objectName: "streak"
                Layout.fillWidth: true; Layout.preferredWidth: 1; Layout.fillHeight: true; Layout.preferredHeight: 1
                Layout.maximumWidth: hw.hudH >= Ui.label * 3 ? Math.ceil(ink * 1.02) + 2 : -1
                readonly property real ink: String(text).length * 0.62 * Math.min(max, height)
                max: Ui.stage; min: Ui.label; fitHeight: true
                readonly property int n: hw.streakNow
                text: String(n)
                Accessible.name: n + " notes in a row"
                color: hw.tierHues[hw.tier]
                transformOrigin: Item.Left
                property int milestone: [10, 25, 50, 100, 200].filter(m => streakText.n >= m).length
                property int milestoneSeen: 0
                onMilestoneChanged: { if (milestone > milestoneSeen && hw.moves) pop.restart(); milestoneSeen = milestone }
                SequentialAnimation { id: pop
                    NumberAnimation { target: streakText; property: "scale"; to: 1.25; duration: Fx.tap; easing.type: Fx.out }
                    NumberAnimation { target: streakText; property: "scale"; to: 1; duration: Fx.swap; easing.type: Fx.pop } }
            }
            UiText { visible: !hw.game && hw.hudH >= Ui.label * 3; role: "label"; elide: Text.ElideNone; color: Ui.c.light_foreground; text: "in a\nrow" }  // GIG says it in its own line
            Item { Layout.fillWidth: true; Layout.preferredWidth: 0 }
        }
        ColumnLayout {  // accuracy, live, with a meter
            visible: !hw.game
            Layout.fillHeight: true; Layout.preferredWidth: Math.round(Ui.stage * 3.2); Layout.maximumWidth: Math.round(Ui.stage * 3.2)
            Layout.minimumWidth: Ui.label * 6
            spacing: Math.max(2, Ui.gapXs / 2)
            UiText { Layout.fillWidth: true; role: "label"; color: Ui.c.dark_foreground; visible: hw.hudH >= Ui.label * 3
                     text: hw.hasStats || !hw.last ? "accuracy" : "last pass" }
            UiStageText {
                objectName: "accuracy"
                Layout.fillWidth: true; Layout.preferredWidth: 1; Layout.fillHeight: true; Layout.preferredHeight: 1
                max: Ui.stage; min: Ui.label; fitHeight: true
                readonly property real pct: hw.hasStats ? Number(hw.stats.accuracy_pct) : hw.last ? hw.last.accuracy : -1
                text: pct < 0 ? "— %" : Math.round(pct) + " %"
                tone: pct < 0 ? "" : pct >= 90 ? "good" : pct >= 70 ? "warn" : "bad"
            }
            Rectangle {  // the meter: the share right, 90 % marked
                Layout.fillWidth: true
                Layout.preferredHeight: Math.max(4, Ui.dp(6))
                radius: height / 2
                color: Ui.c.selection
                Rectangle {
                    readonly property real pct: hw.hasStats ? Number(hw.stats.accuracy_pct) : hw.last ? hw.last.accuracy : 0
                    width: parent.width * Math.max(0, Math.min(1, pct / 100)); height: parent.height; radius: parent.radius
                    color: pct >= 90 ? Ui.c.green : pct >= 70 ? Ui.c.yellow : Ui.c.red
                    Behavior on width { enabled: hw.moves; NumberAnimation { duration: 180 } }
                }
                Rectangle { x: parent.width * 0.9 - width / 2; width: Math.max(2, Ui.line * 2); height: parent.height * 2; y: -parent.height / 2; color: Ui.c.bright_foreground; opacity: 0.6 }
            }
        }
    }

    // ---------------------------------------------------------------- the chips: level, wait, the Section's state
    Loader {  // GIG's header line, where the chips sit
        objectName: "gameBar"
        anchors { left: parent.left; right: parent.right; verticalCenter: chips.verticalCenter }
        height: hw.ribbonH
        active: hw.gameBar !== null
        sourceComponent: hw.gameBar
    }
    Row {
        id: chips
        readonly property bool own: hw.gameBar === null  // GIG's bar stands in for the chips
        anchors { left: parent.left; top: hud.bottom; topMargin: Math.max(2, Ui.gapXs / 2) }
        height: hw.ribbonH
        spacing: Ui.gapS
        visible: hw.height >= Ui.dp(260) || hw.gameBar !== null
        UiChip {  // an auto-transcribed tab is a guess (notes.py, D61): said, so a wrong note isn't blamed on the owner
            objectName: "guessedChip"
            anchors.verticalCenter: parent.verticalCenter
            visible: chips.own && !!hw.v.guessed
            text: "Guessed tab"
            tone: "warn"; filled: true; size: "s"
        }
        UiChip {
            anchors.verticalCenter: parent.verticalCenter
            visible: chips.own && !!hw.v.tuning && hw.v.tuning !== "B E A D G B E"  // another tuning than the owner's: worth saying
            text: "Tuned " + (hw.v.tuning || "")
            tone: "neutral"; size: "s"
        }
        UiChip {  // the level: the notes asked for at it, of the Section's (the rest faint, not judged)
            objectName: "levelChip"
            anchors.verticalCenter: parent.verticalCenter
            visible: chips.own && (hw.v.maxLevel || 0) > 1
            text: "Level " + (hw.v.level || 1) + ": " + (hw.v.required || 0) + " of " + ((hw.v.required || 0) + (hw.v.ghosts || 0)) + " notes"
            tone: "neutral"; outlined: false; size: "s"
        }
        UiChip {
            anchors.verticalCenter: parent.verticalCenter
            visible: chips.own && !!hw.model && !!hw.model.wait
            text: "The record waits for you"
            tone: "info"; filled: hw.waiting; size: "s"
        }
        UiChip {
            anchors.verticalCenter: parent.verticalCenter
            visible: chips.own && !!hw.v.loop_bars
            text: hw.v.loop_bars ? (hw.v.loop_bars[0] === hw.v.loop_bars[1] ? "Loop: bar " + (hw.v.loop_bars[0] + 1) : "Loop: bars " + (hw.v.loop_bars[0] + 1) + "–" + (hw.v.loop_bars[1] + 1)) : ""
            tone: "info"; size: "s"
        }
    }
    Row {  // the hands' controls (the pedal's are on the foot strip): level and wait, at the laptop
        anchors { right: parent.right; verticalCenter: chips.verticalCenter }
        spacing: Ui.gapXs
        visible: chips.visible && hw.width >= Ui.dp(700) && hw.controls
        UiButton { objectName: "highwayHome"; visible: hw.homeButton && (!Ui.short || Ui.width >= 1100); size: "s"; icon: "back"; text: "Home"; hint: Ui.level >= 2 ? "Esc" : ""
                   Accessible.name: "Back to Learn"; onClicked: hw.close() }
        // with the tools row there, the level and WAIT are under its MORE; a short window has them here
        UiButton { visible: !hw.toolsFit && (hw.v.maxLevel || 0) > 1; size: "s"; text: "Fewer notes"; Accessible.name: "Fewer notes (level down)"
                   enabled: (hw.v.level || 1) > 1; onClicked: hw.model.setLevel((hw.v.level || 1) - 1) }
        UiButton { visible: !hw.toolsFit && (hw.v.maxLevel || 0) > 1; size: "s"; text: "More notes"; Accessible.name: "More notes (level up)"
                   enabled: (hw.v.level || 1) < hw.v.maxLevel; onClicked: hw.model.setLevel((hw.v.level || 1) + 1) }
        UiButton { visible: !hw.toolsFit; size: "s"; text: "Wait for me"; checked: !!hw.model && !!hw.model.wait; tone: "info"
                   Accessible.name: "Wait mode: the record waits for each note"
                   onClicked: hw.model.setWait(!hw.model.wait) }
        UiButton { visible: !hw.toolsFit && !!hw.met && hw.width >= Ui.dp(1000); size: "s"; icon: "metronome"; text: "Metronome"; tone: "warn"; checked: !!hw.met && hw.met.on
                   onClicked: hw.met.toggle() }
        UiButton { size: "s"; text: "Tab"; onClicked: hw.openPanel("tab") }
    }

    // ---------------------------------------------------------------- the highway
    Item {
        id: road
        anchors { left: parent.left; right: parent.right; top: chips.visible ? chips.bottom : hud.bottom
                  bottom: metError.visible ? metError.top : tools.visible ? tools.top : parent.bottom; bottomMargin: tools.visible || metError.visible ? Ui.gapXs : 0
                  topMargin: Math.max(2, Ui.gapXs / 2) }

        Rectangle {  // the road's bed
            anchors.fill: parent
            radius: Ui.radiusM
            color: Ui.c.darker_background
            border.width: hw.tier > 0 ? 2 * Ui.line : 0
            border.color: Qt.alpha(hw.tierHue, 0.7)
        }
        Item {  // the streak's light, from the stage's top and bottom edges in; the notes' middle stays dark
            id: light
            objectName: "stageLight"
            anchors { fill: parent; margins: 2 * Ui.line }
            property real flare: 0
            opacity: hw.tier === 0 ? 0 : 0.45 + 0.1 * hw.tier + flare
            visible: opacity > 0
            Behavior on opacity { enabled: hw.moves && !lightUp.running; NumberAnimation { duration: Fx.swap; easing.type: Fx.out } }
            Repeater {
                model: 2
                Rectangle {
                    required property int index
                    width: light.width; height: Math.round(light.height * 0.16)
                    y: index ? light.height - height : 0
                    radius: Ui.radiusM
                    gradient: Gradient {
                        GradientStop { position: index ? 1 : 0; color: Qt.alpha(hw.tierHue, 0.30) }
                        GradientStop { position: index ? 0 : 1; color: Qt.alpha(hw.tierHue, 0) }
                    }
                }
            }
            SequentialAnimation { id: lightUp
                NumberAnimation { target: light; property: "flare"; to: 0.6; duration: Fx.quick; easing.type: Fx.out }
                NumberAnimation { target: light; property: "flare"; to: 0; duration: Fx.show; easing.type: Fx.out } }
        }

        // the position ribbon: where the hand sits, as boxes along the time line
        Item {
            id: ribbon
            anchors { left: parent.left; right: parent.right; top: parent.top; leftMargin: hw.namesW }
            height: hw.ribbonH
            clip: true
            Item {
                x: hw.hitX - hw.namesW - (hw.now - hw.t0) * hw.pps
                property var audit: ["clipped"]  // scrolled by the song: what sits at its edges is half in view on purpose
                Repeater {  // the hand's boxes
                    model: hw.handsAll
                    Rectangle {
                        required property var modelData
                        readonly property real w: Math.max(2, (modelData.t1 - modelData.t0) * hw.pps - Ui.gapXs)
                        x: (modelData.t0 - hw.t0) * hw.pps + Ui.gapXs
                        y: Math.round(ribbon.height * 0.12)
                        width: Math.max(2, w - Ui.gapXs); height: Math.round(ribbon.height * 0.76)
                        radius: height / 2
                        readonly property bool coming: !!hw.handNext && hw.handNext.t0 === modelData.t0  // the move ahead: lit
                        color: Qt.alpha(Ui.c.yellow, coming ? 0.34 : 0.10)
                        border.width: Ui.line; border.color: Qt.alpha(Ui.c.yellow, coming ? 1 : 0.45)
                        UiText {  // at the box's start: it comes in ahead of the line, a hint of where the hand goes
                            anchors { left: parent.left; leftMargin: Ui.gapS; verticalCenter: parent.verticalCenter }
                            visible: implicitWidth + 2 * Ui.gapS <= parent.width && !(edgeHand.visible && hw.handNow.t0 === modelData.t0)
                            role: "label"; elide: Text.ElideNone
                            font.pixelSize: Math.max(Ui.minFont, Math.round(parent.height * 0.7))
                            text: modelData.lo === modelData.hi ? modelData.lo : modelData.lo + "–" + modelData.hi
                            color: Ui.c.yellow
                        }
                    }
                }
            }
        }

        UiText {  // the box the hand is in began off the left edge: its frets, held at the edge
            id: edgeHand
            visible: !!hw.handNow && (hw.handNow.t0 - hw.now) * hw.pps + hw.hitX < hw.namesW
            x: hw.namesW + Ui.gapS; y: ribbon.y + (ribbon.height - height) / 2
            width: Math.max(implicitWidth, 1)
            role: "label"; elide: Text.ElideNone
            font.pixelSize: Math.max(Ui.minFont, Math.round(ribbon.height * 0.53))
            text: hw.frets(hw.handNow)
            color: Ui.c.yellow
        }

        // the bar numbers, under the lanes at each bar line
        Item {
            id: barRow
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom; leftMargin: hw.namesW }
            height: hw.ribbonH
            clip: true
            Item {
                x: hw.hitX - hw.namesW - (hw.now - hw.t0) * hw.pps
                property var audit: ["clipped"]  // scrolled by the song
                Repeater {  // a bar's number over its line
                    model: hw.v.barLines || []
                    UiText {
                        required property var modelData
                        x: (modelData.t - hw.t0) * hw.pps + Ui.gapXs
                        width: Math.max(implicitWidth, 1)
                        y: (barRow.height - height) / 2
                        role: "label"; elide: Text.ElideNone
                        font.pixelSize: Math.max(Ui.minFont, Math.round(barRow.height * 0.62))
                        text: modelData.n
                        color: Ui.c.light_foreground
                    }
                }
                Repeater {  // a new chord's name under it, seen as soon as it comes on
                    model: chordModel
                    UiText {
                        objectName: "chordName"
                        required property real t
                        required property string name
                        required property bool fresh
                        required property bool onBar
                        required property bool req
                        required property real clear  // seconds to the next name: one that would run into it isn't shown
                        visible: fresh && name !== "" && clear * hw.pps > implicitWidth * 1.6 + 2 * Ui.gapS + (onBar ? barRow.height * 1.5 : 0)
                        // beside the bar's number when it starts the bar, else under its gems
                        x: (t - hw.t0) * hw.pps + (onBar ? Ui.gapXs + barRow.height * 1.5 : -width / 2)
                        width: Math.max(implicitWidth, 1)
                        y: (barRow.height - height) / 2
                        role: "label"; elide: Text.ElideNone; font.bold: true
                        font.pixelSize: Math.max(Ui.minFont, Math.round(barRow.height * 0.78))
                        text: name
                        color: Ui.c.bright_foreground
                        opacity: req ? 1 : 0.5
                    }
                }
            }
        }

        UiText {  // a short window hides the chips: the guess is still said, in the names column's corner
            visible: !!hw.v.guessed && !chips.visible
            anchors { left: parent.left; top: parent.top; leftMargin: Ui.gapXs }
            width: Math.max(implicitWidth, 1); height: hw.ribbonH
            verticalAlignment: Text.AlignVCenter
            role: "label"; elide: Text.ElideNone; tone: "warn"
            text: "AUTO"
        }
        Item {
            id: lanes
            anchors { left: parent.left; right: parent.right; top: ribbon.bottom; bottom: barRow.top }

            Repeater {  // the strings, thin to thick, in NOTES' colours
                model: hw.strings
                Rectangle {
                    required property int index
                    x: hw.namesW; width: lanes.width - hw.namesW
                    y: hw.laneY(index + 1) - height / 2
                    height: Math.max(1, Math.round(hw.gauge[index] * Ui.scale))
                    color: Qt.alpha(hw.hues[index], 0.30)
                }
            }
            Repeater {  // the string names
                model: hw.strings
                UiText {
                    required property int index
                    x: Ui.gapXs; width: hw.namesW - Ui.gapS
                    y: hw.laneY(index + 1) - height / 2
                    horizontalAlignment: Text.AlignHCenter
                    role: "label"; elide: Text.ElideNone
                    font.pixelSize: hw.namePx
                    text: hw.names[index]
                    color: hw.hues[index]
                }
            }

            // the line: where a note is played. Under the gems, so it never crosses a number; a note lights its string there
            Rectangle {
                x: hw.namesW; width: hw.hitX - hw.namesW; height: lanes.height
                color: Qt.alpha(Ui.c.background, 0.55)  // the past, a shade back
            }
            Rectangle {  // the beat: a glow either side of the line that goes out before the next one
                id: beatGlow
                objectName: "beatGlow"
                width: Math.round(hw.gemW * 1.5); height: lanes.height
                x: hw.hitX - width / 2
                opacity: 0
                visible: opacity > 0
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: Qt.alpha(Ui.c.bright_foreground, 0) }
                    GradientStop { position: 0.5; color: Qt.alpha(Ui.c.bright_foreground, 0.55) }
                    GradientStop { position: 1; color: Qt.alpha(Ui.c.bright_foreground, 0) }
                }
                NumberAnimation on opacity { id: linePulse; running: false; to: 0; duration: Fx.swap; easing.type: Fx.out }
            }
            Rectangle {
                id: line
                x: hw.hitX - width / 2
                width: Math.max(3, 3 * Ui.line); height: lanes.height
                color: Ui.c.bright_foreground
                opacity: 0.85
            }
            Repeater {  // where the line meets each string
                model: hw.strings
                Rectangle {
                    required property int index
                    width: Math.max(8, Math.round(hw.laneH * 0.13)); height: width; radius: width / 2
                    x: hw.hitX - width / 2; y: hw.laneY(index + 1) - height / 2
                    color: hw.hues[index]
                }
            }
            // a note played right answers here. Under the gems: light never crosses a number
            Repeater {
                id: targets
                model: hw.strings
                Item {
                    id: target
                    required property int index
                    x: hw.hitX; y: hw.laneY(index + 1)
                    readonly property color hue: hw.hues[index]
                    property real holdTo: -1e9     // a held note played right: when its tail ends
                    readonly property bool holding: holdTo > hw.now   // (compared a frame, but it changes twice a note)
                    function flash(kind) {
                        ringFlash.color = hw.markHue[kind] || Ui.c.green
                        if (!hw.moves) { still.restart(); return }
                        burst.restart()
                        sparks.burst(x, y, hue, kind === "hit" ? 7 : 4)
                    }
                    Rectangle {  // its string lights up where it was played
                        id: stringGlow
                        x: -hw.gemW * 1.5; y: -height / 2
                        width: hw.gemW * 7; height: Math.round(hw.laneH * 0.34)
                        opacity: 0; visible: opacity > 0
                        gradient: Gradient {
                            orientation: Gradient.Horizontal
                            GradientStop { position: 0; color: Qt.alpha(target.hue, 0) }
                            GradientStop { position: 0.22; color: Qt.alpha(target.hue, 0.6) }
                            GradientStop { position: 1; color: Qt.alpha(target.hue, 0) }
                        }
                    }
                    Loader {  // a held note, burning down to its end (the tab's length: what's judged is its start)
                        active: target.holding
                        sourceComponent: Item {
                            objectName: "holdBurn"
                            Rectangle {
                                y: -height / 2
                                width: Math.max(0, (target.holdTo - hw.now) * hw.pps); height: Math.max(6, Math.round(hw.gemTall * 0.3)); radius: height / 2
                                color: target.hue
                            }
                            Rectangle {  // the ember, on the line
                                width: Math.round(hw.gemTall * 0.44); height: width; radius: width / 2
                                x: -width / 2; y: -height / 2
                                color: Ui.c.bright_foreground
                                border.width: Math.max(2, Math.round(width * 0.18)); border.color: target.hue
                            }
                        }
                    }
                    Rectangle {
                        id: ringFlash
                        x: -width / 2; y: -height / 2
                        width: hw.gemW * 1.12; height: hw.gemTall * 1.12; radius: Math.min(width, height) * 0.3
                        color: "#009E73"
                        opacity: 0
                    }
                    ParallelAnimation {
                        id: burst
                        NumberAnimation { target: ringFlash; property: "opacity"; from: 0.85; to: 0; duration: 320; easing.type: Easing.OutCubic }
                        NumberAnimation { target: ringFlash; property: "scale"; from: 1; to: 1.7; duration: 320; easing.type: Easing.OutCubic }
                        NumberAnimation { target: stringGlow; property: "opacity"; from: 1; to: 0; duration: Fx.swap; easing.type: Fx.out }
                    }
                    SequentialAnimation {  // reduced motion: a still flash, no growth
                        id: still
                        PropertyAction { target: ringFlash; property: "scale"; value: 1 }
                        PropertyAction { target: ringFlash; property: "opacity"; value: 0.6 }
                        PauseAnimation { duration: 200 }
                        PropertyAction { target: ringFlash; property: "opacity"; value: 0 }
                    }
                }
            }
            Item {  // the moving part: everything at its song time, the strip slides under the line
                id: tape
                x: hw.namesW; width: lanes.width - hw.namesW; height: lanes.height
                clip: true
                Item {
                    id: strip
                    property var audit: ["clipped", "overlap"]  // scrolled by code; a chord's digits sit close by design
                    x: hw.hitX - hw.namesW - (hw.now - hw.t0) * hw.pps
                    height: tape.height

                    Rectangle {  // the loop
                        visible: !!hw.v.loop
                        x: visible ? (hw.v.loop[0] - hw.t0) * hw.pps : 0
                        width: visible ? (hw.v.loop[1] - hw.v.loop[0]) * hw.pps : 0
                        height: tape.height
                        color: Qt.alpha(Ui.c.cyan, 0.05)
                    }
                    Repeater {  // the bars: every other one a shade lighter, so a bar is seen as a block
                        model: hw.v.barLines || []
                        Rectangle {
                            required property var modelData
                            required property int index
                            readonly property var after: (hw.v.barLines || [])[index + 1]
                            visible: index % 2 === 1
                            x: (modelData.t - hw.t0) * hw.pps
                            width: ((after ? after.t : hw.v.to || modelData.t) - modelData.t) * hw.pps; height: tape.height
                            color: Qt.alpha(Ui.c.foreground, 0.045)
                        }
                    }
                    Repeater {  // the beats: a line through every string, so a note is seen on it or off it
                        model: hw.v.beats || []
                        Rectangle {
                            required property var modelData
                            x: (modelData - hw.t0) * hw.pps - width / 2
                            width: Math.max(1, Ui.line); height: tape.height
                            color: Qt.alpha(Ui.c.foreground, 0.16)
                        }
                    }
                    Repeater {  // the bar lines
                        model: hw.v.barLines || []
                        Rectangle {
                            required property var modelData
                            x: (modelData.t - hw.t0) * hw.pps - width / 2
                            width: Math.max(3, 3 * Ui.line); height: tape.height
                            color: Qt.alpha(Ui.c.foreground, 0.5)
                        }
                    }
                    Repeater {  // a chord's bracket: its notes read as one shape
                        model: chordModel
                        Rectangle {
                            required property real t
                            required property int lo
                            required property int hi
                            required property bool req
                            readonly property bool next: req && Math.abs(t - hw.nextT) < 0.035  // this one now
                            x: (t - hw.t0) * hw.pps - width / 2
                            y: hw.laneY(lo) - hw.gemH * 0.62
                            width: Math.round(hw.gemH * 0.5); height: hw.laneY(hi) - hw.laneY(lo) + hw.gemH * 1.24
                            radius: width / 2
                            color: Qt.alpha(Ui.c.bright_foreground, next ? 0.30 : req ? 0.14 : 0.04)
                            border.width: Math.max(1, Ui.line); border.color: Qt.alpha(Ui.c.bright_foreground, next ? 0.9 : req ? 0.45 : 0.15)
                        }
                    }
                    Repeater {  // the gems
                        model: gems
                        Gem {}
                    }
                }
            }

            FxBurst { id: sparks; anchors.fill: parent; most: 60 }

            UiText {  // nothing to draw: why, in words
                anchors.centerIn: parent
                width: parent.width * 0.8
                visible: hw.gemsAll.length === 0
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap; maximumLineCount: 3
                role: "title"
                text: hw.v.status || (hw.model ? "No notes in this Section" : "The note highway needs the highway bridge")
                color: Ui.c.foreground
            }
        }

    }

    // ---------------------------------------------------------------- the tools: speed, zoom, the metronome
    component Step: Row {  // − value +
        id: step
        property string label: ""
        property string value: ""
        property string less: ""
        property string more: ""
        property bool canLess: true
        property bool canMore: true
        property string widest: value
        signal moved(int d)
        spacing: Ui.gapXs
        UiText { visible: hw.width >= Ui.dp(980); width: Math.max(1, implicitWidth); height: Ui.touch; verticalAlignment: Text.AlignVCenter
                 role: "label"; elide: Text.ElideNone; color: Ui.c.light_foreground; text: step.label; rightPadding: Ui.gapXs }
        UiButton { text: "−"; enabled: step.canLess; Accessible.name: step.less; onClicked: step.moved(-1) }
        Item {
            width: wide.width; height: Ui.touch
            TextMetrics { id: wide; font: val.font; text: step.widest }
            UiText { id: val; anchors.centerIn: parent; width: Math.max(1, implicitWidth); role: "bodyLarge"; elide: Text.ElideNone
                     font.bold: true; color: Ui.c.bright_foreground; text: step.value }
        }
        UiButton { text: "+"; enabled: step.canMore; Accessible.name: step.more; onClicked: step.moved(1) }
    }
    readonly property bool toolsFit: height >= Ui.dp(400) && width >= Ui.dp(620)
    property bool toolsMore: false   // the row's second page: what's set once in a while
    UiText {  // why there's no click: said where the metronome is
        id: metError
        objectName: "metronomeError"
        visible: !!hw.met && hw.met.on && !!hw.met.error && !hw.cardOpen
        anchors { left: parent.left; right: parent.right; bottom: tools.visible ? tools.top : parent.bottom; bottomMargin: tools.visible ? Ui.gapXs : 0 }
        horizontalAlignment: Text.AlignHCenter
        role: "body"; tone: "warn"; font.bold: true
        text: hw.met ? hw.met.error : ""
    }
    Row {
        id: tools
        objectName: "highwayTools"
        visible: hw.toolsFit && !hw.cardOpen
        anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom }
        spacing: hw.width >= Ui.dp(980) ? Ui.gapL : hw.width >= Ui.dp(760) ? Ui.gapM : Ui.gapS
        Step {
            objectName: "speedStep"
            visible: !hw.toolsMore
            label: "Speed"; value: Math.round(hw.speed * 100) + " %"; widest: "100 %"
            less: "Slower"; more: "Faster"
            canLess: hw.speed > 0.505; canMore: hw.speed < 1.195
            onMoved: d => hw.model.nudgeSpeed(d)
        }
        Step {
            objectName: "zoomStep"
            visible: !hw.toolsMore
            label: "Show"; value: hw.barsWord(hw.barsShown) + (hw.barsShown > 1 ? " bars" : " bar"); widest: "1½ bars"
            less: "Zoom in: fewer bars"; more: "Zoom out: more bars"
            canLess: hw.barsShown > hw.barSteps[0]; canMore: hw.barsShown < hw.barSteps[hw.barSteps.length - 1]
            onMoved: d => hw.zoomBy(d)
        }
        UiButton {
            objectName: "metronomeButton"
            visible: !!hw.met && !hw.toolsMore
            tone: "warn"; checked: !!hw.met && hw.met.on
            text: (hw.width >= Ui.dp(820) ? "Metronome " : "") + (hw.bpm > 0 ? hw.bpm + " bpm" : hw.width >= Ui.dp(820) ? "" : "Click")
            Accessible.name: "Metronome, " + hw.bpm + " beats per minute"
            onClicked: hw.met.toggle()
        }
        // ---- the second page: how many notes, WAIT, the metronome's sound and level
        Step {
            objectName: "levelStep"
            visible: hw.toolsMore && hw.controls && (hw.v.maxLevel || 0) > 1
            label: "Notes"; value: "Level " + (hw.v.level || 1) + " of " + (hw.v.maxLevel || 1)
            less: "Fewer notes (level down)"; more: "More notes (level up)"
            canLess: (hw.v.level || 1) > 1; canMore: (hw.v.level || 1) < (hw.v.maxLevel || 1)
            onMoved: d => hw.model.setLevel((hw.v.level || 1) + d)
        }
        UiButton {
            objectName: "waitButton"
            visible: hw.toolsMore && hw.controls
            text: hw.width >= Ui.dp(820) ? "Wait for me" : "Wait"; checked: !!hw.model && !!hw.model.wait; tone: "info"
            Accessible.name: "Wait mode: the record waits for each note"
            onClicked: hw.model.setWait(!hw.model.wait)
        }
        UiButton {  // its sound, one press to the next
            objectName: "metronomeSound"
            visible: !!hw.met && hw.toolsMore
            readonly property var all: hw.met ? hw.met.sounds : []
            readonly property int at: all.findIndex(x => x.key === hw.met.sound)
            text: (hw.width >= Ui.dp(980) ? "Metronome: " : "") + (at >= 0 ? all[at].word : "")
            tone: "warn"
            Accessible.name: "Metronome sound: " + (at >= 0 ? all[at].word : "") + ". Press for the next one"
            onClicked: hw.met.setSound(all[(at + 1) % all.length].key)
        }
        Step {
            objectName: "metronomeLevel"
            visible: !!hw.met && hw.toolsMore
            label: "Its volume"; value: hw.met ? String(hw.met.level) : ""
            less: "Metronome quieter"; more: "Metronome louder"
            canLess: !!hw.met && hw.met.level > 1; canMore: !!hw.met && hw.met.level < hw.met.levels
            onMoved: d => hw.met.setLevel(hw.met.level + d)
        }
        UiButton {
            objectName: "toolsMore"
            visible: hw.controls || !!hw.met
            text: hw.toolsMore ? "Done" : "More"; checked: hw.toolsMore
            Accessible.name: hw.toolsMore ? "Back to speed and zoom" : "More: how many notes, wait mode, the metronome's sound and level"
            onClicked: hw.toolsMore = !hw.toolsMore
        }
    }
    Shortcut { sequence: "-"; enabled: hw.visible; onActivated: hw.zoomBy(1) }
    Shortcut { sequences: ["=", "+"]; enabled: hw.visible; onActivated: hw.zoomBy(-1) }
    Shortcut { sequence: ","; enabled: hw.visible && !!hw.model; onActivated: hw.model.nudgeSpeed(-1) }
    Shortcut { sequence: "."; enabled: hw.visible && !!hw.model; onActivated: hw.model.nudgeSpeed(1) }
    Shortcut { sequence: "M"; enabled: hw.visible && !!hw.met; onActivated: hw.met.toggle() }
    WheelHandler {  // the wheel or two fingers over the lanes: up is closer
        parent: road
        acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
        property real sum: 0
        onWheel: e => {
            sum += e.angleDelta.y
            if (Math.abs(sum) >= 120) { hw.zoomBy(sum > 0 ? -1 : 1); sum = 0 }
        }
    }
    PinchHandler {
        parent: road; target: null
        property real from: 1
        onActiveChanged: from = 1
        onActiveScaleChanged: {
            if (activeScale > from * 1.3) { hw.zoomBy(-1); from = activeScale }
            else if (activeScale < from / 1.3) { hw.zoomBy(1); from = activeScale }
        }
    }

    // the card: over the lanes when they hold it, else over the whole view (a short window)
    ResultsCard {
        id: card
        objectName: "resultsCard"
        visible: hw.cardOpen
        readonly property bool inRoad: road.height >= Math.min(implicitHeight, Ui.dp(330))
        maxH: inRoad ? road.height - 2 * Ui.gapXs : hw.height
        x: (hw.width - width) / 2
        y: inRoad ? road.y + (road.height - height) / 2 : (hw.height - height) / 2
        width: Math.min(hw.width - 2 * Ui.gapS, Math.max(Ui.dp(560), hw.width * 0.72))
        height: Math.min(maxH, implicitHeight)
        r: hw.model && hw.model.results ? hw.model.results : ({})
        levels: (hw.v.maxLevel || 0) > 1
        guessed: !!hw.v.guessed
        reducedMotion: hw.reducedMotion
        onAct: (kind, arg) => { if (hw.model) hw.model.nextStep(kind, arg); hw.cardOpen = false }
        onDismiss: { if (hw.model) hw.model.dismissResults(); hw.cardOpen = false }
    }

    // the next note the record waits for (wait mode), read at the same 4 Hz as the hand
    readonly property string nextWanted: {
        if (!waiting) return ""
        for (let i = gLo; i < gHi; i++) {
            const g = gemsAll[i]
            if (g.req && g.t >= now - 0.05 && !verdicts[i]) return g.f + " on " + names[g.s - 1] + (g.ch >= 0 ? " (chord)" : "")
        }
        return ""
    }

    // ---------------------------------------------------------------- one gem
    component Gem: Item {
        id: g
        required property int gi
        required property real t
        required property real d
        required property int s
        required property int f
        required property string tech
        required property bool req
        required property bool rep
        required property real room
        required property string vd
        required property real dt
        readonly property color hue: hw.hues[s - 1]
        readonly property bool next: req && !vd && Math.abs(t - hw.nextT) < 0.012   // play this one now
        readonly property bool past: !!vd || t < hw.nextT - 0.012 && t < hw.now
        // solid: a note to play. Outlined: the same fret again (its number stays, smaller), or one this level leaves out
        readonly property bool solid: req && !rep && !vd
        readonly property int digits: String(f).length
        readonly property real k: rep || !req ? 0.74 : 1
        readonly property real fit: Math.max(digits * 0.62 * Ui.minFont + 4, Math.min(hw.gemW, room * hw.ppsAim * 0.94))
        readonly property bool dot: rep && room * hw.ppsAim < digits * 0.62 * Ui.minFont + 4   // no room for its number
        readonly property real h: dot ? Math.max(6, Math.round(hw.gemH * 0.2)) : Math.round(Math.max(hw.gemTall * k, Math.ceil(Ui.minFont * 1.45)))
        readonly property real w: dot ? Math.max(4, Math.min(h, room * hw.ppsAim * 0.7)) : Math.round(Math.max(digits * 0.62 * Ui.minFont + 4, fit * (rep || !req ? 0.84 : 1)))
        readonly property color mark: vd ? hw.markHue[vd] : "transparent"
        readonly property color ink: 0.299 * hue.r + 0.587 * hue.g + 0.114 * hue.b > 0.5 ? "#0b0b10" : "#ffffff"
        x: (t - hw.t0) * hw.pps
        y: hw.laneY(s)
        z: next ? 3 : req ? 2 : 1
        opacity: vd === "miss" ? 0.3 : past ? 0.5 : req ? 1 : 0.45
        Behavior on opacity { enabled: hw.moves; NumberAnimation { duration: 260 } }

        Rectangle {  // the sustain's tail
            visible: !g.dot && g.d * hw.pps > g.w * 0.75
            x: 0; y: -height / 2
            width: g.d * hw.pps; height: Math.max(4, Math.round(hw.gemTall * 0.26)); radius: height / 2
            color: Qt.alpha(g.vd ? g.mark : g.hue, g.req ? 0.5 : 0.2)
        }
        Rectangle {  // early / late: a tick on the side it was played
            visible: g.vd === "early" || g.vd === "late"
            x: g.vd === "early" ? -g.w / 2 - width - Math.max(2, Ui.gapXs / 2) : g.w / 2 + Math.max(2, Ui.gapXs / 2)
            y: -height / 2
            width: Math.max(4, Math.round(g.h * 0.14)); height: Math.round(g.h * 0.8); radius: width / 2
            color: g.mark
        }
        Rectangle {
            id: body
            x: -g.w / 2; y: -g.h / 2 + (g.vd === "miss" && hw.moves ? g.h * 0.22 : 0)
            Behavior on y { enabled: hw.moves; NumberAnimation { duration: 260; easing.type: Easing.OutQuad } }
            width: g.w; height: g.h
            radius: g.dot ? g.w / 2 : Math.round(Math.min(g.w, g.h) * 0.24)
            color: g.dot ? (g.vd ? g.mark : g.hue) : g.solid ? g.hue
                 : Qt.tint(Ui.c.darker_background, Qt.alpha(g.vd ? g.mark : g.hue, g.vd ? 0.35 : g.req ? 0.2 : 0))
            border.width: g.dot ? 0 : g.next ? Math.max(3, Math.round(hw.gemTall * 0.07)) : g.solid ? 0 : Math.max(2, Math.round(hw.gemTall * 0.045))
            border.color: g.vd ? g.mark : g.next ? Ui.c.bright_foreground : Qt.alpha(g.hue, g.req ? 0.9 : 0.6)
            Text {
                id: digit
                objectName: "gemFret"
                anchors.centerIn: parent
                visible: !g.dot
                text: g.f
                font.family: Ui.font; font.bold: true
                font.pixelSize: hw.fretPx(g.digits, g.w, g.h)
                color: g.solid ? g.ink : g.req ? Ui.c.bright_foreground : Ui.c.foreground
            }
            Rectangle {  // wrong: a slash through it
                visible: g.vd === "wrong"
                anchors.centerIn: parent
                width: g.w * 1.12; height: Math.max(3, Math.round(g.h * 0.09)); radius: height / 2
                rotation: -38
                color: Ui.c.bright_foreground
                opacity: 0.85
            }
        }
        Rectangle {  // its technique (hammer-on h, pull-off p, bend b, slide /, vibrato ~, palm mute pm…), as tab writes it
            objectName: "gemTech"
            visible: g.tech !== "" && !g.dot && hw.gemTall >= Ui.minFont * 2
            x: g.w / 2 - width * 0.45; y: -g.h / 2 - height * 0.55
            width: Math.max(height, techText.implicitWidth + Math.max(4, height * 0.3)); height: Math.max(Ui.minFont + 4, Math.round(g.h * 0.42))
            radius: height / 2
            color: Ui.c.bright_foreground
            Text {
                id: techText
                anchors.centerIn: parent
                text: g.tech
                font.family: Ui.font; font.bold: true
                font.pixelSize: Math.max(Ui.minFont, Math.round(parent.height * 0.72))
                color: Ui.c.darker_background
            }
        }
        Rectangle {  // a hit: the ring that leaves it
            id: ring
            x: -width / 2; y: -height / 2
            width: g.w; height: g.h; radius: body.radius
            color: "transparent"
            border.width: Math.max(2, Math.round(g.h * 0.08)); border.color: hw.markHue.hit
            opacity: 0
        }
        SequentialAnimation {
            id: pulse
            ParallelAnimation {
                NumberAnimation { target: body; property: "scale"; to: 1.3; duration: 90; easing.type: Easing.OutQuad }
                NumberAnimation { target: ring; property: "opacity"; from: 0.9; to: 0.9; duration: 1 }
            }
            ParallelAnimation {
                NumberAnimation { target: body; property: "scale"; to: 1; duration: 200; easing.type: Easing.OutBack }
                NumberAnimation { target: ring; property: "scale"; from: 1; to: 1.8; duration: 300; easing.type: Easing.OutCubic }
                NumberAnimation { target: ring; property: "opacity"; to: 0; duration: 300; easing.type: Easing.OutCubic }
            }
        }
        onVdChanged: if (vd === "hit" && req && hw.moves) pulse.restart()
    }
}
