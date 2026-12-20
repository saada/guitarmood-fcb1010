import QtQuick
import QtQuick.Layouts

// GIG's end screen (experiments D110): the score, big, then the stars, the record, and what went how, from
// gig_bridge's state.result (gig.end_result) and state.lines (gig.end_lines: the same words, for tests).
// Stars from the accuracy (right ÷ judged): ★★★★★ 95 %, ★★★★ 85, ★★★ 70, ★★ 50, ★ under 50.
// A beaten record gets its moment: NEW RECORD, a pulse (reducedMotion: none) and gig-record's sound (played
// by the bridge, once). The hardest stretch has one button: PRACTISE IT (LEARN opens on those bars).
//
// Root API: r (the result map), lines, reducedMotion.
Item {
    id: end
    objectName: "gigEnd"
    property var r: ({})
    property var lines: []
    property bool reducedMotion: false
    readonly property var c: r.counts || ({})
    readonly property bool wide: width >= Ui.dp(900)

    ColumnLayout {
        anchors.fill: parent
        spacing: Ui.short ? Ui.gapXs : Ui.gapS

        UiText {
            Layout.fillWidth: true
            role: "label"; color: Ui.c.orange
            text: "THE GIG IS OVER · " + (end.r.title || "") + (end.r.artist && Ui.level >= 2 ? " · " + end.r.artist : "")
        }

        UiScroll {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: Ui.short ? Ui.gapXs : Ui.gapM

            GridLayout {  // the score and the stars; beside them (wide) or under them, the record
                Layout.fillWidth: true
                columns: end.wide ? 2 : 1
                columnSpacing: Ui.gapXl
                rowSpacing: Ui.gapXs
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.preferredWidth: 3
                    spacing: 0
                    UiText { role: "label"; text: "SCORE" }
                    UiStageText {
                        id: score
                        objectName: "gigFinalScore"
                        Layout.fillWidth: true; Layout.preferredWidth: 1
                        max: Ui.short ? Ui.stage : Ui.hero; min: Ui.title
                        text: end.r.scoreText || "0"
                        color: end.r.newRecord ? Ui.c.yellow : Ui.c.bright_foreground
                    }
                    UiStageText {
                        objectName: "gigStars"
                        Layout.fillWidth: true; Layout.preferredWidth: 1
                        max: Ui.stage; min: Ui.title
                        text: end.r.starText || "☆☆☆☆☆"
                        color: Ui.c.yellow
                        Accessible.name: (end.r.stars || 0) + " stars of 5"
                    }
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.preferredWidth: 2
                    spacing: Ui.gapXs
                    Rectangle {  // NEW RECORD: the moment (a pulse unless reduced motion)
                        id: badge
                        objectName: "gigNewRecord"
                        visible: !!end.r.newRecord || !!end.r.firstRecord
                        Layout.fillWidth: true
                        implicitHeight: badgeText.implicitHeight + 2 * Ui.gapS
                        radius: Ui.radiusM
                        color: Qt.alpha(Ui.c.yellow, end.r.newRecord ? 0.25 : 0.12)
                        border.width: Math.max(2, 2 * Ui.line)
                        border.color: Ui.c.yellow
                        UiStageText {
                            id: badgeText
                            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: Ui.gapS }
                            max: end.r.newRecord ? Ui.stage : Ui.title; min: Ui.label
                            horizontalAlignment: Text.AlignHCenter
                            text: end.r.newRecord ? "NEW RECORD" : "FIRST RECORD"
                            color: Ui.c.yellow
                        }
                        SequentialAnimation on opacity {
                            running: badge.visible && !!end.r.newRecord && !end.reducedMotion
                            loops: 3
                            NumberAnimation { to: 0.45; duration: 260 }
                            NumberAnimation { to: 1; duration: 360 }
                        }
                    }
                    UiText {
                        Layout.fillWidth: true
                        role: "bodyLarge"
                        visible: end.r.recordBefore !== null && end.r.recordBefore !== undefined
                        text: (end.r.newRecord ? "WAS " : "RECORD ") + (end.r.recordBeforeText || "")
                    }
                    UiText { Layout.fillWidth: true; role: "body"; wrapMode: Text.WordWrap; text: end.contextLine(end.r) }
                }
            }

            UiGrid {  // the numbers, each in its own tile
                Layout.fillWidth: true
                minCell: 150
                maxColumns: 7
                Repeater {
                    model: [
                        { k: "ACCURACY", v: (end.r.accuracy || 0) + " %", tone: (end.r.accuracy || 0) >= 85 ? "good" : (end.r.accuracy || 0) >= 70 ? "warn" : "bad" },
                        { k: "BEST STREAK", v: String(end.r.bestStreak || 0), tone: "" },
                        { k: "HIT", v: String(end.c.hit || 0), tone: "#009E73" },
                        { k: "EARLY", v: String(end.c.early || 0), tone: "#56B4E9" },
                        { k: "LATE", v: String(end.c.late || 0), tone: "#E69F00" },
                        { k: "WRONG", v: String(end.c.wrong || 0), tone: "#CC79A7" },
                        { k: "MISSED", v: String(end.c.miss || 0), tone: "#D55E00" }
                    ]
                    Rectangle {
                        required property var modelData
                        Layout.fillWidth: true
                        implicitHeight: tileCol.implicitHeight + 2 * Ui.gapS
                        radius: Ui.radiusM
                        color: Ui.c.dark_background
                        border.width: Ui.line
                        border.color: Ui.c.selection
                        ColumnLayout {
                            id: tileCol
                            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: Ui.gapS }
                            spacing: 0
                            UiText { Layout.fillWidth: true; role: "caption"; text: modelData.k }
                            UiStageText { Layout.fillWidth: true; Layout.preferredWidth: 1; max: Math.round(Ui.stage * 0.8); min: Ui.title
                                          text: modelData.v; tone: modelData.tone }
                        }
                    }
                }
            }

            Rectangle {  // the hardest stretch, and the one button to practise it
                objectName: "gigHardest"
                Layout.fillWidth: true
                implicitHeight: hardRow.implicitHeight + 2 * Ui.gapM
                radius: Ui.radiusL
                color: Ui.c.dark_background
                border.width: Ui.line
                border.color: end.r.hardest ? Ui.c.cyan : Ui.c.green
                GridLayout {
                    id: hardRow
                    anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: Ui.gapM }
                    columns: end.width >= Ui.dp(700) ? 2 : 1
                    columnSpacing: Ui.gapM
                    rowSpacing: Ui.gapXs
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 0
                        UiText { Layout.fillWidth: true; role: "label"; text: end.r.hardest ? "HARDEST STRETCH" : "NO SLIPS TO PRACTISE" }
                        UiText {
                            Layout.fillWidth: true; role: "headline"
                            text: !end.r.hardest ? "A CLEAN GIG"
                                  : (end.r.hardest.first === end.r.hardest.last ? "BAR " + end.r.hardest.first : "BARS " + end.r.hardest.first + "–" + end.r.hardest.last)
                                    + " · " + end.r.hardest.slips + " SLIPS"
                        }
                    }
                    UiButton {
                        objectName: "gigPractise"
                        visible: !!end.r.hardest
                        size: "l"; tone: "info"
                        text: "PRACTISE IT IN LEARN"; hint: "SW4"
                        onClicked: gig.practise()
                    }
                }
            }

            UiText {
                Layout.fillWidth: true
                visible: !!end.r.guessed
                role: "body"; tone: "warn"; wrapMode: Text.WordWrap
                text: "AUTO TAB · GUESSED: this song's tab is basic-pitch's guess, so the notes were judged on timing only, and its records are kept apart from a real tab's."
            }
        }

        RowLayout {  // what next, always on screen
            Layout.fillWidth: true
            spacing: Ui.gapS
            UiButton { objectName: "gigAgain"; size: "l"; primary: true; tone: "orange"; text: "▶ AGAIN"; hint: "SW1"; onClicked: gig.start() }
            UiButton { size: "l"; text: "NEXT SONG"; hint: "SW5"; onClicked: gig.nextSong() }
            Item { Layout.fillWidth: true }
            UiButton { objectName: "gigSongs"; size: "l"; icon: "◂"; text: "SONGS"; onClicked: gig.back() }
        }
    }

    function contextLine(r) {
        return ["LEVEL " + (r.level || 1), r.levelName || "", "AT " + (r.speed || 100) + " % SPEED", r.guessed ? "AUTO TAB" : "REAL TAB"].filter(x => x).join(" · ")
    }
}
