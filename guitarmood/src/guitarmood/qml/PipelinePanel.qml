import QtQuick
import QtQuick.Layouts

// PIPELINE (pipeline.py, D75): every song, from imported to a public Short. The next thing to do is the one big
// card, pinned over the list; each other song's card has its cover, how far it is (ten steps), what its
// Sections still need, and its own next step. The chips show only the songs at one stage.
//
// On the responsive primitives (D95, qml/README-UI.md): a UiModal with the stages that have songs as chips in
// its tools row (one line that slides sideways on a short or narrow window), and the cards in a UiGrid: one
// column on a half tile, two with room. Each card's button sits at its foot, so a row's buttons line up.
// pipeline.data is new every 3 s while it's open: the Repeaters count rows, so the cards stay put.
UiModal {
    id: panel
    readonly property var d: pipeline ? pipeline.data : ({})
    readonly property var songs: d.songs || []
    readonly property var lanes: d.lanes || []
    property string lane: ""  // a stage picked in the chips: only its songs
    readonly property var next: d.next || null
    readonly property var nextSong: { for (const s of songs) if (next && s.id === next.song) return s; return null }
    // the next song is the big card, so the list has the others
    readonly property var shown: lane ? songs.filter(s => s.stage === lane) : songs.filter(s => !next || s.id !== next.song)
    readonly property bool tight: Ui.short || Ui.narrow
    signal go(var action)

    title: "PIPELINE"
    maxWidth: 1180
    scrollBody: false
    dismissOnScrim: true
    card.objectName: "pipelineCard"
    onVisibleChanged: if (pipeline) pipeline.setOpen(visible)

    function hueOf(kind) {  // a tone name (Ui.tone)
        return ({ film: "red", plan: "cyan", practise: "cyan", studio: "yellow", backing: "yellow", render: "magenta",
                  preview: "magenta", url: "green", wait: "selection" })[kind] || "accent"
    }
    function plain(caps) {  // pipeline.py's button words are capitals (the phone shows them so): here a sentence
        const s = String(caps || "").toLowerCase()
        return (s.charAt(0).toUpperCase() + s.slice(1)).replace(/\bdb\b/g, "dB").replace(/youtube/g, "YouTube")
            .replace(/\b(short|backing|sections?|take)\b/g, w => w.charAt(0).toUpperCase() + w.slice(1))
    }
    function artistName(a) { return String(a || "").replace(/\s*[-–]\s*Topic$/, "") }

    readonly property var laneModel: lanes.filter(l => l.count || l.key === lane)
    component LaneChip: UiChip {  // a stage: click to show only its songs
        required property int index
        readonly property var stage: panel.laneModel[index] || ({ key: "", title: "", count: 0 })
        clickable: true
        checked: panel.lane === stage.key
        hue: checked ? Ui.c.cyan : Ui.c.light_foreground
        text: panel.plain(stage.title) + " (" + stage.count + ")"
        onClicked: panel.lane = checked ? "" : stage.key
    }
    tools: [
        Item {  // the stages: wrapped with room; one line that slides sideways on a short or narrow window
            width: parent ? parent.width : 0
            height: panel.tight ? laneLine.height : laneFlow.implicitHeight
            visible: panel.laneModel.length > 1
            Flow {
                id: laneFlow
                visible: !panel.tight
                width: parent.width
                spacing: Ui.gapS
                Repeater { model: panel.tight ? 0 : panel.laneModel.length; LaneChip { width: Math.min(implicitWidth, laneFlow.width) } }
            }
            ListView {
                id: laneLine
                visible: panel.tight
                width: parent.width
                height: Ui.minTouch
                orientation: ListView.Horizontal
                spacing: Ui.gapS
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                model: panel.tight ? panel.laneModel.length : 0
                delegate: LaneChip {}
            }
        }
    ]

    component Cover: Rectangle {  // the album's cover, or the title's first letters
        property string source: ""
        property string title: ""
        implicitHeight: implicitWidth
        radius: Ui.radiusS
        color: Ui.c.selection
        clip: true
        Image { anchors.fill: parent; source: parent.source; fillMode: Image.PreserveAspectCrop
                asynchronous: true; sourceSize.width: 320; visible: status === Image.Ready }
        UiText { anchors.centerIn: parent; visible: !parent.source; role: "title"; elide: Text.ElideNone
                 text: parent.title.split(" ").filter(w => w.length).slice(0, 2).map(w => w[0].toUpperCase()).join("") }
    }
    component Steps: Row {  // the ten stages: reached, where it is now, not yet
        id: steps
        property var song: null
        readonly property int n: Math.max(1, song ? (song.stages || []).length : 1)
        spacing: Math.max(2, Ui.dp(4))
        Repeater {
            model: steps.n
            Rectangle {
                required property int index
                readonly property var stage: steps.song && steps.song.stages ? steps.song.stages[index] : null
                readonly property bool here: !!steps.song && index === steps.song.lane
                width: Math.min(Ui.dp(34), (steps.width - (steps.n - 1) * steps.spacing) / steps.n)
                height: Math.max(6, Ui.dp(8)); radius: height / 2
                color: here ? Ui.c.cyan : stage && stage.done ? Ui.c.green : Ui.c.selection
                Behavior on color { enabled: Fx.on; ColorAnimation { duration: Fx.swap } }
            }
        }
    }

    // ------------------------------------------------ the one thing to do now (pinned: never scrolls away)
    FxPanel {
        id: nextCard
        Layout.fillWidth: true
        visible: !!panel.next
        implicitHeight: nextRow.implicitHeight + 2 * (panel.tight ? Ui.gapS : Ui.gapL)
        hue: Ui.tone(panel.hueOf(panel.next ? panel.next.kind : ""))
        selected: true
        FxEnter { from: "above" }
        RowLayout {
            id: nextRow
            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: panel.tight ? Ui.gapS : Ui.gapL }
            spacing: Ui.gapL
            Cover { visible: !Ui.short; implicitWidth: Ui.dp(Ui.narrow ? 64 : 104); title: panel.next ? panel.next.title : ""
                    source: panel.nextSong ? panel.nextSong.cover || "" : "" }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: Ui.gapXs
                UiText { Layout.fillWidth: true; role: panel.tight ? "title" : "headline"; text: panel.next ? panel.next.title : "" }
                Steps { visible: !panel.tight; Layout.fillWidth: true; Layout.bottomMargin: Ui.gapXs; song: panel.nextSong }
                UiText { Layout.fillWidth: true; role: panel.tight ? "body" : "bodyLarge"; color: Ui.c.light_foreground; wrapMode: Text.WordWrap
                         maximumLineCount: panel.tight ? 1 : 2; text: panel.next ? panel.next.why : "" }
            }
            UiButton {
                objectName: "nextUp"
                Layout.maximumWidth: nextRow.width * 0.45
                text: panel.plain(panel.next ? panel.next.label : "")
                primary: true
                size: panel.tight ? "m" : "l"
                tone: panel.hueOf(panel.next ? panel.next.kind : "")
                onClicked: panel.go(panel.d.next)
            }
        }
    }

    ColumnLayout {  // nothing imported yet
        visible: panel.songs.length === 0
        Layout.fillWidth: true
        Layout.topMargin: Ui.short ? 0 : Ui.gapXl
        spacing: Ui.gapM
        UiIcon { Layout.alignment: Qt.AlignHCenter; name: "note"; size: Ui.display; color: Ui.c.cyan }
        UiText { Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter; role: "title"; text: "No songs yet" }
        UiText { Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; role: "bodyLarge"
                 text: "Add a song and this page takes it step by step to a public Short." }
        UiButton { Layout.alignment: Qt.AlignHCenter; size: "l"; text: "Add a song in STUDIO"; primary: true; tone: "cyan"
                   onClicked: panel.go({ kind: "studio", song: "", enabled: true }) }
    }

    UiScroll {
        Layout.fillWidth: true
        Layout.fillHeight: true
        visible: panel.songs.length > 0

        UiGrid {
            id: cards
            Layout.fillWidth: true
            minCell: 520
            maxColumns: 2
            Repeater {
                model: panel.shown.length
                FxPanel {
                    id: songCard
                    required property int index
                    readonly property var song: panel.shown[index] || ({ title: "", artist: "", cover: "", lane: 0, stages: [] })
                    readonly property var nx: song.next || ({})
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    implicitHeight: cardRow.implicitHeight + 2 * Ui.gapM
                    border.width: 0
                    FxEnter { order: songCard.index }
                    RowLayout {
                        id: cardRow
                        anchors { fill: parent; margins: Ui.gapM }
                        spacing: Ui.gapM
                        Cover { Layout.alignment: Qt.AlignTop; implicitWidth: Ui.dp(songCard.width < Ui.dp(460) ? 56 : 84); title: songCard.song.title; source: songCard.song.cover || "" }
                        ColumnLayout {
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            spacing: Ui.gapXs
                            UiText { Layout.fillWidth: true; role: "bodyLarge"; font.bold: true; color: Ui.c.bright_foreground; text: songCard.song.title }
                            UiText { Layout.fillWidth: true; visible: text !== ""; text: panel.artistName(songCard.song.artist) }
                            Steps { Layout.fillWidth: true; Layout.topMargin: Ui.gapXs; Layout.bottomMargin: Ui.gapXs; song: songCard.song }
                            UiText { Layout.fillWidth: true; wrapMode: Text.WordWrap; maximumLineCount: 3; color: Ui.c.light_foreground; text: songCard.nx.why || "" }
                            Item { Layout.fillHeight: true }
                            UiButton {
                                // the card's own next step: it scrolls with its card (the big card, pinned above, is the panel's)
                                audit: ["action-hidden"]
                                Layout.alignment: Qt.AlignRight
                                Layout.maximumWidth: cardRow.width * 0.8
                                visible: !!songCard.nx.enabled
                                text: panel.plain(songCard.nx.label)
                                tone: panel.hueOf(songCard.nx.kind)
                                onClicked: panel.go(songCard.nx)
                            }
                        }
                    }
                }
            }
        }
    }
}
