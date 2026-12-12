import QtQuick
import QtQuick.Layouts

// NOTES: the current Section's guitar part as a seven-string tab (B E A D G B E), transcribed from the
// record's guitar stem (notes.py, D61), with its bars and loop. While Practice plays, the tab scrolls
// under a fixed playhead at the player's own position, at any speed; otherwise drag it to read ahead.
// The live tab (D78): after each scored pass its notes are marked hit / early / late / wrong / missed,
// the newest pass brightest; a bar's number loops it; click a note to correct it from the keyboard.
Rectangle {
    id: panel
    required property var c
    required property real u
    required property string fontFamily
    readonly property var st: notesView ? notesView.state : ({})
    readonly property var sec: st.section || null
    readonly property var list: sec && sec.notes ? sec.notes : []
    readonly property var lastPass: sec ? sec.pass : null
    readonly property real livePos: notesView ? notesView.pos : -1
    readonly property bool live: !!sec && livePos >= sec.from - 2 && livePos <= sec.to + 2
    property real manualT: sec ? sec.first_note - 0.5 : 0
    readonly property real viewT: live ? livePos : manualT
    property real zoom: 1.0
    readonly property real pps: 240 * u * zoom  // pixels per second of the Record
    readonly property var names: ["e", "B", "G", "D", "A", "E", "B"]
    readonly property var hues: [c.red, c.yellow, c.green, c.cyan, c.accent, c.magenta, c.foreground]
    // the weak spots (D71), in SHORTS' colours: a missed note is vermillion, a weak bar shaded by how much it misses
    readonly property var weakHues: ["#0072B2", "#56B4E9", "#E69F00", "#D55E00"]
    readonly property color missHue: weakHues[3]
    // a pass's marks (D78), Okabe-Ito so they stay apart for colour-blind eyes, each with its letter too
    readonly property var markHue: ({ "hit": "#009E73", "early": "#56B4E9", "late": "#E69F00", "wrong": "#CC79A7", "missed": "#D55E00" })
    readonly property var markLetter: ({ "hit": "", "early": "E", "late": "L", "wrong": "W", "missed": "M" })
    // the note being corrected (its id), and a fret being typed
    property string selected: ""
    property string fretTyped: ""
    readonly property var selNote: {
        for (let i = 0; i < list.length; i++) if (list[i].id === selected) return list[i]
        return null
    }
    readonly property bool typing: visible && selected !== ""
    signal close()

    color: Qt.alpha(c.darker_background, 0.94)
    onSecChanged: if (sec && (!selNote)) { selected = "" }
    onVisibleChanged: { selected = ""; if (visible && sec) manualT = sec.first_note - 0.5 }
    MouseArea { anchors.fill: parent; onClicked: panel.close() }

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

    component Btn: Rectangle {
        id: btn
        property string text
        property bool on: false
        signal hit()
        implicitWidth: label.implicitWidth + 22 * panel.u
        implicitHeight: label.implicitHeight + 12 * panel.u
        radius: 7 * panel.u
        color: on ? Qt.alpha(panel.c.cyan, 0.24) : area.containsMouse ? panel.c.lighter_background : "transparent"
        border.width: Math.max(1, panel.u)
        border.color: on ? panel.c.cyan : panel.c.selection
        Text { id: label; anchors.centerIn: parent; text: btn.text; color: panel.c.foreground
               font { family: panel.fontFamily; pixelSize: 12 * panel.u; bold: true; letterSpacing: 0.8 * panel.u } }
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: btn.hit() }
    }

    Rectangle {
        anchors.centerIn: parent
        width: parent.width - 30 * panel.u
        height: Math.min(parent.height - 40 * panel.u, 640 * panel.u)
        radius: 16 * panel.u
        color: panel.c.background
        border.width: Math.max(1, 2 * panel.u)
        border.color: panel.c.cyan
        MouseArea { anchors.fill: parent; onClicked: panel.select("") }

        // the keyboard while a note is selected: it takes the keys the board would (digits, arrows, T, V…)
        Item {
            id: editor
            focus: panel.selected !== ""
            Keys.onShortcutOverride: (e) => { e.accepted = panel.selected !== "" && panel.handles(e) }
            Keys.onPressed: (e) => { if (panel.selected !== "" && panel.handles(e)) { panel.key(e); e.accepted = true } }
        }
        Timer { id: fretTimer; interval: 700; onTriggered: panel.fretTyped = "" }

        ColumnLayout {
            anchors { fill: parent; margins: 22 * panel.u }
            spacing: 10 * panel.u

            RowLayout {
                Layout.fillWidth: true
                spacing: 10 * panel.u
                Text { text: "NOTES"; color: panel.c.cyan
                       font { family: panel.fontFamily; pixelSize: 22 * panel.u; bold: true; letterSpacing: 3 * panel.u } }
                Text { text: panel.sec ? panel.sec.name : ""; color: panel.c.bright_foreground
                       Layout.fillWidth: true; Layout.maximumWidth: implicitWidth; elide: Text.ElideRight  // gives way in a narrow window
                       font { family: panel.fontFamily; pixelSize: 17 * panel.u; bold: true } }
                Text { visible: panel.live; text: "▶ " + Math.round((panel.sec ? panel.sec.speed : 0) * 100) + " %"; color: panel.c.green
                       font { family: panel.fontFamily; pixelSize: 14 * panel.u; bold: true } }
                Text {
                    visible: !!panel.sec && panel.sec.bars.length > 0
                    readonly property int done: panel.sec ? panel.sec.verified.filter(v => v).length : 0
                    text: panel.sec && panel.sec.all_verified ? "✓ VERIFIED" : "✓ " + done + "/" + (panel.sec ? panel.sec.bars.length : 0) + " bars"
                    color: panel.sec && panel.sec.all_verified ? panel.markHue.hit : panel.c.dark_foreground
                    font { family: panel.fontFamily; pixelSize: 12 * panel.u; bold: true; letterSpacing: 0.8 * panel.u }
                }
                Item { Layout.fillWidth: true }
                Text {
                    visible: !!panel.sec && !!panel.sec.loop_bars
                    text: panel.sec && panel.sec.loop_bars ? (panel.sec.loop_bars[0] === panel.sec.loop_bars[1]
                          ? "LOOP: BAR " + (panel.sec.loop_bars[0] + 1) : "LOOP: BARS " + (panel.sec.loop_bars[0] + 1) + "–" + (panel.sec.loop_bars[1] + 1)) : ""
                    color: panel.c.cyan
                    font { family: panel.fontFamily; pixelSize: 12 * panel.u; bold: true; letterSpacing: 0.8 * panel.u }
                }
                Btn { visible: !!panel.sec && !!panel.sec.loop_bars; text: "WHOLE"; onHit: notesView.loopAll() }
                Btn { text: "ALL"; on: panel.st.part === "all"; onHit: notesView.setPart("all") }
                Btn { text: "TOP LINE"; on: panel.st.part === "top"; onHit: notesView.setPart("top") }
                Item { width: 6 * panel.u }
                Btn { text: "−"; onHit: panel.zoom = Math.max(0.35, panel.zoom / 1.4) }
                Btn { text: "+"; onHit: panel.zoom = Math.min(4, panel.zoom * 1.4) }
                Btn { text: "✕"; onHit: panel.close() }
            }

            Item {
                id: lane
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.minimumHeight: 200 * panel.u
                clip: true
                readonly property real gap: height / 9
                readonly property real playX: width * 0.3
                function row(s) { return gap * (s + 1) }  // string 1 (high e) at the top, a row of bar heads over it

                Repeater {  // the strings
                    model: 7
                    Rectangle { required property int index; x: 28 * panel.u; width: lane.width; height: Math.max(1, panel.u)
                                y: lane.row(index + 1); color: panel.c.selection }
                }

                MouseArea {  // read ahead: drag or scroll the tab while Practice isn't playing; double-click adds a note
                    anchors.fill: parent
                    property real lastX: 0
                    cursorShape: panel.live ? Qt.ArrowCursor : Qt.OpenHandCursor
                    onPressed: (m) => lastX = m.x
                    onClicked: panel.select("")
                    onPositionChanged: (m) => { if (!panel.live) { panel.manualT -= (m.x - lastX) / panel.pps; lastX = m.x } }
                    onWheel: (w) => { if (!panel.live) panel.manualT += (w.angleDelta.y !== 0 ? -w.angleDelta.y : w.angleDelta.x) / 120 * 0.5 }
                    onDoubleClicked: (m) => {
                        const s = Math.round(m.y / lane.gap - 1)
                        if (s < 1 || s > 7 || !panel.sec) return
                        const t = panel.viewT + (m.x - lane.playX) / panel.pps
                        const id = notesView.addNote(t, s, 0)
                        if (id) panel.select(id)
                    }
                }

                Item {
                    id: strip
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
                        color: Qt.alpha(panel.c.cyan, 0.08)
                        border.width: Math.max(1, panel.u); border.color: Qt.alpha(panel.c.cyan, 0.4)
                    }
                    Repeater {  // the weakest bars (D71), shaded and ranked
                        model: panel.sec && panel.sec.weak ? panel.sec.weak : []
                        Rectangle {
                            required property var modelData
                            readonly property var bs: panel.sec.bars
                            readonly property real a: bs[modelData.bar] || 0
                            readonly property real b: modelData.bar + 1 < bs.length ? bs[modelData.bar + 1] : panel.sec.to
                            x: strip.at(a); width: (b - a) * panel.pps
                            y: lane.row(0.5); height: lane.row(7.5) - lane.row(0.5)
                            color: Qt.alpha(panel.weakHues[modelData.level], 0.12)
                            border.width: Math.max(1, panel.u); border.color: Qt.alpha(panel.weakHues[modelData.level], 0.5)
                            Text { anchors { right: parent.right; bottom: parent.bottom; rightMargin: 6 * panel.u; bottomMargin: 2 * panel.u }
                                   text: "WEAK " + modelData.rank; color: panel.weakHues[modelData.level]
                                   font { family: panel.fontFamily; pixelSize: 10 * panel.u; bold: true; letterSpacing: 1 * panel.u } }
                        }
                    }
                    Repeater {  // the notes missed in at least half of the last passes (D71), under the strings
                        model: panel.sec && panel.sec.marks ? panel.sec.marks : []
                        Text {
                            required property var modelData
                            x: strip.at(modelData) - width / 2
                            y: lane.row(7) + lane.gap * 0.45
                            text: "▲"; color: panel.missHue
                            font { pixelSize: Math.min(12 * panel.u, lane.gap * 0.45) }
                        }
                    }
                    Repeater {  // the bars: a line, and over it its head: number (loops it), how much of it the last pass missed, ✓ and ♪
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
                            readonly property bool inLoop: !!panel.sec.loop_bars && index >= panel.sec.loop_bars[0] && index <= panel.sec.loop_bars[1]
                            readonly property bool ok: !!panel.sec.verified && !!panel.sec.verified[index]
                            x: strip.at(modelData)
                            Rectangle { y: lane.row(1); width: Math.max(1, 2 * panel.u); height: lane.row(7) - lane.row(1); color: panel.c.muted; opacity: 0.6 }
                            Rectangle {  // the head: tap to loop this bar (in the loop already: widen it)
                                y: lane.gap * 0.15; x: 2 * panel.u
                                width: Math.max(24 * panel.u, barItem.w - 4 * panel.u); height: lane.gap * 0.95
                                radius: 5 * panel.u
                                color: head.containsMouse ? panel.c.lighter_background : barItem.inLoop ? Qt.alpha(panel.c.cyan, 0.14) : "transparent"
                                MouseArea { id: head; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                            onClicked: notesView.tapBar(barItem.index) }
                                Text { id: num; x: 4 * panel.u; anchors.verticalCenter: parent.verticalCenter; text: barItem.index + 1
                                       color: barItem.inLoop ? panel.c.cyan : panel.c.dark_foreground
                                       font { family: panel.fontFamily; pixelSize: 12 * panel.u; bold: barItem.inLoop } }
                                Rectangle {  // the last pass: the share of this bar's notes not right, longer means more
                                    visible: !!barItem.pb && barItem.pb.bad > 0
                                    anchors { left: num.right; leftMargin: 6 * panel.u; verticalCenter: parent.verticalCenter }
                                    width: visible ? Math.max(6 * panel.u, (barItem.w - 90 * panel.u) * barItem.pb.share) : 0
                                    height: 5 * panel.u; radius: height / 2; color: panel.markHue.missed
                                    Text { anchors { left: parent.right; leftMargin: 4 * panel.u; verticalCenter: parent.verticalCenter }
                                           text: barItem.pb ? barItem.pb.label : ""; color: panel.markHue.missed
                                           font { family: panel.fontFamily; pixelSize: 10 * panel.u } }
                                }
                                Row {
                                    anchors { right: parent.right; rightMargin: 4 * panel.u; verticalCenter: parent.verticalCenter }
                                    spacing: 4 * panel.u
                                    Text {  // the listen check: the tab as a plucked string, then the record
                                        text: panel.st.listening === barItem.index ? "■" : "♪"
                                        color: panel.st.listening === barItem.index ? panel.c.green : panel.c.dark_foreground
                                        font { pixelSize: 13 * panel.u; bold: true }
                                        MouseArea { anchors.fill: parent; anchors.margins: -4 * panel.u; cursorShape: Qt.PointingHandCursor
                                                    onClicked: panel.st.listening === barItem.index ? notesView.stopListening() : notesView.listen(barItem.index) }
                                    }
                                    Text {  // checked by ear
                                        text: "✓"
                                        color: barItem.ok ? panel.markHue.hit : Qt.alpha(panel.c.dark_foreground, 0.5)
                                        font { pixelSize: 13 * panel.u; bold: true }
                                        MouseArea { anchors.fill: parent; anchors.margins: -4 * panel.u; cursorShape: Qt.PointingHandCursor
                                                    onClicked: notesView.toggleVerified(barItem.index) }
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
                            readonly property bool sounding: panel.viewT >= modelData.t && panel.viewT <= modelData.t + modelData.d
                            readonly property bool played: panel.viewT > modelData.t + modelData.d
                            readonly property color hue: modelData.string > 0 ? panel.hues[modelData.string - 1] : panel.c.muted
                            readonly property var ms: modelData.marks || []
                            readonly property string newest: ms.length ? ms[0] : ""
                            readonly property bool chosen: panel.selected === modelData.id
                            visible: modelData.string > 0
                            x: strip.at(modelData.t)
                            y: lane.row(Math.max(1, modelData.string))
                            opacity: played && !newest && !chosen ? 0.35 : 1
                            z: chosen ? 2 : 1
                            Rectangle { y: -3 * panel.u; width: Math.max(4 * panel.u, modelData.d * panel.pps); height: 6 * panel.u; radius: 3 * panel.u
                                        color: Qt.alpha(note.newest ? panel.markHue[note.newest] : parent.hue, sounding ? 0.7 : 0.28) }
                            Rectangle {
                                id: chip
                                anchors.verticalCenter: parent.top
                                x: -width / 2
                                width: Math.max(fret.implicitWidth + 6 * panel.u, height); height: Math.min(lane.gap * 0.62, 22 * panel.u)
                                radius: height / 2
                                color: note.sounding ? note.hue : note.newest ? Qt.alpha(panel.markHue[note.newest], 0.3) : panel.c.background
                                border.width: Math.max(1, (note.chosen ? 3 : note.newest || modelData.missed ? 2.5 : 1.5) * panel.u)
                                border.color: note.chosen ? panel.c.bright_foreground : note.newest ? panel.markHue[note.newest]
                                              : modelData.missed ? panel.missHue : note.hue
                                Text { id: fret; anchors.centerIn: parent
                                       text: (note.chosen && panel.fretTyped ? panel.fretTyped + "_" : modelData.fret) + (modelData.tech || "")
                                       color: note.sounding ? panel.c.background : panel.c.bright_foreground
                                       font { family: panel.fontFamily; pixelSize: Math.min(13 * panel.u, lane.gap * 0.4); bold: true
                                              underline: modelData.edited || modelData.added } }
                                MouseArea { anchors.fill: parent; anchors.margins: -3 * panel.u; cursorShape: Qt.PointingHandCursor
                                            onClicked: panel.select(note.chosen ? "" : modelData.id) }
                            }
                            Text {  // the newest mark's letter, for eyes that can't tell the colours apart
                                visible: !!panel.markLetter[note.newest]
                                anchors { left: chip.right; leftMargin: 1 * panel.u; bottom: chip.verticalCenter }
                                text: panel.markLetter[note.newest] || ""
                                color: panel.markHue[note.newest] || "transparent"
                                font { family: panel.fontFamily; pixelSize: 9 * panel.u; bold: true }
                            }
                            Row {  // the passes before it, faded by age
                                anchors { horizontalCenter: chip.horizontalCenter; top: chip.bottom; topMargin: 2 * panel.u }
                                spacing: 2 * panel.u
                                Repeater {
                                    model: note.ms.slice(1)
                                    Rectangle { required property var modelData; required property int index
                                                width: 4 * panel.u; height: width; radius: width / 2
                                                color: modelData ? panel.markHue[modelData] : "transparent"
                                                opacity: index === 0 ? 0.6 : 0.3 }
                                }
                            }
                        }
                    }
                }

                Rectangle {  // the string names, over the scrolling strip
                    width: 28 * panel.u; height: lane.height; color: panel.c.background
                    Repeater {
                        model: 7
                        Text { required property int index; y: lane.row(index + 1) - height / 2; x: 6 * panel.u; text: panel.names[index]
                               color: panel.c.dark_foreground; font { family: panel.fontFamily; pixelSize: 14 * panel.u; bold: true } }
                    }
                }
                Rectangle { x: lane.playX; width: Math.max(2, 2 * panel.u); height: lane.height; color: panel.live ? panel.c.green : panel.c.yellow }

                Text {
                    anchors.centerIn: parent
                    width: parent.width * 0.7
                    visible: panel.list.length === 0
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.Wrap
                    text: panel.st.status || "No notes here"
                    color: panel.c.dark_foreground
                    font { family: panel.fontFamily; pixelSize: 15 * panel.u }
                }
            }

            // the last pass, in numbers and two or three plain lines (pass_marks.py: no AI)
            Rectangle {
                Layout.fillWidth: true
                visible: !!panel.lastPass
                implicitHeight: passCol.implicitHeight + 16 * panel.u
                radius: 10 * panel.u
                color: panel.c.dark_background
                ColumnLayout {
                    id: passCol
                    anchors { left: parent.left; right: parent.right; top: parent.top; margins: 8 * panel.u; leftMargin: 12 * panel.u }
                    spacing: 4 * panel.u
                    RowLayout {
                        spacing: 12 * panel.u
                        Text { text: "LAST PASS" + (panel.lastPass && panel.lastPass.when ? " · " + panel.lastPass.when : "")
                               color: panel.c.cyan; font { family: panel.fontFamily; pixelSize: 12 * panel.u; bold: true; letterSpacing: 1 * panel.u } }
                        Text { visible: !!panel.lastPass && panel.lastPass.speed !== null && panel.lastPass.speed !== undefined
                               text: panel.lastPass ? Math.round(panel.lastPass.speed * 100) + " %" : ""
                               color: panel.c.foreground; font { family: panel.fontFamily; pixelSize: 12 * panel.u } }
                        Text { visible: !!panel.lastPass && panel.lastPass.score !== null && panel.lastPass.score !== undefined
                               text: panel.lastPass ? "score " + panel.lastPass.score + (panel.lastPass.clean ? " · clean" : "") : ""
                               color: panel.c.bright_foreground; font { family: panel.fontFamily; pixelSize: 12 * panel.u; bold: true } }
                        Text { visible: !!panel.lastPass && panel.lastPass.abs_ms !== null && panel.lastPass.abs_ms !== undefined
                               text: panel.lastPass ? "±" + Math.round(panel.lastPass.abs_ms) + " ms" : ""
                               color: panel.c.foreground; font { family: panel.fontFamily; pixelSize: 12 * panel.u } }
                        Repeater {  // the marks counted, which is also the colours' key
                            model: ["hit", "early", "late", "wrong", "missed"]
                            Row {
                                required property string modelData
                                spacing: 4 * panel.u
                                Rectangle { width: 9 * panel.u; height: width; radius: width / 2; color: panel.markHue[modelData]; anchors.verticalCenter: parent.verticalCenter }
                                Text { text: (panel.lastPass ? panel.lastPass.counts[modelData] : 0) + " " + modelData + (modelData === "wrong" ? " (rough)" : "")
                                       color: panel.c.foreground; font { family: panel.fontFamily; pixelSize: 12 * panel.u } }
                            }
                        }
                    }
                    Repeater {
                        model: panel.lastPass ? panel.lastPass.lines : []
                        Text { required property string modelData; Layout.fillWidth: true; wrapMode: Text.Wrap
                               text: "• " + modelData; color: panel.c.bright_foreground
                               font { family: panel.fontFamily; pixelSize: 14 * panel.u } }
                    }
                }
            }

            Text {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: panel.selNote
                      ? "Note " + (panel.selNote.string ? panel.names[panel.selNote.string - 1] + " string, fret " + panel.selNote.fret : "") + (panel.selNote.tech ? " " + panel.selNote.tech : "")
                        + " · type a fret · ↑↓ a semitone · Shift+↑↓ another string · T technique · ←→ next note · Del deletes · L listen · V verify the bar · Esc done · Ctrl+Z undoes"
                      : (panel.st.message ? panel.st.message + " · " : "")
                        + (panel.list.length && panel.st.status ? panel.st.status + " · " : "")
                        + (panel.sec && panel.sec.marks && panel.sec.marks.length
                           ? "▲: a note you missed in at least half of your last " + panel.sec.weak_passes + " passes; WEAK 1–3: your weakest bars. " : "")
                        + (panel.live ? "Following Practice. " : "SW1 in bank 9 plays it; drag to read ahead. ")
                        + "Tap a bar's number to loop it (again: wider). Click a note to correct it, double-click a string to add one; ✓ marks a bar checked by ear, ♪ plays it as the tab says, then the record. "
                        + "Transcribed from the record's guitar stem with a suggested fingering, not the record's tab."
                color: panel.selNote ? panel.c.foreground : panel.c.dark_foreground
                font { family: panel.fontFamily; pixelSize: 12 * panel.u }
            }
        }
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
