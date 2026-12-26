import QtCore
import QtQuick
import QtQuick.Dialogs
import QtQuick.Layouts

// NOTES: the current Section's guitar part as tab, laid out the way Guitar Pro prints it (D107): systems
// of 2-4 bars that wrap to the window, a staff with one line per string named in the song's tuning, fret
// numbers on the lines (knocked out of them), the rhythm under the staff (stems, beams, flags, dots,
// rests, tuplets), bar lines and numbers, time signatures, tempo marks, repeats, and the techniques above
// it (P.M. - - -, let ring, h / p, slides, bends with their amount, ~, harmonics, T). While Practice
// plays, a cursor follows the player and the current system stays in the middle; the loop is shaded.
//
// Two sources, never confused: a real tab the owner dropped in (a Guitar Pro or MusicXML file, tabs.py:
// "TAB", its tuning and durations from the file, each bar's alignment error to the record), or the
// AUTO guess transcribed from the record's guitar stem (notes.py, D61: "AUTO · guessed from the record,
// not a real tab", each bar's confidence). When the record's tuning isn't the owner's B E A D G B E the
// banner offers the two honest ways: AS RECORDED (the record's shapes, the Section pitch-shifted) or
// MY TUNING (the same pitches fingered on the seven-string).
//
// The live tab (D78) stays: after each scored pass the notes are coloured hit / early / late / wrong /
// missed (the newest pass; older ones as dots), a bar's number loops it, ♪ plays it then the record, ✓
// marks it checked by ear, and a click picks a note to correct from the keyboard (its keys in the footer).
// A note is picked by its system's one MouseArea, nearest note on the string under the pointer.
UiModal {
    id: panel
    readonly property var st: notesView ? notesView.state : ({})
    readonly property var sec: st.section || null
    readonly property var list: sec && sec.notes ? sec.notes : []
    readonly property var lastPass: sec ? sec.pass : null
    readonly property real livePos: notesView ? notesView.pos : -1
    readonly property bool live: !!sec && livePos >= sec.from - 2 && livePos <= sec.to + 2
    readonly property var score: sec && sec.score ? sec.score : null
    readonly property var sbars: score ? score.bars : []
    readonly property bool isFile: !!sec && sec.source === "file"
    readonly property int nStr: score ? score.strings : 7
    readonly property int firstStr: score ? score.first : 1
    readonly property var labels: score ? score.labels : ["e", "B", "G", "D", "A", "E", "B"]
    readonly property var tun: sec && sec.tuning ? sec.tuning : null
    readonly property var plan: sec && sec.plan ? sec.plan : null
    // a choice to make: the record is tuned off B E A D G B E (an AUTO guess on an assumed tuning has none)
    readonly property bool differs: !!tun && !!tun.labels && tun.labels.join(" ") !== "e B G D A E B" && (isFile || tun.source !== "assumed")
    property real zoom: 1.0

    // ---- sizes (D107): fret digits sized to be read from 2 m (Ui.stage), every other length from them
    // the lanes over the staff the score uses (0: markers, tempo, endings; 1: P.M., let ring; 2: T, harmonics,
    // bends, vibrato, accents): an empty one takes no room
    readonly property var lanesUsed: {
        const u = [false, false, false]
        const two = ["T", "AH", "PH", "TH", "SH", "r", "~", "acc", "tp"]
        for (const bar of sbars) {
            if ((bar.alt && bar.alt.length) || bar.marker || bar.tempo_shown || bar.close > 2) u[0] = true
            for (const b of bar.beats || []) {
                if (b.run && (b.run.pm || b.run.lr)) u[1] = true
                for (const t of b.techs || []) if (two.indexOf(t) >= 0) u[2] = true
                for (const n of b.notes || []) {
                    if ((n.bend || 0) > 0) u[2] = true
                    for (const t of n.techs || []) if (two.indexOf(t) >= 0) u[2] = true
                }
            }
        }
        return u
    }
    readonly property int nLanes: lanesUsed.filter(x => x).length
    // the system's height at a digit size f (the sizes below, worked out for any f)
    function sysHAt(f) {
        const sp = Math.max(Ui.minFont, Math.round(f * 0.5)), g = Math.round(f * 1.15)
        const lh = Math.max(sp + Ui.gapXs, Math.round(f * 0.62))
        return headH + nLanes * lh + Math.round(g * 0.45) + (nStr - 1) * g + Math.round(g * 0.6) + Math.round(f * 1.25) + sp + Ui.gapL
    }
    // the size as big as Ui.stage asks (read from 2 m), never bigger than one whole system fits the lane. With
    // room to spare the staff grows taller (up to 1.6x: string spacing, lanes, stems) and the digits a little
    // (up to 1.25x); the bars keep their width, so a line keeps its bars. Two whole systems are kept if two
    // still fit at the asked size.
    readonly property int wantPx: Math.max(Ui.minFont + 3, Math.round(Ui.stage * 0.42 * zoom))
    function largestFit(n, top) {  // the largest size <= top at which n whole systems fit the lane
        let f = top
        while (f > Ui.minFont && n * sysHAt(f) > lane.height) f--
        return f
    }
    readonly property int fitPx: {  // the vertical unit
        if (!(lane.height > 0)) return wantPx
        const top = Math.round(wantPx * 1.6)
        const two = largestFit(2, top)
        return two >= wantPx ? two : largestFit(1, top)
    }
    // past the asked size the digits grow only with the string spacing (0.9 of the unit), so a chord's digits never touch
    readonly property int fretPx: Math.min(Math.max(Ui.minFont, Math.round(fitPx * 0.95)), Math.max(wantPx, Math.round(Math.min(wantPx * 1.25, fitPx * 0.9))))
    readonly property int smallPx: Math.max(Ui.minFont, Math.round(fretPx * 0.5))
    readonly property real cell: Math.min(fretPx, wantPx) * 1.1        // one beat-weight unit, natural
    readonly property real gap: Math.round(fitPx * 1.15)               // between two strings
    readonly property real labelW: Math.round(fretPx * 1.3) + Ui.gapS
    readonly property real headH: Math.max(Ui.minTouch, Math.ceil(Ui.px(14) * 1.45))  // the bar heads: a finger tall, and the ♪ glyph
    readonly property real laneH: Math.max(smallPx + Ui.gapXs, Math.round(fitPx * 0.62))
    readonly property real staffTop: headH + nLanes * laneH + Math.round(gap * 0.45)
    readonly property real staffBottom: staffTop + (nStr - 1) * gap
    readonly property real stemTop: staffBottom + Math.round(gap * 0.6)
    readonly property real stemH: Math.round(fitPx * 1.25)
    readonly property real beamT: Math.max(2, Math.round(fretPx * 0.15))
    readonly property real sysH: stemTop + stemH + smallPx + Ui.gapL  // = sysHAt(fitPx) (smallPx from the digits: at most)
    function lineY(s) { return staffTop + (s - firstStr) * gap }
    function laneY(k) {  // 0: markers, tempo, endings; 1: P.M. and let ring; 2: T, bends, ~; 3: the staff's top lane edge
        let n = 0
        for (let i = 0; i < Math.min(k, 3); i++) if (lanesUsed[i]) n++
        return headH + n * laneH
    }

    // the weak spots (D71), in SHORTS' colours, and a pass's marks (D78), Okabe-Ito with letters too
    readonly property var weakHues: ["#0072B2", "#56B4E9", "#E69F00", "#D55E00"]
    readonly property color missHue: weakHues[3]
    readonly property var markHue: ({ "hit": "#009E73", "early": "#56B4E9", "late": "#E69F00", "wrong": "#CC79A7", "missed": "#D55E00" })
    readonly property var markLetter: ({ "hit": "", "early": "E", "late": "L", "wrong": "W", "missed": "M" })
    readonly property var restGlyph: ({ 1: "\u{1D13B}", 2: "\u{1D13C}", 4: "\u{1D13D}", 8: "\u{1D13E}", 16: "\u{1D13F}", 32: "\u{1D140}", 64: "\u{1D141}", 128: "\u{1D141}" })

    // ---- the systems: bars packed 2-4 a line to the window's width, justified (the last line keeps its natural width)
    readonly property real sysW: Math.max(120, lane.width - labelW - Ui.gapS)
    readonly property var systems: {
        const rows = []
        let cur = [], w = 0
        for (let i = 0; i < sbars.length; i++) {
            const bw = sbars[i].w * cell
            if (cur.length && (w + bw > sysW || cur.length >= 4)) { rows.push(cur); cur = []; w = 0 }
            cur.push(i); w += bw
        }
        if (cur.length) rows.push(cur)
        return rows.map((idx, k) => {
            const nat = idx.reduce((a, i) => a + sbars[i].w * cell, 0)
            const f = (k === rows.length - 1 && nat < sysW * 0.75) ? 1 : sysW / nat
            let x = labelW
            const xs = [], ws = []
            for (const i of idx) { xs.push(x); const ww = sbars[i].w * cell * f; ws.push(ww); x += ww }
            return { bars: idx, xs: xs, ws: ws, end: x }
        })
    }
    readonly property var sysOf: {  // bar -> [system, place in it]
        const m = []
        for (let k = 0; k < systems.length; k++) for (let j = 0; j < systems[k].bars.length; j++) m[systems[k].bars[j]] = [k, j]
        return m
    }
    // where a beat's fret sits in its bar (px from the bar's left): half a weight unit into its slot, like Guitar Pro
    function unitOf(bar, bw) { return bw / bar.w }
    function padOf(bar, bw) { return ((bar.ts_shown ? 1.2 : 0) + 0.3) * unitOf(bar, bw) }
    function beatX(bar, bw, beat) {
        const wn = bar.w - (bar.ts_shown ? 1.2 : 0) - 0.6
        return padOf(bar, bw) + (beat.x * wn + 0.5) * unitOf(bar, bw)
    }
    function xAt(bar, bw, t) {  // a song time inside a bar -> px from the bar's left
        const bs = bar.beats
        let px = padOf(bar, bw), pt = bar.t0
        for (let i = 0; i < bs.length; i++) {
            const bx = beatX(bar, bw, bs[i])
            if (t < bs[i].t) return pt === bs[i].t ? bx : px + (bx - px) * (t - pt) / (bs[i].t - pt)
            px = bx; pt = bs[i].t
        }
        return bar.t1 > pt ? px + (bw - px) * Math.min(1, (t - pt) / (bar.t1 - pt)) : px
    }
    function timeAt(bar, bw, x) {  // the inverse, for a double-click that adds a note
        const bs = bar.beats
        let px = padOf(bar, bw), pt = bar.t0
        for (let i = 0; i < bs.length; i++) {
            const bx = beatX(bar, bw, bs[i])
            if (x < bx) return pt + (bs[i].t - pt) * Math.max(0, (x - px) / Math.max(1, bx - px))
            px = bx; pt = bs[i].t
        }
        return pt + (bar.t1 - pt) * Math.min(1, Math.max(0, (x - px) / Math.max(1, bw - px)))
    }
    function barAtTime(t) {
        for (let i = 0; i < sbars.length; i++) if (t >= sbars[i].t0 - 1e-3 && t < sbars[i].t1) return i
        return -1
    }
    readonly property int curBar: live ? barAtTime(livePos) : -1
    readonly property int curSys: curBar >= 0 && sysOf[curBar] ? sysOf[curBar][0] : -1
    readonly property real curX: {
        if (curBar < 0 || !sysOf[curBar]) return -1
        const s = systems[sysOf[curBar][0]], j = sysOf[curBar][1]
        return s.xs[j] + xAt(sbars[curBar], s.ws[j], livePos)
    }
    onCurSysChanged: if (curSys >= 0) scrollTo(curSys, true)
    // a new size re-lays the systems: land on whole ones again (the current one, else the top one)
    onSysHChanged: resnap.restart()
    onShownSysChanged: resnap.restart()
    Timer { id: resnap; interval: 0; onTriggered: panel.scrollTo(panel.curSys >= 0 ? panel.curSys : Math.round(systemsView.contentY / Math.max(1, panel.sysH)), panel.curSys >= 0) }
    // whole systems only: the view is a whole number of systems tall and scrolls by whole systems,
    // so no system is ever cut at the panel's edge
    readonly property int shownSys: Math.max(1, Math.floor((lane.height + 0.5) / sysH))
    function scrollTo(k, centre) {  // the system k in view (centred while playing)
        const v = systemsView
        const n = shownSys, last = Math.max(0, systems.length - n)
        const top0 = Math.round(v.contentY / sysH)
        let top = centre ? k - Math.floor((n - 1) / 2) : (k < top0 ? k : k >= top0 + n ? k - n + 1 : top0)
        top = Math.max(0, Math.min(last, top))
        follow.to = top * sysH
        follow.restart()
    }
    // the scene point of a note (tests drive the panel with it) and of a time on a string
    function notePoint(id) {
        for (let i = 0; i < sbars.length; i++) {
            const bar = sbars[i]
            for (const b of bar.beats) for (const n of b.notes) if (n.id === id) {
                const [k, j] = sysOf[i], s = systems[k]
                return systemsView.mapToItem(null, s.xs[j] + beatX(bar, s.ws[j], b), k * sysH - systemsView.contentY + lineY(n.s))
            }
        }
        return null
    }
    function timePoint(t, string) {
        const i = barAtTime(t)
        if (i < 0) return null
        const [k, j] = sysOf[i], s = systems[k]
        return systemsView.mapToItem(null, s.xs[j] + xAt(sbars[i], s.ws[j], t), k * sysH - systemsView.contentY + lineY(string))
    }
    function headPoint(i) {  // a bar's number, in the scene
        const [k, j] = sysOf[i], s = systems[k]
        return systemsView.mapToItem(null, s.xs[j] + Ui.gapS + 4, k * sysH - systemsView.contentY + headH / 2)
    }

    // the note being corrected (its id), and a fret being typed
    property string selected: ""
    property string fretTyped: ""
    readonly property var selNote: {
        for (let i = 0; i < list.length; i++) if (list[i].id === selected) return list[i]
        return null
    }
    readonly property bool typing: visible && selected !== ""
    property bool tuneMenu: false
    // the banner on one line and no help line, so the tab keeps the room: a small window, or a short page
    // (LEARN's page sits between the mode bar and the foot strip, D105)
    readonly property bool compact: Ui.short || Ui.narrow || height < Ui.dp(760)

    property bool details: false  // where the tab came from, how it lies on the record, its tuning in words
    readonly property bool showDetails: details && !compact
    // D107: a tab that doesn't fit the record says so without being asked
    readonly property bool offRecord: isFile && !!sec && !!sec.align && sec.align.error_ms !== null && sec.align.error_ms !== undefined
                                      && (sec.align.found || 0) < 0.6

    title: "Tab"
    accent: Ui.c.cyan
    maxWidth: 2400
    maxHeight: 0
    scrollBody: false
    dismissOnScrim: true        // a click outside the card closes it, as before
    onCardClicked: select("")   // a click on the card drops the note being corrected
    footerText: selNote ? noteKeys() : (st.message || "")
    footerTone: selNote ? "" : "info"

    onSecChanged: if (sec && (!selNote)) { selected = "" }
    onVisibleChanged: { selected = ""; tuneMenu = false; if (visible) systemsView.contentY = 0 }

    function stringName(s) { const k = s - firstStr; return k >= 0 && k < labels.length ? labels[k] : "?" }
    function noteKeys() {  // the selected note, and the keys that correct it (shorter on a narrow window)
        const n = selNote
        const what = "Note " + (n.string ? stringName(n.string) + " string, fret " + n.fret : "") + (n.tech ? " " + n.tech : "")
        return what + (Ui.narrow
            ? ". Type a fret, ↑↓ semitone, Shift+↑↓ string, T technique, Del, L listen, V verify, Esc"
            : ". Type a fret, ↑↓ a semitone, Shift+↑↓ another string, ←→ next note, T technique, Del deletes, L listens, V verifies the bar, Ctrl+Z undoes, Esc ends")
    }
    function barOf(t) {  // Practice's bar (the loops, passes and checks count on those) at song time t
        const bs = sec ? sec.bars : []
        let k = -1
        for (let i = 0; i < bs.length; i++) if (bs[i] <= t + 0.001) k = i
        return k
    }
    function select(id) {
        selected = id
        fretTyped = ""
        if (id) editor.forceActiveFocus()
    }
    function step(dir) {  // the next or previous note in time from the selected one
        if (!list.length) return
        let k = 0
        for (let i = 0; i < list.length; i++) if (list[i].id === selected) k = i
        let j = k + dir
        while (j >= 0 && j < list.length && list[j].string <= 0) j += dir
        if (j >= 0 && j < list.length) {
            select(list[j].id)
            const b = barAtTime(list[j].t)
            if (b >= 0 && !live) scrollTo(sysOf[b][0], false)
        }
    }
    function cycleTech() {
        const ts = st.techs || [""]
        const k = ts.indexOf(selNote ? selNote.tech : "")
        notesView.setTech(selected, ts[(k + 1) % ts.length])
    }
    function fmtShift(st_) { return (st_ > 0 ? "+" : st_ < 0 ? "−" : "") + Math.abs(st_) + " st" }

    // ---- the header's tools: the Section, where it stands, the loop, what to show, the zoom
    tools: [
        UiText {
            // AUTO's tools take a row of their own; on a small window they share the title's, which elides
            width: Math.min(implicitWidth, panel.compact && !panel.isFile ? panel.card.width * 0.4 : panel.card.width - 2 * Ui.gapXl)
            elide: Text.ElideRight
            visible: !!panel.sec
            role: "bodyLarge"; font.bold: true; color: Ui.c.bright_foreground
            height: Ui.minTouch
            text: panel.sec ? panel.sec.name : ""
        },
        UiChip {
            visible: panel.live
            height: Ui.minTouch  // the pill centres itself: in line with the buttons
            text: Math.round((panel.sec ? panel.sec.speed : 0) * 100) + " % speed"
            tone: "good"; filled: true
        },
        UiChip {
            visible: !!panel.sec && panel.sec.bars.length > 0 && !panel.isFile
            readonly property int done: panel.sec ? panel.sec.verified.filter(v => v).length : 0
            height: Ui.minTouch
            text: panel.sec && panel.sec.all_verified ? "Every bar checked" : done + " of " + (panel.sec ? panel.sec.bars.length : 0) + (panel.compact ? " bars" : " bars checked")
            hue: panel.sec && panel.sec.all_verified ? panel.markHue.hit : Ui.c.dark_foreground
            filled: !!panel.sec && panel.sec.all_verified
        },
        UiChip {
            visible: !!panel.sec && !!panel.sec.loop_bars
            height: Ui.minTouch
            // in the tab's own bar numbers (a real tab counts from its file's first bar)
            readonly property var nums: {
                const lb = panel.sec && panel.sec.loop_bars ? panel.sec.loop_bars : null
                if (!lb) return []
                const ns = panel.sbars.filter(b => b.cb >= lb[0] && b.cb <= lb[1]).map(b => b.n)
                return ns.length ? [ns[0], ns[ns.length - 1]] : [lb[0] + 1, lb[1] + 1]
            }
            text: nums.length ? (nums[0] === nums[1] ? "Loop: bar " + nums[0] : "Loop: bars " + nums[0] + "–" + nums[1]) : ""
            tone: "info"; filled: true
        },
        UiButton { visible: !!panel.sec && !!panel.sec.loop_bars; size: "s"; text: "Whole Section"; onClicked: notesView.loopAll() },
        UiButton { visible: !panel.isFile; size: "s"; text: panel.compact ? "All" : "All notes"; checked: panel.st.part === "all"; tone: "info"; onClicked: notesView.setPart("all") },
        UiButton { visible: !panel.isFile; size: "s"; text: panel.compact ? "Top" : "Top line"; checked: panel.st.part === "top"; tone: "info"; onClicked: notesView.setPart("top") },
        UiButton { size: "s"; text: "−"; Accessible.name: "Smaller tab"; onClicked: panel.zoom = Math.max(0.5, panel.zoom / 1.2) },
        UiButton { size: "s"; text: "+"; Accessible.name: "Bigger tab"; onClicked: panel.zoom = Math.min(2.5, panel.zoom * 1.2) }
    ]
    actions: [
        UiButton { text: panel.isFile ? "Another tab…" : "Import a tab…"; visible: !!panel.sec
                   onClicked: tabPicker.open() },
        UiButton { visible: panel.isFile; text: "Use the guess"; onClicked: notesView.removeTab() }
    ]

    // ---- what this tab is: a real one or the AUTO guess, its tuning, and how to play it on the seven-string
    Rectangle {
        id: banner
        Layout.fillWidth: true
        visible: !!panel.sec
        implicitHeight: bannerCol.implicitHeight + 2 * Ui.gapS
        radius: Ui.radiusM
        color: panel.isFile ? Ui.c.dark_background : Qt.alpha(Ui.c.yellow, 0.09)
        ColumnLayout {
            id: bannerCol
            anchors { left: parent.left; right: parent.right; top: parent.top; margins: Ui.gapS; leftMargin: Ui.gapM }
            spacing: Ui.gapXs
            // a file with more than one guitar track: which one is the part
            Flow {
                Layout.fillWidth: true
                visible: !!panel.st.picker
                spacing: Ui.gapS
                UiText { role: "body"; color: Ui.c.bright_foreground; height: Ui.minTouch; verticalAlignment: Text.AlignVCenter
                         text: panel.st.picker ? "Which track of “" + panel.st.picker.title + "” is the part?" : "" }
                Repeater {
                    model: panel.st.picker ? panel.st.picker.tracks.filter(t => t.notes > 0) : []
                    UiButton {
                        required property var modelData
                        size: "s"; tone: "info"
                        checked: !!panel.st.picker && modelData.index === panel.st.picker.pick
                        text: (modelData.name || "Track " + (modelData.index + 1)) + " (" + modelData.tuning_name + ", " + modelData.notes + " notes)"
                        onClicked: notesView.chooseTrack(modelData.index)
                    }
                }
                UiButton { size: "s"; text: "Cancel"; onClicked: notesView.cancelImport() }
            }
            Flow {
                Layout.fillWidth: true
                visible: !panel.st.picker
                spacing: Ui.gapS
                UiChip { height: Ui.minTouch; visible: !panel.isFile; text: "Guessed"; tone: "warn"; filled: true }
                UiText {  // compact: the tuning and its choice, on this one line
                    visible: !!panel.tun
                    height: Ui.minTouch; verticalAlignment: Text.AlignVCenter
                    role: "body"; color: Ui.c.bright_foreground
                    text: panel.tun ? panel.tun.name + (panel.differs && panel.plan && panel.sec.mode === "recorded" && panel.plan.shift
                                                        ? ", shapes as recorded, pitch " + panel.fmtShift(panel.plan.shift) : "") : ""
                }
                UiText {
                    objectName: "notes-source"
                    visible: panel.showDetails || (panel.offRecord && !panel.compact)
                    width: Math.min(implicitWidth, bannerCol.width - Ui.minTouch * 3)
                    height: Ui.minTouch; verticalAlignment: Text.AlignVCenter
                    role: "body"; color: Ui.c.bright_foreground; elide: Text.ElideRight
                    text: !panel.sec ? "" : panel.isFile
                          ? [panel.sec.file, panel.sec.track_name].filter(x => !!x).join(", ")
                            + (panel.sec.align && panel.sec.align.error_ms !== null && panel.sec.align.error_ms !== undefined
                               ? ", on the record ±" + Math.round(panel.sec.align.error_ms) + " ms, " + Math.round(100 * (panel.sec.align.found || 0)) + " % of its notes heard"
                                 // D107: a tab of another song still "finds" 41-47 % in a dense record; the right one ~80 %
                                 + ((panel.sec.align.found || 0) < 0.6 ? ": the right song and track?" : "")
                               : ", not laid on the record yet")
                          : "guessed from the record, not a real tab" + (panel.score && panel.score.guessed_grid ? " (bars guessed too)" : "")
                }
                UiText { visible: !panel.isFile && !!panel.sec && panel.showDetails; height: Ui.minTouch; verticalAlignment: Text.AlignVCenter
                         text: "Drop a Guitar Pro or MusicXML file here for the real one" }
                UiButton { visible: panel.isFile && panel.showDetails; size: "s"; text: "10 ms earlier"; Accessible.name: "The tab 10 ms earlier"; onClicked: notesView.nudge(-10) }
                UiButton { visible: panel.isFile && panel.showDetails; size: "s"; text: "10 ms later"; Accessible.name: "The tab 10 ms later"; onClicked: notesView.nudge(10) }
                UiButton { visible: !panel.showDetails && panel.differs; size: "s"; tone: "info"; text: "As recorded"; checked: !!panel.sec && panel.sec.mode === "recorded"
                           onClicked: notesView.setMode("recorded") }
                UiButton { visible: !panel.showDetails && panel.differs; size: "s"; tone: "info"; text: "My tuning"; checked: !!panel.sec && panel.sec.mode === "mine"
                           onClicked: notesView.setMode("mine") }
                UiButton {  // the record's tuning, kept with the Section: a number, never the rig's pitch (D138). On the one line too
                    readonly property int want: panel.sec && panel.sec.mode === "recorded" && panel.plan ? panel.plan.shift : 0
                    readonly property int have: panel.sec && panel.sec.pitch_st !== null && panel.sec.pitch_st !== undefined ? panel.sec.pitch_st : 0
                    visible: !panel.showDetails && !Ui.short && !Ui.narrow && panel.differs && want !== have  // a small window has no room for it
                    size: "s"; tone: "warn"
                    text: want ? "Keep the record's tuning, " + panel.fmtShift(want) : "Record needs no shift"
                    onClicked: notesView.setPitch(want)
                }
                UiButton { visible: !panel.compact && !!panel.sec; size: "s"; text: "Details"; checked: panel.details; onClicked: panel.details = !panel.details }
            }
            Flow {  // the tuning: the record's, and how to play it on B E A D G B E
                Layout.fillWidth: true
                visible: !panel.st.picker && !!panel.tun && panel.showDetails
                spacing: Ui.gapS
                UiText {
                    objectName: "notes-tuning"
                    width: Math.min(implicitWidth, bannerCol.width)
                    height: Math.max(Ui.minTouch, implicitHeight); verticalAlignment: Text.AlignVCenter
                    wrapMode: Text.Wrap
                    role: "body"; color: Ui.c.foreground
                    text: {
                        if (!panel.tun) return ""
                        const src = { file: "the tab says", owner: "you set it", "songs.csv": "rigs/songs.csv", assumed: "not known: assumed" }[panel.tun.source] || ""
                        let s = "Recorded in " + panel.tun.name + " (" + src + ")."
                        if (!panel.differs)
                            return s + (panel.tun.source === "assumed" && !panel.isFile
                                        ? " Fingered on your B E A D G B E; if you know the record's tuning, set it with Tuning."
                                        : " Same as your seven-string: play it as written.")
                        const p = panel.plan
                        if (panel.sec.mode === "recorded" && p) {
                            const n = panel.tun.strings.length, lo = p.offset + 1, hi = p.offset + n
                            s += " As recorded: the shapes on strings " + lo + "–" + hi
                            if (p.unused.length) s += " (" + (p.unused.length === 1 ? "the low B rests" : "strings " + p.unused.join(", ") + " rest") + ")"
                            if (p.retune.length) s += ", retune " + p.retune.map(r => "string " + r[0] + " to " + ["C","C#","D","Eb","E","F","F#","G","Ab","A","Bb","B"][r[2] % 12]).join(", ")
                            s += p.shift ? "; with the rig's pitch at " + panel.fmtShift(p.shift) + " it sounds like the record (the pitch buttons set it, and it adds 11–31 ms)." : "."
                        } else {
                            s += " In your tuning: the record's pitches fingered on B E A D G B E, no pitch shift."
                        }
                        return s
                    }
                }
                UiButton { visible: panel.differs; size: "s"; tone: "info"; text: "As recorded"; checked: !!panel.sec && panel.sec.mode === "recorded"
                           onClicked: notesView.setMode("recorded") }
                UiButton { visible: panel.differs; size: "s"; tone: "info"; text: "My tuning"; checked: !!panel.sec && panel.sec.mode === "mine"
                           onClicked: notesView.setMode("mine") }
                UiButton {
                    readonly property int want: panel.sec && panel.sec.mode === "recorded" && panel.plan ? panel.plan.shift : 0
                    readonly property int have: panel.sec && panel.sec.pitch_st !== null && panel.sec.pitch_st !== undefined ? panel.sec.pitch_st : 0
                    visible: panel.differs && want !== have
                    size: "s"; tone: "warn"
                    text: want ? "Keep the record's tuning, " + panel.fmtShift(want) : "Record needs no shift"
                    onClicked: notesView.setPitch(want)
                }
                UiChip {
                    visible: panel.differs && !!panel.sec && panel.sec.mode === "recorded" && !!panel.plan && panel.plan.shift !== 0
                             && panel.sec.pitch_st === panel.plan.shift
                    height: Ui.minTouch; tone: "good"
                    text: "Record's tuning kept: " + (panel.plan ? panel.fmtShift(panel.plan.shift) : "")
                }
                UiButton { visible: !!panel.tun && panel.tun.source !== "file"; size: "s"; text: "Tuning"; checked: panel.tuneMenu
                           onClicked: panel.tuneMenu = !panel.tuneMenu }
            }
            Flow {  // the owner's word for a record with no tab
                Layout.fillWidth: true
                visible: panel.tuneMenu && !panel.st.picker && panel.showDetails
                spacing: Ui.gapS
                Repeater {
                    model: ["E standard", "Eb standard", "D standard", "C# standard", "C standard", "B standard (7)", "Drop D", "Drop C"]
                    UiButton { required property string modelData; size: "s"; text: modelData
                               checked: !!panel.tun && panel.tun.name === modelData
                               onClicked: { notesView.setTuning(modelData); panel.tuneMenu = false } }
                }
            }
        }
    }

    // ---- the tab: systems of bars, scrolled up and down (Practice moves it while it plays)
    Item {
        id: lane
        objectName: "notes-lane"  // tests find the tab by its name (tests/qml_notes.py)
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.minimumHeight: Ui.dp(150)

        // the keyboard while a note is selected: it takes the keys the board would (digits, arrows, T, V…)
        Item {
            id: editor
            focus: panel.selected !== ""
            Keys.onShortcutOverride: (e) => { e.accepted = panel.selected !== "" && panel.handles(e) }
            Keys.onPressed: (e) => { if (panel.selected !== "" && panel.handles(e)) { panel.key(e); e.accepted = true } }
        }
        Timer { id: fretTimer; interval: 700; onTriggered: panel.fretTyped = "" }
        FileDialog {
            id: tabPicker
            title: "A tab for this song"
            currentFolder: StandardPaths.writableLocation(StandardPaths.DownloadLocation)
            nameFilters: ["Tabs (*.gp *.gp3 *.gp4 *.gp5 *.gpx *.musicxml *.xml *.mxl)", "All files (*)"]
            onAccepted: notesView.importTab(selectedFile.toString())
        }
        DropArea {
            id: drop
            anchors.fill: parent
            onDropped: (d) => { if (d.hasUrls && d.urls.length) notesView.importTab(d.urls[0].toString()) }
        }
        NumberAnimation { id: follow; target: systemsView; property: "contentY"; duration: 260; easing.type: Easing.OutCubic }

        // a Flickable of systems placed by their index (not a ListView: its layout lags a change of system
        // height, which stacked two systems on one another for a frame at a new window size)
        Flickable {
            id: systemsView
            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter }
            height: Math.min(parent.height, panel.shownSys * panel.sysH)
            contentWidth: width; contentHeight: panel.systems.length * panel.sysH
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            flickableDirection: Flickable.VerticalFlick
            onContentHeightChanged: resnap.restart()  // the systems re-packed: back onto whole ones
            onHeightChanged: resnap.restart()
            onMovementEnded: {  // a flick lands on a whole system
                follow.to = Math.max(0, Math.min(contentHeight - height, Math.round(contentY / Math.max(1, panel.sysH)) * panel.sysH))
                follow.restart()
            }
            Repeater {
            model: panel.systems.length
            delegate: Item {
                id: sys
                required property int index
                y: index * panel.sysH
                // only the systems near the view are drawn (two systems either side)
                visible: y + height >= systemsView.contentY - 2 * panel.sysH && y <= systemsView.contentY + systemsView.height + 2 * panel.sysH
                readonly property var info: panel.systems[index] || ({ bars: [], xs: [], ws: [], end: 0 })
                width: systemsView.width
                height: panel.sysH

                MouseArea {  // pick the nearest note on the string under the pointer; double-click a string to add one
                    anchors.fill: parent
                    hoverEnabled: true
                    property bool overNote: false
                    cursorShape: overNote ? Qt.PointingHandCursor : Qt.ArrowCursor
                    function stringAt(my) {
                        const s = Math.round((my - panel.staffTop) / panel.gap) + panel.firstStr
                        return s >= panel.firstStr && s < panel.firstStr + panel.nStr && Math.abs(my - panel.lineY(s)) <= panel.gap / 2 ? s : -1
                    }
                    function noteAt(mx, my) {
                        const s = stringAt(my)
                        if (s < 0) return null
                        let best = null, bestD = Math.max(Ui.minTouch / 2 + Ui.gapXs, panel.fretPx * 0.8)
                        for (let j = 0; j < sys.info.bars.length; j++) {
                            const bar = panel.sbars[sys.info.bars[j]]
                            for (const b of bar.beats) for (const n of b.notes) {
                                if (n.s !== s) continue
                                const d = Math.abs(sys.info.xs[j] + panel.beatX(bar, sys.info.ws[j], b) - mx)
                                if (d < bestD) { best = n; bestD = d }
                            }
                        }
                        return best
                    }
                    onPositionChanged: (m) => overNote = !!noteAt(m.x, m.y)
                    onExited: overNote = false
                    onClicked: (m) => {
                        const n = noteAt(m.x, m.y)
                        panel.select(n && panel.selected !== n.id ? n.id : "")
                    }
                    onDoubleClicked: (m) => {
                        if (noteAt(m.x, m.y) || !panel.sec) return  // on a note: the click picked it
                        const s = stringAt(m.y)
                        if (s < 0) return
                        for (let j = 0; j < sys.info.bars.length; j++) {
                            if (m.x >= sys.info.xs[j] && m.x < sys.info.xs[j] + sys.info.ws[j]) {
                                const bar = panel.sbars[sys.info.bars[j]]
                                const id = notesView.addNote(panel.timeAt(bar, sys.info.ws[j], m.x - sys.info.xs[j]), s, 0)
                                if (id) panel.select(id)
                                return
                            }
                        }
                    }
                }

                Repeater {  // the string names, in the song's tuning
                    model: panel.nStr
                    Text {
                        required property int index
                        x: Ui.gapXs; width: panel.labelW - Ui.gapS
                        y: panel.lineY(panel.firstStr + index) - height / 2
                        horizontalAlignment: Text.AlignRight
                        text: panel.labels[index] || ""
                        color: Ui.c.dark_foreground
                        font { family: Ui.font; pixelSize: Math.max(Ui.minFont, Math.round(panel.fretPx * 0.62)); bold: true }
                    }
                }
                Repeater {  // the staff
                    model: panel.nStr
                    Rectangle { required property int index; x: panel.labelW; width: Math.max(0, sys.info.end - panel.labelW); height: Ui.line
                                y: panel.lineY(panel.firstStr + index); color: Ui.c.selection }
                }
                Rectangle {  // the system's closing bar line
                    x: sys.info.end - width; y: panel.staffTop; width: Math.max(1, Ui.line); height: panel.staffBottom - panel.staffTop
                    color: Ui.c.muted
                }
                Repeater {  // a system far from the view builds no bars (a long AUTO guess re-lays faster)
                    model: sys.visible ? sys.info.bars.length : 0
                    BarView {
                        required property int index
                        bar: panel.sbars[sys.info.bars[index]]
                        x: sys.info.xs[index]
                        width: sys.info.ws[index]
                        height: panel.sysH
                    }
                }
                Rectangle {  // Practice's position
                    visible: panel.live && panel.curSys === sys.index && panel.curX >= 0
                    x: panel.curX - width / 2; y: panel.laneY(2); width: Math.max(2, 2 * Ui.line)
                    height: panel.stemTop + panel.stemH - y
                    color: Ui.c.green; opacity: 0.9
                }
            }
            }
        }

        Rectangle {  // the drop target lights up
            anchors.fill: parent
            visible: drop.containsDrag
            color: Qt.alpha(Ui.c.cyan, 0.12); border.width: 2 * Ui.line; border.color: Ui.c.cyan; radius: Ui.radiusM
            UiText { anchors.centerIn: parent; role: "title"; color: Ui.c.cyan; text: "Drop the tab: Guitar Pro or MusicXML" }
        }
        UiText {
            anchors.centerIn: parent
            width: parent.width * 0.7
            visible: panel.sbars.length === 0 && !drop.containsDrag
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
            maximumLineCount: 4
            role: "body"
            text: panel.st.status || (panel.st.importing ? "Reading the tab…" : "No notes here")
            color: Ui.c.dark_foreground
        }
    }

    // ---- a bar: its head (number: loops it; ♪ ✓), shading, lines, repeats, time signature, marks, and its beats
    component BarView: Item {
        id: barItem
        property var bar: ({ beats: [] })
        readonly property int cb: bar && bar.cb !== undefined ? bar.cb : -1
        readonly property var pb: {
            const ps = panel.lastPass ? panel.lastPass.bars : []
            for (let i = 0; i < ps.length; i++) if (ps[i].bar === cb) return ps[i]
            return null
        }
        readonly property var weak: {
            const ws = panel.sec && panel.sec.weak ? panel.sec.weak : []
            for (let i = 0; i < ws.length; i++) if (ws[i].bar === cb) return ws[i]
            return null
        }
        readonly property bool inLoop: cb >= 0 && !!panel.sec && !!panel.sec.loop_bars && cb >= panel.sec.loop_bars[0] && cb <= panel.sec.loop_bars[1]
        readonly property bool ok: cb >= 0 && !!panel.sec && !!panel.sec.verified && !!panel.sec.verified[cb]
        readonly property bool current: panel.curBar >= 0 && panel.sbars[panel.curBar] === bar

        Rectangle {  // the loop, the weak bar, the bar being played
            y: panel.laneY(2); width: parent.width; height: panel.stemTop + panel.stemH - y
            visible: barItem.inLoop || !!barItem.weak || barItem.current
            color: barItem.inLoop ? Qt.alpha(Ui.c.cyan, 0.09) : barItem.weak ? Qt.alpha(panel.weakHues[barItem.weak.level], 0.10) : Qt.alpha(Ui.c.green, 0.05)
            border.width: barItem.inLoop || barItem.weak ? Ui.line : 0
            border.color: barItem.inLoop ? Qt.alpha(Ui.c.cyan, 0.4) : barItem.weak ? Qt.alpha(panel.weakHues[barItem.weak.level], 0.45) : "transparent"
        }
        Rectangle { y: panel.staffTop; width: Math.max(1, Ui.line); height: panel.staffBottom - panel.staffTop; color: Ui.c.muted }  // the bar line
        Item {  // a repeat opens: thick, thin, two dots
            visible: barItem.bar.open
            Rectangle { y: panel.staffTop; width: Math.max(3, Ui.dp(4)); height: panel.staffBottom - panel.staffTop; color: Ui.c.foreground }
            Rectangle { x: Ui.dp(7); y: panel.staffTop; width: Math.max(1, Ui.line); height: panel.staffBottom - panel.staffTop; color: Ui.c.foreground }
            Repeater { model: 2; Rectangle { required property int index; x: Ui.dp(11); width: Math.max(4, Ui.dp(6)); height: width; radius: width / 2
                                             y: (panel.staffTop + panel.staffBottom) / 2 + (index ? 0.5 : -0.5) * panel.gap - height / 2; color: Ui.c.foreground } }
        }
        Item {  // a repeat closes: two dots, thin, thick, and how many times
            visible: barItem.bar.close > 0
            x: barItem.width
            Rectangle { x: -width; y: panel.staffTop; width: Math.max(3, Ui.dp(4)); height: panel.staffBottom - panel.staffTop; color: Ui.c.foreground }
            Rectangle { x: -Ui.dp(8); y: panel.staffTop; width: Math.max(1, Ui.line); height: panel.staffBottom - panel.staffTop; color: Ui.c.foreground }
            Repeater { model: 2; Rectangle { required property int index; x: -Ui.dp(16); width: Math.max(4, Ui.dp(6)); height: width; radius: width / 2
                                             y: (panel.staffTop + panel.staffBottom) / 2 + (index ? 0.5 : -0.5) * panel.gap - height / 2; color: Ui.c.foreground } }
            Text { visible: barItem.bar.close > 2; anchors.right: parent.right; y: panel.laneY(0); text: "×" + barItem.bar.close
                   color: Ui.c.foreground; font { family: Ui.font; pixelSize: panel.smallPx; bold: true } }
        }
        Item {  // the time signature, stacked in the staff
            visible: barItem.bar.ts_shown
            x: (barItem.bar.open ? Ui.dp(14) : 0) + 0.3 * panel.unitOf(barItem.bar, barItem.width)
            width: 1.2 * panel.unitOf(barItem.bar, barItem.width)
            Repeater {
                model: 2
                Text {
                    required property int index
                    width: parent.width; horizontalAlignment: Text.AlignHCenter
                    y: (panel.staffTop + panel.staffBottom) / 2 + (index ? 0 : -height) + (index ? -1 : 1) * Ui.dp(1)
                    text: barItem.bar.ts ? barItem.bar.ts[index] : ""
                    color: Ui.c.bright_foreground
                    font { family: Ui.font; pixelSize: Math.round(Math.min(panel.gap * (panel.nStr - 1) / 2.6, panel.fretPx * 1.6)); bold: true }
                }
            }
        }
        Row {  // lane 0: the section's name, the tempo, an alternate ending
            x: Ui.gapXs; y: panel.laneY(0); height: panel.laneH
            spacing: Ui.gapS
            Rectangle { visible: barItem.bar.alt.length > 0; width: Math.max(1, Ui.line); height: panel.laneH; color: Ui.c.foreground }
            Text { visible: barItem.bar.alt.length > 0; anchors.verticalCenter: parent.verticalCenter
                   text: barItem.bar.alt.join(", ") + "."; color: Ui.c.foreground; font { family: Ui.font; pixelSize: panel.smallPx; bold: true } }
            Text { visible: !!barItem.bar.marker; anchors.verticalCenter: parent.verticalCenter
                   text: barItem.bar.marker || ""; color: Ui.c.cyan; font { family: Ui.font; pixelSize: panel.smallPx; bold: true } }
            Text { visible: !!barItem.bar.tempo_shown; anchors.verticalCenter: parent.verticalCenter
                   text: "♩ = " + Math.round(barItem.bar.tempo || 0); color: Ui.c.foreground; font { family: Ui.font; pixelSize: panel.smallPx } }
        }
        Rectangle { visible: barItem.bar.alt.length > 0; y: panel.laneY(0); width: barItem.width - Ui.gapS; height: Math.max(1, Ui.line); color: Ui.c.foreground }

        Rectangle {  // the head: tap to loop this bar (in the loop already: widen it)
            id: headBox
            x: Ui.line
            width: Math.max(Ui.minTouch, barItem.width - 2 * Ui.line); height: panel.headH
            radius: Ui.radiusS
            color: head.containsMouse ? Ui.c.lighter_background : barItem.inLoop ? Qt.alpha(Ui.c.cyan, 0.14) : "transparent"
            readonly property bool roomy: width >= num.implicitWidth + 2 * Ui.minTouch + 2 * Ui.gapS && barItem.cb >= 0
            readonly property real free: width - 2 * Ui.gapXs - num.implicitWidth - (roomy ? 2 * (Ui.minTouch + Ui.gapS) : 0) - Ui.gapS
            MouseArea { id: head; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; enabled: barItem.cb >= 0
                        onClicked: notesView.tapBar(barItem.cb) }
            Row {
                anchors { left: parent.left; leftMargin: Ui.gapXs; verticalCenter: parent.verticalCenter }
                spacing: Ui.gapS
                UiText { id: num; anchors.verticalCenter: parent.verticalCenter; text: barItem.bar.n
                         role: "caption"; elide: Text.ElideNone
                         color: barItem.inLoop ? Ui.c.cyan : Ui.c.dark_foreground; font.bold: true }
                Item {  // the listen check: the tab as a plucked string, then the record
                    objectName: "bar-listen-" + barItem.cb
                    visible: headBox.roomy
                    width: Ui.minTouch; height: headBox.height
                    Accessible.role: Accessible.Button; Accessible.name: "Listen to bar " + barItem.bar.n
                    Text { anchors.centerIn: parent
                           text: panel.st.listening === barItem.cb ? "■" : "♪"
                           color: panel.st.listening === barItem.cb ? Ui.c.green : listenHit.containsMouse ? Ui.c.foreground : Ui.c.dark_foreground
                           font { family: Ui.font; pixelSize: Ui.px(14); bold: true } }
                    MouseArea { id: listenHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: panel.st.listening === barItem.cb ? notesView.stopListening() : notesView.listen(barItem.cb) }
                }
                Item {  // checked by ear
                    objectName: "bar-verify-" + barItem.cb
                    visible: headBox.roomy
                    width: Ui.minTouch; height: headBox.height
                    Accessible.role: Accessible.Button; Accessible.name: "Bar " + barItem.bar.n + " checked by ear"
                    Text { anchors.centerIn: parent
                           text: "✓"
                           color: barItem.ok ? panel.markHue.hit : Qt.alpha(verifyHit.containsMouse ? Ui.c.foreground : Ui.c.dark_foreground, 0.6)
                           font { family: Ui.font; pixelSize: Ui.px(14); bold: true } }
                    MouseArea { id: verifyHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: notesView.toggleVerified(barItem.cb) }
                }
                UiText {  // how sure: a real tab's distance to the record, an AUTO guess's confidence
                    id: sure
                    readonly property string txt: barItem.bar.err_ms !== null && barItem.bar.err_ms !== undefined ? "±" + Math.round(barItem.bar.err_ms) + " ms"
                                                  : barItem.bar.conf !== null && barItem.bar.conf !== undefined ? "~" + Math.round(barItem.bar.conf * 100) + " %" : ""
                    visible: txt !== "" && !barItem.weak && !(barItem.pb && barItem.pb.bad > 0) && implicitWidth <= headBox.free
                    anchors.verticalCenter: parent.verticalCenter
                    role: "caption"; elide: Text.ElideNone; text: txt
                    color: barItem.bar.conf !== null && barItem.bar.conf !== undefined && barItem.bar.conf < 0.5 ? Ui.c.yellow
                           : barItem.bar.err_ms > 40 ? Ui.c.yellow : Ui.c.dark_foreground
                }
                UiText {
                    id: weakTag
                    visible: !!barItem.weak && implicitWidth <= headBox.free
                    anchors.verticalCenter: parent.verticalCenter
                    role: "caption"; elide: Text.ElideNone; font.bold: true; font.letterSpacing: Ui.tracking * 0.6
                    text: barItem.weak ? "Weak " + barItem.weak.rank : ""
                    color: barItem.weak ? panel.weakHues[barItem.weak.level] : "transparent"
                }
                Rectangle {  // the last pass: the share of this bar's notes not right, longer means more
                    id: shareBar
                    readonly property real room: headBox.free - (weakTag.visible ? weakTag.implicitWidth + Ui.gapS : 0)
                    visible: !!barItem.pb && barItem.pb.bad > 0 && room > Ui.dp(12)
                    anchors.verticalCenter: parent.verticalCenter
                    width: visible ? Math.max(Ui.dp(6), Math.min(room / 2, (barItem.width - Ui.dp(90)) * barItem.pb.share)) : 0
                    height: Math.max(3, Ui.dp(5)); radius: height / 2; color: panel.markHue.missed
                }
                UiText {
                    visible: shareBar.visible && width > Ui.dp(24)
                    anchors.verticalCenter: parent.verticalCenter
                    width: Math.min(implicitWidth, shareBar.room - shareBar.width - Ui.gapS)
                    role: "caption"; text: barItem.pb ? barItem.pb.label : ""; color: panel.markHue.missed
                }
            }
        }
        Repeater {
            model: barItem.bar.beats
            BeatView { required property var modelData; required property int index; beat: modelData; bar: barItem.bar; barW: barItem.width; k: index }
        }
        Repeater {  // the notes missed in at least half of the last passes (D71), under the staff
            model: panel.sec && panel.sec.marks ? panel.sec.marks.filter(t => t >= barItem.bar.t0 && t < barItem.bar.t1) : []
            Text {
                required property var modelData
                x: panel.xAt(barItem.bar, barItem.width, modelData) - width / 2
                y: panel.staffBottom + panel.fretPx * 0.55  // under the bottom string's digits
                text: "▲"; color: panel.missHue
                font { family: Ui.font; pixelSize: Ui.minFont }
            }
        }
    }

    // ---- a beat: its frets on the strings, its rhythm under the staff, its techniques over it
    component BeatView: Item {
        id: bv
        property var beat: ({ notes: [] })
        property var bar: ({ beats: [] })
        property real barW: 0
        property int k: 0
        readonly property real cx: panel.beatX(bar, barW, beat)
        readonly property real u: panel.unitOf(bar, barW)
        readonly property bool main: beat.voice === undefined || beat.voice === 1
        readonly property bool stem: main && !beat.rest && beat.value >= 2
        readonly property real stemBottom: panel.stemTop + panel.stemH
        readonly property var nextBeat: k + 1 < bar.beats.length ? bar.beats[k + 1] : null
        readonly property real nextX: nextBeat ? panel.beatX(bar, barW, nextBeat) : barW
        readonly property bool sounding: panel.live && panel.livePos >= beat.t - 0.01 && panel.livePos < (nextBeat ? nextBeat.t : bar.t1)

        // the rest, in the middle of the staff
        Text {
            visible: bv.main && bv.beat.rest
            x: bv.cx - width / 2; y: (panel.staffTop + panel.staffBottom) / 2 - height / 2
            text: panel.restGlyph[bv.beat.value] || ""
            color: Ui.c.foreground
            font { family: "Noto Music"; pixelSize: Math.round(panel.fretPx * 1.3) }
        }
        // the stem (a half note's is half as long), its dots, beams and flags
        Rectangle {
            visible: bv.stem
            x: bv.cx - width / 2; width: Math.max(1, Math.round(panel.beamT * 0.6))
            y: bv.beat.value === 2 ? panel.stemTop + panel.stemH / 2 : panel.stemTop
            height: bv.stemBottom - y
            color: Ui.c.foreground
        }
        Repeater {
            model: bv.stem ? bv.beat.dots : 0
            Rectangle { required property int index; width: Math.max(3, Math.round(panel.beamT * 1.2)); height: width; radius: width / 2
                        x: bv.cx + Ui.dp(4) + index * width * 1.6; y: bv.stemBottom - panel.stemH * 0.45; color: Ui.c.foreground }
        }
        Repeater {  // beam levels: joined to the next beat, a stub, or a flag when alone
            model: bv.stem ? bv.beat.nb : 0
            Item {
                required property int index
                readonly property int level: index + 1
                readonly property real y0: bv.stemBottom - panel.beamT - index * panel.beamT * 1.9
                Rectangle {  // to the next beat
                    visible: bv.beat.br >= parent.level
                    x: bv.cx; y: parent.y0; width: bv.nextX - bv.cx; height: panel.beamT; color: Ui.c.foreground
                }
                Rectangle {  // a stub toward the beat it hangs on (a dotted eighth's sixteenth)
                    visible: bv.beat.br < parent.level && bv.beat.bl < parent.level && (bv.beat.br > 0 || bv.beat.bl > 0)
                    x: bv.beat.bl > 0 ? bv.cx - width : bv.cx; y: parent.y0
                    width: Math.round(bv.u * 0.45); height: panel.beamT; color: Ui.c.foreground
                }
                Rectangle {  // a flag
                    visible: bv.beat.br === 0 && bv.beat.bl === 0
                    x: bv.cx; y: parent.y0 - Ui.dp(2)
                    width: Math.round(panel.fretPx * 0.5); height: panel.beamT; color: Ui.c.foreground
                    rotation: -28; transformOrigin: Item.Left
                }
            }
        }
        Text {  // a tuplet's number, under its beats
            visible: bv.main && bv.beat.tg > 0
            x: (bv.cx + panel.beatX(bv.bar, bv.barW, ({ x: bv.beat.tgx }))) / 2 - width / 2
            y: bv.stemBottom + Ui.gapXs
            text: bv.beat.tg; color: Ui.c.foreground
            font { family: Ui.font; pixelSize: panel.smallPx; bold: true; italic: true }
        }
        // lane 1: P.M. and let ring, with their dashes to where they stop
        Repeater {
            model: [["pm", "P.M."], ["lr", "let ring"]]
            Item {
                required property var modelData
                readonly property string mode: bv.beat.run ? (bv.beat.run[modelData[0]] || "") : ""
                visible: mode !== ""
                y: panel.laneY(1)
                Text {
                    id: runText
                    visible: parent.mode === "start" || parent.mode === "one"
                    x: bv.cx - panel.fretPx * 0.3; height: panel.laneH; verticalAlignment: Text.AlignVCenter
                    text: parent.modelData[1]; color: Ui.c.foreground
                    font { family: Ui.font; pixelSize: panel.smallPx; bold: true }
                }
                Rectangle {  // the dashes on to the next beat (or the bar's end), a tick where it stops
                    readonly property real x0: runText.visible ? runText.x + runText.implicitWidth + Ui.gapXs : bv.cx - Ui.dp(2)
                    visible: parent.mode === "start" || parent.mode === "on"
                    x: x0; y: panel.laneH / 2; width: Math.max(0, bv.nextX - x0); height: Math.max(1, Ui.line)
                    color: "transparent"
                    Row { spacing: Ui.dp(4); Repeater { model: Math.max(0, Math.floor(parent.parent.width / Ui.dp(9)))
                                                        Rectangle { width: Ui.dp(5); height: Math.max(1, Ui.line); color: Ui.c.foreground } } }
                }
                Rectangle { visible: parent.mode === "end" || parent.mode === "one"; y: panel.laneH * 0.3
                            x: runText.visible ? runText.x + runText.implicitWidth + Ui.gapXs : bv.cx + Ui.dp(4)
                            width: Math.max(1, Ui.line); height: panel.laneH * 0.4; color: Ui.c.foreground }
            }
        }
        // lane 2: tapping, harmonics drawn as words, bends' amounts, vibrato
        Row {
            x: bv.cx - panel.fretPx * 0.3; y: panel.laneY(2); height: panel.laneH
            spacing: Ui.gapXs
            Repeater {
                model: {
                    const out = []
                    const ts = [].concat(bv.beat.techs || [])
                    for (const n of bv.beat.notes) for (const t of (n.techs || [])) ts.push(t)
                    if (ts.indexOf("T") >= 0) out.push("T")
                    for (const [k, w] of [["AH", "A.H."], ["PH", "P.H."], ["TH", "T.H."], ["SH", "S.H."]]) if (ts.indexOf(k) >= 0) out.push(w)
                    let bend = 0, rel = false
                    for (const n of bv.beat.notes) { bend = Math.max(bend, n.bend || 0); rel = rel || (n.techs || []).indexOf("r") >= 0 }
                    if (bend > 0) out.push(bend === 1 ? "½" : bend === 2 ? "full" : bend === 3 ? "1½" : bend === 4 ? "2" : (bend / 2) + "")
                    else if (rel) out.push("rel.")
                    if (ts.indexOf("~") >= 0) out.push("〰")
                    if (ts.indexOf("acc") >= 0) out.push(">")
                    if (ts.indexOf("tp") >= 0) out.push("tr.p.")
                    return out
                }
                Text { required property string modelData; anchors.verticalCenter: parent.verticalCenter
                       text: modelData; color: Ui.c.foreground; font { family: Ui.font; pixelSize: panel.smallPx; bold: modelData === "T" } }
            }
        }
        // the frets, knocked out of their strings
        Repeater {
            model: bv.beat.notes
            Item {
                id: nt
                required property var modelData
                readonly property var ms: modelData.marks || []
                readonly property string newest: ms.length ? ms[0] : ""
                readonly property bool chosen: panel.selected === modelData.id
                readonly property bool small: !bv.main || bv.beat.grace
                readonly property int px: small ? Math.max(Ui.minFont, Math.round(panel.fretPx * 0.72)) : panel.fretPx
                readonly property var tt: modelData.techs || []
                x: bv.cx; y: panel.lineY(modelData.s)
                visible: modelData.s >= panel.firstStr && modelData.s < panel.firstStr + panel.nStr
                z: chosen ? 2 : 1
                Rectangle {  // the knock-out (and the selection)
                    id: chip
                    anchors.centerIn: fret
                    width: fret.implicitWidth + Ui.dp(6); height: fret.font.pixelSize * 1.08
                    radius: Ui.radiusS
                    color: nt.chosen ? Qt.alpha(Ui.c.cyan, 0.25) : bv.sounding ? Qt.alpha(Ui.c.green, 0.22) : Ui.c.background
                    border.width: nt.chosen ? Math.max(1, 2 * Ui.line) : 0
                    border.color: Ui.c.bright_foreground
                }
                Text {
                    id: fret
                    x: -implicitWidth / 2; y: -height / 2
                    text: nt.chosen && panel.fretTyped ? panel.fretTyped + "_" : (nt.modelData.lbl !== undefined ? nt.modelData.lbl : nt.modelData.f)
                    color: nt.newest ? panel.markHue[nt.newest] : nt.modelData.missed ? panel.missHue : Ui.c.bright_foreground
                    opacity: panel.live && panel.livePos > bv.beat.t + 0.25 && !nt.newest && !nt.chosen ? 0.6 : 1
                    font { family: Ui.font; pixelSize: nt.px; bold: true; underline: !!(nt.modelData.edited || nt.modelData.added) }
                }
                Text {  // the newest mark's letter, for eyes that can't tell the colours apart (where it has room)
                    visible: !!panel.markLetter[nt.newest] && bv.nextX - bv.cx >= fret.implicitWidth / 2 + implicitWidth + Ui.gapS
                    x: fret.x + fret.implicitWidth + 1; y: fret.y - Ui.dp(2)
                    text: panel.markLetter[nt.newest] || ""
                    color: panel.markHue[nt.newest] || "transparent"
                    font { family: Ui.font; pixelSize: Ui.minFont; bold: true }
                }
                Row {  // the passes before it, faded by age
                    x: -width / 2; y: chip.y + chip.height + 1
                    spacing: Math.max(1, Ui.dp(2))
                    Repeater {
                        model: nt.ms.slice(1)
                        Rectangle { required property var modelData; required property int index
                                    width: Math.max(3, Ui.dp(4)); height: width; radius: width / 2
                                    color: modelData ? panel.markHue[modelData] : "transparent"
                                    opacity: index === 0 ? 0.6 : 0.3 }
                    }
                }
                // a hammer-on or pull-off: an arc to the next note on the string, its letter over it
                Item {
                    readonly property bool on: nt.tt.indexOf("h") >= 0 || nt.tt.indexOf("p") >= 0
                    readonly property real to: nt.modelData.nx !== null && nt.modelData.nx !== undefined
                                               ? panel.beatX(bv.bar, bv.barW, ({ x: nt.modelData.nx })) - bv.cx : bv.u
                    visible: on
                    Item {  // the top half of a pill: an arc
                        x: fret.implicitWidth / 2; y: -panel.gap * 0.42
                        width: Math.max(Ui.dp(6), parent.to - fret.implicitWidth); height: panel.gap * 0.16
                        clip: true
                        Rectangle { width: parent.width; height: parent.height * 2; radius: height / 2; color: "transparent"
                                    border.width: Math.max(1, Ui.line); border.color: Ui.c.dark_foreground }
                    }
                    Text { x: parent.to / 2 - implicitWidth / 2; y: -panel.gap * 0.42 - implicitHeight * 0.8
                           text: nt.tt.indexOf("h") >= 0 ? "h" : "p"; color: Ui.c.dark_foreground
                           font { family: Ui.font; pixelSize: Ui.minFont; italic: true } }
                }
                // a slide: a line from this fret toward the next, up or down
                Rectangle {
                    readonly property bool up: nt.tt.indexOf("/") >= 0 || nt.tt.indexOf("s/") >= 0 || nt.tt.indexOf("/o") >= 0
                    readonly property bool on: up || nt.tt.indexOf("\\") >= 0 || nt.tt.indexOf("s\\") >= 0 || nt.tt.indexOf("\\o") >= 0
                    readonly property real to: nt.modelData.nx !== null && nt.modelData.nx !== undefined
                                               ? panel.beatX(bv.bar, bv.barW, ({ x: nt.modelData.nx })) - bv.cx : bv.u
                    visible: on
                    x: fret.implicitWidth / 2 + Ui.dp(2); y: 0
                    width: Math.max(Ui.dp(8), to - fret.implicitWidth - Ui.dp(4)); height: Math.max(2, Ui.line * 2)
                    color: Ui.c.foreground
                    rotation: up ? -14 : 14; transformOrigin: Item.Left
                }
                // a bend: a line up from the fret toward its amount in lane 2
                Rectangle {
                    visible: (nt.modelData.bend || 0) > 0
                    x: fret.implicitWidth / 2 + Ui.dp(2); width: Math.max(2, Ui.line * 2)
                    y: panel.laneY(3) - panel.lineY(nt.modelData.s); height: -y - fret.font.pixelSize * 0.4
                    color: Ui.c.foreground
                }
            }
        }
    }

    // ---- the last pass, in numbers and two or three plain lines (pass_marks.py: no AI)
    Rectangle {
        id: passBox
        Layout.fillWidth: true
        visible: !!panel.lastPass && !Ui.short
        implicitHeight: passCol.implicitHeight + 2 * Ui.gapS
        radius: Ui.radiusM
        color: Ui.c.dark_background
        ColumnLayout {
            id: passCol
            anchors { left: parent.left; right: parent.right; top: parent.top; margins: Ui.gapS; leftMargin: Ui.gapM }
            spacing: Ui.gapXs
            Flow {  // the facts and the marks counted (also the colours' key); they wrap on a narrow window
                Layout.fillWidth: true
                spacing: Ui.gapM
                UiText { font.bold: true; text: "Last pass" + (panel.lastPass && panel.lastPass.when ? ", " + panel.lastPass.when : "") }
                UiText { visible: !!panel.lastPass && panel.lastPass.speed !== null && panel.lastPass.speed !== undefined
                         role: "caption"; color: Ui.c.foreground
                         text: panel.lastPass ? Math.round(panel.lastPass.speed * 100) + " %" : "" }
                UiText { visible: !!panel.lastPass && panel.lastPass.score !== null && panel.lastPass.score !== undefined
                         role: "caption"; color: Ui.c.bright_foreground; font.bold: true
                         text: panel.lastPass ? "score " + panel.lastPass.score + (panel.lastPass.clean ? ", clean" : "") : "" }
                UiText { visible: !!panel.lastPass && panel.lastPass.abs_ms !== null && panel.lastPass.abs_ms !== undefined
                         role: "caption"; color: Ui.c.foreground
                         text: panel.lastPass ? "±" + Math.round(panel.lastPass.abs_ms) + " ms" : "" }
                Repeater {
                    model: ["hit", "early", "late", "wrong", "missed"]
                    Row {
                        required property string modelData
                        spacing: Ui.gapXs
                        Rectangle { width: Math.max(6, Ui.dp(9)); height: width; radius: width / 2; color: panel.markHue[modelData]; anchors.verticalCenter: parent.verticalCenter }
                        UiText { role: "caption"; color: Ui.c.foreground
                                 text: (panel.lastPass ? panel.lastPass.counts[modelData] : 0) + " " + modelData + (modelData === "wrong" ? " (rough)" : "") }
                    }
                }
            }
            Repeater {
                // a short page keeps one line of it: the tab has the room
                model: panel.lastPass ? panel.lastPass.lines.slice(0, Ui.level >= 2 && !panel.compact ? 3 : 1) : []
                UiText { required property string modelData; Layout.fillWidth: true; wrapMode: Text.Wrap; maximumLineCount: panel.compact ? 1 : 2; elide: Text.ElideRight
                         role: "body"; color: Ui.c.bright_foreground; text: modelData }
            }
        }
    }

    // ---- how it works (the selected note's keys are in the footer, which stays on screen)
    UiText {
        id: help
        Layout.fillWidth: true
        visible: panel.showDetails
        wrapMode: Text.Wrap
        maximumLineCount: 2
        elide: Text.ElideRight
        role: "caption"
        text: (panel.sbars.length && panel.st.status ? panel.st.status + ". " : "")
              + (panel.sec && panel.sec.marks && panel.sec.marks.length
                 ? "▲: a note you missed in at least half of your last " + panel.sec.weak_passes + " passes; Weak 1–3: your weakest bars. " : "")
              + (panel.live ? "Following Practice. " : "SW1 in bank 9 plays it. ")
              + "Tap a bar's number to loop it (again: wider); ♪ plays it, then the record; ✓ marks it checked by ear. Click a note to correct it, double-click a string to add one."
    }

    // ---- the keys while a note is selected
    function handles(e) {
        return (e.key >= Qt.Key_0 && e.key <= Qt.Key_9) || [Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right, Qt.Key_Delete,
               Qt.Key_Backspace, Qt.Key_Escape, Qt.Key_T, Qt.Key_L, Qt.Key_V].indexOf(e.key) >= 0
    }
    function key(e) {
        const n = selNote
        if (!n) { selected = ""; return }
        if (e.key >= Qt.Key_0 && e.key <= Qt.Key_9) {  // a fret: one or two digits typed quickly
            const typed = (fretTimer.running ? fretTyped : "") + String(e.key - Qt.Key_0)
            const f = parseInt(typed)
            if (f <= 24 && n.string > 0) {
                fretTyped = typed.length >= 2 || f > 2 ? "" : typed
                notesView.setNote(n.id, n.string, f)
            }
            fretTimer.restart()
            return
        }
        const shift = e.modifiers & Qt.ShiftModifier
        if (e.key === Qt.Key_Up) shift ? notesView.moveString(n.id, -1) : notesView.movePitch(n.id, 1)
        else if (e.key === Qt.Key_Down) shift ? notesView.moveString(n.id, 1) : notesView.movePitch(n.id, -1)
        else if (e.key === Qt.Key_Left) step(-1)
        else if (e.key === Qt.Key_Right) step(1)
        else if (e.key === Qt.Key_Delete || e.key === Qt.Key_Backspace) { const id = n.id; step(1); if (selected === id) selected = ""; notesView.deleteNote(id) }
        else if (e.key === Qt.Key_Escape) select("")
        else if (e.key === Qt.Key_T) cycleTech()
        else if (e.key === Qt.Key_L) notesView.listen(barOf(n.t))
        else if (e.key === Qt.Key_V) notesView.toggleVerified(barOf(n.t))
    }
}
