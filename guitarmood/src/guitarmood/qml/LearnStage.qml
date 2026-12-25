import QtQuick
import QtQuick.Layouts
import "words.js" as Words

// LEARN's practice stage (experiments D99): what the board turns into while the pedal is in bank 9,
// read from 2 m with both hands on the guitar. The screen follows the pedal: a bank-9 press brings
// this up, a press in any preset bank puts the board back. It shows only what's needed mid-song, in
// stage type: the Section, the speed (Ui.hero, the biggest thing here) and the last score, the clean passes in a row
// toward the next step and the loop when one is set (Ui.stage), each bar's missed notes, TODAY'S PLAN's step, and the
// last thing Practice said. Everything else stays in LEARN's options (S).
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
        const left = v.counting && v.endsAt ? v.endsAt - nowS : v.leftS
        const t = left === null || left === undefined ? "" : left <= 0 ? ", time's up" : ", " + Words.clock(left) + " left"
        return "Step " + v.stepNo + " of " + v.steps + ": " + (v.plan === "paused" ? "paused" : Words.say(String(v.step || "").replace("● REC · ", ""))) + t
    }
    readonly property bool scored: v.score !== null && v.score !== undefined

    FxCount { id: score; value: stage.scored ? Number(stage.v.score) || 0 : 0 }
    readonly property real shownScore: score.shown

    component Value: ColumnLayout {  // a value in stage type and what it is, under it
        id: val
        property string value: "—"
        property string sub: ""
        property string tone: ""
        property int max: Ui.hero
        spacing: 0
        UiStageText {
            Layout.fillWidth: true; Layout.preferredWidth: 1
            Layout.fillHeight: true; Layout.preferredHeight: 1
            max: val.max
            min: Ui.title
            fitHeight: true
            verticalAlignment: Text.AlignBottom  // what it is sits right under it
            text: val.value
            tone: val.tone
        }
        UiText { Layout.fillWidth: true; visible: val.sub !== ""; role: "title"; font.bold: false; color: Ui.c.foreground; text: val.sub }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: Ui.gapS

        // ---- what's practiced
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.gapM
            UiStageText {
                Layout.fillWidth: true; Layout.preferredWidth: 1
                max: Math.round(Ui.stage * 0.8)
                min: Ui.bodyLarge
                text: stage.v.name || "Press SW5 to pick a Section"
                color: stage.v.name ? Ui.c.bright_foreground : Ui.c.foreground
            }
            UiButton {  // the rest (the Sections, the metronome, the guide, the bars by hand): LEARN's options
                text: "Options"; hint: "S"
                onClicked: stage.openPanel()
            }
            UiButton {  // TODAY'S PLAN (D74) from here: no panel to open first
                visible: stage.v.plan === "ready" || stage.v.plan === "paused"
                text: stage.v.plan === "paused" ? "Resume today's plan" : Ui.level >= 2 ? "Start today's plan" : "Start plan"
                icon: "play"; primary: true; tone: "cyan"
                onClicked: rig.shortsAction("plan", stage.v.plan === "paused" ? "resume" : "start")
            }
        }
        RowLayout {  // the sound it's played with (the preset stays loaded in bank 9), and TODAY'S PLAN's step
            Layout.fillWidth: true
            visible: stage.height >= Ui.dp(240) || stage.planLine !== ""  // a small tile keeps the room for the speed
            spacing: Ui.gapS
            UiIcon { visible: stage.height >= Ui.dp(240); name: "guitar"; size: Ui.title; color: Ui.c.foreground }
            UiText {
                Layout.fillWidth: true; Layout.preferredWidth: 1
                visible: stage.height >= Ui.dp(240)
                role: "title"; font.bold: false
                text: rig.state.tuning ? "Tuner" : rig.state.playing || "No sound loaded"
                color: rig.state.tuning ? Ui.c.yellow : Ui.c.foreground
            }
            UiIcon { visible: !!stage.v.rec; name: "record"; size: Ui.title; color: Ui.c.red; Accessible.name: "Recording" }
            UiText {
                Layout.fillWidth: !stage.v.rec
                Layout.maximumWidth: parent.width * 0.6
                visible: stage.planLine !== ""
                horizontalAlignment: Text.AlignRight
                role: "title"
                color: stage.v.rec ? Ui.c.red : Ui.c.cyan  // the MOCK TAKE's REC light (D104)
                text: stage.planLine
            }
        }

        // ---- the speed, and the last score beside it
        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.preferredHeight: 3
            spacing: Ui.gapXl
            Value {
                Layout.fillWidth: true; Layout.fillHeight: true; Layout.preferredWidth: 1
                value: stage.v.speed ? stage.v.speed + " %" : "—"
                sub: "speed"
            }
            Value {
                Layout.fillWidth: true; Layout.fillHeight: true; Layout.preferredWidth: 1
                max: stage.scored ? Math.round(Ui.hero * 0.7) : Ui.stage
                tone: stage.v.clean ? "good" : ""
                value: stage.scored ? String(Math.round(stage.shownScore)) : "Play it once"
                sub: !stage.scored ? "for your first score"
                     : (stage.v.clean ? "clean" : "last score") + (stage.v.scoreSpeed && stage.v.scoreSpeed !== stage.v.speed ? " at " + stage.v.scoreSpeed + " %" : "")
            }
        }

        // ---- clean passes in a row toward the next step, and the loop
        RowLayout {
            Layout.fillWidth: true
            Layout.preferredHeight: Math.round(Ui.stage * 1.1)
            visible: stage.roomy
            spacing: Ui.gapXl
            RowLayout {
                Layout.fillWidth: true; Layout.preferredWidth: 1
                spacing: Ui.gapS
                Accessible.role: Accessible.StaticText
                Accessible.name: (stage.v.cleanRun || 0) + " of " + (stage.v.cleanNeed || 3) + " clean passes in a row"
                Repeater {
                    model: stage.v.cleanNeed || 3
                    Rectangle {
                        required property int index
                        readonly property bool done: index < (stage.v.cleanRun || 0)
                        Layout.preferredWidth: Math.round(Ui.stage * 0.6); Layout.preferredHeight: Layout.preferredWidth
                        radius: width / 2
                        color: done ? Ui.c.green : Ui.c.selection
                        scale: 1
                        onDoneChanged: if (done && Fx.on) land.restart()
                        NumberAnimation on scale { id: land; running: false; from: 1.5; to: 1; duration: Fx.swap; easing.type: Fx.pop }
                        UiIcon { anchors.centerIn: parent; visible: parent.done; name: "check"; size: parent.width * 0.6; color: Ui.c.darker_background }
                    }
                }
                UiText { Layout.fillWidth: true; Layout.leftMargin: Ui.gapS; role: "title"; font.bold: false; color: Ui.c.foreground
                         text: "clean passes" + (stage.v.trainer ? " to go 5 % faster" : "") }
            }
            UiStageText {
                Layout.fillWidth: true; Layout.preferredWidth: 1
                visible: !!stage.v.where && stage.v.where !== "whole Section"
                max: Ui.stage; min: Ui.title
                text: stage.v.where || ""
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
                    Accessible.name: "Bar " + (index + 1)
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
