import QtCore
import QtQuick
import QtQuick.Dialogs
import QtQuick.Layouts

// STUDIO: add a song (picker or drop), its Backing is made while the rig is closed, and its Sections
// are marked on the waveform: name the part and Claude proposes where it is, listen, drag the
// markers, save. Saved Sections are Practice's library (SHORTS panel, bank 9 SW5). The markers snap onto
// the song's steady beats once its grid is in (D68); Shift while dragging places one freely.
Rectangle {
    id: view
    required property var c
    required property real u
    required property string fontFamily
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

    color: c.darker_background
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

    component Btn: Rectangle {
        id: btn
        property string text
        property color hue: view.c.accent
        property bool primary: false
        property bool on: false
        property bool enabledB: true
        signal hit()
        implicitWidth: label.implicitWidth + 24 * view.u
        implicitHeight: label.implicitHeight + 14 * view.u
        radius: 7 * view.u
        opacity: enabledB ? 1 : 0.4
        color: primary || on ? Qt.rgba(hue.r, hue.g, hue.b, area.containsMouse ? 0.38 : 0.24) : area.containsMouse ? view.c.lighter_background : "transparent"
        border.width: Math.max(1, view.u)
        border.color: on || primary ? hue : view.c.selection
        Text { id: label; anchors.centerIn: parent; text: btn.text; color: btn.primary || btn.on ? view.c.bright_foreground : view.c.foreground
               font { family: view.fontFamily; pixelSize: 13 * view.u; bold: true; letterSpacing: 0.8 * view.u } }
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: if (btn.enabledB) btn.hit() }
    }
    component Field: Rectangle {
        property alias input: inp
        property string hint
        implicitHeight: inp.implicitHeight + 16 * view.u
        radius: 7 * view.u
        color: view.c.background
        border.width: Math.max(1, view.u)
        border.color: inp.activeFocus ? view.c.cyan : view.c.selection
        TextInput {
            id: inp
            anchors { fill: parent; leftMargin: 10 * view.u; rightMargin: 10 * view.u; topMargin: 8 * view.u; bottomMargin: 8 * view.u }
            color: view.c.bright_foreground; clip: true; selectByMouse: true
            font { family: view.fontFamily; pixelSize: 14 * view.u }
            Text { visible: !inp.text && !inp.activeFocus; text: parent.parent.hint; color: view.c.muted; font: inp.font }
        }
    }
    component Caption: Text {
        color: view.c.muted
        font { family: view.fontFamily; pixelSize: 11 * view.u; bold: true; letterSpacing: 1.5 * view.u }
    }

    RowLayout {
        anchors { fill: parent; margins: 16 * view.u }
        spacing: 16 * view.u

        // ------------------------------------------------------------ songs
        ColumnLayout {
            Layout.preferredWidth: 250 * view.u
            Layout.minimumWidth: 230 * view.u
            Layout.maximumWidth: 250 * view.u
            Layout.fillHeight: true
            spacing: 10 * view.u
            RowLayout {
                Layout.fillWidth: true
                Text { Layout.fillWidth: true; text: "STUDIO"; color: view.c.cyan
                       font { family: view.fontFamily; pixelSize: 22 * view.u; bold: true; letterSpacing: 3 * view.u } }
                Btn { text: "✕"; onHit: view.close() }
            }
            Btn { Layout.fillWidth: true; text: "+ ADD SONG"; primary: true; hue: view.c.cyan; onHit: picker.open() }
            ListView {
                id: songList
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                spacing: 6 * view.u
                model: studio.songs
                delegate: Rectangle {
                    required property var modelData
                    readonly property bool current: modelData.id === view.song.id
                    width: songList.width
                    height: songCol.implicitHeight + 16 * view.u
                    radius: 8 * view.u
                    color: current ? Qt.alpha(view.c.cyan, 0.16) : songArea.containsMouse ? view.c.lighter_background : "transparent"
                    border.width: Math.max(1, view.u)
                    border.color: current ? view.c.cyan : view.c.selection
                    Column {
                        id: songCol
                        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: 10 * view.u }
                        spacing: 3 * view.u
                        Text { width: parent.width; text: modelData.title; elide: Text.ElideRight; color: view.c.bright_foreground
                               font { family: view.fontFamily; pixelSize: 15 * view.u; bold: true } }
                        Text { width: parent.width; text: (modelData.artist ? modelData.artist + " · " : "") + view.fmt(modelData.duration).replace(/\.\d$/, "")
                               elide: Text.ElideRight; color: view.c.dark_foreground; font { family: view.fontFamily; pixelSize: 12 * view.u } }
                        Text {
                            width: parent.width; elide: Text.ElideRight
                            text: (modelData.backing === "ready" ? "✓ " : "") + modelData.backingText
                            color: ({ ready: view.c.green, failed: view.c.red, running: view.c.yellow, paused: view.c.orange, waiting: view.c.yellow })[modelData.backing] || view.c.muted
                            font { family: view.fontFamily; pixelSize: 12 * view.u }
                        }
                        Rectangle {  // Demucs' progress
                            visible: modelData.backing === "running" || modelData.backing === "paused"
                            width: parent.width; height: 3 * view.u; radius: height / 2; color: view.c.selection
                            Rectangle { width: parent.width * modelData.progress; height: parent.height; radius: height / 2
                                        color: modelData.backing === "paused" ? view.c.orange : view.c.yellow }
                        }
                    }
                    MouseArea { id: songArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: studio.selectSong(modelData.id) }
                }
                footer: Text {
                    width: songList.width; topPadding: 10 * view.u; wrapMode: Text.Wrap
                    text: studio.songs.length ? "Drop a song file anywhere here to add it." : "No songs yet: add one, or drop a song file here."
                    color: view.c.muted; font { family: view.fontFamily; pixelSize: 12 * view.u }
                }
            }
        }

        Rectangle { Layout.fillHeight: true; width: Math.max(1, view.u); color: view.c.selection }

        // ------------------------------------------------------------ the song
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 10 * view.u
            visible: !!view.song.id

            RowLayout {
                Layout.fillWidth: true
                spacing: 10 * view.u
                Column {
                    Layout.fillWidth: true
                    Text { width: parent.width; elide: Text.ElideRight; text: view.song.title || ""; color: view.c.bright_foreground
                           font { family: view.fontFamily; pixelSize: 20 * view.u; bold: true } }
                    Text { width: parent.width; elide: Text.ElideRight
                           text: (view.song.artist ? view.song.artist + " · " : "") + view.fmt(view.duration) + " · " + (view.song.backingText || "")
                                 + (view.song.error ? " (" + view.song.error + ")" : "")
                           color: view.song.backing === "failed" ? view.c.red : view.c.dark_foreground
                           font { family: view.fontFamily; pixelSize: 13 * view.u } }
                }
                Btn { visible: view.song.backing === "none" || view.song.backing === "failed"; text: "MAKE BACKING"; hue: view.c.yellow; primary: true
                      onHit: studio.queueBacking(view.song.id) }
                Btn { visible: ["waiting", "running", "paused"].indexOf(view.song.backing) >= 0; text: "CANCEL BACKING"
                      onHit: studio.cancelBacking(view.song.id) }
            }

            // the saved Sections of this song
            Flow {
                Layout.fillWidth: true
                spacing: 6 * view.u
                Caption { text: "SECTIONS"; height: secNew.height; verticalAlignment: Text.AlignVCenter; rightPadding: 6 * view.u }
                Repeater {
                    model: view.song.sections || []
                    Btn { required property var modelData; text: modelData.name + "  " + view.fmt(modelData.end - modelData.first_note).replace(/\.\d$/, "")
                          on: view.editId === modelData.id; hue: view.c.cyan; onHit: view.load(modelData) }
                }
                Btn { id: secNew; text: "+ NEW"; on: view.editId === "" && view.hasDraft; onHit: { view.clearDraft(); view.wholeSong() } }
            }

            // ---------------------------------------------------------- the waveform
            Item {
                id: waveBox
                clip: true
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.minimumHeight: 120 * view.u
                function tx(t) { return (t - view.viewStart) / Math.max(0.001, view.viewEnd - view.viewStart) * width }
                function xt(x) { return view.viewStart + x / Math.max(1, width) * (view.viewEnd - view.viewStart) }

                Rectangle { anchors.fill: parent; radius: 8 * view.u; color: view.c.background; border.width: Math.max(1, view.u); border.color: view.c.selection }
                Canvas {
                    id: canvas
                    anchors.fill: parent
                    anchors.margins: 2 * view.u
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
                        var beat = view.grid.beat || 0, tick = 6 * view.u
                        if (!beats.length || beat * px < 4) return
                        ctx.fillStyle = view.c.foreground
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
                            var bx = Math.round((bars[j] - view.viewStart) * px), w = Math.max(1, Math.round(view.u))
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
                        envelope(ctx, peaks, view.c.accent, 1)
                        ctx.globalAlpha = 0.85
                        envelope(ctx, guitar, view.c.yellow, 1)
                    }
                }
                Text { anchors.centerIn: parent; visible: !(view.wave.peaks || []).length; text: "reading the waveform…"; color: view.c.muted
                       font { family: view.fontFamily; pixelSize: 13 * view.u } }
                Row {  // the legend
                    anchors { right: parent.right; bottom: parent.bottom; margins: 8 * view.u; bottomMargin: 14 * view.u }
                    spacing: 10 * view.u
                    visible: (view.wave.guitar || []).length > 0
                    Repeater {
                        model: [["song", view.c.accent], ["its guitar", view.c.yellow]]
                        Row {
                            required property var modelData
                            spacing: 4 * view.u
                            Rectangle { width: 9 * view.u; height: 9 * view.u; radius: 2 * view.u; color: modelData[1]; anchors.verticalCenter: parent.verticalCenter }
                            Text { text: modelData[0]; color: view.c.dark_foreground; font { family: view.fontFamily; pixelSize: 11 * view.u } }
                        }
                    }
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

                Repeater {  // the other saved Sections
                    model: view.song.sections || []
                    Rectangle {
                        required property var modelData
                        visible: modelData.id !== view.editId && x + width > 0 && x < waveBox.width
                        x: waveBox.tx(modelData.first_note); width: waveBox.tx(modelData.end) - x
                        y: 0; height: waveBox.height
                        color: Qt.alpha(view.c.magenta, 0.10)
                        border.width: Math.max(1, view.u); border.color: Qt.alpha(view.c.magenta, 0.45)
                        Rectangle {
                            x: Math.max(0, -parent.x) + 4 * view.u; y: 4 * view.u
                            width: Math.min(secLabel.implicitWidth + 12 * view.u, Math.max(0, parent.width - 8 * view.u)); height: secLabel.implicitHeight + 6 * view.u
                            radius: 4 * view.u; color: view.c.darker_background; clip: true
                            Text { id: secLabel; anchors.centerIn: parent; text: modelData.name; color: view.c.magenta
                                   font { family: view.fontFamily; pixelSize: 11 * view.u; bold: true } }
                            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: view.load(modelData) }
                        }
                    }
                }

                Rectangle {  // the run-in: cue -> first note
                    visible: view.hasDraft && view.cue >= 0
                    x: waveBox.tx(view.cue); width: Math.max(0, waveBox.tx(view.first) - x); height: waveBox.height
                    color: Qt.alpha(view.c.cyan, 0.07)
                }
                Rectangle {  // the Section: first note -> end
                    visible: view.hasDraft
                    x: waveBox.tx(view.first); width: Math.max(0, waveBox.tx(view.end) - x); height: waveBox.height
                    color: Qt.alpha(view.c.cyan, 0.16)
                }

                component Marker: Item {
                    id: mk
                    property string which
                    property real t
                    property color hue
                    property string label
                    visible: t >= 0 && x > -width && x < waveBox.width + width
                    x: waveBox.tx(t) - width / 2
                    width: 14 * view.u
                    height: waveBox.height
                    Rectangle { anchors.horizontalCenter: parent.horizontalCenter; width: Math.max(2, 2 * view.u); height: parent.height; color: mk.hue }
                    Rectangle {
                        id: tag
                        anchors.horizontalCenter: parent.horizontalCenter
                        y: mk.which === "cue" ? parent.height - height - 4 * view.u : 4 * view.u
                        width: tagText.implicitWidth + 10 * view.u; height: tagText.implicitHeight + 6 * view.u
                        radius: 4 * view.u; color: mk.hue
                        Text { id: tagText; anchors.centerIn: parent; text: mk.label; color: view.c.darker_background
                               font { family: view.fontFamily; pixelSize: 10 * view.u; bold: true; letterSpacing: 0.5 * view.u } }
                    }
                    MouseArea {
                        anchors.fill: parent
                        anchors.margins: -4 * view.u
                        cursorShape: Qt.SizeHorCursor
                        preventStealing: true
                        onPositionChanged: function (m) { if (pressed) view.setMarker(mk.which, waveBox.xt(mapToItem(waveBox, m.x, 0).x), !!(m.modifiers & Qt.ShiftModifier)) }
                    }
                }
                Marker { which: "cue"; t: view.cue; hue: view.c.muted; label: "CUE" }
                Marker { which: "first"; t: view.first; hue: view.c.cyan; label: "FIRST NOTE" }
                Marker { which: "end"; t: view.end; hue: view.c.magenta; label: "END" }

                Rectangle {  // the playhead
                    visible: view.play.pos >= view.viewStart && view.play.pos <= view.viewEnd
                    x: waveBox.tx(view.play.pos); width: Math.max(2, 2 * view.u); height: waveBox.height
                    color: view.play.playing ? view.c.bright_foreground : view.c.dark_foreground
                }
            }

            // the time ruler and the zoom
            RowLayout {
                Layout.fillWidth: true
                spacing: 8 * view.u
                Text { text: view.fmt(view.viewStart); color: view.c.muted; font { family: view.fontFamily; pixelSize: 11 * view.u } }
                Text {  // the beat grid: what snapping does here
                    Layout.fillWidth: true; Layout.preferredWidth: 1
                    elide: Text.ElideRight
                    text: ({ loading: "finding the beat… (markers snap once it's in)",
                             failed: "no beat grid: markers go where they're put",
                             ready: (view.grid.beats || []).length
                                    ? "snaps to steady beats (" + Math.round(100 * (view.grid.steady_share || 0)) + " %) · tall tick = bar 1? · Shift-drag: free"
                                    : "no steady beat found: markers go where they're put" })[view.grid.state] || ""
                    color: view.c.muted
                    font { family: view.fontFamily; pixelSize: 11 * view.u }
                }
                Btn { text: "WHOLE SONG"; onHit: view.wholeSong() }
                Btn { text: "ZOOM TO SECTION"; enabledB: view.hasDraft; onHit: view.zoomToDraft() }
                Item { Layout.fillWidth: true; Layout.preferredWidth: 1 }
                Text { text: view.fmt(view.viewEnd); color: view.c.muted; font { family: view.fontFamily; pixelSize: 11 * view.u } }
            }

            // the transport: HEAR goes on a line of its own in a narrow window
            Item {
                id: transport
                Layout.fillWidth: true
                readonly property bool oneLine: playRow.width + hearRow.width + 16 * view.u <= width
                implicitHeight: oneLine ? Math.max(playRow.height, hearRow.height) : playRow.height + 6 * view.u + hearRow.height
                Row {
                id: playRow
                spacing: 8 * view.u
                Btn { text: view.play.playing ? "❚❚  PAUSE" : "▶  PLAY"; primary: true; hue: view.c.green; onHit: studio.toggle() }
                Text { text: view.fmt(view.play.pos) + " / " + view.fmt(view.duration); color: view.c.foreground; anchors.verticalCenter: parent.verticalCenter
                       font { family: view.fontFamily; pixelSize: 14 * view.u; bold: true } }
                Btn { text: "▶ FROM CUE"; enabledB: view.hasDraft; onHit: studio.playRange(view.cue >= 0 ? view.cue : view.first, view.end) }
                Btn { text: "▶ LAST 4 s"; enabledB: view.hasDraft; onHit: studio.playRange(Math.max(view.first, view.end - 4), view.end + 1.5) }
                }
                Row {
                id: hearRow
                x: transport.width - width
                y: transport.oneLine ? 0 : playRow.height + 6 * view.u
                spacing: 8 * view.u
                Caption { text: "HEAR"; anchors.verticalCenter: parent.verticalCenter }
                Repeater {
                    model: [["song", "SONG"], ["guitar", "NO GUITAR"], ["guitar+vocals", "NO GUITAR/VOX"]]
                    Btn { required property var modelData; text: modelData[1]; on: view.play.source === modelData[0]; hue: view.c.cyan
                          enabledB: modelData[0] === "song" || !!(view.song.backings && view.song.backings[modelData[0]])
                          onHit: studio.setSource(modelData[0]) }
                }
                }
            }

            // the markers, exact
            GridLayout {
                Layout.fillWidth: true
                columns: 3
                columnSpacing: 14 * view.u
                rowSpacing: 4 * view.u
                Repeater {
                    model: [["cue", "CUE · where each pass starts", "muted"], ["first", "FIRST NOTE · where the Short starts", "cyan"],
                            ["end", "END · where it loops back", "magenta"]]
                    RowLayout {
                        required property var modelData
                        readonly property real t: modelData[0] === "cue" ? view.cue : modelData[0] === "first" ? view.first : view.end
                        readonly property string place: view.grid.state === "ready" && t >= 0 ? studio.place(t) : ""
                        Layout.fillWidth: true
                        spacing: 4 * view.u
                        Column {
                            Layout.fillWidth: true
                            Caption { text: modelData[1]; color: view.c[modelData[2]]; width: parent.width; elide: Text.ElideRight }
                            Row {
                                spacing: 6 * view.u
                                Text { id: tVal; text: view.fmt(t); color: view.c.bright_foreground; font { family: view.fontFamily; pixelSize: 16 * view.u; bold: true } }
                                Text { anchors.baseline: tVal.baseline; text: place === "bar" ? "on the beat · bar 1?" : place === "beat" ? "on the beat" : ""
                                       color: view.c.green; font { family: view.fontFamily; pixelSize: 11 * view.u } }
                            }
                        }
                        Btn { text: "−"; enabledB: t >= 0; onHit: view.setMarker(modelData[0], t - 0.1, true) }
                        Btn { text: "+"; enabledB: t >= 0; onHit: view.setMarker(modelData[0], t + 0.1, true) }
                        Btn { text: "◉ HERE"; hue: view.c[modelData[2]]; onHit: view.setMarker(modelData[0], view.play.pos) }
                    }
                }
            }

            // Ask Claude
            RowLayout {
                Layout.fillWidth: true
                spacing: 8 * view.u
                Field { id: partBox; Layout.fillWidth: true; hint: "Name a part and Claude finds it: \"the unison, part 1\", \"the solo\"…"
                        input.onAccepted: if (input.text.trim()) studio.askClaude(input.text) }
                Btn { text: view.ask.state === "running" ? "CANCEL" : "ASK CLAUDE"; primary: view.ask.state !== "running"; hue: view.c.yellow
                      onHit: view.ask.state === "running" ? studio.cancelAsk() : (partBox.input.text.trim() ? studio.askClaude(partBox.input.text) : partBox.input.forceActiveFocus()) }
                Btn {  // put the proposal on the markers again (after editing something else)
                    visible: view.ask.state === "done"; text: "USE CLAUDE'S MARKERS"; hue: view.c.yellow
                    onHit: view.useProposal(view.ask.result)
                }
            }
            Text {
                Layout.fillWidth: true
                visible: !!view.ask.state
                wrapMode: Text.Wrap
                maximumLineCount: 3
                elide: Text.ElideRight
                text: {
                    var a = view.ask
                    if (a.state === "running") return "Claude is looking for \"" + a.part + "\" · " + Math.floor(a.elapsed / 60) + ":" + String(a.elapsed % 60).padStart(2, "0")
                                                   + (a.log && a.log.length ? " · " + a.log[a.log.length - 1] : "")
                    if (a.state === "done") return "\"" + a.part + "\" (" + (a.result.confidence || "?") + "): " + fmt(a.result.first_note) + "–" + fmt(a.result.end)
                                                   + (view.proposalNote ? " (" + view.proposalNote + ")" : "") + " · " + (a.result.why || "")
                    if (a.state === "failed") return "Claude couldn't place \"" + a.part + "\": " + a.error
                    return "Cancelled."
                }
                color: view.ask.state === "failed" ? view.c.red : view.ask.state === "done" ? view.c.foreground : view.c.dark_foreground
                font { family: view.fontFamily; pixelSize: 12 * view.u }
            }

            // save: the buttons go on a line of their own when the name box would get too narrow
            Item {
                id: saveBar
                Layout.fillWidth: true
                readonly property bool oneLine: width - saveRow.width - 8 * view.u >= 220 * view.u
                implicitHeight: oneLine ? Math.max(nameBox.height, saveRow.height) : nameBox.height + 6 * view.u + saveRow.height
                Field { id: nameBox; width: saveBar.oneLine ? saveBar.width - saveRow.width - 8 * view.u : saveBar.width
                        hint: "Section name (\"In the Name of God unison, part 1\")" }
                Row {
                id: saveRow
                x: saveBar.width - width
                y: saveBar.oneLine ? 0 : nameBox.height + 6 * view.u
                spacing: 8 * view.u
                Caption { text: "BACKING REMOVES"; anchors.verticalCenter: parent.verticalCenter }
                Btn { text: "GUITAR"; on: view.remove === "guitar"; hue: view.c.cyan; onHit: view.remove = "guitar" }
                Btn { text: "GUITAR + VOCALS"; on: view.remove === "guitar+vocals"; hue: view.c.cyan; onHit: view.remove = "guitar+vocals" }
                Btn { text: "SAVE"; enabledB: view.hasDraft; onHit: view.save(false) }
                Btn { text: "SAVE & PRACTICE"; primary: true; hue: view.c.cyan; enabledB: view.hasDraft; onHit: view.save(true) }
                Btn { visible: view.editId !== ""; text: "DELETE"; hue: view.c.red; onHit: { studio.deleteSection(view.editId); view.clearDraft() } }
                }
            }

            Text {
                Layout.fillWidth: true
                text: studio.message || (view.hasDraft ? (view.editId ? "Editing a saved Section." : "A new Section: listen, drag the markers, save.")
                                                       + " " + view.fmt(view.end - view.first) + " from the first note" + (view.end - view.first > 55 ? " (over 55 s: too long for a Short)" : "")
                                                       : "Click the waveform to play from there · Space plays/pauses · wheel zooms · drag the markers")
                elide: Text.ElideRight
                color: view.end - view.first > 55 && view.hasDraft && !studio.message ? view.c.orange : view.c.dark_foreground
                font { family: view.fontFamily; pixelSize: 12 * view.u }
            }
        }

        Text {  // no song picked
            visible: !view.song.id
            Layout.fillWidth: true
            Layout.fillHeight: true
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            wrapMode: Text.Wrap
            text: "Add a song: + ADD SONG, or drop a file here.\nIts Backing (the guitar removed) is made while the rig is closed."
            color: view.c.dark_foreground
            font { family: view.fontFamily; pixelSize: 16 * view.u }
        }
    }

    Rectangle {  // the drop target lights up
        anchors.fill: parent
        visible: drop.containsDrag
        color: Qt.alpha(view.c.cyan, 0.12)
        border.width: 3 * view.u; border.color: view.c.cyan
        Text { anchors.centerIn: parent; text: "Drop to add the song"; color: view.c.cyan; font { family: view.fontFamily; pixelSize: 24 * view.u; bold: true } }
    }
}
