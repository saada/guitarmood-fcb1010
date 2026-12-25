import QtQuick

// How an item comes onto the screen (D119): it slides and fades to its place, `order` steps after the first.
// Works on opacity and a Translate only, so layout and the audit see the final place from the start.
//   UiButton { FxEnter { order: index } }
// It plays when its parent first shows and each time the parent comes back into view (a page opened again); play() plays it by
// hand; enabled: false keeps it still. The parent takes clicks and keys from the first frame. The parent's own opacity binding is put back when it's done
// (don't add it to an item with a Behavior on opacity: the two would fight).
Item {
    id: root
    property int order: 0
    property string from: "below"   // below | above | left | right | pop
    readonly property bool running: run.running
    visible: false

    function play() {
        if (Fx.off || !parent) return
        run.stop()
        d.rest = parent.opacity     // where its own binding (a disabled button's 0.4) has it
        if (!d.on) { parent.transform.push(slide); parent.transform.push(grow); d.on = true }
        d.t = 0
        run.start()
    }

    QtObject {
        id: d
        property real t: 1          // 0: not here yet, 1: in place
        property real rest: 1
        property bool on: false
        property bool seen: false
        readonly property real far: Ui.dp(22) * (1 - t)
    }
    Translate {
        id: slide
        x: root.from === "left" ? -d.far : root.from === "right" ? d.far : 0
        y: root.from === "below" ? d.far : root.from === "above" ? -d.far : 0
    }
    Scale {
        id: grow
        origin.x: root.parent ? root.parent.width / 2 : 0
        origin.y: root.parent ? root.parent.height / 2 : 0
        xScale: root.from === "pop" ? 0.86 + 0.14 * d.t : 1
        yScale: xScale
    }
    Binding { target: root.parent; property: "opacity"; value: d.rest * Math.max(0, Math.min(1, d.t * 1.6)); when: run.running
              restoreMode: Binding.RestoreBindingOrValue }
    SequentialAnimation {
        id: run
        PauseAnimation { duration: Fx.stagger * Math.max(0, Math.min(7, root.order)) }
        NumberAnimation { target: d; property: "t"; from: 0; to: 1; duration: Fx.swap
                          easing.type: root.from === "pop" ? Fx.pop : Easing.OutQuint }
        onStopped: d.t = 1
    }
    function look() {
        const here = enabled && !!parent && parent.visible
        if (here && !d.seen) play()
        d.seen = here
    }
    Component.onCompleted: look()
    Connections { target: root.parent; function onVisibleChanged() { root.look() } }
    Connections { target: Fx; function onOffChanged() { if (Fx.off) run.stop() } }
}
