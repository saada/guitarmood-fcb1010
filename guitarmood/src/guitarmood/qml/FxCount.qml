import QtQuick

// A number that counts to its new value (D119). `value` is the truth at once (tests and screen readers); `shown` is what's drawn.
//   FxCount { id: score; value: run.score }   UiText { text: Math.round(score.shown).toLocaleString() }
// It starts at its first value; play(0) counts up to it from there (a results card), skip() ends the count (any press).
Item {
    id: root
    property real value: 0
    property int duration: Fx.show    // a score mid-song wants Fx.quick
    readonly property real shown: d.at
    readonly property bool counting: run.running
    visible: false

    function play(from) {
        run.stop()
        d.at = Fx.on && from !== undefined ? from : value
        d.go()
    }
    function skip() { run.stop(); d.at = value }

    onValueChanged: {
        if (!d.ready || Fx.off) skip()
        else { run.stop(); d.go() }
    }
    Component.onCompleted: { if (!run.running) d.at = value; d.ready = true }
    QtObject { id: d; property real at: 0; property bool ready: false
               function go() { if (at === root.value) return; run.to = root.value; run.start() } }  // `to` set here: a binding would still hold the old value
    NumberAnimation { id: run; target: d; property: "at"; duration: root.duration; easing.type: Fx.out }
    Connections { target: Fx; function onOffChanged() { if (Fx.off) root.skip() } }
}
