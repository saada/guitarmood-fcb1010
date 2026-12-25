import QtQuick
import QtQuick.Effects

// The signal path drawn as real gear, left to right, cabled together: the guitar, stompboxes
// with their recorded knob settings, a wah, the amp head, the cab, and the time-based effects.
// Lit = in the sound now (LED on); bypassed = in the dark, LED off; "?" = unknown until the next
// press. Colours are the real pedals' and amps' (gear.py), so a TS9 is green.
//
// The signal path (D119): a lit cable runs from the guitar through every piece that's on, and drops to the
// board's bottom edge to pass under what's off. While the tuner mutes the rig it goes dark after the tuner.
//
// Motion (D119, all of it from Fx, none of it idle): a stomp (the FCB's or a click) presses the pedal down,
// lights its LED and sends one flash of light down the cable from there; another sound deals its gear onto the board left to
// right; knobs turn to where the new sound has them. A gear's item is kept from one state to the next (the Repeater
// counts, the item reads its own entry), so a press or a knob redraws what changed, not the board.
//
// Size (experiments D92): everything is drawn in `s`, the board's own unit. The board asks its
// container for `implicitHeight` (Main's u, never under the readable minimum sMin); a container
// that gives it another height gets the board scaled to fill it. A pedal is the same size in every
// bank, however long the chain: one longer than the card scrolls sideways (wheel or drag), with a
// fade at the edge that hides. Every knob sits in a column of the same width on one baseline, and a
// pedal with more knobs is wider, like the real thing.
//
// Text (D96): never under Ui.minFont (11 px), whatever s is. On a short slot (s under ~1.5) the
// text keeps its size and the gear makes room for it: a knob's column widens to its label (and to
// Ui.minTouch, so every knob is a finger's width), the pedal with it, and a stompbox's LED, name
// and brand flow down under its knobs, the brand line giving way when it would reach the footswitch.
Item {
    id: board
    required property var chain   // rig.state.chain (each entry has .gear)
    property var c: Ui.c                 // the palette (Main.qml passes win.c, the knob test theme.palette())
    property real u: Ui.scale            // Main's unit: only the implicit height asks for it
    property string fontFamily: Ui.font
    property int pulse: 0      // the rig's press counter: a press flashes the gear it landed on
    property int lastSw: 0     // the footswitch that press was
    property bool tuning: false
    signal vibe(string kind)   // "+ PEDAL": ask VIBE for a new pedal on the playing preset
    signal said(string text)   // a reset, for the window's toast
    signal resetting(var knobs)  // knobs going back as shipped: each one animates back

    readonly property real span: 140                 // the board's height in s: a pedal (124) + its switch tag + air
    readonly property real sMin: 0.85                // the readable minimum: knob labels at ~6.5 px, names at 10
    readonly property real sMax: 2.4
    readonly property real s0: Math.max(sMin, Math.min(sMax, u * 1.2))  // what Main's u asks for
    implicitHeight: span * s0
    readonly property real s: height > 0 ? Math.min(sMax, height / span) : s0
    readonly property real h: 124 * s
    clip: true
    function fpx(n) { return Math.max(Ui.minFont, n * s) }  // a font size drawn in s, never under the floor

    FontMetrics { id: labelFm; font { family: board.fontFamily; pixelSize: 100; bold: true } }

    // ---------------------------------------------------------------- the sound on the board, and when it changes
    // `sound`: which preset plays, as far as the rig's state says. A knob turned for one sound is never kept on another.
    readonly property string sound: {
        const st = typeof rig !== "undefined" && rig && rig.state ? rig.state : ({})
        return (st.bank === undefined ? "" : st.bank) + "|" + (st.playing || "")
    }
    readonly property string pieces: (chain || []).map(e => (e.role || "") + (e.side || "") + ((e.gear || {}).model || "")).join("|")
    readonly property int tunerAt: (chain || []).findIndex(e => e.role === "tuner")
    property string dealtSound: ""
    property string dealtPieces: ""
    property int pressesSeen: 0
    signal dealt(bool gear)       // another sound: its gear comes in (gear: other pieces, not only other settings)
    signal stomped(int sw, int at)
    function settle() {  // once per change, after pulse, lastSw and chain have all landed
        const other = sound !== dealtSound || pieces !== dealtPieces
        if (other) {
            const gear = pieces !== dealtPieces
            dealtSound = sound; dealtPieces = pieces
            scrollTo(0)
            dealt(gear)
        }
        if (pulse === pressesSeen) return
        pressesSeen = pulse
        const at = (chain || []).findIndex(e => e.sw > 0 && e.sw === lastSw)
        if (at < 0) return
        stomped(lastSw, at)
        if (!other) reveal(at)
    }
    onSoundChanged: Qt.callLater(settle)
    onPiecesChanged: Qt.callLater(settle)
    onPulseChanged: Qt.callLater(settle)
    Component.onCompleted: { dealtSound = sound; dealtPieces = pieces; pressesSeen = pulse }
    function scrollTo(x) {
        glide.stop()
        const to = Math.max(0, Math.min(scroller.contentWidth - scroller.width, x))
        if (Math.abs(to - scroller.contentX) < 1) return
        if (Fx.off) { scroller.contentX = to; return }
        glide.to = to
        glide.start()
    }
    function reveal(i) {  // a pedal stomped out of sight comes into view, unless a hand is on the board
        const it = gearRow.itemAt(i)
        if (!it || scroller.dragging || (hot && hot.busy)) return
        const x0 = row.x + it.x, x1 = x0 + it.width, pad = 40 * s
        if (x0 < scroller.contentX) scrollTo(x0 - pad)
        else if (x1 > scroller.contentX + scroller.width) scrollTo(x1 + pad - scroller.width)
    }
    NumberAnimation { id: glide; target: scroller; property: "contentX"; duration: Fx.swap; easing.type: Fx.out }

    property Item hot: null    // the knob under the mouse or being turned: its readout, Backspace resets it

    // ---------------------------------------------------------------- knob values, shared
    function readout(live, v) {
        return live.unit === "%" ? (Math.round(v * 1000) / 10) + "%"
             : live.unit === "Hz" ? (v >= 1000 ? (Math.round(v / 10) / 100) + "k" : Math.round(v) + "Hz")
             : (Math.round(v * 100) / 100) + (live.unit || "")
    }
    function isOff(live) {
        return !!live && live.def !== undefined && live.def !== null && Math.abs(live.v - live.def) > live.step / 100
    }
    function offKnobs(gears) {  // [{knob, text}] of the live knobs off their default, on these pedals
        const out = []
        for (const g of gears)
            for (const k of (g && g.knobs) || [])
                if (k.live && isOff(k.live))
                    out.push({ knob: k.live.knob, text: (g.model || "") + " " + (k.name || "").toUpperCase() + " "
                               + readout(k.live, k.live.v) + " → " + readout(k.live, k.live.def) })
        return out
    }
    // Knobs back as shipped (rig.resetKnobs: their tone.csv cells as committed, heard like a turn)
    function resetKnobs(items, what) {
        if (!items.length) { said(what + ": already as shipped"); return }
        const names = items.map(i => i.knob)
        resetting(names)
        rig.resetKnobs(names)
        said("Reset " + items.map(i => i.text).join(", "))
    }
    function knobLabel(name) {  // a column holds 5 letters: the long names are shortened, as on real panels
        const short = { CONTOUR: "CNTR", SUSTAIN: "SUST", BALANCE: "BAL", PRESENCE: "PRES", FEEDBACK: "FDBK",
                        THRESHOLD: "THRSH", VOLUME: "VOL", OUTPUT: "OUT", TREBLE: "TREB", MIDDLE: "MID",
                        MASTER: "MSTR", BRIGHT: "BRITE", FILTER: "FLTR", SUSTAINER: "SUST" }
        const n = (name || "").toUpperCase()
        return short[n] || n
    }
    function labelEm(knobs) {  // the widest label on a pedal, per px of font size
        let most = 0
        for (const k of knobs || []) most = Math.max(most, labelFm.advanceWidth(knobLabel(k.name)) / 100)
        return Math.max(most, 0.6)
    }
    // one label size per pedal: its longest label fills its column, but never under the floor
    function labelPx(em, col) { return Math.max(Ui.minFont, Math.min(7.5 * s, (col - 1.5 * s) / em)) }
    // a knob's column: its share of the pedal in s, widened for its label and to a finger's width
    function knobPitch(em, col) { return Math.max(col, Ui.minTouch, Math.ceil(em * labelPx(em, col) + 2 * s)) }

    // ---------------------------------------------------------------- parts
    // A knob shows a setting the preset records. A live knob (spec.live: a knob of the repo's
    // knobs.py, which Vibe turns too) also turns: drag up/down or scroll (Shift: fine), and once the
    // turn settles the playing preset takes it live and keeps it in tone.csv (rig.setKnob, turns.py):
    // a delay's or room's MIX (experiments D90), the High Cut's FREQ (D91). A dot on its ring = off
    // its default (the preset as shipped, D92); double-click (or Backspace / Delete over it) puts it back.
    component Knob: Item {
        id: knob
        objectName: turns ? "knob-" + spec.live.knob : ""  // tests find a live knob by its name
        property var spec: ({})
        property real value: spec.value !== undefined ? spec.value : 5     // 0..10
        property string name: board.knobLabel(spec.name)
        property color cap: "#111"
        property color ink: "#eee"
        property color bg: "#555"        // what it's printed on: the off-default dot's outline
        property real d: 19 * board.s    // the cap
        property real pitch: 25 * board.s  // its column: every knob on a pedal gets the same
        property real labelPx: 7.5 * board.s  // and the same label size
        property int pedal: -1           // its pedal's index in the chain (the menu)
        readonly property real zone: 24 * board.s  // the cap's square, ring included: one baseline for every label
        readonly property bool turns: !!spec.live
        readonly property var live: spec.live || ({})
        property real turned: NaN   // the value while it's being turned (NaN = the preset's)
        property string turnedOn: ""  // the sound it was turned on: a turn never lands on the next one
        readonly property real cur: isNaN(turned) ? (live.v || 0) : turned
        readonly property real shown: turns ? Math.max(0, Math.min(10, (cur - live.lo) * live.dial)) : value
        property real drawn: shown    // the pointer: at the hand while it's dragged, else it turns there
        Behavior on drawn { enabled: Fx.on && !drag.pressed && !back.running; NumberAnimation { duration: Fx.quick; easing.type: Fx.out } }
        readonly property string says: turns ? board.readout(live, cur) : spec.text || ""
        readonly property bool hasDef: turns && live.def !== undefined && live.def !== null
        readonly property bool off: hasDef && Math.abs(cur - live.def) > live.step / 100
        readonly property bool hovered: drag.containsMouse || look.hovered
        readonly property bool busy: drag.pressed || send.running || back.running || applying
        readonly property bool applying: turns && !!rig.status.knob && rig.status.knob.phase === "applying"
                                         && (rig.status.knob.knobs || [rig.status.knob.knob]).indexOf(live.knob) >= 0
        width: pitch; height: zone + label.height + board.s
        onSpecChanged: if (!send.running && !drag.pressed && !back.running) turned = NaN  // the rig's answer
        onNameChanged: letGo()
        Connections { target: board; function onSoundChanged() { knob.letGo() } }
        function letGo() {  // another sound, or another knob in this place: an unfinished turn is dropped, not kept there
            if (isNaN(turned)) return
            send.stop(); throttle.stop(); back.stop()
            drag.held = true
            previewed = NaN; turned = NaN
        }
        function clamp(v) {
            const q = live.step / 10  // a tenth of a notch: the finest a turn lands on
            return Math.max(live.lo, Math.min(live.hi, Math.round(v / q) * q))
        }
        function nudge(notches) {
            back.stop()
            turnedOn = board.sound
            turned = clamp(cur + notches * live.step)
            send.restart()
        }
        function reset() {  // back as shipped, with a short turn back
            if (!turns) return
            if (!hasDef) { board.said(name + ": no shipped value to go back to"); return }
            if (!off) { board.said(name + ": already as shipped"); return }
            send.stop()
            const g = ((board.chain || [])[pedal] || {}).gear || {}
            board.resetKnobs([{ knob: live.knob, text: (g.model ? g.model + " " : "") + name + " " + board.readout(live, cur)
                                + " → " + board.readout(live, live.def) }], name)
        }
        Connections {
            target: board
            function onResetting(names) {
                if (!knob.turns || !knob.hasDef || names.indexOf(knob.live.knob) < 0) return
                send.stop()
                back.from = knob.cur; back.to = knob.live.def
                back.restart()
            }
        }
        NumberAnimation { id: back; target: knob; property: "turned"; duration: Fx.on ? Fx.swap : 0; easing.type: Fx.out
                          onFinished: knob.turned = NaN }
        // While it turns, the rig hears it (D97): rig.previewKnob at most every 30 ms (the High Cut's
        // CC, rigd's tail mix; a block inside TONE3000 has no preview). The value is kept once the turn
        // ends: a drag at its release, a wheel once it settles (shorter for a MIX that reloads, which
        // is heard only then; a knob with a live preview can wait, since it's heard already).
        property real previewed: NaN
        property real heardAt: 0  // when the rig last heard it, ms
        function preview() {
            if (isNaN(turned) || turned === previewed) return
            // by the clock, not by the timer alone: a Timer runs on the animations' time while something moves, and fired
            // up to 6 ms early (D119)
            const wait = Math.min(30, 30 - (Date.now() - heardAt))
            throttle.interval = wait > 0 ? wait : 30
            throttle.restart()
            if (wait > 0) return
            heardAt = Date.now()
            previewed = turned
            rig.previewKnob(live.knob, turned)
        }
        onTurnedChanged: if (turns && !isNaN(turned) && !back.running && !throttle.running) preview()
        Timer { id: throttle; interval: 30; onTriggered: knob.preview() }  // the last value of a burst goes too
        Timer {  // a wheel turn settles before the rig keeps it (a MIX reloads the preset)
            id: send
            interval: knob.live.how === "reload" ? 100 : 350
            onTriggered: knob.commit()
        }
        function commit() {
            send.stop()
            throttle.stop()
            previewed = NaN
            if (turnedOn !== board.sound) { turned = NaN; return }
            rig.setKnob(live.knob, cur)
        }
        MouseArea {
            id: drag
            enabled: knob.turns
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: enabled ? Qt.SizeVerCursor : Qt.ArrowCursor
            preventStealing: true
            property real y0: 0
            property real v0: 0
            property bool held: false
            onContainsMouseChanged: if (containsMouse) board.hot = knob; else if (board.hot === knob && !pressed) board.hot = null
            onPressed: mouse => { y0 = mouse.y; v0 = knob.cur; held = false; send.stop(); back.stop(); knob.turnedOn = board.sound; board.hot = knob }
            onPositionChanged: mouse => {
                if (!pressed || held) return
                const k = (mouse.modifiers & Qt.ShiftModifier) ? 0.05 : 0.2  // notches per pixel
                knob.turned = knob.clamp(v0 + (y0 - mouse.y) * k * knob.live.step)
            }
            onReleased: if (!held && !isNaN(knob.turned) && Math.abs(knob.turned - v0) > knob.live.step / 20) knob.commit()
            onDoubleClicked: knob.reset()
            onPressAndHold: mouse => {  // a long press that didn't turn: the pedal's menu
                if (!isNaN(knob.turned) && Math.abs(knob.turned - v0) > knob.live.step / 20) return
                held = true
                const p = mapToItem(board, mouse.x, mouse.y)
                board.openMenu(knob.pedal, p.x, p.y)
            }
            onWheel: wheel => {
                const notch = (wheel.angleDelta.y || wheel.angleDelta.x) / 120
                knob.nudge(notch * ((wheel.modifiers & Qt.ShiftModifier) ? 0.2 : 1))
                wheel.accepted = true
            }
        }
        HoverHandler {  // a recorded setting: its value under the mouse (a click still stomps the pedal)
            id: look
            enabled: !knob.turns && !!knob.spec.text
            onHoveredChanged: if (hovered) board.hot = knob; else if (board.hot === knob) board.hot = null
        }
        Rectangle {
            id: dial
            x: (knob.width - width) / 2; y: (knob.zone - height) / 2
            width: knob.d; height: width; radius: width / 2
            gradient: Gradient {
                GradientStop { position: 0; color: Qt.lighter(knob.cap, 1.8) }
                GradientStop { position: 1; color: knob.cap }
            }
            border.width: Math.max(1, board.s * 0.8)
            border.color: Qt.darker(knob.cap, 1.6)
            Rectangle {  // the pointer: 7 o'clock (0) to 5 o'clock (10), light on a dark cap whatever the pedal's ink
                id: pointer
                width: Math.max(1.5, 0.11 * dial.width); height: dial.height * 0.42
                radius: width / 2
                antialiasing: true
                color: knob.cap.hslLightness < 0.5 ? "#eeeeee" : "#111111"
                x: dial.width / 2 - width / 2; y: dial.height * 0.08
                transform: Rotation { origin.x: pointer.width / 2; origin.y: dial.height * 0.42; angle: -135 + knob.drawn * 27 }
            }
        }
        Rectangle {  // a knob that turns: a ring, brighter under the mouse or while it applies
            id: ring
            visible: knob.turns
            x: dial.x - (width - dial.width) / 2; y: dial.y - (height - dial.height) / 2
            width: dial.width + 4 * board.s; height: width; radius: width / 2
            color: "transparent"
            antialiasing: true
            border.width: Math.max(1, board.s)
            border.color: knob.ink
            opacity: knob.applying || drag.pressed ? 1 : drag.containsMouse ? 0.8 : knob.off ? 0.6 : 0.4
        }
        Rectangle {  // off its default: a dot on the ring at half past one, ink on the pedal's own colour
            objectName: knob.turns ? "knob-off-" + knob.live.knob : ""
            visible: knob.off
            width: Math.max(4, 5.5 * board.s); height: width; radius: width / 2
            antialiasing: true
            x: dial.x + dial.width / 2 + 0.7071 * ring.width / 2 - width / 2
            y: dial.y + dial.height / 2 - 0.7071 * ring.width / 2 - height / 2
            color: knob.ink
            border.width: Math.max(1, 0.8 * board.s); border.color: knob.bg
        }
        Text {
            id: label
            y: knob.zone + 0.5 * board.s
            width: knob.width
            horizontalAlignment: Text.AlignHCenter
            text: knob.name
            color: knob.ink
            elide: Text.ElideRight  // a guard: the column is already as wide as its pedal's longest label
            font { family: board.fontFamily; pixelSize: knob.labelPx; bold: true }
        }
    }

    component Led: Rectangle {
        property bool lit: false
        property bool unknown: false
        property color hue: "#ff3b30"
        width: unknown ? Math.max(9 * board.s, Ui.minFont + 4) : 9 * board.s; height: width; radius: width / 2
        color: lit ? hue : Qt.darker(hue, 3.2)
        border.width: Math.max(1, 0.8 * board.s)
        border.color: Qt.darker(hue, 2)
        onLitChanged: if (lit && Fx.on) bloom.restart()
        Rectangle {  // its light on the pedal; it blooms as it comes on
            id: halo
            anchors.centerIn: parent
            visible: parent.lit
            width: parent.width * 2.2; height: width; radius: width / 2
            color: Qt.alpha(parent.hue, 0.3)
            z: -1
        }
        NumberAnimation { id: bloom; target: halo; property: "scale"; from: 2; to: 1; duration: Fx.swap; easing.type: Fx.out }
        Text {
            anchors.centerIn: parent
            visible: parent.unknown
            text: "?"
            color: "white"
            font { family: board.fontFamily; pixelSize: board.fpx(8); bold: true }
        }
    }

    component Wire: Rectangle {  // a length of cable: its core lit while the signal runs in it, brighter as a flash passes
        property bool live: true
        property real surge: 0
        height: 3.5 * board.s; radius: Math.min(width, height) / 2
        color: live ? Qt.tint(board.c.accent, Qt.alpha(board.c.bright_foreground, surge)) : board.c.muted
    }

    // ---------------------------------------------------------------- the gear, one component a kind (`box`: its slot)
    component Shade: Rectangle {  // bypassed: the piece in the dark, its words still over it
        property Item box
        color: "#14151b"
        opacity: 0.74 * (1 - box.glow)
        visible: opacity > 0
    }

    component Jack: Rectangle {  // the guitar, lying on the board with its cable into the first pedal
        property Item box
        width: 158 * board.s; height: board.h
        radius: 12 * board.s
        color: board.c.lighter_background
        border.width: Math.max(1, 1.5 * board.s)
        border.color: board.c.yellow
        GuitarArt {
            anchors { left: parent.left; right: parent.right; top: parent.top; margins: 4 * board.s }
            height: jackWords.y - 6 * board.s
            horizontal: true
            look: box.g.look || ({})
            image: box.g.image || ""
        }
        Column {
            id: jackWords
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 8 * board.s; bottomMargin: 6 * board.s }
            Text {
                width: parent.width
                text: box.g.model || ""
                color: board.c.bright_foreground
                elide: Text.ElideRight
                font { family: board.fontFamily; pixelSize: board.fpx(13); bold: true }
            }
            Text {
                width: parent.width
                text: box.g.sub || ""
                color: board.c.yellow
                elide: Text.ElideRight
                font { family: board.fontFamily; pixelSize: board.fpx(10); bold: true }
            }
        }
    }

    component Stomp: Rectangle {  // a stompbox: wider with more knobs (a column each), every part on the same line in every pedal
        id: stomp
        property Item box
        width: Math.max(88 * board.s, box.n * box.pitch + 12 * board.s); height: board.h
        radius: 10 * board.s
        gradient: Gradient {
            GradientStop { position: 0; color: Qt.lighter(stomp.box.g.body || "#555", 1.18) }
            GradientStop { position: 1; color: Qt.darker(stomp.box.g.body || "#555", 1.25) }
        }
        border.width: Math.max(1, (box.on ? 2 : 1) * board.s)
        border.color: box.on ? Qt.lighter(box.light, 1.25) : Qt.darker(box.g.body || "#555", 1.6)
        // top to bottom: the knobs (or a tuner's meter), the LED, the name and brand, the
        // footswitch; each part under the one above when the text floor makes it taller
        readonly property real topBlock: box.g.meter ? 40 * board.s : 9 * board.s + stompKnobs.height
        Shade { box: stomp.box; anchors { fill: parent; margins: stomp.border.width } radius: parent.radius - stomp.border.width }
        Row {  // knobs along the top, under the switch tag
            id: stompKnobs
            anchors { top: parent.top; horizontalCenter: parent.horizontalCenter; topMargin: 9 * board.s }
            Repeater {
                model: stomp.box.n
                Knob {
                    spec: (stomp.box.g.knobs || [])[index] || ({})
                    cap: "#151515"; ink: stomp.box.ink; bg: stomp.box.g.body || "#555"
                    d: stomp.box.knobD; pitch: stomp.box.pitch; labelPx: stomp.box.labelPx; pedal: stomp.box.at
                }
            }
        }
        Led {
            id: stompLed
            anchors { horizontalCenter: parent.horizontalCenter; top: parent.top
                      topMargin: Math.max(47 * board.s, stomp.topBlock + 3 * board.s) }
            lit: stomp.box.on; unknown: stomp.box.unknown
        }
        Rectangle {  // a tuner's LED meter (flat · in tune · sharp)
            visible: !!stomp.box.g.meter
            anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: 10 * board.s }
            width: parent.width - 16 * board.s; height: 30 * board.s
            radius: 4 * board.s
            color: "#0c0c0e"
            border.width: Math.max(1, board.s); border.color: "#444"
            Row {
                anchors.centerIn: parent
                spacing: 2.5 * board.s
                Repeater {
                    model: stomp.box.g.meter ? 9 : 0
                    Rectangle {
                        width: 4.5 * board.s; height: (index === 4 ? 16 : 11) * board.s
                        anchors.verticalCenter: parent.verticalCenter
                        radius: 1.5 * board.s
                        color: index === 4 ? "#36d66b" : "#e0453a"
                        opacity: stomp.box.on ? (index === 4 ? 1 : 0.55) : 0.18
                    }
                }
            }
        }
        Column {
            id: stompName
            anchors { horizontalCenter: parent.horizontalCenter; top: parent.top
                      topMargin: Math.max(58.5 * board.s, stompLed.y + stompLed.height + 2.5 * board.s) }
            width: parent.width - 10 * board.s
            Text {
                id: stompModel
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                text: stomp.box.g.model || ""
                color: stomp.box.ink
                elide: Text.ElideRight
                font { family: board.fontFamily; pixelSize: board.fpx(12); bold: true }
            }
            Text {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                // the brand line gives way on a short slot rather than run into the footswitch
                visible: text.length > 0 && stompName.y + stompModel.height + implicitHeight <= footswitch.y - board.s
                readonly property string words: stomp.box.g.brand || stomp.box.g.sub || ""
                text: words === stomp.box.g.model ? "" : words  // "Delay" once is enough
                color: stomp.box.ink
                elide: Text.ElideRight
                font { family: board.fontFamily; pixelSize: board.fpx(8.5) }
            }
        }
        Rectangle {  // the footswitch: a collar on the pedal, the button sinks into it
            anchors.centerIn: footswitch
            width: footswitch.width + 5 * board.s; height: width; radius: width / 2
            color: "#3a3b40"
            border.width: Math.max(1, board.s); border.color: "#1d1e22"
        }
        Rectangle {
            id: footswitch
            objectName: "footswitch"
            anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 8 * board.s }
            width: 24 * board.s; height: width; radius: width / 2
            scale: 1 - 0.16 * stomp.box.down
            gradient: Gradient {
                GradientStop { position: 0; color: stomp.box.glow > 0.5 ? "#f2f2f2" : "#a9abb2" }
                GradientStop { position: 1; color: stomp.box.glow > 0.5 ? "#8a8a8a" : "#5c5e66" }
            }
            border.width: Math.max(1, board.s)
            border.color: "#55565c"
        }
    }

    component Treadle: Rectangle {  // a wah or a whammy: the treadle, a line of light where EXP A is
        id: tread
        property Item box
        readonly property var exp: typeof rig !== "undefined" && rig && rig.pedals && rig.pedals.expA ? rig.pedals.expA : ({})
        // as wide as its name and LED need (a WHAMMY at the text floor)
        width: Math.max(64 * board.s, wahName.implicitWidth + 30 * board.s); height: board.h
        radius: 10 * board.s
        color: box.g.body || "#1b1b1b"
        border.width: Math.max(1, (box.on ? 2 : 1) * board.s)
        border.color: box.on ? board.c.magenta : "#3a3a3a"
        Rectangle {  // the rubber treadle
            id: rubber
            anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: 10 * board.s }
            width: parent.width - 18 * board.s; height: parent.height - 44 * board.s
            radius: 6 * board.s
            color: "#2c2c2c"
            border.width: Math.max(1, board.s); border.color: "#444"
            Repeater {
                model: 6
                Rectangle { x: 6 * board.s; width: parent.width - 12 * board.s; height: 2 * board.s; y: 8 * board.s + index * (parent.height - 16 * board.s) / 6; color: "#3c3c3c" }
            }
            Rectangle {  // the foot: at the pedal's own position, never eased
                visible: tread.box.on && typeof tread.exp.value === "number"
                x: 4 * board.s; width: parent.width - 8 * board.s; height: 4 * board.s; radius: height / 2
                y: 4 * board.s + (1 - Math.max(0, Math.min(1, tread.exp.value || 0))) * (parent.height - 12 * board.s)
                color: board.c.magenta
            }
        }
        Shade { box: tread.box; anchors { fill: parent; margins: tread.border.width } radius: parent.radius - tread.border.width }
        Led { anchors { right: parent.right; bottom: parent.bottom; margins: 9 * board.s } lit: tread.box.on; unknown: tread.box.unknown; hue: "#ff3b30" }
        Column {  // its name, and for the whammy the pitch it's at now
            anchors { left: parent.left; bottom: parent.bottom; margins: 7 * board.s }
            Text {
                visible: tread.box.g.model === "Whammy"
                text: tread.exp.readout || ""  // live pitch
                color: "#f5f5f5"
                font { family: board.fontFamily; pixelSize: board.fpx(10); bold: true }
            }
            Text {
                id: wahName
                text: (tread.box.g.model || "Wah").toUpperCase()
                color: tread.box.ink
                font { family: board.fontFamily; pixelSize: board.fpx(tread.box.g.model === "Whammy" ? 9 : 11); bold: true; letterSpacing: 1.2 * board.s }
            }
        }
    }

    component Amp: Item {  // an amp head: its panel holds a column per knob and the LED, wider with more knobs
        id: amp
        property Item box
        width: Math.max(186 * board.s, box.n * box.pitch + 52 * board.s); height: board.h
        Rectangle {
            id: head
            anchors.verticalCenter: parent.verticalCenter
            width: parent.width; height: 100 * board.s
            radius: 8 * board.s
            color: amp.box.g.body || "#1a1a1a"
            border.width: Math.max(1, (amp.box.on ? 2 : 1) * board.s)
            border.color: amp.box.on ? board.c.orange : "#333"
            Rectangle {  // the control panel
                id: panel
                anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 7 * board.s }
                height: 46 * board.s
                radius: 4 * board.s
                color: amp.box.g.panel || "#3a3a3a"
            }
            Shade { box: amp.box; anchors { fill: parent; margins: head.border.width } radius: parent.radius - head.border.width }
            Row {
                anchors { left: panel.left; verticalCenter: panel.verticalCenter; leftMargin: 6 * board.s }
                Repeater {
                    model: amp.box.n
                    Knob {
                        spec: (amp.box.g.knobs || [])[index] || ({})
                        cap: "#121212"; ink: amp.box.ink; bg: amp.box.g.panel || "#3a3a3a"
                        d: amp.box.knobD; pitch: amp.box.pitch; labelPx: amp.box.labelPx; pedal: amp.box.at
                    }
                }
            }
            Led { anchors { right: panel.right; verticalCenter: panel.verticalCenter; rightMargin: 10 * board.s } lit: amp.box.on; unknown: amp.box.unknown; hue: "#ff2a1a" }
            Text {  // the logo
                id: logo
                anchors { left: parent.left; top: parent.top; leftMargin: 10 * board.s; topMargin: 7 * board.s }
                width: Math.min(implicitWidth, parent.width * 0.45)
                elide: Text.ElideRight
                text: amp.box.g.brand || "AMP"
                color: amp.box.g.logo || "#e0e0e0"
                font { family: board.fontFamily; pixelSize: board.fpx(13); bold: true; italic: amp.box.g.brand === "Marshall" || amp.box.g.brand === "Fender" }
            }
            Column {
                anchors { right: parent.right; top: parent.top; rightMargin: 10 * board.s; topMargin: 6 * board.s
                          left: logo.right; leftMargin: 10 * board.s }
                Text {
                    width: parent.width; horizontalAlignment: Text.AlignRight
                    text: amp.box.g.model || ""
                    color: "#e8e8e8"; elide: Text.ElideRight
                    font { family: board.fontFamily; pixelSize: board.fpx(12); bold: true }
                }
                Text {
                    width: parent.width; horizontalAlignment: Text.AlignRight
                    text: (amp.box.m.side ? "right · " : "") + (amp.box.g.sub || "")
                    color: "#a8a8a8"; elide: Text.ElideRight
                    font { family: board.fontFamily; pixelSize: board.fpx(9) }
                }
            }
        }
    }

    component Cab: Rectangle {  // a cab: grille and speakers
        id: cab
        property Item box
        width: 98 * board.s; height: board.h
        radius: 8 * board.s
        color: "#161616"
        border.width: Math.max(1, (box.on ? 2 : 1) * board.s)
        border.color: box.on ? board.c.accent : "#333"
        Rectangle {
            id: grille
            anchors { fill: parent; margins: 7 * board.s; bottomMargin: 26 * board.s }
            radius: 4 * board.s
            color: cab.box.g.body || "#2a2a2a"
            Grid {
                anchors.centerIn: parent
                columns: 2; spacing: 6 * board.s
                Repeater {
                    model: cab.box.g.speakers || 4
                    Rectangle {  // a speaker: its cone kicks as the flash gets here
                        width: Math.min(grille.width, grille.height * (cab.box.g.speakers === 2 ? 2 : 1)) / 2 - 8 * board.s
                        height: width; radius: width / 2
                        color: Qt.rgba(0, 0, 0, 0.22)
                        border.width: Math.max(1, board.s); border.color: Qt.rgba(0, 0, 0, 0.35)
                        Rectangle { anchors.centerIn: parent; width: parent.width * 0.3; height: width; radius: width / 2; color: Qt.rgba(0, 0, 0, 0.3)
                                    scale: 1 + 0.5 * cab.box.surge }
                    }
                }
            }
        }
        Shade { box: cab.box; anchors { fill: parent; margins: cab.border.width } radius: parent.radius - cab.border.width }
        Text {
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 6 * board.s }
            horizontalAlignment: Text.AlignHCenter
            text: (cab.box.m.side ? "R · " : "") + (cab.box.g.model || "") + (cab.box.g.sub ? " · " + cab.box.g.sub : "")
            color: "#cfcfcf"; elide: Text.ElideRight
            font { family: board.fontFamily; pixelSize: board.fpx(9); bold: true }
        }
    }

    component MenuItem: Rectangle {  // a line of a pedal's menu
        id: mi
        property string text: ""
        property string detail: ""
        property bool active: true
        signal picked()
        implicitWidth: Math.max(t1.implicitWidth, t2.implicitWidth) + 14 * board.s
        height: t1.implicitHeight + (detail ? t2.implicitHeight : 0) + 8 * board.s
        radius: 4 * board.s
        color: hit.containsMouse && active ? Qt.alpha(board.c.accent, 0.2) : "transparent"
        Text { id: t1; x: 7 * board.s; y: 4 * board.s; text: mi.text; color: mi.active ? board.c.bright_foreground : board.c.dark_foreground
               font { family: board.fontFamily; pixelSize: board.fpx(10); bold: true } }
        Text { id: t2; x: 7 * board.s; anchors.top: t1.bottom; visible: !!mi.detail; text: mi.detail
               color: mi.active ? board.c.yellow : board.c.dark_foreground
               width: mi.width - 14 * board.s; elide: Text.ElideRight
               font { family: board.fontFamily; pixelSize: board.fpx(8.5) } }
        MouseArea { id: hit; anchors.fill: parent; hoverEnabled: true; enabled: mi.active
                    cursorShape: mi.active ? Qt.PointingHandCursor : Qt.ArrowCursor
                    onClicked: mi.picked() }
    }

    // ---------------------------------------------------------------- the board
    Flickable {
        id: scroller
        anchors.fill: parent
        contentWidth: row.width + 4 * board.s
        contentHeight: height
        flickableDirection: Flickable.HorizontalFlick
        boundsBehavior: Flickable.StopAtBounds
        interactive: contentWidth > width
        onContentXChanged: menu.close()
        WheelHandler {  // the mouse wheel scrolls the chain sideways
            enabled: scroller.interactive
            onWheel: event => scroller.contentX = Math.max(0, Math.min(scroller.contentWidth - scroller.width,
                                                                       scroller.contentX - (event.angleDelta.y || event.angleDelta.x)))
        }
    Row {
        id: row
        x: 2 * board.s
        y: (board.height - board.span * board.s) / 2 + 10 * board.s  // room above for the switch tags
        Repeater {
            id: gearRow
            model: (board.chain || []).length  // a count, so a press or a knob keeps every item (their state can move)
            Item {
                id: slot
                objectName: "gear-" + index
                readonly property int at: index
                readonly property var m: (board.chain || [])[index] || ({})
                readonly property var g: m.gear || ({})
                readonly property bool on: m.on === true
                readonly property bool unknown: m.on === null || m.on === undefined
                readonly property bool through: on || unknown           // the signal goes through it, not under it
                readonly property var before: index > 0 ? (board.chain || [])[index - 1] || ({}) : null
                readonly property bool beforeThrough: !before || before.on !== false
                // the tuner mutes the rig: nothing past it
                readonly property bool reached: !board.tuning || board.tunerAt < 0 || index <= board.tunerAt
                readonly property int n: (g.knobs || []).length
                readonly property real col: (n <= 2 ? 30 : n <= 4 ? 25 : 22) * board.s   // a knob's column in s
                readonly property real em: board.labelEm(g.knobs)
                readonly property real pitch: board.knobPitch(em, col)                     // ... as drawn
                readonly property real labelPx: board.labelPx(em, col)
                readonly property real knobD: (n <= 4 ? 19 : 16) * board.s    // its cap
                // how lit it is: 1 in the sound, 0 bypassed. Its body goes dark and its ink light, so its words still read
                property real glow: on ? 1 : unknown ? 0.8 : 0
                Behavior on glow { enabled: Fx.on; NumberAnimation { duration: Fx.quick; easing.type: Fx.out } }
                readonly property color ink: glow > 0.5 ? (g.ink || "#eeeeee") : "#c4c8d4"
                readonly property color light: {  // the light it throws: its own colour, or the theme's for a black box
                    if (g.type === "amp") return board.c.orange
                    const b = Qt.color(g.body || "#555")
                    return b.hslSaturation > 0.25 && b.hslLightness > 0.2 ? Qt.lighter(b, 1.3) : board.c.accent
                }
                readonly property real cableW: index > 0 ? 12 * board.s : 0
                readonly property bool stomps: m.sw > 0 && (!board.tuning || m.role === "tuner")
                width: cableW + gear.width; height: board.h

                // ------------------------------------------------ what moves it
                property real surge: 0    // the flash of light passing (0..1)
                property real kick: 0     // the footswitch going down, from the pedal
                readonly property bool held: stompHit.pressed && stomps && (stompHit.pressedButtons & Qt.LeftButton)
                property real push: held ? 1 : 0    // ... from the mouse
                Behavior on push { enabled: Fx.on; NumberAnimation { duration: Fx.tap; easing.type: Fx.out } }
                readonly property real down: Math.max(kick, push)
                function flash(order) {
                    if (Fx.off) return
                    wait.duration = Math.max(0, Math.min(8, order)) * Fx.stagger
                    surgeAnim.restart()
                }
                SequentialAnimation {
                    id: surgeAnim
                    PauseAnimation { id: wait }
                    NumberAnimation { target: slot; property: "surge"; to: 1; duration: Fx.tap; easing.type: Fx.out }
                    NumberAnimation { target: slot; property: "surge"; to: 0; duration: Fx.quick }
                }
                SequentialAnimation {
                    id: kickAnim
                    NumberAnimation { target: slot; property: "kick"; from: 0; to: 1; duration: Fx.tap; easing.type: Fx.out }
                    NumberAnimation { target: slot; property: "kick"; to: 0; duration: Fx.quick; easing.type: Fx.out }
                }
                FxEnter { id: enter; order: slot.at; from: "above" }
                Connections {
                    target: board
                    function onDealt(gear) { if (gear) enter.play(); slot.flash(slot.at) }
                    function onStomped(sw, at) {
                        if (slot.m.sw === sw && Fx.on) kickAnim.restart()
                        if (slot.at >= at) slot.flash(slot.at - at)
                    }
                }

                // ------------------------------------------------ the signal's way here: over from the last piece, down where
                // it goes under one, up again where it goes into one
                Item {
                    id: path
                    readonly property real through: (board.h - 3.5 * board.s) / 2
                    readonly property real under: board.h + 0.5 * board.s
                    readonly property real from: slot.beforeThrough ? through : under
                    readonly property real to: slot.through ? through : under
                    readonly property real mid: slot.cableW / 2 + 1.75 * board.s
                    Wire { visible: slot.at > 0; y: path.from; width: path.mid; live: slot.reached; surge: slot.surge }
                    Wire { visible: slot.at > 0; y: path.to; x: path.mid - 3.5 * board.s; width: slot.cableW - x + (slot.through ? board.s : 0); live: slot.reached; surge: slot.surge }
                    Wire { visible: slot.at > 0 && path.from !== path.to; x: path.mid - width; y: Math.min(path.from, path.to)
                           width: 3.5 * board.s; height: Math.abs(path.to - path.from) + width; live: slot.reached; surge: slot.surge }
                    Wire { visible: !slot.through; x: slot.cableW - 3.5 * board.s; y: path.under; width: slot.width - x; live: slot.reached; surge: slot.surge }
                }

                // The gear IS the footswitch: click it to stomp (the same messages as the FCB), and a
                // press from either pushes it down. Its switch number sits on top, like tape on a board.
                // Right-click or a long press: its menu (reset the knobs).
                MouseArea {
                    id: stompHit
                    x: slot.cableW; width: parent.width - slot.cableW; height: parent.height
                    acceptedButtons: Qt.LeftButton | Qt.RightButton
                    hoverEnabled: true
                    cursorShape: slot.stomps ? Qt.PointingHandCursor : Qt.ArrowCursor
                    property bool held: false
                    onPressed: held = false
                    onPressAndHold: mouse => {
                        held = true
                        const p = mapToItem(board, mouse.x, mouse.y)
                        board.openMenu(slot.at, p.x, p.y)
                    }
                    onClicked: mouse => {
                        if (held) return
                        if (mouse.button === Qt.RightButton) {
                            const p = mapToItem(board, mouse.x, mouse.y)
                            board.openMenu(slot.at, p.x, p.y)
                        } else if (slot.stomps) rig.pressSwitch(slot.m.sw)
                    }
                }
                Item {  // the piece itself: over the mouse area, so a knob takes the mouse and the rest passes clicks down
                    id: gear
                    x: slot.cableW; width: gearLoader.width; height: board.h
                    scale: 1 - 0.025 * slot.down
                    transform: Translate {
                        y: (3 * slot.down - (stompHit.containsMouse && slot.stomps ? 2 : 0) * (1 - slot.down)) * board.s
                        Behavior on y { enabled: Fx.on && !kickAnim.running; NumberAnimation { duration: Fx.tap; easing.type: Fx.out } }
                    }
                    RectangularShadow {  // the light it throws on the board while it's in the sound
                        readonly property real inset: slot.g.type === "amp" ? 12 * board.s : 0  // a head is lower than a pedal
                        anchors { fill: gearLoader; topMargin: inset; bottomMargin: inset }
                        visible: opacity > 0
                        radius: 10 * board.s; blur: 14 * board.s
                        color: slot.light
                        opacity: slot.reached ? slot.glow * (0.4 + 0.5 * slot.surge) : 0
                    }
                    Loader {
                        id: gearLoader
                        height: board.h
                        sourceComponent: ({ jack: jackGear, wah: wahGear, amp: ampGear, cab: cabGear })[slot.g.type] || stompGear
                    }
                    Component { id: jackGear; Jack { box: slot } }
                    Component { id: stompGear; Stomp { box: slot } }
                    Component { id: wahGear; Treadle { box: slot } }
                    Component { id: ampGear; Amp { box: slot } }
                    Component { id: cabGear; Cab { box: slot } }
                    Rectangle {  // the switch number, centred on the gear's top edge
                        visible: slot.m.sw > 0
                        x: (parent.width - width) / 2
                        y: -height / 2
                        width: swText.implicitWidth + 9 * board.s; height: swText.implicitHeight + 3 * board.s
                        radius: height / 2
                        color: slot.on ? board.c.accent : board.c.background
                        border.width: Math.max(1, board.s)
                        border.color: slot.on ? board.c.accent : board.c.muted
                        Text {
                            id: swText
                            anchors.centerIn: parent
                            text: "SW" + slot.m.sw
                            color: slot.on ? board.c.background : board.c.foreground
                            font { family: board.fontFamily; pixelSize: board.fpx(9); bold: true; letterSpacing: 0.4 * board.s }
                        }
                    }
                }
            }
        }
        Item {  // the board's open end: + PEDAL asks VIBE for a TONE3000 capture in the playing preset's slot
            id: addPedal
            objectName: "add-pedal"
            visible: (board.chain || []).length > 0 && !board.tuning
            width: visible ? 12 * board.s + Math.max(66 * board.s, addWords.implicitWidth + 10 * board.s) : 0; height: board.h
            Wire { y: (board.h - height) / 2; width: 12 * board.s; live: false }
            Rectangle {
                x: 12 * board.s
                anchors.verticalCenter: parent.verticalCenter
                width: parent.width - x; height: 100 * board.s
                radius: 8 * board.s
                color: addHit.containsMouse ? Qt.rgba(1, 1, 1, 0.06) : "transparent"
                border.width: Math.max(1, 1.5 * board.s)
                border.color: addHit.containsMouse ? board.c.magenta : board.c.muted
                scale: addHit.pressed ? 0.95 : 1
                Behavior on scale { enabled: Fx.on; NumberAnimation { duration: Fx.tap; easing.type: Fx.out } }
                Column {
                    id: addWords
                    anchors.centerIn: parent
                    spacing: 2 * board.s
                    Item {  // a plus, drawn
                        anchors.horizontalCenter: parent.horizontalCenter
                        width: 22 * board.s; height: 30 * board.s
                        Rectangle { anchors.centerIn: parent; width: parent.width; height: 3.5 * board.s; radius: height / 2; color: addHit.containsMouse ? board.c.magenta : board.c.foreground }
                        Rectangle { anchors.centerIn: parent; width: 3.5 * board.s; height: parent.width; radius: width / 2; color: addHit.containsMouse ? board.c.magenta : board.c.foreground }
                    }
                    Text { anchors.horizontalCenter: parent.horizontalCenter; text: "Add pedal"; color: board.c.foreground
                           font { family: board.fontFamily; pixelSize: board.fpx(9); bold: true } }
                }
                MouseArea {
                    id: addHit
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: board.vibe("pedal")
                }
            }
        }
    }
    }
    component Edge: Rectangle {  // the chain goes on past this edge: it fades there, with an arrow
        property bool onward: true
        width: 30 * board.s; height: board.height
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: Qt.alpha(board.c.dark_background, onward ? 0 : 0.9) }
            GradientStop { position: 1; color: Qt.alpha(board.c.dark_background, onward ? 0.9 : 0) }
        }
        UiIcon { x: onward ? parent.width - width - 2 * board.s : 2 * board.s; anchors.verticalCenter: parent.verticalCenter
                 name: onward ? "arrow-right" : "arrow-left"; size: 18 * board.s; color: board.c.bright_foreground }
    }
    Edge { anchors.right: parent.right; visible: scroller.contentX + scroller.width < scroller.contentWidth - 2 }
    Edge { onward: false; visible: scroller.contentX > 2 }

    // ---------------------------------------------------------------- a knob's readout, on screen
    // While a live knob is under the mouse or turning: its value (and where it was shipped, if it's
    // off), under the knob, kept inside the board however far the chain has scrolled.
    Rectangle {
        id: bubble
        objectName: "knob-readout"
        readonly property Item k: board.hot
        visible: !!k && k.says !== "" && (k.hovered || k.busy) && !menu.visible
        readonly property point at: {
            scroller.contentX; row.y; board.width  // re-place on scroll and resize
            return k ? k.mapToItem(board, k.width / 2, k.zone) : Qt.point(0, 0)
        }
        width: bubbleText.implicitWidth + 12 * board.s; height: bubbleText.implicitHeight + 6 * board.s
        x: Math.max(2, Math.min(board.width - width - 2, at.x - width / 2))
        y: Math.min(board.height - height - 2, at.y + 11 * board.s)
        z: 20
        radius: height / 2
        color: Qt.alpha(board.c.background, 0.94)
        border.width: Math.max(1, board.s); border.color: k && k.off ? board.c.yellow : board.c.accent
        Text {
            id: bubbleText
            anchors.centerIn: parent
            text: !bubble.k ? "" : bubble.k.says
                    + (bubble.k.off && !bubble.k.busy ? " (shipped " + board.readout(bubble.k.live, bubble.k.live.def) + ", double-click to reset)" : "")
            color: board.c.bright_foreground
            // in the hand, the value is the thing to read
            font { family: board.fontFamily; pixelSize: board.fpx(bubble.k && bubble.k.busy ? 16 : 10); bold: true }
        }
    }
    Shortcut {  // the knob under the mouse back as shipped (0 is SW10's key in Main.qml, so not that)
        sequences: ["Backspace", "Delete"]
        enabled: !!board.hot && board.hot.turns && board.hot.hovered && !board.hot.busy
        onActivated: board.hot.reset()
    }

    // ---------------------------------------------------------------- a pedal's menu
    // Right-click or a long press on a pedal: put its knobs, or all the preset's, back as shipped.
    function openMenu(i, x, y) {
        const chain = board.chain || []
        if (i < 0 || i >= chain.length) return
        menu.gear = chain[i].gear || ({})
        menu.mine = offKnobs([menu.gear])
        menu.all = offKnobs(chain.map(e => e.gear))
        menu.ax = x; menu.ay = y
        menu.visible = true
    }
    MouseArea {  // a click anywhere else closes it
        anchors.fill: parent
        visible: menu.visible
        z: 29
        acceptedButtons: Qt.AllButtons
        onPressed: menu.close()
        onWheel: wheel => menu.close()
    }
    Rectangle {
        id: menu
        objectName: "pedal-menu"
        visible: false
        z: 30
        property var gear: ({})
        property var mine: []
        property var all: []
        property real ax: 0   // where it was asked for: it opens there, kept inside the board
        property real ay: 0
        x: Math.max(2, Math.min(board.width - width - 2, ax - 8 * board.s))
        y: Math.max(2, Math.min(board.height - height - 2, ay - 8 * board.s))
        readonly property bool hasLive: (gear.knobs || []).some(k => !!k.live)
        function close() { visible = false }
        width: menuCol.width + 8 * board.s
        height: menuCol.implicitHeight + 8 * board.s
        radius: 6 * board.s
        color: Qt.alpha(board.c.dark_background || board.c.background, 0.97)
        border.width: Math.max(1, board.s); border.color: board.c.muted
        Column {
            id: menuCol
            x: 4 * board.s; y: 4 * board.s
            width: Math.min(board.width - 12 * board.s, Math.max(resetPedal.visible ? resetPedal.implicitWidth : 0, resetPreset.implicitWidth))
            MenuItem {
                id: resetPedal
                objectName: "menu-reset-pedal"
                width: menuCol.width
                visible: menu.hasLive
                text: "Reset this pedal's knobs"
                detail: menu.mine.length ? menu.mine.map(m => m.text).join(", ") : "as shipped"
                active: menu.mine.length > 0
                onPicked: { menu.close(); board.resetKnobs(menu.mine, menu.gear.model || "this pedal") }
            }
            MenuItem {
                id: resetPreset
                objectName: "menu-reset-preset"
                width: menuCol.width
                text: "Reset all knobs on this preset"
                detail: menu.all.length ? menu.all.length + (menu.all.length === 1 ? " knob" : " knobs") + " turned since shipped" : "as shipped"
                active: menu.all.length > 0
                onPicked: { menu.close(); board.resetKnobs(menu.all, "this preset") }
            }
        }
    }
    Shortcut { sequence: "Escape"; enabled: menu.visible; onActivated: menu.close() }
    onChainChanged: menu.close()  // a new chain (a press, a knob landed): its lists would be stale
}
