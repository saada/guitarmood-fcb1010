import QtQuick
import QtQuick.Layouts
import "words.js" as Words

// The results screen after each pass on LEARN's note highway (HighwayView.qml): how it went, in a glance from 2 m, and
// the one thing to do next, which a tap does. From highway_bridge's `results` (highway.pass_result):
//   the accuracy (stage type, counting up) with right / judged notes and how it stands against this Section's best at this
//   speed and level; the longest run and the timing lean (early or late, in words); the bars that cost the most (a tap
//   drills that bar); and the next step: speed up, level up or down, drill bars X–Y, slower.
// One bare % on the card, the accuracy (right ÷ judged): the trainer's speed says "speed", and the best is in the accuracy's
// own points (D106 follow-up). Coach's after-pass score isn't shown here; if it ever is, it reads "after-pass score n", with no %.
// A record or a clean pass gets its moment: its words by a trophy, a lit card and sparks (without motion: all but the sparks).
// The sound for it is Practice's own headphone cue (cues.py "clean" / "new-best", D100), played by the
// after-pass score at the loop's run-in, so the card adds none and nothing plays twice.
//
// Root API: r (the results map), levels (the Section has difficulty levels), guessed (an auto tab), reducedMotion, maxH (the
// room it may take: rows give way below it); signal act(kind, arg) (the bridge's nextStep), signal dismiss().
Rectangle {
    id: card
    property var r: ({})
    property bool levels: false
    property bool guessed: false  // the tab was auto-transcribed: wrong notes may be the tab's
    property bool reducedMotion: false
    property real maxH: parent ? parent.height : 600
    signal act(string kind, string arg)
    signal dismiss()

    readonly property bool record: !!r.new_best && !r.first_best && !r.partial
    readonly property bool delight: record || (!!r.clean && !r.partial)
    readonly property bool moves: !reducedMotion && Fx.on
    readonly property bool tiny: maxH < Ui.dp(230)   // one row: the number, the next step, close
    // what fits, from the parts' own heights: the facts (beside the number when wide, under it when
    // narrow), then the costly bars; the header, the number and the next step always
    readonly property bool wide: width >= Ui.dp(620)
    readonly property real avail: maxH - 2 * pad
    readonly property real hBase: headRow.implicitHeight + numCol.implicitHeight + nextRow.implicitHeight + 2 * col.spacing
    readonly property real hStats: factProbe.implicitHeight * (wide ? 2 : 1) + Ui.gapM
    readonly property real hWithStats: wide ? hBase - numCol.implicitHeight + Math.max(numCol.implicitHeight, hStats)
                                            : hBase + hStats + Ui.gapS
    readonly property bool roomStats: !tiny && avail >= hWithStats
    readonly property bool roomBars: !tiny && (r.bars || []).length > 0
                                     && avail >= (roomStats ? hWithStats : hBase) + barsCol.implicitHeight + col.spacing
    readonly property var next: r.next || ({ kind: "again", label: "AGAIN", why: "", arg: "" })
    readonly property string nextWords: Words.parts(next.label).map((x, i) => i ? x.toLowerCase() : Words.say(x)).join(", ")
    readonly property string nextIcon: next.kind === "slower" || next.kind === "level-down" ? "arrow-down"
                                       : next.kind === "speed-up" || next.kind === "level-up" ? "arrow-up" : next.kind === "film" ? "camera" : "play"
    readonly property string accTone: r.accuracy >= 90 ? "good" : r.accuracy >= 70 ? "warn" : "bad"
    readonly property bool hasBest: r.best_before !== null && r.best_before !== undefined

    implicitHeight: col.implicitHeight + 2 * pad
    readonly property real pad: Ui.level <= 1 ? Ui.gapM : Ui.gapXl
    radius: Ui.radiusL
    color: Qt.tint(Ui.c.background, Qt.alpha(Ui.c.darker_background, 0.6))
    border.width: delight ? Math.max(2, 2 * Ui.line) : Ui.line
    border.color: delight ? Ui.c.green : Ui.c.selection
    clip: true
    FxBackdrop { visible: card.delight; anchors.fill: parent; hue: Ui.c.green; energy: 1 }

    // a click anywhere on the card but its buttons keeps it (the owner may be reading it), and ends the count
    MouseArea { property var audit: "exempt"; anchors.fill: parent; acceptedButtons: Qt.LeftButton; onPressed: acc.skip() }
    readonly property bool counting: acc.counting
    FxCount { id: acc; value: card.r.accuracy !== undefined ? card.r.accuracy : 0 }

    component NextButton: UiButton {
        objectName: "nextStep"
        primary: true
        tone: "good"; icon: card.nextIcon
        text: card.nextWords
        Accessible.name: "Next step: " + card.nextWords
        onClicked: card.act(card.next.kind, card.next.arg || "")
    }
    component CloseButton: UiButton { icon: "close"; size: "s"; Accessible.name: "Close the results"; onClicked: card.dismiss() }

    ColumnLayout {
        id: col
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: card.pad }
        spacing: Ui.level <= 1 ? Ui.gapS : Ui.gapL

        // ---- a short window: one row
        RowLayout {
            Layout.fillWidth: true
            Layout.preferredHeight: Math.max(Ui.touchLarge, card.maxH - 2 * card.pad)
            visible: card.tiny
            spacing: Ui.gapM
            UiStageText {
                objectName: "resultsAccuracyTiny"
                Layout.fillWidth: true; Layout.preferredWidth: 2; Layout.fillHeight: true
                max: Ui.stage; min: Ui.title; fitHeight: true
                text: Math.round(acc.shown) + " %"
                tone: card.accTone
            }
            UiIcon { visible: card.record; name: "trophy"; size: Ui.headline; color: Ui.c.green; Accessible.name: "New best" }
            NextButton { objectName: "nextStepTiny"; Layout.fillWidth: true; Layout.preferredWidth: 3 }
            CloseButton {}
        }

        // ---- what this was; a record or a clean pass says so, big
        RowLayout {
            id: headRow
            visible: !card.tiny
            Layout.fillWidth: true
            spacing: Ui.gapM
            UiIcon { id: cup; visible: card.delight; name: card.record ? "trophy" : "check"; size: Ui.headline; color: Ui.c.green }
            UiText {
                objectName: "resultsTitle"
                Layout.fillWidth: true
                role: card.delight ? "headline" : "title"
                color: card.delight ? Ui.c.green : Ui.c.bright_foreground
                text: card.record ? "New best" : card.r.clean && !card.r.partial ? "Clean pass" : "Pass " + (card.r.pass_no || 1) + (card.r.partial ? ", cut short" : "")
            }
            UiText {
                objectName: "resultsAt"
                elide: Text.ElideNone
                text: [card.r.speed ? card.r.speed + " % speed" : "", card.levels ? "level " + (card.r.level || 1) : ""].filter(x => x).join(", ")
            }
            CloseButton {}
        }

        // ---- the number, and the facts beside it (under it on a narrow card)
        GridLayout {
            visible: !card.tiny
            Layout.fillWidth: true
            columns: card.wide ? 2 : 1
            columnSpacing: Ui.gapXl
            rowSpacing: Ui.gapS
            ColumnLayout {
                id: numCol
                Layout.fillWidth: true
                Layout.preferredWidth: 5
                spacing: 0
                UiStageText {
                    id: big
                    objectName: "resultsAccuracy"
                    Layout.fillWidth: true; Layout.preferredWidth: 1
                    Layout.preferredHeight: Math.round(Math.min(Ui.hero, card.maxH * 0.26) * 1.15)
                    max: Math.round(Math.min(Ui.hero, Math.max(Ui.stage, card.maxH * 0.26)))
                    min: Ui.headline; fitHeight: true
                    text: Math.round(acc.shown) + " %"
                    Accessible.name: "Accuracy " + acc.value + " %"
                    tone: card.accTone
                }
                UiText { Layout.fillWidth: true; role: "bodyLarge"; color: Ui.c.foreground; wrapMode: Text.Wrap; maximumLineCount: 2
                         text: (card.r.right || 0) + " of " + (card.r.total || 0) + " notes right" + (card.guessed ? " in a guessed tab" : "") }
                UiText { objectName: "resultsBest"; Layout.fillWidth: true; visible: card.hasBest; role: "bodyLarge"
                         color: card.r.delta > 0 ? Ui.c.green : Ui.c.foreground
                         text: !card.hasBest ? "" : card.r.delta === 0 ? "the same as your best" : Math.abs(card.r.delta) + (card.r.delta > 0 ? " better than your best of " : " under your best of ") + card.r.best_before }
            }
            GridLayout {
                Layout.fillWidth: true
                Layout.preferredWidth: 4
                Layout.alignment: Qt.AlignVCenter
                visible: card.roomStats && !card.tiny
                columns: card.wide ? 1 : 2
                rowSpacing: Ui.gapM; columnSpacing: Ui.gapL
                Fact { value: (card.r.best_streak || 0) + " in a row"; label: "your longest run" }
                Fact {
                    value: !card.r.tendency || card.r.tendency === "on time" ? "On time" : Math.abs(card.r.tendency_ms) + " ms " + card.r.tendency
                    label: !card.r.tendency || card.r.tendency === "on time" ? "neither early nor late" : card.r.tendency === "late" ? "play a little sooner" : "wait a little longer"
                    tone: card.r.tendency && card.r.tendency !== "on time" ? "" : "good"
                }
            }
        }

        // ---- the bars that cost the most: a tap drills one
        RowLayout {
            id: barsCol
            Layout.fillWidth: true
            visible: card.roomBars
            spacing: Ui.gapS
            UiText { elide: Text.ElideNone; text: "Drill" }
            UiFitRow {
                Layout.fillWidth: true
                spacing: Ui.gapS
                Repeater {
                    model: card.r.bars || []
                    UiButton {
                        required property var modelData
                        size: "s"
                        text: "Bar " + (modelData.bar + 1) + ": " + [modelData.miss ? modelData.miss + " missed" : "", modelData.wrong ? modelData.wrong + " wrong" : "",
                               !modelData.miss && !modelData.wrong ? (modelData.early >= modelData.late ? modelData.early + " early" : modelData.late + " late") : ""].filter(x => x).join(", ")
                        onClicked: card.act("drill", modelData.bar + "-" + modelData.bar)
                    }
                }
            }
        }

        // ---- the next step: one big button and why, and once more
        RowLayout {
            id: nextRow
            visible: !card.tiny
            Layout.fillWidth: true
            spacing: Ui.gapM
            NextButton {
                size: "l"
                Layout.fillWidth: true
                Layout.maximumWidth: Ui.dp(420)
            }
            UiButton {
                visible: card.next.kind !== "again"
                size: "l"; text: "Again"; icon: "restart"
                onClicked: card.act("again", "")
            }
            UiText {
                Layout.fillWidth: true
                visible: card.width >= Ui.dp(700)
                wrapMode: Text.Wrap; maximumLineCount: 2
                text: card.next.why || ""
            }
        }
    }

    // ---- the moment, once: the number counts up; a record's sparks fly from it as it lands
    FxBurst { id: sparks; anchors.fill: parent }
    Timer { id: landed; interval: Fx.show * 0.6; onTriggered: { sparks.burst(col.x + big.width * 0.3, col.y + numCol.parent.y + big.height / 2, Ui.c.green, 26)
                                                               sparks.burst(col.x + cup.width, col.y + cup.height, Ui.c.yellow, 14) } }
    property string played: ""   // the pass whose moment was shown: a redraw doesn't play it again
    onVisibleChanged: celebrate()
    onRChanged: celebrate()
    function celebrate() {
        const key = visible ? JSON.stringify([r.pass_no, r.accuracy, r.total]) : ""
        if (key === played) return
        played = key
        if (key === "") { landed.stop(); return }
        if (!moves) { acc.skip(); return }
        acc.play(0)
        if (delight) landed.restart()
    }

    Fact { id: factProbe; visible: false; value: "30 in a row"; label: "your longest run" }  // measures a fact's height

    component Fact: ColumnLayout {
        id: fact
        property string label: ""
        property string value: ""
        property string tone: ""
        Layout.fillWidth: true
        spacing: 0
        UiStageText {
            Layout.fillWidth: true; Layout.preferredWidth: 1
            max: Math.round(Math.min(Ui.stage * 0.6, Math.max(Ui.title, card.maxH * 0.07))); min: Ui.bodyLarge
            text: fact.value
            tone: fact.tone
        }
        UiText { Layout.fillWidth: true; text: fact.label }
    }
}
