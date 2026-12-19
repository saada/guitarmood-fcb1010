import QtQuick
import QtQuick.Layouts

// The card after each pass on LEARN's note highway (HighwayView.qml): how it went, in a glance from 2 m,
// and the one thing to do next, which a tap does. From highway_bridge's `results` (highway.pass_result):
//   ACCURACY (stage type) with right / judged notes, the best streak, the timing tendency (early or late,
//   with an arrow, not only a colour), against this Section's best at this speed and level, the bars that
//   cost the most (a tap drills that bar), and NEXT: speed up, level up or down, drill bars X–Y, slower.
// One bare % on the card, the accuracy (right ÷ judged): the trainer's speed says SPEED ("AT 85 % SPEED"),
// and the best and its difference are in the accuracy's own points (D106 follow-up). Coach's after-pass
// score isn't shown here; if it ever is, it reads "AFTER-PASS SCORE n", with no %.
// A personal best or a clean pass gets its moment: a badge and sparks (reducedMotion: the badge alone).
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

    readonly property bool delight: !!r.new_best && !r.first_best && !r.partial || (!!r.clean && !r.partial)
    readonly property bool tiny: maxH < Ui.dp(230)   // one row: the number, the next step, close
    // what fits, from the parts' own heights: the facts (beside the number when wide, under it when
    // narrow), then the costly bars; the header, the number and the next step always
    readonly property bool wide: width >= Ui.dp(620)
    readonly property real avail: maxH - 2 * pad
    readonly property real hBase: headRow.implicitHeight + numCol.implicitHeight + nextRow.implicitHeight + 2 * col.spacing
    readonly property real hStats: 2 * factProbe.implicitHeight + Ui.gapM
    readonly property real hWithStats: wide ? hBase - numCol.implicitHeight + Math.max(numCol.implicitHeight, hStats)
                                            : hBase + hStats + Ui.gapS
    readonly property bool roomStats: !tiny && avail >= hWithStats
    readonly property bool roomBars: !tiny && (r.bars || []).length > 0
                                     && avail >= (roomStats ? hWithStats : hBase) + barsCol.implicitHeight + col.spacing
    readonly property var next: r.next || ({ kind: "again", label: "AGAIN", why: "", arg: "" })
    readonly property string tendencyWords: !r.tendency || r.tendency === "on time" ? "ON TIME"
                                           : r.tendency === "early" ? "◂ " + Math.abs(r.tendency_ms) + " ms EARLY"
                                           : Math.abs(r.tendency_ms) + " ms LATE ▸"

    implicitHeight: col.implicitHeight + 2 * pad
    readonly property real pad: Ui.level <= 1 ? Ui.gapM : Ui.gapL
    radius: Ui.radiusL
    color: Qt.tint(Ui.c.background, Qt.alpha(Ui.c.darker_background, 0.6))
    border.width: Math.max(2, 2 * Ui.line)
    border.color: delight ? Ui.c.green : Ui.c.selection
    clip: true

    // a click anywhere on the card but its buttons keeps it (the owner may be reading it)
    MouseArea { property var audit: "exempt"; anchors.fill: parent; acceptedButtons: Qt.LeftButton }

    ColumnLayout {
        id: col
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: card.pad }
        spacing: Ui.level <= 1 ? Ui.gapS : Ui.gapM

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
                text: (card.r.accuracy !== undefined ? card.r.accuracy : 0) + " %" + (card.r.new_best && !card.r.first_best ? " ★" : "")
                tone: card.r.accuracy >= 90 ? "good" : card.r.accuracy >= 70 ? "warn" : "bad"
            }
            UiButton {
                Layout.fillWidth: true; Layout.preferredWidth: 3
                size: "m"; primary: true
                tone: card.next.kind === "level-down" || card.next.kind === "slower" ? "warn" : "good"
                text: "▶ " + card.next.label
                onClicked: card.act(card.next.kind, card.next.arg || "")
            }
            UiButton { text: "✕"; size: "s"; Accessible.name: "Close the results"; onClicked: card.dismiss() }
        }

        // ---- the pass, its badge, close
        RowLayout {
            id: headRow
            visible: !card.tiny
            Layout.fillWidth: true
            spacing: Ui.gapS
            UiText {
                Layout.fillWidth: true
                role: "label"; color: Ui.c.dark_foreground
                wrapMode: Text.Wrap; maximumLineCount: 2  // a narrow card: the speed and the guess, on two lines
                text: "PASS " + (card.r.pass_no || 1) + (card.r.speed ? " · AT " + card.r.speed + " % SPEED" : "")
                      + (card.levels ? " · LEVEL " + (card.r.level || 1) : "") + (card.r.partial ? " · CUT SHORT" : "") + (card.guessed ? " · AUTO TAB (GUESSED)" : "")
            }
            UiChip {
                objectName: "resultsBadge"
                visible: card.delight || !!card.r.first_best
                text: card.r.new_best && !card.r.first_best ? "★ NEW BEST" : card.r.clean ? "✓ CLEAN PASS" : "FIRST SCORE HERE"
                tone: card.r.first_best && !card.r.clean ? "info" : "good"; filled: true
            }
            UiButton { text: "✕"; size: "s"; Accessible.name: "Close the results"; onClicked: card.dismiss() }
        }

        // ---- the number, and the four facts beside it (under it on a narrow card)
        GridLayout {
            visible: !card.tiny
            Layout.fillWidth: true
            columns: card.wide ? 2 : 1
            columnSpacing: Ui.gapXl
            rowSpacing: Ui.gapS
            ColumnLayout {
                id: numCol
                Layout.fillWidth: true
                Layout.preferredWidth: 4
                spacing: 0
                UiText { Layout.fillWidth: true; role: "label"; text: "ACCURACY"; color: Ui.c.dark_foreground }
                UiStageText {
                    id: big
                    objectName: "resultsAccuracy"
                    Layout.fillWidth: true; Layout.preferredWidth: 1
                    Layout.preferredHeight: Math.round(Math.min(Ui.hero, card.maxH * 0.26) * 1.15)
                    max: Math.round(Math.min(Ui.hero, Math.max(Ui.stage, card.maxH * 0.26)))
                    min: Ui.headline; fitHeight: true
                    text: (card.r.accuracy !== undefined ? card.r.accuracy : 0) + " %"
                    tone: card.r.accuracy >= 90 ? "good" : card.r.accuracy >= 70 ? "warn" : "bad"
                }
                UiText { Layout.fillWidth: true; role: "bodyLarge"; color: Ui.c.foreground; wrapMode: Text.Wrap; maximumLineCount: 2
                         text: (card.r.right || 0) + " of " + (card.r.total || 0) + " notes right" + (card.r.hit !== undefined ? " · " + card.r.hit + " on time" : "") }
            }
            UiGrid {
                Layout.fillWidth: true
                Layout.preferredWidth: 5
                visible: card.roomStats && !card.tiny
                minCell: 170
                maxColumns: 2
                Fact { label: "BEST STREAK"; value: String(card.r.best_streak || 0) }
                Fact { label: "TIMING"; value: card.tendencyWords; tone: card.r.tendency === "on time" ? "good" : "info" }
                Fact {
                    label: card.r.best_before === null || card.r.best_before === undefined ? "YOUR BEST HERE"
                           : "VS YOUR BEST OF " + card.r.best_before
                    value: card.r.best_before === null || card.r.best_before === undefined ? "THIS PASS"
                           : card.r.delta === 0 ? "SAME" : (card.r.delta > 0 ? "+" : "−") + Math.abs(card.r.delta)
                    tone: card.r.delta > 0 ? "good" : ""
                }
                Fact { label: "MISSED · WRONG"; value: (card.r.miss || 0) + " · " + (card.r.wrong || 0) }
            }
        }

        // ---- the bars that cost the most: a tap drills one
        ColumnLayout {
            id: barsCol
            Layout.fillWidth: true
            visible: card.roomBars
            spacing: Ui.gapXs
            UiText { Layout.fillWidth: true; role: "label"; text: "COST THE MOST · TAP TO DRILL"; color: Ui.c.dark_foreground }
            UiFitRow {
                Layout.fillWidth: true
                spacing: Ui.gapS
                Repeater {
                    model: card.r.bars || []
                    UiButton {
                        required property var modelData
                        size: "s"; tone: "warn"
                        text: "BAR " + (modelData.bar + 1) + " · " + [modelData.miss ? modelData.miss + " missed" : "", modelData.wrong ? modelData.wrong + " wrong" : "",
                                                                     modelData.late ? modelData.late + " late" : "", modelData.early ? modelData.early + " early" : ""].filter(x => x).join(", ")
                        onClicked: card.act("drill", modelData.bar + "-" + modelData.bar)
                    }
                }
            }
        }

        // ---- the next step: one big button, and AGAIN
        RowLayout {
            id: nextRow
            visible: !card.tiny
            Layout.fillWidth: true
            spacing: Ui.gapM
            UiButton {
                objectName: "nextStep"
                Layout.fillWidth: true
                Layout.maximumWidth: Ui.dp(520)
                size: "l"; primary: true
                tone: card.next.kind === "level-down" || card.next.kind === "slower" ? "warn" : "good"
                text: "▶ " + card.next.label
                Accessible.name: "Next step: " + card.next.label
                onClicked: card.act(card.next.kind, card.next.arg || "")
            }
            UiButton {
                visible: card.next.kind !== "again"
                size: "l"; text: "AGAIN"
                onClicked: card.act("again", "")
            }
            UiText {
                Layout.fillWidth: true
                visible: card.width >= Ui.dp(700)
                role: "body"; color: Ui.c.foreground
                wrapMode: Text.Wrap; maximumLineCount: 2
                text: card.next.why || ""
            }
        }
    }

    // ---- the delight: sparks out of the number, once (reducedMotion: the badge and border alone)
    Item {
        id: sparks
        x: big.x + col.x + big.width * 0.2
        y: col.y + big.y + big.height / 2
        property real p: 0  // 0 .. 1 over the burst
        visible: p > 0 && p < 1
        Repeater {
            model: 14
            Rectangle {
                required property int index
                readonly property real ang: index / 14 * 2 * Math.PI + 0.3
                readonly property real d: sparks.p * Math.min(card.width, card.height) * 0.42 * (0.7 + 0.3 * ((index * 7) % 5) / 4)
                width: Math.max(5, Ui.dp(8)); height: width; radius: width / 2
                color: [Ui.c.green, "#009E73", Ui.c.yellow, Ui.c.cyan][index % 4]
                opacity: 1 - sparks.p
                x: Math.cos(ang) * d - width / 2
                y: Math.sin(ang) * d - height / 2
            }
        }
        NumberAnimation on p { id: spread; running: false; from: 0.001; to: 1; duration: 700; easing.type: Easing.OutCubic }
    }
    onVisibleChanged: celebrate()
    onRChanged: celebrate()
    function celebrate() {
        if (!visible || !delight || reducedMotion) return
        spread.restart()
    }

    Fact { id: factProbe; visible: false; label: "BEST STREAK"; value: "30" }  // measures a fact's height

    component Fact: ColumnLayout {
        id: fact
        property string label: ""
        property string value: ""
        property string tone: ""
        Layout.fillWidth: true
        spacing: 0
        UiText { Layout.fillWidth: true; role: "label"; text: fact.label; color: Ui.c.dark_foreground }
        UiStageText {
            Layout.fillWidth: true; Layout.preferredWidth: 1
            max: Math.round(Math.min(Ui.stage * 0.6, Math.max(Ui.title, card.maxH * 0.07))); min: Ui.bodyLarge
            text: fact.value
            tone: fact.tone
        }
    }
}
