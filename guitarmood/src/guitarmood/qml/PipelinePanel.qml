import QtQuick
import QtQuick.Layouts

// PIPELINE (pipeline.py, D75): every song, from imported to a public Short. A lane strip counts the
// songs at each stage (click one to show only those), NEXT UP is the one thing to do now, and each
// song's card says where it is, what its Sections still need for the gate, and its one next action.
Rectangle {
    id: panel
    required property var c
    required property real u
    required property string fontFamily
    readonly property var d: pipeline ? pipeline.data : ({})
    readonly property var songs: d.songs || []
    readonly property var lanes: d.lanes || []
    property string lane: ""  // a lane picked in the strip: only its songs
    readonly property var shown: lane ? songs.filter(s => s.stage === lane) : songs
    signal close()
    signal go(var action)

    color: Qt.alpha(c.darker_background, 0.94)
    MouseArea { anchors.fill: parent; onClicked: panel.close() }
    onVisibleChanged: if (pipeline) pipeline.setOpen(visible)

    function hueOf(kind) {
        return ({ film: c.red, plan: c.cyan, practise: c.cyan, studio: c.yellow, backing: c.yellow, render: c.magenta,
                  preview: c.magenta, url: c.green, wait: c.selection })[kind] || c.accent
    }

    component Btn: Rectangle {
        id: btn
        property string text
        property color hue: panel.c.selection
        property bool primary: false
        property bool active: true
        property real size: 13
        signal hit()
        implicitWidth: label.implicitWidth + 26 * panel.u
        implicitHeight: label.implicitHeight + 14 * panel.u
        radius: 8 * panel.u
        opacity: active ? 1 : 0.55
        color: primary && active ? Qt.alpha(hue, area.containsMouse ? 0.38 : 0.24) : area.containsMouse && active ? panel.c.lighter_background : "transparent"
        border.width: Math.max(1, panel.u)
        border.color: hue
        Text { id: label; anchors.centerIn: parent; width: Math.min(implicitWidth, btn.width - 16 * panel.u); elide: Text.ElideRight
               text: btn.text; color: btn.primary ? panel.c.bright_foreground : panel.c.foreground
               font { family: panel.fontFamily; pixelSize: btn.size * panel.u; bold: true; letterSpacing: 0.8 * panel.u } }
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: btn.active ? Qt.PointingHandCursor : Qt.ArrowCursor
                    onClicked: if (btn.active) btn.hit() }
    }

    Rectangle {
        id: card
        objectName: "pipelineCard"
        anchors.centerIn: parent
        width: Math.min(parent.width - 40 * panel.u, 1180 * panel.u)
        height: parent.height - 40 * panel.u
        radius: 14 * panel.u
        color: panel.c.background
        border.width: Math.max(1, panel.u)
        border.color: panel.c.selection
        MouseArea { anchors.fill: parent }

        ColumnLayout {
            anchors { fill: parent; margins: 22 * panel.u }
            spacing: 12 * panel.u

            RowLayout {
                Layout.fillWidth: true
                spacing: 10 * panel.u
                Text {
                    text: "PIPELINE"
                    color: panel.c.bright_foreground
                    font { family: panel.fontFamily; pixelSize: 22 * panel.u; bold: true; letterSpacing: 2 * panel.u }
                }
                Text {
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                    text: panel.songs.length ? "from a song to a public Short · " + panel.songs.length + (panel.songs.length === 1 ? " song" : " songs")
                                               + ((panel.d.counts || {}).public ? " · " + panel.d.counts.public + " public" : "") : ""
                    color: panel.c.dark_foreground
                    font { family: panel.fontFamily; pixelSize: 13 * panel.u }
                }
                Btn { text: "Close  (Esc)"; onHit: panel.close() }
            }

            // ------------------------------------------------ the lanes, counted
            Flow {
                Layout.fillWidth: true
                spacing: 6 * panel.u
                visible: panel.songs.length > 0
                Repeater {
                    model: panel.lanes
                    Rectangle {
                        required property var modelData
                        required property int index
                        readonly property bool picked: panel.lane === modelData.key
                        implicitWidth: laneText.implicitWidth + 18 * panel.u
                        implicitHeight: laneText.implicitHeight + 10 * panel.u
                        radius: 6 * panel.u
                        color: picked ? Qt.alpha(panel.c.cyan, 0.25) : modelData.count ? panel.c.lighter_background : "transparent"
                        border.width: Math.max(1, panel.u)
                        border.color: picked ? panel.c.cyan : modelData.count ? panel.c.selection : Qt.alpha(panel.c.selection, 0.5)
                        Text {
                            id: laneText
                            anchors.centerIn: parent
                            text: (index + 1) + " " + modelData.title + (modelData.count ? "  " + modelData.count : "")
                            color: modelData.count ? panel.c.bright_foreground : panel.c.muted
                            font { family: panel.fontFamily; pixelSize: 11 * panel.u; bold: modelData.count > 0; letterSpacing: 0.6 * panel.u }
                        }
                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                                    onClicked: panel.lane = parent.picked ? "" : parent.modelData.key }
                    }
                }
            }

            // ------------------------------------------------ the one thing to do now
            Rectangle {
                Layout.fillWidth: true
                visible: !!panel.d.next
                implicitHeight: nextRow.implicitHeight + 20 * panel.u
                radius: 10 * panel.u
                color: Qt.alpha(panel.hueOf(panel.d.next ? panel.d.next.kind : ""), 0.12)
                border.width: Math.max(1, panel.u)
                border.color: panel.hueOf(panel.d.next ? panel.d.next.kind : "")
                RowLayout {
                    id: nextRow
                    anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: 14 * panel.u }
                    spacing: 14 * panel.u
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2 * panel.u
                        Text { text: "NEXT UP · " + (panel.d.next ? panel.d.next.title : ""); Layout.fillWidth: true; elide: Text.ElideRight
                               color: panel.c.bright_foreground; font { family: panel.fontFamily; pixelSize: 15 * panel.u; bold: true; letterSpacing: 1 * panel.u } }
                        Text { text: panel.d.next ? panel.d.next.why : ""; Layout.fillWidth: true; wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight
                               color: panel.c.foreground; font { family: panel.fontFamily; pixelSize: 12 * panel.u } }
                    }
                    Btn {
                        objectName: "nextUp"
                        Layout.maximumWidth: card.width * 0.45
                        text: panel.d.next ? panel.d.next.label : ""
                        primary: true; size: 15
                        hue: panel.hueOf(panel.d.next ? panel.d.next.kind : "")
                        onHit: panel.go(panel.d.next)
                    }
                }
            }

            Scroller {
                Layout.fillWidth: true
                Layout.fillHeight: true
                u: panel.u; barColor: panel.c.foreground
                contentHeight: col.implicitHeight
                ColumnLayout {
                    id: col
                    width: parent.width
                    spacing: 10 * panel.u

                    ColumnLayout {  // nothing imported yet
                        visible: panel.songs.length === 0
                        Layout.fillWidth: true
                        spacing: 12 * panel.u
                        Text { Layout.fillWidth: true; wrapMode: Text.WordWrap
                               text: "No songs yet. Every song you add in STUDIO shows up here as a card, and moves from imported to a public Short: its Backing, its Sections, practice until each Section is clean three times at 100 %, filming, the Short, its check, the upload."
                               color: panel.c.foreground; font { family: panel.fontFamily; pixelSize: 14 * panel.u } }
                        Btn { text: "ADD A SONG IN STUDIO"; primary: true; hue: panel.c.yellow
                              onHit: panel.go({ kind: "studio", song: "", enabled: true }) }
                    }

                    Repeater {
                        model: panel.shown
                        Rectangle {
                            id: songCard
                            required property var modelData
                            readonly property var g: modelData.gate || ({ sections: [] })
                            readonly property var nx: modelData.next || ({})
                            readonly property bool preFilm: modelData.lane < 5
                            Layout.fillWidth: true
                            implicitHeight: cardRow.implicitHeight + 24 * panel.u
                            radius: 10 * panel.u
                            color: panel.c.lighter_background
                            border.width: Math.max(1, panel.u)
                            border.color: modelData.done ? panel.c.green : panel.c.selection

                            RowLayout {
                                id: cardRow
                                anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12 * panel.u }
                                spacing: 14 * panel.u

                                Rectangle {  // the cover, or the title's first letters
                                    Layout.alignment: Qt.AlignTop
                                    implicitWidth: 76 * panel.u; implicitHeight: 76 * panel.u
                                    radius: 6 * panel.u
                                    color: panel.c.background
                                    clip: true
                                    Image { anchors.fill: parent; source: songCard.modelData.cover || ""; fillMode: Image.PreserveAspectCrop
                                            asynchronous: true; sourceSize.width: 160; visible: status === Image.Ready }
                                    Text { anchors.centerIn: parent; visible: !songCard.modelData.cover
                                           text: songCard.modelData.title.split(" ").filter(w => w.length).slice(0, 2).map(w => w[0].toUpperCase()).join("")
                                           color: panel.c.muted; font { family: panel.fontFamily; pixelSize: 26 * panel.u; bold: true } }
                                }

                                ColumnLayout {
                                    Layout.fillWidth: true
                                    Layout.alignment: Qt.AlignTop
                                    spacing: 5 * panel.u
                                    RowLayout {
                                        Layout.fillWidth: true
                                        spacing: 8 * panel.u
                                        Text { Layout.fillWidth: true; elide: Text.ElideRight
                                               text: songCard.modelData.title + (songCard.modelData.artist ? "  ·  " + songCard.modelData.artist.replace(/\s*[-–]\s*Topic$/, "") : "")
                                               color: panel.c.bright_foreground; font { family: panel.fontFamily; pixelSize: 17 * panel.u; bold: true } }
                                        Text { text: songCard.modelData.stage_title
                                               color: songCard.modelData.done ? panel.c.green : panel.c.cyan
                                               font { family: panel.fontFamily; pixelSize: 12 * panel.u; bold: true; letterSpacing: 1 * panel.u } }
                                    }
                                    Row {  // the ten stages: reached, the card's lane, not yet
                                        spacing: 3 * panel.u
                                        Repeater {
                                            model: songCard.modelData.stages
                                            Rectangle {
                                                required property var modelData
                                                required property int index
                                                width: 26 * panel.u; height: 7 * panel.u; radius: 3 * panel.u
                                                color: index === songCard.modelData.lane ? panel.c.cyan : modelData.done ? panel.c.green : panel.c.selection
                                            }
                                        }
                                    }
                                    Text {  // where it is, in words
                                        Layout.fillWidth: true; wrapMode: Text.WordWrap
                                        text: songCard.nx.why || ""
                                        color: panel.c.foreground; font { family: panel.fontFamily; pixelSize: 13 * panel.u }
                                    }
                                    Repeater {  // before filming: each Section toward the gate
                                        model: songCard.preFilm ? songCard.g.sections : []
                                        RowLayout {
                                            id: secRow
                                            required property var modelData
                                            Layout.fillWidth: true
                                            spacing: 8 * panel.u
                                            Row {
                                                spacing: 2 * panel.u
                                                Repeater {
                                                    model: 3
                                                    Rectangle {
                                                        required property int index
                                                        width: 10 * panel.u; height: 10 * panel.u; radius: 5 * panel.u
                                                        color: index < secRow.modelData.clean_full ? panel.c.green : "transparent"
                                                        border.width: Math.max(1, panel.u); border.color: index < secRow.modelData.clean_full ? panel.c.green : panel.c.muted
                                                    }
                                                }
                                            }
                                            Text { Layout.fillWidth: true; elide: Text.ElideRight; text: modelData.words
                                                   color: modelData.met ? panel.c.green : panel.c.dark_foreground
                                                   font { family: panel.fontFamily; pixelSize: 12 * panel.u } }
                                        }
                                    }
                                    Text {
                                        visible: !songCard.preFilm && !!songCard.modelData.take
                                        Layout.fillWidth: true; elide: Text.ElideRight
                                        text: songCard.modelData.take ? "Short from " + songCard.modelData.take.section_name + " · Take " + songCard.modelData.take.name : ""
                                        color: panel.c.dark_foreground; font { family: panel.fontFamily; pixelSize: 12 * panel.u }
                                    }
                                }

                                Btn {
                                    Layout.alignment: Qt.AlignTop
                                    Layout.preferredWidth: Math.min(implicitWidth, card.width * 0.32)
                                    text: songCard.nx.label || ""
                                    primary: true
                                    active: !!songCard.nx.enabled
                                    hue: panel.hueOf(songCard.nx.kind)
                                    onHit: panel.go(songCard.nx)
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
