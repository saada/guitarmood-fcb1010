import QtQuick
import QtQuick.Layouts

// SHORTS: the Section library (practice.py). Click a Section to practice it next, pick the song or
// its Backing (the guitar removed). On the pedal, bank 9: SW1 practice, SW2/SW3 speed, SW4 Take,
// SW5 = the next Section whenever no Take is waiting to be kept or discarded.
Rectangle {
    id: panel
    required property var c
    required property real u
    required property string fontFamily
    readonly property var s: rig.shorts
    readonly property var sections: s && s.sections ? s.sections : []
    readonly property string hear: s && s.hear ? s.hear : "song"
    signal close()
    signal openStudio()
    signal openCameras()
    signal openTakes()
    signal openNotes()

    color: Qt.alpha(c.darker_background, 0.92)
    MouseArea { anchors.fill: parent; onClicked: panel.close() }

    function secs(x) { return x >= 60 ? Math.floor(x / 60) + ":" + String(Math.round(x % 60)).padStart(2, "0") : Math.round(x) + " s" }

    component Btn: Rectangle {
        id: btn
        property string text
        property color hue: panel.c.accent
        property bool primary: false
        signal hit()
        implicitWidth: label.implicitWidth + 30 * panel.u
        implicitHeight: label.implicitHeight + 16 * panel.u
        radius: 8 * panel.u
        color: primary ? Qt.rgba(hue.r, hue.g, hue.b, area.containsMouse ? 0.38 : 0.24) : area.containsMouse ? panel.c.lighter_background : "transparent"
        border.width: Math.max(1, panel.u)
        border.color: hue
        Text { id: label; anchors.centerIn: parent; text: btn.text; color: btn.primary ? panel.c.bright_foreground : panel.c.foreground
               font { family: panel.fontFamily; pixelSize: 16 * panel.u; bold: true; letterSpacing: 1 * panel.u } }
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: btn.hit() }
    }

    Rectangle {
        anchors.centerIn: parent
        width: Math.min(parent.width - 40 * panel.u, 760 * panel.u)
        height: Math.min(parent.height - 40 * panel.u, col.implicitHeight + 48 * panel.u)
        radius: 16 * panel.u
        color: panel.c.background
        border.width: Math.max(1, 2 * panel.u)
        border.color: panel.c.cyan
        MouseArea { anchors.fill: parent }

        ColumnLayout {
            id: col
            anchors { fill: parent; margins: 24 * panel.u }
            spacing: 16 * panel.u

            RowLayout {
                Layout.fillWidth: true
                spacing: 12 * panel.u
                Text {
                    Layout.fillWidth: true
                    text: "SHORTS"
                    color: panel.c.cyan
                    font { family: panel.fontFamily; pixelSize: 22 * panel.u; bold: true; letterSpacing: 3 * panel.u }
                }
                Row {  // what Practice plays
                    spacing: 0
                    Repeater {
                        model: [["song", "SONG"], ["backing", "BACKING"]]
                        Rectangle {
                            readonly property bool on: panel.hear === modelData[0]
                            width: hearLabel.implicitWidth + 28 * panel.u
                            height: hearLabel.implicitHeight + 14 * panel.u
                            radius: 8 * panel.u
                            color: on ? Qt.alpha(panel.c.cyan, 0.28) : hearArea.containsMouse ? panel.c.lighter_background : "transparent"
                            border.width: Math.max(1, panel.u)
                            border.color: on ? panel.c.cyan : panel.c.selection
                            Text { id: hearLabel; anchors.centerIn: parent; text: modelData[1]
                                   color: parent.on ? panel.c.bright_foreground : panel.c.dark_foreground
                                   font { family: panel.fontFamily; pixelSize: 14 * panel.u; bold: true; letterSpacing: 1.5 * panel.u } }
                            MouseArea { id: hearArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                        onClicked: rig.shortsAction("hear", modelData[0]) }
                        }
                    }
                }
                Btn { text: "✕"; hue: panel.c.selection; onHit: panel.close() }
            }

            Text {
                Layout.fillWidth: true
                visible: panel.sections.length === 0
                wrapMode: Text.Wrap
                text: "No Sections saved yet: open the STUDIO to add a song and mark one."
                color: panel.c.dark_foreground
                font { family: panel.fontFamily; pixelSize: 15 * panel.u }
            }

            Column {
                Layout.fillWidth: true
                spacing: 6 * panel.u
                Repeater {
                    model: panel.sections
                    Rectangle {
                        readonly property bool current: modelData.id === panel.s.current
                        width: parent.width
                        height: rowText.implicitHeight + 18 * panel.u
                        radius: 8 * panel.u
                        color: current ? Qt.alpha(panel.c.cyan, 0.18) : rowArea.containsMouse ? panel.c.lighter_background : "transparent"
                        border.width: Math.max(1, panel.u)
                        border.color: current ? panel.c.cyan : panel.c.selection
                        RowLayout {
                            id: rowText
                            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: 14 * panel.u }
                            spacing: 12 * panel.u
                            Text { text: (index + 1); color: panel.c.muted; font { family: panel.fontFamily; pixelSize: 15 * panel.u; bold: true } }
                            Text {
                                Layout.fillWidth: true
                                text: modelData.name
                                elide: Text.ElideRight
                                color: current ? panel.c.bright_foreground : panel.c.foreground
                                font { family: panel.fontFamily; pixelSize: 17 * panel.u; bold: current }
                            }
                            Text {
                                visible: !modelData.backing
                                text: "no Backing yet"
                                color: panel.c.muted
                                font { family: panel.fontFamily; pixelSize: 13 * panel.u }
                            }
                            Text { text: panel.secs(modelData.seconds); color: panel.c.dark_foreground; font { family: panel.fontFamily; pixelSize: 15 * panel.u } }
                        }
                        MouseArea { id: rowArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                    onClicked: rig.shortsAction("select", modelData.id) }
                    }
                }
            }

            // ---------------------------------------------------------------- coaching (D59/D60)
            Rectangle {
                id: coachBox
                Layout.fillWidth: true
                visible: panel.sections.length > 0
                implicitHeight: coachCol.implicitHeight + 24 * panel.u
                radius: 10 * panel.u
                color: panel.c.darker_background
                border.width: Math.max(1, panel.u)
                border.color: panel.c.selection
                readonly property var co: panel.s && panel.s.coach ? panel.s.coach : ({})
                readonly property var bars: co.bars || []
                readonly property var passes: co.passes || []
                readonly property var last: passes.length ? passes[passes.length - 1] : null
                property int pick: -1  // the first bar tapped of a new loop

                // the last pass's hit share in the bar starting nearest t, or -1
                function hitAt(t) {
                    if (!last || !last.bars) return -1
                    var best = -1, d = 1e9
                    for (var i = 0; i < last.bars.length; i++) {
                        var e = Math.abs(last.bars[i].start - t)
                        if (e < d) { d = e; best = i }
                    }
                    return best >= 0 && d < 0.4 ? last.bars[best].hit : -1
                }

                ColumnLayout {
                    id: coachCol
                    anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12 * panel.u }
                    spacing: 10 * panel.u

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8 * panel.u
                        Text { text: "CLICK"; color: panel.c.muted; font { family: panel.fontFamily; pixelSize: 13 * panel.u; bold: true; letterSpacing: 1.5 * panel.u } }
                        Repeater {
                            model: [["off", "OFF"], ["count-in", "COUNT-IN"], ["on", "ON"]]
                            Btn { required property var modelData; text: modelData[1]; primary: coachBox.co.click === modelData[0]
                                  hue: panel.c.cyan; onHit: rig.shortsAction("click", modelData[0]) }
                        }
                        Item { width: 14 * panel.u }
                        Text { text: "TRAINER"; color: panel.c.muted; font { family: panel.fontFamily; pixelSize: 13 * panel.u; bold: true; letterSpacing: 1.5 * panel.u } }
                        Btn { text: coachBox.co.trainer ? "ON" : "OFF"; primary: !!coachBox.co.trainer; hue: panel.c.green
                              onHit: rig.shortsAction("trainer", coachBox.co.trainer ? "off" : "on") }
                        Text {
                            Layout.fillWidth: true
                            horizontalAlignment: Text.AlignRight
                            text: coachBox.co.speed ? Math.round(coachBox.co.speed * 100) + " %" : ""
                            color: panel.c.bright_foreground
                            font { family: panel.fontFamily; pixelSize: 22 * panel.u; bold: true }
                        }
                    }

                    // the bars: tap two to loop them; coloured by the last pass
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8 * panel.u
                        Text { text: "BARS"; color: panel.c.muted; font { family: panel.fontFamily; pixelSize: 13 * panel.u; bold: true; letterSpacing: 1.5 * panel.u } }
                        Flow {
                            Layout.fillWidth: true
                            spacing: 3 * panel.u
                            visible: coachBox.bars.length > 0
                            Repeater {
                                model: coachBox.bars
                                Rectangle {
                                    required property var modelData
                                    required property int index
                                    readonly property var lp: coachBox.co.loop
                                    readonly property bool inLoop: !!lp && index >= lp[0] && index <= lp[1]
                                    readonly property real hit: coachBox.hitAt(modelData)
                                    width: 30 * panel.u; height: 30 * panel.u
                                    radius: 5 * panel.u
                                    color: panel.c.background
                                    Rectangle {  // the last pass here: green = all hit, yellow = most, red = not
                                        anchors { fill: parent; margins: Math.max(1, panel.u) }
                                        radius: parent.radius
                                        visible: parent.hit >= 0
                                        opacity: 0.5
                                        color: parent.hit >= 0.85 ? panel.c.green : parent.hit >= 0.6 ? panel.c.yellow : panel.c.red
                                    }
                                    border.width: Math.max(1, (inLoop || coachBox.pick === index ? 2 : 1) * panel.u)
                                    border.color: coachBox.pick === index ? panel.c.yellow : inLoop ? panel.c.cyan : panel.c.selection
                                    Text { anchors.centerIn: parent; text: index + 1; color: panel.c.foreground
                                           font { family: panel.fontFamily; pixelSize: 12 * panel.u; bold: parent.inLoop } }
                                    MouseArea {
                                        anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                                        onClicked: {
                                            if (coachBox.pick < 0) { coachBox.pick = index; return }
                                            var a = Math.min(coachBox.pick, index), b = Math.max(coachBox.pick, index)
                                            coachBox.pick = -1
                                            rig.shortsAction("loop", a + "-" + b)
                                        }
                                    }
                                }
                            }
                        }
                        Text {
                            Layout.fillWidth: true
                            visible: coachBox.bars.length === 0
                            text: coachBox.co.grid ? "No bars found in this Section." : "The bars appear once the beat is found."
                            color: panel.c.dark_foreground
                            font { family: panel.fontFamily; pixelSize: 14 * panel.u }
                        }
                        Btn { visible: coachBox.bars.length === 0 && !coachBox.co.grid; text: "FIND BARS"; onHit: rig.shortsAction("grid", "") }
                        Btn { visible: !!coachBox.co.loop || coachBox.pick >= 0; text: "ALL"
                              onHit: { coachBox.pick = -1; rig.shortsAction("loop", "") } }
                    }

                    // progress: each pass's score, newest right; green = clean
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 12 * panel.u
                        visible: coachBox.passes.length > 0
                        Column {
                            spacing: 0
                            Text { text: coachBox.last ? Math.round(coachBox.last.score) : ""; color: coachBox.last && coachBox.last.clean ? panel.c.green : panel.c.bright_foreground
                                   font { family: panel.fontFamily; pixelSize: 34 * panel.u; bold: true } }
                            Text { text: coachBox.last ? (coachBox.last.clean ? "clean" : "last pass") + " · " + Math.round(coachBox.last.speed * 100) + " %" : ""
                                   color: panel.c.muted; font { family: panel.fontFamily; pixelSize: 12 * panel.u } }
                        }
                        Canvas {
                            id: spark
                            Layout.fillWidth: true
                            height: 56 * panel.u
                            property var points: coachBox.passes
                            onPointsChanged: requestPaint()
                            onWidthChanged: requestPaint()
                            onPaint: {
                                var g = getContext("2d"), w = width, h = height, d = points || []
                                g.reset()
                                if (!d.length) return
                                var x = function (i) { return d.length < 2 ? w / 2 : 6 + i * (w - 12) / (d.length - 1) }
                                var y = function (v) { return h - 4 - (h - 8) * Math.max(0, Math.min(100, v)) / 100 }
                                g.globalAlpha = 0.35
                                g.strokeStyle = panel.c.muted
                                g.lineWidth = 1
                                g.beginPath()
                                for (var i = 0; i < d.length; i++) {  // speed, as a step line
                                    var sy = y((d[i].speed - 0.5) * 200)
                                    if (i === 0) g.moveTo(x(i), sy); else { g.lineTo(x(i), y((d[i - 1].speed - 0.5) * 200)); g.lineTo(x(i), sy) }
                                }
                                g.stroke()
                                g.globalAlpha = 1
                                g.strokeStyle = panel.c.cyan
                                g.lineWidth = 2 * panel.u
                                g.beginPath()
                                for (i = 0; i < d.length; i++) { if (i === 0) g.moveTo(x(i), y(d[i].score)); else g.lineTo(x(i), y(d[i].score)) }
                                g.stroke()
                                for (i = 0; i < d.length; i++) {
                                    g.fillStyle = d[i].clean ? panel.c.green : panel.c.red
                                    g.beginPath(); g.arc(x(i), y(d[i].score), 3.5 * panel.u, 0, 2 * Math.PI); g.fill()
                                }
                            }
                        }
                    }
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 12 * panel.u
                Btn { text: "▶ PRACTICE  (SW1)"; primary: true; hue: panel.c.cyan; onHit: rig.shortsAction("practice", "") }
                Btn { text: "NEXT  (SW5)"; onHit: rig.shortsAction("next", "") }
                Btn { text: "STUDIO  (⇧S)"; hue: panel.c.yellow; onHit: panel.openStudio() }
                Btn { text: "NOTES"; hue: panel.c.cyan; onHit: panel.openNotes() }
                Btn { text: "TAKES"; hue: panel.c.magenta; onHit: panel.openTakes() }
                Btn { text: "CAMERAS"; hue: panel.c.yellow; onHit: panel.openCameras() }
                Text {
                    Layout.fillWidth: true
                    text: panel.s && panel.s.text ? panel.s.text : "Bank 9 on the pedal: SW2/SW3 change the speed."
                    elide: Text.ElideRight
                    color: panel.c.dark_foreground
                    font { family: panel.fontFamily; pixelSize: 14 * panel.u }
                }
            }
        }
    }
}
