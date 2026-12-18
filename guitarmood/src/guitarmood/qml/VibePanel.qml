import QtQuick
import QtQuick.Layouts

// VIBE: describe a song, an album or a whole bank, and Claude Opus builds it the way this rig's
// presets are built (research the record, pick captures, level and score, place it on the board,
// open a PR). Install merges it, restarts the rig and lands on the new preset. (vibe.py)
Rectangle {
    id: panel
    required property var c
    required property real u
    required property string fontFamily
    readonly property var v: rig.vibeState
    readonly property var jobs: v && v.jobs ? v.jobs : []
    readonly property var sel: jobs.find(j => j.id === (v ? v.selected : "")) || null
    readonly property bool typing: prompt.activeFocus || keyField.activeFocus
    property string kind: "song"
    property string where: ""  // "bank,switch": a new song asked for from an empty switch on the board
    // The board opens the panel on a kind: "+ PEDAL" on the pedalboard, an empty switch for a song.
    function openAs(k, at) { kind = k; where = at || ""; prompt.forceActiveFocus() }
    signal close()

    color: Qt.alpha(c.darker_background, 0.92)
    MouseArea { anchors.fill: parent; onClicked: panel.close() }

    function stateHue(st) {
        return ({ running: c.yellow, done: c.green, installed: c.accent, failed: c.red, cancelled: c.muted, discarded: c.muted })[st] || c.muted
    }
    function mins(s) { return s >= 60 ? Math.floor(s / 60) + "m " + Math.round(s % 60) + "s" : Math.round(s) + "s" }

    component Btn: Rectangle {
        id: btn
        property string text
        property color hue: panel.c.accent
        property bool primary: false
        property bool active: true
        signal hit()
        implicitWidth: label.implicitWidth + 28 * panel.u
        implicitHeight: label.implicitHeight + 14 * panel.u
        radius: 8 * panel.u
        opacity: active ? 1 : 0.4
        color: primary ? Qt.rgba(hue.r, hue.g, hue.b, area.containsMouse ? 0.38 : 0.24) : area.containsMouse ? panel.c.lighter_background : "transparent"
        border.width: Math.max(1, panel.u)
        border.color: hue
        Text { id: label; anchors.centerIn: parent; text: btn.text; color: btn.primary ? panel.c.bright_foreground : panel.c.foreground
               font { family: panel.fontFamily; pixelSize: 15 * panel.u; bold: btn.primary } }
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; enabled: btn.active; cursorShape: Qt.PointingHandCursor; onClicked: btn.hit() }
    }

    Rectangle {
        anchors.centerIn: parent
        width: Math.min(parent.width - 40 * panel.u, 1320 * panel.u)
        height: Math.min(parent.height - 40 * panel.u, 780 * panel.u)
        radius: 16 * panel.u
        color: panel.c.background
        border.width: Math.max(1, 2 * panel.u)
        border.color: panel.c.magenta
        MouseArea { anchors.fill: parent }

        RowLayout {
            anchors { fill: parent; margins: 22 * panel.u }
            spacing: 22 * panel.u

            // ---------------------------------------------------------- ask
            Scroller {  // a short window scrolls each column rather than cutting it off
                id: askScroll
                Layout.preferredWidth: parent.width * 0.42
                Layout.maximumWidth: parent.width * 0.42
                Layout.fillHeight: true
                u: panel.u; barColor: panel.c.magenta; barOffset: 11 * panel.u
                contentHeight: askCol.height
            ColumnLayout {
                id: askCol
                width: parent.width
                height: Math.max(askScroll.height, implicitHeight)
                spacing: 12 * panel.u
                RowLayout {
                    Text { text: "✦ VIBE"; color: panel.c.magenta; font { family: panel.fontFamily; pixelSize: 22 * panel.u; bold: true; letterSpacing: 3 * panel.u } }
                    Item { Layout.fillWidth: true }
                    Btn { text: "Close  (Esc)"; hue: panel.c.selection; onHit: panel.close() }
                }
                Text {
                    Layout.fillWidth: true; wrapMode: Text.WordWrap
                    text: "Describe it. Claude Opus researches the record, picks captures, levels and scores the tone, puts it on the board and opens a PR. Then Install."
                    color: panel.c.dark_foreground; font { family: panel.fontFamily; pixelSize: 13 * panel.u }
                }
                Flow {  // what to make (wraps in a narrow window)
                    Layout.fillWidth: true
                    spacing: 8 * panel.u
                    Repeater {
                        model: [{ k: "song", t: "Song" }, { k: "album", t: "Album preset" }, { k: "bank", t: "Whole bank" },
                                { k: "tune", t: "Tune this sound" }, { k: "pedal", t: "Add a pedal" }]
                        Btn { text: modelData.t; primary: panel.kind === modelData.k; hue: panel.c.magenta; onHit: { panel.kind = modelData.k; panel.where = "" } }
                    }
                }
                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 150 * panel.u
                    radius: 10 * panel.u
                    color: panel.c.lighter_background
                    border.width: Math.max(1, panel.u)
                    border.color: prompt.activeFocus ? panel.c.magenta : panel.c.selection
                    Flickable {
                        anchors { fill: parent; margins: 12 * panel.u }
                        contentHeight: prompt.implicitHeight
                        clip: true
                        TextEdit {
                            id: prompt
                            width: parent.width
                            wrapMode: TextEdit.Wrap
                            color: panel.c.bright_foreground
                            font { family: panel.fontFamily; pixelSize: 17 * panel.u }
                            Keys.onReturnPressed: event => { if (event.modifiers & Qt.ControlModifier) go.hit(); else event.accepted = false }
                            Keys.onEscapePressed: panel.close()
                            Text {
                                visible: !prompt.text
                                width: parent.width; wrapMode: Text.WordWrap
                                text: panel.kind === "tune" ? "e.g. the lead is too fizzy and a bit thin on the low strings"
                                      : panel.kind === "pedal" ? "e.g. a Klon-style boost on SW8 for the solos, or a Tube Screamer in front for the rhythm"
                                      : panel.kind === "bank" ? "e.g. a Pink Floyd bank: Animals, Wish You Were Here, The Division Bell, PULSE"
                                      : panel.kind === "album" ? "e.g. Metallica's Black Album, rhythm and the Hetfield/Hammett leads"
                                      : "e.g. Comfortably Numb, the PULSE solo"
                                color: panel.c.dark_foreground; font: prompt.font
                            }
                        }
                    }
                }
                RowLayout {
                    Layout.fillWidth: true
                    Btn {
                        id: go
                        text: panel.v && panel.v.busy ? panel.v.busy : "✦ Vibe it   Ctrl+Enter"
                        primary: true; hue: panel.c.magenta
                        active: prompt.text.trim().length > 3 && !(panel.v && panel.v.busy) && !panel.jobs.some(j => j.state === "running")
                        onHit: { rig.vibeStart(prompt.text, panel.kind, panel.where); prompt.text = ""; panel.where = "" }
                    }
                    Item { Layout.fillWidth: true }
                }
                Text {
                    Layout.fillWidth: true; wrapMode: Text.WordWrap
                    visible: !!(panel.v && panel.v.error)
                    text: "⚠ " + (panel.v ? panel.v.error : "")
                    color: panel.c.orange; font { family: panel.fontFamily; pixelSize: 14 * panel.u }
                }
                Item { Layout.fillHeight: true }

                // TONE3000: new captures download only when signed in
                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: t3kCol.implicitHeight + 22 * panel.u
                    radius: 10 * panel.u
                    readonly property var t: panel.v ? panel.v.t3k : ({})
                    color: "transparent"
                    border.width: Math.max(1, panel.u)
                    border.color: t.phase === "connected" ? panel.c.green : panel.c.selection
                    ColumnLayout {
                        id: t3kCol
                        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 11 * panel.u }
                        spacing: 8 * panel.u
                        Text {
                            Layout.fillWidth: true; wrapMode: Text.WordWrap
                            text: parent.parent.t.phase === "connected" ? "● TONE3000 connected: new captures download"
                                  : "TONE3000 not connected: vibes use the 300+ captures already downloaded. To unlock the whole catalog, paste a publishable key (tone3000.com/settings → API Keys) and Connect."
                            color: parent.parent.t.phase === "connected" ? panel.c.green : panel.c.foreground
                            font { family: panel.fontFamily; pixelSize: 13 * panel.u; bold: parent.parent.t.phase === "connected" }
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            visible: parent.parent.t.phase !== "connected" && parent.parent.t.phase !== "code"
                            Rectangle {
                                Layout.fillWidth: true; height: keyField.implicitHeight + 14 * panel.u
                                radius: 6 * panel.u; color: panel.c.lighter_background
                                border.width: Math.max(1, panel.u); border.color: keyField.activeFocus ? panel.c.accent : panel.c.selection
                                TextInput {
                                    id: keyField
                                    anchors { fill: parent; margins: 7 * panel.u }
                                    color: panel.c.bright_foreground; clip: true
                                    font { family: panel.fontFamily; pixelSize: 13 * panel.u }
                                    Text { visible: !keyField.text; text: "t3k_pub_…"; color: panel.c.dark_foreground; font: keyField.font }
                                }
                            }
                            Btn { text: "Connect"; active: keyField.text.trim().length > 8; onHit: rig.t3kConnect(keyField.text) }
                        }
                        Column {
                            visible: parent.parent.t.phase === "code"
                            spacing: 4 * panel.u
                            Text { text: "Enter this code at " + (parent.parent.parent.t.uri || "tone3000.com/activate") + " (opened in your browser):"
                                   color: panel.c.foreground; font { family: panel.fontFamily; pixelSize: 13 * panel.u } }
                            Text { text: parent.parent.parent.t.code || ""; color: panel.c.bright_foreground
                                   font { family: panel.fontFamily; pixelSize: 34 * panel.u; bold: true; letterSpacing: 4 * panel.u } }
                        }
                        Text {
                            visible: parent.parent.t.phase === "error"
                            text: "⚠ " + (parent.parent.t.detail || "")
                            color: panel.c.orange; font { family: panel.fontFamily; pixelSize: 13 * panel.u }
                        }
                    }
                }
            }
            }

            Rectangle { Layout.fillHeight: true; width: Math.max(1, panel.u); color: panel.c.selection }

            // ---------------------------------------------------------- jobs
            Scroller {
                id: jobScroll
                Layout.fillWidth: true
                Layout.fillHeight: true
                u: panel.u; barColor: panel.c.magenta; barOffset: 11 * panel.u
                contentHeight: jobCol.height
            ColumnLayout {
                id: jobCol
                width: parent.width
                height: Math.max(jobScroll.height, implicitHeight)
                spacing: 10 * panel.u
                Text { text: "BUILDS"; color: panel.c.dark_foreground; font { family: panel.fontFamily; pixelSize: 14 * panel.u; bold: true; letterSpacing: 3 * panel.u } }
                Flow {
                    Layout.fillWidth: true
                    spacing: 6 * panel.u
                    Repeater {
                        model: panel.jobs.slice(0, 6)
                        Rectangle {
                            readonly property bool on: panel.sel && panel.sel.id === modelData.id
                            width: jl.implicitWidth + 20 * panel.u; height: jl.implicitHeight + 10 * panel.u
                            radius: height / 2
                            color: on ? panel.c.selection : "transparent"
                            border.width: Math.max(1, panel.u); border.color: panel.stateHue(modelData.state)
                            Text { id: jl; anchors.centerIn: parent
                                   text: "● " + (modelData.prompt.length > 34 ? modelData.prompt.slice(0, 33) + "…" : modelData.prompt)
                                   color: on ? panel.c.bright_foreground : panel.c.foreground; font { family: panel.fontFamily; pixelSize: 12 * panel.u } }
                            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: rig.vibeSelect(modelData.id) }
                        }
                    }
                }
                Text {
                    visible: !panel.sel
                    Layout.fillWidth: true; wrapMode: Text.WordWrap
                    text: "Nothing yet. A song takes Opus about 10–25 minutes: research, capture screening and rigsim renders run at low priority beside the rig."
                    color: panel.c.dark_foreground; font { family: panel.fontFamily; pixelSize: 14 * panel.u }
                }
                RowLayout {  // the selected build
                    visible: !!panel.sel
                    Layout.fillWidth: true
                    Text {
                        Layout.fillWidth: true; elide: Text.ElideRight
                        text: panel.sel ? panel.sel.prompt : ""
                        color: panel.c.bright_foreground; font { family: panel.fontFamily; pixelSize: 18 * panel.u; bold: true }
                    }
                    Text {
                        text: panel.sel ? panel.sel.state.toUpperCase() + " · " + panel.mins(panel.sel.elapsed) + (panel.sel.cost ? " · $" + panel.sel.cost.toFixed(2) : "") : ""
                        color: panel.sel ? panel.stateHue(panel.sel.state) : panel.c.muted
                        font { family: panel.fontFamily; pixelSize: 13 * panel.u; bold: true }
                    }
                }
                Rectangle {  // the live log: what Opus says and runs
                    visible: !!panel.sel
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.minimumHeight: 140 * panel.u
                    radius: 10 * panel.u
                    color: panel.c.darker_background
                    ListView {
                        id: logView
                        anchors { fill: parent; margins: 10 * panel.u }
                        clip: true
                        model: panel.v ? panel.v.log : []
                        spacing: 3 * panel.u
                        onCountChanged: positionViewAtEnd()
                        delegate: Text {
                            required property var modelData
                            width: logView.width
                            wrapMode: Text.WordWrap
                            text: (modelData.kind === "tool" ? "  " : "") + modelData.text
                            color: modelData.kind === "say" ? panel.c.foreground : modelData.kind === "done" ? panel.c.green
                                   : modelData.kind === "error" ? panel.c.red : panel.c.dark_foreground
                            font { family: panel.fontFamily; pixelSize: (modelData.kind === "say" ? 13 : 11.5) * panel.u }
                        }
                    }
                    ScrollMark { flick: logView; u: panel.u; color: panel.c.magenta
                                 anchors { top: logView.top; bottom: logView.bottom; right: parent.right } }
                }
                Text {  // A tune or a new pedal works on what's playing now: say which preset
                    visible: panel.kind === "tune" || panel.kind === "pedal"
                    Layout.fillWidth: true; wrapMode: Text.WordWrap
                    text: !(panel.v && panel.v.current) ? "Pick a preset first: " + (panel.kind === "pedal" ? "a pedal goes" : "Tune works") + " on the one you're playing."
                          : panel.kind === "pedal" ? "Adds a pedal to " + panel.v.current + ": say which, or what it's for. Claude finds a TONE3000 capture, puts it in its slot, keeps the level, renders it before and after with your DI, and opens a PR."
                          : "Tunes " + panel.v.current + ": say what to change. Claude renders it before and after with your DI, keeps the level, and opens a PR."
                    color: panel.c.dark_foreground; font { family: panel.fontFamily; pixelSize: 13 * panel.u }
                }
                Text {  // a new song for the empty switch picked on the board
                    visible: (panel.kind === "song" || panel.kind === "album") && panel.where !== ""
                    Layout.fillWidth: true; wrapMode: Text.WordWrap
                    text: "Goes on bank " + panel.where.split(",")[0] + ", SW" + panel.where.split(",")[1] + ", the empty switch you picked."
                    color: panel.c.dark_foreground; font { family: panel.fontFamily; pixelSize: 13 * panel.u }
                }
                Text {  // the result
                    visible: !!(panel.sel && panel.sel.result && panel.sel.result.summary)
                    Layout.fillWidth: true; wrapMode: Text.WordWrap
                    text: panel.sel && panel.sel.result ? panel.sel.result.summary + (panel.sel.result.pr_url ? "\n" + panel.sel.result.pr_url : "") : ""
                    color: panel.c.bright_foreground; font { family: panel.fontFamily; pixelSize: 14 * panel.u }
                }
                Text {
                    visible: !!(panel.sel && panel.sel.state === "failed" && panel.sel.error)
                    Layout.fillWidth: true; wrapMode: Text.WordWrap; maximumLineCount: 4; elide: Text.ElideRight
                    text: panel.sel ? "⚠ " + panel.sel.error : ""
                    color: panel.c.orange; font { family: panel.fontFamily; pixelSize: 12 * panel.u }
                }
                Flow {
                    visible: !!panel.sel
                    Layout.fillWidth: true
                    spacing: 10 * panel.u
                    Btn { visible: !!panel.sel && panel.sel.state === "done"; text: "Install & play it"; primary: true; hue: panel.c.green
                          active: !(panel.v && panel.v.busy); onHit: rig.vibeInstall(panel.sel.id) }
                    Repeater {  // a tune's A/B: before and after, the same take of your DI, at the same level
                        model: panel.sel && panel.sel.ab ? panel.sel.ab : []
                        Btn {
                            required property var modelData
                            readonly property bool on: !!(panel.v && panel.v.ab && panel.v.ab.job === panel.sel.id && panel.v.ab.playing === modelData)
                            text: (on ? "■ " : "▶ ") + (modelData === "before" ? "A · before" : "B · after")
                            primary: on; hue: modelData === "before" ? panel.c.cyan : panel.c.magenta
                            onHit: on ? rig.vibeABStop() : rig.vibeAB(panel.sel.id, modelData)
                        }
                    }
                    Btn { visible: !!panel.sel && panel.sel.state === "running"; text: "Stop"; hue: panel.c.red; onHit: rig.vibeCancel(panel.sel.id) }
                    Btn { visible: !!panel.sel && ["done", "failed", "cancelled"].indexOf(panel.sel.state) >= 0; text: "Discard"; hue: panel.c.selection
                          onHit: rig.vibeDiscard(panel.sel.id) }
                }
            }
            }
        }
    }
}
