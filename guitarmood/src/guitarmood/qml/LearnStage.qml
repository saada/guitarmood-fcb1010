import QtQuick
import QtQuick.Layouts

// LEARN's practice stage (experiments D99): what the board turns into while the pedal is in bank 9,
// read from 2 m with both hands on the guitar. The screen follows the pedal: a bank-9 press brings
// this up, a press in any preset bank puts the board back. It shows only what's needed mid-song, in
// stage type: the Section, the speed and the last score (Ui.hero), the clean passes in a row toward
// the next step and the loop (Ui.stage), each bar's missed notes, TODAY'S PLAN's step, and the last
// thing Practice said (which used to be a 4-second toast). Everything else stays in the LEARN panel (S).
//
// Data: rig.shorts.stage (state.learn_view, from practice.coach_status and plan_status).
Item {
    id: stage
    objectName: "learnStage"
    readonly property var v: rig.shorts && rig.shorts.stage ? rig.shorts.stage : ({})
    signal openPanel()

    // ---- the room (Ui breakpoints and this item's own size)
    readonly property bool roomy: height >= Ui.dp(330)   // room for the second row (clean x/3, the loop)
    readonly property bool barsRoom: height >= Ui.dp(230)
    // weak spots' colour-blind-safe scale (ShortsPanel's, D71): a bar's missed notes in four steps
    readonly property var weakHues: ["#0072B2", "#56B4E9", "#E69F00", "#D55E00"]
    function level(miss) { return miss >= 0.30 ? 3 : miss >= 0.15 ? 2 : miss >= 0.05 ? 1 : 0 }

    // TODAY'S PLAN's time left on this step, ticking while it counts
    property real nowS: Date.now() / 1000
    Timer { interval: 1000; repeat: true; running: stage.visible && !!stage.v.counting; onTriggered: stage.nowS = Date.now() / 1000 }
    readonly property string planLine: {
        if (v.plan !== "running" && v.plan !== "paused") return ""
        var left = v.counting && v.endsAt ? v.endsAt - nowS : v.leftS
        var t = ""
        if (left !== null && left !== undefined) {
            left = Math.max(0, Math.round(left))
            t = left <= 0 ? " · time's up" : " · " + Math.floor(left / 60) + ":" + String(left % 60).padStart(2, "0") + " left"
        }
        return "TODAY " + v.stepNo + "/" + v.steps + " · " + (v.plan === "paused" ? "PAUSED" : (v.step || "")) + t
    }

    component Value: ColumnLayout {  // a CAPS label, a value in stage type, a line under it
        id: val
        property string label: ""
        property string value: "—"
        property string sub: ""
        property string tone: ""
        property int max: Ui.hero
        spacing: 0
        UiText { Layout.fillWidth: true; role: "label"; text: val.label; color: val.tone ? Ui.tone(val.tone) : Ui.c.dark_foreground }
        UiStageText {
            Layout.fillWidth: true; Layout.preferredWidth: 1
            Layout.fillHeight: true; Layout.preferredHeight: 1
            max: val.max
            min: Ui.title
            fitHeight: true
            text: val.value
            tone: val.tone
        }
        UiText { Layout.fillWidth: true; visible: val.sub !== ""; role: "bodyLarge"; text: val.sub }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: Ui.gapS

        // ---- what's practiced, and TODAY'S PLAN's step
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.gapM
            UiChip { text: "LEARN · BANK 9"; tone: "cyan"; filled: true }
            UiStageText {
                Layout.fillWidth: true; Layout.preferredWidth: 1
                max: Math.round(Ui.stage * 0.8)
                min: Ui.bodyLarge
                text: stage.v.name || "No Section picked: SW5 picks the next one"
                color: stage.v.name ? Ui.c.bright_foreground : Ui.c.foreground
            }
            UiButton {  // TODAY'S PLAN (D74) from here: no panel to open first
                visible: stage.v.plan === "ready" || stage.v.plan === "paused"
                text: stage.v.plan === "paused" ? "▶ RESUME TODAY'S PLAN" : Ui.level >= 2 ? "▶ TODAY'S PLAN" : "▶ PLAN"
                size: "s"; primary: true; tone: "cyan"
                onClicked: rig.shortsAction("plan", stage.v.plan === "paused" ? "resume" : "start")
            }
            UiButton {  // the rest (the Sections, the click, the guide, the bars by hand): the LEARN panel
                text: Ui.level >= 2 ? "PRACTICE OPTIONS" : "MORE"; hint: "S"; size: "s"
                onClicked: stage.openPanel()
            }
        }
        RowLayout {  // the sound it's played with (the preset stays loaded in bank 9), and TODAY'S PLAN's step
            Layout.fillWidth: true
            visible: stage.height >= Ui.dp(240) || stage.planLine !== ""  // a small tile keeps the room for the speed
            spacing: Ui.gapL
            UiText { visible: stage.height >= Ui.dp(240); role: "label"; elide: Text.ElideNone; text: "SOUND" }
            UiStageText {
                Layout.fillWidth: true; Layout.preferredWidth: 1
                visible: stage.height >= Ui.dp(240)
                max: Math.round(Ui.stage * 0.75)
                min: Ui.bodyLarge
                text: rig.state.tuning ? "TUNER" : rig.state.playing || "—"
                color: rig.state.tuning ? Ui.c.yellow : Ui.c.bright_foreground
            }
            UiText {
                Layout.fillWidth: true; Layout.preferredWidth: 1
                visible: stage.planLine !== ""
                horizontalAlignment: Text.AlignRight
                role: "title"
                color: stage.v.rec ? Ui.c.red : Ui.c.cyan  // the MOCK TAKE's REC light (D104)
                text: stage.planLine
            }
        }

        // ---- the speed and the last score: one glance each
        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.preferredHeight: 3
            spacing: Ui.gapXl
            Value {
                Layout.fillWidth: true; Layout.fillHeight: true; Layout.preferredWidth: 1
                label: "SPEED"
                value: stage.v.speed ? stage.v.speed + " %" : "—"
                sub: stage.roomy ? (stage.v.trainer ? "trainer on: " + stage.v.cleanNeed + " clean → +5 %" : "SW2 slower · SW3 faster")
                                 : stage.v.where
            }
            Value {
                Layout.fillWidth: true; Layout.fillHeight: true; Layout.preferredWidth: 1
                label: stage.v.score === null || stage.v.score === undefined ? "LAST PASS" : stage.v.clean ? "CLEAN" : "SCORE"
                tone: stage.v.clean ? "good" : ""
                value: stage.v.score === null || stage.v.score === undefined ? "—" : String(stage.v.score)
                sub: stage.v.score === null || stage.v.score === undefined ? "play it through once to score"
                     : (stage.v.scoreSpeed ? "at " + stage.v.scoreSpeed + " %" : "")
                       + (stage.roomy ? "" : " · clean " + stage.v.cleanRun + "/" + stage.v.cleanNeed)
            }
        }

        // ---- clean passes in a row toward the next step, and the loop
        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.preferredHeight: 2
            visible: stage.roomy
            spacing: Ui.gapXl
            Value {
                Layout.fillWidth: true; Layout.fillHeight: true; Layout.preferredWidth: 1
                max: Ui.stage
                label: "CLEAN IN A ROW"
                tone: stage.v.cleanRun >= stage.v.cleanNeed ? "good" : ""
                value: {
                    var dots = ""
                    for (var i = 0; i < (stage.v.cleanNeed || 3); i++) dots += i < (stage.v.cleanRun || 0) ? "●" : "○"
                    return (stage.v.cleanRun || 0) + "/" + (stage.v.cleanNeed || 3) + "  " + dots
                }
            }
            Value {
                Layout.fillWidth: true; Layout.fillHeight: true; Layout.preferredWidth: 1
                max: Ui.stage
                label: "LOOP"
                value: stage.v.where || "whole Section"
                sub: stage.v.bars ? stage.v.bars + " bars" + (stage.v.passes ? " · " + stage.v.passes + " passes" : "") : ""
            }
        }

        // ---- each bar's missed notes (the LEARN panel's tiles, as one strip), the loop outlined
        Row {
            id: heat
            Layout.fillWidth: true
            Layout.preferredHeight: Math.max(Ui.dp(18), Ui.caption * 1.6)
            visible: stage.barsRoom && (stage.v.bars || 0) > 0
            spacing: Math.max(1, Ui.dp(2))
            readonly property real cell: ((width - spacing * Math.max(0, (stage.v.bars || 1) - 1)) / Math.max(1, stage.v.bars || 1))
            Repeater {
                model: stage.v.heat || []
                Rectangle {
                    required property var modelData
                    required property int index
                    readonly property bool inLoop: !!stage.v.loop && index >= stage.v.loop[0] && index <= stage.v.loop[1]
                    width: heat.cell; height: heat.height
                    radius: Math.min(Ui.radiusS, width / 3)
                    color: modelData < 0 ? Ui.c.dark_background : Qt.alpha(stage.weakHues[stage.level(modelData)], 0.85)
                    border.width: inLoop ? Math.max(2, 2 * Ui.line) : 0
                    border.color: Ui.c.cyan
                }
            }
        }

        UiText {  // the last thing Practice said: a pass's score, a step up, a dropped camera
            Layout.fillWidth: true
            visible: text !== ""
            role: "title"
            text: stage.v.said || ""
            color: /dropped|didn't start|isn't reaching|failed|couldn't/i.test(text) ? Ui.c.red : /New best/.test(text) ? Ui.c.green : Ui.c.foreground
        }
    }
}
