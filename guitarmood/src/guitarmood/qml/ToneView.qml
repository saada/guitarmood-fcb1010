import QtQuick
import QtQuick.Layouts

// TONE (experiments D102): the playing preset's sound, by words. Each word is a rigs/vocab.csv move
// (`tone3000.py tune STEM WORD`), heard on the rig in a fraction of a second (tone_bridge.py: tone.csv's
// cells, a rebuild of the live preset and its own Program Change), kept in HISTORY and undoable.
// A/B plays the sound from before this sitting's words; RESET puts every word cell back as shipped.
// Claude (VIBE) stays one tap away for a new sound.
//
// Root API (qml/README-UI.md "TONE"): mount it as a page or as a sheet.
//   ToneView { anchors.fill: parent; page: true; onAskClaude: win.openVibe("tune", "") }   // the TONE mode
//   ToneView { anchors.fill: parent; visible: tone.shown; onClose: tone.hide(); onAskClaude: … }  // a sheet
// page: true = a full-height page with its own action row; false = a UiModal over the board.
// It follows the playing preset while visible (tone.setShown), and drops A back to B when hidden.
// Data: the `tone` context property (tone_bridge.ToneBridge.state).
Item {
    id: view
    objectName: "toneView"
    property bool page: false
    readonly property var t: tone.state || ({})
    readonly property var words: t.words || []
    readonly property var last: t.last || ({})
    readonly property bool abOk: !!(t.ab && t.ab.ok)
    readonly property bool onA: !!(t.ab && t.ab.on === "a")
    signal close()
    signal askClaude()
    onVisibleChanged: tone.setShown(visible)
    Component.onCompleted: if (visible) tone.setShown(true)
    Shortcut { sequence: "Escape"; enabled: view.visible && !view.page; onActivated: view.close() }

    function heardLine() {
        if (t.error) return t.error
        if (t.busy) return t.busy === "reset" ? "Putting it back as shipped…" : "“" + t.busy + "”…"
        if (!last.word) return t.live ? "Tap a word: it's heard on the rig in a fraction of a second, and undoable."
                                      : (t.why || "Display only") + ": the words play on the rig."
        if (last.say) return last.say
        var how = last.how === "reload" ? "reloaded" : last.how === "cc" ? "by CC, no reload" : "saved"
        var d = (last.diff || []).map(d => d.text).join(" · ")
        return last.word + (last.heardS ? " · heard in " + last.heardS.toFixed(2) + " s (" + how + ")" : " · " + how)
               + (d ? " · " + d : "") + ((last.notes || []).length ? " · " + last.notes.join("; ") : "")
    }

    // ------------------------------------------------------------------ the pieces
    component Head: ColumnLayout {  // the sound, where it plays, and whether it's as shipped
        spacing: Ui.gapXs
        UiText { Layout.fillWidth: true; role: "label"; tone: "magic"; text: "TONE · SAY IT" }
        UiStageText {
            Layout.fillWidth: true; Layout.preferredWidth: 1
            Layout.preferredHeight: Ui.short ? Ui.headline * 1.3 : Math.min(Ui.stage, Ui.display) * 1.25
            max: Ui.short ? Ui.headline : Math.min(Ui.stage, Ui.display)
            min: Ui.title
            fitHeight: true
            text: view.t.name || "No sound playing yet"
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.gapS
            UiChip { text: view.t.live ? "● LIVE ON THE RIG" : "○ " + (view.t.why || "DISPLAY ONLY").toUpperCase(); tone: view.t.live ? "good" : "muted"; filled: !!view.t.live }
            UiChip { visible: view.t.shipped === true || view.t.shipped === false; text: view.t.shipped ? "AS SHIPPED" : "CHANGED FROM SHIPPED"; tone: view.t.shipped ? "info" : "warn" }
        }
    }

    component AB: ColumnLayout {  // one big A | B: tap to switch, hold A to hear it while held
        spacing: Ui.gapXs
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.gapS
            Repeater {
                model: [{ k: "a", label: "A · BEFORE", tone: "info" }, { k: "b", label: "B · NOW", tone: "magic" }]
                Rectangle {
                    id: half
                    required property var modelData
                    readonly property bool on: (modelData.k === "a") === view.onA
                    readonly property color hue: Ui.tone(modelData.tone)
                    property bool held: false
                    Layout.fillWidth: true
                    Layout.preferredHeight: Ui.touchLarge * 1.25
                    radius: Ui.radiusM
                    opacity: view.abOk ? 1 : 0.4
                    color: on ? Qt.alpha(hue, 0.28) : hit.containsMouse ? Ui.c.lighter_background : "transparent"
                    border.width: on ? 2 * Ui.line : Ui.line
                    border.color: on ? hue : Ui.c.selection
                    Accessible.role: Accessible.Button
                    Accessible.name: modelData.label
                    UiText {
                        anchors.centerIn: parent
                        width: parent.width - 2 * Ui.gapS
                        horizontalAlignment: Text.AlignHCenter
                        role: "title"
                        tone: half.on ? half.modelData.tone : ""
                        text: (half.on ? "▶ " : "") + half.modelData.label
                    }
                    MouseArea {
                        id: hit
                        anchors.fill: parent
                        hoverEnabled: true
                        enabled: view.abOk
                        cursorShape: Qt.PointingHandCursor
                        pressAndHoldInterval: 300
                        onPressAndHold: if (half.modelData.k === "a") { half.held = true; tone.ab("a") }
                        onReleased: if (half.held) { half.held = false; tone.ab("b") }
                        onCanceled: if (half.held) { half.held = false; tone.ab("b") }
                        onClicked: if (!half.held) tone.ab(half.modelData.k)
                    }
                }
            }
        }
        UiText {
            Layout.fillWidth: true; role: "caption"
            text: view.abOk ? "A is this sound before today's words. Tap to switch, or hold A to hear it while held."
                            : "A/B: tap a word first, then compare it with the sound before."
        }
    }

    component Words: UiGrid {  // the words, two to four across, each with what it moves
        minCell: Ui.narrow ? 150 : 190
        maxColumns: 4
        Repeater {
            model: view.words
            Rectangle {
                id: wd
                required property var modelData
                readonly property bool busy: view.t.busy === modelData.word
                readonly property bool can: !!modelData.ok && !!view.t.live && !view.t.busy
                Layout.fillWidth: true
                Layout.fillHeight: true
                implicitHeight: Math.max(Ui.touchLarge * 1.2, col.implicitHeight + 2 * Ui.gapS)
                radius: Ui.radiusM
                opacity: modelData.ok ? 1 : 0.45
                color: busy ? Qt.alpha(Ui.c.magenta, 0.3) : wHit.containsMouse && can ? Ui.c.lighter_background : Qt.alpha(Ui.c.background, 0.6)
                border.width: busy ? 2 * Ui.line : Ui.line
                border.color: busy ? Ui.c.magenta : Ui.c.selection
                Accessible.role: Accessible.Button
                Accessible.name: modelData.word
                ColumnLayout {
                    id: col
                    anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: Ui.gapS }
                    spacing: 0
                    UiText { Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter; role: "title"; text: wd.modelData.word }
                    UiText {
                        Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter; role: "caption"
                        text: wd.modelData.ok ? wd.modelData.does : wd.modelData.reason
                    }
                }
                MouseArea {
                    id: wHit
                    anchors.fill: parent
                    hoverEnabled: true
                    enabled: wd.can
                    cursorShape: Qt.PointingHandCursor
                    onClicked: tone.say(wd.modelData.word)
                }
            }
        }
    }

    component Changes: ColumnLayout {  // this sound's words, newest first
        spacing: Ui.gapXs
        visible: (view.t.changes || []).length > 0
        UiText { Layout.fillWidth: true; role: "label"; text: "THIS SOUND'S CHANGES" }
        Repeater {
            model: (view.t.changes || []).slice(0, Ui.short ? 3 : 5)
            UiText {
                required property var modelData
                Layout.fillWidth: true
                role: "body"
                opacity: modelData.undone ? 0.45 : 1
                font.strikeout: modelData.undone
                text: (modelData.isUndo ? "↶ " : "• ") + modelData.title + " · " + modelData.ago
            }
        }
    }

    component Body: ColumnLayout {
        spacing: Ui.gapM
        Head { Layout.fillWidth: true }
        AB { Layout.fillWidth: true }
        UiText {
            Layout.fillWidth: true
            role: "bodyLarge"
            tone: view.t.error ? "bad" : view.t.busy ? "magic" : ""
            wrapMode: Text.WordWrap
            maximumLineCount: 3
            text: view.heardLine()
        }
        Words { Layout.fillWidth: true }
        Changes { Layout.fillWidth: true }
    }

    // ------------------------------------------------------------------ as a sheet
    Loader {
        anchors.fill: parent
        active: !view.page
        sourceComponent: UiModal {
            title: "TONE"
            subtitle: "Say how it should sound: each word is heard on the rig in a fraction of a second"
            accent: Ui.c.magenta
            maxWidth: 1240
            dismissOnScrim: true
            onClose: view.close()
            footerText: "A word moves the same tone.csv cells as `tone3000.py tune`"
            actions: [
                UiButton { text: "Ask Claude"; icon: "✦"; tone: "magic"; action: true; onClicked: view.askClaude() },
                UiButton { text: "Reset to shipped"; tone: "warn"; action: true; enabled: view.t.shipped === false && !view.t.busy && !!view.t.live; onClicked: tone.reset() },
                UiButton { text: "Undo"; hint: "Ctrl+Z"; action: true; enabled: !!view.t.canUndo && !view.t.busy; onClicked: tone.undoLast() }
            ]
            Body { Layout.fillWidth: true }
        }
    }

    // ------------------------------------------------------------------ as a page (the TONE mode)
    Loader {
        anchors.fill: parent
        active: view.page
        sourceComponent: Rectangle {
            // a mode's page has no Close: the mode bar leaves it (a sheet has its own Close)
            property var audit: ["no-close"]
            color: Ui.c.background
            ColumnLayout {
                anchors { fill: parent; margins: Ui.margin }
                spacing: Ui.gapM
                UiScroll {
                    Layout.fillWidth: true; Layout.fillHeight: true
                    Body { Layout.fillWidth: true }
                }
                Flow {
                    Layout.fillWidth: true
                    spacing: Ui.gapS
                    layoutDirection: Qt.RightToLeft
                    UiButton { text: "Ask Claude"; icon: "✦"; tone: "magic"; action: true; onClicked: view.askClaude() }
                    UiButton { text: "Reset to shipped"; tone: "warn"; action: true; enabled: view.t.shipped === false && !view.t.busy && !!view.t.live; onClicked: tone.reset() }
                    UiButton { text: "Undo"; hint: "Ctrl+Z"; action: true; enabled: !!view.t.canUndo && !view.t.busy; onClicked: tone.undoLast() }
                }
            }
        }
    }
}
