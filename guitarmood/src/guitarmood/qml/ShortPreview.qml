import QtQuick
import QtQuick.Layouts

// SHORT: one Take's Short before it leaves the laptop (experiments D77). The Short (WATCH plays it
// in a window, like TAKES), its shots, qc.py's verdict with a plain fix for each problem, the
// title, description and tags it goes up with (editable), and UPLOAD, always private. A Short that
// failed QC, or wasn't checked for its last render, asks "upload anyway?" first. Nothing goes public
// from here: the owner does that in the YouTube app.
Rectangle {
    id: sp
    objectName: "shortPreview"
    required property var c
    required property real u
    required property string fontFamily
    readonly property var st: takes ? takes.state : ({})
    readonly property var s: st.short || ({})
    readonly property bool shown: !!s.dir
    readonly property var q: s.qc || null
    readonly property var job: s.job || null
    readonly property bool rendering: !!job && (job.state === "waiting" || job.state === "running" || job.state === "paused")
    readonly property bool confirming: st.upload_confirm === s.dir && !!s.dir
    readonly property var yt: st.youtube || null
    readonly property bool typing: titleBox.input.activeFocus || tagsBox.input.activeFocus || descEdit.activeFocus
    property bool showAll: false
    visible: shown
    color: Qt.alpha(c.darker_background, 0.96)
    MouseArea { anchors.fill: parent; onClicked: takes.closeShort() }

    function clock(t) { t = Math.max(0, t); return Math.floor(t / 60) + ":" + String(Math.floor(t % 60)).padStart(2, "0") }
    function hueOf(level) { return level === "fail" ? c.red : level === "warn" ? c.yellow : c.green }
    readonly property string verdictText: {
        if (rendering) return job.state === "paused" ? "Render paused while the rig plays"
                            : job.state === "waiting" ? "Render queued: it starts once the rig is closed"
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
    readonly property color verdictHue: rendering || s.checking || !s.short ? c.cyan : !q || q.stale ? c.dark_foreground
                                        : !q.ok ? c.red : q.warnings.length ? c.yellow : c.green
    readonly property var shownChecks: !q ? [] : q.checks.filter(x => showAll || x.level !== "ok")

    component Btn: Rectangle {
        id: btn
        property string text
        property color hue: sp.c.accent
        property bool primary: false
        property bool enabledB: true
        signal hit()
        implicitWidth: label.implicitWidth + 22 * sp.u
        implicitHeight: label.implicitHeight + 12 * sp.u
        radius: 7 * sp.u
        opacity: enabledB ? 1 : 0.4
        color: primary ? Qt.alpha(hue, area.containsMouse ? 0.38 : 0.24) : area.containsMouse ? sp.c.lighter_background : "transparent"
        border.width: Math.max(1, sp.u)
        border.color: primary ? hue : sp.c.selection
        Text { id: label; anchors.centerIn: parent; text: btn.text; color: btn.primary ? sp.c.bright_foreground : sp.c.foreground
               font { family: sp.fontFamily; pixelSize: 12 * sp.u; bold: true; letterSpacing: 0.8 * sp.u } }
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: if (btn.enabledB) btn.hit() }
    }
    component Caption: Text {
        color: sp.c.muted
        font { family: sp.fontFamily; pixelSize: 11 * sp.u; bold: true; letterSpacing: 1.5 * sp.u }
    }
    component Field: Rectangle {
        id: field
        property alias input: inp
        property string key
        property string value
        Layout.fillWidth: true
        implicitHeight: inp.implicitHeight + 14 * sp.u
        radius: 7 * sp.u
        color: sp.c.darker_background
        border.width: Math.max(1, sp.u)
        border.color: inp.activeFocus ? sp.c.red : sp.c.selection
        TextInput {
            id: inp
            anchors { fill: parent; leftMargin: 10 * sp.u; rightMargin: 10 * sp.u; topMargin: 7 * sp.u; bottomMargin: 7 * sp.u }
            color: sp.c.bright_foreground; clip: true; selectByMouse: true
            font { family: sp.fontFamily; pixelSize: 13 * sp.u }
            Binding on text { value: field.value; when: !inp.activeFocus; restoreMode: Binding.RestoreNone }
            onEditingFinished: takes.setMeta(field.key, text)
        }
    }

    Rectangle {
        id: box
        anchors.centerIn: parent
        width: Math.min(parent.width - 30 * sp.u, 1150 * sp.u)
        height: parent.height - 40 * sp.u
        radius: 16 * sp.u
        color: sp.c.background
        border.width: Math.max(1, 2 * sp.u)
        border.color: sp.c.red
        MouseArea { anchors.fill: parent; onClicked: { takes.cancelUpload(); box.forceActiveFocus() } }

        readonly property real thumbH: Math.max(150 * sp.u, Math.min(620 * sp.u, height - 44 * sp.u - watchRow.implicitHeight - 10 * sp.u))

        RowLayout {
            anchors { fill: parent; margins: 22 * sp.u }
            spacing: 20 * sp.u

            // ------------------------------------------------ the Short
            ColumnLayout {
                Layout.alignment: Qt.AlignTop
                Layout.preferredWidth: box.thumbH * 9 / 16
                Layout.maximumWidth: box.thumbH * 9 / 16
                spacing: 10 * sp.u
                Rectangle {
                    Layout.preferredWidth: box.thumbH * 9 / 16
                    Layout.preferredHeight: box.thumbH
                    radius: 10 * sp.u
                    color: "black"
                    clip: true
                    Image { anchors.fill: parent; source: sp.s.thumb || ""; fillMode: Image.PreserveAspectCrop; cache: false; visible: status === Image.Ready }
                    Text { anchors.centerIn: parent; visible: !sp.s.thumb; text: sp.rendering ? "rendering…" : "9:16"; color: sp.c.muted
                           font { family: sp.fontFamily; pixelSize: 13 * sp.u } }
                    Rectangle {  // ▶ plays the Short in a window, its sound in the headphones
                        visible: !!sp.s.short
                        anchors.centerIn: parent
                        width: 64 * sp.u; height: width; radius: width / 2
                        color: Qt.alpha("black", playArea.containsMouse ? 0.7 : 0.5)
                        border.width: Math.max(1, 2 * sp.u); border.color: "white"
                        Text { anchors.centerIn: parent; text: sp.st.playing === sp.s.dir ? "■" : "▶"; color: "white"
                               font { pixelSize: 26 * sp.u } }
                        MouseArea { id: playArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                    onClicked: sp.st.playing === sp.s.dir ? takes.stop() : takes.watch(sp.s.dir) }
                    }
                }
                RowLayout {
                    id: watchRow
                    Layout.fillWidth: true
                    spacing: 6 * sp.u
                    Btn { Layout.fillWidth: true; text: sp.st.playing === sp.s.dir ? "■ STOP" : "▶ WATCH"; hue: sp.c.cyan; primary: true
                          enabledB: !!sp.s.short; onHit: sp.st.playing === sp.s.dir ? takes.stop() : takes.watch(sp.s.dir) }
                }
            }

            // ------------------------------------------------ QC, the words, UPLOAD
            ColumnLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 10 * sp.u

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8 * sp.u
                    Text { text: "SHORT"; color: sp.c.red
                           font { family: sp.fontFamily; pixelSize: 22 * sp.u; bold: true; letterSpacing: 3 * sp.u } }
                    Text { Layout.fillWidth: true; elide: Text.ElideRight; text: "Take " + sp.s.take + " · " + (sp.s.name || "")
                           color: sp.c.bright_foreground; font { family: sp.fontFamily; pixelSize: 16 * sp.u; bold: true } }
                    Btn { text: "✕"; onHit: takes.closeShort() }
                }

                Rectangle {  // the verdict
                    Layout.fillWidth: true
                    implicitHeight: verdictRow.implicitHeight + 16 * sp.u
                    radius: 9 * sp.u
                    color: Qt.alpha(sp.verdictHue, 0.14)
                    border.width: Math.max(1, sp.u); border.color: sp.verdictHue
                    RowLayout {
                        id: verdictRow
                        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: 12 * sp.u; rightMargin: 8 * sp.u }
                        spacing: 8 * sp.u
                        Text { Layout.fillWidth: true; wrapMode: Text.Wrap; text: sp.verdictText; color: sp.c.bright_foreground
                               font { family: sp.fontFamily; pixelSize: 14 * sp.u; bold: true } }
                        Btn { visible: !!sp.s.short && !sp.rendering; text: sp.s.checking ? "CHECKING…" : sp.q && !sp.q.stale ? "CHECK AGAIN" : "CHECK"
                              hue: sp.c.cyan; primary: !sp.q || sp.q.stale; enabledB: !sp.s.checking; onHit: takes.recheck(sp.s.dir) }
                        Btn { visible: !sp.rendering && (!sp.s.short || (sp.job && sp.job.state === "failed")); text: "RENDER"; hue: sp.c.magenta; primary: true
                              onHit: takes.renderShort(sp.s.dir) }
                    }
                    Rectangle {
                        visible: sp.rendering && sp.job.state === "running"
                        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 3 * sp.u }
                        height: 3 * sp.u; radius: height / 2; color: sp.c.selection
                        Rectangle { width: parent.width * (sp.job ? sp.job.progress : 0); height: parent.height; radius: parent.radius; color: sp.c.magenta }
                    }
                }

                Scroller {
                    id: scroller
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.minimumHeight: 60 * sp.u
                    u: sp.u; barColor: sp.c.red
                    contentHeight: body.implicitHeight
                    ColumnLayout {
                        id: body
                        width: parent.width
                        spacing: 8 * sp.u

                        // the checks: problems and warnings, each with its fix; the passed ones on request
                        Repeater {
                            model: sp.shownChecks
                            Rectangle {
                                required property var modelData
                                readonly property var k: modelData
                                Layout.fillWidth: true
                                implicitHeight: checkCol.implicitHeight + 14 * sp.u
                                radius: 8 * sp.u
                                color: sp.c.darker_background
                                border.width: Math.max(1, sp.u)
                                border.color: k.level === "ok" ? sp.c.selection : Qt.alpha(sp.hueOf(k.level), 0.7)
                                Rectangle { x: 0; width: 4 * sp.u; height: parent.height; radius: 2 * sp.u; color: sp.hueOf(k.level) }
                                ColumnLayout {
                                    id: checkCol
                                    anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: 14 * sp.u; rightMargin: 10 * sp.u }
                                    spacing: 4 * sp.u
                                    RowLayout {
                                        Layout.fillWidth: true
                                        spacing: 8 * sp.u
                                        Text { text: k.level === "fail" ? "✕" : k.level === "warn" ? "!" : "✓"; color: sp.hueOf(k.level)
                                               font { family: sp.fontFamily; pixelSize: 14 * sp.u; bold: true } }
                                        Text { Layout.fillWidth: true; wrapMode: Text.Wrap; color: sp.c.bright_foreground
                                               text: k.label + (k.detail ? ": " + k.detail : "")
                                               font { family: sp.fontFamily; pixelSize: 13 * sp.u; bold: k.level !== "ok" } }
                                    }
                                    RowLayout {
                                        visible: k.level !== "ok" && !!k.fix
                                        Layout.fillWidth: true
                                        spacing: 8 * sp.u
                                        Text { Layout.fillWidth: true; wrapMode: Text.Wrap; text: "→ " + k.fix; color: sp.c.dark_foreground
                                               font { family: sp.fontFamily; pixelSize: 12 * sp.u } }
                                        Btn { visible: k.fix_kind === "render"; text: "RENDER AGAIN"; hue: sp.c.magenta; enabledB: !sp.rendering
                                              onHit: takes.renderShort(sp.s.dir) }
                                        Btn { visible: k.fix_kind === "render_without" && !!k.angle; text: "RENDER WITHOUT " + String(k.angle).toUpperCase()
                                              hue: sp.c.magenta; enabledB: !sp.rendering; onHit: takes.renderWithout(sp.s.dir, k.angle, true) }
                                    }
                                }
                            }
                        }
                        Text {  // the rest passed: say so, show them on request
                            visible: !!sp.q && sp.q.passed > 0
                            Layout.fillWidth: true
                            wrapMode: Text.Wrap
                            text: sp.showAll ? "▴ hide the checks that passed" : "✓ " + (sp.q ? sp.q.passed : 0) + " checks passed (show them)"
                            color: sp.c.green
                            font { family: sp.fontFamily; pixelSize: 12 * sp.u; bold: true }
                            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: sp.showAll = !sp.showAll }
                        }
                        Flow {  // Angles left out by an earlier "render without": put them back
                            visible: (sp.s.skip || []).length > 0
                            Layout.fillWidth: true
                            spacing: 6 * sp.u
                            Repeater {
                                model: sp.s.skip || []
                                Btn { required property var modelData; text: "PUT " + String(modelData).toUpperCase() + " BACK"; hue: sp.c.magenta
                                      enabledB: !sp.rendering; onHit: takes.renderWithout(sp.s.dir, modelData, false) }
                            }
                        }

                        // the shots, as the edit cut them
                        Caption { visible: (sp.s.shots || []).length > 0; text: "SHOTS"; Layout.topMargin: 4 * sp.u }
                        Flow {
                            visible: (sp.s.shots || []).length > 0
                            Layout.fillWidth: true
                            spacing: 6 * sp.u
                            Repeater {
                                model: sp.s.shots || []
                                Column {
                                    required property var modelData
                                    spacing: 2 * sp.u
                                    Rectangle {
                                        width: 45 * sp.u; height: 80 * sp.u; radius: 4 * sp.u; color: "black"; clip: true
                                        Image { anchors.fill: parent; source: modelData.frame; fillMode: Image.PreserveAspectCrop; cache: false }
                                    }
                                    Text { text: sp.clock(modelData.start); color: sp.c.dark_foreground; font { family: sp.fontFamily; pixelSize: 10 * sp.u } }
                                    Text { text: modelData.angle; color: sp.c.cyan; width: 45 * sp.u; elide: Text.ElideRight
                                           font { family: sp.fontFamily; pixelSize: 10 * sp.u; bold: true } }
                                }
                            }
                        }

                        // what it goes up with
                        Caption { text: "TITLE"; Layout.topMargin: 6 * sp.u }
                        Field { id: titleBox; key: "title"; value: sp.s.meta ? sp.s.meta.title : "" }
                        Caption { text: "DESCRIPTION" }
                        Rectangle {
                            Layout.fillWidth: true
                            implicitHeight: Math.max(60 * sp.u, descEdit.contentHeight + 14 * sp.u)
                            radius: 7 * sp.u
                            color: sp.c.darker_background
                            border.width: Math.max(1, sp.u)
                            border.color: descEdit.activeFocus ? sp.c.red : sp.c.selection
                            TextEdit {
                                id: descEdit
                                anchors { fill: parent; leftMargin: 10 * sp.u; rightMargin: 10 * sp.u; topMargin: 7 * sp.u; bottomMargin: 7 * sp.u }
                                color: sp.c.bright_foreground; wrapMode: TextEdit.Wrap; selectByMouse: true
                                font { family: sp.fontFamily; pixelSize: 13 * sp.u }
                                Binding on text { value: sp.s.meta ? sp.s.meta.description : ""; when: !descEdit.activeFocus; restoreMode: Binding.RestoreNone }
                                onActiveFocusChanged: if (!activeFocus) takes.setMeta("description", text)
                            }
                        }
                        Caption { text: "TAGS (COMMAS BETWEEN)" }
                        Field { id: tagsBox; key: "tags"; value: sp.s.meta ? sp.s.meta.tags : "" }
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 8 * sp.u
                            Text { Layout.fillWidth: true; wrapMode: Text.Wrap
                                   text: sp.s.meta_error ? sp.s.meta_error + (sp.s.meta && !sp.s.meta.title ? " (or type a title above)" : "") : sp.s.edited ? "Your words (the song's tags filled them first)." : "Filled from the song's tags; edit anything."
                                   color: sp.s.meta_error ? sp.c.red : sp.c.muted; font { family: sp.fontFamily; pixelSize: 11 * sp.u } }
                            Btn { visible: !!sp.s.edited; text: "UNDO EDITS"; onHit: takes.resetMeta() }
                        }
                    }
                }

                // UPLOAD: private, and only when the owner presses it
                Rectangle {
                    Layout.fillWidth: true
                    implicitHeight: uploadCol.implicitHeight + 16 * sp.u
                    radius: 9 * sp.u
                    color: sp.confirming ? Qt.alpha(sp.c.red, 0.14) : "transparent"
                    border.width: sp.confirming ? Math.max(1, sp.u) : 0
                    border.color: sp.c.red
                    ColumnLayout {
                        id: uploadCol
                        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: sp.confirming ? 10 * sp.u : 0 }
                        spacing: 6 * sp.u
                        Text {
                            Layout.fillWidth: true
                            visible: text !== ""
                            wrapMode: Text.Wrap
                            text: sp.s.youtube ? "Uploaded, private: " + sp.s.youtube.url + ". Make it public in the YouTube app when you're happy with it."
                                : sp.st.message ? sp.st.message
                                : sp.s.uploading ? sp.s.uploading
                                : "Nothing leaves this laptop until you press UPLOAD. It always goes up private."
                            color: sp.s.youtube ? sp.c.green : sp.confirming ? sp.c.bright_foreground : sp.c.dark_foreground
                            font { family: sp.fontFamily; pixelSize: 12 * sp.u; bold: sp.confirming }
                        }
                        Flow {
                            Layout.fillWidth: true
                            spacing: 8 * sp.u
                            Btn { visible: !sp.s.youtube && !sp.confirming && (!sp.yt || sp.yt.signed_in)
                                  text: sp.s.uploading ? "UPLOADING…" : "UPLOAD · PRIVATE"; hue: sp.c.red; primary: true
                                  enabledB: !!sp.s.short && !sp.s.uploading && !sp.rendering && !!sp.yt && sp.yt.signed_in && !sp.s.meta_error
                                  onHit: takes.upload(sp.s.dir, false) }
                            Btn { visible: !sp.s.youtube && !sp.confirming && !!sp.yt && !sp.yt.signed_in && !!sp.yt.client_secret
                                  text: sp.st.busy && sp.st.busy.youtube ? "SIGNING IN…" : "SIGN IN TO YOUTUBE"; hue: sp.c.red; primary: true
                                  onHit: takes.signIn() }
                            Text { visible: !sp.s.youtube && !!sp.yt && !sp.yt.signed_in && !sp.yt.client_secret; text: "YouTube: one-time setup first (uv run youtube.py setup-help)"
                                   color: sp.c.dark_foreground; font { family: sp.fontFamily; pixelSize: 12 * sp.u } }
                            Btn { visible: sp.confirming; text: "UPLOAD ANYWAY · PRIVATE"; hue: sp.c.red; primary: true; onHit: takes.upload(sp.s.dir, true) }
                            Btn { visible: sp.confirming; text: "CANCEL"; onHit: takes.cancelUpload() }
                            Btn { visible: !!sp.s.youtube; text: "OPEN ON YOUTUBE"; hue: sp.c.red; primary: true; onHit: Qt.openUrlExternally(sp.s.youtube.url) }
                        }
                    }
                }
            }
        }
    }
}
