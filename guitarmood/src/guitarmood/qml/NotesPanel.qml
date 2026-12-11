import QtQuick
import QtQuick.Layouts

// NOTES: the current Section's guitar part as a seven-string tab (B E A D G B E), transcribed from the
// record's guitar stem (notes.py, D61), with its bars and loop. While Practice plays, the tab scrolls
// under a fixed playhead at the player's own position, at any speed; otherwise drag it to read ahead.
Rectangle {
    id: panel
    required property var c
    required property real u
    required property string fontFamily
    readonly property var st: notesView ? notesView.state : ({})
    readonly property var sec: st.section || null
    readonly property var list: sec && sec.notes ? sec.notes : []
    readonly property real livePos: notesView ? notesView.pos : -1
    readonly property bool live: !!sec && livePos >= sec.from - 2 && livePos <= sec.to + 2
    property real manualT: sec ? sec.first_note - 0.5 : 0
    readonly property real viewT: live ? livePos : manualT
    property real zoom: 1.0
    readonly property real pps: 240 * u * zoom  // pixels per second of the Record
    readonly property var names: ["e", "B", "G", "D", "A", "E", "B"]
    readonly property var hues: [c.red, c.yellow, c.green, c.cyan, c.accent, c.magenta, c.foreground]
    // the weak spots (D71), in SHORTS' colours: a missed note is vermillion, a weak bar shaded by how much it misses
    readonly property var weakHues: ["#0072B2", "#56B4E9", "#E69F00", "#D55E00"]
    readonly property color missHue: weakHues[3]
    signal close()

    color: Qt.alpha(c.darker_background, 0.94)
    onSecChanged: if (sec) manualT = sec.first_note - 0.5
    MouseArea { anchors.fill: parent; onClicked: panel.close() }

    component Btn: Rectangle {
        id: btn
        property string text
        property bool on: false
        signal hit()
        implicitWidth: label.implicitWidth + 22 * panel.u
        implicitHeight: label.implicitHeight + 12 * panel.u
        radius: 7 * panel.u
        color: on ? Qt.alpha(panel.c.cyan, 0.24) : area.containsMouse ? panel.c.lighter_background : "transparent"
        border.width: Math.max(1, panel.u)
        border.color: on ? panel.c.cyan : panel.c.selection
        Text { id: label; anchors.centerIn: parent; text: btn.text; color: panel.c.foreground
               font { family: panel.fontFamily; pixelSize: 12 * panel.u; bold: true; letterSpacing: 0.8 * panel.u } }
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: btn.hit() }
    }

    Rectangle {
        anchors.centerIn: parent
        width: parent.width - 30 * panel.u
        height: Math.min(parent.height - 40 * panel.u, 520 * panel.u)
        radius: 16 * panel.u
        color: panel.c.background
        border.width: Math.max(1, 2 * panel.u)
        border.color: panel.c.cyan
        MouseArea { anchors.fill: parent }

        ColumnLayout {
            anchors { fill: parent; margins: 22 * panel.u }
            spacing: 12 * panel.u

            RowLayout {
                Layout.fillWidth: true
                spacing: 10 * panel.u
                Text { text: "NOTES"; color: panel.c.cyan
                       font { family: panel.fontFamily; pixelSize: 22 * panel.u; bold: true; letterSpacing: 3 * panel.u } }
                Text { text: panel.sec ? panel.sec.name : ""; color: panel.c.bright_foreground
                       Layout.fillWidth: true; Layout.maximumWidth: implicitWidth; elide: Text.ElideRight  // gives way in a narrow window
                       font { family: panel.fontFamily; pixelSize: 17 * panel.u; bold: true } }
                Text { visible: panel.live; text: "▶ " + Math.round((panel.sec ? panel.sec.speed : 0) * 100) + " %"; color: panel.c.green
                       font { family: panel.fontFamily; pixelSize: 14 * panel.u; bold: true } }
                Item { Layout.fillWidth: true }
                Btn { text: "ALL"; on: panel.st.part === "all"; onHit: notesView.setPart("all") }
                Btn { text: "TOP LINE"; on: panel.st.part === "top"; onHit: notesView.setPart("top") }
                Item { width: 10 * panel.u }
                Btn { text: "−"; onHit: panel.zoom = Math.max(0.35, panel.zoom / 1.4) }
                Btn { text: "+"; onHit: panel.zoom = Math.min(4, panel.zoom * 1.4) }
                Btn { text: "✕"; onHit: panel.close() }
            }

            Item {
                id: lane
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                readonly property real gap: height / 8
                readonly property real playX: width * 0.3
                function row(s) { return gap * s }  // string 1 (high e) at the top

                Repeater {  // the strings
                    model: 7
                    Rectangle { required property int index; x: 28 * panel.u; width: lane.width; height: Math.max(1, panel.u)
                                y: lane.row(index + 1); color: panel.c.selection }
                }

                Item {
                    id: strip
                    x: lane.playX - (panel.viewT - (panel.sec ? panel.sec.from : 0)) * panel.pps
                    width: panel.sec ? (panel.sec.to - panel.sec.from) * panel.pps : 0
                    height: lane.height
                    readonly property real t0: panel.sec ? panel.sec.from : 0
                    function at(t) { return (t - t0) * panel.pps }

                    Rectangle {  // the loop
                        visible: !!panel.sec && !!panel.sec.loop
                        x: visible ? strip.at(panel.sec.loop[0]) : 0
                        width: visible ? (panel.sec.loop[1] - panel.sec.loop[0]) * panel.pps : 0
                        height: lane.height
                        color: Qt.alpha(panel.c.cyan, 0.08)
                        border.width: Math.max(1, panel.u); border.color: Qt.alpha(panel.c.cyan, 0.4)
                    }
                    Repeater {  // the weakest bars (D71), shaded and ranked
                        model: panel.sec && panel.sec.weak ? panel.sec.weak : []
                        Rectangle {
                            required property var modelData
                            readonly property var bs: panel.sec.bars
                            readonly property real a: bs[modelData.bar] || 0
                            readonly property real b: modelData.bar + 1 < bs.length ? bs[modelData.bar + 1] : panel.sec.to
                            x: strip.at(a); width: (b - a) * panel.pps
                            y: lane.row(0.5); height: lane.row(7.5) - lane.row(0.5)
                            color: Qt.alpha(panel.weakHues[modelData.level], 0.12)
                            border.width: Math.max(1, panel.u); border.color: Qt.alpha(panel.weakHues[modelData.level], 0.5)
                            Text { anchors { left: parent.left; top: parent.top; leftMargin: 22 * panel.u; topMargin: 3 * panel.u }
                                   text: "WEAK " + modelData.rank; color: panel.weakHues[modelData.level]
                                   font { family: panel.fontFamily; pixelSize: 10 * panel.u; bold: true; letterSpacing: 1 * panel.u } }
                        }
                    }
                    Repeater {  // the notes missed in at least half of the last passes (D71), under the strings
                        model: panel.sec && panel.sec.marks ? panel.sec.marks : []
                        Text {
                            required property var modelData
                            x: strip.at(modelData) - width / 2
                            y: lane.row(7) + lane.gap * 0.15
                            text: "▲"; color: panel.missHue
                            font { pixelSize: Math.min(14 * panel.u, lane.gap * 0.6) }
                        }
                    }
                    Repeater {  // the bars
                        model: panel.sec ? panel.sec.bars : []
                        Item {
                            required property var modelData
                            required property int index
                            x: strip.at(modelData)
                            Rectangle { y: lane.row(1); width: Math.max(1, 2 * panel.u); height: lane.row(7) - lane.row(1); color: panel.c.muted; opacity: 0.6 }
                            Text { y: lane.row(1) - height - 4 * panel.u; x: 3 * panel.u; text: index + 1; color: panel.c.dark_foreground
                                   font { family: panel.fontFamily; pixelSize: 11 * panel.u } }
                        }
                    }
                    Repeater {  // the notes: how long each rings, and its fret on its string
                        model: panel.list
                        Item {
                            required property var modelData
                            readonly property bool sounding: panel.viewT >= modelData.t && panel.viewT <= modelData.t + modelData.d
                            readonly property bool played: panel.viewT > modelData.t + modelData.d
                            readonly property color hue: modelData.string > 0 ? panel.hues[modelData.string - 1] : panel.c.muted
                            visible: modelData.string > 0
                            x: strip.at(modelData.t)
                            y: lane.row(Math.max(1, modelData.string))
                            opacity: played ? 0.35 : 1
                            Rectangle { y: -3 * panel.u; width: Math.max(4 * panel.u, modelData.d * panel.pps); height: 6 * panel.u; radius: 3 * panel.u
                                        color: Qt.alpha(parent.hue, sounding ? 0.7 : 0.28) }
                            Rectangle {
                                anchors.verticalCenter: parent.top
                                x: -width / 2
                                width: Math.max(fret.implicitWidth + 6 * panel.u, height); height: Math.min(lane.gap * 0.62, 22 * panel.u)
                                radius: height / 2
                                color: sounding ? parent.hue : panel.c.background
                                border.width: Math.max(1, (modelData.missed ? 3 : 1.5) * panel.u)
                                border.color: modelData.missed ? panel.missHue : parent.hue
                                Text { id: fret; anchors.centerIn: parent; text: modelData.fret
                                       color: sounding ? panel.c.background : panel.c.bright_foreground
                                       font { family: panel.fontFamily; pixelSize: Math.min(13 * panel.u, lane.gap * 0.4); bold: true } }
                            }
                        }
                    }
                }

                Rectangle {  // the string names, over the scrolling strip
                    width: 28 * panel.u; height: lane.height; color: panel.c.background
                    Repeater {
                        model: 7
                        Text { required property int index; y: lane.row(index + 1) - height / 2; x: 6 * panel.u; text: panel.names[index]
                               color: panel.c.dark_foreground; font { family: panel.fontFamily; pixelSize: 14 * panel.u; bold: true } }
                    }
                }
                Rectangle { x: lane.playX; width: Math.max(2, 2 * panel.u); height: lane.height; color: panel.live ? panel.c.green : panel.c.yellow }

                MouseArea {  // read ahead: drag or scroll the tab while Practice isn't playing
                    anchors.fill: parent
                    enabled: !panel.live
                    property real lastX: 0
                    cursorShape: Qt.OpenHandCursor
                    onPressed: (m) => lastX = m.x
                    onPositionChanged: (m) => { panel.manualT -= (m.x - lastX) / panel.pps; lastX = m.x }
                    onWheel: (w) => panel.manualT += (w.angleDelta.y !== 0 ? -w.angleDelta.y : w.angleDelta.x) / 120 * 0.5
                }

                Text {
                    anchors.centerIn: parent
                    width: parent.width * 0.7
                    visible: panel.list.length === 0
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.Wrap
                    text: panel.st.status || "No notes here"
                    color: panel.c.dark_foreground
                    font { family: panel.fontFamily; pixelSize: 15 * panel.u }
                }
            }

            Text {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: (panel.list.length && panel.st.status ? panel.st.status + " · " : "")
                      + (panel.sec && panel.sec.marks && panel.sec.marks.length
                         ? "▲ and a thick ring: a note you missed in at least half of your last " + panel.sec.weak_passes + " passes; WEAK 1–3: your weakest bars (SHORTS → DRILL WEAK SPOTS). " : "")
                      + (panel.live ? "Following Practice. " : "SW1 in bank 9 plays it; drag to read ahead. ")
                      + "Transcribed from the record's guitar stem with a suggested fingering, not the record's tab: keyboards Demucs left in the stem show up as notes."
                color: panel.c.dark_foreground
                font { family: panel.fontFamily; pixelSize: 12 * panel.u }
            }
        }
    }
}
