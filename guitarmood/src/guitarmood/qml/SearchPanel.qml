import QtQuick
import QtQuick.Layouts

// Find any song or preset across the banks: type a song, artist, album, year or bank; Enter loads that
// bank and presses that switch, exactly as the pedal would. / or Ctrl+K opens it, Esc closes.
// Songs come from rigs/songs.csv (D100): "The Trooper" finds Maiden Heavy, with how to play it.
//
// On the responsive primitives (D93, qml/README-UI.md): a UiModal near the top of the window that
// hugs its results (fitContent, alignTop: it grows down as you type, it doesn't jump), the query in
// its tools row, the hits in a UiList. On a narrow window a hit's place on the board moves from
// its own right-hand column into its second line.
UiModal {
    id: panel
    objectName: "searchPanel"
    property var index: []
    readonly property bool typing: field.activeFocus
    property int pick: 0

    title: "SEARCH"
    subtitle: Ui.short ? "" : "Any song or preset: Enter loads its bank and presses its switch, as the pedal would"
    maxWidth: 900
    fitContent: true
    scrollBody: false
    alignTop: true
    dismissOnScrim: true
    footerText: "↑↓ choose · Enter load · Esc close"

    function open() {
        index = rig.searchIndex()
        field.text = ""
        pick = 0
        field.forceActiveFocus()
    }
    // every word must appear somewhere (song, artist, album, year, bank, preset, reference)
    readonly property var hits: {
        const words = field.text.toLowerCase().split(/\s+/).filter(w => w.length > 0)
        const all = index || []
        if (!words.length) return all
        return all.filter(e => words.every(w => e.text.indexOf(w) >= 0))
                  .sort((a, b) => (b.label.toLowerCase().indexOf(words[0]) === 0) - (a.label.toLowerCase().indexOf(words[0]) === 0))
    }
    function go(i) {
        const e = hits[i]
        if (!e) return
        rig.pressAt(e.bank, e.sw)
        panel.close()
    }
    onPickChanged: list.view.positionViewAtIndex(pick, ListView.Contain)

    tools: [
        Rectangle {  // the query
            width: parent ? parent.width : 0
            implicitHeight: Math.max(Ui.touchLarge, field.implicitHeight + Ui.gapM)
            radius: Ui.radiusM
            color: Ui.c.lighter_background
            border.width: Ui.line
            border.color: field.activeFocus ? Ui.c.accent : Ui.c.selection
            MouseArea { anchors.fill: parent; cursorShape: Qt.IBeamCursor; onClicked: field.forceActiveFocus() }
            Text {
                id: glass
                anchors { left: parent.left; verticalCenter: parent.verticalCenter; leftMargin: Ui.gapM }
                text: "⌕"
                color: Ui.c.accent
                font { family: Ui.font; pixelSize: Ui.px(24); bold: true }
            }
            TextInput {
                id: field
                objectName: "searchField"
                anchors { left: glass.right; right: count.left; top: parent.top; bottom: parent.bottom; leftMargin: Ui.gapM; rightMargin: Ui.gapM }
                verticalAlignment: TextInput.AlignVCenter
                color: Ui.c.bright_foreground
                selectionColor: Ui.c.selection
                font { family: Ui.font; pixelSize: Ui.px(22) }
                clip: true
                onTextChanged: panel.pick = 0
                Keys.onDownPressed: panel.pick = Math.min(panel.pick + 1, panel.hits.length - 1)
                Keys.onUpPressed: panel.pick = Math.max(panel.pick - 1, 0)
                Keys.onReturnPressed: panel.go(panel.pick)
                Keys.onEnterPressed: panel.go(panel.pick)
                Keys.onEscapePressed: panel.close()
                Text {
                    visible: !field.text
                    anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter }
                    text: Ui.narrow ? "song, artist, year…" : "song, artist, album, year or bank…"
                    elide: Text.ElideRight
                    color: Ui.c.dark_foreground
                    font: field.font
                }
            }
            UiText {
                id: count
                anchors { right: parent.right; verticalCenter: parent.verticalCenter; rightMargin: Ui.gapM }
                width: implicitWidth
                role: "caption"
                text: panel.hits.length + " / " + (panel.index ? panel.index.length : 0)
            }
        }
    ]

    UiText {
        visible: panel.hits.length === 0
        Layout.fillWidth: true
        Layout.topMargin: Ui.gapM
        Layout.bottomMargin: Ui.gapM
        horizontalAlignment: Text.AlignHCenter
        role: "bodyLarge"
        color: Ui.c.dark_foreground
        text: "No song or preset matches “" + field.text + "”"
    }
    UiList {
        id: list
        visible: panel.hits.length > 0
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.preferredHeight: list.view.contentHeight
        spacing: Ui.gapXs
        model: panel.hits
        delegate: Rectangle {
            id: hit
            required property var modelData
            required property int index
            readonly property bool on: index === panel.pick
            readonly property string where: "bank " + modelData.bank + " · SW" + modelData.sw
            width: ListView.view.width
            height: Math.max(Ui.dp(60), rowBody.implicitHeight + 2 * Ui.gapXs)
            radius: Ui.radiusM
            color: on ? Ui.c.selection : rowHit.containsMouse ? Ui.c.lighter_background : "transparent"
            border.width: on ? 2 * Ui.line : 0
            border.color: Ui.c.accent
            MouseArea {
                id: rowHit
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onEntered: panel.pick = hit.index
                onClicked: panel.go(hit.index)
            }
            RowLayout {
                id: rowBody
                anchors { fill: parent; margins: Ui.gapXs; leftMargin: Ui.gapS; rightMargin: Ui.gapM }
                spacing: Ui.gapM
                Rectangle {  // the cover
                    Layout.preferredWidth: Ui.dp(48); Layout.preferredHeight: Ui.dp(48)
                    color: Ui.c.dark_background; radius: Ui.radiusS
                    Image {
                        anchors.fill: parent
                        source: hit.modelData.cover || ""
                        fillMode: Image.PreserveAspectCrop
                        asynchronous: true; smooth: true; mipmap: true
                        sourceSize.width: 128
                    }
                    Text {
                        anchors.centerIn: parent
                        visible: !hit.modelData.cover
                        text: "♪"
                        color: Ui.c.muted
                        font { family: Ui.font; pixelSize: Ui.title }
                    }
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 0
                    UiText {
                        Layout.fillWidth: true
                        role: "bodyLarge"
                        font.bold: true
                        color: Ui.c.bright_foreground
                        text: hit.modelData.label + (hit.modelData.kind === "scene" ? "  · scene" : hit.modelData.kind === "recipe" ? "  · on " + hit.modelData.preset : "")
                    }
                    UiText {
                        Layout.fillWidth: true
                        role: "body"
                        text: (Ui.narrow ? hit.where + " · " : "")
                              + (hit.modelData.kind === "recipe" ? hit.modelData.artist
                                 : hit.modelData.artist ? hit.modelData.artist + " · " + hit.modelData.album + (hit.modelData.year ? " (" + hit.modelData.year + ")" : "")
                                 : hit.modelData.detail)
                    }
                    UiText {  // a song's one-line how to play it (rigs/songs.csv)
                        objectName: "searchTip"
                        visible: !!hit.modelData.tip
                        Layout.fillWidth: true
                        role: "caption"
                        tone: "accent"
                        elide: Text.ElideRight
                        text: "How to play it: " + (hit.modelData.tip || "")
                    }
                }
                ColumnLayout {  // where it lives on the board (a narrow window says it in the line above)
                    visible: !Ui.narrow
                    Layout.alignment: Qt.AlignRight | Qt.AlignVCenter
                    Layout.maximumWidth: rowBody.width * 0.3
                    spacing: 0
                    UiText {
                        Layout.fillWidth: true
                        Layout.preferredWidth: implicitWidth
                        horizontalAlignment: Text.AlignRight
                        role: "body"; font.bold: true; tone: "accent"
                        text: hit.modelData.bankName
                    }
                    UiText {
                        Layout.fillWidth: true
                        Layout.preferredWidth: implicitWidth
                        horizontalAlignment: Text.AlignRight
                        role: "caption"
                        text: hit.where
                    }
                }
            }
        }
    }
}
