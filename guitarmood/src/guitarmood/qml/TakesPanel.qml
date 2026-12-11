import QtQuick
import QtQuick.Layouts

// TAKES: every Take of the Shorts (newest first). Hear its mastered sound, keep the one the Short
// is made from, render it (while the rig is closed), watch the Short, publish it to YouTube (private:
// the owner makes it public in the app). render.py (D58) and youtube.py do the work.
Rectangle {
    id: panel
    required property var c
    required property real u
    required property string fontFamily
    readonly property var st: takes ? takes.state : ({})  // null while the app shuts down
    readonly property var list: st.takes || []
    readonly property var yt: st.youtube || null
    readonly property var busy: st.busy || ({})
    readonly property bool typing: preview.typing
    readonly property bool previewOpen: preview.shown
    signal close()

    color: Qt.alpha(c.darker_background, 0.94)
    MouseArea { anchors.fill: parent; onClicked: panel.close() }

    function secs(x) { return x >= 60 ? Math.floor(x / 60) + ":" + String(Math.round(x % 60)).padStart(2, "0") : Math.round(x) + " s" }
    function when(r) {  // "2026-12-09 21:04:11" or "20261209-210411" -> "Dec 9, 21:04"
        var m = String(r).match(/(\d{4})-?(\d{2})-?(\d{2})[ T-]?(\d{2}):?(\d{2})/)
        if (!m) return r
        var months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        return months[parseInt(m[2]) - 1] + " " + parseInt(m[3]) + ", " + m[4] + ":" + m[5]
    }

    component Btn: Rectangle {
        id: btn
        property string text
        property color hue: panel.c.accent
        property bool primary: false
        property bool enabledB: true
        signal hit()
        implicitWidth: label.implicitWidth + 22 * panel.u
        implicitHeight: label.implicitHeight + 12 * panel.u
        radius: 7 * panel.u
        opacity: enabledB ? 1 : 0.4
        color: primary ? Qt.alpha(hue, area.containsMouse ? 0.38 : 0.24) : area.containsMouse ? panel.c.lighter_background : "transparent"
        border.width: Math.max(1, panel.u)
        border.color: primary ? hue : panel.c.selection
        Text { id: label; anchors.centerIn: parent; text: btn.text; color: btn.primary ? panel.c.bright_foreground : panel.c.foreground
               font { family: panel.fontFamily; pixelSize: 12 * panel.u; bold: true; letterSpacing: 0.8 * panel.u } }
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: if (btn.enabledB) btn.hit() }
    }

    Rectangle {
        anchors.centerIn: parent
        width: Math.min(parent.width - 30 * panel.u, 1150 * panel.u)
        height: parent.height - 40 * panel.u
        radius: 16 * panel.u
        color: panel.c.background
        border.width: Math.max(1, 2 * panel.u)
        border.color: panel.c.magenta
        MouseArea { anchors.fill: parent; onClicked: takes.cancelConfirm() }

        ColumnLayout {
            anchors { fill: parent; margins: 22 * panel.u }
            spacing: 12 * panel.u

            RowLayout {
                Layout.fillWidth: true
                spacing: 8 * panel.u
                Text { text: "TAKES"; color: panel.c.magenta
                       font { family: panel.fontFamily; pixelSize: 22 * panel.u; bold: true; letterSpacing: 3 * panel.u } }
                // YouTube: who's signed in, or how to be (right-aligned; elided in a narrow window)
                Text {
                    Layout.fillWidth: true
                    horizontalAlignment: Text.AlignRight
                    elide: Text.ElideRight
                    text: !panel.yt ? "YouTube: checking…"
                        : panel.yt.signed_in ? "YouTube: " + panel.yt.channel
                        : panel.yt.client_secret ? "YouTube: not signed in"
                        : "YouTube: one-time setup (uv run youtube.py setup-help)"
                    color: panel.yt && panel.yt.signed_in ? panel.c.green : panel.c.dark_foreground
                    font { family: panel.fontFamily; pixelSize: 13 * panel.u }
                }
                Btn { visible: !!panel.yt && !panel.yt.signed_in && !!panel.yt.client_secret; text: panel.busy.youtube ? "SIGNING IN…" : "SIGN IN"
                      hue: panel.c.red; primary: true; enabledB: !panel.busy.youtube; onHit: takes.signIn() }
                Btn { text: "✕"; onHit: panel.close() }
            }

            Flow {  // which Section's Takes
                Layout.fillWidth: true
                spacing: 6 * panel.u
                Btn { text: "ALL"; primary: !panel.st.section; hue: panel.c.magenta; onHit: takes.show("") }
                Repeater {
                    model: rig.shorts && rig.shorts.sections ? rig.shorts.sections : []
                    Btn { required property var modelData; text: modelData.name.toUpperCase(); primary: panel.st.section === modelData.id
                          hue: panel.c.magenta; onHit: takes.show(modelData.id) }
                }
            }

            Text {
                Layout.fillWidth: true
                visible: panel.list.length === 0
                wrapMode: Text.Wrap
                text: "No Takes yet. In bank 9, SW4 records one: the song plays once from the cue, the rig and every camera record, then SW4 keeps it or SW5 discards it."
                color: panel.c.dark_foreground
                font { family: panel.fontFamily; pixelSize: 14 * panel.u }
            }

            Item {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: 80 * panel.u
            ScrollMark { flick: lv; u: panel.u; color: panel.c.magenta; x: parent.width + 11 * panel.u - width / 2; height: parent.height }
            ListView {
                id: lv
                anchors.fill: parent
                clip: true
                spacing: 10 * panel.u
                model: panel.list
                delegate: Rectangle {
                    id: row
                    required property var modelData
                    readonly property var t: modelData
                    readonly property string doing: panel.busy[t.dir] || ""
                    readonly property bool playing: panel.st.playing === t.dir
                    readonly property var job: t.job
                    readonly property bool rendering: !!job && (job.state === "waiting" || job.state === "running" || job.state === "paused")
                    width: lv.width
                    height: Math.max(thumbBox.height, info.implicitHeight) + 20 * panel.u
                    radius: 10 * panel.u
                    color: panel.c.darker_background
                    border.width: Math.max(1, (t.keeper ? 2 : 1) * panel.u)
                    border.color: t.keeper ? panel.c.yellow : panel.c.selection

                    Rectangle {
                        id: thumbBox
                        anchors { left: parent.left; top: parent.top; margins: 10 * panel.u }
                        width: 72 * panel.u; height: 128 * panel.u
                        radius: 6 * panel.u
                        color: "black"
                        Image { anchors.fill: parent; source: row.t.thumb; fillMode: Image.PreserveAspectCrop; cache: false; visible: status === Image.Ready }
                        Text { anchors.centerIn: parent; visible: !row.t.thumb; text: "9:16"; color: panel.c.muted
                               font { family: panel.fontFamily; pixelSize: 12 * panel.u } }
                    }

                    ColumnLayout {
                        id: info
                        anchors { left: thumbBox.right; right: parent.right; top: parent.top; margins: 10 * panel.u; leftMargin: 14 * panel.u }
                        spacing: 7 * panel.u
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 10 * panel.u
                            Text { text: (row.t.keeper ? "★ " : "") + "Take " + row.t.take + " · " + row.t.name
                                   Layout.fillWidth: true; Layout.maximumWidth: implicitWidth; elide: Text.ElideRight
                                   color: row.t.keeper ? panel.c.yellow : panel.c.bright_foreground
                                   font { family: panel.fontFamily; pixelSize: 17 * panel.u; bold: true } }
                            Text { text: panel.when(row.t.recorded) + " · " + panel.secs(row.t.seconds); color: panel.c.dark_foreground
                                   font { family: panel.fontFamily; pixelSize: 13 * panel.u } }
                            Item { Layout.fillWidth: true }
                            Text {
                                visible: !!row.t.youtube
                                text: row.t.youtube ? "on YouTube (" + row.t.youtube.privacy + ")" : ""
                                color: panel.c.red
                                font { family: panel.fontFamily; pixelSize: 13 * panel.u; bold: true }
                            }
                        }
                        Flow {  // the Angles it has, the ones that dropped
                            Layout.fillWidth: true
                            spacing: 5 * panel.u
                            Repeater {
                                model: row.t.angles
                                Rectangle {
                                    required property var modelData
                                    readonly property bool lost: row.t.dropped.indexOf(modelData) >= 0
                                    width: angleText.implicitWidth + 14 * panel.u; height: angleText.implicitHeight + 6 * panel.u
                                    radius: height / 2
                                    color: Qt.alpha(lost ? panel.c.red : panel.c.cyan, 0.18)
                                    Text { id: angleText; anchors.centerIn: parent; text: modelData + (parent.lost ? " · dropped" : "")
                                           color: parent.lost ? panel.c.red : panel.c.cyan; font { family: panel.fontFamily; pixelSize: 11 * panel.u; bold: true } }
                                }
                            }
                            Text { visible: row.t.angles.length === 0; text: "audio only (no camera)"; color: panel.c.muted
                                   font { family: panel.fontFamily; pixelSize: 12 * panel.u } }
                        }
                        Text {  // the Short's QC verdict (qc.py, D77)
                            Layout.fillWidth: true
                            visible: !!row.t.qc && !row.rendering
                            wrapMode: Text.Wrap
                            maximumLineCount: 2
                            elide: Text.ElideRight
                            text: !row.t.qc ? "" : (row.t.qc.state === "fail" ? "✕ QC: " : row.t.qc.state === "warn" ? "! QC: " : row.t.qc.state === "ok" ? "✓ QC: " : "QC: ") + row.t.qc.line
                            color: !row.t.qc ? panel.c.muted : row.t.qc.state === "fail" ? panel.c.red : row.t.qc.state === "warn" ? panel.c.yellow
                                 : row.t.qc.state === "ok" ? panel.c.green : panel.c.dark_foreground
                            font { family: panel.fontFamily; pixelSize: 12 * panel.u; bold: true }
                        }
                        // what's happening to it
                        Text {
                            Layout.fillWidth: true
                            visible: text !== ""
                            wrapMode: Text.Wrap
                            text: row.doing ? row.doing
                                : row.rendering ? (row.job.state === "paused" ? "Render paused while the rig plays" : row.job.state === "waiting" ? "Render queued: it starts once the rig is closed"
                                                   : "Rendering " + Math.round(row.job.progress * 100) + " %" + (row.job.note ? " · " + row.job.note : ""))
                                : row.job && row.job.state === "failed" ? "Render failed: " + row.job.note
                                : row.t.warnings.length ? row.t.warnings.join(" · ") : ""
                            color: row.job && row.job.state === "failed" ? panel.c.red : panel.c.dark_foreground
                            font { family: panel.fontFamily; pixelSize: 12 * panel.u }
                        }
                        Rectangle {
                            visible: row.rendering && row.job.state === "running"
                            Layout.fillWidth: true; height: 4 * panel.u; radius: 2 * panel.u; color: panel.c.selection
                            Rectangle { width: parent.width * (row.job ? row.job.progress : 0); height: parent.height; radius: parent.radius; color: panel.c.magenta }
                        }
                        Flow {
                            Layout.fillWidth: true
                            spacing: 6 * panel.u
                            Btn { text: row.playing && !row.t.short ? "■ STOP" : "▶ HEAR"; primary: row.playing; hue: panel.c.cyan; enabledB: !row.doing
                                  onHit: row.playing ? takes.stop() : takes.hear(row.t.dir) }
                            Btn { visible: !!row.t.short; text: row.playing ? "■ STOP" : "▶ WATCH"; hue: panel.c.cyan; primary: true
                                  onHit: row.playing ? takes.stop() : takes.watch(row.t.dir) }
                            Btn { text: row.t.keeper ? "★ KEEPER" : "KEEP"; hue: panel.c.yellow; primary: row.t.keeper; enabledB: !row.t.keeper
                                  onHit: takes.keep(row.t.dir) }
                            Btn { text: row.rendering ? "RENDERING…" : row.t.short ? "RENDER AGAIN" : "RENDER"; hue: panel.c.magenta
                                  primary: !row.t.short && !row.rendering; enabledB: !row.rendering; onHit: takes.renderShort(row.t.dir) }
                            Btn { visible: (!!row.t.short || row.rendering) && !row.t.youtube
                                  text: row.doing.indexOf("upload") === 0 || row.doing === "uploading…" ? "UPLOADING…" : "SHORT ▸ CHECK & UPLOAD"
                                  hue: panel.c.red; primary: true; onHit: takes.openShort(row.t.dir) }
                            Btn { visible: !!row.t.youtube && !!row.t.youtube.url; text: "OPEN ON YOUTUBE"; hue: panel.c.red
                                  onHit: Qt.openUrlExternally(row.t.youtube.url) }
                            Btn { text: panel.st.confirm === row.t.dir ? "DELETE FOR GOOD" : "DELETE"; hue: panel.c.red
                                  primary: panel.st.confirm === row.t.dir; onHit: takes.remove(row.t.dir) }
                        }
                    }
                }
            }
            }

            Text {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: panel.st.message || "HEAR plays the Short's mastered sound; KEEP picks the Take the Short is made from. Shorts upload private: pin the comment and go public in the YouTube app."
                color: panel.st.confirm ? panel.c.red : panel.c.dark_foreground
                font { family: panel.fontFamily; pixelSize: 13 * panel.u }
            }
        }
    }

    // SHORT: one Take's Short, its QC and UPLOAD (takes.openShort; D77)
    ShortPreview {
        id: preview
        anchors.fill: parent
        c: panel.c; u: panel.u; fontFamily: panel.fontFamily
    }
}
