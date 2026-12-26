import QtQuick
import QtQuick.Layouts

// SETUP (onboarding.py, audit #13): one ordered checklist, TO PLAY → TO LEARN → TO FILM → MORE, each
// step ticked from what is on the machine, and each step one screen: what it's for, its live status,
// how to do it, its one button, and Skip / Previous / Next. With room, the checklist sits beside the step;
// on a small window the step fills it and All steps shows the list. Self-contained: it reads the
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
    function statusWord(r) { return r.done ? "Done" : r.skipped ? "Skipped" : r.required ? "To do" : "Optional" }

    // ------------------------------------------------ one row of the checklist
    component StepRow: Rectangle {
        id: sr
        property var audit: ["action-hidden"]  // a list row, reached by scrolling to it (README-UI.md, the layout audit)
        property var r: ({})
        property int idx: 0
        readonly property bool here: idx === setup.shown
        implicitHeight: Math.max(Ui.touch, srRow.implicitHeight + 2 * Ui.gapXs)
        radius: Ui.radiusM
        color: here ? Qt.alpha(Ui.c.accent, 0.2) : srHit.containsMouse ? Ui.c.lighter_background : "transparent"
        border.width: activeFocus ? 2 * Ui.line : 0
        border.color: Ui.c.accent
        Behavior on color { enabled: Fx.on; ColorAnimation { duration: Fx.tap } }
        activeFocusOnTab: true
        Keys.onReturnPressed: setup.go(idx)
        Keys.onSpacePressed: setup.go(idx)
        Accessible.role: Accessible.Button
        Accessible.name: (r.title || "") + ", " + setup.statusWord(r)
        MouseArea { id: srHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: setup.go(sr.idx) }
        RowLayout {
            id: srRow
            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: Ui.gapS; rightMargin: Ui.gapS }
            spacing: Ui.gapS
            Item {
                implicitWidth: Math.max(22, Ui.dp(24)); implicitHeight: implicitWidth
                UiIcon { anchors.centerIn: parent; visible: !!sr.r.done; name: "check"; size: Ui.title; color: Ui.c.green }
                UiText { anchors.centerIn: parent; visible: !sr.r.done; role: "body"; font.bold: true
                         text: sr.r.skipped ? "–" : String(sr.idx + 1); color: sr.r.next ? Ui.c.accent : Ui.c.foreground }
            }
            UiText {
                Layout.fillWidth: true
                role: "body"
                font.bold: !!sr.r.next
                text: sr.r.title || ""
                color: sr.r.done || sr.r.skipped ? Ui.c.foreground : Ui.c.bright_foreground
                opacity: sr.r.skipped ? 0.7 : 1
            }
            UiText { role: "caption"; visible: !!sr.r.skipped; color: Ui.c.foreground; text: "Skipped" }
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
                    role: "body"
                    font.bold: true
                    text: Ui.calm(modelData.groupTitle)
                }
                StepRow { Layout.fillWidth: true; r: modelData; idx: index }
            }
        }
    }

    RowLayout {
        anchors.fill: parent
        spacing: Ui.gapXl * 1.5

        StepList {
            visible: setup.twoPane
            Layout.preferredWidth: Math.min(Ui.dp(380), setup.width * 0.38)
            Layout.maximumWidth: Math.min(Ui.dp(380), setup.width * 0.38)
            Layout.fillHeight: true
        }
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: Ui.gapS

            RowLayout {  // where we are, when the checklist isn't beside it
                visible: !setup.twoPane
                Layout.fillWidth: true
                spacing: Ui.gapS
                UiText {
                    Layout.fillWidth: true
                    role: "body"
                    text: setup.listMode || !setup.step ? "" : "Step " + (setup.shown + 1) + " of " + setup.rows.length
                }
                UiButton {
                    size: "s"
                    text: setup.listMode ? "This step" : "All steps"
                    onClicked: setup.listMode = !setup.listMode
                }
            }

            StepList {
                visible: !setup.twoPane && setup.listMode
                Layout.fillWidth: true
                Layout.fillHeight: true
            }

            UiScroll {  // the step's own screen; the next one comes in as it's picked
                id: page
                FxEnter { id: turn; enabled: false; from: "right" }
                Connections { target: setup; function onShownChanged() { if (page.visible) turn.play() } }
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
                    color: done ? Qt.alpha(Ui.c.green, 0.16) : Ui.c.lighter_background
                    RowLayout {
                        id: statusRow
                        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: Ui.gapS }
                        spacing: Ui.gapS
                        UiIcon { visible: parent.parent.done; name: "check"; size: Ui.title; color: Ui.c.green }
                        UiText {
                            visible: !parent.parent.done
                            role: "body"
                            font.bold: true
                            text: setup.step ? setup.statusWord(setup.step) : ""
                            color: Ui.c.accent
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
                    text: setup.step ? Ui.calm(setup.step.label) : ""
                    size: "l"
                    primary: !!setup.step && !setup.step.done
                    tone: "accent"
                    width: Math.min(implicitWidth, parent.width)
                    onClicked: setup.act(setup.step.action)
                }
                UiButton {
                    visible: !!setup.step && setup.step.action === ""
                    text: "Check again"
                    size: "l"
                    width: Math.min(implicitWidth, parent.width)
                    onClicked: if (setup.gs) setup.gs.refresh()
                }
                UiButton {
                    visible: !!setup.step && !setup.step.done
                    text: setup.step && setup.step.skipped ? "Don't skip" : "Skip"
                    size: "l"
                    width: Math.min(implicitWidth, parent.width)
                    onClicked: {
                        const s = setup.step
                        setup.gs.setSkipped(s.id, !s.skipped)
                        if (!s.skipped) setup.go(setup.shown + 1)
                    }
                }
                UiButton {
                    icon: Ui.narrow ? "arrow-left" : ""; text: Ui.narrow ? "" : "Previous"; Accessible.name: "Previous step"
                    size: "l"
                    enabled: setup.shown > 0
                    width: Math.min(implicitWidth, parent.width)
                    onClicked: setup.go(setup.shown - 1)
                }
                UiButton {
                    icon: Ui.narrow ? "arrow-right" : ""; text: Ui.narrow ? "" : "Next"; Accessible.name: "Next step"
                    size: "l"
                    enabled: setup.shown < setup.rows.length - 1
                    width: Math.min(implicitWidth, parent.width)
                    onClicked: setup.go(setup.shown + 1)
                }
            }
        }
    }
}
