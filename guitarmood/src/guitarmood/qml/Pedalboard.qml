import QtQuick

// The signal path drawn as real gear, left to right, cabled together: the guitar, stompboxes
// with their recorded knob settings, a wah, the amp head, the cab, and the time-based effects.
// Lit = in the sound now (LED on); bypassed = dimmed, LED dark; "?" = unknown until the next
// press. Colours are the real pedals' and amps' (gear.py), so a TS9 is green.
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
        readonly property real cur: isNaN(turned) ? (live.v || 0) : turned
        readonly property real shown: turns ? Math.max(0, Math.min(10, (cur - live.lo) * live.dial)) : value
        readonly property bool hasDef: turns && live.def !== undefined && live.def !== null
        readonly property bool off: hasDef && Math.abs(cur - live.def) > live.step / 100
        readonly property bool hovered: drag.containsMouse
        readonly property bool busy: drag.pressed || send.running || back.running || applying
        readonly property bool applying: turns && !!rig.status.knob && rig.status.knob.phase === "applying"
                                         && (rig.status.knob.knobs || [rig.status.knob.knob]).indexOf(live.knob) >= 0
        width: pitch; height: zone + label.height + board.s
        onSpecChanged: if (!send.running && !drag.pressed && !back.running) turned = NaN  // the rig's answer
        function clamp(v) {
            const q = live.step / 10  // a tenth of a notch: the finest a turn lands on
            return Math.max(live.lo, Math.min(live.hi, Math.round(v / q) * q))
        }
        function nudge(notches) {
            back.stop()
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
        NumberAnimation { id: back; target: knob; property: "turned"; duration: 260; easing.type: Easing.OutCubic
                          onFinished: knob.turned = NaN }
        // While it turns, the rig hears it (D97): rig.previewKnob at most every 30 ms (the High Cut's
        // CC, rigd's tail mix; a block inside TONE3000 has no preview). The value is kept once the turn
        // ends: a drag at its release, a wheel once it settles (shorter for a MIX that reloads, which
        // is heard only then; a knob with a live preview can wait, since it's heard already).
        property real previewed: NaN
        function preview() {
            if (isNaN(turned) || turned === previewed) return
            previewed = turned
            rig.previewKnob(live.knob, turned)
            throttle.restart()
        }
        onTurnedChanged: if (turns && !isNaN(turned) && !back.running && !throttle.running) preview()
        Timer { id: throttle; interval: 30; onTriggered: knob.preview() }  // the last value of a burst goes too
        Timer {  // a wheel turn settles before the rig keeps it (a MIX reloads the preset)
            id: send
            interval: knob.live.how === "reload" ? 150 : 350
            onTriggered: knob.commit()
        }
        function commit() {
            send.stop()
            throttle.stop()
            previewed = NaN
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
            onPressed: mouse => { y0 = mouse.y; v0 = knob.cur; held = false; send.stop(); back.stop(); board.hot = knob }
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
                transform: Rotation { origin.x: pointer.width / 2; origin.y: dial.height * 0.42; angle: -135 + knob.shown * 27 }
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
            opacity: knob.applying ? 0.9 : drag.containsMouse || drag.pressed ? 0.7 : knob.off ? 0.55 : 0.3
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
            opacity: 0.85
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
        Rectangle {
            anchors.centerIn: parent
            visible: parent.lit
            width: parent.width * 2.2; height: width; radius: width / 2
            color: Qt.rgba(parent.hue.r, parent.hue.g, parent.hue.b, 0.3)
            z: -1
        }
        Text {
            anchors.centerIn: parent
            visible: parent.unknown
            text: "?"
            color: "white"
            font { family: board.fontFamily; pixelSize: board.fpx(8); bold: true }
        }
    }

    component Cable: Item {  // a patch cable between two pieces of gear
        width: 12 * board.s; height: board.h
        Rectangle {
            anchors.verticalCenter: parent.verticalCenter
            width: parent.width; height: 5 * board.s; radius: height / 2
            color: "#1a1a1a"
            border.width: Math.max(1, board.s * 0.6)
            border.color: "#3a3a3a"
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
            model: board.chain || []
            Item {
              id: slotBox
              width: slot.implicitWidth; height: board.h
              readonly property real cableW: index > 0 ? 12 * board.s : 0
              readonly property bool stomps: modelData.sw > 0 && (!board.tuning || modelData.role === "tuner")
              // The gear IS the footswitch: click it to stomp (the same messages as the FCB), and a
              // press from either flashes it. Its switch number sits on top, like tape on a board.
              // Right-click or a long press: its menu (reset the knobs).
              MouseArea {
                  id: stompHit
                  x: slotBox.cableW; width: parent.width - slotBox.cableW; height: parent.height
                  acceptedButtons: Qt.LeftButton | Qt.RightButton
                  hoverEnabled: true
                  cursorShape: slotBox.stomps ? Qt.PointingHandCursor : Qt.ArrowCursor
                  property bool held: false
                  onPressed: held = false
                  onPressAndHold: mouse => {
                      held = true
                      const p = mapToItem(board, mouse.x, mouse.y)
                      board.openMenu(index, p.x, p.y)
                  }
                  onClicked: mouse => {
                      if (held) return
                      if (mouse.button === Qt.RightButton) {
                          const p = mapToItem(board, mouse.x, mouse.y)
                          board.openMenu(index, p.x, p.y)
                      } else if (slotBox.stomps) rig.pressSwitch(modelData.sw)
                  }
                  z: 5
              }
              Rectangle {  // hover sheen + press flash, over the gear
                  x: slotBox.cableW; width: parent.width - slotBox.cableW; height: parent.height
                  radius: 10 * board.s
                  color: "white"
                  opacity: stompHit.containsMouse && slotBox.stomps ? 0.07 : 0
                  z: 5.5  // over the gear (slot is z 5)
                  NumberAnimation on opacity { id: flashAnim; running: false; from: 0.5; to: 0; duration: 450; easing.type: Easing.OutCubic }
                  Connections {
                      target: board
                      function onPulseChanged() { if (modelData.sw > 0 && modelData.sw === board.lastSw) flashAnim.restart() }
                  }
              }
              Rectangle {  // the switch number, centred on the gear's top edge
                  visible: modelData.sw > 0
                  z: 6
                  x: slotBox.cableW + (parent.width - slotBox.cableW - width) / 2
                  y: -height / 2
                  width: swText.implicitWidth + 9 * board.s; height: swText.implicitHeight + 3 * board.s
                  radius: height / 2
                  color: slot.on ? board.c.accent : board.c.background
                  border.width: Math.max(1, board.s)
                  border.color: slot.on ? board.c.accent : board.c.muted
                  Text {
                      id: swText
                      anchors.centerIn: parent
                      text: "SW" + modelData.sw
                      color: slot.on ? board.c.background : board.c.foreground
                      font { family: board.fontFamily; pixelSize: board.fpx(9); bold: true; letterSpacing: 0.4 * board.s }
                  }
              }
            Row {
                id: slot
                z: 5  // over stompHit, so a MIX knob takes the mouse; the rest has no handler and passes clicks down
                readonly property var g: modelData.gear || ({})
                readonly property bool on: modelData.on === true
                readonly property bool unknown: modelData.on === null || modelData.on === undefined
                readonly property real dim: on || unknown ? 1 : 0.45
                readonly property int n: (g.knobs || []).length
                readonly property real col: (n <= 2 ? 30 : n <= 4 ? 25 : 22) * board.s   // a knob's column in s
                readonly property real em: board.labelEm(g.knobs)
                readonly property real pitch: board.knobPitch(em, col)                     // ... as drawn
                readonly property real labelPx: board.labelPx(em, col)
                readonly property real knobD: (n <= 4 ? 19 : 16) * board.s    // its cap
                readonly property int at: index
                Cable { visible: index > 0 }

                // the guitar, lying on the board with its cable into the first pedal
                Rectangle {
                    visible: slot.g.type === "jack"
                    width: visible ? 236 * board.s : 0; height: board.h
                    radius: 12 * board.s
                    color: board.c.lighter_background
                    border.width: Math.max(1, 1.5 * board.s)
                    border.color: board.c.yellow
                    GuitarArt {
                        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 4 * board.s; topMargin: 2 * board.s }
                        height: parent.height * 0.62
                        horizontal: true
                        look: slot.g.look || ({})
                        image: slot.g.image || ""
                    }
                    Text {
                        anchors { left: parent.left; bottom: parent.bottom; margins: 9 * board.s }
                        width: parent.width * 0.62
                        text: slot.g.model || ""
                        color: board.c.bright_foreground
                        elide: Text.ElideRight
                        font { family: board.fontFamily; pixelSize: board.fpx(13); bold: true }
                    }
                    Text {
                        anchors { right: parent.right; bottom: parent.bottom; margins: 9 * board.s }
                        horizontalAlignment: Text.AlignRight
                        width: parent.width * 0.36
                        text: slot.g.sub || ""
                        color: board.c.yellow
                        elide: Text.ElideRight
                        font { family: board.fontFamily; pixelSize: board.fpx(11); bold: true }
                    }
                }

                // a stompbox: wider with more knobs (a column each), every part on the same line in every pedal
                Rectangle {
                    id: stomp
                    visible: slot.g.type === "stomp"
                    width: visible ? Math.max(88 * board.s, slot.n * slot.pitch + 12 * board.s) : 0; height: board.h
                    radius: 10 * board.s
                    opacity: slot.dim
                    gradient: Gradient {
                        GradientStop { position: 0; color: Qt.lighter(slot.g.body || "#555", 1.18) }
                        GradientStop { position: 1; color: Qt.darker(slot.g.body || "#555", 1.25) }
                    }
                    border.width: Math.max(1, (slot.on ? 2 : 1) * board.s)
                    border.color: slot.on ? board.c.bright_foreground : Qt.darker(slot.g.body || "#555", 1.6)
                    Behavior on opacity { NumberAnimation { duration: 160 } }
                    // top to bottom: the knobs (or a tuner's meter), the LED, the name and brand, the
                    // footswitch; each part under the one above when the text floor makes it taller
                    readonly property real topBlock: slot.g.meter ? 40 * board.s : 9 * board.s + stompKnobs.height
                    Row {  // knobs along the top, under the switch tag
                        id: stompKnobs
                        anchors { top: parent.top; horizontalCenter: parent.horizontalCenter; topMargin: 9 * board.s }
                        Repeater {
                            model: slot.g.knobs || []
                            Knob {
                                spec: modelData
                                cap: "#151515"; ink: slot.g.ink || "#eee"; bg: slot.g.body || "#555"
                                d: slot.knobD; pitch: slot.pitch; labelPx: slot.labelPx; pedal: slot.at
                            }
                        }
                    }
                    Led {
                        id: stompLed
                        anchors { horizontalCenter: parent.horizontalCenter; top: parent.top
                                  topMargin: Math.max(47 * board.s, stomp.topBlock + 3 * board.s) }
                        lit: slot.on; unknown: slot.unknown
                    }
                    Rectangle {  // a tuner's LED meter (flat · in tune · sharp)
                        visible: !!slot.g.meter
                        anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: 10 * board.s }
                        width: parent.width - 16 * board.s; height: 30 * board.s
                        radius: 4 * board.s
                        color: "#0c0c0e"
                        border.width: Math.max(1, board.s); border.color: "#444"
                        Row {
                            anchors.centerIn: parent
                            spacing: 2.5 * board.s
                            Repeater {
                                model: 9
                                Rectangle {
                                    width: 4.5 * board.s; height: (index === 4 ? 16 : 11) * board.s
                                    anchors.verticalCenter: parent.verticalCenter
                                    radius: 1.5 * board.s
                                    color: index === 4 ? "#36d66b" : "#e0453a"
                                    opacity: slot.on ? (index === 4 ? 1 : 0.55) : 0.18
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
                            text: slot.g.model || ""
                            color: slot.g.ink || "#eee"
                            elide: Text.ElideRight
                            font { family: board.fontFamily; pixelSize: board.fpx(12); bold: true }
                        }
                        Text {
                            width: parent.width
                            horizontalAlignment: Text.AlignHCenter
                            // the brand line gives way on a short slot rather than run into the footswitch
                            visible: text.length > 0 && stompName.y + stompModel.height + implicitHeight <= footswitch.y - board.s
                            text: slot.g.brand || slot.g.sub || ""
                            color: slot.g.ink || "#eee"
                            opacity: 0.75
                            elide: Text.ElideRight
                            font { family: board.fontFamily; pixelSize: board.fpx(8.5); letterSpacing: 0.8 * board.s }
                        }
                    }
                    Rectangle {  // the footswitch
                        id: footswitch
                        anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 8 * board.s }
                        width: 24 * board.s; height: width; radius: width / 2
                        gradient: Gradient {
                            GradientStop { position: 0; color: "#e8e8e8" }
                            GradientStop { position: 1; color: "#8a8a8a" }
                        }
                        border.width: Math.max(1, board.s)
                        border.color: "#555"
                    }
                }

                // a wah: the treadle, tilted to EXP A's position
                Rectangle {
                    visible: slot.g.type === "wah"
                    // as wide as its name and LED need (a WHAMMY at the text floor)
                    width: visible ? Math.max(64 * board.s, wahName.implicitWidth + 30 * board.s) : 0; height: board.h
                    radius: 10 * board.s
                    opacity: slot.dim
                    color: slot.g.body || "#1b1b1b"
                    border.width: Math.max(1, (slot.on ? 2 : 1) * board.s)
                    border.color: slot.on ? board.c.magenta : "#3a3a3a"
                    Rectangle {  // the rubber treadle
                        anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: 10 * board.s }
                        width: parent.width - 18 * board.s; height: parent.height - 44 * board.s
                        radius: 6 * board.s
                        color: "#2c2c2c"
                        border.width: Math.max(1, board.s); border.color: "#444"
                        Repeater {
                            model: 6
                            Rectangle { x: 6 * board.s; width: parent.width - 12 * board.s; height: 2 * board.s; y: 8 * board.s + index * (parent.height - 16 * board.s) / 6; color: "#3c3c3c" }
                        }
                    }
                    Led { anchors { right: parent.right; bottom: parent.bottom; margins: 9 * board.s } lit: slot.on; hue: "#ff3b30" }
                    Column {  // its name, and for the whammy the pitch it's at now
                        anchors { left: parent.left; bottom: parent.bottom; margins: 7 * board.s }
                        Text {
                            visible: slot.g.model === "Whammy"
                            text: rig.pedals && rig.pedals.expA && rig.pedals.expA.readout ? rig.pedals.expA.readout : ""  // live pitch
                            color: "#f5f5f5"
                            font { family: board.fontFamily; pixelSize: board.fpx(10); bold: true }
                        }
                        Text {
                            id: wahName
                            text: (slot.g.model || "Wah").toUpperCase()
                            color: slot.g.ink || "#d8d8d8"
                            font { family: board.fontFamily; pixelSize: board.fpx(slot.g.model === "Whammy" ? 9 : 11); bold: true; letterSpacing: 1.2 * board.s }
                        }
                    }
                }

                // an amp head: its panel holds a column per knob and the LED, wider with more knobs
                Item {
                    visible: slot.g.type === "amp"
                    width: visible ? Math.max(186 * board.s, slot.n * slot.pitch + 52 * board.s) : 0; height: board.h
                    opacity: slot.dim
                    Rectangle {
                        anchors.verticalCenter: parent.verticalCenter
                        width: parent.width; height: 100 * board.s
                        radius: 8 * board.s
                        color: slot.g.body || "#1a1a1a"
                        border.width: Math.max(1, (slot.on ? 2 : 1) * board.s)
                        border.color: slot.on ? board.c.accent : "#333"
                        Rectangle {  // the control panel
                            anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 7 * board.s }
                            height: 46 * board.s
                            radius: 4 * board.s
                            color: slot.g.panel || "#3a3a3a"
                            Row {
                                anchors { left: parent.left; verticalCenter: parent.verticalCenter; leftMargin: 6 * board.s }
                                Repeater {
                                    model: slot.g.knobs || []
                                    Knob {
                                        spec: modelData
                                        cap: "#121212"; ink: slot.g.ink || "#eee"; bg: slot.g.panel || "#3a3a3a"
                                        d: slot.knobD; pitch: slot.pitch; labelPx: slot.labelPx; pedal: slot.at
                                    }
                                }
                            }
                            Led { anchors { right: parent.right; verticalCenter: parent.verticalCenter; rightMargin: 10 * board.s } lit: slot.on; hue: "#ff2a1a" }
                        }
                        Text {  // the logo
                            id: logo
                            anchors { left: parent.left; top: parent.top; leftMargin: 10 * board.s; topMargin: 7 * board.s }
                            width: Math.min(implicitWidth, parent.width * 0.45)
                            elide: Text.ElideRight
                            text: slot.g.brand || "AMP"
                            color: slot.g.logo || "#e0e0e0"
                            font { family: board.fontFamily; pixelSize: board.fpx(13); bold: true; italic: slot.g.brand === "Marshall" || slot.g.brand === "Fender" }
                        }
                        Column {
                            anchors { right: parent.right; top: parent.top; rightMargin: 10 * board.s; topMargin: 6 * board.s
                                      left: logo.right; leftMargin: 10 * board.s }
                            Text {
                                width: parent.width; horizontalAlignment: Text.AlignRight
                                text: slot.g.model || ""
                                color: "#e8e8e8"; elide: Text.ElideRight
                                font { family: board.fontFamily; pixelSize: board.fpx(12); bold: true }
                            }
                            Text {
                                width: parent.width; horizontalAlignment: Text.AlignRight
                                text: (modelData.side ? "right · " : "") + (slot.g.sub || "")
                                color: "#a8a8a8"; elide: Text.ElideRight
                                font { family: board.fontFamily; pixelSize: board.fpx(9) }
                            }
                        }
                    }
                }

                // a cab: grille and speakers
                Rectangle {
                    visible: slot.g.type === "cab"
                    width: visible ? 98 * board.s : 0; height: board.h
                    radius: 8 * board.s
                    opacity: slot.dim
                    color: "#161616"
                    border.width: Math.max(1, (slot.on ? 2 : 1) * board.s)
                    border.color: slot.on ? board.c.accent : "#333"
                    Rectangle {
                        id: grille
                        anchors { fill: parent; margins: 7 * board.s; bottomMargin: 26 * board.s }
                        radius: 4 * board.s
                        color: slot.g.body || "#2a2a2a"
                        Grid {
                            anchors.centerIn: parent
                            columns: 2; spacing: 6 * board.s
                            Repeater {
                                model: slot.g.speakers || 4
                                Rectangle {
                                    width: Math.min(grille.width, grille.height * (slot.g.speakers === 2 ? 2 : 1)) / 2 - 8 * board.s
                                    height: width; radius: width / 2
                                    color: Qt.rgba(0, 0, 0, 0.22)
                                    border.width: Math.max(1, board.s); border.color: Qt.rgba(0, 0, 0, 0.35)
                                    Rectangle { anchors.centerIn: parent; width: parent.width * 0.3; height: width; radius: width / 2; color: Qt.rgba(0, 0, 0, 0.3) }
                                }
                            }
                        }
                    }
                    Text {
                        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 6 * board.s }
                        horizontalAlignment: Text.AlignHCenter
                        text: (modelData.side ? "R · " : "") + (slot.g.model || "") + (slot.g.sub ? " · " + slot.g.sub : "")
                        color: "#cfcfcf"; elide: Text.ElideRight
                        font { family: board.fontFamily; pixelSize: board.fpx(9); bold: true }
                    }
                }
            }
            }
        }
        Item {  // the board's open end: + PEDAL asks VIBE for a TONE3000 capture in the playing preset's slot
            id: addPedal
            objectName: "add-pedal"
            visible: (board.chain || []).length > 0 && !board.tuning
            width: visible ? 84 * board.s : 0; height: board.h
            Cable {}
            Rectangle {
                x: 12 * board.s
                anchors.verticalCenter: parent.verticalCenter
                width: 66 * board.s; height: 100 * board.s
                radius: 8 * board.s
                color: addHit.containsMouse ? Qt.rgba(1, 1, 1, 0.06) : "transparent"
                border.width: Math.max(1, 1.5 * board.s)
                border.color: addHit.containsMouse ? board.c.magenta : board.c.muted
                opacity: addHit.containsMouse ? 1 : 0.7
                Column {
                    anchors.centerIn: parent
                    spacing: 2 * board.s
                    Text { anchors.horizontalCenter: parent.horizontalCenter; text: "+"; color: addHit.containsMouse ? board.c.magenta : board.c.foreground
                           font { family: board.fontFamily; pixelSize: 30 * board.s; bold: true } }
                    Text { anchors.horizontalCenter: parent.horizontalCenter; text: "PEDAL"; color: board.c.foreground
                           font { family: board.fontFamily; pixelSize: board.fpx(9); bold: true; letterSpacing: 1 * board.s } }
                    Text { anchors.horizontalCenter: parent.horizontalCenter; text: "✦ vibe"; color: board.c.magenta
                           font { family: board.fontFamily; pixelSize: board.fpx(8) } }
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
    Rectangle {  // more chain to the right
        anchors { right: parent.right; top: parent.top; bottom: parent.bottom }
        width: 48 * board.s
        visible: scroller.contentX + scroller.width < scroller.contentWidth - 2
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: "transparent" }
            GradientStop { position: 1; color: board.c.background }
        }
        Text { anchors { right: parent.right; verticalCenter: parent.verticalCenter; rightMargin: 4 * board.s }
               // a hint drawn over the faded pedal under it, on purpose: that pedal is a scroll away
               property var audit: ["overlap"]
               text: "›"; color: board.c.foreground; font { family: board.fontFamily; pixelSize: 26 * board.s; bold: true } }
    }
    Rectangle {  // more chain to the left
        anchors { left: parent.left; top: parent.top; bottom: parent.bottom }
        width: 48 * board.s
        visible: scroller.contentX > 2
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: board.c.background }
            GradientStop { position: 1; color: "transparent" }
        }
    }

    // ---------------------------------------------------------------- a knob's readout, on screen
    // While a live knob is under the mouse or turning: its value (and where it was shipped, if it's
    // off), under the knob, kept inside the board however far the chain has scrolled.
    Rectangle {
        id: bubble
        objectName: "knob-readout"
        readonly property Item k: board.hot
        visible: !!k && k.turns && (k.hovered || k.busy) && !menu.visible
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
            text: !bubble.k || !bubble.k.turns ? ""
                  : board.readout(bubble.k.live, bubble.k.cur)
                    + (bubble.k.off && !bubble.k.busy ? "  ·  shipped " + board.readout(bubble.k.live, bubble.k.live.def) + "  ·  double-click" : "")
            color: board.c.bright_foreground
            font { family: board.fontFamily; pixelSize: board.fpx(9.5); bold: true }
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
