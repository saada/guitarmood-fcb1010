import QtQuick
import QtQuick.Layouts

// TONE (experiments D102): the playing preset's sound, by words. Each word is a rigs/vocab.csv move
// (`tone3000.py tune STEM WORD`), heard on the rig in a fraction of a second (tone_bridge.py: tone.csv's
// cells, a rebuild of the live preset and its own Program Change), kept in HISTORY and undoable.
// Before / Now plays the sound from before this sitting's words; Reset puts every word cell back as shipped.
// Claude (VIBE) stays one tap away for a new sound.
//
// The sound is a row of faders (D119): a word under the pointer shows where it would push them, a tap pushes them there at
// once, and the rig's own answer lands on them after. Before puts them back where they were while it plays.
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
    // Another sound's words and faders take a moment to work out. The tiles stand from the start (they can't be said yet),
    // and the faders wait where they are, then go to the new sound: nothing leaves the page and comes back.
    readonly property var vocab: t.vocab || []
    readonly property int tiles: Math.max(vocab.length, words.length)
    property var shape: []
    function settle() { if ((t.shape || []).length || !t.stem) shape = t.shape || [] }
    onTChanged: settle()
    readonly property var last: t.last || ({})
    readonly property bool abOk: !!(t.ab && t.ab.ok)
    readonly property bool onA: !!(t.ab && t.ab.on === "a")
    property var over: null       // the word under the pointer: where it would push the faders
    readonly property var busyTo: (words.find(w => w.word === t.busy) || {}).to || ({})
    signal close()
    signal askClaude()
    onVisibleChanged: tone.setShown(visible)
    Component.onCompleted: if (visible) { tone.setShown(true); settle() } else settle()
    onWordsChanged: over = null
    Shortcut { sequence: "Escape"; enabled: view.visible && !view.page; onActivated: view.close() }

    function status() {  // one line: what's wrong, what a word is for, or what just happened
        if (t.error) return t.error
        if (over) return over.ok ? over.why : over.reason
        if (t.busy) return t.busy === "reset" ? "Putting it back as shipped" : "Making it " + t.busy
        if (!t.live) return t.name ? "The rig is off, so words only show what they would do" : "Pick a sound on the pedal first"
        if (!last.word) return "Tap a word to hear it"
        if (last.say) return last.say
        return [last.word + (last.heardS ? ", heard in " + last.heardS.toFixed(1) + " s" : "")].concat(last.notes || []).join("; ")
    }

    // ------------------------------------------------------------------ the sound: its name, its faders, before and now
    component Faders: Item {
        id: desk
        objectName: "toneFaders"
        implicitHeight: Ui.dp(190)
        readonly property int n: view.shape.length
        readonly property real col: n ? width / n : width
        readonly property real cap: Math.min(col * 0.62, Ui.dp(38))
        readonly property real run: height - names.height - capH      // how far a cap travels
        readonly property real capH: Math.max(8, Ui.dp(12))
        Item { id: names; anchors.bottom: parent.bottom; width: 1; height: Ui.caption * 1.8 }
        Repeater {
            model: desk.n  // a count: a word moves the faders, never remakes them
            Item {
                id: fader
                required property int index
                objectName: "fader-" + (s.col || index)
                readonly property var s: view.shape[index] || ({})
                readonly property var overTo: view.over && view.over.to ? view.over.to[s.col] : undefined
                // the truth, or a tapped word's place until the rig answers
                readonly property real goal: view.onA && typeof s.a === "number" ? s.a
                                             : view.busyTo[s.col] !== undefined ? view.busyTo[s.col] : s.at || 0
                property real at: goal
                Behavior on at { enabled: Fx.on; NumberAnimation { duration: Fx.swap; easing.type: Fx.out } }
                readonly property bool moved: typeof s.shipped === "number" && Math.abs(goal - s.shipped) > 0.002
                readonly property bool aimed: typeof overTo === "number" && Math.abs(overTo - goal) > 0.002
                function y0(v) { return (1 - v) * desk.run + desk.capH / 2 }
                x: index * desk.col; width: desk.col; height: desk.height
                Rectangle {  // the slot
                    anchors.horizontalCenter: parent.horizontalCenter
                    y: desk.capH / 2; width: Math.max(3, Ui.dp(4)); height: desk.run; radius: width / 2
                    color: Ui.c.selection
                }
                Rectangle {  // as shipped: a notch across the slot
                    visible: typeof fader.s.shipped === "number"
                    anchors.horizontalCenter: parent.horizontalCenter
                    y: fader.y0(fader.s.shipped || 0) - height / 2; width: desk.cap * 0.7; height: Math.max(1, Ui.dp(2))
                    color: Ui.c.muted
                }
                Rectangle {  // the way from there to here
                    visible: fader.moved
                    anchors.horizontalCenter: parent.horizontalCenter
                    readonly property real a: fader.y0(fader.s.shipped || 0)
                    readonly property real b: fader.y0(fader.at)
                    y: Math.min(a, b); width: Math.max(3, Ui.dp(4)); height: Math.abs(b - a)
                    color: Ui.c.magenta
                }
                Rectangle {  // where the word under the pointer would put it
                    visible: fader.aimed
                    x: (parent.width - width) / 2; y: fader.y0(fader.aimed ? fader.overTo : 0) - height / 2
                    width: desk.cap; height: desk.capH; radius: Ui.radiusS / 2
                    color: Qt.alpha(Ui.c.magenta, 0.25)
                    border.width: 2 * Ui.line; border.color: Ui.c.magenta
                }
                Rectangle {
                    objectName: "faderCap"
                    x: (parent.width - width) / 2; y: fader.y0(fader.at) - height / 2
                    width: desk.cap; height: desk.capH; radius: Ui.radiusS / 2
                    color: fader.moved ? Ui.c.magenta : Ui.c.foreground
                }
                UiText {
                    anchors { bottom: parent.bottom; horizontalCenter: parent.horizontalCenter }
                    visible: desk.col >= Ui.dp(38) || fader.index % 2 === 0
                    width: desk.col >= Ui.dp(38) ? desk.col * 1.25 : desk.col * 2
                    horizontalAlignment: Text.AlignHCenter
                    role: "caption"
                    text: fader.s.label || ""
                }
            }
        }
    }

    component AB: RowLayout {  // tap to switch, hold Before to hear it while held
        spacing: Ui.gapS
        Repeater {
            model: [{ k: "a", label: "Before" }, { k: "b", label: "Now" }]
            FxPanel {
                id: half
                required property var modelData
                objectName: "tone-" + modelData.k
                property bool held: false
                Layout.fillWidth: true
                Layout.preferredWidth: 1
                Layout.preferredHeight: Ui.touchLarge
                hue: Ui.c.magenta
                selected: view.abOk && (modelData.k === "a") === view.onA
                hot: hit.containsMouse && hit.enabled
                pressed: hit.pressed
                Accessible.role: Accessible.Button
                Accessible.name: modelData.label
                UiText { anchors.centerIn: parent; role: "bodyLarge"; font.bold: true; text: half.modelData.label
                         color: half.selected ? Ui.c.bright_foreground : view.abOk ? Ui.c.foreground : Ui.c.dark_foreground }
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

    component Sound: ColumnLayout {
        id: sound
        property real deskH: 0   // the faders' height; 0: what's left of the column's
        spacing: Ui.gapM
        UiStageText {
            Layout.fillWidth: true; Layout.preferredWidth: 1
            Layout.preferredHeight: max * 1.25
            max: Ui.short ? Ui.headline : Math.min(Ui.stage, Ui.display)
            min: Ui.title
            fitHeight: true
            text: view.t.name || "No sound yet"
        }
        Faders { Layout.fillWidth: true; Layout.fillHeight: sound.deskH === 0; Layout.preferredHeight: sound.deskH || Ui.dp(110); visible: view.shape.length > 0 }
        AB { Layout.fillWidth: true; visible: view.shape.length > 0 }
    }

    component Status: UiText {
        role: "body"
        tone: view.t.error ? "bad" : view.t.busy ? "magic" : ""
        wrapMode: Text.WordWrap
        maximumLineCount: 2
        Layout.preferredHeight: Ui.body * 2.9   // two lines, whatever it says: nothing under it moves
        text: view.status()
    }

    component Words: UiGrid {  // the words, opposites side by side
        id: grid
        property real roomH: 0   // the height to fill, when there's more than the words need
        readonly property int rows_: Math.ceil(view.tiles / Math.max(1, columns))
        minCell: 130
        maxColumns: width >= Ui.dp(600) ? 4 : 2
        columnSpacing: Ui.gapS; rowSpacing: Ui.gapS
        Repeater {
            model: view.tiles
            FxPanel {
                id: wd
                required property int index
                readonly property var w: view.words[index] || ({ word: view.vocab[index] || "", ok: false, reason: "" })
                readonly property bool busy: view.t.busy === w.word && w.word !== ""
                readonly property bool can: !!w.ok && !!view.t.live && !view.t.busy
                objectName: "word-" + w.word
                Layout.fillWidth: true
                Layout.fillHeight: true
                implicitHeight: Math.max(Ui.touchLarge, Math.min(Ui.dp(96), (grid.roomH - (grid.rows_ - 1) * grid.rowSpacing) / Math.max(1, grid.rows_)))
                border.width: selected ? 2 * Ui.line : 0
                color: selected ? Qt.tint(Ui.c.darker_background, Qt.alpha(hue, 0.18)) : hot ? Ui.c.selection : Ui.c.lighter_background
                hue: Ui.c.magenta
                selected: busy
                hot: wHit.containsMouse && !!w.ok
                pressed: wHit.pressed && can
                Accessible.role: Accessible.Button
                Accessible.name: w.word
                FxEnter { order: wd.index }
                UiText { anchors.centerIn: parent; width: parent.width - 2 * Ui.gapS; horizontalAlignment: Text.AlignHCenter
                         role: Ui.level >= 2 ? "title" : "bodyLarge"
                         color: wd.w.ok ? Ui.c.bright_foreground : Ui.c.dark_foreground; text: wd.w.word }
                MouseArea {
                    id: wHit
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: wd.can ? Qt.PointingHandCursor : Qt.ArrowCursor
                    onContainsMouseChanged: if (containsMouse) view.over = wd.w; else if (view.over && view.over.word === wd.w.word) view.over = null
                    onClicked: if (wd.can) { view.over = null; tone.say(wd.w.word) }
                }
                Connections {  // it landed on the rig
                    target: view
                    function onLanded(word) { if (word === wd.w.word) { const p = wd.mapToItem(view, wd.width / 2, wd.height / 2); sparks.burst(p.x, p.y, Ui.c.magenta, 12) } }
                }
            }
        }
    }
    signal landed(string word)
    property string wasBusy: ""
    readonly property string busyNow: t.busy || ""
    onBusyNowChanged: {
        if (busyNow === "" && wasBusy !== "" && !t.error && visible) landed(wasBusy)
        wasBusy = busyNow
    }

    component Acts: Row {
        spacing: Ui.gapS
        UiButton { text: "Undo"; hint: Ui.narrow ? "" : "Ctrl+Z"; action: true; enabled: !!view.t.canUndo && !view.t.busy; onClicked: tone.undoLast() }
        UiButton { text: "Reset to shipped"; action: true; enabled: view.t.shipped === false && !view.t.busy && !!view.t.live; onClicked: tone.reset() }
        UiButton { text: "Ask Claude"; action: true; onClicked: view.askClaude() }
    }

    // ------------------------------------------------------------------ as a sheet
    Loader {
        anchors.fill: parent
        active: !view.page
        sourceComponent: UiModal {
            title: "Tone"
            accent: Ui.c.magenta
            maxWidth: 1240
            dismissOnScrim: true
            onClose: view.close()
            actions: [ Acts {} ]
            Sound { Layout.fillWidth: true; deskH: Ui.dp(190) }
            Status { Layout.fillWidth: true }
            Words { Layout.fillWidth: true }
        }
    }

    // ------------------------------------------------------------------ as a page (the TONE mode): the sound beside its words,
    // or over them in a narrow window (then the page scrolls)
    Loader {
        anchors.fill: parent
        active: view.page
        sourceComponent: Rectangle {
            id: pageRoot
            // a mode's page has no Close: the mode bar leaves it (a sheet has its own Close)
            property var audit: ["no-close"]
            color: "transparent"   // the shell's light shows behind it
            readonly property bool beside: width >= Ui.dp(880) && height >= Ui.dp(300)
            ColumnLayout {
                anchors { fill: parent; margins: pageRoot.beside ? Ui.gapM : Ui.gapS }
                spacing: Ui.gapM
                RowLayout {
                    visible: pageRoot.beside
                    Layout.fillWidth: true; Layout.fillHeight: true
                    spacing: Ui.gapXl
                    Sound {
                        Layout.fillHeight: true
                        Layout.preferredWidth: pageRoot.width * 0.42; Layout.maximumWidth: pageRoot.width * 0.42
                    }
                    UiScroll {
                        id: wordScroll
                        Layout.fillWidth: true; Layout.fillHeight: true
                        Words { Layout.fillWidth: true; roomH: wordScroll.height - 4 }
                    }
                }
                UiScroll {
                    visible: !pageRoot.beside
                    Layout.fillWidth: true; Layout.fillHeight: true
                    Sound { Layout.fillWidth: true; deskH: Ui.short ? Ui.dp(120) : Ui.dp(220) }
                    Words { Layout.fillWidth: true }
                }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: Ui.gapL
                    Status { visible: !Ui.narrow; Layout.fillWidth: true; Layout.preferredWidth: 1; verticalAlignment: Text.AlignVCenter }
                    Item { visible: Ui.narrow; Layout.fillWidth: true }
                    Acts { Layout.alignment: Qt.AlignVCenter }
                }
            }
        }
    }
    FxBurst { id: sparks; anchors.fill: parent }
}
