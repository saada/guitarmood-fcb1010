import QtQuick
import QtQuick.Layouts

// SHORTS → TODAY'S PLAN (plan.py, experiments D74): about 20 minutes built from the owner's own data,
// each step setting the Section, loop, speed and trainer itself. The steps and how far along they
// are, the step playing and its time left, and at the end what got better. On the pedal (bank 9):
// SW5 is NEXT STEP, SW1 pauses (and after a restart resumes), SW4/SW5 keep or discard a Take.
Rectangle {
    id: card
    objectName: "planCard"
    required property var c
    required property real u
    required property string fontFamily
    readonly property var st: rig.shorts && rig.shorts.plan ? rig.shorts.plan : ({})
    readonly property var p: st.plan || ({})
    readonly property var steps: p.steps || []
    readonly property var states: st.states || []
    readonly property string state_: st.state || ""
    readonly property bool going: state_ === "running" || state_ === "paused"
    readonly property var rc: st.recap || null
    property real nowS: Date.now() / 1000
    signal close()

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

    color: Qt.alpha(c.darker_background, 0.94)
    MouseArea { anchors.fill: parent; onClicked: card.close() }

    component Btn: Rectangle {
        id: btn
        property string text
        property color hue: card.c.accent
        property bool primary: false
        signal hit()
        implicitWidth: label.implicitWidth + 30 * card.u
        implicitHeight: label.implicitHeight + 16 * card.u
        radius: 8 * card.u
        color: primary ? Qt.rgba(hue.r, hue.g, hue.b, area.containsMouse ? 0.38 : 0.24) : area.containsMouse ? card.c.lighter_background : "transparent"
        border.width: Math.max(1, card.u)
        border.color: hue
        Text { id: label; anchors.centerIn: parent; text: btn.text; color: btn.primary ? card.c.bright_foreground : card.c.foreground
               font { family: card.fontFamily; pixelSize: 15 * card.u; bold: true; letterSpacing: 1 * card.u } }
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: btn.hit() }
    }

    Rectangle {
        anchors.centerIn: parent
        width: Math.min(parent.width - 40 * card.u, 680 * card.u)
        height: Math.min(parent.height - 24 * card.u, col.implicitHeight + 48 * card.u)
        radius: 16 * card.u
        color: card.c.background
        border.width: Math.max(1, 2 * card.u)
        border.color: card.going ? card.c.cyan : card.c.selection
        MouseArea { anchors.fill: parent }

        Scroller {
            anchors { fill: parent; margins: 24 * card.u }
            u: card.u; barColor: card.c.cyan
            contentHeight: col.implicitHeight
        ColumnLayout {
            id: col
            width: parent.width
            spacing: 12 * card.u

            RowLayout {
                Layout.fillWidth: true
                spacing: 12 * card.u
                Text { Layout.fillWidth: true; text: "TODAY'S PLAN"; color: card.c.cyan
                       font { family: card.fontFamily; pixelSize: 22 * card.u; bold: true; letterSpacing: 3 * card.u } }
                Text { text: card.leftText(card.st); color: card.st.up ? card.c.yellow : card.c.bright_foreground
                       font { family: card.fontFamily; pixelSize: 22 * card.u; bold: true } }
                Btn { text: "✕"; hue: card.c.selection; onHit: card.close() }
            }

            Text {  // what the plan is for, or why it can't run yet
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: card.state_ === "ready" ? "About " + Math.round(card.p.minutes || 0) + " minutes on " + (card.p.main_name || "your Section")
                                                + ", hands-free: each step sets the Section, loop, speed and trainer, and moves on when its time is up and the pass ends."
                      : card.state_ === "paused" ? "GuitarMood restarted mid-plan: RESUME (or SW1) sets this step up again, with its time so far."
                      : card.state_ === "done" ? "Done for today. What moved:"
                      : card.state_ === "stopped" ? "Stopped. What moved so far:"
                      : card.state_ === "running" ? "Playing step " + (card.st.step + 1) + " of " + card.steps.length + "." : ""
                color: card.c.foreground
                font { family: card.fontFamily; pixelSize: 14 * card.u }
            }
            Text {
                Layout.fillWidth: true
                visible: !!card.p.note
                wrapMode: Text.Wrap
                text: card.p.note || ""
                color: card.c.dark_foreground
                font { family: card.fontFamily; pixelSize: 13 * card.u }
            }

            Column {  // the summary, once it's over
                Layout.fillWidth: true
                visible: !!card.rc
                spacing: 4 * card.u
                Repeater {
                    model: card.rc ? card.rc.bests : []
                    Text { width: parent.width; wrapMode: Text.Wrap; text: modelData; color: card.c.green
                           font { family: card.fontFamily; pixelSize: 14 * card.u; bold: true } }
                }
                Repeater {
                    model: card.rc ? card.rc.lines : []
                    Text { width: parent.width; wrapMode: Text.Wrap; text: modelData
                           color: index === 0 ? card.c.bright_foreground : card.c.foreground
                           font { family: card.fontFamily; pixelSize: (index === 0 ? 16 : 13) * card.u; bold: index === 0 } }
                }
            }

            Column {  // the steps
                Layout.fillWidth: true
                spacing: 6 * card.u
                Repeater {
                    model: card.steps
                    Rectangle {
                        id: stepRow
                        required property var modelData
                        required property int index
                        readonly property string s: card.states[index] || "todo"
                        readonly property bool now: s === "now"
                        width: parent.width
                        height: stepCol.implicitHeight + 14 * card.u
                        radius: 8 * card.u
                        color: now ? Qt.alpha(card.c.cyan, 0.16) : "transparent"
                        border.width: Math.max(1, card.u)
                        border.color: now ? card.c.cyan : card.c.selection
                        opacity: s === "skipped" ? 0.55 : 1
                        RowLayout {
                            id: stepCol
                            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: 12 * card.u }
                            spacing: 12 * card.u
                            Text {  // done, skipped, stopped, now, or its number
                                Layout.alignment: Qt.AlignTop
                                Layout.preferredWidth: 22 * card.u
                                text: stepRow.s === "done" ? "✓" : stepRow.s === "skipped" ? "–" : stepRow.s === "stopped" ? "■"
                                      : stepRow.now ? "▶" : (index + 1)
                                color: stepRow.s === "done" ? card.c.green : stepRow.now ? card.c.cyan : card.c.muted
                                font { family: card.fontFamily; pixelSize: 16 * card.u; bold: true }
                            }
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 2 * card.u
                                Text { Layout.fillWidth: true; elide: Text.ElideRight
                                       text: modelData.title + (modelData.optional ? "  (optional)" : "")
                                       color: stepRow.now ? card.c.bright_foreground : card.c.foreground
                                       font { family: card.fontFamily; pixelSize: 14 * card.u; bold: true; letterSpacing: 1 * card.u } }
                                Text { Layout.fillWidth: true; wrapMode: Text.Wrap; text: modelData.what
                                       color: card.c.foreground; font { family: card.fontFamily; pixelSize: 13 * card.u } }
                                Text { Layout.fillWidth: true; wrapMode: Text.Wrap; visible: stepRow.now || card.state_ === "ready"
                                       text: modelData.why; color: card.c.dark_foreground; font { family: card.fontFamily; pixelSize: 12 * card.u } }
                            }
                            Text {
                                Layout.alignment: Qt.AlignTop
                                text: modelData.take ? "a Take" : modelData.passes === 1 ? "one pass" : modelData.minutes + " min"
                                color: card.c.dark_foreground
                                font { family: card.fontFamily; pixelSize: 13 * card.u }
                            }
                        }
                    }
                }
            }

            Flow {
                Layout.fillWidth: true
                spacing: 12 * card.u
                Btn { visible: card.state_ === "running"; text: "NEXT STEP  (SW5)"; primary: true; hue: card.c.cyan; onHit: rig.shortsAction("plan", "next") }
                Btn { visible: card.state_ === "paused"; text: "▶ RESUME  (SW1)"; primary: true; hue: card.c.cyan; onHit: rig.shortsAction("plan", "resume") }
                Btn { visible: card.going; text: "■ STOP"; hue: card.c.red; onHit: rig.shortsAction("plan", "stop") }
                Btn { visible: !card.going && card.steps.length > 0; primary: card.state_ === "ready"; hue: card.c.cyan
                      text: card.state_ === "ready" ? "▶ START TODAY'S PLAN" : "▶ A NEW PLAN"; onHit: rig.shortsAction("plan", "start") }
            }
            Text {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: "Pedal, bank 9: SW5 = next step · SW1 pauses (and resumes after a restart) · a Take waits for SW4 keep or SW5 discard."
                color: card.c.dark_foreground
                font { family: card.fontFamily; pixelSize: 12 * card.u }
            }
        }
        }
    }
}
