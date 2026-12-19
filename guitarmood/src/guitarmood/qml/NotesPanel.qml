import QtQuick
import QtQuick.Layouts

// NOTES: the current Section's guitar part as a seven-string tab (B E A D G B E), transcribed from the
// record's guitar stem (notes.py, D61), with its bars and loop. While Practice plays, the tab scrolls
// under a fixed playhead at the player's own position, at any speed; otherwise drag it to read ahead.
// The live tab (D78): after each scored pass its notes are marked hit / early / late / wrong / missed,
// the newest pass brightest; a bar's number loops it; click a note to correct it from the keyboard.
//
// On the responsive primitives (D96, qml/README-UI.md): a UiModal whose body is the tab, filling the
// card on a big window and keeping its readable minimum (a bar-head row a finger tall, strings at least
// stringMin apart) on a small one, where the pass and the help scroll under it. The tab's digits never
// go under Ui.minFont: they grow with the zoom up to their string's room. A note is picked by the
// lane's one MouseArea, nearest note on the string under the pointer, so every note's target is its
// whole string row and at least Ui.minTouch wide (the half-way point to a closer neighbour), however
// small its glyph. While a note is selected its keys show in the footer, which never scrolls away.
UiModal {
    id: panel
    readonly property var st: notesView ? notesView.state : ({})
    readonly property var sec: st.section || null
    readonly property var list: sec && sec.notes ? sec.notes : []
    readonly property var lastPass: sec ? sec.pass : null
    readonly property real livePos: notesView ? notesView.pos : -1
    readonly property bool live: !!sec && livePos >= sec.from - 2 && livePos <= sec.to + 2
    property real manualT: sec ? sec.first_note - 0.5 : 0
    readonly property real viewT: live ? livePos : manualT
    property real zoom: 1.0
    readonly property real pps: 240 * Ui.scale * zoom  // pixels per second of the Record
    readonly property var names: ["e", "B", "G", "D", "A", "E", "B"]
    readonly property var hues: [Ui.c.red, Ui.c.yellow, Ui.c.green, Ui.c.cyan, Ui.c.accent, Ui.c.magenta, Ui.c.foreground]
    // the weak spots (D71), in SHORTS' colours: a missed note is vermillion, a weak bar shaded by how much it misses
    readonly property var weakHues: ["#0072B2", "#56B4E9", "#E69F00", "#D55E00"]
    readonly property color missHue: weakHues[3]
    // a pass's marks (D78), Okabe-Ito so they stay apart for colour-blind eyes, each with its letter too
    readonly property var markHue: ({ "hit": "#009E73", "early": "#56B4E9", "late": "#E69F00", "wrong": "#CC79A7", "missed": "#D55E00" })
    readonly property var markLetter: ({ "hit": "", "early": "E", "late": "L", "wrong": "W", "missed": "M" })
    // each note's distance in seconds to the next note on its string (a mark's letter shows where it has room)
    readonly property var nextDt: {
        const out = new Array(list.length).fill(Infinity), last = {}
        for (let i = list.length - 1; i >= 0; i--) {
            const n = list[i]
            if (last[n.string] !== undefined) out[i] = list[last[n.string]].t - n.t
            last[n.string] = i
        }
        return out
    }
    // the note being corrected (its id), and a fret being typed
    property string selected: ""
    property string fretTyped: ""
    readonly property var selNote: {
        for (let i = 0; i < list.length; i++) if (list[i].id === selected) return list[i]
        return null
    }
    readonly property bool typing: visible && selected !== ""

    title: "NOTES"
    accent: Ui.c.cyan
    maxWidth: 2400
    maxHeight: 640
    dismissOnScrim: true        // a click outside the card closes it, as before
    onCardClicked: select("")   // a click on the card drops the note being corrected
    footerText: selNote ? noteKeys() : (st.message || "")
    footerTone: selNote ? "" : "info"

    onSecChanged: if (sec && (!selNote)) { selected = "" }
    onVisibleChanged: { selected = ""; if (visible && sec) manualT = sec.first_note - 0.5 }

    function noteKeys() {  // the selected note, and the keys that correct it (shorter on a narrow window)
        const n = selNote
        const what = "Note " + (n.string ? names[n.string - 1] + " string, fret " + n.fret : "") + (n.tech ? " " + n.tech : "")
        return what + (Ui.narrow
            ? " · type a fret · ↑↓ semitone · Shift+↑↓ string · T technique · ←→ next · Del · L listen · V verify · Esc"
            : " · type a fret · ↑↓ a semitone · Shift+↑↓ another string · T technique · ←→ next note · Del deletes · L listen · V verify the bar · Esc done · Ctrl+Z undoes")
    }
    function barOf(t) {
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
            if (!live) manualT = list[j].t - 0.4
        }
    }
    function cycleTech() {
        const ts = st.techs || [""]
        const k = ts.indexOf(selNote ? selNote.tech : "")
        notesView.setTech(selected, ts[(k + 1) % ts.length])
    }

    // ---- the header's tools: the Section, where it stands, the loop, what to show, the zoom
    tools: [
        UiText {
            width: Math.min(implicitWidth, panel.card.width - 2 * Ui.gapXl)
            visible: !!panel.sec
            role: "bodyLarge"; font.bold: true; color: Ui.c.bright_foreground
            height: Ui.minTouch
            text: panel.sec ? panel.sec.name : ""
        },
        UiChip {
            visible: panel.live
            height: Ui.minTouch  // the pill centres itself: in line with the buttons
            text: "▶ " + Math.round((panel.sec ? panel.sec.speed : 0) * 100) + " %"
            tone: "good"; filled: true
        },
        UiChip {
            visible: !!panel.sec && panel.sec.bars.length > 0
            readonly property int done: panel.sec ? panel.sec.verified.filter(v => v).length : 0
            height: Ui.minTouch
            text: panel.sec && panel.sec.all_verified ? "✓ VERIFIED" : "✓ " + done + "/" + (panel.sec ? panel.sec.bars.length : 0) + " bars"
            hue: panel.sec && panel.sec.all_verified ? panel.markHue.hit : Ui.c.dark_foreground
            filled: !!panel.sec && panel.sec.all_verified
        },
        UiChip {
            visible: !!panel.sec && !!panel.sec.loop_bars
            height: Ui.minTouch
            text: panel.sec && panel.sec.loop_bars ? (panel.sec.loop_bars[0] === panel.sec.loop_bars[1]
                  ? "LOOP: BAR " + (panel.sec.loop_bars[0] + 1) : "LOOP: BARS " + (panel.sec.loop_bars[0] + 1) + "–" + (panel.sec.loop_bars[1] + 1)) : ""
            tone: "info"; filled: true
        },
        UiButton { visible: !!panel.sec && !!panel.sec.loop_bars; size: "s"; text: "WHOLE"; onClicked: notesView.loopAll() },
        UiButton { size: "s"; text: "ALL"; checked: panel.st.part === "all"; tone: "info"; onClicked: notesView.setPart("all") },
        UiButton { size: "s"; text: "TOP LINE"; checked: panel.st.part === "top"; tone: "info"; onClicked: notesView.setPart("top") },
        UiButton { size: "s"; text: "−"; Accessible.name: "Zoom out"; onClicked: panel.zoom = Math.max(0.35, panel.zoom / 1.4) },
        UiButton { size: "s"; text: "+"; Accessible.name: "Zoom in"; onClicked: panel.zoom = Math.min(4, panel.zoom * 1.4) }
    ]

    // ---- the tab: the string names, then the tape that scrolls under the playhead
    Item {
        id: lane
        objectName: "notes-lane"  // tests find the tab by its name (tests/qml_notes.py)
        Layout.fillWidth: true
        // the card's room, less the pass and the help under it; never under the readable minimum
        Layout.preferredHeight: Math.max(minH, panel.scroller.height - panel.scroller.bottomPadding
                                         - (passBox.visible ? passBox.implicitHeight + panel.scroller.spacing : 0)
                                         - help.implicitHeight - panel.scroller.spacing)
        readonly property real stringMin: Math.max(22, Ui.dp(24))             // a string's row, at least
        readonly property real headH: Math.max(Ui.minTouch, Ui.dp(30))       // the bar heads: a finger tall
        readonly property real markH: Ui.caption + Ui.gapS                    // the ▲ row under the strings
        readonly property real minH: headH + 7 * stringMin + markH
        readonly property real gap: (height - headH - markH) / 7               // between two strings
        readonly property real namesW: Ui.dp(30)
        readonly property real playX: tape.width * 0.3
        function row(s) { return headH + gap * (s - 0.5) }  // string 1 (high e) at the top, under the bar heads

        // the keyboard while a note is selected: it takes the keys the board would (digits, arrows, T, V…)
        Item {
            id: editor
            focus: panel.selected !== ""
            Keys.onShortcutOverride: (e) => { e.accepted = panel.selected !== "" && panel.handles(e) }
            Keys.onPressed: (e) => { if (panel.selected !== "" && panel.handles(e)) { panel.key(e); e.accepted = true } }
        }
        Timer { id: fretTimer; interval: 700; onTriggered: panel.fretTyped = "" }

        Repeater {  // the string names
            model: 7
            UiText {
                required property int index
                x: Ui.gapXs; width: lane.namesW - Ui.gapXs
                y: lane.row(index + 1) - height / 2
                role: "label"; text: panel.names[index]; color: Ui.c.dark_foreground
            }
        }

        Item {
            id: tape
            x: lane.namesW; width: lane.width - lane.namesW; height: lane.height
            clip: true

            Repeater {  // the strings
                model: 7
                Rectangle { required property int index; width: tape.width; height: Ui.line
                            y: lane.row(index + 1); color: Ui.c.selection }
            }

            function noteAt(mx, my) {  // the note this point picks: the nearest on the string under it, within reach
                const s = Math.round((my - lane.headH) / lane.gap + 0.5)
                if (s < 1 || s > 7 || my < lane.headH) return null
                const t = panel.viewT + (mx - lane.playX) / panel.pps
                let best = null, bestD = Ui.minTouch / 2 + Ui.gapXs
                for (let i = 0; i < panel.list.length; i++) {
                    const n = panel.list[i]
                    if (n.string !== s) continue
                    const d = Math.abs(n.t - t) * panel.pps
                    if (d < bestD) { best = n; bestD = d }
                }
                return best
            }
            MouseArea {  // read ahead (drag or scroll while Practice isn't playing), pick a note, double-click a string to add one
                id: laneHit
                anchors.fill: parent
                hoverEnabled: true
                property real lastX: 0
                property real downX: 0
                property bool moved: false
                property bool overNote: false
                cursorShape: overNote ? Qt.PointingHandCursor : panel.live ? Qt.ArrowCursor : Qt.OpenHandCursor
                onPressed: (m) => { lastX = m.x; downX = m.x; moved = false }
                onPositionChanged: (m) => {
                    if (!pressed) { overNote = !!tape.noteAt(m.x, m.y); return }
                    if (Math.abs(m.x - downX) > 6) moved = true
                    if (!panel.live) { panel.manualT -= (m.x - lastX) / panel.pps; lastX = m.x }
                }
                onExited: overNote = false
                onClicked: (m) => {
                    if (moved) return  // that was a drag
                    const n = tape.noteAt(m.x, m.y)
                    panel.select(n && panel.selected !== n.id ? n.id : "")
                }
                onWheel: (w) => { if (!panel.live) panel.manualT += (w.angleDelta.y !== 0 ? -w.angleDelta.y : w.angleDelta.x) / 120 * 0.5 }
                onDoubleClicked: (m) => {
                    if (tape.noteAt(m.x, m.y) || !panel.sec) return  // on a note: the click picked it
                    const s = Math.round((m.y - lane.headH) / lane.gap + 0.5)
                    if (s < 1 || s > 7 || m.y < lane.headH) return
                    const t = panel.viewT + (m.x - lane.playX) / panel.pps
                    const id = notesView.addNote(t, s, 0)
                    if (id) panel.select(id)
                }
            }

            Item {
                id: strip
                // a tape scrolled by code under a fixed playhead: what sits at its two edges is half in view on
                // purpose (dragging or Practice brings it in), so its clip isn't a layout fault
                property var audit: ["clipped"]
                x: lane.playX - (panel.viewT - (panel.sec ? panel.sec.from : 0)) * panel.pps
                width: panel.sec ? (panel.sec.to - panel.sec.from) * panel.pps : 0
                height: lane.height
                readonly property real t0: panel.sec ? panel.sec.from : 0
                function at(t) { return (t - t0) * panel.pps }

                Rectangle {  // the loop
                    visible: !!panel.sec && !!panel.sec.loop
                    x: visible ? strip.at(panel.sec.loop[0]) : 0
                    width: visible ? (panel.sec.loop[1] - panel.sec.loop[0]) * panel.pps : 0
                    height: lane.height
                    color: Qt.alpha(Ui.c.cyan, 0.08)
                    border.width: Ui.line; border.color: Qt.alpha(Ui.c.cyan, 0.4)
                }
                Repeater {  // the weakest bars (D71), shaded (their rank is in the bar's head)
                    model: panel.sec && panel.sec.weak ? panel.sec.weak : []
                    Rectangle {
                        required property var modelData
                        readonly property var bs: panel.sec.bars
                        readonly property real a: bs[modelData.bar] || 0
                        readonly property real b: modelData.bar + 1 < bs.length ? bs[modelData.bar + 1] : panel.sec.to
                        x: strip.at(a); width: (b - a) * panel.pps
                        y: lane.headH; height: lane.height - lane.headH
                        color: Qt.alpha(panel.weakHues[modelData.level], 0.12)
                        border.width: Ui.line; border.color: Qt.alpha(panel.weakHues[modelData.level], 0.5)
                    }
                }
                Repeater {  // the notes missed in at least half of the last passes (D71), under the strings
                    model: panel.sec && panel.sec.marks ? panel.sec.marks : []
                    Text {
                        required property var modelData
                        x: strip.at(modelData) - width / 2
                        y: lane.row(7) + (lane.gap / 2 + lane.height - lane.row(7) - height) / 2
                        text: "▲"; color: panel.missHue
                        font { family: Ui.font; pixelSize: Ui.caption }
                    }
                }
                Repeater {  // the bars: a line, and over it its head: number (loops it), WEAK rank, how much of it the last pass missed, ♪ and ✓
                    model: panel.sec ? panel.sec.bars : []
                    Item {
                        id: barItem
                        required property var modelData
                        required property int index
                        readonly property real end: index + 1 < panel.sec.bars.length ? panel.sec.bars[index + 1] : panel.sec.to
                        readonly property real w: (end - modelData) * panel.pps
                        readonly property var pb: {
                            const ps = panel.lastPass ? panel.lastPass.bars : []
                            for (let i = 0; i < ps.length; i++) if (ps[i].bar === index) return ps[i]
                            return null
                        }
                        readonly property var weak: {
                            const ws = panel.sec && panel.sec.weak ? panel.sec.weak : []
                            for (let i = 0; i < ws.length; i++) if (ws[i].bar === index) return ws[i]
                            return null
                        }
                        readonly property bool inLoop: !!panel.sec.loop_bars && index >= panel.sec.loop_bars[0] && index <= panel.sec.loop_bars[1]
                        readonly property bool ok: !!panel.sec.verified && !!panel.sec.verified[index]
                        x: strip.at(modelData)
                        Rectangle { y: lane.row(1); width: Math.max(1, 2 * Ui.line); height: lane.row(7) - lane.row(1); color: Ui.c.muted; opacity: 0.6 }
                        Rectangle {  // the head: tap to loop this bar (in the loop already: widen it)
                            id: headBox
                            x: Ui.line
                            width: Math.max(Ui.minTouch, barItem.w - 2 * Ui.line); height: lane.headH
                            radius: Ui.radiusS
                            color: head.containsMouse ? Ui.c.lighter_background : barItem.inLoop ? Qt.alpha(Ui.c.cyan, 0.14) : "transparent"
                            // in the head, by priority: the number, ♪ and ✓, the WEAK rank, then the last pass's share
                            readonly property bool roomy: width >= num.implicitWidth + 2 * Ui.minTouch + 2 * Ui.gapS  // room for ♪ and ✓
                            readonly property real free: width - 2 * Ui.gapXs - num.implicitWidth - (roomy ? 2 * (Ui.minTouch + Ui.gapS) : 0) - Ui.gapS
                            MouseArea { id: head; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                        onClicked: notesView.tapBar(barItem.index) }
                            Row {  // its number, ♪ and ✓ right by it (so they read as this bar's), then what the passes say
                                anchors { left: parent.left; leftMargin: Ui.gapXs; verticalCenter: parent.verticalCenter }
                                spacing: Ui.gapS
                                UiText { id: num; anchors.verticalCenter: parent.verticalCenter; text: barItem.index + 1
                                         role: "caption"; elide: Text.ElideNone
                                         color: barItem.inLoop ? Ui.c.cyan : Ui.c.dark_foreground; font.bold: barItem.inLoop }
                                Item {  // the listen check: the tab as a plucked string, then the record
                                    objectName: "bar-listen-" + barItem.index
                                    visible: headBox.roomy
                                    width: Ui.minTouch; height: headBox.height
                                    Accessible.role: Accessible.Button; Accessible.name: "Listen to bar " + (barItem.index + 1)
                                    Text { anchors.centerIn: parent
                                           text: panel.st.listening === barItem.index ? "■" : "♪"
                                           color: panel.st.listening === barItem.index ? Ui.c.green : listenHit.containsMouse ? Ui.c.foreground : Ui.c.dark_foreground
                                           font { family: Ui.font; pixelSize: Ui.px(14); bold: true } }
                                    MouseArea { id: listenHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                                onClicked: panel.st.listening === barItem.index ? notesView.stopListening() : notesView.listen(barItem.index) }
                                }
                                Item {  // checked by ear
                                    objectName: "bar-verify-" + barItem.index
                                    visible: headBox.roomy
                                    width: Ui.minTouch; height: headBox.height
                                    Accessible.role: Accessible.Button; Accessible.name: "Bar " + (barItem.index + 1) + " checked by ear"
                                    Text { anchors.centerIn: parent
                                           text: "✓"
                                           color: barItem.ok ? panel.markHue.hit : Qt.alpha(verifyHit.containsMouse ? Ui.c.foreground : Ui.c.dark_foreground, 0.6)
                                           font { family: Ui.font; pixelSize: Ui.px(14); bold: true } }
                                    MouseArea { id: verifyHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                                onClicked: notesView.toggleVerified(barItem.index) }
                                }
                                UiText {
                                    id: weakTag
                                    visible: !!barItem.weak && implicitWidth <= headBox.free
                                    anchors.verticalCenter: parent.verticalCenter
                                    role: "caption"; elide: Text.ElideNone; font.bold: true; font.letterSpacing: Ui.tracking * 0.6
                                    text: barItem.weak ? "WEAK " + barItem.weak.rank : ""
                                    color: barItem.weak ? panel.weakHues[barItem.weak.level] : "transparent"
                                }
                                Rectangle {  // the last pass: the share of this bar's notes not right, longer means more
                                    id: shareBar
                                    readonly property real room: headBox.free - (weakTag.visible ? weakTag.implicitWidth + Ui.gapS : 0)
                                    visible: !!barItem.pb && barItem.pb.bad > 0 && room > Ui.dp(12)
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: visible ? Math.max(Ui.dp(6), Math.min(room / 2, (barItem.w - Ui.dp(90)) * barItem.pb.share)) : 0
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
                    }
                }
                Repeater {  // the notes: how long each rings, its fret on its string, and the last passes' marks
                    model: panel.list
                    Item {
                        id: note
                        required property var modelData
                        required property int index
                        readonly property bool sounding: panel.viewT >= modelData.t && panel.viewT <= modelData.t + modelData.d
                        readonly property bool played: panel.viewT > modelData.t + modelData.d
                        readonly property color hue: modelData.string > 0 ? panel.hues[modelData.string - 1] : Ui.c.muted
                        readonly property var ms: modelData.marks || []
                        readonly property string newest: ms.length ? ms[0] : ""
                        readonly property bool chosen: panel.selected === modelData.id
                        visible: modelData.string > 0
                        x: strip.at(modelData.t)
                        y: lane.row(Math.max(1, modelData.string))
                        opacity: played && !newest && !chosen ? 0.35 : 1
                        z: chosen ? 2 : 1
                        Rectangle { y: -height / 2; width: Math.max(Ui.dp(4), modelData.d * panel.pps); height: Math.max(4, Ui.dp(6)); radius: height / 2
                                    color: Qt.alpha(note.newest ? panel.markHue[note.newest] : parent.hue, sounding ? 0.7 : 0.28) }
                        Rectangle {
                            id: chip
                            anchors.verticalCenter: parent.top
                            x: -width / 2
                            // the digit: at least Ui.minFont, growing with the zoom up to its string's room
                            readonly property real px: Math.max(Ui.minFont, Math.min(Ui.px(13) * Math.sqrt(panel.zoom), lane.gap * 0.45))
                            width: Math.max(fret.implicitWidth + Ui.gapS, height); height: Math.max(px + Ui.gapXs, Math.min(lane.gap * 0.66, px * 1.7))
                            radius: height / 2
                            color: note.sounding ? note.hue : note.newest ? Qt.alpha(panel.markHue[note.newest], 0.3) : Ui.c.background
                            border.width: Math.max(1, (note.chosen ? 3 : note.newest || modelData.missed ? 2.5 : 1.5) * Ui.scale)
                            border.color: note.chosen ? Ui.c.bright_foreground : note.newest ? panel.markHue[note.newest]
                                          : modelData.missed ? panel.missHue : note.hue
                            Text { id: fret; anchors.centerIn: parent
                                   text: (note.chosen && panel.fretTyped ? panel.fretTyped + "_" : modelData.fret) + (modelData.tech || "")
                                   color: note.sounding ? Ui.c.background : Ui.c.bright_foreground
                                   font { family: Ui.font; pixelSize: chip.px; bold: true
                                          underline: !!(modelData.edited || modelData.added) } }
                        }
                        Text {  // the newest mark's letter, for eyes that can't tell the colours apart (where it has room)
                            visible: !!panel.markLetter[note.newest]
                                     && panel.nextDt[note.index] * panel.pps >= chip.width + implicitWidth + Ui.gapXs
                            anchors { left: chip.right; leftMargin: 1; bottom: chip.verticalCenter }
                            text: panel.markLetter[note.newest] || ""
                            color: panel.markHue[note.newest] || "transparent"
                            font { family: Ui.font; pixelSize: Ui.minFont; bold: true }
                        }
                        Row {  // the passes before it, faded by age
                            anchors { horizontalCenter: chip.horizontalCenter; top: chip.bottom; topMargin: Math.max(1, Ui.dp(2)) }
                            spacing: Math.max(1, Ui.dp(2))
                            Repeater {
                                model: note.ms.slice(1)
                                Rectangle { required property var modelData; required property int index
                                            width: Math.max(3, Ui.dp(4)); height: width; radius: width / 2
                                            color: modelData ? panel.markHue[modelData] : "transparent"
                                            opacity: index === 0 ? 0.6 : 0.3 }
                            }
                        }
                    }
                }
            }

            Rectangle { x: lane.playX; width: Math.max(2, 2 * Ui.line); height: lane.height; color: panel.live ? Ui.c.green : Ui.c.yellow }
        }

        UiText {
            anchors.centerIn: parent
            width: parent.width * 0.7
            visible: panel.list.length === 0
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
            maximumLineCount: 4
            role: "body"
            text: panel.st.status || "No notes here"
            color: Ui.c.dark_foreground
        }
    }

    // ---- the last pass, in numbers and two or three plain lines (pass_marks.py: no AI)
    Rectangle {
        id: passBox
        Layout.fillWidth: true
        visible: !!panel.lastPass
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
                UiText { role: "label"; tone: "info"; font.pixelSize: Ui.caption
                         text: "LAST PASS" + (panel.lastPass && panel.lastPass.when ? " · " + panel.lastPass.when : "") }
                UiText { visible: !!panel.lastPass && panel.lastPass.speed !== null && panel.lastPass.speed !== undefined
                         role: "caption"; color: Ui.c.foreground
                         text: panel.lastPass ? Math.round(panel.lastPass.speed * 100) + " %" : "" }
                UiText { visible: !!panel.lastPass && panel.lastPass.score !== null && panel.lastPass.score !== undefined
                         role: "caption"; color: Ui.c.bright_foreground; font.bold: true
                         text: panel.lastPass ? "score " + panel.lastPass.score + (panel.lastPass.clean ? " · clean" : "") : "" }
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
                model: panel.lastPass ? panel.lastPass.lines : []
                UiText { required property string modelData; Layout.fillWidth: true; wrapMode: Text.Wrap
                         role: "body"; color: Ui.c.bright_foreground; text: "• " + modelData }
            }
        }
    }

    // ---- how it works (the selected note's keys are in the footer, which stays on screen)
    UiText {
        id: help
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        role: "caption"
        text: (panel.list.length && panel.st.status ? panel.st.status + " · " : "")
              + (panel.sec && panel.sec.marks && panel.sec.marks.length
                 ? "▲: a note you missed in at least half of your last " + panel.sec.weak_passes + " passes; WEAK 1–3: your weakest bars. " : "")
              + (panel.live ? "Following Practice. " : "SW1 in bank 9 plays it; drag to read ahead. ")
              + "Tap a bar's number to loop it (again: wider). Click a note to correct it, double-click a string to add one; ✓ marks a bar checked by ear, ♪ plays it as the tab says, then the record. "
              + "Transcribed from the record's guitar stem with a suggested fingering, not the record's tab."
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
