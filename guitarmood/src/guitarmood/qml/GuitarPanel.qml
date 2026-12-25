import QtQuick
import QtQuick.Layouts

// Guitars: pick the one that's plugged in, like picking who you play as, and match it to the JP70: GuitarMood listens
// while you play and matches the guitar's level (and, from a same-phrase take of the JP70, its tone) to the JP70 every
// preset is voiced on (guitars.py, experiments D37).
//
// The guitar in your hands stands large, the others wait in a row of tiles under it (D119); a pick swaps them at once.
// Beside it, the match in three steps (play, measure, keep) with only the current step's words on screen. What moves the
// steps on is the footer's, so it's always in reach, with one primary button at a time. While it listens, Close and a
// click outside are off: the take would be lost.
//
// On the responsive primitives (D93, qml/README-UI.md): a UiModal whose two sides stack when the card is narrow (UiRow).
UiModal {
    id: panel
    objectName: "guitarPanel"
    required property var guitars  // rig.guitars
    readonly property var cal: guitars ? guitars.calibration : null
    readonly property string phase: cal ? cal.phase : "idle"
    readonly property var noise: guitars ? guitars.noise : null
    readonly property string noisePhase: noise ? noise.phase : "idle"
    readonly property var items: guitars && guitars.items ? guitars.items : []
    readonly property var cur: guitars && guitars.current ? guitars.current : null
    readonly property bool resting: phase === "idle" || phase === "error"
    readonly property bool listening: phase === "listening" || noisePhase === "listening"
    readonly property bool typing: nameField.activeFocus
    readonly property bool canTone: !!cal && !!cal.summaryTone
    readonly property int step: phase === "listening" ? 0 : phase === "analysing" ? 1 : phase === "done" ? 2 : -1
    function shortName(g) { return g && g.name ? g.name.replace(/^(Sterling|Strandberg) /, "") : "" }

    title: "Guitars"
    maxWidth: 1180
    fitContent: true  // the card hugs its content; a short window scrolls it
    closable: !listening
    dismissOnScrim: !listening

    actions: [
        UiButton {
            visible: panel.resting
            text: "Match this guitar"
            primary: true; tone: "accent"
            enabled: panel.noisePhase !== "listening"
            onClicked: rig.startCalibration(panel.guitars.active)
        },
        // listening
        UiButton { visible: panel.phase === "listening"; text: "Done playing"; primary: true; tone: "accent"; action: true
                   enabled: !!panel.cal && panel.cal.played >= 8; onClicked: rig.finishCalibration() },
        UiButton { visible: panel.phase === "listening"; text: "Cancel"; action: true; onClicked: rig.cancelCalibration() },
        // done: what to keep
        UiButton { visible: panel.phase === "done" && panel.canTone; text: "Use level and tone"; primary: true; tone: "accent"
                   action: true; onClicked: rig.applyCalibration("tone", "") },
        UiButton { visible: panel.phase === "done"; text: "Use level"; primary: !panel.canTone; tone: panel.canTone ? "neutral" : "accent"
                   action: true; onClicked: rig.applyCalibration("level", "") },
        UiButton { visible: panel.phase === "done" && !!panel.cal && !!panel.cal.isReference && !panel.cal.toneSaved; text: "Save as tone reference"
                   action: true; onClicked: rig.saveToneReference() },
        UiButton { visible: panel.phase === "done"; text: "Discard"; action: true; onClicked: rig.cancelCalibration() },
        RowLayout {  // or keep it as a new guitar (another switch position, another voice)
            visible: panel.phase === "done"
            width: Math.min(panel.card.width - 2 * Ui.gapXl, Ui.dp(400))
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
                        role: "body"
                        text: "Or name a new guitar"
                    }
                }
            }
            UiButton {
                text: "Save as new"
                action: true
                enabled: nameField.text.trim().length > 0
                onClicked: { rig.applyCalibration(panel.canTone ? "tone" : "level", nameField.text); nameField.text = "" }
            }
        }
    ]

    component Words: UiText { Layout.fillWidth: true; role: "body"; wrapMode: Text.WordWrap; elide: Text.ElideNone }

    component Bar: Rectangle {  // how far along
        property real at: 0
        property color hue: Ui.c.accent
        Layout.fillWidth: true
        implicitHeight: Ui.dp(12)
        radius: height / 2
        color: Ui.c.selection
        Rectangle { width: parent.width * Math.max(0, Math.min(1, parent.at)); height: parent.height; radius: parent.radius; color: parent.hue }
    }

    component EqBars: Row {  // the match's bands around 0 dB (±6), each growing from the line
        id: bars
        property var eq: []
        property real h: Ui.dp(56)
        spacing: Ui.gapS
        Repeater {
            model: bars.eq.length
            Column {
                spacing: Ui.gapXs
                Item {
                    width: Math.max(Ui.dp(36), bandText.implicitWidth); height: bars.h
                    Rectangle { anchors.verticalCenter: parent.verticalCenter; width: parent.width; height: Ui.line; color: Ui.c.muted }
                    Rectangle {  // drawn upward from the line; a cut is the same bar turned over
                        id: band
                        readonly property real v: Math.max(-6, Math.min(6, bars.eq[index] || 0))
                        width: parent.width * 0.6; height: bars.h / 2
                        anchors.horizontalCenter: parent.horizontalCenter
                        color: Ui.c.accent
                        property real k: v / 6
                        Behavior on k { enabled: Fx.on; NumberAnimation { duration: Fx.swap; easing.type: Fx.out } }
                        transform: Scale { origin.y: bars.h / 2; yScale: band.k }
                    }
                }
                Text {
                    id: bandText
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: panel.guitars && panel.guitars.bands ? panel.guitars.bands[index] : ""
                    color: Ui.c.foreground
                    font { family: Ui.font; pixelSize: Ui.caption }
                }
            }
        }
    }

    UiRow {
        Layout.fillWidth: true
        stackBelow: Ui.dp(860)
        rowSpacing: Ui.gapXl
        columnSpacing: 2 * Ui.gapXl

        // ---------------------------------------------------------- the guitar in your hands, and the others
        ColumnLayout {
            Layout.fillWidth: true
            Layout.preferredWidth: 1.2
            Layout.alignment: Qt.AlignTop
            spacing: Ui.gapM

            Item {
                id: hero
                objectName: "guitarHero"
                Layout.fillWidth: true
                Layout.preferredHeight: Ui.short ? Ui.dp(110) : Ui.dp(210)
                clip: true  // its light stays in the hero
                FxBackdrop { anchors.fill: parent; energy: panel.listening ? 1 : 0.5 }
                Item {
                    id: art
                    anchors { fill: parent; margins: Ui.gapS }
                    GuitarArt {
                        anchors.fill: parent
                        horizontal: true
                        look: panel.cur ? panel.cur.look || ({}) : ({})
                        image: panel.cur ? panel.cur.image || "" : ""
                    }
                    FxEnter { id: arrive; from: "left" }
                }
                Connections {
                    target: panel
                    function onPickedChanged() { arrive.play() }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: Ui.gapM
                UiText { Layout.fillWidth: true; role: "headline"; text: panel.cur ? panel.cur.name || "" : "" }
                UiButton {  // a saved guitar goes; a shipped one goes back to its shipped profile
                    audit: ["action-hidden"]  // it acts on the guitar beside it, and scrolls with it
                    visible: !!panel.cur && !!panel.cur.saved && !panel.cur.reference && panel.resting && !panel.listening
                    text: panel.cur && panel.cur.shipped ? "Reset match" : "Delete"
                    onClicked: rig.deleteGuitar(panel.cur.id)
                }
            }
            Flow {  // the voice knob: one guitar, its sounds, each with its own match
                Layout.fillWidth: true
                visible: !!panel.cur && !!panel.cur.voices && panel.cur.voices.length > 1
                spacing: Ui.gapS
                Repeater {
                    model: panel.cur && panel.cur.voices ? panel.cur.voices : []
                    UiButton {
                        required property var modelData
                        text: modelData.name
                        checked: modelData.id === panel.cur.voice
                        tone: checked ? "accent" : "neutral"
                        enabled: panel.phase !== "listening"
                        onClicked: rig.selectVoice(panel.cur.id, modelData.id)
                    }
                }
            }
            Words {
                readonly property var g: panel.cur || ({})
                tone: g.error ? "orange" : ""
                text: g.error ? g.error
                      : g.reference ? "Every sound is made for this guitar, so it needs no match."
                      : g.calibrated ? "Matched to the JP70: " + (Math.abs(g.gain || 0) < 0.1 ? "level as it is"
                                       : Math.abs(g.gain).toFixed(1) + " dB " + (g.gain > 0 ? "louder" : "quieter")) + (g.mode === "tone" ? ", with this tone:" : ".")
                      : "Not matched yet, so sounds may come out too loud, too quiet or too bright."
            }
            EqBars {
                visible: !!panel.cur && !panel.cur.reference && !!panel.cur.calibrated && panel.cur.mode === "tone" && !Ui.short
                eq: panel.cur && panel.cur.eq ? panel.cur.eq : []
            }
            UiGrid {
                Layout.fillWidth: true
                visible: panel.items.length > 1
                minCell: 130; maxColumns: Ui.narrow ? 3 : 4
                columnSpacing: Ui.gapS; rowSpacing: Ui.gapS
                Repeater {
                    model: panel.items.length
                    FxPanel {
                        id: tile
                        required property int index
                        readonly property var g: panel.items[index] || ({})
                        objectName: "guitar-" + (g.id || index)
                        Layout.fillWidth: true
                        implicitHeight: tileBody.implicitHeight + 2 * Ui.gapS
                        selected: !!panel.guitars && g.id === panel.guitars.active
                        hot: tileHit.containsMouse && tileHit.enabled
                        pressed: tileHit.pressed
                        border.width: selected ? 2 * Ui.line : 0
                        Accessible.role: Accessible.Button
                        Accessible.name: g.name || ""
                        FxEnter { order: tile.index }
                        ColumnLayout {
                            id: tileBody
                            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: Ui.gapS }
                            spacing: Ui.gapXs
                            GuitarArt {
                                Layout.fillWidth: true
                                Layout.preferredHeight: Ui.dp(48)
                                horizontal: true
                                look: tile.g.look || ({})
                                image: tile.g.image || ""
                            }
                            UiText { Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter; role: "body"
                                     color: tile.selected ? Ui.c.bright_foreground : Ui.c.foreground; text: panel.shortName(tile.g) }
                        }
                        MouseArea {
                            id: tileHit
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            enabled: panel.phase !== "listening"
                            onClicked: rig.selectGuitar(tile.g.id)
                        }
                    }
                }
            }
        }

        // ---------------------------------------------------------- the match, step by step
        ColumnLayout {
            Layout.fillWidth: true
            Layout.preferredWidth: 1
            Layout.alignment: Qt.AlignTop
            spacing: Ui.gapL

            RowLayout {
                objectName: "matchSteps"
                Layout.fillWidth: true
                spacing: Ui.gapS
                Repeater {
                    model: ["Play", "Measure", "Keep"]
                    RowLayout {
                        id: st
                        required property var modelData
                        required property int index
                        readonly property bool now: index === panel.step
                        readonly property bool past: index < panel.step
                        Layout.fillWidth: index < 2
                        spacing: Ui.gapS
                        Rectangle {
                            implicitWidth: Ui.dp(28); implicitHeight: implicitWidth; radius: width / 2
                            color: st.now ? Ui.c.accent : st.past ? Qt.alpha(Ui.c.accent, 0.3) : Ui.c.selection
                            scale: st.now ? 1.15 : 1
                            Behavior on scale { enabled: Fx.on; NumberAnimation { duration: Fx.swap; easing.type: Fx.pop } }
                            UiText { anchors.centerIn: parent; visible: !st.past; role: "body"; font.bold: true; text: st.index + 1
                                     color: st.now ? Ui.c.background : Ui.c.foreground }
                            UiIcon { anchors.centerIn: parent; visible: st.past; name: "check"; size: Ui.bodyLarge; color: Ui.c.bright_foreground }
                        }
                        UiText { role: "bodyLarge"; elide: Text.ElideNone; font.bold: true; color: st.now ? Ui.c.bright_foreground : Ui.c.foreground; text: st.modelData }
                        Rectangle { visible: st.index < 2; Layout.fillWidth: true; implicitHeight: Math.max(2, Ui.line * 2); color: st.past ? Ui.c.accent : Ui.c.selection }
                    }
                }
            }

            // resting: what to play
            Words { visible: panel.resting; role: "bodyLarge"; text: panel.guitars ? panel.guitars.instructions || "" : "" }
            Words {
                visible: panel.resting && !!panel.guitars && !panel.guitars.toneReference
                text: "To match tone as well as level, do this with the JP70 first and save it as the tone reference."
            }
            Words { visible: panel.phase === "error"; tone: "orange"; text: panel.cal ? panel.cal.detail || "" : "" }

            // the noise gate before the amps, set from this guitar's own idle noise (D45)
            ColumnLayout {
                visible: panel.resting
                Layout.fillWidth: true
                Layout.topMargin: Ui.gapL
                spacing: Ui.gapS
                RowLayout {
                    Layout.fillWidth: true
                    spacing: Ui.gapM
                    UiText { Layout.fillWidth: true; role: "bodyLarge"; font.bold: true
                             text: "Noise gate" + (panel.cur && panel.cur.gate > -95 ? " at " + panel.cur.gate.toFixed(0) + " dB" : " off") }
                    UiButton { visible: panel.noisePhase !== "listening"; text: "Measure noise"; onClicked: rig.measureNoise(panel.guitars.active) }
                    UiButton { visible: panel.noisePhase === "listening"; text: "Cancel"; audit: ["action-hidden"]; onClicked: rig.cancelNoise() }
                }
                Words {
                    tone: panel.noisePhase === "error" ? "orange" : panel.noisePhase === "saved" ? "good" : ""
                    text: panel.noisePhase === "listening" ? (panel.noise.level_db > -45 ? "Something is ringing. " : "") + (panel.guitars.noiseInstructions || "")
                          : panel.noisePhase === "saved" ? "Saved: this guitar's hum stays shut out, your notes come through."
                          : panel.noisePhase === "error" ? panel.noise.detail || ""
                          : panel.cur && panel.cur.gateMeasured ? "Set from this guitar's own hum."
                          : "Not measured for this guitar. Mute the strings for 3 seconds and it's set just above the hum."
                }
                Bar { visible: panel.noisePhase === "listening"; at: panel.noise ? (panel.noise.elapsed || 0) / (panel.noise.target || 3) : 0
                      hue: panel.noise && panel.noise.level_db > -45 ? Ui.c.orange : Ui.c.accent }
            }

            // step 1: the seconds played, the note under the fingers, the level
            ColumnLayout {
                visible: panel.phase === "listening"
                Layout.fillWidth: true
                spacing: Ui.gapM
                readonly property bool clipping: !!panel.cal && panel.cal.peak_db > -1
                id: play
                RowLayout {
                    Layout.fillWidth: true
                    UiStageText { Layout.fillWidth: true; Layout.preferredWidth: 1; max: Ui.stage
                                  text: (panel.cal ? Math.floor(panel.cal.played || 0) : 0) + " of " + (panel.cal ? panel.cal.target : 30) + " s" }
                    UiText { role: "display"; tone: "accent"; elide: Text.ElideNone; text: panel.cal && panel.cal.note ? panel.cal.note : "" }
                }
                Bar { at: panel.cal ? (panel.cal.played || 0) / panel.cal.target : 0 }
                Words { role: "bodyLarge"; text: panel.guitars ? panel.guitars.instructions || "" : "" }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: Ui.gapM
                    UiText { role: "body"; elide: Text.ElideNone; text: "Input" }
                    Bar { at: panel.cal ? ((panel.cal.level_db || -120) + 60) / 60 : 0; hue: play.clipping ? Ui.c.red : Ui.c.green }
                }
                Words { visible: play.clipping; tone: "bad"; font.bold: true; text: "Too loud: turn the interface's input gain down." }
            }

            // step 2
            Words { visible: panel.phase === "analysing"; role: "title"; text: "Measuring" }

            // step 3: the result (what to keep is the footer's)
            ColumnLayout {
                id: doneCol
                objectName: "matchResult"
                visible: panel.phase === "done"
                Layout.fillWidth: true
                spacing: Ui.gapM
                readonly property var r: panel.cal && panel.cal.result ? panel.cal.result : null
                Words {
                    role: "title"
                    text: !doneCol.r ? "" : doneCol.r.level_db === null ? "No notes to measure the level from."
                          : "Hits " + Math.abs(doneCol.r.level_db).toFixed(1) + " dB " + (doneCol.r.level_db >= 0 ? "harder" : "softer") + " than the JP70"
                }
                EqBars { visible: !!panel.cal && !!panel.cal.toneEq && panel.cal.toneEq.length > 0; eq: panel.cal && panel.cal.toneEq ? panel.cal.toneEq : [] }
                Repeater {
                    model: doneCol.r ? doneCol.r.warnings || [] : []
                    Words { required property var modelData; tone: "orange"; text: modelData }
                }
                Words {
                    visible: !!panel.cal && !!panel.cal.isReference
                    text: panel.cal && panel.cal.toneSaved ? "Saved as the tone reference: match the other guitars with the same riffs."
                          : "This corrects today's input gain against the takes the sounds were leveled on."
                }
            }
        }
    }
    readonly property string picked: cur ? (cur.id || "") : ""
}
