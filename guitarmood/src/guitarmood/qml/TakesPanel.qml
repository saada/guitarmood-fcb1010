import QtQuick
import QtQuick.Layouts

// TAKES: every Take of the Shorts (newest first). Hear its mastered sound, keep the one the Short
// is made from, render it (while the rig is closed), watch the Short, publish it to YouTube (private:
// the owner makes it public in the app). render.py (D58) and youtube.py do the work.
//
// A UiModal (D94). Under the title: who's signed in to YouTube, and which Section's Takes, as one
// line of chips (ALL, the one shown, then as many as fit) with the rest a click away (the picker).
// The Takes are a UiList whose rows fit any window's list (a short tile gets a smaller thumbnail),
// so each row's buttons are a scroll away, never out of reach. SHORT (ShortPreview) opens over it.
Item {
    id: panel
    readonly property var st: takes ? takes.state : ({})  // null while the app shuts down
    readonly property var list: st.takes || []
    readonly property var yt: st.youtube || null
    readonly property var busy: st.busy || ({})
    readonly property bool typing: preview.typing
    readonly property bool previewOpen: preview.shown
    readonly property var sections: rig.shorts && rig.shorts.sections ? rig.shorts.sections : []
    property bool picking: false  // every Section's chip, in place of the Takes
    property alias page: modal.page  // FILM's TAKES page (Main.qml, D105), not a sheet
    signal close()
    onVisibleChanged: if (!visible) picking = false

    function secs(x) { return x >= 60 ? Math.floor(x / 60) + ":" + String(Math.round(x % 60)).padStart(2, "0") : Math.round(x) + " s" }
    function when(r) {  // "2026-12-09 21:04:11" or "20261209-210411" -> "Dec 9, 21:04"
        var m = String(r).match(/(\d{4})-?(\d{2})-?(\d{2})[ T-]?(\d{2}):?(\d{2})/)
        if (!m) return r
        var months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        return months[parseInt(m[2]) - 1] + " " + parseInt(m[3]) + ", " + m[4] + ":" + m[5]
    }
    // the filter's line: ALL, the Section shown (always, elided if it must), then the others while they fit
    readonly property var current: {
        for (var i = 0; i < sections.length; i++) if (sections[i].id === st.section) return sections[i]
        return null
    }
    readonly property var others: sections.filter(function (x) { return !current || x.id !== current.id })
    readonly property var filters: [{ id: "", name: "ALL" }].concat(sections)  // the picker: all of them, in order
    function show(id) { picking = false; takes.show(id) }

    component Filter: UiChip {  // a Section to show the Takes of
        required property var modelData
        text: modelData.id ? modelData.name.toUpperCase() : "ALL"
        tone: "magic"
        clickable: true
        checked: (panel.st.section || "") === modelData.id
        onClicked: panel.show(modelData.id)
    }
    // A row's own buttons (KEEP, DELETE) act on that Take, not on the sheet: like any row's content they
    // are reached by scrolling the list to it (every row fits the list), so the audit's
    // "an action must show without scrolling" doesn't apply to them. The sheet's own action (Close) stays on screen.
    component RowButton: UiButton {
        size: "s"
        audit: ["action-hidden"]
    }

    UiModal {
        id: modal
        anchors.fill: parent
        title: "TAKES"
        subtitle: Ui.short ? "" : "Every Take, newest first: hear it, keep one, render its Short and upload it"
        accent: Ui.c.magenta
        maxWidth: 1300
        scrollBody: false
        dismissOnScrim: true
        onClose: panel.close()
        onCardClicked: takes.cancelConfirm()
        footerText: panel.st.message || "HEAR plays the Short's mastered sound; KEEP picks the Take the Short is made from. Shorts upload private: pin the comment and go public in the YouTube app."
        footerTone: panel.st.confirm ? "bad" : ""

        tools: [
            RowLayout {  // YouTube: who's signed in, or how to be
                id: ytRow
                width: Math.min(implicitWidth, parent ? parent.width : implicitWidth)
                spacing: Ui.gapS
                UiChip {
                    Layout.fillWidth: true
                    Layout.maximumWidth: implicitWidth
                    Layout.minimumWidth: Math.min(implicitWidth, Ui.dp(140))
                    text: !panel.yt ? "YouTube: checking…"
                        : panel.yt.signed_in ? "YouTube: " + panel.yt.channel
                        : panel.yt.client_secret ? "YouTube: not signed in"
                        : "YouTube: one-time setup (uv run youtube.py setup-help)"
                    tone: panel.yt && panel.yt.signed_in ? "good" : "neutral"
                    filled: !!panel.yt && !!panel.yt.signed_in
                }
                UiButton { visible: !!panel.yt && !panel.yt.signed_in && !!panel.yt.client_secret; size: "s"
                           text: panel.busy.youtube ? "SIGNING IN…" : "SIGN IN"; tone: "bad"; primary: true
                           enabled: !panel.busy.youtube; onClicked: takes.signIn() }
            },
            RowLayout {  // which Section's Takes: one line, the rest in the picker
                visible: panel.sections.length > 0
                width: parent ? (Ui.narrow ? parent.width : Math.max(Ui.dp(240), parent.width - ytRow.width - Ui.gapS)) : 0
                spacing: Ui.gapS
                Filter { modelData: ({ id: "", name: "ALL" }) }
                Filter {
                    visible: !!panel.current
                    modelData: panel.current || ({ id: "", name: "" })
                    Layout.fillWidth: true
                    Layout.maximumWidth: implicitWidth
                    Layout.minimumWidth: Math.min(implicitWidth, Ui.dp(160))
                }
                UiFitRow {
                    id: fit
                    Layout.fillWidth: true
                    Layout.preferredWidth: 0
                    Layout.preferredHeight: Ui.minTouch
                    spacing: Ui.gapXs
                    Repeater { model: panel.picking ? [] : panel.others; Filter {} }
                }
                UiButton {
                    size: "s"
                    tone: "magic"
                    checked: panel.picking
                    text: panel.picking ? "▴ LESS" : fit.hidden > 0 ? "+" + fit.hidden + " ▾" : "ALL SECTIONS ▾"
                    visible: panel.picking || fit.hidden > 0
                    onClicked: panel.picking = !panel.picking
                }
            }
        ]

        UiText {
            Layout.fillWidth: true
            visible: panel.list.length === 0 && !panel.picking
            role: "bodyLarge"
            wrapMode: Text.WordWrap
            color: Ui.c.dark_foreground
            text: "No Takes yet. In bank 9, SW4 records one: the song plays once from the cue, the rig and every camera record, then SW4 keeps it or SW5 discards it."
        }

        UiScroll {  // the picker: every Section, to show its Takes
            visible: panel.picking
            Layout.fillWidth: true
            Layout.fillHeight: true
            UiText { Layout.fillWidth: true; role: "label"; text: "SHOW THE TAKES OF" }
            Flow {
                Layout.fillWidth: true
                spacing: Ui.gapS
                Repeater {
                    model: panel.picking ? panel.filters : []
                    Filter { width: Math.min(implicitWidth, parent ? parent.width : implicitWidth) }  // a long name elides
                }
            }
        }

        UiList {
            id: lv
            visible: !panel.picking
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: Ui.gapS
            model: panel.list
            delegate: Rectangle {
                id: row
                required property var modelData
                readonly property var t: modelData
                readonly property string doing: panel.busy[t.dir] || ""
                readonly property bool playing: panel.st.playing === t.dir
                readonly property var job: t.job
                readonly property bool rendering: !!job && (job.state === "waiting" || job.state === "running" || job.state === "paused")
                readonly property real thumbH: Ui.short ? Ui.dp(100) : Ui.level >= 3 ? Ui.dp(150) : Ui.dp(128)
                readonly property bool wide: width >= Ui.dp(980)  // a wide row: the facts left, the buttons right
                width: ListView.view.width
                height: Math.max(thumbH, info.implicitHeight) + 2 * Ui.gapS
                radius: Ui.radiusM
                color: Ui.c.darker_background
                border.width: t.keeper ? 2 * Ui.line : Ui.line
                border.color: t.keeper ? Ui.c.yellow : Ui.c.selection

                Rectangle {
                    id: thumbBox
                    anchors { left: parent.left; top: parent.top; margins: Ui.gapS }
                    width: Math.round(row.thumbH * 9 / 16); height: row.thumbH
                    radius: Ui.radiusS
                    color: "black"
                    Image { anchors.fill: parent; source: row.t.thumb; fillMode: Image.PreserveAspectCrop; cache: false; visible: status === Image.Ready }
                    UiText { anchors.centerIn: parent; visible: !row.t.thumb; role: "caption"; elide: Text.ElideNone; text: "9:16"; color: Ui.c.muted }
                }

                GridLayout {
                    id: info
                    anchors { left: thumbBox.right; right: parent.right; top: parent.top; margins: Ui.gapS; leftMargin: Ui.gapM }
                    columns: row.wide ? 2 : 1
                    columnSpacing: Ui.gapL
                    rowSpacing: Ui.gapS
                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.alignment: Qt.AlignTop
                        spacing: Ui.gapXs
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: Ui.gapS
                            UiText { Layout.fillWidth: true; role: "bodyLarge"; font.bold: true
                                     text: (row.t.keeper ? "★ " : "") + "Take " + row.t.take + " · " + row.t.name
                                     color: row.t.keeper ? Ui.c.yellow : Ui.c.bright_foreground }
                            UiChip { visible: !!row.t.youtube; size: "s"; tone: "bad"; filled: true
                                     text: row.t.youtube ? "on YouTube (" + row.t.youtube.privacy + ")" : "" }
                        }
                        UiText { Layout.fillWidth: true; role: "caption"; text: panel.when(row.t.recorded) + " · " + panel.secs(row.t.seconds) }
                        Flow {  // the Angles it has, the ones that dropped
                            Layout.fillWidth: true
                            spacing: Ui.gapXs
                            Repeater {
                                model: row.t.angles
                                UiChip {
                                    required property var modelData
                                    readonly property bool lost: row.t.dropped.indexOf(modelData) >= 0
                                    size: "s"; filled: true; outlined: false
                                    tone: lost ? "bad" : "info"
                                    text: modelData + (lost ? " · dropped" : "")
                                }
                            }
                            UiText { visible: row.t.angles.length === 0; role: "caption"; elide: Text.ElideNone; text: "audio only (no camera)"; color: Ui.c.muted }
                        }
                        UiText {  // the Short's QC verdict (qc.py, D77)
                            Layout.fillWidth: true
                            visible: !!row.t.qc && !row.rendering
                            wrapMode: Text.WordWrap
                            maximumLineCount: 2
                            font.bold: true
                            text: !row.t.qc ? "" : (row.t.qc.state === "fail" ? "✕ QC: " : row.t.qc.state === "warn" ? "! QC: " : row.t.qc.state === "ok" ? "✓ QC: " : "QC: ") + row.t.qc.line
                            color: !row.t.qc ? Ui.c.muted : row.t.qc.state === "fail" ? Ui.c.red : row.t.qc.state === "warn" ? Ui.c.yellow
                                 : row.t.qc.state === "ok" ? Ui.c.green : Ui.c.dark_foreground
                        }
                        UiText {  // what's happening to it
                            Layout.fillWidth: true
                            visible: text !== ""
                            role: "caption"
                            wrapMode: Text.WordWrap
                            maximumLineCount: 2
                            text: row.doing ? row.doing
                                : row.rendering ? (row.job.state === "paused" ? "Render paused while the rig plays" : row.job.state === "waiting" ? "Render queued: it runs when you're done for today"
                                                   : "Rendering " + Math.round(row.job.progress * 100) + " %" + (row.job.note ? " · " + row.job.note : ""))
                                : row.job && row.job.state === "failed" ? "Render failed: " + row.job.note
                                : row.t.warnings.length ? row.t.warnings.join(" · ") : ""
                            color: row.job && row.job.state === "failed" ? Ui.c.red : Ui.c.dark_foreground
                        }
                        Rectangle {
                            visible: row.rendering && row.job.state === "running"
                            Layout.fillWidth: true; implicitHeight: Math.max(3, Ui.dp(4)); radius: height / 2; color: Ui.c.selection
                            Rectangle { width: parent.width * (row.job ? row.job.progress : 0); height: parent.height; radius: parent.radius; color: Ui.c.magenta }
                        }
                    }
                    Flow {
                        Layout.fillWidth: !row.wide
                        Layout.preferredWidth: row.wide ? info.width * 0.42 : -1
                        Layout.alignment: Qt.AlignTop
                        spacing: Ui.gapS
                        RowButton { text: row.playing && !row.t.short ? "■ STOP" : "▶ HEAR"; checked: row.playing; tone: "cyan"; enabled: !row.doing
                                    onClicked: row.playing ? takes.stop() : takes.hear(row.t.dir) }
                        RowButton { visible: !!row.t.short; text: row.playing ? "■ STOP" : "▶ WATCH"; tone: "cyan"; primary: true
                                    onClicked: row.playing ? takes.stop() : takes.watch(row.t.dir) }
                        RowButton { text: row.t.keeper ? "★ KEEPER" : "KEEP"; tone: "warn"; checked: row.t.keeper; enabled: !row.t.keeper
                                    onClicked: takes.keep(row.t.dir) }
                        RowButton { text: row.rendering ? "RENDERING…" : row.t.short ? "RENDER AGAIN" : "RENDER"; tone: "magic"
                                    primary: !row.t.short && !row.rendering; enabled: !row.rendering; onClicked: takes.renderShort(row.t.dir) }
                        RowButton { visible: (!!row.t.short || row.rendering) && !row.t.youtube
                                    text: row.doing.indexOf("upload") === 0 || row.doing === "uploading…" ? "UPLOADING…" : "SHORT ▸ CHECK & UPLOAD"
                                    tone: "bad"; primary: true; onClicked: takes.openShort(row.t.dir) }
                        RowButton { visible: !!row.t.youtube && !!row.t.youtube.url; text: "OPEN ON YOUTUBE"; tone: "bad"
                                    onClicked: Qt.openUrlExternally(row.t.youtube.url) }
                        RowButton { text: panel.st.confirm === row.t.dir ? "DELETE FOR GOOD" : "DELETE"; tone: "bad"
                                    primary: panel.st.confirm === row.t.dir; onClicked: takes.remove(row.t.dir) }
                    }
                }
            }
        }
    }

    // SHORT: one Take's Short, its QC and UPLOAD (takes.openShort; D77)
    ShortPreview {
        id: preview
        anchors.fill: parent
    }
}
