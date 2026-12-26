import QtQuick
import QtQuick.Layouts
import "words.js" as Words

// Today's plan as a short line of stops (D119): done ones checked, the one playing lit, the rest numbered, joined by the
// way between them. With room each stop has its name and minutes; without, only the stops.
//   LearnQuest { Layout.fillWidth: true; steps: plan.steps; states: st.states }
Item {
    id: quest
    objectName: "learnQuest"
    property var steps: []
    property var states: []
    property bool named: width >= steps.length * Ui.dp(96)
    readonly property real stop: Ui.dp(30)
    readonly property real cell: steps.length ? width / steps.length : width
    implicitHeight: named ? stop + Ui.gapXs + names.height : stop
    function stateOf(i) { return (states || [])[i] || "todo" }

    Repeater {
        model: quest.steps
        Item {
            id: st
            required property var modelData
            required property int index
            readonly property string s: quest.stateOf(index)
            readonly property bool now: s === "now"
            x: index * quest.cell; width: quest.cell; height: quest.height
            opacity: s === "skipped" ? 0.55 : 1
            Accessible.role: Accessible.StaticText
            Accessible.name: "Step " + (index + 1) + ", " + Words.say(modelData.title) + (now ? ", now" : s === "done" ? ", done" : "")
            Rectangle {  // the way to the next stop, lit once this one's done
                visible: st.index < quest.steps.length - 1
                x: quest.stop + Ui.gapXs; y: (quest.stop - height) / 2
                width: st.width - quest.stop - 2 * Ui.gapXs; height: Math.max(2, Ui.dp(3)); radius: height / 2
                color: st.s === "done" ? Ui.c.green : Ui.c.selection
            }
            Rectangle {
                width: quest.stop; height: quest.stop; radius: width / 2
                color: st.now ? Ui.c.cyan : st.s === "done" ? Qt.alpha(Ui.c.green, 0.22) : Ui.c.selection
                UiIcon { anchors.centerIn: parent; visible: st.s === "done"; name: "check"; size: quest.stop * 0.58; color: Ui.c.green }
                UiText { anchors.centerIn: parent; visible: st.s !== "done"; role: "body"; font.bold: true; elide: Text.ElideNone
                         text: st.index + 1; color: st.now ? Ui.c.darker_background : Ui.c.bright_foreground }
            }
            Column {
                visible: quest.named
                y: quest.stop + Ui.gapXs; width: st.width - Ui.gapS
                UiText { width: parent.width; role: "body"; font.bold: st.now; wrapMode: Text.WordWrap; maximumLineCount: 2
                         text: Words.say(st.modelData.title); color: st.now ? Ui.c.bright_foreground : Ui.c.foreground }
            }
        }
    }
    Item { id: names; height: (quest.cell >= Ui.dp(170) ? 1 : 2) * Math.ceil(Ui.body * 1.35) }  // a narrow stop keeps two lines: nothing moves as the plan does
}
