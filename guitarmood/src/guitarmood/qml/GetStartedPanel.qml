import QtQuick
import QtQuick.Layouts

// SETUP as a sheet (? or F1, and the first launch): SetupView.qml's one checklist, from a
// new laptop to a first scored pass and a kept Take (onboarding.py, D70; one list since audit #13). A
// step's button opens the panel where it's done (and closes this one); every step ticks itself from
// what GuitarMood finds, and any step can be skipped.
//
// On the responsive primitives (qml/README-UI.md): a UiModal with the count and a progress bar under the
// title, the body the SetupView (which picks one pane or two by its own width), hiding the reminder in
// the footer, so it never scrolls away.
UiModal {
    id: panel
    objectName: "setupSheet"
    readonly property var gs: getStarted
    signal open(string action)

    title: "Setup"
    subtitle: panel.gs ? panel.gs.done + " of " + panel.gs.total + " done" : ""
    accent: panel.gs && panel.gs.complete ? Ui.c.green : Ui.c.accent
    maxWidth: 1180
    scrollBody: false
    onVisibleChanged: {
        if (gs) gs.setOpen(visible)
        if (visible) view.reset()
    }

    // the reminder dot on the mode bar's gear: hide it for good once done, or hide and show it before
    actions: [
        UiButton {
            visible: !!panel.gs && !(panel.gs.complete && panel.gs.dismissed)
            text: !panel.gs ? "" : panel.gs.complete ? "Hide the reminder for good" : panel.gs.dismissed ? "Show the reminder" : "Hide the reminder"
            action: true
            onClicked: panel.gs.complete ? panel.gs.setDismissed(true) : panel.gs.setDismissed(!panel.gs.dismissed)
        }
    ]
    tools: [
        Rectangle {  // progress
            width: parent ? parent.width : 0
            height: Math.max(4, Ui.dp(6))
            radius: height / 2
            color: Ui.c.lighter_background
            clip: true
            Rectangle {  // slides in from the left, so a step done moves it (its size stays the track's)
                width: parent.width; height: parent.height; radius: parent.radius
                x: panel.gs && panel.gs.total ? -parent.width * (1 - panel.gs.done / panel.gs.total) : -parent.width
                color: panel.gs && panel.gs.complete ? Ui.c.green : Ui.c.accent
                Behavior on x { enabled: Fx.on && panel.visible; NumberAnimation { duration: Fx.swap; easing.type: Fx.out } }
            }
        }
    ]

    SetupView {
        id: view
        Layout.fillWidth: true
        Layout.fillHeight: true
        onOpen: action => panel.open(action)
    }
}
