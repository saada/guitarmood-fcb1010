import QtQuick

// A knock for a hit, a miss or a big moment (D119): put it on the item that should move.
//   FxShake { id: knock; target: card }   knock.go(1)      strength 0..1; never moves the note lanes or a control being pressed
// It moves a Translate of its own on the target, so the target's x, y and layout stay as they are.
Item {
    id: root
    property Item target: null
    readonly property bool running: hit.running
    visible: false

    function go(strength) {
        if (Fx.off || !target) return
        d.reach = Ui.dp(9) * Math.max(0, Math.min(1, strength === undefined ? 1 : strength))
        hit.restart()
    }

    QtObject { id: d; property real reach: 0; property Item on: null }
    Translate { id: shift }
    onTargetChanged: attach()
    Component.onCompleted: attach()
    function attach() {
        if (!target || d.on === target) return
        d.on = target
        target.transform.push(shift)
    }
    ParallelAnimation {
        id: hit
        SequentialAnimation {
            NumberAnimation { target: shift; property: "x"; from: 0; to: -d.reach; duration: 40; easing.type: Fx.out }
            NumberAnimation { target: shift; property: "x"; to: d.reach * 0.65; duration: 65; easing.type: Easing.InOutSine }
            NumberAnimation { target: shift; property: "x"; to: -d.reach * 0.3; duration: 65; easing.type: Easing.InOutSine }
            NumberAnimation { target: shift; property: "x"; to: 0; duration: 90; easing.type: Fx.out }
        }
        SequentialAnimation {
            NumberAnimation { target: shift; property: "y"; from: 0; to: d.reach * 0.45; duration: 60; easing.type: Fx.out }
            NumberAnimation { target: shift; property: "y"; to: 0; duration: 180; easing.type: Fx.out }
        }
    }
    Connections { target: Fx; function onOffChanged() { if (Fx.off) { hit.stop(); shift.x = 0; shift.y = 0 } } }
}
