import QtQuick

// What the host promises a bridge, on the made-up bridge `fake` (blood/window/fake.blood). Run by test_host.py.
Item {
    id: test
    property int wrong: 0
    property int done: 0
    property var heard: []
    property int poked: 0
    property int changes: 0
    function is(what, got, want) {
        done++
        if (JSON.stringify(got) !== JSON.stringify(want)) { wrong++; console.log("WRONG " + what + ": " + JSON.stringify(got) + ", not " + JSON.stringify(want)) }
    }
    Connections {
        target: fake
        function onSpoke(a, b, c) { test.heard = [a, b, c] }
        function onPoked() { test.poked++ }
        function onNChanged() { test.changes++ }
    }
    Component.onCompleted: {
        is("a slot's return value", fake.add(2, 0.5), 2.5)
        is("state counts the calls", fake.calls, 2)
        fake.say("é", 3, { a: [1, null, true] })
        is("a signal with three values", heard, ["é", 3, { a: [1, null, true] }])
        is("a signal with none", poked, 1)
        const before = fake.calls
        is("a trap returns nothing", fake.trapHere() === undefined || fake.trapHere() === null, true)
        fake.add(1, 1)
        is("the state is as it was before the trap", fake.calls, before + 1)
        is("a trap changes no property", fake.n, 0)
        other.spoke(1, 2, "three")
        is("a bridge hears another object, reads it and asks it", other.answers, [["three", 7]])
        other.level = 8
        other.spoke(1, 2, "again")
        is("read again at each call", other.answers[1], ["again", 8])
        fake.timed(20)
        fake.count(50, 1)
        fake.count(3, 5)
        fake.trapJob()
        is("a job's posts wait for the Qt thread", fake.got.length, 0)
        later.start()
    }
    Timer {
        id: later
        interval: 900
        onTriggered: {
            test.is("a timer ran five times and stopped", [fake.n, test.changes], [5, 5])
            test.is("every post of two jobs came", fake.got.length, 53)
            const first = []
            for (let i = 0; i < 50; i++) first.push(i + ":é" + i)
            test.is("each job's posts in order", fake.got.filter(x => parseInt(x) > 2), first.slice(3))
            test.is("a job that trapped is reported", fake.failed, "trap")
            console.log(test.done + " checks, " + test.wrong + " wrong")
            Qt.exit(test.wrong ? 1 : 0)
        }
    }
}
