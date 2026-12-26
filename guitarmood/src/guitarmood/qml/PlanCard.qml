import QtQuick
import QtQuick.Layouts
import "words.js" as Words

// SHORTS → TODAY'S PLAN (plan.py, experiments D74): about 20 minutes built from the owner's own data,
// each step setting the Section, loop, speed and trainer itself. The steps and how far along they
// are, the step playing and its time left, and at the end what got better. On the pedal (bank 9):
// SW5 is NEXT STEP, SW1 pauses (and after a restart resumes), SW4/SW5 keep or discard a Take.
//
// A UiModal (D94): the steps scroll, start / next step / stop stay in the footer, the time left sits under the title.
// The steps are one line down the card, as on LEARN's home (LearnQuest); a step says why it's there when it plays or is clicked.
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

    readonly property string leftText: {  // counted down here while Practice plays, as SHORTS last heard it otherwise
        if (!going) return ""
        const left = st.counting && st.ends_at ? st.ends_at - nowS : st.left_s
        return left === null || left === undefined ? "" : left <= 0 ? "Time's up" : Words.clock(left) + " left"
    }
    property int open: -1   // the step whose reason is shown: the one playing, or the one clicked
    onVisibleChanged: open = -1
    Timer { interval: 1000; repeat: true; running: card.visible && !!card.st.counting; onTriggered: card.nowS = Date.now() / 1000 }

    title: "Today's plan"
    subtitle: Ui.short ? "" : state_ === "done" ? "Done for today" : state_ === "stopped" ? "Stopped" : going ? leftText
              : Words.minutes(p.minutes) + " on " + (p.main_name || "your Section") + ", hands-free"
    accent: Ui.c.cyan
    maxWidth: 820
    fitContent: true
    dismissOnScrim: true
    footerInline: true
    footerText: state_ === "paused" ? "Resume sets this step up again where you left it." : going ? "On the pedal, SW5 is the next step and SW1 pauses." : ""

    actions: [
        UiButton { visible: card.state_ === "running"; text: "Next step"; icon: "arrow-right"; hint: "SW5"; primary: true; tone: "cyan"; action: true
                   onClicked: rig.shortsAction("plan", "next") },
        UiButton { visible: card.state_ === "paused"; text: "Resume"; icon: "play"; hint: "SW1"; primary: true; tone: "cyan"; action: true
                   onClicked: rig.shortsAction("plan", "resume") },
        // D104: the plan's over: stop the rig, finish the queue, see the day (session_bridge.py)
        UiButton { visible: (card.state_ === "done" || card.state_ === "stopped") && !!session; text: "Done for today"; hint: "SW10 ×3"
                   primary: true; tone: "green"; action: true; onClicked: session.done("button") },
        UiButton { visible: !card.going && card.steps.length > 0; primary: card.state_ === "ready"; tone: "cyan"; action: true
                   icon: "play"; text: card.state_ === "ready" ? "Start" : "New plan"; onClicked: rig.shortsAction("plan", "start") },
        UiButton { visible: card.going; text: "Stop"; icon: "stop"; action: true; onClicked: rig.shortsAction("plan", "stop") }
    ]

    Repeater {  // the guards (plan.py, D104): back after days off, a jump in practice minutes
        model: card.p.guards || []
        UiText { required property var modelData; Layout.fillWidth: true; wrapMode: Text.WordWrap
                 tone: modelData.tone; font.bold: modelData.tone === "warn"; text: modelData.text }
    }
    UiText {
        Layout.fillWidth: true
        visible: !!card.p.note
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

    ColumnLayout {  // the steps, top to bottom, the way from one to the next drawn between them; a click says why a step is there
        Layout.fillWidth: true
        spacing: 0
        Repeater {
            model: card.steps
            Item {
                id: stepRow
                required property var modelData
                required property int index
                readonly property string s: card.states[index] || "todo"
                readonly property bool now: s === "now"
                readonly property bool more: card.open === index || (now && card.open < 0)
                readonly property real stop: Ui.dp(30)
                Layout.fillWidth: true
                implicitHeight: Math.max(stop, stepBody.implicitHeight) + Ui.gapL
                opacity: s === "skipped" ? 0.55 : 1
                Accessible.role: Accessible.Button
                Accessible.name: Words.say(modelData.title) + ": why it's in the plan"
                Rectangle {
                    visible: stepRow.index < card.steps.length - 1
                    x: (stepRow.stop - width) / 2; y: stepRow.stop + Ui.gapXs
                    width: Math.max(2, Ui.dp(3)); height: parent.height - stepRow.stop - 2 * Ui.gapXs; radius: width / 2
                    color: stepRow.s === "done" ? Ui.c.green : Ui.c.selection
                }
                Rectangle {  // done, now, skipped, or its number
                    width: stepRow.stop; height: width; radius: width / 2
                    color: stepRow.now ? Ui.c.cyan : stepRow.s === "done" ? Qt.alpha(Ui.c.green, 0.22) : Ui.c.selection
                    UiIcon { anchors.centerIn: parent; visible: stepRow.s === "done"; name: "check"; size: parent.width * 0.58; color: Ui.c.green }
                    UiText { anchors.centerIn: parent; visible: stepRow.s !== "done"; font.bold: true; elide: Text.ElideNone
                             text: stepRow.index + 1; color: stepRow.now ? Ui.c.darker_background : Ui.c.bright_foreground }
                }
                ColumnLayout {
                    id: stepBody
                    anchors { left: parent.left; right: parent.right; leftMargin: stepRow.stop + Ui.gapM }
                    spacing: 0
                    RowLayout {
                        Layout.fillWidth: true
                        Layout.minimumHeight: stepRow.stop
                        spacing: Ui.gapM
                        UiText { Layout.fillWidth: true; role: "bodyLarge"; font.bold: true
                                 text: Words.say(stepRow.modelData.title) + (stepRow.modelData.optional ? " (optional)" : "")
                                 color: stepRow.now ? Ui.c.bright_foreground : Ui.c.foreground }
                        UiText { elide: Text.ElideNone
                                 text: stepRow.modelData.take ? "one Take" : stepRow.modelData.passes === 1 ? "one pass" : stepRow.modelData.minutes + " min" }
                    }
                    Flow {  // the Section, its bars, how fast
                        Layout.fillWidth: true
                        spacing: Ui.gapL
                        Repeater { model: Words.parts(stepRow.modelData.what)
                                   UiText { required property string modelData; width: Math.min(implicitWidth, parent ? parent.width : implicitWidth); text: modelData } }
                    }
                    UiText { Layout.fillWidth: true; Layout.topMargin: Ui.gapXs; wrapMode: Text.WordWrap; visible: stepRow.more; text: stepRow.modelData.why
                             color: Ui.c.light_foreground }
                }
                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: card.open = card.open === stepRow.index ? -1 : stepRow.index }
            }
        }
    }
}
