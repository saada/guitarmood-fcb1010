import QtQuick
import QtQuick.Layouts

// FILM IT (filming.py, experiments D76): the pre-flight (each check with its fix, every camera's
// fresh frame), START once nothing fails, then 3 Takes back to back with their scores as they come
// in, and the keeper chosen by itself. The pedal drives it too: armed, SW4 starts it; filming, SW1
// stops it, SW4 stops a Take (or starts the next now), SW5 discards one (it goes again).
Rectangle {
    id: panel
    objectName: "filmPanel"
    required property var c
    required property real u
    required property string fontFamily
    readonly property var st: filming ? filming.state : ({})  // null while the app shuts down
    readonly property var checks: st.checks || []
    readonly property var cams: checks.filter(function (x) { return x.id.indexOf("camera:") === 0 })
    readonly property var v: st.verdict || ({})
    readonly property var se: st.session || null
    readonly property bool sessionView: st.view === "session" && !!se
    readonly property bool active: !!se && ["starting", "recording", "scoring", "between", "deciding"].indexOf(se.state) >= 0
    readonly property var takeList: se && se.takes ? se.takes.filter(function (t) { return t.state !== "discarded" }) : []
    signal close()

    color: Qt.alpha(c.darker_background, 0.94)
    MouseArea { anchors.fill: parent; onClicked: panel.close() }

    function hue(level) { return level === "fail" ? c.red : level === "warn" ? c.yellow : c.green }
    function mark(level) { return level === "fail" ? "✕" : level === "warn" ? "!" : "✓" }
    function secs(x) { return x >= 60 ? Math.floor(x / 60) + ":" + String(Math.round(x % 60)).padStart(2, "0") : Math.round(x) + " s" }
    function takeLine(t) {
        if (!t) return ""
        var bits = t.score !== null && t.score !== undefined ? "score " + Math.round(t.score) : "unscored"
        return "take " + t.n + " (" + bits + (t.clean ? ", clean" : "") + ")"
    }
    readonly property string headline: {
        if (!se) return ""
        var n = se.n, of = se.of
        if (se.state === "starting") return "GETTING READY · " + of + " TAKES AT 100 %"
        if (se.state === "recording") return "TAKE " + n + " OF " + of + " · RECORDING"
        if (se.state === "scoring") return "TAKE " + n + " OF " + of + " · SCORING"
        if (se.state === "between") return "TAKE " + n + " OF " + of + (se.left_s !== null && se.left_s !== undefined ? " IN " + Math.ceil(se.left_s) + " S" : "")
        if (se.state === "deciding") return "CHOOSING THE BEST TAKE"
        if (se.state === "done") return "KEPT " + takeLine(se.keeper).toUpperCase()
        if (se.state === "failed") return "FILM IT STOPPED"
        return "STOPPED · NOTHING KEPT"
    }
    readonly property string renderLine: {
        var j = se && se.job
        if (!j) return ""
        if (j.short) return "rendered"
        if (j.state === "failed") return "render failed: " + (j.error || j.note || "see TAKES")
        if (j.state === "running") return "rendering " + Math.round((j.progress || 0) * 100) + " %"
        if (j.state === "paused") return "render paused while the rig plays"
        return "render queued · it starts once the rig is closed"
    }

    component Btn: Rectangle {
        id: btn
        property string text
        property color hue: panel.c.accent
        property bool primary: false
        property bool enabledB: true
        property real size: 13
        signal hit()
        implicitWidth: label.implicitWidth + 26 * panel.u
        implicitHeight: label.implicitHeight + 14 * panel.u
        radius: 8 * panel.u
        opacity: enabledB ? 1 : 0.4
        color: primary ? Qt.alpha(hue, area.containsMouse ? 0.38 : 0.24) : area.containsMouse ? panel.c.lighter_background : "transparent"
        border.width: Math.max(1, panel.u)
        border.color: primary ? hue : panel.c.selection
        Text { id: label; anchors.centerIn: parent; text: btn.text; color: btn.primary ? panel.c.bright_foreground : panel.c.foreground
               font { family: panel.fontFamily; pixelSize: btn.size * panel.u; bold: true; letterSpacing: 0.8 * panel.u } }
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: if (btn.enabledB) btn.hit() }
    }

    Rectangle {
        id: modal
        anchors.centerIn: parent
        width: Math.min(parent.width - 30 * panel.u, 1100 * panel.u)
        height: parent.height - 40 * panel.u
        radius: 16 * panel.u
        color: panel.c.background
        border.width: Math.max(1, 2 * panel.u)
        border.color: panel.c.red
        MouseArea { anchors.fill: parent }

        ColumnLayout {
            anchors { fill: parent; margins: 22 * panel.u }
            spacing: 12 * panel.u

            RowLayout {  // the header
                Layout.fillWidth: true
                spacing: 12 * panel.u
                Text { text: "● FILM IT"; color: panel.c.red
                       font { family: panel.fontFamily; pixelSize: 22 * panel.u; bold: true; letterSpacing: 3 * panel.u } }
                Text { Layout.fillWidth: true; elide: Text.ElideRight; text: panel.st.name || ""; color: panel.c.bright_foreground
                       font { family: panel.fontFamily; pixelSize: 18 * panel.u; bold: true } }
                Btn { text: "✕"; onHit: panel.close() }
            }

            Flow {  // the song's Sections (the pipeline opens on a song)
                Layout.fillWidth: true
                visible: !panel.sessionView && (panel.st.sections || []).length > 1
                spacing: 6 * panel.u
                Repeater {
                    model: panel.st.sections || []
                    Btn { required property var modelData
                          text: modelData.name.toUpperCase() + " · " + panel.secs(modelData.seconds) + (modelData.keeper ? " · ★" : "")
                          primary: panel.st.section === modelData.id; hue: panel.c.red; onHit: filming.choose(modelData.id) }
                }
            }

            // ---------------------------------------------------------- the pre-flight
            RowLayout {
                visible: !panel.sessionView
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 18 * panel.u

                // every camera's frame, framed as the Short shows it: eyeball it before filming
                Item {
                    id: thumbs
                    visible: panel.cams.length > 0
                    Layout.fillHeight: true
                    readonly property real th: Math.min(height - 30 * panel.u, 330 * panel.u)
                    readonly property int perRow: panel.cams.length > 2 && th * 9 / 16 * 3 > 560 * panel.u ? 2 : panel.cams.length
                    readonly property real cellH: perRow < panel.cams.length ? (height - 60 * panel.u) / 2 : th
                    Layout.preferredWidth: perRow * (cellH * 9 / 16 + 10 * panel.u)
                    Flow {
                        anchors.fill: parent
                        spacing: 10 * panel.u
                        Repeater {
                            model: panel.cams
                            Column {
                                required property var modelData
                                spacing: 4 * panel.u
                                Rectangle {
                                    width: thumbs.cellH * 9 / 16; height: thumbs.cellH
                                    radius: 8 * panel.u
                                    color: "black"
                                    border.width: Math.max(1, 2 * panel.u)
                                    border.color: panel.hue(modelData.level)
                                    Image { anchors.fill: parent; anchors.margins: 2 * panel.u; source: modelData.thumb || ""; cache: false
                                            fillMode: Image.PreserveAspectCrop; visible: status === Image.Ready }
                                    Text { anchors.centerIn: parent; width: parent.width - 12 * panel.u; visible: !modelData.thumb
                                           horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap
                                           text: "NO PICTURE"; color: panel.c.red; font { family: panel.fontFamily; pixelSize: 12 * panel.u; bold: true } }
                                }
                                Text { width: thumbs.cellH * 9 / 16; elide: Text.ElideRight; text: modelData.angle.toUpperCase()
                                       color: panel.hue(modelData.level); font { family: panel.fontFamily; pixelSize: 12 * panel.u; bold: true; letterSpacing: 1 * panel.u } }
                            }
                        }
                    }
                }

                Scroller {  // the checks: a short window scrolls them, never cuts them off
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    u: panel.u; barColor: panel.c.red
                    contentHeight: list.implicitHeight
                    Column {
                        id: list
                        width: parent.width
                        spacing: 8 * panel.u
                        Repeater {
                            model: panel.checks
                            Rectangle {
                                required property var modelData
                                width: list.width
                                height: row.implicitHeight + 14 * panel.u
                                radius: 8 * panel.u
                                color: modelData.level === "ok" ? "transparent" : Qt.alpha(panel.hue(modelData.level), 0.10)
                                border.width: Math.max(1, panel.u)
                                border.color: modelData.level === "ok" ? panel.c.selection : panel.hue(modelData.level)
                                RowLayout {
                                    id: row
                                    anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: 10 * panel.u; rightMargin: 10 * panel.u }
                                    spacing: 10 * panel.u
                                    Rectangle {
                                        Layout.alignment: Qt.AlignTop
                                        width: 22 * panel.u; height: width; radius: width / 2
                                        color: panel.hue(modelData.level)
                                        Text { anchors.centerIn: parent; text: panel.mark(modelData.level); color: panel.c.darker_background
                                               font { family: panel.fontFamily; pixelSize: 13 * panel.u; bold: true } }
                                    }
                                    Text { Layout.alignment: Qt.AlignTop; Layout.preferredWidth: 165 * panel.u; text: modelData.label.toUpperCase()
                                           elide: Text.ElideRight; color: panel.c.bright_foreground
                                           font { family: panel.fontFamily; pixelSize: 12 * panel.u; bold: true; letterSpacing: 1 * panel.u } }
                                    Column {
                                        Layout.fillWidth: true
                                        spacing: 2 * panel.u
                                        Text { width: parent.width; wrapMode: Text.Wrap; text: modelData.detail; color: panel.c.foreground
                                               font { family: panel.fontFamily; pixelSize: 13 * panel.u } }
                                        Text { width: parent.width; wrapMode: Text.Wrap; visible: modelData.level !== "ok" && !!modelData.fix
                                               text: "→ " + modelData.fix; color: panel.hue(modelData.level)
                                               font { family: panel.fontFamily; pixelSize: 12 * panel.u } }
                                    }
                                }
                            }
                        }
                        Text { visible: panel.checks.length === 0; width: list.width; wrapMode: Text.Wrap
                               text: panel.st.message || "Checking the cameras, the rig, the disk, the tuning…"; color: panel.c.dark_foreground
                               font { family: panel.fontFamily; pixelSize: 14 * panel.u } }
                    }
                }
            }

            // ---------------------------------------------------------- the session
            ColumnLayout {
                visible: panel.sessionView
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 14 * panel.u

                Text { Layout.fillWidth: true; wrapMode: Text.Wrap; text: panel.headline
                       color: panel.se && panel.se.state === "done" ? panel.c.green : panel.se && (panel.se.state === "recording") ? panel.c.red : panel.c.bright_foreground
                       font { family: panel.fontFamily; pixelSize: 30 * panel.u; bold: true; letterSpacing: 1.5 * panel.u } }
                Text { Layout.fillWidth: true; wrapMode: Text.Wrap; visible: text !== ""
                       text: panel.se && panel.se.state === "done" ? panel.renderLine + (panel.st.handoff_in !== null && panel.st.handoff_in !== undefined ? " · opening TAKES in " + panel.st.handoff_in + " s" : "")
                             : panel.se ? panel.se.message || "" : ""
                       color: panel.c.foreground; font { family: panel.fontFamily; pixelSize: 16 * panel.u } }

                RowLayout {  // the Takes as they come in
                    Layout.fillWidth: true
                    Layout.fillHeight: false
                    Layout.preferredHeight: 190 * panel.u
                    spacing: 12 * panel.u
                    Repeater {
                        model: panel.se ? panel.se.of : 0
                        Rectangle {
                            required property int index
                            readonly property var t: index < panel.takeList.length ? panel.takeList[index] : null
                            readonly property bool keeper: !!t && !!panel.se.keeper && panel.se.keeper.n === t.n
                            readonly property bool now: !!t && t.state === "recording"
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            radius: 12 * panel.u
                            color: keeper ? Qt.alpha(panel.c.green, 0.14) : now ? Qt.alpha(panel.c.red, 0.12) : panel.c.darker_background
                            border.width: Math.max(1, (keeper || now ? 2 : 1) * panel.u)
                            border.color: keeper ? panel.c.green : now ? panel.c.red : panel.c.selection
                            Column {
                                anchors { fill: parent; margins: 14 * panel.u }
                                spacing: 6 * panel.u
                                Text { text: (parent.parent.keeper ? "★ " : "") + "TAKE " + (index + 1)
                                       color: parent.parent.keeper ? panel.c.green : panel.c.dark_foreground
                                       font { family: panel.fontFamily; pixelSize: 14 * panel.u; bold: true; letterSpacing: 1.5 * panel.u } }
                                Text {
                                    readonly property var t: parent.parent.t
                                    text: !t ? "—" : t.state === "recording" ? "● REC" : t.score !== null && t.score !== undefined ? Math.round(t.score)
                                          : t.state === "done" ? "…" : t.state === "stopped" ? "STOPPED" : t.state === "failed" ? "FAILED" : "—"
                                    color: !t ? panel.c.muted : t.state === "recording" ? panel.c.red : t.clean ? panel.c.green : panel.c.bright_foreground
                                    font { family: panel.fontFamily; pixelSize: (t && t.score !== null && t.score !== undefined ? 54 : 26) * panel.u; bold: true }
                                }
                                Text {
                                    readonly property var t: parent.parent.t
                                    width: parent.width; wrapMode: Text.Wrap
                                    text: !t ? "waiting" : t.state === "recording" ? "playing to the end of the Section"
                                          : t.state === "stopped" ? "stopped before the end: never the keeper"
                                          : t.state === "done" ? (t.clean ? "clean" : t.score !== null && t.score !== undefined ? "not clean" : "scoring…")
                                            + (t.within_25ms !== null && t.within_25ms !== undefined ? " · " + Math.round(t.within_25ms * 100) + " % within 25 ms" : "")
                                            + (t.dropped && t.dropped.length ? " · " + t.dropped.join(", ") + " dropped" : "")
                                          : t.state
                                    color: t && t.clean ? panel.c.green : panel.c.dark_foreground
                                    font { family: panel.fontFamily; pixelSize: 13 * panel.u }
                                }
                            }
                        }
                    }
                }

                Text {
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    text: panel.active ? "Pedal: SW1 stops (the best whole Take so far is kept) · SW4 stops this Take, or starts the next now · SW5 discards a Take (it goes again)"
                          : panel.se && panel.se.state === "done" ? "The best whole Take is kept and its Short renders while the rig is closed. The other Takes are deleted once it has rendered, never before."
                          : "Nothing was deleted: every Take is in TAKES."
                    color: panel.c.dark_foreground
                    font { family: panel.fontFamily; pixelSize: 13 * panel.u }
                }
                Item { Layout.fillHeight: true }
            }

            // ---------------------------------------------------------- the footer: what to do now
            RowLayout {
                Layout.fillWidth: true
                spacing: 10 * panel.u
                Text {
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    maximumLineCount: 2
                    elide: Text.ElideRight
                    visible: !panel.sessionView
                    text: panel.st.message ? panel.st.message
                          : panel.st.checking && panel.checks.length === 0 ? "Checking…"
                          : (panel.v.line || "") + (panel.v.can_start ? " · START, or SW4 on the pedal (bank 9)" : "")
                    color: panel.v.worst === "fail" ? panel.c.red : panel.v.worst === "warn" ? panel.c.yellow : panel.c.green
                    font { family: panel.fontFamily; pixelSize: 14 * panel.u; bold: true }
                }
                Item { visible: panel.sessionView; Layout.fillWidth: true }
                Btn { visible: !panel.sessionView; text: panel.st.checking ? "CHECKING…" : "CHECK AGAIN"; enabledB: !panel.st.checking
                      onHit: filming.check() }
                Btn { visible: !panel.sessionView; text: "● START  (SW4)"; size: 16; primary: true; hue: panel.c.red
                      enabledB: !!panel.v.can_start && !panel.st.checking; onHit: filming.start() }
                Btn { visible: panel.active && !!panel.se && panel.se.state === "between"; text: "NEXT TAKE NOW  (SW4)"; hue: panel.c.cyan; onHit: filming.next() }
                Btn { visible: panel.active; text: "■ STOP  (SW1)"; size: 16; primary: true; hue: panel.c.red; onHit: filming.stop() }
                Btn { visible: panel.sessionView && !!panel.se && panel.se.state === "done"; text: "OPEN IN TAKES ▸"; size: 16; primary: true
                      hue: panel.c.green; onHit: filming.handoff() }
                Btn { visible: panel.sessionView && !panel.active; text: "FILM AGAIN"; onHit: filming.filmSection(panel.st.section) }
            }
        }
    }
}
