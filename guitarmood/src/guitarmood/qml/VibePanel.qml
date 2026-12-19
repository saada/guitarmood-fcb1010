import QtQuick
import QtQuick.Layouts

// VIBE: describe a song, an album or a whole bank, and Claude Opus builds it the way this rig's
// presets are built (research the record, pick captures, level and score, place it on the board,
// open a PR). Install merges it, restarts the rig and lands on the new preset. (vibe.py)
//
// On the responsive primitives (D93, qml/README-UI.md): a UiModal whose footer holds the selected
// build's actions (Install & play it, A/B, Stop, Discard), so they're on screen at every size.
// Its body is two columns (ask | builds), each scrolling on its own, where there's room beside;
// on a narrow or a tall portrait window they stack and the whole body scrolls as one page.
UiModal {
    id: panel
    objectName: "vibePanel"
    readonly property var v: rig.vibeState
    readonly property var jobs: v && v.jobs ? v.jobs : []
    readonly property var sel: jobs.find(j => j.id === (v ? v.selected : "")) || null
    readonly property bool typing: prompt.activeFocus || keyField.activeFocus
    property string kind: "song"
    property string where: ""  // "bank,switch": a new song asked for from an empty switch on the board
    // The board opens the panel on a kind: "+ PEDAL" on the pedalboard, an empty switch for a song.
    function openAs(k, at) { kind = k; where = at || ""; prompt.forceActiveFocus() }
    // side by side unless the window is narrow, or a tall portrait (960x1080) where a page reads better
    readonly property bool cols: !Ui.narrow && !(Ui.portrait && !Ui.short)
    readonly property var t3k: v && v.t3k ? v.t3k : ({})

    title: "✦ VIBE"
    subtitle: "Describe it. Claude Opus researches the record, picks captures, levels and scores the tone, puts it on the board and opens a PR. Then Install."
    accent: Ui.c.magenta
    maxWidth: 1320
    maxHeight: cols ? 780 : 0  // stacked (portrait), the page takes the window's height
    scrollBody: !cols
    dismissOnScrim: true
    actions: [
        UiButton { visible: !!panel.sel && panel.sel.state === "done"; text: "Install & play it"; primary: true; tone: "good"; action: true
                   enabled: !(panel.v && panel.v.busy); onClicked: rig.vibeInstall(panel.sel.id) },
        Repeater {  // a tune's A/B: before and after, the same take of your DI, at the same level
            model: panel.sel && panel.sel.ab ? panel.sel.ab.slice().reverse() : []  // the footer runs right to left: A stays left of B
            UiButton {
                required property var modelData
                readonly property bool on: !!(panel.v && panel.v.ab && panel.v.ab.job === panel.sel.id && panel.v.ab.playing === modelData)
                text: (on ? "■ " : "▶ ") + (modelData === "before" ? "A · before" : "B · after")
                checked: on; tone: modelData === "before" ? "info" : "magic"
                onClicked: on ? rig.vibeABStop() : rig.vibeAB(panel.sel.id, modelData)
            }
        },
        UiButton { visible: !!panel.sel && panel.sel.state === "running"; text: "Stop"; tone: "bad"; action: true
                   onClicked: rig.vibeCancel(panel.sel.id) },
        UiButton { visible: !!panel.sel && ["done", "failed", "cancelled"].indexOf(panel.sel.state) >= 0; text: "Discard"; action: true
                   onClicked: rig.vibeDiscard(panel.sel.id) }
    ]

    function stateTone(st) {
        return ({ running: "warn", done: "good", installed: "accent", failed: "bad", cancelled: "muted", discarded: "muted" })[st] || "muted"
    }
    function restOf(scroll, skip) {  // the height of everything in a column but `skip`, with its gaps
        let h = 0, n = 0
        for (let i = 0; i < scroll.body.children.length; i++) {
            const ch = scroll.body.children[i]
            if (!ch.visible || ch === skip || ch instanceof Repeater) continue
            h += ch.height + (ch.Layout.topMargin || 0); n++
        }
        return h + n * scroll.spacing
    }
    function mins(s) { return s >= 60 ? Math.floor(s / 60) + "m " + Math.round(s % 60) + "s" : Math.round(s) + "s" }

    Item {  // the two columns, placed by hand (beside: 42% | the rest; stacked: one under the other)
        id: grid
        Layout.fillWidth: true
        Layout.fillHeight: panel.cols
        implicitHeight: panel.cols ? 0 : askScroll.implicitHeight + Ui.gapXl + jobScroll.implicitHeight
        readonly property real askW: panel.cols ? Math.round(width * 0.42) : width

        // ---------------------------------------------------------- ask
        UiScroll {
            id: askScroll
            width: grid.askW
            height: panel.cols ? grid.height : implicitHeight
            gutter: panel.cols ? Math.max(Ui.dp(14), 12) : 0  // stacked, the page's own bar scrolls
            spacing: Ui.gapM

            Flow {  // what to make (wraps in a narrow column)
                Layout.fillWidth: true
                spacing: Ui.gapS
                Repeater {
                    model: [{ k: "song", t: "Song" }, { k: "album", t: "Album preset" }, { k: "bank", t: "Whole bank" },
                            { k: "tune", t: "Tune this sound" }, { k: "pedal", t: "Add a pedal" }]
                    UiButton { required property var modelData
                               text: modelData.t; checked: panel.kind === modelData.k; tone: "magic"
                               onClicked: { panel.kind = modelData.k; panel.where = "" } }
                }
            }
            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: Ui.short ? Ui.dp(96) : Ui.dp(140)
                radius: Ui.radiusM
                color: Ui.c.lighter_background
                border.width: Ui.line
                border.color: prompt.activeFocus ? Ui.c.magenta : Ui.c.selection
                Flickable {
                    id: promptFlick
                    anchors { fill: parent; margins: Ui.gapM }
                    contentHeight: prompt.height
                    clip: true
                    boundsBehavior: Flickable.StopAtBounds
                    TextEdit {
                        id: prompt
                        width: promptFlick.width
                        height: Math.max(implicitHeight, promptFlick.height)  // the whole box takes the click
                        wrapMode: TextEdit.Wrap
                        color: Ui.c.bright_foreground
                        selectionColor: Ui.c.selection
                        font { family: Ui.font; pixelSize: Ui.bodyLarge }
                        Keys.onReturnPressed: event => { if (event.modifiers & Qt.ControlModifier) go.clicked(); else event.accepted = false }
                        Keys.onEscapePressed: panel.close()
                        Text {
                            visible: !prompt.text
                            width: parent.width; wrapMode: Text.WordWrap
                            text: panel.kind === "tune" ? "e.g. the lead is too fizzy and a bit thin on the low strings"
                                  : panel.kind === "pedal" ? "e.g. a Klon-style boost on SW8 for the solos, or a Tube Screamer in front for the rhythm"
                                  : panel.kind === "bank" ? "e.g. a Pink Floyd bank: Animals, Wish You Were Here, The Division Bell, PULSE"
                                  : panel.kind === "album" ? "e.g. Metallica's Black Album, rhythm and the Hetfield/Hammett leads"
                                  : "e.g. Comfortably Numb, the PULSE solo"
                            color: Ui.c.dark_foreground; font: prompt.font
                        }
                    }
                }
            }
            UiButton {
                id: go
                Layout.maximumWidth: parent.width
                text: panel.v && panel.v.busy ? panel.v.busy : "✦ Vibe it"
                hint: panel.v && panel.v.busy ? "" : "Ctrl+Enter"
                primary: true; tone: "magic"
                enabled: prompt.text.trim().length > 3 && !(panel.v && panel.v.busy) && !panel.jobs.some(j => j.state === "running")
                onClicked: { rig.vibeStart(prompt.text, panel.kind, panel.where); prompt.text = ""; panel.where = "" }
            }
            UiText {  // A tune or a new pedal works on what's playing now: say which preset
                visible: panel.kind === "tune" || panel.kind === "pedal"
                Layout.fillWidth: true
                role: "caption"; wrapMode: Text.WordWrap; elide: Text.ElideNone
                text: !(panel.v && panel.v.current) ? "Pick a preset first: " + (panel.kind === "pedal" ? "a pedal goes" : "Tune works") + " on the one you're playing."
                      : panel.kind === "pedal" ? "Adds a pedal to " + panel.v.current + ": say which, or what it's for. Claude finds a TONE3000 capture, puts it in its slot, keeps the level, renders it before and after with your DI, and opens a PR."
                      : "Tunes " + panel.v.current + ": say what to change. Claude renders it before and after with your DI, keeps the level, and opens a PR."
            }
            UiButton {  // the fast way (D102): a vocab word, heard on the rig in a fraction of a second
                visible: panel.kind === "tune" && typeof tone !== "undefined"
                Layout.maximumWidth: parent.width
                text: "Faster: say it in words (TONE, seconds)"
                icon: "♪"; tone: "magic"
                onClicked: { panel.close(); tone.show() }
            }
            UiText {  // a new song for the empty switch picked on the board
                visible: (panel.kind === "song" || panel.kind === "album") && panel.where !== ""
                Layout.fillWidth: true
                role: "caption"; wrapMode: Text.WordWrap; elide: Text.ElideNone
                text: "Goes on bank " + panel.where.split(",")[0] + ", SW" + panel.where.split(",")[1] + ", the empty switch you picked."
            }
            UiText {
                Layout.fillWidth: true
                visible: !!(panel.v && panel.v.error)
                role: "body"; tone: "orange"; wrapMode: Text.WordWrap; elide: Text.ElideNone
                text: "⚠ " + (panel.v ? panel.v.error : "")
            }

            // TONE3000: new captures download only when signed in (beside: at the column's foot)
            Rectangle {
                id: t3kBox
                Layout.fillWidth: true
                Layout.topMargin: panel.cols ? Math.max(Ui.gapS, askScroll.height - panel.restOf(askScroll, t3kBox) - height - 4) : Ui.gapS
                implicitHeight: t3kCol.implicitHeight + 2 * Ui.gapM
                radius: Ui.radiusM
                color: "transparent"
                border.width: Ui.line
                border.color: panel.t3k.phase === "connected" ? Ui.c.green : Ui.c.selection
                ColumnLayout {
                    id: t3kCol
                    anchors { left: parent.left; right: parent.right; top: parent.top; margins: Ui.gapM }
                    spacing: Ui.gapS
                    UiText {
                        Layout.fillWidth: true
                        role: "body"; wrapMode: Text.WordWrap; elide: Text.ElideNone
                        tone: panel.t3k.phase === "connected" ? "good" : ""
                        font.bold: panel.t3k.phase === "connected"
                        text: panel.t3k.phase === "connected" ? "● TONE3000 connected: new captures download"
                              : "TONE3000 not connected: vibes use the 300+ captures already downloaded. To unlock the whole catalog, paste a publishable key (tone3000.com/settings → API Keys) and Connect."
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        visible: panel.t3k.phase !== "connected" && panel.t3k.phase !== "code"
                        spacing: Ui.gapS
                        Rectangle {
                            Layout.fillWidth: true
                            implicitHeight: Ui.touch
                            radius: Ui.radiusS; color: Ui.c.lighter_background
                            border.width: Ui.line; border.color: keyField.activeFocus ? Ui.c.accent : Ui.c.selection
                            TextInput {
                                id: keyField
                                anchors { fill: parent; leftMargin: Ui.gapS; rightMargin: Ui.gapS }
                                verticalAlignment: TextInput.AlignVCenter
                                color: Ui.c.bright_foreground; clip: true
                                selectionColor: Ui.c.selection
                                font { family: Ui.font; pixelSize: Ui.body }
                                Text { anchors.verticalCenter: parent.verticalCenter; visible: !keyField.text; text: "t3k_pub_…"
                                       color: Ui.c.dark_foreground; font: keyField.font }
                            }
                        }
                        UiButton { text: "Connect"; enabled: keyField.text.trim().length > 8; onClicked: rig.t3kConnect(keyField.text) }
                    }
                    UiText {
                        Layout.fillWidth: true
                        visible: panel.t3k.phase === "code"
                        role: "body"; wrapMode: Text.WordWrap; elide: Text.ElideNone
                        text: "Enter this code at " + (panel.t3k.uri || "tone3000.com/activate") + " (opened in your browser):"
                    }
                    UiText {
                        Layout.fillWidth: true
                        visible: panel.t3k.phase === "code"
                        role: "headline"; font.letterSpacing: 4 * Ui.scale
                        text: panel.t3k.code || ""
                    }
                    UiText {
                        Layout.fillWidth: true
                        visible: panel.t3k.phase === "error"
                        role: "body"; tone: "orange"; wrapMode: Text.WordWrap; elide: Text.ElideNone
                        text: "⚠ " + (panel.t3k.detail || "")
                    }
                }
            }
        }

        Rectangle { visible: panel.cols; x: grid.askW + Ui.gapL; width: Ui.line; height: grid.height; color: Ui.c.selection }

        // ---------------------------------------------------------- builds
        UiScroll {
            id: jobScroll
            x: panel.cols ? grid.askW + 2 * Ui.gapL + Ui.line : 0
            y: panel.cols ? 0 : askScroll.height + Ui.gapXl
            width: grid.width - x
            height: panel.cols ? grid.height : implicitHeight
            gutter: panel.cols ? Math.max(Ui.dp(14), 12) : 0
            spacing: Ui.gapS

            UiText { role: "label"; text: "BUILDS"; Layout.fillWidth: true }
            Flow {
                Layout.fillWidth: true
                spacing: Ui.gapXs
                Repeater {
                    model: panel.jobs.slice(0, 6)
                    UiChip {
                        required property var modelData
                        width: Math.min(implicitWidth, parent.width)
                        clickable: true
                        checked: !!panel.sel && panel.sel.id === modelData.id
                        tone: panel.stateTone(modelData.state)
                        bold: checked
                        text: "● " + (modelData.prompt.length > 34 ? modelData.prompt.slice(0, 33) + "…" : modelData.prompt)
                        onClicked: rig.vibeSelect(modelData.id)
                    }
                }
            }
            UiText {
                visible: !panel.sel
                Layout.fillWidth: true
                role: "body"; color: Ui.c.dark_foreground; wrapMode: Text.WordWrap; elide: Text.ElideNone
                text: "Nothing yet. A song takes Opus about 10–25 minutes: research, capture screening and rigsim renders run at low priority beside the rig."
            }
            UiText {  // the selected build
                visible: !!panel.sel
                Layout.fillWidth: true
                Layout.topMargin: Ui.gapXs
                role: "title"
                wrapMode: Text.WordWrap; maximumLineCount: 2
                text: panel.sel ? panel.sel.prompt : ""
            }
            UiText {
                visible: !!panel.sel
                Layout.fillWidth: true
                role: "label"
                tone: panel.sel ? panel.stateTone(panel.sel.state) : ""
                text: panel.sel ? panel.sel.state.toUpperCase() + " · " + panel.mins(panel.sel.elapsed) + (panel.sel.cost ? " · $" + panel.sel.cost.toFixed(2) : "") : ""
            }
            Rectangle {  // the live log: what Opus says and runs (beside: it takes the column's free height)
                id: logBox
                visible: !!panel.sel
                Layout.fillWidth: true
                Layout.minimumHeight: Ui.dp(140)
                Layout.preferredHeight: panel.cols ? Math.max(Ui.dp(140), jobScroll.height - panel.restOf(jobScroll, logBox) - 4)
                                                   : Math.max(Ui.dp(180), panel.height * 0.4)
                radius: Ui.radiusM
                color: Ui.c.darker_background
                UiList {
                    id: logView
                    anchors { fill: parent; margins: Ui.gapS; rightMargin: 0 }
                    spacing: Ui.gapXs / 2
                    model: panel.v ? panel.v.log : []
                    Connections { target: logView.view; function onCountChanged() { logView.view.currentIndex = -1; logView.view.positionViewAtEnd() } }
                    // No current row and no cached rows past the view (a log has no selection): kept at its end,
                    // a ListView still holding row 0 placed it by its estimated origin (rows vary in height),
                    // off its content, which reads as cut off rather than scrolled away.
                    Component.onCompleted: { view.cacheBuffer = 0; view.currentIndex = -1 }
                    delegate: Text {
                        required property var modelData
                        width: ListView.view.width
                        wrapMode: Text.WordWrap
                        text: (modelData.kind === "tool" ? "  " : "") + modelData.text
                        color: modelData.kind === "say" ? Ui.c.foreground : modelData.kind === "done" ? Ui.c.green
                               : modelData.kind === "error" ? Ui.c.red : Ui.c.dark_foreground
                        font { family: Ui.font; pixelSize: modelData.kind === "say" ? Ui.body : Ui.caption }
                    }
                }
            }
            UiText {  // the result
                visible: !!(panel.sel && panel.sel.result && panel.sel.result.summary)
                Layout.fillWidth: true
                role: "body"; color: Ui.c.bright_foreground; wrapMode: Text.WordWrap; elide: Text.ElideNone
                text: panel.sel && panel.sel.result ? panel.sel.result.summary + (panel.sel.result.pr_url ? "\n" + panel.sel.result.pr_url : "") : ""
            }
            UiText {
                visible: !!(panel.sel && panel.sel.state === "failed" && panel.sel.error)
                Layout.fillWidth: true
                role: "caption"; tone: "orange"; wrapMode: Text.WordWrap; maximumLineCount: 4
                text: panel.sel ? "⚠ " + panel.sel.error : ""
            }
        }
    }
}
