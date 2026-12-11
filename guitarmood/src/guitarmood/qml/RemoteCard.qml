import QtQuick
import QtQuick.Layouts

// SHORTS → PHONE: the phone remote (remote.py, experiments D67). ON serves Practice to the phone
// at this URL, whose token is new each time; the QR code carries it. OFF (or closing GuitarMood)
// ends every phone's link.
Rectangle {
    id: card
    required property var c
    required property real u
    required property string fontFamily
    readonly property var st: remote ? remote.state : ({})
    readonly property bool on: !!st.on
    signal close()

    color: Qt.alpha(c.darker_background, 0.94)
    MouseArea { anchors.fill: parent; onClicked: card.close() }

    component Btn: Rectangle {
        id: btn
        property string text
        property color hue: card.c.accent
        property bool primary: false
        signal hit()
        implicitWidth: label.implicitWidth + 34 * card.u
        implicitHeight: label.implicitHeight + 18 * card.u
        radius: 8 * card.u
        color: primary ? Qt.rgba(hue.r, hue.g, hue.b, area.containsMouse ? 0.38 : 0.24) : area.containsMouse ? card.c.lighter_background : "transparent"
        border.width: Math.max(1, card.u)
        border.color: hue
        Text { id: label; anchors.centerIn: parent; text: btn.text; color: btn.primary ? card.c.bright_foreground : card.c.foreground
               font { family: card.fontFamily; pixelSize: 16 * card.u; bold: true; letterSpacing: 1 * card.u } }
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: btn.hit() }
    }

    Rectangle {
        anchors.centerIn: parent
        width: Math.min(parent.width - 40 * card.u, 620 * card.u)
        height: Math.min(parent.height - 40 * card.u, col.implicitHeight + 48 * card.u)
        radius: 16 * card.u
        color: card.c.background
        border.width: Math.max(1, 2 * card.u)
        border.color: card.on ? card.c.green : card.c.selection
        MouseArea { anchors.fill: parent }

        ColumnLayout {
            id: col
            anchors { left: parent.left; right: parent.right; top: parent.top; margins: 24 * card.u }
            spacing: 14 * card.u

            RowLayout {
                Layout.fillWidth: true
                spacing: 12 * card.u
                Text { Layout.fillWidth: true; text: "PHONE REMOTE"; color: card.c.green
                       font { family: card.fontFamily; pixelSize: 22 * card.u; bold: true; letterSpacing: 3 * card.u } }
                Btn { text: card.on ? "ON" : "OFF"; primary: card.on; hue: card.on ? card.c.green : card.c.selection
                      onHit: remote.setOn(!card.on) }
                Btn { text: "✕"; hue: card.c.selection; onHit: card.close() }
            }

            Text {
                Layout.fillWidth: true
                visible: !card.on
                wrapMode: Text.Wrap
                text: "Drive Practice from your phone at the pedalboard: start and stop it, the speed, the Section, the click and trainer, the last pass's score, and your Takes (hear them on the phone, keep or delete them).\n\nON shows a code to scan. It works on this Wi-Fi only, and only with the code."
                color: card.c.foreground
                font { family: card.fontFamily; pixelSize: 15 * card.u }
            }

            Rectangle {  // the QR code, dark on white with its quiet zone, as a camera wants it
                id: code
                Layout.alignment: Qt.AlignHCenter
                visible: card.on && n > 0
                readonly property var rows: card.st.qr || []
                readonly property int n: rows.length
                readonly property real cell: Math.max(2, Math.floor(Math.min(300 * card.u, card.height * 0.45) / Math.max(1, n + 8)))
                width: cell * (n + 8); height: width
                color: "white"
                radius: 6 * card.u
                Canvas {
                    id: qrCanvas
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

            Text {
                Layout.fillWidth: true
                visible: card.on
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.WrapAnywhere
                text: card.st.url || ""
                color: card.c.dark_foreground
                font { family: card.fontFamily; pixelSize: 12 * card.u }
            }

            Text {
                Layout.fillWidth: true
                visible: card.on
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                text: (card.st.clients > 0 ? (card.st.clients === 1 ? "1 phone connected" : card.st.clients + " phones connected")
                                             : "Scan it with the phone's camera (same Wi-Fi).")
                      + "\nAnyone with this code can run Practice: OFF ends it, and the next ON makes a new one."
                color: card.st.clients > 0 ? card.c.green : card.c.foreground
                font { family: card.fontFamily; pixelSize: 14 * card.u }
            }

            Text {
                Layout.fillWidth: true
                visible: !!card.st.error
                wrapMode: Text.Wrap
                text: card.st.error || ""
                color: card.c.red
                font { family: card.fontFamily; pixelSize: 14 * card.u }
            }
        }
    }
}
