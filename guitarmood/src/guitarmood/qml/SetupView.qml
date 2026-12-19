import QtQuick
import QtQuick.Layouts

// SETUP (onboarding.py, audit #13): one ordered checklist, TO PLAY → TO LEARN → TO FILM → MORE, each
// step ticked from what is on the machine, and each step one screen: what it's for, its live status,
// how to do it, its one button, and SKIP / BACK / NEXT. With room, the checklist sits beside the step;
// on a small window the step fills it and ALL STEPS shows the list. Self-contained: it reads the
// `getStarted` context property (and `doctor` for the sound check), so it mounts as a page or a sheet
// (GetStartedPanel.qml). README-UI.md has its API.
//
//   SetupView { anchors.fill: parent; onOpen: action => win.openFromGuide(action) }
//
// Root API: signal open(string action) (the step's panel: "fcb", "guitars", "studio", "shorts",
// "cameras", "takes", "phone", "vibe"; "doctor" opens the doctor itself first), property int current
// (the step on screen, -1 = the next one to do), function reset() (back to the next one).
Item {
    id: setup
    readonly property var gs: typeof getStarted !== "undefined" ? getStarted : null
    readonly property var rows: gs ? gs.steps : []
    property int current: -1
    property bool listMode: false  // a small window: the list instead of the step
    readonly property int nextIndex: {
        for (let i = 0; i < rows.length; i++) if (rows[i].next) return i
        for (let i = 0; i < rows.length; i++) if (!rows[i].done && !rows[i].skipped) return i
        return 0
    }
    readonly property int shown: rows.length ? Math.max(0, Math.min(rows.length - 1, current >= 0 ? current : nextIndex)) : -1
    readonly property var step: shown >= 0 ? rows[shown] : null
    readonly property bool twoPane: width >= Ui.dp(860) && height >= Ui.dp(300)
    signal open(string action)

    function reset() { current = -1; listMode = false }
    function go(i) { current = Math.max(0, Math.min(rows.length - 1, i)); listMode = false }
    function act(a) {
        if (a === "doctor" && typeof doctor !== "undefined" && doctor) doctor.setOpen(true)
        open(a)
    }
    function statusWord(r) { return r.done ? "✓ done" : r.skipped ? "skipped" : r.required ? "to do" : "optional" }

    // ------------------------------------------------ one row of the checklist
    component StepRow: Rectangle {
        id: sr
        property var audit: ["action-hidden"]  // a list row, reached by scrolling to it (README-UI.md, the layout audit)
        property var r: ({})
        property int idx: 0
        readonly property bool here: idx === setup.shown
        implicitHeight: Math.max(Ui.touch, srRow.implicitHeight + 2 * Ui.gapXs)
        radius: Ui.radiusM
        color: here ? Qt.alpha(Ui.c.accent, 0.16) : srHit.containsMouse ? Ui.c.lighter_background : "transparent"
        border.width: here ? Math.max(2, 2 * Ui.line) : 0
        border.color: Ui.c.accent
        MouseArea { id: srHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: setup.go(sr.idx) }
        RowLayout {
            id: srRow
            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: Ui.gapS; rightMargin: Ui.gapS }
            spacing: Ui.gapS
            Rectangle {
                implicitWidth: Math.max(22, Ui.dp(24)); implicitHeight: implicitWidth; radius: width / 2
                color: sr.r.done ? Qt.alpha(Ui.c.green, 0.25) : "transparent"
                border.width: Math.max(1, Ui.dp(1.5))
                border.color: sr.r.done ? Ui.c.green : sr.r.next ? Ui.c.accent : Ui.c.selection
                UiText { anchors.centerIn: parent; role: "caption"; font.bold: true
                         text: sr.r.done ? "✓" : sr.r.skipped ? "–" : String(sr.idx + 1)
                         color: sr.r.done ? Ui.c.green : Ui.c.bright_foreground }
            }
            UiText {
                Layout.fillWidth: true
                role: "body"
                font.bold: sr.here || !!sr.r.next
                text: sr.r.title || ""
                color: sr.r.done || sr.r.skipped ? Ui.c.foreground : Ui.c.bright_foreground
                opacity: sr.r.skipped ? 0.7 : 1
            }
            UiText { role: "caption"; visible: !sr.r.required || sr.r.skipped; text: sr.r.skipped ? "skipped" : "optional" }
        }
    }

    // ------------------------------------------------ the checklist, grouped
    component StepList: UiScroll {
        spacing: Ui.gapXs
        Repeater {
            model: setup.rows
            ColumnLayout {
                required property var modelData
                required property int index
                Layout.fillWidth: true
                spacing: Ui.gapXs
                UiText {
                    Layout.fillWidth: true
                    Layout.topMargin: index > 0 ? Ui.gapS : 0
                    visible: index === 0 || setup.rows[index - 1].group !== modelData.group
                    role: "label"
                    text: modelData.groupTitle
                }
                StepRow { Layout.fillWidth: true; r: modelData; idx: index }
            }
        }
    }

    RowLayout {
        anchors.fill: parent
        spacing: Ui.gapL

        StepList {
            visible: setup.twoPane
            Layout.preferredWidth: Math.min(Ui.dp(380), setup.width * 0.38)
            Layout.maximumWidth: Math.min(Ui.dp(380), setup.width * 0.38)
            Layout.fillHeight: true
        }
        Rectangle { visible: setup.twoPane; Layout.fillHeight: true; implicitWidth: Ui.line; color: Ui.c.selection }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: Ui.gapS

            RowLayout {  // where we are
                Layout.fillWidth: true
                spacing: Ui.gapS
                UiText {
                    Layout.fillWidth: true
                    role: "label"
                    text: setup.listMode ? "ALL STEPS"
                          : setup.step ? "STEP " + (setup.shown + 1) + " OF " + setup.rows.length + " · " + setup.step.groupTitle : ""
                }
                UiButton {
                    visible: !setup.twoPane
                    size: "s"
                    text: setup.listMode ? "THIS STEP" : "ALL STEPS"
                    onClicked: setup.listMode = !setup.listMode
                }
            }

            StepList {
                visible: !setup.twoPane && setup.listMode
                Layout.fillWidth: true
                Layout.fillHeight: true
            }

            UiScroll {  // the step's own screen
                visible: !!setup.step && (setup.twoPane || !setup.listMode)
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: Ui.gapM
                Text {
                    objectName: "setupStepTitle"
                    Layout.fillWidth: true
                    text: setup.step ? setup.step.title : ""
                    font.family: Ui.font
                    font.bold: true
                    font.pixelSize: Ui.short ? Ui.title : Ui.headline
                    color: Ui.c.bright_foreground
                    wrapMode: Text.WordWrap
                    maximumLineCount: 2
                    elide: Text.ElideRight
                }
                UiText {
                    Layout.fillWidth: true
                    role: "bodyLarge"
                    wrapMode: Text.WordWrap
                    maximumLineCount: 3
                    text: setup.step ? setup.step.why : ""
                }
                Rectangle {  // its live status: ticked by what GuitarMood finds, not by a click
                    Layout.fillWidth: true
                    readonly property bool done: !!setup.step && setup.step.done
                    implicitHeight: statusRow.implicitHeight + 2 * Ui.gapS
                    radius: Ui.radiusM
                    color: done ? Qt.alpha(Ui.c.green, 0.14) : Ui.c.lighter_background
                    border.width: Ui.line
                    border.color: done ? Ui.c.green : setup.step && setup.step.next ? Ui.c.accent : Ui.c.selection
                    RowLayout {
                        id: statusRow
                        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: Ui.gapS }
                        spacing: Ui.gapS
                        UiText {
                            role: "label"
                            text: setup.step ? setup.statusWord(setup.step).toUpperCase() : ""
                            color: parent.parent.done ? Ui.c.green : Ui.c.accent
                        }
                        UiText {
                            Layout.fillWidth: true
                            role: "body"
                            wrapMode: Text.WordWrap
                            maximumLineCount: 2
                            text: setup.step ? setup.step.detail : ""
                        }
                    }
                }
                UiText { Layout.fillWidth: true; role: "label"; text: "HOW"; visible: !!setup.step && setup.step.how !== "" }
                TextEdit {  // selectable: a command to copy
                    Layout.fillWidth: true
                    visible: text !== ""
                    readOnly: true
                    selectByMouse: true
                    wrapMode: TextEdit.WordWrap
                    text: setup.step ? setup.step.how : ""
                    font.family: Ui.font
                    font.pixelSize: Ui.body
                    color: Ui.c.foreground
                    selectionColor: Ui.c.selection
                }
            }

            Flow {  // the step's button, then where to go
                visible: !!setup.step && (setup.twoPane || !setup.listMode)
                Layout.fillWidth: true
                spacing: Ui.gapS
                UiButton {
                    objectName: "setupAction"
                    visible: !!setup.step && setup.step.action !== ""
                    text: setup.step ? setup.step.label : ""
                    primary: !!setup.step && !setup.step.done
                    tone: "accent"
                    width: Math.min(implicitWidth, parent.width)
                    onClicked: setup.act(setup.step.action)
                }
                UiButton {
                    visible: !!setup.step && setup.step.action === ""
                    text: "CHECK AGAIN"
                    width: Math.min(implicitWidth, parent.width)
                    onClicked: if (setup.gs) setup.gs.refresh()
                }
                UiButton {
                    visible: !!setup.step && !setup.step.done
                    text: setup.step && setup.step.skipped ? "DON'T SKIP" : "SKIP"
                    width: Math.min(implicitWidth, parent.width)
                    onClicked: {
                        const s = setup.step
                        setup.gs.setSkipped(s.id, !s.skipped)
                        if (!s.skipped) setup.go(setup.shown + 1)
                    }
                }
                UiButton {
                    text: "BACK"
                    enabled: setup.shown > 0
                    width: Math.min(implicitWidth, parent.width)
                    onClicked: setup.go(setup.shown - 1)
                }
                UiButton {
                    text: "NEXT"
                    enabled: setup.shown < setup.rows.length - 1
                    width: Math.min(implicitWidth, parent.width)
                    onClicked: setup.go(setup.shown + 1)
                }
            }
        }
    }
}
