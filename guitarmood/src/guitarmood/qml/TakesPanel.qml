import QtQuick
import QtQuick.Layouts

// TAKES: every Take of the Shorts, newest first, as a replay gallery (D119): the picture plays it, one button
// is its next step (keep it, render its Short, check and upload it, open it on YouTube), and "More" turns the
// card over to the rare ones (its sound alone, keep, render again, delete). render.py (D58) and youtube.py do
// the work; a Short always uploads private.
//
// A UiModal (D94). Under the title: which Section's Takes, as one line of chips (All, the one shown, then as
// many as fit) with the rest a click away (the picker). The cards are a GridView that counts them (model: n)
// and each reads its Take by index: takes.state is new every 2 s, and a card that isn't changing stays put.
// SHORT (ShortPreview) opens over it.
Item {
    id: panel
    readonly property var st: takes ? takes.state : ({})  // null while the app shuts down
    readonly property var list: st.takes || []
    readonly property var yt: st.youtube || null
    readonly property var busy: st.busy || ({})
    readonly property bool typing: preview.typing
    readonly property bool previewOpen: preview.shown
    readonly property var sections: rig && rig.shorts && rig.shorts.sections ? rig.shorts.sections : []
    property bool picking: false  // every Section's chip, in place of the Takes
    property string turned: ""    // the Take whose card shows its rare actions
    property alias page: modal.page  // FILM's TAKES page (Main.qml, D105), not a sheet
    signal close()
    onVisibleChanged: if (!visible) { picking = false; turned = "" }

    function when(r) {  // "2026-12-09 21:04:11" or "20261209-210411" -> "Dec 9, 21:04"
        var m = String(r).match(/(\d{4})-?(\d{2})-?(\d{2})[ T-]?(\d{2}):?(\d{2})/)
        if (!m) return r
        var months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        return months[parseInt(m[2]) - 1] + " " + parseInt(m[3]) + ", " + m[4] + ":" + m[5]
    }
    // the filter's line: All, the Section shown (always, elided if it must), then the others while they fit
    readonly property var current: {
        for (var i = 0; i < sections.length; i++) if (sections[i].id === st.section) return sections[i]
        return null
    }
    readonly property var others: sections.filter(function (x) { return !current || x.id !== current.id })
    readonly property var filters: [{ id: "", name: "All" }].concat(sections)  // the picker: all of them, in order
    function show(id) { picking = false; turned = ""; takes.show(id) }
    function turn(dir) { takes.cancelConfirm(); turned = turned === dir ? "" : dir }

    // the one card whose button is filled: the keeper's, or the newest Take's while nothing is kept
    readonly property string leading: {
        for (var i = 0; i < list.length; i++) if (list[i].keeper) return list[i].dir
        return list.length ? list[0].dir : ""
    }
    function nextStep(t, rendering) {  // a Take's one main action: its next step toward YouTube
        if (t.youtube && t.youtube.url) return { word: "Open on YouTube", go: function () { Qt.openUrlExternally(t.youtube.url) } }
        if (t.short || rendering) return { word: rendering ? "See the render" : "Check and upload", go: function () { takes.openShort(t.dir) } }
        if (t.keeper) return { word: "Render its Short", go: function () { takes.renderShort(t.dir) } }
        return { word: "Keep", go: function () { takes.keep(t.dir) } }
    }

    component Filter: UiChip {  // a Section to show the Takes of
        required property var modelData
        text: modelData.id ? modelData.name : "All"
        tone: checked ? "magic" : "neutral"
        clickable: true
        checked: (panel.st.section || "") === modelData.id
        onClicked: panel.show(modelData.id)
    }
    // A card's own buttons (keep, delete) act on that Take, not on the sheet: like any row's content they
    // are reached by scrolling to it (every card fits the list), so the audit's "an action must show without
    // scrolling" doesn't apply to them. The sheet's own action (Close) stays on screen.
    component CardButton: UiButton {
        Layout.maximumWidth: implicitWidth
        audit: ["action-hidden"]
    }

    UiModal {
        id: modal
        anchors.fill: parent
        title: Ui.short || !page ? "Takes" : ""  // else the lit tab above says it
        closable: Ui.short || !page   // the tabs are the way back too, and Esc
        accent: Ui.c.magenta
        maxWidth: 1300
        scrollBody: false
        dismissOnScrim: true
        onClose: panel.close()
        onCardClicked: takes.cancelConfirm()
        footerText: panel.st.message || ""
        footerTone: panel.st.confirm ? "bad" : ""
        footerRole: "body"
        actions: UiButton { visible: !!panel.yt && !panel.yt.signed_in && !!panel.yt.client_secret
                            text: panel.busy.youtube ? "Signing in…" : "Sign in to YouTube"
                            enabled: !panel.busy.youtube; onClicked: takes.signIn() }

        tools: RowLayout {  // which Section's Takes: one line, the rest in the picker
            visible: panel.sections.length > 0
            width: parent ? parent.width : 0
            spacing: Ui.gapS
            Filter { modelData: ({ id: "", name: "All" }) }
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
                checked: panel.picking
                text: panel.picking ? "Show fewer" : fit.hidden + " more"
                visible: panel.picking || fit.hidden > 0
                onClicked: panel.picking = !panel.picking
            }
        }

        ColumnLayout {  // no Takes: what to do next
            visible: panel.list.length === 0 && !panel.picking
            Layout.fillWidth: true
            Layout.topMargin: Ui.short ? 0 : Ui.gapXl
            spacing: Ui.gapM
            UiIcon { Layout.alignment: Qt.AlignHCenter; name: "camera"; size: Ui.display; color: Ui.c.magenta }
            UiText { Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter; role: "title"; text: "No Takes yet" }
            UiText { Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; role: "bodyLarge"
                     text: "Film this Section and its 3 Takes land here, the best one kept." }
            UiButton { Layout.alignment: Qt.AlignHCenter; size: "l"; primary: true; tone: "bad"; text: "Film it"
                       onClicked: filming.filmSection(panel.st.section || "") }
        }

        UiScroll {  // the picker: every Section, to show its Takes
            visible: panel.picking
            Layout.fillWidth: true
            Layout.fillHeight: true
            Flow {
                Layout.fillWidth: true
                spacing: Ui.gapS
                Repeater {
                    model: panel.picking ? panel.filters : []
                    Filter { width: Math.min(implicitWidth, parent ? parent.width : implicitWidth) }  // a long name elides
                }
            }
        }

        Item {
            visible: !panel.picking && panel.list.length > 0
            Layout.fillWidth: true
            Layout.fillHeight: true
            GridView {
                id: gallery
                objectName: "takesGallery"
                anchors { fill: parent; rightMargin: Math.max(Ui.dp(14), 12) }
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                readonly property int columns: Math.max(1, Math.min(4, Math.floor(width / Ui.dp(380))))
                readonly property real thumbH: Math.max(Ui.dp(136), Math.min(Ui.dp(300), height - 2 * Ui.gapS - Ui.gapM))
                cacheBuffer: 6000  // every card stays: one coming back by scrolling doesn't enter again
                cellWidth: Math.floor(width / columns)
                cellHeight: thumbH + 2 * Ui.gapS + Ui.gapM
                model: panel.list.length
                delegate: Item {
                    id: slot
                    required property int index
                    width: GridView.view.cellWidth; height: GridView.view.cellHeight
                    FxPanel {
                        id: card
                        objectName: "takeCard"
                        readonly property var t: panel.list[slot.index] || ({ dir: "", name: "", take: 0, recorded: "", keeper: false, angles: [], dropped: [], short: "", thumb: "", job: null, warnings: [], qc: null, youtube: null })
                        readonly property string doing: panel.busy[t.dir] || ""
                        readonly property bool playing: !!t.dir && panel.st.playing === t.dir
                        readonly property var job: t.job
                        readonly property bool rendering: !!job && (job.state === "waiting" || job.state === "running" || job.state === "paused")
                        readonly property bool turned: panel.turned === t.dir || panel.st.confirm === t.dir
                        readonly property var step: panel.nextStep(t, rendering)
                        readonly property var note: {  // the one thing to know about it: {text, tone, icon}
                            if (doing) return { text: doing, tone: "", icon: "clock" }
                            if (rendering) return { text: job.state === "paused" ? "The render waits while the rig plays" : job.state === "waiting" ? "Renders when you're done for today"
                                                                     : "Rendering " + Math.round(job.progress * 100) + " %", tone: "", icon: "clock" }
                            if (job && job.state === "failed") return { text: "Render failed: " + job.note, tone: "bad", icon: "warn" }
                            if (t.qc && (t.qc.state === "fail" || t.qc.state === "warn")) return { text: t.qc.line, tone: t.qc.state === "fail" ? "bad" : "warn", icon: "warn" }
                            if (t.dropped.length) return { text: "Lost the " + t.dropped.join(" and ") + " camera", tone: "warn", icon: "camera" }
                            if (!t.angles.length) return { text: "Sound only: no camera", tone: "", icon: "mic" }
                            if (t.youtube) return { text: "On YouTube (" + t.youtube.privacy + ")", tone: "good", icon: "check" }
                            return null
                        }
                        anchors { fill: parent; rightMargin: slot.index % gallery.columns === gallery.columns - 1 ? 0 : Ui.gapM; bottomMargin: Ui.gapM }
                        border.width: selected ? 2 * Ui.line : 0
                        hue: Ui.c.yellow
                        selected: t.keeper
                        onSelectedChanged: if (selected && panel.visible && Fx.on) {
                            pop.restart()
                            const p = star.mapToItem(sparks, star.width / 2, star.height / 2)
                            sparks.burst(p.x, p.y, Ui.c.yellow, 18)
                        }
                        FxEnter { order: slot.index }

                        Rectangle {  // the picture: press it to watch the Short (or hear the Take)
                            id: thumb
                            anchors { left: parent.left; top: parent.top; bottom: parent.bottom; margins: Ui.gapS }
                            width: Math.round(height * 9 / 16)
                            radius: Ui.radiusS
                            color: card.t.thumb ? "black" : Ui.c.selection
                            Image { anchors.fill: parent; source: card.t.thumb; fillMode: Image.PreserveAspectCrop; cache: false; retainWhileLoading: true
                                    asynchronous: true; sourceSize.height: 600; visible: !!card.t.thumb && status !== Image.Error }
                            Rectangle {
                                anchors.centerIn: parent
                                // (whole or not at all: the software renderer draws an icon past the list's clip)
                                readonly property real mid: slot.y + card.height / 2 - gallery.contentY
                                visible: mid > height / 2 && mid < gallery.height - height / 2
                                width: Math.max(Ui.touchLarge, Ui.dp(52)); height: width; radius: width / 2
                                color: card.playing ? Ui.c.cyan : Qt.rgba(0, 0, 0, 0.6)
                                scale: playArea.pressed ? 0.92 : playArea.containsMouse ? 1.08 : 1
                                Behavior on scale { enabled: Fx.on; NumberAnimation { duration: Fx.tap; easing.type: Fx.out } }
                                UiIcon { anchors.centerIn: parent; size: parent.width * 0.5; name: card.playing ? "stop" : "play"
                                         color: card.playing ? Ui.c.darker_background : "white" }
                            }
                            MouseArea {
                                id: playArea
                                anchors.fill: parent
                                enabled: !card.doing || card.playing
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                Accessible.role: Accessible.Button
                                Accessible.name: (card.playing ? "Stop Take " : card.t.short ? "Watch Take " : "Hear Take ") + card.t.take
                                onClicked: card.playing ? takes.stop() : card.t.short ? takes.watch(card.t.dir) : takes.hear(card.t.dir)
                            }
                        }
                        ColumnLayout {
                            anchors { left: thumb.right; right: parent.right; top: parent.top; bottom: parent.bottom; margins: Ui.gapS; leftMargin: Ui.gapM; rightMargin: Ui.gapM }
                            spacing: Ui.gapXs
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: Ui.gapS
                                UiText { Layout.fillWidth: true; role: "title"; text: "Take " + card.t.take; color: card.t.keeper ? Ui.c.yellow : Ui.c.bright_foreground }
                                UiIcon { id: star; visible: card.t.keeper; name: "star"; size: Ui.title; color: Ui.c.yellow
                                         Accessible.name: "The keeper"
                                         NumberAnimation { id: pop; target: star; property: "scale"; from: 0; to: 1; duration: Fx.swap; easing.type: Fx.pop } }
                            }
                            UiText { Layout.fillWidth: true; visible: !panel.current && !card.turned; text: card.t.name }
                            UiText { Layout.fillWidth: true; visible: !card.turned; text: panel.when(card.t.recorded) }
                            RowLayout {
                                Layout.fillWidth: true
                                visible: !!card.note && !card.turned
                                spacing: Ui.gapS
                                UiIcon { Layout.alignment: Qt.AlignTop; name: card.note ? card.note.icon : ""; size: Ui.bodyLarge
                                         color: card.note && card.note.tone ? Ui.tone(card.note.tone) : Ui.c.foreground }
                                UiText { Layout.fillWidth: true; wrapMode: Text.WordWrap; maximumLineCount: gallery.thumbH < Ui.dp(180) ? 1 : 3
                                         text: card.note ? card.note.text : ""; tone: card.note ? card.note.tone : "" }
                            }
                            Rectangle {
                                visible: card.rendering && card.job.state === "running" && !card.turned
                                Layout.fillWidth: true; implicitHeight: Math.max(4, Ui.dp(5)); radius: height / 2; color: Ui.c.selection
                                Rectangle { width: parent.width * (card.job ? card.job.progress : 0); height: parent.height; radius: parent.radius; color: Ui.c.magenta }
                            }
                            Flow {  // turned over: the rare actions
                                objectName: "takeMore"
                                visible: card.turned
                                Layout.fillWidth: true
                                spacing: Ui.gapS
                                CardButton { visible: !!card.t.short; text: "Hear its sound"; enabled: !card.doing; onClicked: takes.hear(card.t.dir) }
                                CardButton { visible: !card.t.keeper && card.step.word !== "Keep"; text: "Keep"; onClicked: takes.keep(card.t.dir) }
                                CardButton { visible: !card.rendering && card.step.word !== "Render its Short"; text: card.t.short ? "Render again" : "Render its Short"
                                             onClicked: takes.renderShort(card.t.dir) }
                                CardButton { text: panel.st.confirm === card.t.dir ? "Delete for good" : "Delete"; tone: "bad"
                                             primary: panel.st.confirm === card.t.dir; onClicked: takes.remove(card.t.dir) }
                            }
                            Item { Layout.fillHeight: true }
                            GridLayout {  // its next step, then the rest: under each other on a slim card
                                Layout.fillWidth: true
                                columns: parent.width < Ui.dp(260) && gallery.thumbH >= Ui.dp(200) ? 1 : 3
                                columnSpacing: Ui.gapS; rowSpacing: Ui.gapS
                                CardButton { objectName: "takeStep"; visible: !card.turned; Layout.fillWidth: true; text: card.step.word; tone: "magic"
                                             primary: card.t.dir === panel.leading && !panel.st.confirm; enabled: !card.doing; onClicked: card.step.go() }
                                CardButton { objectName: "takeTurn"; text: card.turned ? "Back" : "More"; onClicked: panel.turn(card.t.dir) }
                                Item { visible: parent.columns > 1; Layout.fillWidth: true; Layout.preferredWidth: 0 }
                            }
                        }
                    }
                }
            }
            ScrollMark {
                flick: gallery
                u: Ui.scale
                color: Ui.c.foreground
                anchors { right: parent.right; top: parent.top; bottom: parent.bottom }
            }
        }
        FxBurst { id: sparks; parent: modal; anchors.fill: parent; z: 5 }
    }

    // SHORT: one Take's Short, its QC and upload (takes.openShort; D77)
    ShortPreview {
        id: preview
        anchors.fill: parent
    }
}
