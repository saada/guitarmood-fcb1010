import QtQuick
import QtQuick.Layouts

// Guitars: the saved list (pick the one that's plugged in), and calibration: GuitarMood listens
// while you play and matches the guitar's level (and, from a same-phrase take of the JP70, its
// tone) to the JP70 every preset is voiced on (guitars.py, experiments D37).
//
// On the responsive primitives (D93, qml/README-UI.md): a UiModal. The list and the calibration sit
// side by side when the card is wide enough and one under the other when it isn't (UiRow), in one
// page that scrolls. What the calibration does next (Calibrate, Measure noise; Done / Cancel while
// listening; Use … / Discard / Save new once measured) is the footer's actions, so it's always on
// screen. While it listens, Close and a click outside are off: the take would be lost.
UiModal {
    id: panel
    required property var guitars  // rig.guitars
    readonly property var cal: guitars ? guitars.calibration : null
    readonly property string phase: cal ? cal.phase : "idle"
    readonly property var noise: guitars ? guitars.noise : null
    readonly property string noisePhase: noise ? noise.phase : "idle"
    readonly property var cur: guitars && guitars.current ? guitars.current : null
    readonly property bool listening: phase === "listening" || noisePhase === "listening"
    readonly property bool typing: nameField.activeFocus

    title: "GUITARS"
    subtitle: "Every preset is voiced on the JP70. Pick the guitar that's plugged in: its match runs in front of the whole rig."
    maxWidth: 1180
    fitContent: true  // the card hugs the list and the calibration; a short window scrolls them
    closable: !listening
    dismissOnScrim: !listening

    actions: [
        // idle: the panel's two jobs
        UiButton {
            visible: panel.phase === "idle" || panel.phase === "error"
            text: "● Calibrate " + (panel.cur ? panel.cur.name.replace(/^(Sterling|Strandberg) /, "") : "")
            primary: true; tone: "red"
            enabled: panel.noisePhase !== "listening"
            onClicked: rig.startCalibration(panel.guitars.active)
        },
        UiButton {
            visible: (panel.phase === "idle" || panel.phase === "error") && panel.noisePhase !== "listening"
            text: "◐ Measure noise"
            primary: true
            onClicked: rig.measureNoise(panel.guitars.active)
        },
        UiButton { visible: panel.noisePhase === "listening"; text: "Cancel"; action: true; onClicked: rig.cancelNoise() },
        // listening
        UiButton { visible: panel.phase === "listening"; text: "Done: measure now"; primary: true; action: true
                   enabled: !!panel.cal && panel.cal.played >= 8; onClicked: rig.finishCalibration() },
        UiButton { visible: panel.phase === "listening"; text: "Cancel"; action: true; onClicked: rig.cancelCalibration() },
        // done: what to keep
        UiButton { visible: panel.phase === "done"; text: "Use level match"; primary: true; action: true; onClicked: rig.applyCalibration("level", "") },
        UiButton { visible: panel.phase === "done" && !!panel.cal && !!panel.cal.summaryTone; text: "Use level + tone"; primary: true; tone: "good"
                   action: true; onClicked: rig.applyCalibration("tone", "") },
        UiButton { visible: panel.phase === "done" && !!panel.cal && !!panel.cal.isReference && !panel.cal.toneSaved; text: "Save as tone reference"
                   tone: "info"; action: true; onClicked: rig.saveToneReference() },
        UiButton { visible: panel.phase === "done"; text: "Discard"; action: true; onClicked: rig.cancelCalibration() },
        RowLayout {  // or keep it as a new guitar (another switch position, another voice)
            visible: panel.phase === "done"
            width: Math.min(panel.card.width - 2 * Ui.gapXl, Ui.dp(520))
            spacing: Ui.gapS
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: Ui.touch
                radius: Ui.radiusS
                color: "transparent"
                border.width: Ui.line
                border.color: nameField.activeFocus ? Ui.c.accent : Ui.c.selection
                TextInput {
                    id: nameField
                    anchors { fill: parent; leftMargin: Ui.gapS; rightMargin: Ui.gapS }
                    verticalAlignment: TextInput.AlignVCenter
                    color: Ui.c.bright_foreground
                    font { family: Ui.font; pixelSize: Ui.body }
                    clip: true
                    UiText {
                        visible: !nameField.text && !nameField.activeFocus
                        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter }
                        role: "body"; color: Ui.c.dark_foreground
                        text: "…or save as a new guitar: name it (e.g. Boden neck, Voice 1)"
                    }
                }
            }
            UiButton {
                text: "Save new"
                action: true
                enabled: nameField.text.trim().length > 0
                onClicked: { rig.applyCalibration(panel.cal && panel.cal.summaryTone ? "tone" : "level", nameField.text); nameField.text = "" }
            }
        }
    ]

    // The six bands as bars around 0 dB (±6), labelled.
    component EqBars: Row {
        id: bars
        property var eq: []
        property real h: Ui.dp(46)
        spacing: Ui.gapS
        Repeater {
            model: bars.eq.length
            Column {
                spacing: Ui.gapXs / 2
                Item {
                    width: Math.max(Ui.dp(34), bandText.implicitWidth); height: bars.h
                    Rectangle { anchors.verticalCenter: parent.verticalCenter; width: parent.width; height: 1; color: Ui.c.selection }
                    Rectangle {
                        readonly property real v: Math.max(-6, Math.min(6, bars.eq[index]))
                        width: parent.width * 0.6; anchors.horizontalCenter: parent.horizontalCenter
                        height: Math.max(1, Math.abs(v) / 6 * bars.h / 2)
                        y: v >= 0 ? bars.h / 2 - height : bars.h / 2
                        radius: Ui.radiusS / 3
                        color: v >= 0 ? Ui.c.green : Ui.c.orange
                    }
                }
                Text {
                    id: bandText
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: panel.guitars.bands[index] + "\n" + (bars.eq[index] >= 0 ? "+" : "") + bars.eq[index].toFixed(1)
                    horizontalAlignment: Text.AlignHCenter
                    color: Ui.c.dark_foreground
                    font { family: Ui.font; pixelSize: Ui.caption }
                }
            }
        }
    }

    component Rule: Rectangle { Layout.fillWidth: true; implicitHeight: Ui.line; color: Ui.c.selection }

    UiRow {
        Layout.fillWidth: true
        stackBelow: Ui.dp(860)    // two columns need room for a row's art and name beside the calibration
        rowSpacing: Ui.gapXl
        columnSpacing: Ui.gapXl

        // ---------------------------------------------------------- the saved guitars
        ColumnLayout {
            Layout.fillWidth: true
            Layout.preferredWidth: 1  // the two columns share the width equally
            Layout.alignment: Qt.AlignTop
            spacing: Ui.gapS
            UiText { Layout.fillWidth: true; role: "label"; text: "PLUGGED IN" }
            Repeater {
                model: panel.guitars ? panel.guitars.items : []
                Rectangle {
                    id: guitarRow
                    required property var modelData
                    readonly property bool on: modelData.id === panel.guitars.active
                    readonly property string gid: modelData.id
                    readonly property string voiceOf: modelData.voice || ""
                    Layout.fillWidth: true
                    implicitHeight: Math.max(rowBody.implicitHeight + 2 * Ui.gapS, Ui.dp(72))
                    radius: Ui.radiusM
                    color: on ? Ui.c.selection : rowHit.containsMouse ? Ui.c.lighter_background : "transparent"
                    border.width: on ? 2 * Ui.line : Ui.line
                    border.color: on ? Ui.c.accent : Ui.c.selection
                    MouseArea {
                        id: rowHit
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        enabled: panel.phase !== "listening"
                        onClicked: rig.selectGuitar(guitarRow.modelData.id)
                    }
                    RowLayout {
                        id: rowBody
                        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: Ui.gapS }
                        spacing: Ui.gapM
                        GuitarArt {
                            Layout.preferredWidth: Ui.narrow ? Ui.dp(96) : Ui.dp(136)
                            Layout.preferredHeight: Ui.narrow ? Ui.dp(40) : Ui.dp(52)
                            Layout.alignment: Qt.AlignVCenter
                            horizontal: true
                            look: guitarRow.modelData.look || ({})
                            image: guitarRow.modelData.image || ""
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: Ui.gapXs / 2
                            UiText {
                                Layout.fillWidth: true
                                role: "bodyLarge"; font.bold: true
                                color: guitarRow.on ? Ui.c.bright_foreground : Ui.c.foreground
                                text: guitarRow.modelData.name
                            }
                            Flow {  // the voice knob: one guitar, its sounds, each with its own match
                                Layout.fillWidth: true
                                visible: !!guitarRow.modelData.voices && guitarRow.modelData.voices.length > 1
                                spacing: Ui.gapXs
                                Repeater {
                                    model: guitarRow.modelData.voices || []
                                    UiChip {
                                        required property var modelData
                                        size: "s"
                                        clickable: true
                                        text: modelData.name
                                        checked: modelData.id === guitarRow.voiceOf
                                        tone: "accent"
                                        onClicked: rig.selectVoice(guitarRow.gid, modelData.id)
                                    }
                                }
                            }
                            UiText {
                                Layout.fillWidth: true
                                visible: guitarRow.modelData.setting !== "" && !(guitarRow.modelData.voices && guitarRow.modelData.voices.length > 1)
                                role: "caption"
                                text: guitarRow.modelData.setting
                            }
                            UiText {
                                Layout.fillWidth: true
                                role: "caption"
                                readonly property var m: guitarRow.modelData
                                text: (guitarRow.on ? "● plugged in · " : "") + (m.error ? "⚠ " + m.error
                                      : m.reference ? "reference · flat"
                                      : m.calibrated ? m.summary + "  ·  " + (m.mode === "tone" ? "level + tone" : "level") + (m.at ? " · " + m.at : "")
                                      : "not calibrated: plays flat")
                                color: m.error ? Ui.c.orange : m.calibrated ? Ui.c.accent : Ui.c.yellow
                            }
                        }
                        UiButton {  // delete a saved guitar (a shipped one goes back to its shipped profile)
                            // a row's own button scrolls with its row (the panel's actions are the footer's)
                            audit: ["action-hidden"]
                            visible: guitarRow.modelData.saved && !guitarRow.modelData.reference && panel.phase !== "listening"
                            Layout.alignment: Qt.AlignTop
                            size: "s"
                            text: guitarRow.modelData.shipped ? "reset" : "delete"
                            onClicked: rig.deleteGuitar(guitarRow.modelData.id)
                        }
                    }
                }
            }
        }

        // ---------------------------------------------------------- calibration
        ColumnLayout {
            Layout.fillWidth: true
            Layout.preferredWidth: 1
            Layout.alignment: Qt.AlignTop
            spacing: Ui.gapM

            UiText {
                Layout.fillWidth: true
                role: "label"
                text: "CALIBRATE · " + (panel.cur ? panel.cur.name : "")
            }

            // idle: what to play
            ColumnLayout {
                visible: panel.phase === "idle" || panel.phase === "error"
                Layout.fillWidth: true
                spacing: Ui.gapM
                UiText {
                    Layout.fillWidth: true
                    role: "bodyLarge"; wrapMode: Text.WordWrap; elide: Text.ElideNone
                    text: panel.guitars ? panel.guitars.instructions : ""
                }
                UiText {
                    Layout.fillWidth: true
                    role: "body"; color: Ui.c.dark_foreground; wrapMode: Text.WordWrap; elide: Text.ElideNone
                    text: "It listens to the dry input for 30 s of playing and measures how hard this guitar hits against the JP70. "
                          + (panel.guitars && panel.guitars.toneReference
                             ? "A JP70 take of the same phrase is saved, so it can match the tone too."
                             : "To match tone as well, calibrate the JP70 once with the same phrase and save it as the tone reference.")
                }
                UiText {
                    visible: panel.phase === "error"
                    Layout.fillWidth: true
                    role: "body"; tone: "orange"; wrapMode: Text.WordWrap; elide: Text.ElideNone
                    text: "⚠ " + (panel.cal ? panel.cal.detail || "" : "")
                }
            }

            // noise gate: the Guitar Gate before the amps, set from this guitar's own idle noise (D45)
            ColumnLayout {
                visible: panel.phase === "idle" || panel.phase === "error"
                Layout.fillWidth: true
                Layout.topMargin: Ui.gapS
                spacing: Ui.gapS
                Rule {}
                UiText {
                    Layout.fillWidth: true
                    Layout.topMargin: Ui.gapXs
                    role: "label"
                    color: panel.cur && panel.cur.gateMeasured ? Ui.c.accent : Ui.c.dark_foreground
                    text: "NOISE GATE · " + (panel.cur ? (panel.cur.gate > -95 ? panel.cur.gate.toFixed(1) + " dB" : "off")
                                                       + (panel.cur.gateMeasured ? "  ·  measured, noise " + Number(panel.cur.gateFloor).toFixed(1) + " dBFS"
                                                                                 : "  ·  default, not measured") : "")
                }
                UiText {
                    Layout.fillWidth: true
                    role: panel.noisePhase === "listening" ? "bodyLarge" : "body"
                    color: panel.noisePhase === "listening" ? Ui.c.foreground : Ui.c.dark_foreground
                    wrapMode: Text.WordWrap; elide: Text.ElideNone
                    text: panel.noisePhase === "listening" ? (panel.guitars ? panel.guitars.noiseInstructions : "")
                          : "Mute the strings and it listens for 3 s to this guitar's own hum and hiss, then sets the gate before the amps "
                            + "just over it, so the noise never opens it and your notes do."
                }
                Rectangle {  // 3 s progress, with the level coming in
                    visible: panel.noisePhase === "listening"
                    Layout.fillWidth: true
                    implicitHeight: Ui.dp(10)
                    radius: height / 2
                    color: Ui.c.lighter_background
                    Rectangle {
                        width: parent.width * Math.min(1, panel.noise ? panel.noise.elapsed / panel.noise.target : 0)
                        height: parent.height
                        radius: parent.radius
                        color: panel.noise && panel.noise.level_db > -45 ? Ui.c.orange : Ui.c.accent
                    }
                }
                UiText {
                    visible: panel.noisePhase !== "idle"
                    Layout.fillWidth: true
                    role: "body"; wrapMode: Text.WordWrap; elide: Text.ElideNone
                    text: !panel.noise ? ""
                          : panel.noisePhase === "listening" ? panel.noise.elapsed.toFixed(1) + " / " + panel.noise.target.toFixed(0) + " s  ·  "
                                                               + panel.noise.level_db.toFixed(1) + " dBFS" + (panel.noise.level_db > -45 ? "  ·  something is ringing" : "")
                          : panel.noisePhase === "saved" ? "✓ Gate at " + panel.noise.result.threshold_db.toFixed(1) + " dB: the noise reads "
                                                           + panel.noise.result.floor_db.toFixed(1) + " dBFS. Saved for this guitar" + (panel.cur && panel.cur.voice ? "'s " + panel.cur.voice.replace("voice", "Voice ") : "") + "."
                          : "⚠ " + (panel.noise.detail || "")
                    color: panel.noisePhase === "error" ? Ui.c.orange : panel.noisePhase === "saved" ? Ui.c.green : Ui.c.foreground
                }
            }

            // listening: progress, level meter, the note under the fingers
            ColumnLayout {
                visible: panel.phase === "listening" || panel.phase === "analysing"
                Layout.fillWidth: true
                spacing: Ui.gapM
                UiText {
                    Layout.fillWidth: true
                    role: "bodyLarge"; wrapMode: Text.WordWrap; elide: Text.ElideNone
                    text: panel.phase === "analysing" ? "Measuring…" : panel.guitars ? panel.guitars.instructions : ""
                }
                UiText {
                    Layout.fillWidth: true
                    role: "label"
                    text: "PLAYED  " + (panel.cal ? Math.floor(panel.cal.played || 0) : 0) + " / " + (panel.cal ? panel.cal.target : 30) + " s"
                }
                Rectangle {
                    Layout.fillWidth: true
                    implicitHeight: Ui.dp(14)
                    radius: height / 2
                    color: Ui.c.selection
                    Rectangle {
                        height: parent.height; radius: parent.radius
                        width: parent.width * Math.min(1, panel.cal ? (panel.cal.played || 0) / panel.cal.target : 0)
                        color: Ui.c.accent
                    }
                }
                UiText { role: "label"; text: "INPUT" }
                Item {  // -60..0 dBFS: the bar is the level, the tick the held peak
                    Layout.fillWidth: true
                    implicitHeight: Ui.dp(22)
                    readonly property real lvl: panel.cal ? Math.max(0, Math.min(1, ((panel.cal.level_db || -120) + 60) / 60)) : 0
                    readonly property real pk: panel.cal ? Math.max(0, Math.min(1, ((panel.cal.peak_db || -120) + 60) / 60)) : 0
                    readonly property bool clipping: !!panel.cal && panel.cal.peak_db > -1
                    Rectangle { anchors.fill: parent; radius: Ui.radiusS / 2; color: Ui.c.selection }
                    Rectangle { height: parent.height; radius: Ui.radiusS / 2; width: parent.width * parent.lvl; color: parent.clipping ? Ui.c.red : Ui.c.green }
                    Rectangle { x: parent.width * parent.pk - width / 2; width: Math.max(2, Ui.dp(3)); height: parent.height; color: parent.clipping ? Ui.c.red : Ui.c.yellow }
                }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: Ui.gapM
                    UiText {
                        Layout.fillWidth: true
                        role: "body"
                        wrapMode: Text.WordWrap; elide: Text.ElideNone
                        text: panel.cal && panel.cal.peak_db > -1 ? "⚠ CLIPPING: turn the interface's input gain down"
                              : panel.cal ? "peak " + (panel.cal.peak_db || -120).toFixed(1) + " dBFS" : ""
                        color: panel.cal && panel.cal.peak_db > -1 ? Ui.c.red : Ui.c.dark_foreground
                        font.bold: !!panel.cal && panel.cal.peak_db > -1
                    }
                    UiText {
                        role: "headline"; tone: "accent"
                        text: panel.cal && panel.cal.note ? panel.cal.note : ""
                    }
                }
            }

            // done: the result (what to keep is the footer's)
            ColumnLayout {
                id: doneCol
                visible: panel.phase === "done"
                Layout.fillWidth: true
                spacing: Ui.gapM
                readonly property var r: panel.cal && panel.cal.result ? panel.cal.result : null
                UiText {
                    Layout.fillWidth: true
                    role: "title"; wrapMode: Text.WordWrap; elide: Text.ElideNone
                    text: !doneCol.r ? "" : doneCol.r.level_db === null ? "No notes to measure the level from."
                          : "Hits " + Math.abs(doneCol.r.level_db).toFixed(1) + " dB " + (doneCol.r.level_db >= 0 ? "harder" : "softer")
                            + " than the JP70 (" + doneCol.r.level_notes + " notes compared)"
                }
                UiText {
                    Layout.fillWidth: true
                    role: "body"; wrapMode: Text.WordWrap; elide: Text.ElideNone
                    text: panel.cal ? "Level match: " + panel.cal.summaryLevel + (panel.cal.summaryTone ? "     Level + tone: " + panel.cal.summaryTone : "")
                                      + "     quality: " + (doneCol.r ? doneCol.r.quality : "") : ""
                }
                EqBars { visible: !!panel.cal && !!panel.cal.toneEq && panel.cal.toneEq.length > 0; eq: panel.cal && panel.cal.toneEq ? panel.cal.toneEq : [] }
                Repeater {
                    model: doneCol.r ? doneCol.r.warnings : []
                    UiText {
                        required property var modelData
                        Layout.fillWidth: true
                        role: "body"; tone: "orange"; wrapMode: Text.WordWrap; elide: Text.ElideNone
                        text: "⚠ " + modelData
                    }
                }
                UiText {
                    visible: !!panel.cal && !!panel.cal.isReference
                    Layout.fillWidth: true
                    role: "body"; color: Ui.c.dark_foreground; wrapMode: Text.WordWrap; elide: Text.ElideNone
                    text: panel.cal && panel.cal.toneSaved ? "✓ Saved as the tone reference: calibrate the other guitars with the same phrase."
                          : "This is the reference guitar: its level match corrects today's input gain against the takes the presets were levelled on."
                }
            }
        }
    }
}
