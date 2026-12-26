import QtQuick
import QtQuick.Layouts

// SW10: the board becomes a tuner, read from 2 m with both hands on the guitar. The note, which way to turn the peg
// ("Tune up", "Tune down", "Hold it", "In tune"), a needle over ±50 cents carrying its number, a strobe that stands
// still when the string is right, and every string of the plugged-in guitar, ticked off as it's held in tune
// (tuner.py reads the dry input to a tenth of a cent). The rig is muted meanwhile.
//
// The needle, the number, the words and the colours are the newest reading, in the frame it arrives: nothing between the
// string and the eye is eased (D112 cut that path to 77 ms). Motion is only for what a reading decided: a string ticked off
// gets sparks and its check, the last one all of them (D119).
//
// On the responsive primitives (D93, qml/README-UI.md): a full-window view in Ui's tokens. The note takes whatever
// height is left, so a short tile keeps the needle and the strings and only the letter shrinks.
Rectangle {
    id: view
    objectName: "tunerView"
    required property var t       // rig.tunerState
    property int pitchSt: 0      // the rig's shift, in semitones (Main.qml's, with the presses still settling)
    property string pitchWords: "off"
    signal pitchStep(int step)
    // Not a panel with a Close: SW10, T or Play take it back to playing (the board's own key,
    // shown on the button), so the audit's "no Close on screen" doesn't apply here.
    property var audit: ["no-close"]

    readonly property bool pitched: !!t && !!t.pitched
    readonly property bool held: pitched && !!t.held
    readonly property real cents: pitched ? t.cents : 0
    readonly property real absC: Math.abs(cents)
    readonly property bool close: pitched && absC <= 2      // tuner.IN_TUNE_CENTS
    readonly property color hue: !pitched ? Ui.c.muted : close ? Ui.c.green : absC <= 10 ? Ui.c.yellow : Ui.c.red
    readonly property real needle: Math.max(-50, Math.min(50, cents))   // the reading itself: never eased
    readonly property real a4: t && t.a4 ? t.a4 : 440
    color: Ui.c.background

    // ---------------------------------------------------------------- the strings, and the moment one is done
    readonly property var strings: t && t.strings ? t.strings : []
    readonly property int stringCount: strings.length
    readonly property int tunedCount: strings.filter(s => s.tuned).length
    readonly property bool allDone: stringCount > 0 && tunedCount === stringCount
    readonly property int nextUp: {  // the one to play next: the first not done after the last played, low to high
        const n = stringCount
        if (tunedCount === 0 || allDone) return -1
        for (let k = 0; k < n; k++) {
            const i = (lastNear + 1 + k) % n
            if (!strings[i].tuned) return i
        }
        return -1
    }
    property int lastNear: -1
    onStringsChanged: { const i = strings.findIndex(s => s.near); if (i >= 0 && i !== lastNear) lastNear = i }
    property int tunedSeen: 0
    signal ticked(int count)
    onTunedCountChanged: {
        if (tunedCount > tunedSeen && visible) celebrate()
        tunedSeen = tunedCount
    }
    function celebrate() {
        ticked(tunedCount)
        const p = letter.mapToItem(view, letter.width / 2, letter.height / 2)
        sparks.burst(p.x, p.y, Ui.c.green, allDone ? 40 : 18)
        if (!allDone) return
        for (let i = 0; i < cards.count; i++) {
            const card = cards.itemAt(i), q = card.mapToItem(view, card.width / 2, 0)
            sparks.burst(q.x, q.y, Ui.c.green, 8)
        }
    }
    readonly property string says: held ? (allDone ? "All in tune" : "In tune")
                                 : close ? "Hold it"
                                 : pitched ? (cents < 0 ? "Tune up" : "Tune down")
                                 : allDone ? "All in tune"
                                 : nextUp >= 0 ? "Now string " + (stringCount - nextUp) + ", " + strings[nextUp].name : "Play a string"

    FxBackdrop { anchors.fill: parent; hue: view.held || view.allDone ? Ui.c.green : Ui.c.accent; energy: view.held || view.allDone ? 1 : 0.2 }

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
            UiText { role: "title"; text: "Tuner" }
            UiText {
                Layout.fillWidth: true
                role: "body"
                tone: view.t && view.t.error ? "orange" : ""
                text: view.t && view.t.error ? view.t.error : "The rig is muted"
            }
            UiButton {  // back to playing (the same as SW10)
                text: "Play"
                hint: Ui.narrow ? "" : "T"
                tone: "good"
                primary: true
                onClicked: rig.toggleTuner()
            }
        }

        // ---------------------------------------------------------------- the note, and which way to turn
        Item {
            id: noteBox
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: Ui.dp(96)
            readonly property int wordPx: Math.round(Math.max(Ui.title, Math.min(Ui.stage, height * 0.24)))
            readonly property real big: Math.max(Ui.dp(40), Math.min((height - words.height) * 0.76, Ui.dp(Ui.portrait ? 360 : 300)))

            Rectangle {  // held in tune: it closes round the note
                id: halo
                anchors { horizontalCenter: noteRow.horizontalCenter; verticalCenter: noteRow.verticalCenter }
                width: Math.min(noteBox.big * 1.26, noteBox.height - words.height); height: width; radius: width / 2
                color: Qt.alpha(Ui.c.green, 0.1)
                border.width: Math.max(2, Ui.dp(4))
                border.color: Ui.c.green
                opacity: view.held ? 1 : 0
                scale: view.held ? 1 : 1.25
                Behavior on opacity { enabled: Fx.on; NumberAnimation { duration: Fx.quick } }
                Behavior on scale { enabled: Fx.on; NumberAnimation { duration: Fx.swap; easing.type: Fx.pop } }
            }
            Row {
                id: noteRow
                anchors { horizontalCenter: parent.horizontalCenter; verticalCenter: parent.verticalCenter; verticalCenterOffset: -words.height / 2 }
                Text {
                    id: letter
                    objectName: "tunerNote"
                    // read from the floor, meters away: on a big screen the note is meant to be huge
                    property var audit: ["font-large"]
                    text: view.pitched ? view.t.note.charAt(0) : view.nextUp >= 0 ? view.strings[view.nextUp].name.charAt(0) : "–"
                    color: view.pitched ? (view.t.live ? view.hue : Qt.darker(view.hue, 1.6)) : Ui.c.muted
                    font { family: Ui.font; pixelSize: noteBox.big; bold: true }
                }
                Text {
                    anchors.verticalCenter: letter.verticalCenter
                    anchors.verticalCenterOffset: -noteBox.big * 0.2
                    visible: view.pitched && view.t.note.length > 1
                    text: "♯"
                    color: letter.color
                    font { family: Ui.font; pixelSize: Math.max(Ui.minFont, noteBox.big * 0.36); bold: true }
                }
            }
            Row {
                id: words
                anchors { horizontalCenter: parent.horizontalCenter; top: noteRow.bottom }
                height: noteBox.wordPx * 1.4
                spacing: Ui.gapM
                UiIcon {
                    anchors.verticalCenter: parent.verticalCenter
                    visible: view.pitched
                    name: view.close ? "check" : view.cents < 0 ? "arrow-up" : "arrow-down"
                    size: noteBox.wordPx; color: view.hue
                }
                Text {
                    objectName: "tunerWords"
                    anchors.verticalCenter: parent.verticalCenter
                    text: view.says
                    color: view.pitched ? view.hue : view.allDone ? Ui.c.green : Ui.c.foreground
                    font { family: Ui.font; pixelSize: noteBox.wordPx; bold: true }
                }
            }
        }

        // ---------------------------------------------------------------- the needle and the strobe under it
        Item {
            id: meter
            objectName: "tunerMeter"
            Layout.fillWidth: true
            Layout.preferredHeight: numberH + tickH + strobe.height + Ui.gapXs
            readonly property real numberH: Ui.short ? Ui.title * 1.4 : Ui.headline * 1.4
            readonly property real tickH: Ui.short ? Ui.dp(34) : Ui.dp(64)
            readonly property real mid: width / 2
            readonly property real side: Ui.dp(10)
            readonly property real px: (width - 2 * side) / 100  // per cent
            readonly property real at: mid + view.needle * px

            UiText { anchors.left: parent.left; height: meter.numberH; verticalAlignment: Text.AlignVCenter; role: "body"; text: "Flat"
                     visible: meter.at > width + number.width }
            UiText { anchors.right: parent.right; height: meter.numberH; verticalAlignment: Text.AlignVCenter; role: "body"; text: "Sharp"
                     visible: meter.at < meter.width - width - number.width }
            Text {  // the cents, riding on the needle
                id: number
                objectName: "tunerCents"
                visible: view.pitched
                x: Math.max(0, Math.min(meter.width - width, meter.at - width / 2))
                height: meter.numberH; verticalAlignment: Text.AlignVCenter
                text: (view.cents >= 0 ? "+" : "−") + view.absC.toFixed(1)
                color: view.hue
                font { family: Ui.font; pixelSize: Ui.short ? Ui.title : Ui.headline; bold: true }
            }
            Item {
                y: meter.numberH
                width: parent.width; height: meter.tickH
                Rectangle {  // the target, ±2 cents
                    x: meter.mid - 2 * meter.px; width: 4 * meter.px; height: parent.height
                    color: Qt.alpha(Ui.c.green, view.close ? 0.55 : 0.25)
                }
                Rectangle {  // how far off: from the target to the needle
                    visible: view.pitched
                    anchors.verticalCenter: parent.verticalCenter
                    x: Math.min(meter.mid, meter.at); width: Math.abs(meter.at - meter.mid); height: parent.height * 0.5
                    color: Qt.alpha(view.hue, 0.3)
                }
                Repeater {
                    model: 11  // a tick every 10 cents
                    Rectangle {
                        readonly property bool centre: index === 5
                        width: Math.max(1, (centre ? 3 : 2) * Ui.scale); height: parent.height * (centre ? 1 : 0.5)
                        x: meter.mid + (index - 5) * 10 * meter.px - width / 2; y: (parent.height - height) / 2
                        color: centre ? Ui.c.bright_foreground : Ui.c.muted
                    }
                }
                Rectangle {
                    objectName: "tunerNeedle"
                    x: meter.at - width / 2
                    width: Math.max(6, Ui.dp(10)); height: parent.height; radius: width / 2
                    color: view.hue
                    opacity: view.pitched ? (view.t.live ? 1 : 0.45) : 0.25
                }
            }
            Item {
                id: strobe
                anchors.bottom: parent.bottom
                width: parent.width; height: Ui.short ? Ui.dp(14) : Ui.dp(22)
                clip: true
                readonly property real stripe: Ui.dp(36)
                Row {  // one row that slides, not a stripe each
                    x: (view.phase - 1) * strobe.stripe
                    opacity: view.pitched ? (view.close ? 0.8 : 0.45) : 0.12
                    spacing: strobe.stripe / 2
                    Repeater {
                        model: Math.ceil(strobe.width / strobe.stripe) + 2
                        Rectangle { width: strobe.stripe / 2; height: strobe.height; color: view.hue }
                    }
                }
            }
        }

        // ---------------------------------------------------------------- the strings
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.narrow ? Ui.gapXs : Ui.gapS
            Repeater {
                id: cards
                model: view.stringCount  // a count: 30 readings a second change the cards, never remake them
                Rectangle {
                    id: card
                    required property int index
                    objectName: "tunerString-" + index
                    readonly property var s: view.strings[index] || ({ name: "", tuned: false, near: false })
                    readonly property bool near: !!s.near
                    readonly property bool tuned: !!s.tuned
                    readonly property bool next: !view.pitched && index === view.nextUp
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1  // equal cards
                    Layout.preferredHeight: Ui.short ? Ui.dp(52) : Ui.dp(86)
                    radius: Ui.radiusM
                    color: near ? Qt.tint(Ui.c.darker_background, Qt.alpha(view.hue, 0.3))
                         : tuned ? Qt.tint(Ui.c.darker_background, Qt.alpha(Ui.c.green, 0.16)) : Ui.c.lighter_background
                    border.width: near || next ? Math.max(2, Ui.dp(3)) : 0
                    border.color: near ? view.hue : Ui.c.accent
                    FxEnter { order: card.index }
                    Text {
                        anchors.centerIn: parent
                        text: card.s.name
                        color: card.near ? Ui.c.bright_foreground : card.tuned ? Ui.c.green : Ui.c.foreground
                        font { family: Ui.font; pixelSize: Ui.short ? Ui.title : Ui.display; bold: true }
                    }
                    UiIcon {
                        anchors { right: parent.right; top: parent.top; margins: Ui.gapXs }
                        name: "check"; size: Ui.short ? Ui.body : Ui.title; color: Ui.c.green
                        scale: card.tuned ? 1 : 0
                        visible: scale > 0
                        Behavior on scale { enabled: Fx.on; NumberAnimation { duration: Fx.swap; easing.type: Fx.pop } }
                    }
                }
            }
        }

        // ---------------------------------------------------------------- what the tuning is measured against. The rig's pitch
        // shift (D115): the strings stay in the guitar's own tuning (the tuner hears them before the shift)
        Flow {
            objectName: "tunerPitch"
            Layout.fillWidth: true
            spacing: Ui.gapXl
            component Stepper: Row {
                id: st
                property string name: ""
                property string value: ""
                property string down: ""
                property string up: ""
                property string said: name
                signal step(int by)
                spacing: Ui.gapS
                UiText { visible: !Ui.narrow; height: less.height; verticalAlignment: Text.AlignVCenter; role: "body"; text: st.name }
                UiButton { id: less; objectName: st.down; text: "−"; size: Ui.short ? "s" : "m"; Accessible.name: st.said + " down"; onClicked: st.step(-1) }
                UiText { height: less.height; verticalAlignment: Text.AlignVCenter; role: "body"; color: Ui.c.bright_foreground; font.bold: true; text: st.value }
                UiButton { objectName: st.up; text: "+"; size: Ui.short ? "s" : "m"; Accessible.name: st.said + " up"; onClicked: st.step(1) }
            }
            Stepper { name: "Rig pitch shift"; said: "Pitch shift"; value: view.pitchWords; down: "tunerPitchDown"; up: "tunerPitchUp"; onStep: by => view.pitchStep(by) }
            Stepper { name: "A4"; value: view.a4.toFixed(0) + " Hz"; onStep: by => rig.setA4(view.a4 + by) }
        }
    }
    FxBurst { id: sparks; anchors.fill: parent }
}
