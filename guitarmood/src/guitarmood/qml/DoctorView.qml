import QtQuick
import QtQuick.Layouts

// DOCTOR (doctor.py, doctor_bridge.py): one cause and one fix, in plain words at full size, a button
// that does the fix where software can, the signal from the guitar to the headphones, and what was
// checked. Self-contained: it reads the `doctor` and `health` context properties and nothing else, so
// it mounts as a full-height page or inside a sheet (DoctorSheet.qml). README-UI.md has its API.
//
//   DoctorView { anchors.fill: parent; onOpenPanel: name => win[name + "Open"] = true }
//
// Root API: signal openPanel(string name) ("drops": the full log), property bool showDrops (the last
// few drops and cuts under the checks), property int recent (how many).
Item {
    id: view
    readonly property var d: typeof doctor !== "undefined" ? doctor : null
    readonly property var h: typeof health !== "undefined" ? health : null
    readonly property string level: d ? d.level : "ok"
    readonly property var findings: d ? d.findings : []
    readonly property var events: h && showDrops ? h.events.slice(0, recent) : []
    property bool showDrops: true
    property int recent: 3
    signal openPanel(string name)

    function hue(lv) {
        return lv === "stop" || lv === "bad" ? Ui.c.red : lv === "warn" ? Ui.c.orange : lv === "ok" ? Ui.c.green : Ui.c.dark_foreground
    }
    function glyph(lv) { return lv === "ok" ? "✓" : lv === "warn" ? "!" : lv === "bad" || lv === "stop" ? "✕" : "–" }
    function word(lv) { return lv === "stop" ? "STOPS THE SOUND" : lv === "warn" ? "WORTH A LOOK" : "ALL GOOD" }

    implicitHeight: scroll.implicitHeight

    UiScroll {
        id: scroll
        anchors.fill: parent
        spacing: Ui.gapM

        // ------------------------------------------------ the verdict: one cause, one fix
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: verdict.implicitHeight + 2 * Ui.gapL
            radius: Ui.radiusL
            color: Qt.alpha(view.hue(view.level), 0.12)
            border.width: Math.max(2, 2 * Ui.line)
            border.color: view.hue(view.level)
            ColumnLayout {
                id: verdict
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: Ui.gapL }
                spacing: Ui.gapS
                RowLayout {
                    Layout.fillWidth: true
                    spacing: Ui.gapS
                    UiText { role: "label"; text: "● " + view.word(view.level); color: view.hue(view.level) }
                    UiText {
                        Layout.fillWidth: true
                        role: "caption"
                        horizontalAlignment: Text.AlignRight
                        visible: !!view.d && view.d.since > 0
                        text: view.d && view.d.since > 0 ? "for " + (view.d.since < 90 ? view.d.since + " s" : Math.round(view.d.since / 60) + " min") : ""
                    }
                }
                Text {  // the headline: stage type, wrapping rather than shrinking out of sight
                    objectName: "doctorHeadline"
                    Layout.fillWidth: true
                    text: view.d ? view.d.headline : "The doctor isn't running"
                    font.family: Ui.font
                    font.bold: true
                    font.pixelSize: Math.round(Math.max(Ui.title, Math.min(Ui.stage, verdict.width / 15)))
                    color: view.level === "ok" ? Ui.c.bright_foreground : view.hue(view.level)
                    wrapMode: Text.WordWrap
                    maximumLineCount: 3
                    elide: Text.ElideRight
                }
                UiText {
                    Layout.fillWidth: true
                    visible: text !== ""
                    role: "bodyLarge"
                    color: Ui.c.bright_foreground
                    wrapMode: Text.WordWrap
                    maximumLineCount: Ui.short ? 3 : 5
                    text: view.d ? view.d.fix : ""
                }
                Flow {
                    Layout.fillWidth: true
                    Layout.topMargin: Ui.gapXs
                    spacing: Ui.gapS
                    UiButton {
                        objectName: "doctorFix"
                        visible: !!view.d && view.d.action !== ""
                        text: view.d ? (view.d.busy === view.d.action && view.d.busy ? "WORKING…" : view.d.actionLabel) : ""
                        size: "l"
                        primary: true
                        tone: view.level === "stop" ? "bad" : "accent"
                        enabled: !!view.d && view.d.busy === ""
                        width: Math.min(implicitWidth, parent.width)
                        onClicked: view.d.runFix(view.d.action)
                    }
                    UiButton {
                        text: "CHECK AGAIN"
                        size: "l"
                        width: Math.min(implicitWidth, parent.width)
                        onClicked: if (view.d) view.d.recheck()
                    }
                }
                UiText {
                    Layout.fillWidth: true
                    visible: !!view.d && view.d.said !== ""
                    role: "body"
                    tone: "info"
                    wrapMode: Text.WordWrap
                    maximumLineCount: 3
                    text: view.d ? "→ " + view.d.said : ""
                }
            }
        }

        // ------------------------------------------------ the signal, guitar to headphones
        UiText { Layout.fillWidth: true; Layout.topMargin: Ui.gapS; role: "label"; text: "THE SIGNAL, GUITAR TO HEADPHONES" }
        UiGrid {
            Layout.fillWidth: true
            minCell: 120
            maxColumns: 6
            columnSpacing: Ui.gapXs
            rowSpacing: Ui.gapXs
            Repeater {
                model: view.d ? view.d.chain : []
                Rectangle {
                    required property var modelData
                    required property int index
                    Layout.fillWidth: true
                    implicitHeight: cell.implicitHeight + 2 * Ui.gapS
                    radius: Ui.radiusM
                    color: modelData.level === "bad" ? Qt.alpha(Ui.c.red, 0.18) : Ui.c.lighter_background
                    border.width: modelData.level === "bad" ? Math.max(2, 2 * Ui.line) : Ui.line
                    border.color: modelData.level === "bad" ? Ui.c.red : Ui.c.selection
                    ColumnLayout {
                        id: cell
                        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: Ui.gapS }
                        spacing: 0
                        UiText { Layout.fillWidth: true; role: "label"; text: (index > 0 ? "→ " : "") + modelData.stage }
                        UiText {
                            Layout.fillWidth: true
                            role: "bodyLarge"
                            font.bold: true
                            text: view.glyph(modelData.level) + " " + modelData.words
                            color: modelData.level === "off" ? Ui.c.dark_foreground : view.hue(modelData.level)
                        }
                    }
                }
            }
        }

        // ------------------------------------------------ anything else worth a look
        UiText {
            Layout.fillWidth: true
            Layout.topMargin: Ui.gapS
            visible: view.findings.length > 1
            role: "label"
            text: "ALSO"
        }
        Repeater {
            model: view.findings.slice(1, 4)
            Rectangle {
                id: also
                required property var modelData
                Layout.fillWidth: true
                implicitHeight: alsoRow.implicitHeight + 2 * Ui.gapS
                radius: Ui.radiusM
                color: Ui.c.lighter_background
                border.width: Ui.line
                border.color: Qt.alpha(view.hue(modelData.level), 0.6)
                UiRow {
                    id: alsoRow
                    anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: Ui.gapS }
                    rowSpacing: Ui.gapXs
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 0
                        UiText { Layout.fillWidth: true; role: "bodyLarge"; font.bold: true; wrapMode: Text.WordWrap; maximumLineCount: 2
                                 text: view.glyph(also.modelData.level) + " " + also.modelData.headline; color: view.hue(also.modelData.level) }
                        UiText { Layout.fillWidth: true; role: "caption"; wrapMode: Text.WordWrap; maximumLineCount: 3; text: also.modelData.fix }
                    }
                    UiButton {
                        visible: also.modelData.action !== ""
                        text: also.modelData.actionLabel
                        size: "s"
                        enabled: !!view.d && view.d.busy === ""
                        Layout.maximumWidth: alsoRow.width
                        onClicked: view.d.runFix(also.modelData.action)
                    }
                }
            }
        }

        // ------------------------------------------------ what was checked
        UiText { Layout.fillWidth: true; Layout.topMargin: Ui.gapS; role: "label"; text: "WHAT I CHECKED" }
        UiGrid {
            Layout.fillWidth: true
            minCell: 420
            maxColumns: 2
            rowSpacing: Ui.gapXs
            equalHeights: false
            Repeater {
                model: view.d ? view.d.checks : []
                RowLayout {
                    required property var modelData
                    Layout.fillWidth: true
                    spacing: Ui.gapS
                    UiText {
                        Layout.preferredWidth: Ui.dp(22)
                        role: "bodyLarge"; font.bold: true
                        horizontalAlignment: Text.AlignHCenter
                        text: view.glyph(modelData.level)
                        color: view.hue(modelData.level)
                    }
                    UiText { Layout.preferredWidth: Ui.dp(Ui.narrow ? 130 : 190); Layout.maximumWidth: Layout.preferredWidth
                             role: "body"; font.bold: true; text: modelData.name }
                    UiText {
                        Layout.fillWidth: true
                        role: "body"
                        wrapMode: Text.WordWrap
                        maximumLineCount: 2
                        text: modelData.words
                        color: modelData.level === "off" ? Ui.c.dark_foreground : Ui.c.foreground
                    }
                }
            }
        }

        // ------------------------------------------------ the last drops and cuts
        RowLayout {
            Layout.fillWidth: true
            Layout.topMargin: Ui.gapS
            visible: view.showDrops
            spacing: Ui.gapS
            UiText { Layout.fillWidth: true; role: "label"; text: "LAST DROPS & CUTS" }
            UiButton { size: "s"; text: "THE FULL LOG"; onClicked: view.openPanel("drops") }
        }
        UiText {
            Layout.fillWidth: true
            visible: view.showDrops && view.events.length === 0
            role: "body"
            color: Ui.c.dark_foreground
            text: "Nothing logged."
        }
        Repeater {
            model: view.events
            RowLayout {
                required property var modelData
                Layout.fillWidth: true
                spacing: Ui.gapS
                UiChip { text: modelData.kind.toUpperCase(); size: "s"; filled: true
                         tone: modelData.kind === "cut" ? "red" : modelData.kind === "silence" ? "magenta" : modelData.kind === "drop" ? "orange" : "yellow" }
                UiText { Layout.fillWidth: true; role: "body"; text: modelData.title + (modelData.clues.length ? " · " + modelData.clues[0] : "") }
                UiText { role: "caption"; text: modelData.ago + " ago" }
            }
        }
    }
}
