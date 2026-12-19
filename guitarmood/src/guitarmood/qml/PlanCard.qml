import QtQuick
import QtQuick.Layouts

// SHORTS → TODAY'S PLAN (plan.py, experiments D74): about 20 minutes built from the owner's own data,
// each step setting the Section, loop, speed and trainer itself. The steps and how far along they
// are, the step playing and its time left, and at the end what got better. On the pedal (bank 9):
// SW5 is NEXT STEP, SW1 pauses (and after a restart resumes), SW4/SW5 keep or discard a Take.
//
// A UiModal (D94): the steps scroll, START / NEXT STEP / STOP stay in the footer, the time left sits
// under the title. A big window (l, xl) shows the steps two to a row, read left to right.
UiModal {
    id: card
    objectName: "planCard"
    readonly property var st: rig.shorts && rig.shorts.plan ? rig.shorts.plan : ({})
    readonly property var p: st.plan || ({})
    readonly property var steps: p.steps || []
    readonly property var states: st.states || []
    readonly property string state_: st.state || ""
    readonly property bool going: state_ === "running" || state_ === "paused"
    readonly property var rc: st.recap || null
    property real nowS: Date.now() / 1000

    // the step's time left: counted down here while Practice plays, as SHORTS last heard it otherwise
    function leftText(s) {
        if (!s || (s.state !== "running" && s.state !== "paused")) return ""
        var left = s.counting && s.ends_at ? s.ends_at - nowS : s.left_s
        if (left === null || left === undefined) return ""
        if (left <= 0) return "time's up"
        left = Math.round(left)
        return Math.floor(left / 60) + ":" + String(left % 60).padStart(2, "0") + " left"
    }
    Timer { interval: 1000; repeat: true; running: card.visible && !!card.st.counting; onTriggered: card.nowS = Date.now() / 1000 }

    title: "TODAY'S PLAN"
    subtitle: Ui.short ? "" : "About 20 minutes, hands-free, built from your own passes"
    accent: Ui.c.cyan
    maxWidth: Ui.level >= 3 ? 1200 : 820
    fitContent: true
    dismissOnScrim: true
    footerInline: true
    footerText: "Pedal, bank 9: SW5 = next step · SW1 pauses (and resumes after a restart) · a Take waits for SW4 keep or SW5 discard."

    tools: UiChip {  // the step's time left
        visible: text !== ""
        text: card.leftText(card.st)
        tone: card.st.up ? "warn" : "info"
        filled: true
    }

    actions: [
        UiButton { visible: card.state_ === "running"; text: "NEXT STEP"; hint: "SW5"; primary: true; tone: "cyan"; action: true
                   onClicked: rig.shortsAction("plan", "next") },
        UiButton { visible: card.state_ === "paused"; text: "▶ RESUME"; hint: "SW1"; primary: true; tone: "cyan"; action: true
                   onClicked: rig.shortsAction("plan", "resume") },
        UiButton { visible: !card.going && card.steps.length > 0; primary: card.state_ === "ready"; tone: "cyan"; action: true
                   text: card.state_ === "ready" ? "▶ START TODAY'S PLAN" : "▶ A NEW PLAN"; onClicked: rig.shortsAction("plan", "start") },
        UiButton { visible: card.going; text: "■ STOP"; tone: "bad"; action: true; onClicked: rig.shortsAction("plan", "stop") },
        // D104: the plan's over: stop the rig, finish the queue, see the day (session_bridge.py)
        UiButton { visible: (card.state_ === "done" || card.state_ === "stopped") && !!session; text: "DONE FOR TODAY"; hint: "SW10 ×3"
                   tone: "green"; action: true; onClicked: session.done("button") }
    ]

    UiText {  // what the plan is for, or why it can't run yet
        Layout.fillWidth: true
        visible: text !== ""
        wrapMode: Text.WordWrap
        text: card.state_ === "ready" ? "About " + Math.round(card.p.minutes || 0) + " minutes on " + (card.p.main_name || "your Section")
                                        + ", hands-free: each step sets the Section, loop, speed and trainer, and moves on when its time is up and the pass ends."
              : card.state_ === "paused" ? "GuitarMood restarted mid-plan: RESUME (or SW1) sets this step up again, with its time so far."
              : card.state_ === "done" ? "Done for today. What moved:"
              : card.state_ === "stopped" ? "Stopped. What moved so far:"
              : card.state_ === "running" ? "Playing step " + (card.st.step + 1) + " of " + card.steps.length + "." : ""
    }
    Repeater {  // the guards (plan.py, D104): back after days off, a jump in practice minutes
        model: card.p.guards || []
        UiText { required property var modelData; Layout.fillWidth: true; wrapMode: Text.WordWrap
                 tone: modelData.tone; font.bold: modelData.tone === "warn"; text: (modelData.tone === "warn" ? "⚠ " : "") + modelData.text }
    }
    UiText {
        Layout.fillWidth: true
        visible: !!card.p.note
        role: "caption"
        wrapMode: Text.WordWrap
        text: card.p.note || ""
    }

    ColumnLayout {  // the summary, once it's over
        Layout.fillWidth: true
        visible: !!card.rc
        spacing: Ui.gapXs
        Repeater {
            model: card.rc ? card.rc.bests : []
            UiText { required property var modelData; Layout.fillWidth: true; wrapMode: Text.WordWrap; text: modelData
                     color: Ui.c.green; font.bold: true }
        }
        Repeater {
            model: card.rc ? card.rc.lines : []
            UiText { required property var modelData; required property int index
                     Layout.fillWidth: true; wrapMode: Text.WordWrap; text: modelData
                     role: index === 0 ? "bodyLarge" : "body"
                     color: index === 0 ? Ui.c.bright_foreground : Ui.c.foreground; font.bold: index === 0 }
        }
    }

    UiGrid {  // the steps: one column, two on a big window
        Layout.fillWidth: true
        minCell: 460; maxColumns: Ui.level >= 3 ? 2 : 1
        equalHeights: false  // a step's height follows its wrapped words (uniform heights measured them unwrapped)
        rowSpacing: Ui.gapS
        Repeater {
            model: card.steps
            Rectangle {
                id: stepRow
                required property var modelData
                required property int index
                readonly property string s: card.states[index] || "todo"
                readonly property bool now: s === "now"
                Layout.fillWidth: true
                Layout.fillHeight: true
                implicitHeight: stepBody.implicitHeight + 2 * Ui.gapS
                radius: Ui.radiusM
                color: now ? Qt.alpha(Ui.c.cyan, 0.16) : "transparent"
                border.width: Ui.line
                border.color: now ? Ui.c.cyan : Ui.c.selection
                opacity: s === "skipped" ? 0.55 : 1
                RowLayout {
                    id: stepBody
                    anchors { left: parent.left; right: parent.right; top: parent.top; margins: Ui.gapS; leftMargin: Ui.gapM; rightMargin: Ui.gapM }
                    spacing: Ui.gapM
                    UiText {  // done, skipped, stopped, now, or its number
                        Layout.alignment: Qt.AlignTop
                        Layout.preferredWidth: Ui.dp(22)
                        role: "bodyLarge"; font.bold: true; elide: Text.ElideNone
                        text: stepRow.s === "done" ? "✓" : stepRow.s === "skipped" ? "–" : stepRow.s === "stopped" ? "■"
                              : stepRow.now ? "▶" : (stepRow.index + 1)
                        color: stepRow.s === "done" ? Ui.c.green : stepRow.now ? Ui.c.cyan : Ui.c.muted
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: Ui.gapXs / 2
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: Ui.gapS
                            UiText { Layout.fillWidth: true; role: "label"
                                     text: stepRow.modelData.title + (stepRow.modelData.optional ? "  (optional)" : "")
                                     color: stepRow.now ? Ui.c.bright_foreground : Ui.c.foreground }
                            UiText {
                                role: "caption"; elide: Text.ElideNone
                                text: stepRow.modelData.take ? "a Take" : stepRow.modelData.passes === 1 ? "one pass" : stepRow.modelData.minutes + " min"
                            }
                        }
                        UiText { Layout.fillWidth: true; wrapMode: Text.WordWrap; text: stepRow.modelData.what }
                        UiText { Layout.fillWidth: true; wrapMode: Text.WordWrap; role: "caption"
                                 visible: stepRow.now || card.state_ === "ready"; text: stepRow.modelData.why }
                    }
                }
            }
        }
    }
}
