import QtQuick
import QtQuick.Layouts

// SW10: the board becomes a tuner. The note, a needle over ±50 cents, a strobe that stands still
// when the string is in tune, and every string of the plugged-in guitar with the one you're
// playing lit (tuner.py reads the dry input to a tenth of a cent). The rig is muted meanwhile.
//
// On the responsive primitives (D93, qml/README-UI.md): a full-window view in Ui's tokens. The
// note takes whatever height is left, so a short tile keeps the needle, strobe and strings and
// only the letter shrinks; a narrow one drops the header's hint and the "string N" readout (the
// lit string card says it).
Rectangle {
    id: view
    required property var t       // rig.tunerState
    property int pitchSt: 0      // the rig's shift, in semitones (Main.qml's, with the presses still settling)
    property string pitchWords: "off"
    signal pitchStep(int step)
    // Not a panel with a Close: SW10, T or ▶ PLAY take it back to playing (the board's own key,
    // shown on the button), so the audit's "no Close on screen" doesn't apply here.
    property var audit: ["no-close"]

    readonly property bool pitched: !!t && !!t.pitched
    readonly property real cents: pitched ? t.cents : 0
    readonly property real absC: Math.abs(cents)
    readonly property color hue: !pitched ? Ui.c.muted
                                : absC <= 2 ? Ui.c.green
                                : absC <= 10 ? Ui.c.yellow
                                : Ui.c.red
    color: Ui.c.background

    // the tuner reading feeds a smoothed needle position
    property real needle: pitched ? Math.max(-50, Math.min(50, cents)) : 0
    Behavior on needle { SmoothedAnimation { velocity: 220; easing.type: Easing.OutQuad } }

    // the strobe: stripes drift right when sharp, left when flat, and stand still in tune
    property real phase: 0
    FrameAnimation {
        running: view.visible && view.pitched
        onTriggered: view.phase = (view.phase + view.cents * 0.9 * frameTime) % 1
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: Ui.margin
        spacing: Ui.short ? Ui.gapS : Ui.gapL

        // ---------------------------------------------------------------- header
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.gapM
            Rectangle {
                implicitWidth: Ui.dp(12); implicitHeight: implicitWidth; radius: width / 2
                color: Ui.c.red
                SequentialAnimation on opacity {
                    loops: Animation.Infinite; running: view.visible
                    NumberAnimation { to: 0.25; duration: 900; easing.type: Easing.InOutSine }
                    NumberAnimation { to: 1; duration: 900; easing.type: Easing.InOutSine }
                }
            }
            UiText {
                role: "title"
                text: "TUNER"
                font.letterSpacing: 3 * Ui.scale
            }
            UiText {
                Layout.fillWidth: true
                role: "body"
                color: Ui.c.dark_foreground
                text: Ui.narrow ? "rig muted" : "rig muted" + (view.t && view.t.guitar ? " · " + view.t.guitar : "") + " · SW10 or T to play"
            }
            UiButton {  // back to playing (the same as SW10)
                text: "▶ PLAY"
                hint: Ui.narrow ? "" : "T"
                tone: "good"
                primary: true
                onClicked: rig.toggleTuner()
            }
            // A4 reference: − 440 Hz +
            UiButton { text: "−"; size: "s"; Accessible.name: "A4 down"; onClicked: rig.setA4((view.t && view.t.a4 ? view.t.a4 : 440) - 1) }
            UiText {
                role: "body"
                text: (Ui.narrow ? "" : "A4 = ") + (view.t && view.t.a4 ? view.t.a4.toFixed(0) : "440") + " Hz"
            }
            UiButton { text: "+"; size: "s"; Accessible.name: "A4 up"; onClicked: rig.setA4((view.t && view.t.a4 ? view.t.a4 : 440) + 1) }
        }

        // ---------------------------------------------------------------- the note
        Item {
            id: noteBox
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: Ui.dp(70)
            readonly property real big: Math.max(Ui.dp(40), Math.min((height - readouts.height) * 0.7, Ui.dp(Ui.portrait ? 320 : 230)))

            Rectangle {  // in tune and held: a soft ring behind the note
                anchors.centerIn: noteRow
                width: noteBox.big * 1.18; height: width; radius: width / 2
                color: Qt.alpha(Ui.c.green, 0.08)
                border.width: Math.max(2, Ui.dp(4))
                border.color: Ui.c.green
                opacity: view.pitched && view.t.held ? 0.7 : 0
                scale: view.pitched && view.t.held ? 1 : 0.8
                Behavior on opacity { NumberAnimation { duration: 220 } }
                Behavior on scale { NumberAnimation { duration: 340; easing.type: Easing.OutBack } }
            }
            Row {
                id: noteRow
                anchors { horizontalCenter: parent.horizontalCenter; verticalCenter: parent.verticalCenter; verticalCenterOffset: -readouts.height / 2 }
                spacing: Ui.gapS
                Text {
                    id: letter
                    // read from the floor, meters away: on a big screen the note is meant to be huge
                    property var audit: ["font-large"]
                    text: view.pitched ? view.t.note.charAt(0) : "–"
                    color: view.pitched ? (view.t.live ? view.hue : Qt.darker(view.hue, 1.6)) : Ui.c.muted
                    font { family: Ui.font; pixelSize: noteBox.big; bold: true }
                    Behavior on color { ColorAnimation { duration: 140 } }
                }
                Column {
                    anchors.verticalCenter: letter.verticalCenter
                    Text {
                        text: view.pitched && view.t.note.length > 1 ? "♯" : " "
                        color: letter.color
                        font { family: Ui.font; pixelSize: Math.max(Ui.minFont, noteBox.big * 0.36); bold: true }
                    }
                    Text {
                        text: view.pitched ? view.t.octave : ""
                        color: Ui.c.dark_foreground
                        font { family: Ui.font; pixelSize: Math.max(Ui.minFont, noteBox.big * 0.24); bold: true }
                    }
                }
            }
            Row {
                id: readouts
                anchors { horizontalCenter: parent.horizontalCenter; top: noteRow.bottom; topMargin: Math.max(Ui.gapXs, noteBox.big * 0.06) }
                spacing: Ui.gapXl
                Text {
                    anchors.baseline: hzText.baseline
                    text: view.pitched ? (view.cents >= 0 ? "+" : "−") + Math.abs(view.cents).toFixed(1) + " ¢" : "play a string"
                    color: view.pitched ? view.hue : Ui.c.dark_foreground
                    font { family: Ui.font; pixelSize: Ui.short ? Ui.px(28) : Ui.px(38); bold: view.pitched }
                }
                Text {
                    id: hzText
                    visible: view.pitched
                    text: view.pitched ? view.t.hz.toFixed(2) + " Hz" : ""
                    color: Ui.c.dark_foreground
                    font { family: Ui.font; pixelSize: Ui.title }
                }
                Text {
                    anchors.baseline: hzText.baseline
                    visible: !Ui.narrow && view.pitched && view.t.string >= 0
                    text: view.pitched && view.t.string >= 0 ? "string " + (view.t.strings.length - view.t.string) : ""
                    color: Ui.c.dark_foreground
                    font { family: Ui.font; pixelSize: Ui.title }
                }
                Text {
                    anchors.baseline: hzText.baseline
                    visible: view.pitched && view.t.held
                    text: "✓ IN TUNE"
                    color: Ui.c.green
                    font { family: Ui.font; pixelSize: Ui.title; bold: true; letterSpacing: Ui.tracking }
                }
            }
        }

        // ---------------------------------------------------------------- needle scale
        Item {
            id: meter
            Layout.fillWidth: true
            Layout.preferredHeight: tickH + Ui.gapXs + Ui.caption * 1.4
            readonly property real tickH: Ui.short ? Ui.dp(34) : Ui.dp(44)
            readonly property real mid: width / 2
            readonly property real side: Ui.dp(24)           // room at each end for the ±50 labels
            readonly property real px: (width - 2 * side) / 100  // per cent
            Rectangle {  // the green zone, ±2 cents
                x: meter.mid - 2 * meter.px; width: 4 * meter.px; height: meter.tickH * 0.9
                radius: Ui.radiusS / 2
                color: Qt.alpha(Ui.c.green, view.pitched && view.absC <= 2 ? 0.45 : 0.18)
            }
            Repeater {
                model: 21  // a tick every 5 cents
                Item {
                    readonly property int cv: -50 + index * 5
                    x: meter.mid + cv * meter.px
                    Rectangle {
                        x: -width / 2
                        width: Math.max(1, (cv % 10 === 0 ? 2 : 1) * Ui.scale)
                        height: meter.tickH * (cv === 0 ? 1 : cv % 10 === 0 ? 0.64 : 0.36)
                        y: (meter.tickH - height) / 2
                        color: cv === 0 ? Ui.c.bright_foreground : Ui.c.muted
                    }
                    Text {
                        // every 10 cents; on a narrow window every 20 (and 0), so the labels never touch
                        visible: cv % 10 === 0 && (!Ui.narrow || cv % 20 === 0 || cv === 0 || Math.abs(cv) === 50)
                        anchors.horizontalCenter: parent.left
                        y: meter.tickH + Ui.gapXs
                        text: cv === 0 ? "0" : (cv > 0 ? "+" + cv : "−" + (-cv))
                        color: Ui.c.dark_foreground
                        font { family: Ui.font; pixelSize: Ui.caption }
                    }
                }
            }
            UiText { anchors { left: parent.left; top: parent.top } role: "caption"; text: "♭ flat"; visible: !Ui.narrow }
            UiText { anchors { right: parent.right; top: parent.top } role: "caption"; text: "sharp ♯"; visible: !Ui.narrow }
            Rectangle {  // the needle
                x: meter.mid + view.needle * meter.px - width / 2
                y: -Ui.dp(6)
                width: Math.max(4, Ui.dp(6)); height: meter.tickH + Ui.dp(12); radius: width / 2
                color: view.hue
                opacity: view.pitched ? (view.t.live ? 1 : 0.45) : 0.25
                Rectangle {
                    anchors.centerIn: parent
                    width: parent.width * 3.2; height: parent.height * 1.1; radius: width / 2
                    color: Qt.rgba(view.hue.r, view.hue.g, view.hue.b, 0.18)
                    z: -1
                }
            }
        }

        // ---------------------------------------------------------------- strobe
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: Ui.short ? Ui.dp(22) : Ui.dp(34)
            radius: Ui.radiusS
            color: Ui.c.darker_background
            clip: true
            border.width: Ui.line
            border.color: view.pitched && view.absC <= 2 ? Ui.c.green : Ui.c.selection
            readonly property real stripe: Ui.dp(36)
            Repeater {
                model: Math.ceil(parent.width / parent.stripe) + 2
                Rectangle {
                    x: (index - 1 + view.phase) * parent.stripe
                    width: parent.stripe / 2; height: parent.height
                    color: view.hue
                    opacity: view.pitched ? (view.absC <= 2 ? 0.75 : 0.45) : 0.08
                }
            }
        }

        // ---------------------------------------------------------------- the rig's pitch shift (D115): the strings stay
        // in the guitar's own tuning (the tuner hears them before the shift), the rig plays them lower or higher
        RowLayout {
            objectName: "tunerPitch"
            Layout.fillWidth: true
            spacing: Ui.gapS
            UiText { visible: !Ui.narrow; role: "label"; elide: Text.ElideNone; text: "PITCH SHIFT" }
            UiButton { objectName: "tunerPitchDown"; text: "−"; size: Ui.short ? "s" : "m"; Accessible.name: "Pitch shift down a semitone"
                       onClicked: view.pitchStep(-1) }
            UiChip { text: view.pitchWords.toUpperCase(); tone: view.pitchSt ? "warn" : "neutral"; filled: view.pitchSt !== 0 }
            UiButton { objectName: "tunerPitchUp"; text: "+"; size: Ui.short ? "s" : "m"; Accessible.name: "Pitch shift up a semitone"
                       onClicked: view.pitchStep(1) }
            UiText {
                Layout.fillWidth: true
                visible: Ui.width >= 900
                role: "body"
                text: view.pitchSt ? "tune your strings as usual: the rig does the shift" : "for a record tuned lower or higher"
            }
            Item { Layout.fillWidth: true; visible: Ui.width < 900 }
        }

        // ---------------------------------------------------------------- the strings
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.narrow ? Ui.gapXs : Ui.gapS
            Repeater {
                model: view.t && view.t.strings ? view.t.strings : []
                Rectangle {
                    id: card
                    required property var modelData
                    required property int index
                    readonly property bool near: !!modelData.near
                    readonly property color sh: near ? view.hue : modelData.tuned ? Ui.c.green : Ui.c.selection
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1  // seven equal cards
                    Layout.preferredHeight: Ui.short ? Ui.dp(58) : Ui.dp(86)
                    radius: Ui.radiusM
                    color: near ? Qt.rgba(view.hue.r, view.hue.g, view.hue.b, 0.16) : Ui.c.lighter_background
                    border.width: near ? Math.max(2, Ui.dp(3)) : Ui.line
                    border.color: sh
                    UiText {
                        anchors { left: parent.left; top: parent.top; margins: Ui.gapXs + Ui.line }
                        role: "caption"; font.bold: true
                        text: view.t.strings.length - card.index
                    }
                    UiText {
                        anchors { right: parent.right; top: parent.top; margins: Ui.gapXs + Ui.line }
                        visible: !!card.modelData.tuned
                        role: "caption"; tone: "good"; font.bold: true
                        text: "✓"
                    }
                    Column {
                        anchors { centerIn: parent; verticalCenterOffset: Ui.short ? Ui.dp(4) : 0 }
                        width: parent.width - 2 * Ui.gapXs
                        Text {
                            width: parent.width
                            horizontalAlignment: Text.AlignHCenter
                            text: card.modelData.name
                            color: card.near ? Ui.c.bright_foreground : Ui.c.foreground
                            font { family: Ui.font; pixelSize: Ui.short ? Ui.title : Ui.headline; bold: true }
                        }
                        Text {
                            width: parent.width
                            horizontalAlignment: Text.AlignHCenter
                            elide: Text.ElideRight
                            text: card.near && card.modelData.cents !== null ? (card.modelData.cents >= 0 ? "+" : "−") + Math.abs(card.modelData.cents).toFixed(1) + "¢"
                                  : card.modelData.hz.toFixed(1) + (Ui.narrow ? "" : " Hz")
                            color: card.near ? view.hue : Ui.c.dark_foreground
                            font { family: Ui.font; pixelSize: Ui.caption; bold: card.near }
                        }
                    }
                }
            }
        }

        // signal: how hard the string is reaching the tuner
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.gapM
            UiText { role: "label"; text: "INPUT" }
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: Math.max(4, Ui.dp(6))
                radius: height / 2
                color: Ui.c.selection
                Rectangle {
                    height: parent.height; radius: parent.radius
                    width: parent.width * Math.max(0, Math.min(1, ((view.t && view.t.level_db !== undefined ? view.t.level_db : -90) + 70) / 70))
                    color: Ui.c.accent
                    Behavior on width { NumberAnimation { duration: 60 } }
                }
            }
            UiText {
                visible: text !== ""
                Layout.maximumWidth: parent.width * 0.5
                role: "body"; tone: "orange"
                text: view.t && view.t.error ? "⚠ " + view.t.error : ""
            }
        }
    }
}
