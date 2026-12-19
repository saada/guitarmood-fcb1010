import QtQuick
import QtQuick.Layouts

// PIPELINE (pipeline.py, D75): every song, from imported to a public Short. A lane strip counts the
// songs at each stage (click one to show only those), NEXT UP is the one thing to do now, and each
// song's card says where it is, what its Sections still need for the gate, and its one next action.
//
// On the responsive primitives (D95, qml/README-UI.md): a UiModal with the lanes as chips in its tools
// row (a short or narrow window shows only the lanes that have songs), NEXT UP pinned over the list so
// its button never scrolls away, and the cards in a UiGrid: one column on a half tile, two with room.
// Each card's button sits at its foot, right-aligned, so the cards of a row line theirs up.
UiModal {
    id: panel
    readonly property var d: pipeline ? pipeline.data : ({})
    readonly property var songs: d.songs || []
    readonly property var lanes: d.lanes || []
    property string lane: ""  // a lane picked in the strip: only its songs
    readonly property var shown: lane ? songs.filter(s => s.stage === lane) : songs
    readonly property bool tight: Ui.short || Ui.narrow
    signal go(var action)

    title: "PIPELINE"
    subtitle: panel.songs.length ? "from a song to a public Short · " + panel.songs.length + (panel.songs.length === 1 ? " song" : " songs")
                                   + ((panel.d.counts || {}).public ? " · " + panel.d.counts.public + " public" : "")
                                 : "from a song to a public Short"
    maxWidth: 1180
    scrollBody: false
    dismissOnScrim: true
    card.objectName: "pipelineCard"
    onVisibleChanged: if (pipeline) pipeline.setOpen(visible)

    function hueOf(kind) {  // a tone name (Ui.tone)
        return ({ film: "red", plan: "cyan", practise: "cyan", studio: "yellow", backing: "yellow", render: "magenta",
                  preview: "magenta", url: "green", wait: "selection" })[kind] || "accent"
    }

    readonly property var laneModel: songs.length ? lanes.map((l, i) => Object.assign({ n: i + 1 }, l))
                                                     .filter(l => !tight || l.count || l.key === lane) : []
    component LaneChip: UiChip {  // a lane, counted: click to show only its songs
        required property var modelData
        readonly property bool picked: panel.lane === modelData.key
        clickable: true
        checked: picked
        bold: modelData.count > 0
        size: "s"
        hue: picked ? Ui.c.cyan : modelData.count ? Ui.c.bright_foreground : Ui.c.muted
        text: modelData.n + " " + modelData.title + (modelData.count ? "  " + modelData.count : "")
        onClicked: panel.lane = picked ? "" : modelData.key
    }
    tools: [
        Item {  // the lanes: wrapped with room; one line that slides sideways on a short or narrow window
            width: parent ? parent.width : 0
            height: panel.tight ? laneLine.height : laneFlow.implicitHeight
            visible: panel.laneModel.length > 0
            Flow {
                id: laneFlow
                visible: !panel.tight
                width: parent.width
                spacing: Ui.gapS
                Repeater { model: panel.tight ? [] : panel.laneModel; LaneChip { width: Math.min(implicitWidth, laneFlow.width) } }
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
                model: panel.tight ? panel.laneModel : []
                delegate: LaneChip {}
            }
        }
    ]

    // ------------------------------------------------ the one thing to do now (pinned: never scrolls away)
    Rectangle {
        id: nextCard
        Layout.fillWidth: true
        visible: !!panel.d.next
        readonly property string tone: panel.hueOf(panel.d.next ? panel.d.next.kind : "")
        implicitHeight: nextRow.implicitHeight + 2 * (panel.tight ? Ui.gapS : Ui.gapM)
        radius: Ui.radiusM
        color: Qt.alpha(Ui.tone(tone), 0.12)
        border.width: Ui.line
        border.color: Ui.tone(tone)
        RowLayout {
            id: nextRow
            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: panel.tight ? Ui.gapS : Ui.gapM }
            spacing: Ui.gapM
            ColumnLayout {
                Layout.fillWidth: true
                spacing: Ui.gapXs / 2
                UiText { Layout.fillWidth: true; role: "bodyLarge"; font.bold: true; color: Ui.c.bright_foreground
                         font.letterSpacing: Ui.scale; text: "NEXT UP · " + (panel.d.next ? panel.d.next.title : "") }
                UiText { Layout.fillWidth: true; role: "caption"; color: Ui.c.foreground; wrapMode: Text.WordWrap
                         maximumLineCount: panel.tight ? 1 : 2; text: panel.d.next ? panel.d.next.why : "" }
            }
            UiButton {
                objectName: "nextUp"
                Layout.maximumWidth: nextRow.width * 0.45
                text: panel.d.next ? panel.d.next.label : ""
                primary: true
                size: panel.tight ? "m" : "l"
                tone: nextCard.tone
                onClicked: panel.go(panel.d.next)
            }
        }
    }

    ColumnLayout {  // nothing imported yet
        visible: panel.songs.length === 0
        Layout.fillWidth: true
        spacing: Ui.gapM
        UiText { Layout.fillWidth: true; wrapMode: Text.WordWrap
                 text: "No songs yet. Every song you add in STUDIO shows up here as a card, and moves from imported to a public Short: its Backing, its Sections, practice until each Section is clean three times at 100 %, filming, the Short, its check, the upload." }
        UiButton { text: "ADD A SONG IN STUDIO"; primary: true; tone: "yellow"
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
            readonly property bool slim: (width - (columns - 1) * columnSpacing) / columns < Ui.dp(460)
            Repeater {
                model: panel.shown
                Rectangle {
                    id: songCard
                    required property var modelData
                    readonly property var g: modelData.gate || ({ sections: [] })
                    readonly property var nx: modelData.next || ({})
                    readonly property bool preFilm: modelData.lane < 5
                    readonly property bool slim: cards.slim  // the stage under the title, a smaller cover
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    implicitHeight: cardCol.implicitHeight + 2 * Ui.gapM
                    radius: Ui.radiusM
                    color: Ui.c.lighter_background
                    border.width: Ui.line
                    border.color: modelData.done ? Ui.c.green : Ui.c.selection

                    ColumnLayout {
                        id: cardCol
                        anchors { fill: parent; margins: Ui.gapM }
                        spacing: Ui.gapS

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: Ui.gapM

                            Rectangle {  // the cover, or the title's first letters
                                Layout.alignment: Qt.AlignTop
                                implicitWidth: songCard.slim ? Ui.dp(52) : Ui.dp(76); implicitHeight: implicitWidth
                                radius: Ui.radiusS
                                color: Ui.c.background
                                clip: true
                                Image { anchors.fill: parent; source: songCard.modelData.cover || ""; fillMode: Image.PreserveAspectCrop
                                        asynchronous: true; sourceSize.width: 160; visible: status === Image.Ready }
                                UiText { anchors.centerIn: parent; visible: !songCard.modelData.cover
                                         role: songCard.slim ? "title" : "headline"; color: Ui.c.muted
                                         text: songCard.modelData.title.split(" ").filter(w => w.length).slice(0, 2).map(w => w[0].toUpperCase()).join("") }
                            }

                            ColumnLayout {
                                Layout.fillWidth: true
                                Layout.alignment: Qt.AlignTop
                                spacing: Ui.gapXs
                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: Ui.gapS
                                    UiText { Layout.fillWidth: true; role: "bodyLarge"; font.bold: true; color: Ui.c.bright_foreground
                                             text: songCard.modelData.title + (songCard.modelData.artist ? "  ·  " + songCard.modelData.artist.replace(/\s*[-–]\s*Topic$/, "") : "") }
                                    UiText { visible: !songCard.slim; role: "label"; font.pixelSize: Ui.caption
                                             color: songCard.modelData.done ? Ui.c.green : Ui.c.cyan; text: songCard.modelData.stage_title }
                                }
                                UiText { visible: songCard.slim; Layout.fillWidth: true; role: "label"; font.pixelSize: Ui.caption
                                         color: songCard.modelData.done ? Ui.c.green : Ui.c.cyan; text: songCard.modelData.stage_title }
                                Row {  // the ten stages: reached, the card's lane, not yet
                                    id: stageBar
                                    Layout.fillWidth: true
                                    spacing: Math.max(2, Ui.dp(3))
                                    readonly property int n: Math.max(1, (songCard.modelData.stages || []).length)
                                    Repeater {
                                        model: songCard.modelData.stages
                                        Rectangle {
                                            required property var modelData
                                            required property int index
                                            width: Math.min(Ui.dp(26), (stageBar.width - (stageBar.n - 1) * stageBar.spacing) / stageBar.n)
                                            height: Math.max(5, Ui.dp(7)); radius: height / 2
                                            color: index === songCard.modelData.lane ? Ui.c.cyan : modelData.done ? Ui.c.green : Ui.c.selection
                                        }
                                    }
                                }
                                UiText {  // where it is, in words
                                    Layout.fillWidth: true; wrapMode: Text.WordWrap
                                    text: songCard.nx.why || ""
                                }
                                Repeater {  // before filming: each Section toward the gate
                                    model: songCard.preFilm ? songCard.g.sections : []
                                    RowLayout {
                                        id: secRow
                                        required property var modelData
                                        Layout.fillWidth: true
                                        spacing: Ui.gapS
                                        Row {
                                            spacing: 2
                                            Repeater {
                                                model: 3
                                                Rectangle {
                                                    required property int index
                                                    width: Math.max(8, Ui.dp(10)); height: width; radius: width / 2
                                                    color: index < secRow.modelData.clean_full ? Ui.c.green : "transparent"
                                                    border.width: Ui.line; border.color: index < secRow.modelData.clean_full ? Ui.c.green : Ui.c.muted
                                                }
                                            }
                                        }
                                        UiText { Layout.fillWidth: true; role: "caption"; text: secRow.modelData.words
                                                 color: secRow.modelData.met ? Ui.c.green : Ui.c.dark_foreground }
                                    }
                                }
                                UiText {
                                    visible: !songCard.preFilm && !!songCard.modelData.take
                                    Layout.fillWidth: true; role: "caption"
                                    text: songCard.modelData.take ? "Short from " + songCard.modelData.take.section_name + " · Take " + songCard.modelData.take.name : ""
                                }
                            }
                        }

                        Item { Layout.fillHeight: true }  // the button at the card's foot, level across a row

                        UiButton {
                            // the card's own next step: it scrolls with its card (NEXT UP, pinned above, is the panel's)
                            audit: ["action-hidden"]
                            Layout.alignment: Qt.AlignRight
                            Layout.maximumWidth: cardCol.width
                            text: songCard.nx.label || ""
                            primary: true
                            enabled: !!songCard.nx.enabled
                            tone: panel.hueOf(songCard.nx.kind)
                            onClicked: panel.go(songCard.nx)
                        }
                    }
                }
            }
        }
    }
}
