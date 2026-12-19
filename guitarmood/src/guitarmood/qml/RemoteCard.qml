import QtQuick
import QtQuick.Layouts

// SHORTS → PHONE: the phone remote (remote.py, experiments D67). ON serves Practice to the phone
// at this URL, whose token is new each time; the QR code carries it. OFF (or closing GuitarMood)
// ends every phone's link.
//
// On the responsive primitives (D93, qml/README-UI.md): a UiModal that hugs its content, ON/OFF as
// its action (always on screen), the QR code sized to the room the window leaves it.
UiModal {
    id: remoteCard
    // ShortsPanel.qml still passes these (another migration owns that file): accepted, unused.
    property var c
    property real u
    property string fontFamily
    readonly property var st: remote ? remote.state : ({})
    readonly property bool on: !!st.on

    title: "PHONE REMOTE"
    subtitle: on ? (st.clients > 0 ? (st.clients === 1 ? "1 phone connected" : st.clients + " phones connected")
                                    : "Scan the code with the phone's camera, on the same Wi-Fi")
                 : "Practice from your phone, at the pedalboard"
    accent: on ? Ui.c.green : Ui.c.selection
    maxWidth: 620
    fitContent: true
    dismissOnScrim: true
    footerText: st.error || ""
    footerTone: "bad"
    actions: [
        UiButton { text: remoteCard.on ? "ON · turn off" : "OFF · turn on"; checked: remoteCard.on; tone: remoteCard.on ? "good" : "neutral"
                   action: true; onClicked: remote.setOn(!remoteCard.on) }
    ]

    Item {  // the whole window (a small or short tile): the content sits in the middle, not stuck to the top
        Layout.preferredHeight: !remoteCard.full ? 0
            : Math.max(0, (remoteCard.scroller.height - (offText.visible ? offText.height : 0) - (grid.visible ? grid.height : 0)) / 2 - 2 * Ui.gapM)
    }
    UiText {
        id: offText
        Layout.fillWidth: true
        Layout.maximumWidth: Ui.dp(760)
        Layout.alignment: Qt.AlignHCenter
        visible: !remoteCard.on
        role: "body"
        wrapMode: Text.Wrap
        elide: Text.ElideNone
        text: "Drive Practice from your phone at the pedalboard: start and stop it, the speed, the Section, the click and trainer, the last pass's score, and your Takes (hear them on the phone, keep or delete them).\n\nON shows a code to scan. It works on this Wi-Fi only, and only with the code."
    }

    GridLayout {  // the code, and under it (beside it on a short, wide window) its URL and the warning
        id: grid
        Layout.fillWidth: true
        Layout.maximumWidth: Ui.dp(760)
        Layout.alignment: Qt.AlignHCenter
        visible: remoteCard.on
        columns: Ui.short && !Ui.narrow ? 2 : 1
        columnSpacing: Ui.gapXl
        rowSpacing: Ui.gapM
        Rectangle {  // the QR code, dark on white with its quiet zone, as a camera wants it
            id: code
            Layout.alignment: Qt.AlignHCenter | Qt.AlignVCenter
            visible: n > 0
            readonly property var rows: remoteCard.st.qr || []
            readonly property int n: rows.length
            // as big as a phone reads well (300 at scale 1), smaller on a short tile: the text stays in view
            readonly property real room: Math.min(Ui.dp(300), remoteCard.height * (Ui.short ? 0.5 : 0.45), remoteCard.card.width - 2 * Ui.gapXl)
            readonly property real cell: Math.max(2, Math.floor(room / Math.max(1, n + 8)))
            implicitWidth: cell * (n + 8); implicitHeight: implicitWidth
            color: "white"
            radius: Ui.radiusS
            Canvas {
                anchors.fill: parent
                property var rows: code.rows
                onRowsChanged: requestPaint()
                onWidthChanged: requestPaint()
                onHeightChanged: requestPaint()
                onPaint: {  // the module size from the canvas's own width: it may paint before the card settles
                    var g = getContext("2d"), r = rows || [], s = width / Math.max(1, r.length + 8)
                    g.reset()
                    g.fillStyle = "black"
                    for (var y = 0; y < r.length; y++)
                        for (var x = 0; x < r[y].length; x++)
                            if (r[y][x] === "1") g.fillRect((x + 4) * s, (y + 4) * s, s, s)
                }
            }
        }
        ColumnLayout {
            Layout.fillWidth: true
            Layout.alignment: Qt.AlignVCenter
            spacing: Ui.gapS
            UiText {
                Layout.fillWidth: true
                role: "caption"
                horizontalAlignment: parent.parent.columns > 1 ? Text.AlignLeft : Text.AlignHCenter
                wrapMode: Text.WrapAnywhere
                elide: Text.ElideNone
                text: remoteCard.st.url || ""
            }
            UiText {
                Layout.fillWidth: true
                role: "body"
                tone: remoteCard.st.clients > 0 ? "good" : ""
                horizontalAlignment: parent.parent.columns > 1 ? Text.AlignLeft : Text.AlignHCenter
                wrapMode: Text.Wrap
                elide: Text.ElideNone
                text: "Anyone with this code can run Practice: OFF ends it, and the next ON makes a new one."
            }
        }
    }
}
