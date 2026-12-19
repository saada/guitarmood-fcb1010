import QtQuick
import QtQuick.Layouts

// SHORT: one Take's Short before it leaves the laptop (experiments D77). The Short (WATCH plays it
// in a window, like TAKES), its shots, qc.py's verdict with a plain fix for each problem, the
// title, description and tags it goes up with (editable), and UPLOAD, always private. A Short that
// failed QC, or wasn't checked for its last render, asks "upload anyway?" first. Nothing goes public
// from here: the owner does that in the YouTube app.
//
// A UiModal (D94): UPLOAD (or UPLOAD ANYWAY and CANCEL) in the footer, always on screen, with the
// question above it. The 9:16 Short on the left is as tall as the body allows (a third of the card's
// width at most); the verdict and the checks, shots and words scroll beside it.
//
// THE CUT (D101): HOOK FIRST (opens on the Take's best 1-2 s, loops) or STRAIGHT, the tab on or off,
// and THREE CUTS for title tests; each renders again. A check whose fix is a render setting gets
// its one-tap button (TRY ANOTHER HOOK, RENDER HOOK-FIRST, RENDER WITHOUT THE TAB).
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
                            : "Rendering " + Math.round(job.progress * 100) + " %" + (job.note ? " · " + job.note : "")
        if (job && job.state === "failed" && !s.short) return "Render failed: " + (job.error || job.note || "see TAKES")
        if (!s.short) return "No Short yet: RENDER makes it"
        if (s.checking) return "Checking the Short…"
        if (!q) return "Not checked yet"
        if (q.stale) return "Checked before the last render: check it again"
        if (!q.ok) return q.problems.length + " problem" + (q.problems.length === 1 ? "" : "s") + ": fix " + (q.problems.length === 1 ? "it" : "them") + ", or upload anyway"
        if (q.warnings.length) return "Ready to upload · " + q.warnings.length + " thing" + (q.warnings.length === 1 ? "" : "s") + " to look at"
        return "Ready to upload: all " + q.passed + " checks passed"
    }
    readonly property color verdictHue: rendering || s.checking || !s.short ? Ui.c.cyan : !q || q.stale ? Ui.c.dark_foreground
                                        : !q.ok ? Ui.c.red : q.warnings.length ? Ui.c.yellow : Ui.c.green
    readonly property var shownChecks: !q ? [] : q.checks.filter(x => showAll || x.level !== "ok")

    title: "SHORT"
    subtitle: "Take " + (s.take || "") + " · " + (s.name || "")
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
              : needsSetup ? "YouTube: one-time setup first (uv run youtube.py setup-help). Nothing leaves this laptop until you press UPLOAD."
              : "Nothing leaves this laptop until you press UPLOAD. It always goes up private."
    footerTone: s.youtube ? "good" : confirming ? "bad" : ""
    footerRole: confirming ? "body" : "caption"
    footerInline: !confirming  // "upload anyway?" gets the whole width
    actions: [
        // D104: a render waits for the rig to close: stop it here, GuitarMood stays to finish it (session_bridge.py)
        UiButton { visible: sp.rendering && sp.job.state !== "running" && !!session && session.state.phase === "idle"; action: true
                   text: "DONE FOR TODAY"; hint: "SW10 ×3"; tone: "green"; primary: true; onClicked: session.done("button") },
        UiButton { visible: !sp.s.youtube && !sp.confirming && (!sp.yt || sp.yt.signed_in); action: true
                   text: sp.s.uploading ? "UPLOADING…" : "UPLOAD · PRIVATE"; tone: "bad"; primary: true
                   enabled: !!sp.s.short && !sp.s.uploading && !sp.rendering && !!sp.yt && sp.yt.signed_in && !sp.s.meta_error
                   onClicked: takes.upload(sp.s.dir, false) },
        UiButton { visible: !sp.s.youtube && !sp.confirming && !!sp.yt && !sp.yt.signed_in && !!sp.yt.client_secret; action: true
                   text: sp.st.busy && sp.st.busy.youtube ? "SIGNING IN…" : "SIGN IN TO YOUTUBE"; tone: "bad"; primary: true
                   onClicked: takes.signIn() },
        UiButton { visible: sp.confirming; action: true; text: "UPLOAD ANYWAY · PRIVATE"; tone: "bad"; primary: true
                   onClicked: takes.upload(sp.s.dir, true) },
        UiButton { visible: sp.confirming; action: true; text: "CANCEL"; onClicked: takes.cancelUpload() },
        UiButton { visible: !!sp.s.youtube; action: true; text: "OPEN ON YOUTUBE"; tone: "bad"; primary: true
                   onClicked: Qt.openUrlExternally(sp.s.youtube.url) }
    ]

    component Field: Rectangle {
        id: field
        property alias input: inp
        property string key
        property string value
        Layout.fillWidth: true
        implicitHeight: Math.max(Ui.touch, inp.implicitHeight + 2 * Ui.gapS)
        radius: Ui.radiusS
        color: Ui.c.darker_background
        border.width: Ui.line
        border.color: inp.activeFocus ? Ui.c.red : Ui.c.selection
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
        readonly property real thumbH: Math.max(Ui.dp(140), Math.min(Ui.dp(620), sp.scroller.height - watch.implicitHeight - Ui.gapS,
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
                UiText { anchors.centerIn: parent; visible: !sp.s.thumb; elide: Text.ElideNone; text: sp.rendering ? "rendering…" : "9:16"; color: Ui.c.muted }
                Rectangle {  // ▶ plays the Short in a window, its sound in the headphones
                    visible: !!sp.s.short
                    anchors.centerIn: parent
                    width: Math.max(Ui.touchLarge, Ui.dp(64)); height: width; radius: width / 2
                    color: Qt.alpha("black", playArea.containsMouse ? 0.7 : 0.5)
                    border.width: 2 * Ui.line; border.color: "white"
                    Text { anchors.centerIn: parent; text: sp.st.playing === sp.s.dir ? "■" : "▶"; color: "white"
                           font { pixelSize: Ui.title * 1.3 } }
                    MouseArea { id: playArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: sp.st.playing === sp.s.dir ? takes.stop() : takes.watch(sp.s.dir) }
                }
            }
            UiButton {
                id: watch
                Layout.fillWidth: true
                text: sp.st.playing === sp.s.dir ? "■ STOP" : "▶ WATCH"; tone: "cyan"; primary: true
                enabled: !!sp.s.short; onClicked: sp.st.playing === sp.s.dir ? takes.stop() : takes.watch(sp.s.dir)
            }
        }

        // ------------------------------------------------ QC and the words
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: Ui.gapM

            Rectangle {  // the verdict
                Layout.fillWidth: true
                implicitHeight: verdictRow.implicitHeight + 2 * Ui.gapS
                radius: Ui.radiusM
                color: Qt.alpha(sp.verdictHue, 0.14)
                border.width: Ui.line; border.color: sp.verdictHue
                RowLayout {
                    id: verdictRow
                    anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: Ui.gapM; rightMargin: Ui.gapS }
                    spacing: Ui.gapS
                    UiText { Layout.fillWidth: true; role: "bodyLarge"; font.bold: true; wrapMode: Text.WordWrap; maximumLineCount: 3
                             text: sp.verdictText; color: Ui.c.bright_foreground }
                    UiButton { visible: !!sp.s.short && !sp.rendering; size: "s"
                               text: sp.s.checking ? "CHECKING…" : sp.q && !sp.q.stale ? "CHECK AGAIN" : "CHECK"
                               tone: "cyan"; primary: !sp.q || sp.q.stale; enabled: !sp.s.checking; onClicked: takes.recheck(sp.s.dir) }
                    UiButton { visible: !sp.rendering && (!sp.s.short || (sp.job && sp.job.state === "failed")); size: "s"
                               text: "RENDER"; tone: "magic"; primary: true; onClicked: takes.renderShort(sp.s.dir) }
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
                    model: sp.shownChecks
                    Rectangle {
                        required property var modelData
                        readonly property var k: modelData
                        Layout.fillWidth: true
                        implicitHeight: checkCol.implicitHeight + 2 * Ui.gapS
                        radius: Ui.radiusS
                        color: Ui.c.darker_background
                        border.width: Ui.line
                        border.color: k.level === "ok" ? Ui.c.selection : Qt.alpha(sp.hueOf(k.level), 0.7)
                        Rectangle { x: 0; width: Math.max(3, Ui.dp(4)); height: parent.height; radius: width / 2; color: sp.hueOf(k.level) }
                        ColumnLayout {
                            id: checkCol
                            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: Ui.gapM + Ui.gapXs; rightMargin: Ui.gapS }
                            spacing: Ui.gapXs
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: Ui.gapS
                                UiText { Layout.alignment: Qt.AlignTop; elide: Text.ElideNone; font.bold: true; tone: sp.toneOf(k.level)
                                         text: k.level === "fail" ? "✕" : k.level === "warn" ? "!" : "✓" }
                                UiText { Layout.fillWidth: true; wrapMode: Text.WordWrap; color: Ui.c.bright_foreground; font.bold: k.level !== "ok"
                                         text: k.label + (k.detail ? ": " + k.detail : "") }
                            }
                            UiRow {
                                visible: k.level !== "ok" && !!k.fix
                                Layout.fillWidth: true
                                stackBelow: Ui.dp(560)
                                columnSpacing: Ui.gapS
                                rowSpacing: Ui.gapXs
                                UiText { Layout.fillWidth: true; role: "caption"; wrapMode: Text.WordWrap; text: "→ " + k.fix }
                                UiButton { visible: k.fix_kind === "render"; size: "s"; text: "RENDER AGAIN"; tone: "magic"; enabled: !sp.rendering
                                           Layout.maximumWidth: checkCol.width
                                           onClicked: takes.renderShort(sp.s.dir) }
                                UiButton { visible: k.fix_kind === "render_with" && !!k.set; size: "s"
                                           text: k.button || "RENDER AGAIN"; tone: "magic"; enabled: !sp.rendering
                                           Layout.maximumWidth: checkCol.width
                                           onClicked: takes.renderWith(sp.s.dir, k.set) }
                                UiButton { visible: k.fix_kind === "render_without" && !!k.angle; size: "s"
                                           text: "RENDER WITHOUT " + String(k.angle).toUpperCase(); tone: "magic"; enabled: !sp.rendering
                                           Layout.maximumWidth: checkCol.width
                                           onClicked: takes.renderWithout(sp.s.dir, k.angle, true) }
                            }
                        }
                    }
                }
                UiButton {  // the rest passed: say so, show them on request
                    visible: !!sp.q && sp.q.passed > 0
                    Layout.maximumWidth: parent.width
                    size: "s"; tone: "good"
                    text: sp.showAll ? "▴ hide the checks that passed" : "✓ " + (sp.q ? sp.q.passed : 0) + " checks passed (show them)"
                    onClicked: sp.showAll = !sp.showAll
                }
                Flow {  // Angles left out by an earlier "render without": put them back
                    visible: (sp.s.skip || []).length > 0
                    Layout.fillWidth: true
                    spacing: Ui.gapS
                    Repeater {
                        model: sp.s.skip || []
                        UiButton { required property var modelData; size: "s"; text: "PUT " + String(modelData).toUpperCase() + " BACK"; tone: "magic"
                                   enabled: !sp.rendering; onClicked: takes.renderWithout(sp.s.dir, modelData, false) }
                    }
                }

                // the cut: hook first or straight, the tab, the three test cuts (D101)
                UiText { role: "label"; text: "THE CUT"; Layout.topMargin: Ui.gapXs }
                Flow {
                    objectName: "shortCutOptions"
                    Layout.fillWidth: true
                    spacing: Ui.gapS
                    UiButton { size: "s"; text: "HOOK FIRST"; tone: "magic"; primary: sp.opt.cut === "hook"
                               enabled: !sp.rendering; onClicked: if (sp.opt.cut !== "hook") sp.rerender({cut: "hook", hook_rank: 0}) }
                    UiButton { size: "s"; text: "STRAIGHT"; tone: "magic"; primary: sp.opt.cut === "plain"
                               enabled: !sp.rendering; onClicked: if (sp.opt.cut !== "plain") sp.rerender({cut: "plain"}) }
                    UiButton { size: "s"; text: sp.opt.tab ? "TAB · ON" : "TAB · OFF"; tone: "cyan"; primary: !!sp.opt.tab
                               enabled: !sp.rendering; onClicked: sp.rerender({tab: sp.opt.tab ? "off" : "auto"}) }
                    UiButton { size: "s"; text: sp.opt.cuts ? "THREE CUTS · ON" : "THREE CUTS"; tone: "cyan"; primary: !!sp.opt.cuts
                               enabled: !sp.rendering; onClicked: sp.rerender({cuts: !sp.opt.cuts}) }
                }
                UiText {
                    visible: !!sp.cutInfo.kind
                    Layout.fillWidth: true; role: "caption"; wrapMode: Text.WordWrap
                    text: (sp.cutInfo.kind === "hook" ? "Opens on the hook (" + sp.cutInfo.hook + " of the Section), then plays it and loops"
                                                      : "Straight: the Section from its first note to its end")
                          + (sp.cutInfo.tab ? " · tab on screen" : "")
                          + (sp.cutInfo.encoder === "vaapi" ? " · encoded on the GPU" : sp.cutInfo.encoder ? " · encoded on the CPU" : "")
                }
                UiText { visible: !!sp.s.test_cuts && sp.s.test_cuts.cuts.length > 0; role: "label"; text: "TEST CUTS"; Layout.topMargin: Ui.gapXs }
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
                                Text { anchors.centerIn: parent; text: sp.st.playing === modelData.file ? "■" : "▶"; color: "white"; font.pixelSize: Ui.body }
                                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                                            onClicked: sp.st.playing === modelData.file ? takes.stop() : takes.watchFile(modelData.file) }
                            }
                            UiText { width: Ui.dp(64); role: "caption"; text: modelData.name; color: Ui.c.cyan; font.bold: true }
                        }
                    }
                }
                Repeater {
                    model: sp.s.test_cuts ? sp.s.test_cuts.titles : []
                    UiText { required property var modelData; required property int index
                             Layout.fillWidth: true; role: "caption"; wrapMode: Text.WordWrap; text: "Title " + (index + 1) + ": " + modelData }
                }

                // the shots, as the edit cut them
                UiText { visible: (sp.s.shots || []).length > 0; role: "label"; text: "SHOTS"; Layout.topMargin: Ui.gapXs }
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
                            UiText { width: Ui.dp(50); role: "caption"; text: sp.clock(modelData.start) }
                            UiText { width: Ui.dp(50); role: "caption"; text: modelData.angle; color: Ui.c.cyan; font.bold: true }
                        }
                    }
                }

                // what it goes up with
                UiText { role: "label"; text: "TITLE"; Layout.topMargin: Ui.gapS }
                Field { id: titleBox; key: "title"; value: sp.s.meta ? sp.s.meta.title : "" }
                UiText { role: "label"; text: "DESCRIPTION" }
                Rectangle {
                    Layout.fillWidth: true
                    implicitHeight: Math.max(Ui.dp(64), descEdit.contentHeight + 2 * Ui.gapS)
                    radius: Ui.radiusS
                    color: Ui.c.darker_background
                    border.width: Ui.line
                    border.color: descEdit.activeFocus ? Ui.c.red : Ui.c.selection
                    TextEdit {
                        id: descEdit
                        anchors { fill: parent; leftMargin: Ui.gapM; rightMargin: Ui.gapM; topMargin: Ui.gapS; bottomMargin: Ui.gapS }
                        color: Ui.c.bright_foreground; wrapMode: TextEdit.Wrap; selectByMouse: true
                        font { family: Ui.font; pixelSize: Ui.body }
                        Binding on text { value: sp.s.meta ? sp.s.meta.description : ""; when: !descEdit.activeFocus; restoreMode: Binding.RestoreNone }
                        onActiveFocusChanged: if (!activeFocus) takes.setMeta("description", text)
                    }
                }
                UiText { role: "label"; text: "TAGS (COMMAS BETWEEN)" }
                Field { id: tagsBox; key: "tags"; value: sp.s.meta ? sp.s.meta.tags : "" }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: Ui.gapS
                    UiText { Layout.fillWidth: true; role: "caption"; wrapMode: Text.WordWrap
                             text: sp.s.meta_error ? sp.s.meta_error + (sp.s.meta && !sp.s.meta.title ? " (or type a title above)" : "") : sp.s.edited ? "Your words (the song's tags filled them first)." : "Filled from the song's tags; edit anything."
                             tone: sp.s.meta_error ? "bad" : "" }
                    UiButton { visible: !!sp.s.edited; size: "s"; text: "UNDO EDITS"; onClicked: takes.resetMeta() }
                }
            }
        }
    }
}
