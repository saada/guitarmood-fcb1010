import QtQuick
import QtQuick.Layouts
import QtQuick.Effects

// The foot strip (experiments D99): the FCB1010 as it is under the owner's feet right now, read from
// 2 m. The pedal has no display beyond a bank number, so this is it: the real 2x5 layout (SW6-10 on
// top, SW1-5 below), each switch's job in the bank the pedal is in and its light, then UP / DOWN and
// EXP A / B. Every effect's state is on screen at once, in the pedal's order, with no scrolling.
//
// What each switch does comes from the state (rig.state.foot: rig.py's layout in a preset bank, the
// router's practice table in bank 9, state.py foot()), never from this file, so a layout change shows
// by itself. A lit switch is a filled LED, a glowing cell and a bright label; an unlit one an outlined
// LED and a plain label, so a state never rests on colour alone. A press (the pedal's or the screen's) makes
// its cell sink and spring back with a ring of light, so the screen answers the foot at once (D119).
//
//   FootStrip { foot: rig.state.foot; up: rig.state.up; down: rig.state.down; pedals: rig.pedals
//               pulse: rig.state.presses; onPressed: cell => …; onStepTo: bank => rig.loadBank(bank) }
//
// compact (D106 follow-up: LEARN while the note highway is up): one row, the five switches the feet press
// in LEARN (SW1-5) and EXP B's volume; the top row (SW6-10's effects) is a line of names in the head, a lit
// one with its LED. Main.qml gives it about half the height and the lanes the rest.
Item {
    id: strip
    objectName: "footStrip"
    property var foot: ({})
    property var up: null
    property var down: null
    property var pedals: ({})
    property int pulse: 0
    property bool tuning: false
    property bool compact: false
    signal pressed(var cell)
    signal stepTo(int bank)

    readonly property string mode: foot && foot.mode ? foot.mode : "play"
    readonly property var cells: foot && foot.cells ? foot.cells : []
    function cellOf(sw) { for (var i = 0; i < cells.length; i++) if (cells[i].sw === sw) return cells[i]; return ({ sw: sw, kind: "empty", label: "—" }) }
    function hue(s) {
        if (!s) return Ui.c.accent
        if (s.kind === "job") return Ui.c.cyan
        if (s.kind === "scene")
            return ({ rhythm: Ui.c.red, solo: Ui.c.yellow, clean: Ui.c.bright_cyan, acoustic: Ui.c.green, crunch: Ui.c.orange })[s.key] || Ui.c.accent
        if (s.kind === "song") return Ui.c.accent
        return ({ tuner: Ui.c.yellow, harmony: Ui.c.bright_magenta, wah: Ui.c.magenta, whammy: Ui.c.magenta })[s.key] || Ui.c.green
    }

    readonly property real gap: Ui.gapS
    readonly property bool showSteps: mode === "play" && width >= 560
    readonly property real stepsW: showSteps ? Math.round(Math.max(Ui.dp(120), Math.min(Ui.dp(220), width * 0.14))) : 0
    readonly property real expW: Math.round(Math.max(Ui.dp(120), Math.min(Ui.dp(210), width * 0.13)))
    readonly property var topCells: [6, 7, 8, 9, 10].map(sw => cellOf(sw)).filter(c => c.kind !== "empty" && c.label && c.label !== "—")
    // the pedals' readouts only when the switches keep room for a stage-size word each
    readonly property bool showExp: (width - stepsW - expW - 3 * gap - 2 * pad) / 5 >= Ui.dp(170)
    readonly property real pad: 0
    readonly property real headH: Math.round(Ui.body * 1.6)

    // a job's label may start with a transport glyph (state.py's words: "■ STOP", "▶ ■"): drawn, not typed
    readonly property var marks: ({ "▶": "play", "■": "stop", "●": "record" })
    function markOf(label) { return marks[String(label || "").charAt(0)] || "" }
    function wordOf(s) {
        let t = String(s.label || "—")
        if (t === "▶ ■") return "Play"
        if (markOf(t)) t = t.slice(1).trim()
        return s.kind === "job" && /[A-Z]{2}/.test(t) ? t.charAt(0) + t.slice(1).toLowerCase() : t
    }

    RowLayout {  // where the feet are: the bank, and the way back to playing from a practice bank
        id: head
        anchors { left: parent.left; right: parent.right; top: parent.top; leftMargin: Ui.gapXs; rightMargin: Ui.gapXs }
        height: strip.headH
        spacing: Ui.gapM
        UiText {
            role: "body"
            font.bold: true
            color: strip.mode === "play" ? Ui.c.foreground : Ui.c.cyan
            text: "Bank " + (strip.foot && strip.foot.bank !== undefined && strip.foot.bank !== null ? strip.foot.bank : "?")
        }
        UiText {
            visible: !strip.compact && strip.mode !== "play" && strip.width >= Ui.dp(520)
            Layout.fillWidth: true
            role: "body"
            text: strip.mode === "gig" ? "Any preset bank plays on" : "Any preset bank goes back to playing"
        }
        UiFitRow {  // compact: the top row's effects by name, a lit one with its LED
            visible: strip.compact
            Layout.fillWidth: true
            implicitHeight: strip.headH
            Repeater {
                model: strip.compact ? strip.topCells : []
                Row {
                    required property var modelData
                    spacing: Ui.gapXs
                    Rectangle {
                        anchors.verticalCenter: parent.verticalCenter
                        width: Math.max(8, Ui.dp(9)); height: width; radius: width / 2
                        color: parent.modelData.on ? strip.hue(parent.modelData) : "transparent"
                        border { width: 1; color: parent.modelData.on ? strip.hue(parent.modelData) : Ui.c.dark_foreground }
                    }
                    UiText { role: "body"; text: parent.modelData.label; color: parent.modelData.on ? Ui.c.bright_foreground : Ui.c.foreground }
                }
            }
        }
        Item { visible: !strip.compact && strip.mode === "play"; Layout.fillWidth: true }
    }

    RowLayout {
        anchors { left: parent.left; right: parent.right; top: head.bottom; bottom: parent.bottom; topMargin: Ui.gapXs }
        spacing: strip.gap

        GridLayout {  // the FCB's own layout: SW6-10 on top, SW1-5 below
            Layout.fillWidth: true
            Layout.fillHeight: true
            columns: 5
            rowSpacing: strip.gap
            columnSpacing: strip.gap
            uniformCellWidths: true
            uniformCellHeights: true
            Repeater {
                model: strip.compact ? [1, 2, 3, 4, 5] : [6, 7, 8, 9, 10, 1, 2, 3, 4, 5]
                FootCell {
                    required property int modelData
                    s: strip.cellOf(modelData)
                    Layout.fillWidth: true; Layout.fillHeight: true
                    Layout.preferredWidth: 1; Layout.preferredHeight: 1
                }
            }
        }
        ColumnLayout {  // UP / DOWN: where one tap takes the pedal (they send nothing, so the screen moves at the next press)
            visible: strip.showSteps
            Layout.fillHeight: true
            Layout.preferredWidth: strip.stepsW
            Layout.maximumWidth: strip.stepsW
            spacing: strip.gap
            StepCell { up: true; target: strip.up; Layout.fillWidth: true; Layout.fillHeight: true; Layout.preferredHeight: 1 }
            StepCell { up: false; target: strip.down; Layout.fillWidth: true; Layout.fillHeight: true; Layout.preferredHeight: 1 }
        }
        ColumnLayout {  // the expression pedals
            visible: strip.showExp
            Layout.fillHeight: true
            Layout.preferredWidth: strip.expW
            Layout.maximumWidth: strip.expW
            spacing: strip.gap
            ExpCell { name: "EXP A"; p: strip.pedals ? strip.pedals.expA || ({}) : ({}); hue: Ui.c.magenta; visible: !strip.compact
                      Layout.fillWidth: true; Layout.fillHeight: true; Layout.preferredHeight: 1 }
            ExpCell { name: "EXP B"; p: strip.pedals ? strip.pedals.expB || ({}) : ({}); hue: Ui.c.accent
                      Layout.fillWidth: true; Layout.fillHeight: true; Layout.preferredHeight: 1 }
        }
    }

    // ------------------------------------------------------------ one footswitch
    component FootCell: Item {
        id: cell
        property var s: ({})
        readonly property bool on: s.on === true
        readonly property bool known: s.known !== false
        readonly property bool empty: s.kind === "empty" || !s.label || s.label === "—"
        readonly property color hh: strip.hue(s)
        readonly property real numH: Math.round(Ui.caption * 1.3)
        // compact: the silkscreen and the LED in a narrow column at the left, the job the cell's whole height
        readonly property bool compact: strip.compact
        readonly property real sideW: compact ? Math.round(Ui.caption * 2.6) : 0
        readonly property string mark: strip.markOf(s.label)
        // the detail line only when the job keeps a full stage-size line above it: at 2 m the name matters
        readonly property bool showDetail: !compact && !!s.detail && height - numH - Ui.caption * 1.5 - Ui.gapXs * 2 >= Ui.stage * 1.25
        opacity: empty ? (hit.containsMouse ? 0.85 : 0.45) : strip.tuning && s.key !== "tuner" ? 0.5 : 1
        activeFocusOnTab: true
        Keys.onReturnPressed: strip.pressed(s)
        Keys.onSpacePressed: strip.pressed(s)
        Accessible.role: Accessible.Button
        Accessible.name: "SW" + s.sw + " " + (s.label || "") + (on ? ", on" : known ? ", off" : ", unknown")
        // a press, from the pedal or the screen, answers on the switch it landed on, even the same one twice
        Connections { target: strip; function onPulseChanged() { if (cell.s.last && Fx.on) stomp.restart() } }

        RectangularShadow {  // a lit switch's light on the floor
            anchors.fill: plate
            visible: opacity > 0
            opacity: cell.on ? 0.34 : 0
            radius: Ui.radiusM; blur: Ui.dp(16); color: cell.hh
            Behavior on opacity { enabled: Fx.on; NumberAnimation { duration: Fx.quick; easing.type: Fx.out } }
        }
        Rectangle {
            id: plate
            anchors.fill: parent
            radius: Ui.radiusM
            color: cell.on ? Qt.tint(Ui.c.dark_background, Qt.alpha(cell.hh, 0.26)) : hit.containsMouse ? Ui.c.lighter_background : Ui.c.dark_background
            border.width: cell.activeFocus || cell.on ? Math.max(2, 2 * Ui.line) : 0
            border.color: cell.activeFocus ? Ui.c.accent : cell.hh
            Behavior on color { enabled: Fx.on; ColorAnimation { duration: Fx.tap } }
        }
        Rectangle {  // the ring that leaves a stomped switch
            id: ring
            anchors.fill: plate
            visible: stomp.running
            radius: Ui.radiusM
            color: Qt.alpha(cell.hh, 0.25)
            border { width: Math.max(2, Ui.dp(3)); color: cell.hh }
            opacity: 0
        }
        ParallelAnimation {
            id: stomp
            SequentialAnimation {
                NumberAnimation { target: sole; property: "scale"; from: 1; to: 0.93; duration: Fx.tap * 0.6; easing.type: Fx.out }
                NumberAnimation { target: sole; property: "scale"; to: 1; duration: Fx.swap; easing.type: Fx.pop }
            }
            NumberAnimation { target: ring; property: "opacity"; from: 0.9; to: 0; duration: Fx.swap * 1.3; easing.type: Fx.out }
            NumberAnimation { target: ring; property: "scale"; from: 0.94; to: 1.05; duration: Fx.swap * 1.3; easing.type: Fx.out }
        }

        MouseArea {
            id: hit
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: strip.pressed(cell.s)
        }
        Item {  // what's printed on it: this is what sinks under a foot
        id: sole
        anchors.fill: parent
        UiText {  // the silkscreen: SW7
            id: num
            anchors { left: parent.left; top: parent.top; leftMargin: Ui.gapS; topMargin: Ui.gapXs }
            width: cell.compact ? cell.sideW : parent.width - led.width - 3 * Ui.gapS
            height: cell.numH
            role: "label"
            font.pixelSize: Ui.caption
            text: "SW" + cell.s.sw
            font.letterSpacing: 0
            color: cell.on ? cell.hh : Ui.c.foreground
        }
        Rectangle {  // the LED: filled = on, outlined = off, dashed-dim = not known yet
            id: led
            anchors { right: cell.compact ? undefined : parent.right; left: cell.compact ? parent.left : undefined; top: parent.top
                      rightMargin: Ui.gapS; leftMargin: Ui.gapS
                      topMargin: cell.compact ? Ui.gapXs + cell.numH + Ui.gapXs : Ui.gapXs + (cell.numH - height) / 2 }
            width: Math.round(Math.max(10, Math.min(Ui.dp(22), cell.numH))); height: width; radius: width / 2
            visible: !cell.empty
            color: cell.on ? cell.hh : "transparent"
            border.width: Math.max(2, Ui.dp(2))
            border.color: cell.on ? cell.hh : cell.known ? Ui.c.dark_foreground : Ui.c.muted
        }
        UiIcon {  // a transport job's shape, before its word
            id: shape
            visible: cell.mark !== ""
            anchors { left: cell.compact ? num.right : parent.left; leftMargin: Ui.gapS; verticalCenter: job.verticalCenter }
            name: cell.mark
            size: Math.round(Math.min(cell.height * 0.5, Ui.stage * 0.8, cell.width * 0.14))
            color: cell.on ? cell.hh : Ui.c.foreground
        }
        UiStageText {  // its job, as large as the cell allows
            id: job
            anchors { left: shape.visible ? shape.right : cell.compact ? num.right : parent.left; right: parent.right; leftMargin: Ui.gapS; rightMargin: Ui.gapS
                      top: cell.compact ? parent.top : num.bottom; topMargin: cell.compact ? Ui.gapXs : 0
                      bottom: cell.showDetail ? detail.top : parent.bottom; bottomMargin: Ui.gapXs }
            max: Ui.stage
            min: Ui.label
            fitHeight: true
            lines: 2  // "Who's Crying Now" on two lines reads bigger than on one
            text: strip.wordOf(cell.s) + (cell.known ? "" : " ?")
            color: cell.on ? Ui.c.bright_foreground : cell.empty ? Ui.c.dark_foreground : Ui.c.foreground
        }
        UiText {
            id: detail
            visible: cell.showDetail
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom; leftMargin: Ui.gapS; rightMargin: Ui.gapS; bottomMargin: Ui.gapXs }
            role: "caption"
            text: cell.s.detail || ""
            color: Ui.c.foreground
        }
        }
    }

    // ------------------------------------------------------------ UP / DOWN
    component StepCell: FxPanel {
        id: stepc
        property bool up: true
        property var target: null
        color: hot ? Ui.c.lighter_background : Ui.c.dark_background
        hot: !!target && (stepHit.containsMouse || activeFocus)
        pressed: stepHit.pressed
        opacity: target ? 1 : 0.4
        activeFocusOnTab: !!target
        Keys.onReturnPressed: if (target) strip.stepTo(target.number)
        Keys.onSpacePressed: if (target) strip.stepTo(target.number)
        Accessible.role: Accessible.Button
        Accessible.name: (up ? "Bank up" : "Bank down") + (target ? ", " + (target.name || target.title) : "")
        MouseArea { id: stepHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                    enabled: !!stepc.target; onClicked: strip.stepTo(stepc.target.number) }
        ColumnLayout {
            anchors { fill: parent; margins: Ui.gapS }
            spacing: 0
            RowLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true; Layout.preferredHeight: 1
                spacing: Ui.gapS
                UiIcon { name: stepc.up ? "arrow-up" : "arrow-down"; size: Math.round(Math.min(Ui.title * 1.2, parent.height * 0.9)); color: Ui.c.accent }
                UiStageText {
                    Layout.fillWidth: true; Layout.preferredWidth: 1
                    Layout.fillHeight: true
                    max: Math.round(Ui.title * 1.4); fitHeight: true
                    min: Ui.label
                    text: stepc.target ? stepc.target.number : "End"
                }
            }
            UiText {
                Layout.fillWidth: true
                visible: !!stepc.target && stepc.height >= Ui.dp(56)
                role: "body"
                text: stepc.target ? (stepc.target.name || stepc.target.title) : ""
            }
        }
    }

    // ------------------------------------------------------------ an expression pedal
    component ExpCell: Rectangle {
        id: exp
        property string name: "EXP A"
        property var p: ({})
        property color hue: Ui.c.accent
        readonly property bool moved: p.value !== null && p.value !== undefined
        radius: Ui.radiusM
        color: Ui.c.dark_background
        ColumnLayout {
            anchors { fill: parent; margins: Ui.gapS }
            spacing: Ui.gapXs
            RowLayout {
                Layout.fillWidth: true
                spacing: Ui.gapXs
                UiText { role: "label"; font.pixelSize: Ui.caption; elide: Text.ElideNone; text: exp.name
                         font.letterSpacing: 0; color: exp.p.live ? exp.hue : Ui.c.foreground }
                UiText { Layout.fillWidth: true; role: "caption"; horizontalAlignment: Text.AlignRight
                         text: (exp.p.label || "") + (exp.p.live === false ? ", off" : "") }
            }
            UiStageText {
                Layout.fillWidth: true; Layout.preferredWidth: 1
                Layout.fillHeight: true; Layout.preferredHeight: 1
                max: Math.round(Ui.title * 1.4); fitHeight: true
                min: Ui.label
                text: exp.p.readout ? exp.p.readout : exp.moved ? Math.round(exp.p.value * 100) + " %" : "—"
                color: exp.p.live ? Ui.c.bright_foreground : Ui.c.foreground
            }
            Rectangle {  // the travel: heel left, toe right
                Layout.fillWidth: true
                implicitHeight: Math.max(4, Ui.dp(6))
                radius: height / 2
                color: Ui.c.selection
                Rectangle {
                    anchors { left: parent.left; top: parent.top; bottom: parent.bottom }
                    width: parent.width * (exp.moved ? Math.max(0, Math.min(1, exp.p.value)) : 0)
                    radius: parent.radius
                    color: exp.p.live ? exp.hue : Ui.c.muted
                }
            }
        }
    }
}
