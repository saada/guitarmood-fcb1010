import QtQuick
import QtQuick.Layouts

// SHORT: one Take's Short before it leaves the laptop (experiments D77). The Short (its picture plays it
// in a window, like TAKES), its shots, qc.py's verdict with a plain fix for each problem, the
// title, description and tags it goes up with (editable), and UPLOAD, always private. A Short that
// failed QC, or wasn't checked for its last render, asks "upload anyway?" first. Nothing goes public
// from here: the owner does that in the YouTube app.
//
// A UiModal (D94): UPLOAD (or UPLOAD ANYWAY and CANCEL) in the footer, always on screen, with the
// question above it. The 9:16 Short on the left is as tall as the body allows (a third of the card's
// width at most); the verdict and the checks, shots and words scroll beside it.
//
// The cut (D101): Hook first (opens on the Take's best 1-2 s, loops) or Straight, the tab on or off,
// and Three cuts for title tests; each renders again. A check whose fix is a render setting gets
// its one-tap button (Try another hook, Render hook-first, Render without the tab).
UiModal {
    id: sp
    objectName: "shortPreview"
    readonly property var st: takes ? takes.state : ({})
    readonly property var s: st.short || ({})
    readonly property bool shown: !!s.dir
    readonly property var q: s.qc || null
    readonly property var job: s.job || null
    readonly property bool rendering: !!job && (job.state === "waiting" || job.state === "running" || job.state === "paused")
    readonly property bool confirming: st.upload_confirm === s.dir && !!s.dir
    readonly property var yt: st.youtube || null
    readonly property bool typing: titleBox.input.activeFocus || tagsBox.input.activeFocus || descEdit.activeFocus
    readonly property bool needsSetup: !s.youtube && !!yt && !yt.signed_in && !yt.client_secret
    property bool showAll: false
    readonly property var opt: s.options || ({})
    readonly property var cutInfo: s.cut || ({})
    function rerender(change) { takes.renderWith(s.dir, JSON.stringify(change)) }
    visible: shown

    function clock(t) { t = Math.max(0, t); return Math.floor(t / 60) + ":" + String(Math.floor(t % 60)).padStart(2, "0") }
    function toneOf(level) { return level === "fail" ? "bad" : level === "warn" ? "warn" : "good" }
    function hueOf(level) { return Ui.tone(toneOf(level)) }
    readonly property string verdictText: {
        if (rendering) return job.state === "paused" ? "Render paused while the rig plays"
                            : job.state === "waiting" ? "Render queued: it runs when you're done for today"
                            : "Rendering " + Math.round(job.progress * 100) + " %"
        if (job && job.state === "failed" && !s.short) return "Render failed: " + (job.error || job.note || "see Takes")
        if (!s.short) return "No Short yet"
        if (s.checking) return "Checking the Short…"
        if (!q) return "Not checked yet"
        if (q.stale) return "Checked before the last render: check it again"
        if (!q.ok) return q.problems.length + " problem" + (q.problems.length === 1 ? "" : "s") + ": fix " + (q.problems.length === 1 ? "it" : "them") + ", or upload anyway"
        if (q.warnings.length) return "Ready to upload, with " + q.warnings.length + " thing" + (q.warnings.length === 1 ? "" : "s") + " to look at"
        return "Ready to upload: all " + q.passed + " checks passed"
    }
    readonly property color verdictHue: rendering || s.checking || !s.short ? Ui.c.cyan : !q || q.stale ? Ui.c.foreground
                                        : !q.ok ? Ui.c.red : q.warnings.length ? Ui.c.yellow : Ui.c.green
    readonly property var shownChecks: !q ? [] : q.checks.filter(x => showAll || x.level !== "ok")

    title: "Your Short"
    subtitle: "Take " + (s.take || "") + " of " + (s.name || "")
    accent: Ui.c.red
    maxWidth: 1300
    scrollBody: false
    dismissOnScrim: true
    onClose: takes.closeShort()
    onCardClicked: { takes.cancelUpload(); sp.card.forceActiveFocus() }
    // UPLOAD: private, and only when the owner presses it
    footerText: s.youtube ? "Uploaded, private: " + s.youtube.url + ". Make it public in the YouTube app when you're happy with it."
              : st.message ? st.message
              : s.uploading ? s.uploading
              : needsSetup ? "YouTube: one-time setup first (uv run youtube.py setup-help). Nothing leaves this laptop until you press Upload."
              : "Nothing leaves this laptop until you press Upload. It always goes up private."
    footerTone: s.youtube ? "good" : confirming ? "bad" : ""
    footerRole: "body"
    footerInline: !confirming  // "upload anyway?" gets the whole width
    actions: [
        // D104: a render waits for the rig to close: stop it here, GuitarMood stays to finish it (session_bridge.py)
        UiButton { visible: sp.rendering && sp.job.state !== "running" && !!session && session.state.phase === "idle"; action: true
                   text: "Done for today"; hint: "SW10 ×3"; tone: "green"; primary: true; onClicked: session.done("button") },
        UiButton { visible: !sp.s.youtube && !sp.confirming && !sp.rendering && (!sp.yt || sp.yt.signed_in); action: true
                   text: sp.s.uploading ? "Uploading…" : "Upload (private)"; tone: "bad"; primary: true
                   enabled: !!sp.s.short && !sp.s.uploading && !sp.rendering && !!sp.yt && sp.yt.signed_in && !sp.s.meta_error
                   onClicked: takes.upload(sp.s.dir, false) },
        UiButton { visible: !sp.s.youtube && !sp.confirming && !!sp.yt && !sp.yt.signed_in && !!sp.yt.client_secret; action: true
                   text: sp.st.busy && sp.st.busy.youtube ? "Signing in…" : "Sign in to YouTube"; tone: "bad"; primary: true
                   onClicked: takes.signIn() },
        UiButton { visible: sp.confirming; action: true; text: "Upload anyway (private)"; tone: "bad"; primary: true
                   onClicked: takes.upload(sp.s.dir, true) },
        UiButton { visible: sp.confirming; action: true; text: "Cancel"; onClicked: takes.cancelUpload() },
        UiButton { visible: !!sp.s.youtube; action: true; text: "Open on YouTube"; tone: "bad"; primary: true
                   onClicked: Qt.openUrlExternally(sp.s.youtube.url) }
    ]

    function plain(caps) {  // qc.py's button words are capitals: here a sentence
        const s = String(caps).toLowerCase()
        return s.charAt(0).toUpperCase() + s.slice(1)
    }
    component Head: UiText { role: "bodyLarge"; font.bold: true; color: Ui.c.bright_foreground; Layout.topMargin: Ui.gapM }
    component Field: Rectangle {
        id: field
        property alias input: inp
        property string key
        property string value
        Layout.fillWidth: true
        implicitHeight: Math.max(Ui.touch, inp.implicitHeight + 2 * Ui.gapS)
        radius: Ui.radiusS
        color: inp.activeFocus ? Ui.c.selection : Ui.c.darker_background
        TextInput {
            id: inp
            anchors { fill: parent; leftMargin: Ui.gapM; rightMargin: Ui.gapM }
            verticalAlignment: TextInput.AlignVCenter
            color: Ui.c.bright_foreground; clip: true; selectByMouse: true
            font { family: Ui.font; pixelSize: Ui.body }
            Binding on text { value: field.value; when: !inp.activeFocus; restoreMode: Binding.RestoreNone }
            onEditingFinished: takes.setMeta(field.key, text)
        }
    }

    RowLayout {
        id: split
        Layout.fillWidth: true
        Layout.fillHeight: true
        spacing: Ui.gapL
        readonly property real thumbH: Math.max(Ui.dp(140), Math.min(Ui.dp(620), sp.scroller.height,
                                                                      sp.card.width * 0.34 * 16 / 9))

        // ------------------------------------------------ the Short
        ColumnLayout {
            Layout.alignment: Qt.AlignTop
            Layout.preferredWidth: Math.round(split.thumbH * 9 / 16)
            Layout.maximumWidth: Math.round(split.thumbH * 9 / 16)
            spacing: Ui.gapS
            Rectangle {
                Layout.preferredWidth: Math.round(split.thumbH * 9 / 16)
                Layout.preferredHeight: split.thumbH
                radius: Ui.radiusM
                color: "black"
                clip: true
                Image { anchors.fill: parent; source: sp.s.thumb || ""; fillMode: Image.PreserveAspectCrop; cache: false; visible: status === Image.Ready }
                UiIcon { anchors.centerIn: parent; visible: !sp.s.thumb; name: "camera"; size: Ui.display; color: Ui.c.foreground }
                Rectangle {  // plays the Short in a window, its sound in the headphones
                    visible: !!sp.s.short
                    anchors.centerIn: parent
                    width: Math.max(Ui.touchLarge, Ui.dp(64)); height: width; radius: width / 2
                    readonly property bool on: sp.st.playing === sp.s.dir
                    color: on ? Ui.c.cyan : Qt.rgba(0, 0, 0, 0.6)
                    scale: playArea.pressed ? 0.92 : playArea.containsMouse ? 1.08 : 1
                    Behavior on scale { enabled: Fx.on; NumberAnimation { duration: Fx.tap; easing.type: Fx.out } }
                    UiIcon { anchors.centerIn: parent; size: parent.width * 0.5; name: parent.on ? "stop" : "play"; color: parent.on ? Ui.c.darker_background : "white" }
                    MouseArea { id: playArea; objectName: "shortPlay"; Accessible.role: Accessible.Button; Accessible.name: parent.on ? "Stop" : "Watch the Short"; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: sp.st.playing === sp.s.dir ? takes.stop() : takes.watch(sp.s.dir) }
                }
            }
        }

        // ------------------------------------------------ QC and the words
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: Ui.gapM

            Rectangle {  // the verdict
                Layout.fillWidth: true
                implicitHeight: verdictRow.implicitHeight + 2 * Ui.gapM
                radius: Ui.radiusM
                color: Qt.alpha(sp.verdictHue, 0.14)
                RowLayout {
                    id: verdictRow
                    anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: Ui.gapM; rightMargin: Ui.gapS }
                    spacing: Ui.gapS
                    UiIcon { size: Ui.headline; color: sp.verdictHue
                             name: sp.rendering || sp.s.checking || !sp.s.short ? "clock" : !sp.q || sp.q.stale || !sp.q.ok || sp.q.warnings.length ? "warn" : "check" }
                    UiText { Layout.fillWidth: true; role: "title"; wrapMode: Text.WordWrap; maximumLineCount: 3
                             text: sp.verdictText; color: Ui.c.bright_foreground }
                    UiButton { visible: !!sp.s.short && !sp.rendering; size: "s"
                               text: sp.s.checking ? "Checking…" : sp.q && !sp.q.stale ? "Check again" : "Check"
                               tone: "cyan"; enabled: !sp.s.checking; onClicked: takes.recheck(sp.s.dir) }
                    UiButton { visible: !sp.rendering && (!sp.s.short || (sp.job && sp.job.state === "failed")); size: "s"
                               text: "Render it"; tone: "magic"; primary: true; onClicked: takes.renderShort(sp.s.dir) }
                }
                Rectangle {
                    visible: sp.rendering && sp.job.state === "running"
                    anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: Ui.gapXs }
                    height: Math.max(3, Ui.dp(3)); radius: height / 2; color: Ui.c.selection
                    Rectangle { width: parent.width * (sp.job ? sp.job.progress : 0); height: parent.height; radius: parent.radius; color: Ui.c.magenta }
                }
            }

            UiScroll {
                id: checksScroll
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.minimumHeight: Ui.dp(60)
                spacing: Ui.gapS

                // the checks: problems and warnings, each with its fix; the passed ones on request
                Repeater {
                    model: sp.shownChecks.length
                    Rectangle {
                        required property int index
                        readonly property var k: sp.shownChecks[index] || ({ level: "ok", label: "", detail: "", fix: "" })
                        Layout.fillWidth: true
                        implicitHeight: checkCol.implicitHeight + 2 * Ui.gapS
                        radius: Ui.radiusS
                        color: Ui.c.darker_background
                        ColumnLayout {
                            id: checkCol
                            readonly property real indent: Ui.bodyLarge * 1.2 + Ui.gapS  // under the words, past the icon
                            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: Ui.gapM; rightMargin: Ui.gapS }
                            spacing: Ui.gapXs
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: Ui.gapS
                                UiIcon { Layout.alignment: Qt.AlignTop; size: Ui.bodyLarge * 1.2; color: sp.hueOf(k.level)
                                         name: k.level === "fail" ? "close" : k.level === "warn" ? "warn" : "check" }
                                UiText { Layout.fillWidth: true; wrapMode: Text.WordWrap; color: Ui.c.bright_foreground; font.bold: k.level !== "ok"
                                         text: k.label + (k.detail ? ": " + k.detail : "") }
                            }
                            // its fix: one press where a render setting does it, else what to do
                            UiText { visible: k.level !== "ok" && !!k.fix && !fixButton.visible; Layout.fillWidth: true; Layout.leftMargin: checkCol.indent
                                     wrapMode: Text.WordWrap; text: k.fix || "" }
                            UiButton {
                                id: fixButton
                                visible: k.level !== "ok" && (k.fix_kind === "render" || k.fix_kind === "render_with" && !!k.set || k.fix_kind === "render_without" && !!k.angle)
                                Layout.leftMargin: checkCol.indent
                                Layout.maximumWidth: checkCol.width - checkCol.indent
                                size: "s"; tone: "magic"; enabled: !sp.rendering
                                text: k.fix_kind === "render_without" ? "Render without " + k.angle
                                      : k.fix_kind === "render_with" && k.button ? sp.plain(k.button) : "Render again"
                                onClicked: k.fix_kind === "render_without" ? takes.renderWithout(sp.s.dir, k.angle, true)
                                           : k.fix_kind === "render_with" ? takes.renderWith(sp.s.dir, k.set) : takes.renderShort(sp.s.dir)
                            }
                        }
                    }
                }
                UiButton {  // the rest passed: say so, show them on request
                    visible: !!sp.q && sp.q.passed > 0
                    Layout.maximumWidth: parent.width
                    size: "s"
                    text: sp.showAll ? "Hide the checks that passed" : "Show the " + (sp.q ? sp.q.passed : 0) + " checks that passed"
                    onClicked: sp.showAll = !sp.showAll
                }
                Flow {  // Angles left out by an earlier "render without": put them back
                    visible: (sp.s.skip || []).length > 0
                    Layout.fillWidth: true
                    spacing: Ui.gapS
                    Repeater {
                        model: sp.s.skip || []
                        UiButton { required property var modelData; size: "s"; text: "Put " + modelData + " back"; tone: "magic"
                                   enabled: !sp.rendering; onClicked: takes.renderWithout(sp.s.dir, modelData, false) }
                    }
                }

                // the cut: hook first or straight, the tab, the three test cuts (D101)
                Head { text: "The cut" }
                Flow {
                    objectName: "shortCutOptions"
                    Layout.fillWidth: true
                    spacing: Ui.gapS
                    UiButton { size: "s"; text: "Hook first"; tone: "magic"; checked: sp.opt.cut === "hook"
                               enabled: !sp.rendering; onClicked: if (sp.opt.cut !== "hook") sp.rerender({cut: "hook", hook_rank: 0}) }
                    UiButton { size: "s"; text: "Straight"; tone: "magic"; checked: sp.opt.cut === "plain"
                               enabled: !sp.rendering; onClicked: if (sp.opt.cut !== "plain") sp.rerender({cut: "plain"}) }
                    UiButton { size: "s"; text: "Tab on screen"; tone: "cyan"; checked: !!sp.opt.tab
                               enabled: !sp.rendering; onClicked: sp.rerender({tab: sp.opt.tab ? "off" : "auto"}) }
                    UiButton { size: "s"; text: "Three cuts"; tone: "cyan"; checked: !!sp.opt.cuts
                               enabled: !sp.rendering; onClicked: sp.rerender({cuts: !sp.opt.cuts}) }
                }
                UiText {
                    visible: !!sp.cutInfo.kind
                    Layout.fillWidth: true; wrapMode: Text.WordWrap
                    text: (sp.cutInfo.kind === "hook" ? "This one opens on the hook (" + sp.cutInfo.hook + " of the Section), then plays it and loops."
                                                      : "This one plays the Section from its first note to its end.")
                }
                Head { visible: !!sp.s.test_cuts && sp.s.test_cuts.cuts.length > 0; text: "Test cuts" }
                Flow {
                    visible: !!sp.s.test_cuts && sp.s.test_cuts.cuts.length > 0
                    Layout.fillWidth: true
                    spacing: Ui.gapS
                    Repeater {
                        model: sp.s.test_cuts ? sp.s.test_cuts.cuts : []
                        Column {
                            required property var modelData
                            spacing: 2
                            Rectangle {
                                width: Ui.dp(64); height: Math.round(width * 16 / 9); radius: Ui.radiusS * 0.6; color: "black"; clip: true
                                Image { anchors.fill: parent; source: modelData.thumb; fillMode: Image.PreserveAspectCrop; cache: false }
                                UiIcon { anchors.centerIn: parent; name: sp.st.playing === modelData.file ? "stop" : "play"; color: "white"; size: Ui.title }
                                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                                            onClicked: sp.st.playing === modelData.file ? takes.stop() : takes.watchFile(modelData.file) }
                            }
                            UiText { width: Ui.dp(64); role: "caption"; text: modelData.name; color: Ui.c.foreground }
                        }
                    }
                }
                Repeater {
                    model: sp.s.test_cuts ? sp.s.test_cuts.titles : []
                    UiText { required property var modelData; required property int index
                             Layout.fillWidth: true; wrapMode: Text.WordWrap; text: "Title " + (index + 1) + ": " + modelData }
                }

                // the shots, as the edit cut them
                Head { visible: (sp.s.shots || []).length > 0; text: "Shots" }
                Flow {
                    visible: (sp.s.shots || []).length > 0
                    Layout.fillWidth: true
                    spacing: Ui.gapS
                    Repeater {
                        model: sp.s.shots || []
                        Column {
                            required property var modelData
                            spacing: 2
                            Rectangle {
                                width: Ui.dp(50); height: Math.round(width * 16 / 9); radius: Ui.radiusS * 0.6; color: "black"; clip: true
                                Image { anchors.fill: parent; source: modelData.frame; fillMode: Image.PreserveAspectCrop; cache: false }
                            }
                            UiText { width: Ui.dp(50); role: "caption"; color: Ui.c.foreground; text: sp.clock(modelData.start) }
                            UiText { width: Ui.dp(50); role: "caption"; text: modelData.angle; color: Ui.c.foreground }
                        }
                    }
                }

                // what it goes up with
                Head { text: "Title" }
                Field { id: titleBox; key: "title"; value: sp.s.meta ? sp.s.meta.title : "" }
                Head { text: "Description" }
                Rectangle {
                    Layout.fillWidth: true
                    implicitHeight: Math.max(Ui.dp(64), descEdit.contentHeight + 2 * Ui.gapS)
                    radius: Ui.radiusS
                    color: descEdit.activeFocus ? Ui.c.selection : Ui.c.darker_background
                    TextEdit {
                        id: descEdit
                        anchors { fill: parent; leftMargin: Ui.gapM; rightMargin: Ui.gapM; topMargin: Ui.gapS; bottomMargin: Ui.gapS }
                        color: Ui.c.bright_foreground; wrapMode: TextEdit.Wrap; selectByMouse: true
                        font { family: Ui.font; pixelSize: Ui.body }
                        Binding on text { value: sp.s.meta ? sp.s.meta.description : ""; when: !descEdit.activeFocus; restoreMode: Binding.RestoreNone }
                        onActiveFocusChanged: if (!activeFocus) takes.setMeta("description", text)
                    }
                }
                Head { text: "Tags, with commas between" }
                Field { id: tagsBox; key: "tags"; value: sp.s.meta ? sp.s.meta.tags : "" }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: Ui.gapS
                    UiText { Layout.fillWidth: true; wrapMode: Text.WordWrap
                             text: sp.s.meta_error ? sp.s.meta_error + (sp.s.meta && !sp.s.meta.title ? " (or type a title above)" : "") : sp.s.edited ? "" : "Filled from the song's tags. Edit anything."
                             tone: sp.s.meta_error ? "bad" : "" }
                    UiButton { visible: !!sp.s.edited; size: "s"; text: "Undo edits"; onClicked: takes.resetMeta() }
                }
            }
        }
    }
}
