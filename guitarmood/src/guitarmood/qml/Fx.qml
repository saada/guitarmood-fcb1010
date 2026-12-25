pragma Singleton
import QtQuick

// The game feel's one clock and switchboard (D119): how long things take, how they ease, and whether they move at all.
// Every animation in this folder takes its duration and its permission from here, so one switch calms the whole app.
//   Behavior on x { enabled: Fx.on; NumberAnimation { duration: Fx.quick; easing.type: Fx.out } }
QtObject {
    id: fx
    property bool off: false          // no motion at all: reduced motion, the layout audit, a snapshot (Main.qml binds it)
    property bool playing: false      // a song plays under the owner's hands: only what a note, a combo or a beat causes may move
    readonly property bool on: !off
    readonly property bool ambient: on && !playing   // idle life (a backdrop's drift, an attract glow): never beside a song
    readonly property int tap: 90      // a press answers
    readonly property int quick: 180   // a state changes
    readonly property int swap: 320    // a screen or a card comes in
    readonly property int show: 900    // a reward: a score counting up, stars landing
    readonly property int stagger: 35  // between one item and the next as a list comes in (the first 8 only)
    readonly property int out: Easing.OutCubic
    readonly property int pop: Easing.OutBack
}
