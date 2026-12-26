import QtCore
import QtQuick
import QtQuick.Dialogs
import QtQuick.Layouts

// STUDIO: add a song (picker or drop), its Backing is made while the rig is closed, and its Sections
// are marked on the waveform: name the part and Claude proposes where it is, listen, drag the
// markers, save. Saved Sections are Practice's library (SHORTS panel, bank 9 SW5). The markers snap onto
// the song's steady beats once its grid is in (D68); Shift while dragging places one freely.
//
// On the responsive primitives (D95, qml/README-UI.md), laid out per breakpoint:
//   - wide (>= 1100 px): the songs in a column on the left; else a strip of song chips along the top
//     that slides sideways, next to Add a song and Back.
//   - the song's title and Backing stay at the top, and the name box, Backing removes and Save /
//     Save and practice stay pinned at the foot, on one line with room or two without, so Save is
//     always on screen.
//   - between them: the Sections, the waveform, the ruler, the transport, the exact markers and
//     Ask Claude. With room the waveform grows, up to about a third of the window (waveCap), and the
//     rest is calm space at the foot; on a short window they scroll, the waveform at its minimum height. The marker cards and Hear reflow (UiGrid, a wrapping row).
Rectangle {
    id: view
    // YouTube's auto channels name the artist "Dream Theater - Topic": the artist is the part before (D99)
    function artistName(a) { return String(a || "").replace(/\s*[-–]\s*Topic$/, "") }
    signal close()
    signal practice(string sectionId)

    readonly property bool typing: partBox.input.activeFocus || nameBox.input.activeFocus
    readonly property var song: studio.song
    readonly property var wave: studio.wave
    readonly property var play: studio.play
    readonly property var ask: studio.ask
    readonly property var grid: studio.grid
    readonly property real duration: wave.duration > 0 ? wave.duration : (song.duration || 0)

    // the Section being edited ("" id = a new one)
    property string editId: ""
    property real cue: -1
    property real first: -1
    property real end: -1
    property real bpm: 0
    property string remove: "guitar"
    readonly property bool hasDraft: first >= 0 && end > first
    property string appliedAsk: ""
    property string proposalNote: ""  // how far Claude's markers moved onto the beat

    // the visible stretch of the song
    property real viewStart: 0
    property real viewEnd: Math.max(1, duration)

    color: "transparent"  // a page like the others: the shell's backdrop is behind it
    MouseArea { anchors.fill: parent }  // nothing under the studio takes a click

    function fmt(t) {
        if (t < 0 || isNaN(t)) return "–"
        var m = Math.floor(t / 60), s = t - m * 60
        return m + ":" + (s < 10 ? "0" : "") + s.toFixed(1)
    }
    function runIn() { return bpm > 0 ? 2 * 4 * 60 / bpm : 4 }
    function clearDraft() { editId = ""; cue = -1; first = -1; end = -1; bpm = 0; remove = "guitar"; nameBox.input.text = "" }
    function load(s) {
        editId = s.id; nameBox.input.text = s.name; cue = s.cue; first = s.first_note; end = s.end
        bpm = s.bpm || 0; remove = s.remove || "guitar"; zoomToDraft()
    }
    function useProposal(r) {  // onto the beat where it's steady, like a dragged marker
        editId = ""; nameBox.input.text = r.name || ""; bpm = r.bpm || 0
        first = studio.snap(r.first_note); end = studio.snap(r.end)
        cue = studio.snap(Math.max(0, first - runIn())); remove = r.remove || "guitar"
        var moved = []
        if (first !== r.first_note) moved.push("first note " + signed(first - r.first_note))
        if (end !== r.end) moved.push("end " + signed(end - r.end))
        proposalNote = moved.length ? "moved onto the beat: " + moved.join(", ") : ""
        zoomToDraft()
    }
    function signed(d) { return (d >= 0 ? "+" : "−") + Math.abs(d).toFixed(2) + " s" }
    function zoomTo(a, b) {
        var span = Math.max(3, b - a)
        viewStart = Math.max(0, a); viewEnd = Math.min(Math.max(duration, 1), viewStart + span)
    }
    function zoomToDraft() {
        if (hasDraft) { var a = Math.max(0, cue >= 0 ? cue : first) ; var pad = (end - a) * 0.12 + 2; zoomTo(a - pad, end + pad) }
    }
    function wholeSong() { viewStart = 0; viewEnd = Math.max(1, duration) }
    // free: exactly at t (Shift-drag, − / +); else onto the nearest steady beat if one is near
    function setMarker(which, t, free) {
        t = Math.max(0, Math.min(duration, t))
        if (!free) t = studio.snap(t)
        if (which === "cue") cue = Math.min(t, first >= 0 ? first : t)
        else if (which === "first") { first = t; if (cue < 0 || cue > t) cue = studio.snap(Math.max(0, t - runIn())); if (end >= 0 && end <= t) end = Math.min(duration, t + 1) }
        else { end = Math.max(t, first >= 0 ? first + 0.5 : t) }
    }
    function save(thenPractice) {
        var id = studio.saveSection({ id: editId, name: nameBox.input.text, cue: cue, first_note: first, end: end, remove: remove, bpm: bpm })
        if (id !== "") { editId = id; if (thenPractice) view.practice(id) }
    }

    onWaveChanged: if (wave.id && viewEnd <= 1.01) wholeSong()
    Connections {
        target: studio
        function onSongChanged() {
            if (studio.song.id === view.lastSong) return
            view.lastSong = studio.song.id; view.clearDraft(); view.wholeSong()
            var start = (studio.song.sections || []).filter(function (s) { return s.id === studio.startSection })
            if (start.length) Qt.callLater(view.load, start[0])  // once the song's wave (and duration) is in
        }
        function onAskChanged() {  // a fresh proposal fills an empty draft by itself
            var a = studio.ask
            if (a.state === "done" && a.id !== view.appliedAsk) {
                view.appliedAsk = a.id
                if (!view.hasDraft) view.useProposal(a.result)
            }
        }
    }
    property string lastSong: ""

    Shortcut { sequence: "Space"; enabled: view.visible && !view.typing; onActivated: studio.toggle() }
    Shortcut { sequence: "Escape"; enabled: view.visible && !view.typing; onActivated: view.close() }

    FileDialog {
        id: picker
        title: "Add a song"
        currentFolder: StandardPaths.writableLocation(StandardPaths.DownloadLocation)
        nameFilters: ["Audio (*.mp3 *.flac *.wav *.m4a *.ogg *.opus *.aac *.aiff)", "All files (*)"]
        onAccepted: studio.addSong(selectedFile.toString())
    }

    DropArea {
        id: drop
        anchors.fill: parent
        onDropped: function (d) { for (var i = 0; i < d.urls.length; i++) studio.addSong(d.urls[i].toString()) }
    }

    // ---------------------------------------------------------------- layout, per breakpoint
    readonly property bool sideSongs: width >= 1100                              // the songs in a column
    readonly property real waveMin: Math.max(Ui.dp(110), Math.min(Ui.dp(200), height * 0.25))
    // with room the waveform grows, but only to about a third of the window: past that it's no easier to
    // mark, so the rest is calm space under the controls (a 960x1080 tile had a 700 px wave)
    readonly property real waveCap: Math.max(waveMin, Math.min(Ui.dp(320), height * 0.35))
    function backingHue(state) {
        return ({ ready: Ui.c.green, failed: Ui.c.red, running: Ui.c.yellow, paused: Ui.c.orange, waiting: Ui.c.yellow })[state] || Ui.c.muted
    }
    // whether the middle fits without scrolling: checked after layout settles (a binding would loop through it)
    property bool middleFits: false
    function checkFit() { middleFits = middle.height >= middle.body.implicitHeight + 1 }
    function songIndex() {
        for (var i = 0; i < studio.songs.length; i++) if (studio.songs[i].id === view.song.id) return i
        return -1
    }

    component Field: Rectangle {  // a one-line text box, a full touch target tall
        property alias input: inp
        property string hint
        implicitHeight: Ui.touch
        implicitWidth: Ui.dp(200)
        radius: Ui.radiusS
        color: inp.activeFocus ? Ui.c.selection : Ui.c.background
        TextInput {
            id: inp
            anchors { fill: parent; leftMargin: Ui.gapS; rightMargin: Ui.gapS }
            verticalAlignment: TextInput.AlignVCenter
            color: Ui.c.bright_foreground; clip: true; selectByMouse: true
            font { family: Ui.font; pixelSize: Ui.body }
            onTextChanged: if (!activeFocus) cursorPosition = 0  // a loaded name shows its start
            UiText { anchors.fill: parent; visible: !inp.text && !inp.activeFocus; text: parent.parent.hint; color: Ui.c.foreground }
        }
    }
    component Caption: UiText { color: Ui.c.foreground }  // the words beside a group of buttons

    ColumnLayout {
        anchors { fill: parent; margins: Ui.margin }
        spacing: Ui.gapM

        // ------------------------------------------------------------ the top bar (no songs column)
        RowLayout {
            visible: !view.sideSongs
            Layout.fillWidth: true
            spacing: Ui.gapM
            UiText { role: "title"; text: "Studio"; color: Ui.c.bright_foreground; visible: !Ui.narrow }
            ListView {  // the songs as chips: slides sideways
                id: songStrip
                Layout.fillWidth: true
                Layout.preferredHeight: Ui.touch
                orientation: ListView.Horizontal
                spacing: Ui.gapS
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                model: studio.songs
                currentIndex: view.songIndex()
                onCurrentIndexChanged: if (currentIndex >= 0) positionViewAtIndex(currentIndex, ListView.Contain)
                delegate: Rectangle {
                    id: chip
                    required property var modelData
                    readonly property bool current: modelData.id === view.song.id
                    width: Math.min(Ui.dp(240), chipRow.implicitWidth + 2 * Ui.gapM)
                    height: songStrip.height
                    radius: Ui.radiusS
                    color: current ? Qt.alpha(Ui.c.cyan, 0.16) : chipArea.containsMouse ? Ui.c.lighter_background : "transparent"
                    border.width: Ui.line
                    border.color: current ? Ui.c.cyan : Ui.c.selection
                    RowLayout {
                        id: chipRow
                        anchors { fill: parent; leftMargin: Ui.gapM; rightMargin: Ui.gapM }
                        spacing: Ui.gapS
                        Rectangle { visible: chip.modelData.backing !== "ready"; implicitWidth: Math.max(6, Ui.dp(8)); implicitHeight: implicitWidth; radius: width / 2
                                    color: view.backingHue(chip.modelData.backing) }  // its Backing isn't ready
                        UiText { Layout.fillWidth: true; font.bold: true; color: Ui.c.bright_foreground; text: chip.modelData.title }
                    }
                    Rectangle {  // Demucs' progress
                        visible: chip.modelData.backing === "running" || chip.modelData.backing === "paused"
                        anchors { left: parent.left; bottom: parent.bottom; margins: Ui.line }
                        width: (parent.width - 2 * Ui.line) * chip.modelData.progress; height: Math.max(2, Ui.dp(3))
                        color: chip.modelData.backing === "paused" ? Ui.c.orange : Ui.c.yellow
                    }
                    MouseArea { id: chipArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: studio.selectSong(chip.modelData.id) }
                }
            }
            UiButton { text: Ui.narrow ? "Add" : "Add a song"; icon: "plus"; tone: "cyan"; onClicked: picker.open() }
            UiButton { text: "Back"; icon: "back"; hint: Ui.narrow ? "" : "Esc"; action: true; onClicked: view.close() }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: Ui.gapL

            // ------------------------------------------------------------ songs (a column with room)
            ColumnLayout {
                visible: view.sideSongs
                Layout.preferredWidth: Ui.dp(260)
                Layout.maximumWidth: Ui.dp(260)
                Layout.fillHeight: true
                spacing: Ui.gapM
                RowLayout {
                    Layout.fillWidth: true
                    spacing: Ui.gapS
                    UiText { Layout.fillWidth: true; role: "title"; text: "Studio"; color: Ui.c.bright_foreground }
                    UiButton { text: "Back"; icon: "back"; hint: "Esc"; action: true; onClicked: view.close() }
                }
                UiButton { Layout.fillWidth: true; visible: studio.songs.length > 0; text: "Add a song"; icon: "plus"; tone: "cyan"; onClicked: picker.open() }
                UiList {
                    id: songList
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    model: studio.songs
                    delegate: FxPanel {
                        id: songRow
                        required property var modelData
                        readonly property bool current: modelData.id === view.song.id
                        width: ListView.view.width
                        height: songCol.implicitHeight + 2 * Ui.gapS
                        radius: Ui.radiusS
                        border.width: current ? 2 * Ui.line : 0
                        hue: Ui.c.cyan
                        selected: current
                        hot: songArea.containsMouse
                        pressed: songArea.pressed
                        ColumnLayout {
                            id: songCol
                            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: Ui.gapS + Ui.gapXs }
                            spacing: Ui.gapXs / 2
                            UiText { Layout.fillWidth: true; role: "bodyLarge"; font.bold: true; color: Ui.c.bright_foreground; text: songRow.modelData.title }
                            UiText { Layout.fillWidth: true; visible: text !== ""; text: view.artistName(songRow.modelData.artist) }
                            UiText { Layout.fillWidth: true; visible: songRow.modelData.backing !== "ready"; color: view.backingHue(songRow.modelData.backing)
                                     text: songRow.modelData.backingText }  // a Backing that's ready goes without saying
                            Rectangle {  // Demucs' progress
                                visible: songRow.modelData.backing === "running" || songRow.modelData.backing === "paused"
                                Layout.fillWidth: true; implicitHeight: Math.max(2, Ui.dp(3)); radius: height / 2; color: Ui.c.selection
                                Rectangle { width: parent.width * songRow.modelData.progress; height: parent.height; radius: height / 2
                                            color: songRow.modelData.backing === "paused" ? Ui.c.orange : Ui.c.yellow }
                            }
                        }
                        MouseArea { id: songArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                    onClicked: studio.selectSong(songRow.modelData.id) }
                    }
                }
                UiText {
                    Layout.fillWidth: true
                    visible: studio.songs.length > 0
                    wrapMode: Text.WordWrap; maximumLineCount: 2
                    text: "Or drop a song file anywhere here."
                }
            }

            // ------------------------------------------------------------ the song
            ColumnLayout {
                id: editor
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: Ui.gapM
                visible: !!view.song.id

                RowLayout {  // its title, and its Backing
                    Layout.fillWidth: true
                    Layout.rightMargin: middle.gutter  // level with the scrolling middle's right edge
                    spacing: Ui.gapM
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 0
                        UiText { Layout.fillWidth: true; role: "title"; text: view.song.title || "" }
                        UiText { Layout.fillWidth: true; visible: text !== ""  // the Backing, while it isn't ready
                                 text: view.song.backing === "ready" ? "" : (view.song.backingText || "") + (view.song.error ? ": " + view.song.error : "")
                                 color: view.backingHue(view.song.backing) }
                    }
                    UiButton { visible: view.song.backing === "none" || view.song.backing === "failed"; text: "Make the Backing"; tone: "yellow"
                               onClicked: studio.queueBacking(view.song.id) }
                    UiButton { visible: ["waiting", "running", "paused"].indexOf(view.song.backing) >= 0; text: "Cancel the Backing"
                               Layout.maximumWidth: editor.width * 0.4
                               onClicked: studio.cancelBacking(view.song.id) }
                }

                UiScroll {
                    id: middle
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.preferredHeight: 0                  // the space left between the top and the foot,
                    Layout.maximumHeight: middle.body.implicitHeight + view.waveCap - view.waveMin + 2  // up to the waveform's cap
                    Layout.verticalStretchFactor: 1000         // it takes the spare height first, the calm space below the rest
                    fill: view.middleFits    // it all fits: the waveform takes what's spare
                    onHeightChanged: Qt.callLater(view.checkFit)
                    Connections { target: middle.body; function onImplicitHeightChanged() { Qt.callLater(view.checkFit) } }
                    spacing: Ui.gapM

                    // the saved Sections of this song
                    Flow {
                        Layout.fillWidth: true
                        spacing: Ui.gapS
                        Repeater {
                            model: view.song.sections || []
                            UiButton { required property var modelData
                                       width: Math.min(implicitWidth, parent ? parent.width : implicitWidth)  // a long name elides
                                       text: modelData.name + "  " + view.fmt(modelData.end - modelData.first_note).replace(/\.\d$/, "")
                                       checked: view.editId === modelData.id; tone: "cyan"; onClicked: view.load(modelData) }
                        }
                        UiButton { text: "New Section"; icon: "plus"; checked: view.editId === "" && view.hasDraft; onClicked: { view.clearDraft(); view.wholeSong() } }
                    }

                    // ---------------------------------------------------------- the waveform
                    Item {
                        id: waveBox
                        clip: true
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.preferredHeight: view.waveMin
                        Layout.minimumHeight: view.waveMin
                        Layout.maximumHeight: view.waveCap
                        readonly property real tagH: Math.ceil(tagMetrics.height) + Ui.gapXs
                        function tx(t) { return (t - view.viewStart) / Math.max(0.001, view.viewEnd - view.viewStart) * width }
                        function xt(x) { return view.viewStart + x / Math.max(1, width) * (view.viewEnd - view.viewStart) }
                        FontMetrics { id: tagMetrics; font { family: Ui.font; pixelSize: Ui.caption; bold: true } }

                        Rectangle { anchors.fill: parent; radius: Ui.radiusM; color: Ui.c.background }
                        Canvas {
                            id: canvas
                            anchors.fill: parent
                            anchors.margins: Math.max(2, Ui.line * 2)
                            property var peaks: view.wave.peaks || []
                            property var guitar: view.wave.guitar || []
                            property real rate: view.wave.rate || 20
                            property var beats: view.grid.beats || []
                            property var bars: view.grid.bars || []
                            onPeaksChanged: requestPaint()
                            onBeatsChanged: requestPaint()
                            onWidthChanged: requestPaint()
                            onHeightChanged: requestPaint()
                            Connections { target: view; function onViewStartChanged() { canvas.requestPaint() } function onViewEndChanged() { canvas.requestPaint() } }
                            function envelope(ctx, data, color, scale) {  // the loudest of each pixel's stretch, mirrored
                                var n = data.length, mid = height / 2, span = view.viewEnd - view.viewStart
                                if (!n) return
                                ctx.fillStyle = color
                                for (var x = 0; x < width; x++) {
                                    var a = Math.floor((view.viewStart + x / width * span) * rate)
                                    var b = Math.max(a + 1, Math.floor((view.viewStart + (x + 1) / width * span) * rate))
                                    var m = 0
                                    for (var i = Math.max(0, a); i < Math.min(n, b); i++) if (data[i] > m) m = data[i]
                                    var h = m / 255 * (mid - 2) * scale
                                    if (h > 0.5) ctx.fillRect(x, mid - h, 1, 2 * h)
                                }
                            }
                            function ticks(ctx) {  // the steady beats (short ticks) and the kick's likely bar 1s, where there's room
                                var span = view.viewEnd - view.viewStart, px = width / Math.max(0.001, span)
                                var beat = view.grid.beat || 0, tick = Ui.dp(6)
                                if (!beats.length || beat * px < 4) return
                                ctx.fillStyle = Ui.c.foreground
                                ctx.globalAlpha = 0.45
                                for (var i = 0; i < beats.length; i++) {
                                    var t = beats[i][0]
                                    if (t < view.viewStart || !beats[i][1]) continue
                                    if (t > view.viewEnd) break
                                    var x = Math.round((t - view.viewStart) * px)
                                    ctx.fillRect(x, 0, 1, tick); ctx.fillRect(x, height - tick, 1, tick)
                                }
                                for (var j = 0; j < bars.length; j++) {
                                    if (bars[j] < view.viewStart) continue
                                    if (bars[j] > view.viewEnd) break
                                    var bx = Math.round((bars[j] - view.viewStart) * px), w = Math.max(1, Math.round(Ui.scale))
                                    ctx.globalAlpha = 0.10; ctx.fillRect(bx, 0, 1, height)
                                    ctx.globalAlpha = 0.55; ctx.fillRect(bx, 0, w, 2 * tick); ctx.fillRect(bx, height - 2 * tick, w, 2 * tick)
                                }
                                ctx.globalAlpha = 1
                            }
                            onPaint: {
                                var ctx = getContext("2d")
                                ctx.reset()
                                ticks(ctx)
                                ctx.globalAlpha = guitar.length ? 0.45 : 0.85
                                envelope(ctx, peaks, Ui.c.accent, 1)
                                ctx.globalAlpha = 0.85
                                envelope(ctx, guitar, Ui.c.yellow, 1)
                            }
                        }
                        UiText {  // no wave yet, or none to be had: why, in a sentence
                            objectName: "studioWaveNote"
                            anchors.centerIn: parent
                            width: Math.min(implicitWidth, parent.width - 2 * Ui.gapL)
                            horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap
                            visible: !(view.wave.peaks || []).length
                            role: "bodyLarge"
                            text: view.wave.error || "Reading the waveform…"
                            color: view.wave.error ? Ui.c.orange : Ui.c.foreground
                        }

                        MouseArea {  // click = play from there; wheel = zoom around the pointer, sideways = scroll
                            anchors.fill: parent
                            cursorShape: Qt.IBeamCursor
                            onClicked: function (m) { studio.playFrom(waveBox.xt(m.x)) }
                            onWheel: function (w) {
                                var span = view.viewEnd - view.viewStart
                                if (w.angleDelta.x !== 0 || (w.modifiers & Qt.ShiftModifier)) {
                                    var d = -(w.angleDelta.x || w.angleDelta.y) / 120 * span * 0.1
                                    var s = Math.max(0, Math.min(view.duration - span, view.viewStart + d))
                                    view.viewStart = s; view.viewEnd = s + span
                                    return
                                }
                                var at = waveBox.xt(w.x), k = w.angleDelta.y > 0 ? 0.8 : 1.25
                                var ns = Math.max(3, Math.min(view.duration, span * k))
                                var st = Math.max(0, Math.min(view.duration - ns, at - (at - view.viewStart) * ns / span))
                                view.viewStart = st; view.viewEnd = st + ns
                            }
                        }

                        Repeater {  // the other saved Sections: a tint, and their name under the markers' tags
                            model: view.song.sections || []
                            Rectangle {
                                id: other
                                required property var modelData
                                readonly property real shownW: Math.min(x + width, waveBox.width) - Math.max(x, 0)  // the part in view
                                visible: modelData.id !== view.editId && x + width > 0 && x < waveBox.width
                                x: waveBox.tx(modelData.first_note); width: waveBox.tx(modelData.end) - x
                                y: 0; height: waveBox.height
                                color: Qt.alpha(Ui.c.magenta, 0.10)
                                border.width: Ui.line; border.color: Qt.alpha(Ui.c.magenta, 0.45)
                                Item {  // its name: a solid pill, a touch-tall grip around it
                                    visible: other.shownW - 2 * Ui.gapXs >= Ui.dp(48) && waveBox.height >= 3 * waveBox.tagH + Ui.minTouch
                                    x: Math.max(0, -other.x) + Ui.gapXs
                                    y: waveBox.tagH + Ui.gapXs
                                    width: Math.min(secName.implicitWidth + 2 * Ui.gapS, other.shownW - 2 * Ui.gapXs)
                                    height: Ui.minTouch
                                    Rectangle {
                                        anchors.verticalCenter: parent.verticalCenter
                                        width: parent.width; height: waveBox.tagH
                                        radius: Ui.radiusS / 2
                                        color: Ui.c.darker_background
                                        border.width: Ui.line; border.color: Qt.alpha(Ui.c.magenta, 0.6)
                                        UiText { id: secName; anchors { fill: parent; leftMargin: Ui.gapS; rightMargin: Ui.gapS }
                                                 role: "caption"; font.bold: true; color: Ui.c.magenta; text: other.modelData.name }
                                    }
                                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: view.load(other.modelData) }
                                }
                            }
                        }

                        Rectangle {  // the run-in: cue -> first note
                            visible: view.hasDraft && view.cue >= 0
                            x: waveBox.tx(view.cue); width: Math.max(0, waveBox.tx(view.first) - x); height: waveBox.height
                            color: Qt.alpha(Ui.c.cyan, 0.07)
                        }
                        Rectangle {  // the Section: first note -> end
                            visible: view.hasDraft
                            x: waveBox.tx(view.first); width: Math.max(0, waveBox.tx(view.end) - x); height: waveBox.height
                            color: Qt.alpha(Ui.c.cyan, 0.16)
                        }

                        // a marker: its line, a tag that reaches into the Section (FIRST NOTE right of its line,
                        // END left of it, CUE at the foot), kept inside the waveform, and a touch-wide grip
                        component Marker: Item {
                            id: mk
                            property string which
                            property real t
                            property color hue
                            property string label
                            property bool leftward: false
                            property bool foot: false
                            property real row: 0
                            visible: t >= 0 && x > -width && x < waveBox.width + width
                            x: waveBox.tx(t) - width / 2
                            width: Ui.minTouch
                            height: waveBox.height
                            Rectangle { anchors.horizontalCenter: parent.horizontalCenter; width: Math.max(2, Ui.dp(2)); height: parent.height; color: mk.hue }
                            Rectangle {
                                id: tag
                                readonly property real want: mk.leftward ? mk.width / 2 - width : mk.width / 2
                                x: Math.max(-mk.x, Math.min(waveBox.width - mk.x - width, want))
                                y: mk.foot ? parent.height - height - Ui.gapXs : Ui.gapXs + mk.row * (waveBox.tagH + Ui.gapXs)
                                width: tagText.implicitWidth + 2 * Ui.gapS; height: waveBox.tagH
                                radius: Ui.radiusS / 2; color: mk.hue
                                Text { id: tagText; anchors.centerIn: parent; text: mk.label; color: Ui.c.darker_background
                                       font { family: Ui.font; pixelSize: Ui.caption; bold: true; letterSpacing: 0.5 * Ui.scale } }
                            }
                            MouseArea {  // Cue and First note closer than a grip is wide: each keeps its own side
                                readonly property real apart: (waveBox.tx(view.first) - waveBox.tx(view.cue)) / 2
                                x: mk.which === "cue" ? Math.min(0, apart - width / 2) : mk.which === "first" && view.cue >= 0 ? Math.max(0, width / 2 - apart) : 0
                                width: mk.width; height: mk.height
                                cursorShape: Qt.SizeHorCursor
                                preventStealing: true
                                onPositionChanged: function (m) { if (pressed) view.setMarker(mk.which, waveBox.xt(mapToItem(waveBox, m.x, 0).x), !!(m.modifiers & Qt.ShiftModifier)) }
                            }
                        }
                        Marker { which: "cue"; t: view.cue; hue: Ui.c.foreground; label: "Cue"; foot: true }
                        Marker { id: firstMk; which: "first"; t: view.first; hue: Ui.c.cyan; label: "First note" }
                        Marker {
                            which: "end"; t: view.end; hue: Ui.c.magenta; label: "End"; leftward: true
                            // a Section too short in view for both tags side by side: END's goes a row lower
                            row: waveBox.tx(view.end) - waveBox.tx(view.first) < endMetrics.width + firstMetrics.width + 4 * Ui.gapS + Ui.gapXs ? 1 : 0
                        }
                        TextMetrics { id: firstMetrics; font: tagMetrics.font; text: "First note" }
                        TextMetrics { id: endMetrics; font: tagMetrics.font; text: "End" }

                        Rectangle {  // the playhead
                            visible: view.play.pos >= view.viewStart && view.play.pos <= view.viewEnd
                            x: waveBox.tx(view.play.pos); width: Math.max(2, Ui.dp(2)); height: waveBox.height
                            color: view.play.playing ? Ui.c.bright_foreground : Ui.c.dark_foreground
                        }
                    }

                    // the time ruler, the zoom and the legend
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: Ui.gapS
                        UiText { text: view.fmt(view.viewStart) }
                        UiText {  // the beat grid: what snapping does here
                            Layout.fillWidth: true; Layout.preferredWidth: 1
                            text: ({ loading: "Finding the beat…",
                                     failed: "No steady beat to snap to",
                                     ready: (view.grid.beats || []).length
                                            ? "Shift-drag ignores the beat"
                                            : "No steady beat to snap to" })[view.grid.state] || ""
                        }
                        UiButton { size: "s"; text: "Whole song"; onClicked: view.wholeSong() }
                        UiButton { size: "s"; text: Ui.narrow ? "Zoom in" : "Zoom to Section"; enabled: view.hasDraft; onClicked: view.zoomToDraft() }
                        Item { Layout.fillWidth: true; Layout.preferredWidth: 1 }
                        Repeater {  // the legend: what the two colours are
                            model: (view.wave.guitar || []).length > 0 && !Ui.narrow ? [["Song", Ui.c.accent], ["Its guitar", Ui.c.yellow]] : []
                            RowLayout {
                                required property var modelData
                                spacing: Ui.gapXs
                                Rectangle { implicitWidth: Math.max(8, Ui.dp(9)); implicitHeight: implicitWidth; radius: Ui.radiusS / 3; color: modelData[1] }
                                UiText { text: modelData[0] }
                            }
                        }
                        UiText { text: view.fmt(view.viewEnd) }
                    }

                    // the transport: Hear goes on a line of its own when both don't fit
                    GridLayout {
                        id: transport
                        Layout.fillWidth: true
                        // from the body's width: a layout of rows that don't stretch is only as wide as they are
                        readonly property bool oneLine: playRow.implicitWidth + hearRow.implicitWidth + Ui.gapXl <= middle.body.width
                        columns: oneLine ? 3 : 1
                        columnSpacing: Ui.gapM
                        rowSpacing: Ui.gapS
                        RowLayout {
                            id: playRow
                            spacing: Ui.gapS
                            UiButton { text: view.play.playing ? "Pause" : "Play"; icon: view.play.playing ? "pause" : "play"; tone: "green"; checked: view.play.playing; hint: Ui.level >= 2 ? "Space" : ""
                                       onClicked: studio.toggle() }
                            UiText { text: view.fmt(view.play.pos) + " / " + view.fmt(view.duration); font.bold: true }
                            UiButton { text: "From the cue"; enabled: view.hasDraft; onClicked: studio.playRange(view.cue >= 0 ? view.cue : view.first, view.end) }
                            UiButton { text: "Last 4 s"; enabled: view.hasDraft; onClicked: studio.playRange(Math.max(view.first, view.end - 4), view.end + 1.5) }
                        }
                        Item { visible: transport.oneLine; Layout.fillWidth: true }
                        RowLayout {
                            id: hearRow
                            spacing: Ui.gapS
                            Caption { text: "Hear" }
                            Repeater {
                                model: [["song", "The song"], ["guitar", "No guitar"], ["guitar+vocals", "No guitar or vocals"]]
                                UiButton { required property var modelData; text: modelData[1]; checked: view.play.source === modelData[0]; tone: "cyan"
                                           enabled: modelData[0] === "song" || !!(view.song.backings && view.song.backings[modelData[0]])
                                           onClicked: studio.setSource(modelData[0]) }
                            }
                        }
                    }

                    // the markers, exact
                    UiGrid {
                        Layout.fillWidth: true
                        minCell: 290
                        maxColumns: 3
                        Repeater {
                            model: [["cue", "Cue: where each pass starts", "foreground"], ["first", "First note: where the Short starts", "cyan"],
                                    ["end", "End: where it loops back", "magenta"]]
                            ColumnLayout {
                                id: mrow
                                required property var modelData
                                readonly property real t: modelData[0] === "cue" ? view.cue : modelData[0] === "first" ? view.first : view.end
                                readonly property string place: view.grid.state === "ready" && t >= 0 ? studio.place(t) : ""
                                Layout.fillWidth: true
                                spacing: 0
                                Caption { Layout.fillWidth: true; text: mrow.modelData[1]; color: Ui.c[mrow.modelData[2]] }
                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: Ui.gapXs
                                    UiText { role: "bodyLarge"; font.bold: true; color: Ui.c.bright_foreground; text: view.fmt(mrow.t) }
                                    UiText { Layout.fillWidth: true; Layout.leftMargin: Ui.gapXs; color: Ui.c.green
                                             text: mrow.place ? "On the beat" : "" }
                                    UiButton { size: "s"; icon: "minus"; enabled: mrow.t >= 0; Accessible.name: "0.1 s earlier"; onClicked: view.setMarker(mrow.modelData[0], mrow.t - 0.1, true) }
                                    UiButton { size: "s"; icon: "plus"; enabled: mrow.t >= 0; Accessible.name: "0.1 s later"; onClicked: view.setMarker(mrow.modelData[0], mrow.t + 0.1, true) }
                                    UiButton { size: "s"; text: "Set here"; Accessible.name: "Put it where the song is now"; onClicked: view.setMarker(mrow.modelData[0], view.play.pos) }
                                }
                            }
                        }
                    }

                    // Ask Claude: the proposal goes under the box when the row is narrow
                    GridLayout {
                        id: askRow
                        Layout.fillWidth: true
                        readonly property bool oneLine: width >= Ui.dp(760)
                        columns: oneLine ? 3 : 2
                        columnSpacing: Ui.gapS
                        rowSpacing: Ui.gapS
                        Field { id: partBox; Layout.fillWidth: true; Layout.minimumWidth: Ui.dp(160)
                                hint: "Name a part and Claude finds it: \"the unison, part 1\", \"the solo\"…"
                                input.onAccepted: if (input.text.trim()) studio.askClaude(input.text) }
                        UiButton { text: view.ask.state === "running" ? "Cancel" : "Ask Claude"; tone: "yellow"
                                   onClicked: view.ask.state === "running" ? studio.cancelAsk() : (partBox.input.text.trim() ? studio.askClaude(partBox.input.text) : partBox.input.forceActiveFocus()) }
                        UiButton {  // put the proposal on the markers again (after editing something else)
                            visible: view.ask.state === "done"; text: "Use Claude's markers"; tone: "yellow"
                            Layout.columnSpan: askRow.oneLine ? 1 : 2
                            Layout.alignment: Qt.AlignRight
                            Layout.maximumWidth: askRow.width
                            onClicked: view.useProposal(view.ask.result)
                        }
                    }
                    UiText {
                        Layout.fillWidth: true
                        visible: !!view.ask.state
                        wrapMode: Text.WordWrap
                        maximumLineCount: 3
                        text: {
                            var a = view.ask
                            if (a.state === "running") return "Claude is looking for \"" + a.part + "\": " + Math.floor(a.elapsed / 60) + ":" + String(a.elapsed % 60).padStart(2, "0")
                                                           + (a.log && a.log.length ? ". " + a.log[a.log.length - 1] : "")
                            if (a.state === "done") return "\"" + a.part + "\" (" + (a.result.confidence || "?") + "): " + fmt(a.result.first_note) + "–" + fmt(a.result.end)
                                                           + (view.proposalNote ? " (" + view.proposalNote + ")" : "") + ". " + (a.result.why || "")
                            if (a.state === "failed") return "Claude couldn't place \"" + a.part + "\": " + a.error
                            return "Cancelled."
                        }
                        color: view.ask.state === "failed" ? Ui.c.red : Ui.c.foreground
                    }

                    // the Section's sound (D100): the preset practice and filming start it on, once, and the record's tuning (a number: D138)
                    ColumnLayout {
                        id: soundRow
                        objectName: "studioSound"
                        Layout.fillWidth: true
                        spacing: Ui.gapXs
                        readonly property var sec: (view.song.sections || []).filter(function (s) { return s.id === view.editId })[0] || null
                        readonly property var snd: sec ? (sec.sound || {}) : (view.song.suggested || {})
                        readonly property var sug: view.song.suggested || {}
                        readonly property int pitch: sec && sec.hasPitch ? sec.pitch_st : 0
                        Caption { Layout.fillWidth: true; text: "The sound it starts on" }
                        UiText {
                            Layout.fillWidth: true
                            role: "body"
                            elide: Text.ElideRight
                            text: (soundRow.snd.name ? soundRow.snd.name + " (bank " + soundRow.snd.bank + " SW" + soundRow.snd.switch + ")"
                                                       + (soundRow.sec ? "" : ", suggested. Save the Section to keep it")
                                                     : "No preset, so it plays on whatever is on")
                                  + (soundRow.sec && soundRow.sec.hasPitch ? ", record's tuning " + (soundRow.pitch > 0 ? "+" : soundRow.pitch < 0 ? "−" : "")
                                                     + Math.abs(soundRow.pitch) + " semitone" + (Math.abs(soundRow.pitch) === 1 ? "" : "s") : "")
                                  + (soundRow.sug.record_st ? ". The record is " + Math.abs(soundRow.sug.record_st) + " semitone" + (Math.abs(soundRow.sug.record_st) === 1 ? "" : "s") + " down" : "")
                        }
                        Flow {
                            Layout.fillWidth: true
                            visible: !!soundRow.sec
                            spacing: Ui.gapS
                            UiButton { size: "s"; text: "Use what's playing"; onClicked: studio.setSectionSound(view.editId, "playing") }
                            UiButton { size: "s"; text: "Use the suggested one"; visible: !!soundRow.sug.name; onClicked: studio.setSectionSound(view.editId, "suggested") }
                            UiButton { size: "s"; text: "No preset"; enabled: !!soundRow.snd.name; onClicked: studio.setSectionSound(view.editId, "none") }
                            UiButton { size: "s"; text: "Record's tuning −"; onClicked: studio.setSectionPitch(view.editId, soundRow.pitch - 1) }
                            UiButton { size: "s"; text: "Record's tuning +"; onClicked: studio.setSectionPitch(view.editId, soundRow.pitch + 1) }
                            UiButton { size: "s"; text: "Forget the record's tuning"; enabled: !!soundRow.sec && soundRow.sec.hasPitch; onClicked: studio.clearSectionPitch(view.editId) }
                        }
                    }
                }

                // save (pinned: always on screen): one line with room; else the name with Save, and Backing removes under it
                GridLayout {
                    id: saveBar
                    Layout.fillWidth: true
                    Layout.rightMargin: middle.gutter
                    readonly property bool oneLine: width >= Ui.dp(240) + removeRow.implicitWidth + saveRow.implicitWidth + 2 * columnSpacing
                    columns: oneLine ? 3 : 2
                    columnSpacing: Ui.gapM
                    rowSpacing: Ui.gapS
                    Field { id: nameBox; Layout.fillWidth: true; Layout.row: 0; Layout.column: 0; Layout.minimumWidth: Ui.dp(140)
                            hint: "Name this Section" }
                    RowLayout {
                        id: removeRow
                        Layout.row: saveBar.oneLine ? 0 : 1; Layout.column: saveBar.oneLine ? 1 : 0
                        Layout.columnSpan: saveBar.oneLine ? 1 : 2
                        spacing: Ui.gapS
                        Caption { text: "Backing removes" }
                        UiButton { text: "Guitar"; checked: view.remove === "guitar"; tone: "cyan"; onClicked: view.remove = "guitar" }
                        UiButton { text: "Guitar and vocals"; checked: view.remove === "guitar+vocals"; tone: "cyan"; onClicked: view.remove = "guitar+vocals" }
                    }
                    RowLayout {
                        id: saveRow
                        Layout.row: 0; Layout.column: saveBar.oneLine ? 2 : 1
                        Layout.alignment: Qt.AlignRight
                        spacing: Ui.gapS
                        UiButton { visible: view.editId !== ""; text: "Delete"; tone: "red"; action: true
                                   onClicked: { studio.deleteSection(view.editId); view.clearDraft() } }
                        UiButton { text: "Save"; enabled: view.hasDraft; action: true; onClicked: view.save(false) }
                        UiButton { text: "Save and practice"; primary: true; tone: "cyan"; enabled: view.hasDraft; action: true; onClicked: view.save(true) }
                    }
                }

                UiText {
                    Layout.fillWidth: true
                    text: studio.message || (view.hasDraft ? (view.end - view.first > 55 ? "Over 55 s from the first note: too long for a Short" : view.fmt(view.end - view.first) + " from the first note")
                                                           : "Click the waveform to play from there. The wheel zooms.")
                    color: view.end - view.first > 55 && view.hasDraft && !studio.message ? Ui.c.orange : Ui.c.foreground
                }
                Item { Layout.fillHeight: true; Layout.verticalStretchFactor: 1 }  // calm space once the waveform is at its cap
            }

            ColumnLayout {  // no song picked: what to do next
                visible: !view.song.id
                Layout.fillWidth: true
                Layout.alignment: Qt.AlignVCenter
                spacing: Ui.gapM
                UiIcon { Layout.alignment: Qt.AlignHCenter; name: "note"; size: Ui.display; color: Ui.c.cyan }
                UiText { Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter; role: "title"; text: studio.songs.length ? "Pick a song" : "Add your first song" }
                UiText { Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; role: "bodyLarge"; visible: !studio.songs.length
                         text: "Choose a file or drop one here. The guitar is taken out of it while the rig is closed." }
                UiButton { Layout.alignment: Qt.AlignHCenter; visible: !studio.songs.length; size: "l"; primary: true; tone: "cyan"; icon: "plus"; text: "Add a song"; onClicked: picker.open() }
            }
        }
    }

    Rectangle {  // the drop target lights up
        anchors.fill: parent
        visible: drop.containsDrag
        color: Qt.alpha(Ui.c.cyan, 0.12)
        border.width: Math.max(2, Ui.dp(3)); border.color: Ui.c.cyan
        UiText { anchors.centerIn: parent; role: "headline"; color: Ui.c.cyan; text: "Drop to add the song" }
    }
}
