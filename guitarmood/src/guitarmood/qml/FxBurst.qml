import QtQuick

// Sparks from a point (D119). Fire and forget; draws nothing between bursts; does nothing when Fx.off.
//   FxBurst { id: sparks; anchors.fill: parent }   sparks.burst(x, y, Ui.c.green, 14)
// One pool of small streaks, made on the first burst and reused; one clock moves them all, and it stops with the last spark.
// More bursts than `most` sparks take the oldest ones over.
Item {
    id: root
    enabled: false
    property int most: 120   // sparks alive at once, at most
    readonly property bool running: clock.running
    readonly property int alive: d.alive

    function burst(x, y, hue, n) {
        if (Fx.off || !root.visible || most < 1) return
        const count = Math.min(most, n === undefined ? 12 : Math.round(n))
        for (let i = 0; i < count; i++) {
            const k = d.next
            d.next = (d.next + 1) % most
            if (!d.pool[k]) d.pool[k] = spark.createObject(field)
            if (!d.sparks[k]) d.alive++
            // out in every direction, a little more upwards, then gravity takes them
            const a = 2 * Math.PI * (i + Math.random() * 0.8) / count
            const v = Ui.dp(150) * (0.45 + 0.9 * Math.random())
            d.sparks[k] = { x: x, y: y, vx: Math.cos(a) * v, vy: Math.sin(a) * v - Ui.dp(70), age: 0, life: 0.38 + 0.3 * Math.random() }
            const o = d.pool[k]
            o.color = hue
            o.width = Ui.dp(6 + 7 * Math.random()); o.height = Math.max(2, Ui.dp(2.5))
            d.place(o, d.sparks[k])
        }
        if (d.alive > 0) clock.start()
    }
    function clear() {
        for (let k = 0; k < d.pool.length; k++) if (d.pool[k]) d.pool[k].opacity = 0
        d.sparks = []
        d.alive = 0
        clock.stop()
    }

    QtObject {
        id: d
        property var pool: []      // the Rectangles, by slot
        property var sparks: []    // { x, y, vx, vy, age, life } while alive, by slot
        property int next: 0
        property int alive: 0
        function place(o, s) {
            o.x = s.x - o.width / 2; o.y = s.y - o.height / 2
            o.rotation = Math.atan2(s.vy, s.vx) * 57.2958
            const left = 1 - s.age / s.life
            o.opacity = Math.min(1, left * 1.8)
        }
        function step(dt) {
            const g = Ui.dp(420), drag = Math.exp(-2.6 * dt)
            for (let k = 0; k < sparks.length; k++) {
                const s = sparks[k]
                if (!s) continue
                s.age += dt
                if (s.age >= s.life) { pool[k].opacity = 0; sparks[k] = null; alive--; continue }
                s.vx *= drag; s.vy = s.vy * drag + g * dt
                s.x += s.vx * dt; s.y += s.vy * dt
                place(pool[k], s)
            }
            if (alive <= 0) clock.stop()
        }
    }
    FrameAnimation { id: clock; running: false; onTriggered: d.step(Math.min(0.05, frameTime)) }
    Connections { target: Fx; function onOffChanged() { if (Fx.off) root.clear() } }
    onVisibleChanged: if (!visible) clear()
    Item { id: field; visible: d.alive > 0; anchors.fill: parent }
    Component { id: spark; Rectangle { radius: height / 2; opacity: 0 } }
}
