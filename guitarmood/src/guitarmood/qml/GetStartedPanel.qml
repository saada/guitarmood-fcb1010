import QtQuick
import QtQuick.Layouts

// SETUP as a sheet (? or F1, the footer chip, and the first launch): SetupView.qml's one checklist, from a
// new laptop to a first scored pass and a kept Take (onboarding.py, D70; one list since audit #13). A
// step's button opens the panel where it's done (and closes this one); every step ticks itself from
// what GuitarMood finds, and any step can be skipped.
//
// On the responsive primitives (qml/README-UI.md): a UiModal with the count and a progress bar under the
// title, the body the SetupView (which picks one pane or two by its own width), hiding the footer chip in
// the footer, so it never scrolls away.
UiModal {
    id: panel
    objectName: "setupSheet"
    readonly property var gs: getStarted
    signal open(string action)

    title: "SETUP"
    subtitle: (panel.gs ? panel.gs.done + " of " + panel.gs.total + " done"
                          + (panel.gs.skipped ? " · " + panel.gs.skipped + " skipped" : "") + " · " : "")
              + "to play, to learn and to film: each step ticks itself"
    accent: panel.gs && panel.gs.complete ? Ui.c.green : Ui.c.accent
    maxWidth: 1180
    scrollBody: false
    onVisibleChanged: {
        if (gs) gs.setOpen(visible)
        if (visible) view.reset()
    }

    // the footer chip: hide it for good once done, or hide and show it before
    footerText: !panel.gs || Ui.short ? ""  // a short window: the button says it
              : panel.gs.complete ? (panel.gs.dismissed ? "The footer chip stays hidden for good. ? or F1 opens SETUP again."
                                    : "Every step is done or skipped. Hide the footer chip for good, and it stays gone even if a step un-ticks later.")
              : panel.gs.dismissed ? "The footer chip is hidden. ? or F1 still opens SETUP."
              : "Know your way around already? Hide the footer chip; ? or F1 still opens SETUP."
    footerInline: true
    actions: [
        UiButton {
            visible: !!panel.gs && !(panel.gs.complete && panel.gs.dismissed)
            text: !panel.gs ? "" : panel.gs.complete ? "HIDE THE CHIP FOR GOOD" : panel.gs.dismissed ? "SHOW THE CHIP" : "HIDE THE CHIP"
            primary: !!panel.gs && panel.gs.complete
            tone: panel.gs && panel.gs.complete ? "good" : "neutral"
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
            Rectangle {
                width: panel.gs && panel.gs.total ? parent.width * panel.gs.done / panel.gs.total : 0
                height: parent.height; radius: parent.radius
                color: panel.gs && panel.gs.complete ? Ui.c.green : Ui.c.accent
                Behavior on width { NumberAnimation { duration: 240 } }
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
