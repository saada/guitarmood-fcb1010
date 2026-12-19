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
    readonly property bool compact: width < 700 || height < 430
    readonly property bool wide: !compact && width > height * 1.45
    // Everything is sized in u, so the board fills whatever tile Hyprland gives it. Capped, so a
    // big screen gets more room around the panels rather than ever larger ones.
    readonly property real u: Math.min(1.6, compact ? Math.max(0.55, Math.min(width / 560, height / 380))
                                                    : Math.max(0.45, Math.min(width / (wide ? 1760 : 1320), height / 820)))
    readonly property var active: sw.find(s => s.on && (s.kind === "scene" || s.kind === "song"))
    readonly property string engine: status.engine || "starting"
    readonly property var pitch: status.pitch
    readonly property bool shifted: !!pitch && pitch.st !== 0
    property bool guitarsOpen: false
    property bool searchOpen: false
    property bool vibeOpen: false
    function openVibe(kind, where) { win.vibeOpen = true; vibePanel.openAs(kind, where) }
    property bool shortsOpen: false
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
    function pitchLine() {
        if (!pitch) return ""
        if (pitch.phase === "error") return "⚠ tuning: " + pitch.detail
        if (pitch.phase === "applying" || pitch.phase === "saved") return pitch.detail
        return ""
    }

    color: c.background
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
        return ({ live: "RIG LIVE", demo: "DISPLAY ONLY", starting: "STARTING", stopping: "STOPPING", error: "ERROR" })[engine] || engine.toUpperCase()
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

    // ------------------------------------------------------------------ full board
    Item {
        anchors.fill: parent
        anchors.margins: 22 * win.u
        visible: !win.compact

        RowLayout {
            anchors.fill: parent
            spacing: 22 * win.u

            ColumnLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 18 * win.u

                // Top bar: the bank, then the rig's settings and status on the right.
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 16 * win.u

                    Rectangle {  // bank badge
                        Layout.preferredWidth: 78 * win.u
                        Layout.preferredHeight: 78 * win.u
                        radius: 16 * win.u
                        gradient: Gradient {
                            GradientStop { position: 0; color: win.c.lighter_background }
                            GradientStop { position: 1; color: win.c.dark_background }
                        }
                        border.width: Math.max(2, 2.5 * win.u)
                        border.color: win.st.synced ? win.c.accent : win.c.muted
                        Text {
                            anchors { top: parent.top; horizontalCenter: parent.horizontalCenter; topMargin: 6 * win.u }
                            text: "BANK"
                            color: win.c.dark_foreground
                            font { family: rig.font; pixelSize: 11 * win.u; bold: true; letterSpacing: 2.5 * win.u }
                        }
                        Text {
                            anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 2 * win.u }
                            text: win.st.synced ? win.st.bank : "?"
                            color: win.c.accent
                            font { family: rig.font; pixelSize: 50 * win.u; bold: true }
                        }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2 * win.u
                        Text {
                            Layout.fillWidth: true
                            text: win.st.name || win.st.title
                            color: win.c.bright_foreground
                            font { family: rig.font; pixelSize: 34 * win.u; bold: true }  // one size in every bank
                            elide: Text.ElideRight
                        }
                        Text {
                            Layout.fillWidth: true
                            text: win.st.tagline || win.st.subtitle
                            color: win.c.foreground
                            font { family: rig.font; pixelSize: 16 * win.u }
                            elide: Text.ElideRight
                        }
                    }
                    // The rig's buttons and status: one line when it fits, else they wrap onto a second
                    // line, always leaving the bank's name some room (each sits centred in its slot).
                    Item {
                    Layout.preferredWidth: topChips.width
                    Layout.minimumWidth: topChips.width
                    Layout.maximumWidth: topChips.width
                    // its height from the widths alone, as the Flow will wrap them (the Flow's own
                    // implicitHeight lands mid-layout and makes the bar rearrange twice)
                    implicitHeight: {
                        const ws = [shortsBtn.width, vibeBtn.width, searchBtn.width, guitarChip.width, tuningPicker.width, statusPill.width]
                        let lines = 1, x = 0
                        for (const w of ws) {
                            if (x > 0 && x + w > topChips.width + 0.5) { lines++; x = 0 }
                            x += w + topChips.spacing
                        }
                        return lines * topChips.rowH + (lines - 1) * topChips.spacing
                    }
                    Flow {
                        id: topChips
                        readonly property real rowH: Math.max(shortsBtn.height, vibeBtn.height, searchBtn.height, guitarChip.height,
                                                              tuningPicker.height, statusPill.height)
                        readonly property real natural: shortsBtn.width + vibeBtn.width + searchBtn.width + guitarChip.width
                                                        + tuningPicker.width + statusPill.width + 5 * spacing
                        // the bar's width from the window, not from the layout (that would loop):
                        // the margins, the setlist when shown, the bank badge, and 220 for the name
                        readonly property real room: Math.max(0, win.width - 2 * 22 * win.u - (win.wide ? (340 + 22) * win.u : 0)
                                                                 - 78 * win.u - 2 * 16 * win.u - 220 * win.u)
                        width: Math.max(Math.min(natural, room), guitarChip.width, tuningPicker.width)
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 16 * win.u
                    Item {
                    width: shortsBtn.width; height: topChips.rowH
                    Rectangle {  // SHORTS: the Section practice loops, song or Backing (S)
                        id: shortsBtn
                        anchors.verticalCenter: parent.verticalCenter
                        width: shortsRow.implicitWidth + 22 * win.u
                        height: shortsRow.implicitHeight + 14 * win.u
                        radius: 8 * win.u
                        color: shortsHit.containsMouse ? win.c.lighter_background : Qt.alpha(win.c.cyan, 0.12)
                        border.width: Math.max(1, win.u)
                        border.color: win.c.cyan
                        Row {
                            id: shortsRow
                            anchors.centerIn: parent
                            spacing: 6 * win.u
                            Text {
                                text: "▶ SHORTS"
                                color: win.c.cyan
                                font { family: rig.font; pixelSize: 13 * win.u; bold: true; letterSpacing: 1.5 * win.u }
                            }
                            Text {
                                visible: rig.shorts.hear === "backing"
                                text: "· BACKING"
                                color: win.c.foreground
                                font { family: rig.font; pixelSize: 13 * win.u; bold: true; letterSpacing: 1.5 * win.u }
                            }
                        }
                        MouseArea { id: shortsHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: win.shortsOpen = true }
                    }
                    }
                    Item {
                    width: vibeBtn.width; height: topChips.rowH
                    Rectangle {  // VIBE: new presets / albums / banks from a prompt (V)
                        id: vibeBtn
                        anchors.verticalCenter: parent.verticalCenter
                        width: vibeRow.implicitWidth + 22 * win.u
                        height: vibeRow.implicitHeight + 14 * win.u
                        radius: 8 * win.u
                        readonly property bool busy: !!rig.vibeState.jobs && rig.vibeState.jobs.some(j => j.state === "running")
                        readonly property bool ready: !!rig.vibeState.jobs && rig.vibeState.jobs.some(j => j.state === "done")
                        color: vibeHit.containsMouse ? win.c.lighter_background : Qt.alpha(win.c.magenta, 0.12)
                        border.width: Math.max(1, win.u)
                        border.color: win.c.magenta
                        Row {
                            id: vibeRow
                            anchors.centerIn: parent
                            spacing: 6 * win.u
                            Text {
                                text: "✦"; color: win.c.magenta; font { family: rig.font; pixelSize: 16 * win.u; bold: true }
                                // while a vibe runs: one step a second (a smooth spin would redraw every frame for minutes)
                                property int tick: 0
                                rotation: tick * 45
                                Timer { interval: 1000; repeat: true; running: vibeBtn.busy; onTriggered: parent.tick = (parent.tick + 1) % 8 }
                            }
                            Text {
                                anchors.verticalCenter: parent.verticalCenter
                                text: vibeBtn.busy ? "VIBING" : vibeBtn.ready ? "READY" : "VIBE"
                                color: win.c.foreground
                                font { family: rig.font; pixelSize: 13 * win.u; bold: true; letterSpacing: 1.5 * win.u }
                            }
                        }
                        MouseArea { id: vibeHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: win.vibeOpen = true }
                    }
                    }
                    Item {
                    width: searchBtn.width; height: topChips.rowH
                    Rectangle {  // search every bank (/ or Ctrl+K)
                        id: searchBtn
                        anchors.verticalCenter: parent.verticalCenter
                        width: searchRow.implicitWidth + 22 * win.u
                        height: searchRow.implicitHeight + 14 * win.u
                        radius: 8 * win.u
                        color: searchHit.containsMouse ? win.c.lighter_background : "transparent"
                        border.width: Math.max(1, win.u)
                        border.color: win.c.selection
                        Row {
                            id: searchRow
                            anchors.centerIn: parent
                            spacing: 8 * win.u
                            Text { text: "⌕"; color: win.c.accent; font { family: rig.font; pixelSize: 18 * win.u; bold: true } }
                            Text {
                                anchors.verticalCenter: parent.verticalCenter
                                text: "/"
                                color: win.c.foreground
                                font { family: rig.font; pixelSize: 13 * win.u; bold: true; letterSpacing: 1.5 * win.u }
                            }
                        }
                        MouseArea { id: searchHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: win.openSearch() }
                    }
                    }
                    Item {
                    width: guitarChip.width; height: topChips.rowH
                    GuitarChip {
                        id: guitarChip
                        anchors.verticalCenter: parent.verticalCenter
                        guitars: rig.guitars; c: win.c; u: win.u; fontFamily: rig.font
                        onClicked: win.guitarsOpen = true
                    }
                    }
                    Item {
                    width: tuningPicker.width; height: topChips.rowH
                    TuningPicker {
                        id: tuningPicker
                        anchors.verticalCenter: parent.verticalCenter
                        pitch: win.pitch; pending: win.pendingSt; c: win.c; u: win.u; fontFamily: rig.font
                        onStepped: d => win.retune(d)
                        onReset: win.retuneTo(0)
                    }
                    }
                    Item {
                    width: statusPill.width; height: topChips.rowH
                    Rectangle {  // rig status pill
                        id: statusPill
                        anchors.verticalCenter: parent.verticalCenter
                        width: pillRow.implicitWidth + 26 * win.u
                        height: pillRow.implicitHeight + 14 * win.u
                        radius: height / 2
                        color: Qt.rgba(win.engineColor.r, win.engineColor.g, win.engineColor.b, 0.15)
                        border.width: Math.max(1, win.u)
                        border.color: win.engineHue()
                        Row {
                            id: pillRow
                            anchors.centerIn: parent
                            spacing: 8 * win.u
                            Rectangle {
                                anchors.verticalCenter: parent.verticalCenter
                                width: 10 * win.u; height: width; radius: width / 2
                                color: win.engineHue()
                            }
                            Text {
                                text: win.engineText()
                                color: win.engineHue()
                                font { family: rig.font; pixelSize: 14 * win.u; bold: true; letterSpacing: 1.5 * win.u }
                            }
                        }
                    }
                    }
                    }
                    }
                }

                // Now playing: the sound, the record it's after, and its signal path.
                Rectangle {
                    id: heroCard
                    Layout.fillWidth: true
                    Layout.preferredHeight: hero.implicitHeight + 30 * win.u
                    radius: 18 * win.u
                    readonly property color hh: win.hueFor(win.active)
                    gradient: Gradient {
                        orientation: Gradient.Horizontal
                        GradientStop { position: 0; color: Qt.rgba(heroCard.hh.r, heroCard.hh.g, heroCard.hh.b, win.active ? 0.14 : 0.04) }
                        GradientStop { position: 0.55; color: win.c.lighter_background }
                        GradientStop { position: 1; color: win.c.dark_background }
                    }
                    border.width: Math.max(1, win.u)
                    border.color: win.c.selection
                    Rectangle {  // accent bar in the sound's colour
                        anchors { left: parent.left; top: parent.top; bottom: parent.bottom; margins: 12 * win.u }
                        width: 5 * win.u; radius: width / 2
                        color: parent.hh
                        opacity: win.active ? 1 : 0.3
                        Behavior on color { ColorAnimation { duration: 200 } }
                    }
                    ColumnLayout {
                        id: hero
                        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: 32 * win.u; rightMargin: 20 * win.u }
                        spacing: 8 * win.u
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 10 * win.u
                            Text {
                                text: win.st.synced ? "NOW PLAYING" : "PRESS A SCENE OR SONG"
                                color: win.c.dark_foreground
                                font { family: rig.font; pixelSize: 13 * win.u; bold: true; letterSpacing: 3 * win.u }
                            }
                            Repeater {
                                model: win.st.facts
                                Rectangle {
                                    width: factText.implicitWidth + 18 * win.u
                                    height: factText.implicitHeight + 8 * win.u
                                    radius: height / 2
                                    color: win.c.selection
                                    Text {
                                        id: factText
                                        anchors.centerIn: parent
                                        text: modelData
                                        color: win.c.light_foreground
                                        font { family: rig.font; pixelSize: 13 * win.u; bold: true }
                                    }
                                }
                            }
                            Rectangle {  // the rig is pitch shifted: say so next to the key
                                visible: win.shifted
                                width: shiftText.implicitWidth + 18 * win.u
                                height: shiftText.implicitHeight + 8 * win.u
                                radius: height / 2
                                color: Qt.rgba(win.yellow.r, win.yellow.g, win.yellow.b, 0.18)
                                border.width: Math.max(1, win.u)
                                border.color: win.yellow
                                Text {
                                    id: shiftText
                                    anchors.centerIn: parent
                                    text: win.pitch ? win.pitch.name + " · pitch shifted" : ""
                                    color: win.yellow
                                    font { family: rig.font; pixelSize: 13 * win.u; bold: true }
                                }
                            }
                            Item { Layout.fillWidth: true }
                            Text {
                                text: "last · " + win.st.last
                                color: win.c.dark_foreground
                                elide: Text.ElideLeft
                                horizontalAlignment: Text.AlignRight
                                Layout.fillWidth: true  // gives way first in a narrow window
                                Layout.maximumWidth: Math.min(implicitWidth, 420 * win.u)
                                font { family: rig.font; pixelSize: 13 * win.u }
                            }
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 16 * win.u
                            Rectangle {  // the record's cover (its slot stays when there's none: nothing jumps)
                                opacity: win.st.cover ? 1 : 0
                                Layout.preferredWidth: 84 * win.u; Layout.preferredHeight: 84 * win.u
                                color: "#000"; radius: 5 * win.u
                                border.width: Math.max(1, win.u); border.color: Qt.rgba(0, 0, 0, 0.6)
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
                                spacing: 4 * win.u
                                Text {
                                    Layout.fillWidth: true
                                    text: win.active ? win.active.label : (win.st.synced ? "—" : "?")
                                    color: win.active ? win.c.bright_foreground : win.c.muted
                                    font { family: rig.font; pixelSize: 46 * win.u; bold: true }
                                    elide: Text.ElideRight
                                }
                                Text {
                                    Layout.fillWidth: true
                                    visible: text.length > 0
                                    text: win.st.reference || ""
                                    color: win.c.foreground
                                    font { family: rig.font; pixelSize: 16 * win.u }
                                    elide: Text.ElideRight
                                }
                            }
                        }
                        Pedalboard {
                            Layout.fillWidth: true
                            Layout.topMargin: 6 * win.u
                            chain: win.st.chain; c: win.c; u: win.u; fontFamily: rig.font
                            pulse: win.st.presses; lastSw: win.st.lastSw; tuning: win.st.tuning
                            onVibe: kind => win.openVibe(kind, "")
                            onSaid: t => { toast.text = t; toast.opacity = 1; toastTimer.restart() }  // a knob reset (D92)
                        }
                        // the record's own rig, which the pedalboard above stands in for: one line, so the
                        // card is the same height in every bank (the rest of the line is clipped)
                        Item {
                            Layout.fillWidth: true
                            Layout.preferredHeight: 24 * win.u
                            clip: true
                            opacity: win.st.record ? 1 : 0
                        Row {
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: 6 * win.u
                            Text {
                                text: "THE RECORD"
                                color: win.c.dark_foreground
                                font { family: rig.font; pixelSize: 12 * win.u; bold: true; letterSpacing: 2.5 * win.u }
                                topPadding: 3 * win.u
                            }
                            Text {
                                visible: !!win.st.record && !!win.st.record.guitar
                                text: win.st.record ? win.st.record.guitar + " ›" : ""
                                color: win.c.light_foreground
                                font { family: rig.font; pixelSize: 13 * win.u; bold: true }
                                topPadding: 2 * win.u
                            }
                            Repeater {
                                model: win.st.record ? win.st.record.chain : []
                                Rectangle {
                                    // documented = solid; reported = dashed-ish (dim border); inferred = dim and italic
                                    readonly property string sure: modelData.sure || "inferred"
                                    width: rc.implicitWidth + 16 * win.u
                                    height: rc.implicitHeight + 6 * win.u
                                    radius: 6 * win.u
                                    color: sure === "documented" ? win.c.selection : "transparent"
                                    border.width: Math.max(1, win.u)
                                    border.color: sure === "documented" ? win.c.selection : win.c.muted
                                    opacity: sure === "inferred" ? 0.7 : 1
                                    Text {
                                        id: rc
                                        anchors.centerIn: parent
                                        text: modelData.name + (modelData.detail ? " · " + modelData.detail : "") + (parent.sure === "documented" ? "" : parent.sure === "reported" ? " ?" : " ~")
                                        color: parent.sure === "documented" ? win.c.light_foreground : win.c.foreground
                                        font { family: rig.font; pixelSize: 12 * win.u; italic: parent.sure === "inferred" }
                                    }
                                }
                            }
                            Text {
                                visible: !!win.st.record && !!win.st.record.right
                                text: win.st.record && win.st.record.right ? "  ·  2nd guitar: " + win.st.record.right.chain.map(x => x.name).join(" › ") : ""
                                color: win.c.dark_foreground
                                font { family: rig.font; pixelSize: 12 * win.u }
                                topPadding: 3 * win.u
                            }
                        }
                        }
                    }
                }

                // The board, as it sits under your feet: SW6-10 + UP on top, SW1-5 + DOWN below,
                // expression pedals on the right.
                Item {
                    Layout.fillWidth: true
                    Layout.fillHeight: true

                    RowLayout {
                        anchors.fill: parent
                        spacing: 14 * win.u

                        // SW1-5: the scenes or songs. The effect switches (SW6-9) are the gear on
                        // the pedalboard above, and the tuner (SW10) is in the top bar.
                        RowLayout {
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            spacing: 14 * win.u
                            Repeater {
                                model: win.sw.slice(0, 5)
                                SwitchTile {
                                    Layout.fillWidth: true; Layout.fillHeight: true
                                    Layout.preferredWidth: 100; Layout.preferredHeight: 100
                                    s: modelData; u: win.u; hue: win.hueFor(modelData); pulse: win.st.presses
                                    opacity: win.st.tuning ? 0.35 : 1
                                    // an empty switch: ask VIBE for a song to put there
                                    onClicked: modelData.kind === "empty" ? win.openVibe("song", win.st.bank + "," + modelData.sw)
                                                                          : rig.pressSwitch(modelData.sw)
                                }
                            }
                            ColumnLayout {
                                Layout.fillHeight: true
                                Layout.preferredWidth: 130 * win.u
                                spacing: 14 * win.u
                                BankStep {
                                    Layout.fillWidth: true; Layout.fillHeight: true
                                    up: true; target: win.st.up; u: win.u
                                    onClicked: if (target) rig.loadBank(target.number)
                                }
                                BankStep {
                                    Layout.fillWidth: true; Layout.fillHeight: true
                                    up: false; target: win.st.down; u: win.u
                                    onClicked: if (target) rig.loadBank(target.number)
                                }
                            }
                        }
                        Pedal {
                            Layout.fillHeight: true
                            Layout.preferredWidth: 104 * win.u
                            name: "EXP A"; p: rig.pedals.expA; u: win.u; hue: win.c.magenta
                        }
                        Pedal {
                            Layout.fillHeight: true
                            Layout.preferredWidth: 104 * win.u
                            name: "EXP B"; p: rig.pedals.expB; u: win.u; hue: win.c.accent
                        }
                    }

                }

                // Until the pedal is set up (the one-time flash): the guide, offered, not forced.
                Rectangle {
                    Layout.fillWidth: true
                    visible: !!fcbSetup && !fcbSetup.state.done
                    implicitHeight: setupRow.implicitHeight + 16 * win.u
                    radius: 10 * win.u
                    color: Qt.alpha(win.c.yellow, 0.12)
                    border.width: Math.max(1, win.u); border.color: win.c.yellow
                    RowLayout {
                        id: setupRow
                        anchors { fill: parent; leftMargin: 14 * win.u; rightMargin: 8 * win.u }
                        spacing: 12 * win.u
                        Text { Layout.fillWidth: true; elide: Text.ElideRight
                               text: "<b>New FCB1010?</b> Put GuitarMood's layout on it, once: a five-minute guide."
                               textFormat: Text.StyledText; color: win.c.bright_foreground; font { family: rig.font; pixelSize: 14 * win.u } }
                        Text { text: "ALREADY DONE"; color: win.c.dark_foreground; font { family: rig.font; pixelSize: 12 * win.u; bold: true }
                               MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: fcbSetup.markDone() } }
                        Rectangle {
                            implicitWidth: setupLabel.implicitWidth + 24 * win.u; implicitHeight: setupLabel.implicitHeight + 12 * win.u
                            radius: 7 * win.u; color: Qt.alpha(win.c.yellow, 0.3); border.width: Math.max(1, win.u); border.color: win.c.yellow
                            Text { id: setupLabel; anchors.centerIn: parent; text: "SET UP THE PEDAL"; color: win.c.bright_foreground
                                   font { family: rig.font; pixelSize: 12 * win.u; bold: true; letterSpacing: 0.8 * win.u } }
                            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: win.fcbOpen = true }
                        }
                    }
                }

                // Footer: the FCB link and how to turn the rig off.
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 16 * win.u
                    Rectangle {  // GET STARTED, until its steps are done (or the chip is hidden)
                        visible: !!getStarted && getStarted.chip
                        implicitWidth: gsLabel.implicitWidth + 20 * win.u; implicitHeight: gsLabel.implicitHeight + 8 * win.u
                        radius: height / 2
                        color: Qt.alpha(win.c.accent, gsArea.containsMouse ? 0.32 : 0.18)
                        border.width: Math.max(1, win.u); border.color: win.c.accent
                        Text { id: gsLabel; anchors.centerIn: parent
                               text: "GET STARTED " + (getStarted ? getStarted.done + "/" + getStarted.total : "")
                               color: win.c.bright_foreground; font { family: rig.font; pixelSize: 12 * win.u; bold: true; letterSpacing: 0.8 * win.u } }
                        MouseArea { id: gsArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                    onClicked: win.getStartedOpen = true }
                    }
                    Text {
                        // No router = the pedal does not reach the rig: the loudest thing in the footer.
                        text: win.status.router === false ? "● FCB ROUTER DOWN: the pedal is not reaching the rig · " + (win.status.routerDetail || "")
                              : win.status.fcb === false ? "● FCB1010 not connected: " + win.status.fcbDetail
                              : win.status.fcb ? "● FCB1010 connected" + (win.status.router ? " · routed" : "") : "● waiting for the FCB1010"
                        color: win.status.router === false || win.status.fcb === false ? win.c.red
                               : win.status.fcb ? win.c.green : win.c.dark_foreground
                        font.bold: win.status.router === false
                        font { family: rig.font; pixelSize: 14 * win.u }
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                        Layout.maximumWidth: implicitWidth
                        Layout.minimumWidth: Math.min(implicitWidth, 220 * win.u)
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.minimumWidth: Math.min(implicitWidth, 380 * win.u)
                        text: win.status.warning ? "⚠ " + win.status.warning
                              : win.status.routerWarning ? "⚠ " + win.status.routerWarning
                              : health.state.warning ? "⚠ " + health.state.warning
                              : healthStrip.hover ? healthStrip.hover
                              : win.pitchLine() || win.status.detail || ""
                        color: win.status.warning || win.status.routerWarning || health.state.warning || (win.pitch && win.pitch.phase === "error") ? win.c.orange
                               : win.pitch && win.pitch.phase === "applying" ? win.yellow : win.c.dark_foreground
                        font { family: rig.font; pixelSize: 14 * win.u }
                        elide: Text.ElideRight
                    }
                    Row {  // the health strip: audio dropouts and load, did the preset load, disk
                        id: healthStrip
                        readonly property var h: health.state
                        property string hover: ""  // a dot's detail while the mouse is on it
                        function hue(level) { return level === "bad" ? win.c.red : level === "warn" ? win.c.orange
                                                     : level === "ok" ? win.c.green : win.c.dark_foreground }
                        spacing: 12 * win.u
                        visible: (h.rig && h.rig.level !== "off") || (h.disk && h.disk.level !== "ok")
                                 || (h.usb && h.usb.level !== "ok") || h.logged > 0
                        Repeater {
                            model: [
                                { k: "audio", t: healthStrip.h.audio && healthStrip.h.audio.load !== null && healthStrip.h.audio.load !== undefined
                                                 ? "AUDIO " + healthStrip.h.audio.load + "%" + (healthStrip.h.audio.xruns ? " · " + healthStrip.h.audio.xruns + " drop" : "") : "AUDIO" },
                                { k: "usb", t: "USB" },
                                { k: "preset", t: "PRESET" },
                                { k: "disk", t: healthStrip.h.disk && healthStrip.h.disk.free_gb !== undefined ? "DISK " + Math.round(healthStrip.h.disk.free_gb) + " GB" : "DISK" }
                            ]
                            Text {
                                required property var modelData
                                readonly property var part: healthStrip.h[modelData.k] || {}
                                visible: modelData.k === "disk" || healthStrip.h.rig.level !== "off"
                                         || (modelData.k === "usb" && part.level !== "ok")
                                text: "● " + modelData.t
                                color: healthStrip.hue(part.level)
                                font { family: rig.font; pixelSize: 12 * win.u; bold: part.level === "bad" }
                                HoverHandler { onHoveredChanged: healthStrip.hover = hovered ? (parent.part.detail || "") : "" }
                                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: win.dropsOpen = true }
                            }
                        }
                        Text {  // the log: what happened today, one click (or D) away
                            visible: (healthStrip.h.logged || 0) > 0
                            text: "LOG " + healthStrip.h.logged
                            color: win.c.dark_foreground
                            font { family: rig.font; pixelSize: 12 * win.u; underline: true }
                            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: win.dropsOpen = true }
                        }
                    }
                    Text {  // the key hints give way first when the footer is crowded
                        text: "click a pedal or press 1–0 · ↑↓ bank · [ ] tuning · T tuner · G guitars · / search · V vibe · F pedal setup · D drops · H history · Ctrl+Z undo · ? get started · close to stop the rig"
                        color: win.c.dark_foreground
                        font { family: rig.font; pixelSize: 14 * win.u }
                        Layout.fillWidth: true
                        Layout.preferredWidth: implicitWidth
                        Layout.minimumWidth: 0
                        horizontalAlignment: Text.AlignRight
                        elide: Text.ElideLeft
                    }
                }
            }

            // Setlist: every bank on the board, current one lit (wide tiles only).
            ColumnLayout {
                visible: win.wide
                Layout.preferredWidth: 340 * win.u
                Layout.maximumWidth: 340 * win.u
                Layout.fillHeight: true
                spacing: 8 * win.u
                Text {
                    text: "SETLIST"
                    color: win.c.dark_foreground
                    font { family: rig.font; pixelSize: 15 * win.u; bold: true; letterSpacing: 3 * win.u }
                }
                Repeater {
                    model: win.st.banks
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.maximumHeight: 82 * win.u
                        radius: 10 * win.u
                        color: modelData.current ? win.c.selection : rowHit.containsMouse ? win.c.lighter_background : "transparent"
                        border.width: modelData.current ? Math.max(1, 2 * win.u) : 0
                        border.color: win.c.accent
                        MouseArea {
                            id: rowHit
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: rig.loadBank(modelData.number)
                        }
                        RowLayout {
                            anchors.fill: parent
                            anchors.margins: 8 * win.u
                            spacing: 12 * win.u
                            Image {  // the bank's record
                                Layout.preferredWidth: 46 * win.u; Layout.preferredHeight: 46 * win.u
                                source: modelData.cover || ""
                                fillMode: Image.PreserveAspectCrop
                                asynchronous: true; smooth: true; mipmap: true
                                sourceSize.width: 128
                                opacity: !modelData.cover ? 0 : modelData.current ? 1 : 0.75  // keep the slot: numbers line up
                            }
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 0
                                Text {
                                    Layout.fillWidth: true
                                    text: modelData.name || modelData.title
                                    color: modelData.current ? win.c.bright_foreground : win.c.foreground
                                    font { family: rig.font; pixelSize: 19 * win.u; bold: true }
                                    elide: Text.ElideRight
                                }
                                Text {
                                    Layout.fillWidth: true
                                    text: modelData.number + " · " + (modelData.tagline || modelData.subtitle)
                                    color: win.c.dark_foreground
                                    font { family: rig.font; pixelSize: 13 * win.u }
                                    elide: Text.ElideRight
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    // ------------------------------------------------------------------ compact tile
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 16 * win.u
        visible: win.compact
        spacing: 8 * win.u

        RowLayout {
            Layout.fillWidth: true
            spacing: 12 * win.u
            Text {
                text: win.st.synced ? win.st.bank : "?"
                color: win.c.accent
                font { family: rig.font; pixelSize: 44 * win.u; bold: true }
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 0
                Text {
                    Layout.fillWidth: true
                    text: win.st.name || win.st.title
                    color: win.c.bright_foreground
                    font { family: rig.font; pixelSize: 22 * win.u; bold: true }
                    elide: Text.ElideRight
                }
                Text {
                    Layout.fillWidth: true
                    text: win.st.subtitle
                    color: win.c.foreground
                    font { family: rig.font; pixelSize: 14 * win.u }
                    elide: Text.ElideRight
                }
            }
            Rectangle {
                width: 14 * win.u; height: width; radius: width / 2
                color: win.engineHue()
            }
        }
        Text {
            Layout.fillWidth: true
            Layout.fillHeight: true
            verticalAlignment: Text.AlignVCenter
            text: win.st.tuning ? "TUNER" : win.active ? win.active.label.toUpperCase() : "—"
            color: win.st.tuning ? win.c.yellow : win.hueFor(win.active)
            font { family: rig.font; pixelSize: 80 * win.u; bold: true }
            fontSizeMode: Text.Fit
            minimumPixelSize: 16
        }
        Flow {
            Layout.fillWidth: true
            spacing: 8 * win.u
            TuningPicker {
                pitch: win.pitch; pending: win.pendingSt; c: win.c; u: win.u; fontFamily: rig.font
                showLabel: false
                onStepped: d => win.retune(d)
                onReset: win.retuneTo(0)
            }
            GuitarChip {
                guitars: rig.guitars; c: win.c; u: win.u; fontFamily: rig.font
                showLabel: false
                onClicked: win.guitarsOpen = true
            }
        }
        Flow {
            Layout.fillWidth: true
            spacing: 8 * win.u
            Repeater {
                model: win.sw.filter(s => s.kind === "toggle")
                Rectangle {
                    width: chip.implicitWidth + 20 * win.u
                    height: chip.implicitHeight + 10 * win.u
                    radius: height / 2
                    readonly property color hue: win.hueFor(modelData)
                    color: modelData.on ? Qt.rgba(hue.r, hue.g, hue.b, 0.22) : "transparent"
                    border.width: Math.max(1, win.u)
                    border.color: modelData.on ? hue : win.c.selection
                    Text {
                        id: chip
                        anchors.centerIn: parent
                        text: modelData.sw + " " + modelData.label + (modelData.known ? "" : " ?")
                        color: modelData.on ? win.c.bright_foreground : win.c.dark_foreground
                        font { family: rig.font; pixelSize: 15 * win.u; bold: modelData.on }
                    }
                }
            }
        }
    }

    // ------------------------------------------------------------------ vibe
    VibePanel {
        id: vibePanel
        anchors.fill: parent
        visible: win.vibeOpen
        onVisibleChanged: rig.setVibeOpen(visible)
        c: win.c; u: win.compact ? win.u * 0.9 : win.u * 1.1; fontFamily: rig.font
        onClose: win.vibeOpen = false
    }

    // ------------------------------------------------------------------ shorts
    ShortsPanel {
        id: shortsPanel
        anchors.fill: parent
        visible: win.shortsOpen
        c: win.c; u: win.compact ? win.u * 0.9 : win.u * 1.1; fontFamily: rig.font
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
        c: win.c; u: win.compact ? win.u * 0.85 : win.u; fontFamily: rig.font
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
        c: win.c; u: win.compact ? win.u * 0.85 : win.u; fontFamily: rig.font
        onVisibleChanged: visible ? notesView.open() : notesView.close()
        onClose: win.notesOpen = false
    }

    // ------------------------------------------------------------------ the one-time FCB1010 setup
    DropsPanel {
        anchors.fill: parent
        visible: win.dropsOpen
        c: win.c; u: win.compact ? win.u * 0.85 : win.u; fontFamily: rig.font
        onClose: win.dropsOpen = false
    }

    HistoryPanel {
        anchors.fill: parent
        visible: win.historyOpen
        c: win.c; u: win.compact ? win.u * 0.85 : win.u; fontFamily: rig.font
        onClose: win.historyOpen = false
    }

    ProgressPanel {
        anchors.fill: parent
        visible: win.progressOpen
        c: win.c; u: win.compact ? win.u * 0.85 : win.u; fontFamily: rig.font
        onClose: win.progressOpen = false
    }

    PipelinePanel {
        anchors.fill: parent
        visible: win.pipelineOpen
        c: win.c; u: win.compact ? win.u * 0.85 : win.u; fontFamily: rig.font
        onClose: win.pipelineOpen = false
        onGo: function (a) { win.pipelineGo(a) }
    }

    GetStartedPanel {
        anchors.fill: parent
        visible: win.getStartedOpen
        c: win.c; u: win.compact ? win.u * 0.85 : win.u; fontFamily: rig.font
        onClose: win.getStartedOpen = false
        onOpen: function (action) { win.openFromGuide(action) }
    }

    FcbSetupPanel {
        anchors.fill: parent
        visible: win.fcbOpen
        c: win.c; u: win.compact ? win.u * 0.85 : win.u; fontFamily: rig.font
        onVisibleChanged: visible ? fcbSetup.open() : fcbSetup.close()
        onClose: win.fcbOpen = false
    }

    // ------------------------------------------------------------------ FILM IT: pre-flight, 3 Takes, the best kept (D76)
    FilmItPanel {
        anchors.fill: parent
        visible: !!filming && !!filming.state.open
        c: win.c; u: win.compact ? win.u * 0.85 : win.u; fontFamily: rig.font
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
        c: win.c; u: win.compact ? win.u * 0.85 : win.u; fontFamily: rig.font
        onVisibleChanged: visible ? cameras.open() : cameras.close()
        onClose: win.camerasOpen = false
    }

    // ------------------------------------------------------------------ what Practice says, while its panel is closed
    Rectangle {
        id: toast
        property string text: ""
        readonly property bool bad: /dropped|didn't start|isn't reaching|failed|couldn't/i.test(text)
        readonly property bool best: /New best/.test(text)  // a personal best (progress.best_news, D72)
        anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 40 * win.u }
        width: Math.min(parent.width - 40 * win.u, toastText.implicitWidth + 40 * win.u)
        height: toastText.implicitHeight + 22 * win.u
        radius: 10 * win.u
        visible: opacity > 0
        opacity: 0
        z: 50
        color: bad ? Qt.alpha(win.c.red, 0.92) : Qt.alpha(win.c.background, 0.95)
        border.width: Math.max(1, 2 * win.u); border.color: bad ? win.c.bright_red : best ? win.c.green : win.c.cyan
        Behavior on opacity { NumberAnimation { duration: 180 } }
        Text { id: toastText; anchors.centerIn: parent; text: toast.text; color: toast.bad ? win.c.darker_background : win.c.bright_foreground
               font { family: rig.font; pixelSize: 17 * win.u; bold: true } }
        Timer { id: toastTimer; interval: toast.bad ? 7000 : 4000; onTriggered: toast.opacity = 0 }
        Connections {
            target: rig
            function onShortsChanged() {
                var t = rig.shorts && rig.shorts.text ? rig.shorts.text : ""
                if (t && t !== toast.text && !win.shortsOpen) { toast.text = t; toast.opacity = 1; toastTimer.restart() }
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
        c: win.c; u: win.compact ? win.u * 0.85 : win.u; fontFamily: rig.font
        onVisibleChanged: visible ? studio.open() : studio.close()
        onClose: win.studioOpen = false
        onPractice: function (id) { rig.shortsAction("select", id); win.studioOpen = false; win.shortsOpen = true }
    }

    // ------------------------------------------------------------------ search
    SearchPanel {
        id: searchPanel
        anchors.fill: parent
        visible: win.searchOpen
        c: win.c; u: win.compact ? win.u * 0.9 : win.u * 1.1; fontFamily: rig.font
        onClose: win.searchOpen = false
    }

    // ------------------------------------------------------------------ the tuner (SW10)
    TunerView {
        anchors.fill: parent
        visible: !!rig.tunerState.on
        t: rig.tunerState; c: win.c; u: win.u; fontFamily: rig.font
        compact: win.compact
        opacity: visible ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 160 } }
    }

    // ------------------------------------------------------------------ guitars + calibration
    GuitarPanel {
        id: guitarPanel
        anchors.fill: parent
        visible: win.guitarsOpen
        guitars: rig.guitars; c: win.c; u: win.compact ? win.u * 0.8 : win.u * 1.15; fontFamily: rig.font
        onClose: win.guitarsOpen = false
    }

    // ------------------------------------------------------------------ start / stop / error
    Rectangle {
        anchors.fill: parent
        visible: win.engine === "starting" || win.engine === "stopping" || win.engine === "error"
        color: Qt.rgba(win.dim.r, win.dim.g, win.dim.b, 0.88)
        Column {
            anchors.centerIn: parent
            width: parent.width * 0.8
            spacing: 18 * win.u
            Rectangle {  // a slow spinner, only while starting or stopping
                anchors.horizontalCenter: parent.horizontalCenter
                visible: win.engine !== "error"
                width: 54 * win.u; height: width; radius: width / 2
                color: "transparent"
                border.width: Math.max(2, 5 * win.u)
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
            Text {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                text: win.engineText()
                color: win.engineHue()
                font { family: rig.font; pixelSize: 34 * win.u; bold: true; letterSpacing: 3 * win.u }
            }
            Text {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.WordWrap
                text: (win.status.detail || "") + (win.engine === "error" ? "\n\nClose the window to quit." : "")
                color: win.c.foreground
                font { family: rig.font; pixelSize: 20 * win.u }
            }
        }
    }
}
