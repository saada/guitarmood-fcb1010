import QtQuick
import QtQuick.Layouts

// GIG's results (experiments D110, D119): the score counts up, the stars land one by one, a beaten record gets its moment, and
// then what to practice next. From gig_bridge's state.result (gig.end_result) and state.lines (gig.end_lines: the same words).
// Stars from the accuracy (right ÷ judged): 5 at 95 %, 4 at 85, 3 at 70, 2 at 50, 1 under 50.
// Every button works from the first frame. Any press (a click, Space or Enter, a switch on the pedal) shows the rest at
// once; with Fx.off it's all there from the start. gig-record's sound is the bridge's, once.
//
// Root API: r (the result map), lines, level (the level the next run would be at), presses (the pedal's counter);
// showing (read only: the sequence is running), landed, celebrated; begin(), skip().
Item {
    id: end
    objectName: "gigEnd"
    property var r: ({})
    property var lines: []
    property int level: 0
    property int presses: 0
    readonly property var c: r.counts || ({})
    readonly property bool wide: width >= Ui.dp(900)
    readonly property bool tight: height < Ui.dp(430)
    readonly property bool record: !!r.newRecord || !!r.firstRecord
    readonly property bool showing: show.running
    property int landed: 0
    property bool toldRecord: false
    property bool toldNext: false
    property int celebrated: 0      // the bursts a new record got
    readonly property var marks: [
        { k: "hit", v: c.hit || 0, hue: "#009E73" }, { k: "early", v: c.early || 0, hue: "#56B4E9" },
        { k: "late", v: c.late || 0, hue: "#E69F00" }, { k: "wrong", v: c.wrong || 0, hue: "#CC79A7" },
        { k: "missed", v: c.miss || 0, hue: "#D55E00" }]
    readonly property int judged: marks.reduce((n, m) => n + m.v, 0)

    onVisibleChanged: visible ? begin() : reset()
    onRChanged: if (visible && !show.running) begin()
    Component.onCompleted: if (visible) begin()
    onPressesChanged: skip()

    property string told: ""        // the result already shown: a level changed on this screen doesn't start it again
    function reset() { show.stop(); told = ""; landed = 0; toldRecord = toldNext = false }
    function begin() {
        if (r.score === undefined) return
        const sig = JSON.stringify([r.song, r.score, r.level, r.speed, r.counts])
        if (sig === told) return
        reset()
        told = sig
        if (Fx.off) return finish()
        count.play(0)
        show.start()
    }
    function finish() { landed = r.stars || 0; toldRecord = toldNext = true; count.skip() }
    function skip() {
        if (!show.running) return
        show.stop()
        finish()
        celebrate()
    }
    function celebrate() {
        if (!r.newRecord || Fx.off) return
        celebrated++
        const p = badge.mapToItem(sparks, 0, 0)
        sparks.burst(p.x + badge.width * 0.15, p.y + badge.height / 2, Ui.c.yellow, 26)
        sparks.burst(p.x + badge.width * 0.85, p.y + badge.height / 2, Ui.c.orange, 26)
    }
    SequentialAnimation {
        id: show
        PauseAnimation { duration: Fx.show }        // the score counts up
        SequentialAnimation {                        // the stars, one by one
            loops: Math.max(1, end.r.stars || 0)
            ScriptAction { script: {
                if (end.landed >= (end.r.stars || 0)) return
                end.landed++
                const p = stars.centre(end.landed - 1, sparks)
                sparks.burst(p.x, p.y, Ui.c.yellow, 8)
            } }
            PauseAnimation { duration: 240 }
        }
        ScriptAction { script: { end.toldRecord = true; end.celebrate() } }
        PauseAnimation { duration: end.record ? 420 : 0 }
        ScriptAction { script: end.toldNext = true }
    }
    FxCount { id: count; value: end.r.score || 0 }
    PointHandler { acceptedButtons: Qt.AllButtons; onActiveChanged: if (active) end.skip() }  // passive: the button pressed still gets it
    Shortcut { sequences: ["Space", "Return", "Enter"]; enabled: end.visible; onActivated: end.showing ? end.skip() : gig.start() }

    ColumnLayout {
        anchors.fill: parent
        spacing: Ui.short ? Ui.gapS : Ui.gapM

        UiScroll {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: end.tight ? Ui.gapS : Ui.gapL

            GridLayout {  // the score and its stars; the record and what's next beside them (wide) or under them
                Layout.fillWidth: true
                columns: end.wide ? 2 : 1
                columnSpacing: Ui.gapXl
                rowSpacing: Ui.gapM
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.preferredWidth: 3
                    Layout.alignment: Qt.AlignTop
                    spacing: end.tight ? 0 : Ui.gapXs
                    UiText { Layout.fillWidth: true; role: "title"; text: end.r.title || "" }
                    UiText { Layout.fillWidth: true; role: "body"; text: end.contextLine(end.r) }
                    UiStageText {
                        id: score
                        objectName: "gigFinalScore"
                        Layout.fillWidth: true; Layout.preferredWidth: 1
                        max: end.tight ? Ui.stage : Math.round(Ui.hero * 1.25); min: Ui.title
                        text: count.counting ? end.group(count.shown) : end.r.scoreText || "0"
                        Accessible.name: "Score " + (end.r.scoreText || "0")
                        color: end.r.newRecord && end.toldRecord ? Ui.c.yellow : Ui.c.bright_foreground
                    }
                    GigStars {
                        id: stars
                        objectName: "gigStars"
                        stars: end.r.stars || 0
                        landed: end.landed
                        drop: true
                        size: end.tight ? Ui.headline : Math.min(Ui.stage * 1.15, (parent.width - 4 * Ui.gapS) / 5.6)
                    }
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.preferredWidth: 2
                    Layout.alignment: Qt.AlignVCenter
                    spacing: Ui.gapM
                    RowLayout {  // the record: its moment
                        id: badge
                        objectName: "gigNewRecord"
                        visible: end.record || (end.r.recordBefore !== null && end.r.recordBefore !== undefined)
                        opacity: end.toldRecord ? 1 : 0
                        onOpacityChanged: if (opacity === 1 && end.record && Fx.on) badgeIn.restart()
                        Layout.fillWidth: true
                        spacing: Ui.gapM
                        UiIcon { visible: end.record; name: "trophy"; size: Math.round(Ui.stage * 0.9); color: Ui.c.yellow }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 0
                            UiStageText {
                                objectName: "gigRecordWords"
                                Layout.fillWidth: true; Layout.preferredWidth: 1
                                max: end.r.newRecord ? Math.round(Ui.stage * 0.9) : Ui.headline; min: Ui.bodyLarge
                                text: end.r.newRecord ? "NEW RECORD" : end.r.firstRecord ? "First record" : "Your record: " + (end.r.recordBeforeText || "")
                                color: end.record ? Ui.c.yellow : Ui.c.foreground
                            }
                            UiText {
                                Layout.fillWidth: true; role: "bodyLarge"
                                visible: !!end.r.newRecord || !!end.r.firstRecord
                                text: end.r.newRecord ? "It was " + (end.r.recordBeforeText || "") : "The one to beat at this level and speed"
                            }
                        }
                        NumberAnimation { id: badgeIn; target: badge; property: "scale"; from: 1.25; to: 1; duration: Fx.swap; easing.type: Fx.pop }
                    }
                    FxPanel {  // what to practice next: the hardest bars, one button
                        id: nextUp
                        objectName: "gigHardest"
                        Layout.fillWidth: true
                        implicitHeight: nextCol.implicitHeight + 2 * Ui.gapM
                        radius: Ui.radiusL
                        hue: end.r.hardest ? Ui.c.cyan : Ui.c.green
                        selected: end.toldNext
                        GridLayout {
                            id: nextCol
                            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: Ui.gapM }
                            columns: end.width >= Ui.dp(560) && !end.wide ? 2 : 1
                            columnSpacing: Ui.gapM; rowSpacing: Ui.gapS
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 0
                                UiText { Layout.fillWidth: true; role: "headline"
                                         text: !end.r.hardest ? "A clean gig" : end.r.hardest.first === end.r.hardest.last ? "Bar " + end.r.hardest.first
                                               : "Bars " + end.r.hardest.first + "–" + end.r.hardest.last }
                                UiText { Layout.fillWidth: true; role: "body"; wrapMode: Text.WordWrap
                                         text: end.r.hardest ? "Practice these next: " + end.r.hardest.slips + (end.r.hardest.slips === 1 ? " slip" : " slips") + " here, the most in the song"
                                               : (end.r.level || 1) < 5 ? "No slips to practice. Level " + ((end.r.level || 1) + 1) + " has more notes" : "No slips to practice, on every note" }
                            }
                            UiButton {
                                objectName: "gigPractise"
                                visible: !!end.r.hardest
                                Layout.fillWidth: end.wide
                                size: "l"; tone: "info"; primary: true
                                text: "PRACTICE IT IN LEARN"; hint: "SW4"
                                onClicked: gig.practise()
                            }
                            UiButton {
                                objectName: "gigHarder"
                                visible: !end.r.hardest && (end.r.level || 1) < 5
                                Layout.fillWidth: end.wide
                                size: "l"; tone: "good"; primary: true; enabled: end.level <= (end.r.level || 1)
                                text: end.level > (end.r.level || 1) ? "LEVEL " + end.level + " IS SET" : "TRY LEVEL " + ((end.r.level || 1) + 1); hint: "SW3"
                                onClicked: gig.setLevel((end.r.level || 1) + 1)
                            }
                        }
                    }
                }
            }

            ColumnLayout {  // every note of it: one bar, shared out, and the counts in words
                Layout.fillWidth: true
                spacing: Ui.gapS
                RowLayout {
                    Layout.fillWidth: true
                    spacing: Ui.gapXl
                    UiText { objectName: "gigAccuracy"; role: "title"; elide: Text.ElideNone; text: (end.r.accuracy || 0) + " % right" }
                    UiText { Layout.fillWidth: true; role: "title"; text: "longest run " + (end.r.bestStreak || 0) }
                }
                Item {
                    id: share
                    Layout.fillWidth: true
                    implicitHeight: Math.max(8, Ui.dp(14))
                    Row {
                        anchors.fill: parent
                        Repeater {
                            model: end.marks
                            Rectangle {
                                required property var modelData
                                height: share.height
                                width: end.judged > 0 ? share.width * modelData.v / end.judged : 0
                                color: modelData.hue
                            }
                        }
                    }
                }
                Flow {
                    Layout.fillWidth: true
                    spacing: Ui.gapL
                    Repeater {
                        model: end.marks
                        Row {
                            required property var modelData
                            spacing: Ui.gapXs
                            Rectangle { width: Ui.dp(11); height: width; radius: Ui.dp(3); color: parent.modelData.hue; anchors.verticalCenter: parent.verticalCenter }
                            UiText { role: "bodyLarge"; elide: Text.ElideNone; text: parent.modelData.v + " " + parent.modelData.k; color: Ui.c.light_foreground }
                        }
                    }
                }
            }

            UiText {
                Layout.fillWidth: true
                visible: !!end.r.guessed
                role: "body"; tone: "warn"; wrapMode: Text.WordWrap
                text: "This song's tab is a guess made from the record, so the notes were judged on timing only, and its records are kept apart from a real tab's."
            }
        }

        RowLayout {  // what next, always on screen, live from the first frame
            Layout.fillWidth: true
            spacing: Ui.gapS
            GigButton {
                objectName: "gigAgain"
                Layout.fillWidth: true; Layout.preferredWidth: 2
                text: end.level && end.r.level && end.level !== end.r.level ? "PLAY LEVEL " + end.level : "AGAIN"
                icon: "play"; hint: "SW1"; onClicked: gig.start()
            }
            GigButton { Layout.fillWidth: true; Layout.preferredWidth: 2; solid: false; text: "NEXT SONG"; hint: "SW5"; onClicked: gig.nextSong() }
            GigButton { objectName: "gigSongsBack"; Layout.fillWidth: true; Layout.preferredWidth: 1; solid: false; text: "SONGS"; onClicked: gig.back() }
        }
    }
    FxBurst { id: sparks; anchors.fill: parent; property var audit: "exempt" }

    function group(n) { return String(Math.round(n)).replace(/\B(?=(\d{3})+$)/g, ",") }  // gig.group()
    function contextLine(r) {
        const name = String(r.levelName || "").toLowerCase()
        return [r.artist || "", "level " + (r.level || 1) + (name ? ", " + name : ""), (r.speed || 100) + " % speed", r.guessed ? "guessed tab" : "real tab"].filter(x => x).join(" · ")
    }
}
