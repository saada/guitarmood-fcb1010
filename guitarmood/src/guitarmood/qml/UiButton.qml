import QtQuick
import QtQuick.Layouts

// A button (D93): one height per size (never under Ui.minTouch), a label that elides rather than
// escapes when the button is squeezed, an optional glyph before and key hint after.
//
//   UiButton { text: "Undo"; hint: "Ctrl+Z"; onClicked: undoHistory.undoLast() }
//   UiButton { text: "Install & play it"; tone: "good"; primary: true; action: true }
//   UiButton { icon: "⌕"; text: ""; hint: "/"; size: "s" }          // an icon button
//   UiButton { text: "Wah"; checked: on; tone: "magic" }              // a toggle that's on
//
// size: s (Ui.minTouch) | m (Ui.touch, the default) | l (Ui.touchLarge)
// tone: neutral | accent | good | warn | bad | info | magic | any palette key
// action: true marks a modal's action (Close, Save, Upload…): the layout audit checks it's on screen.
// In a Layout, give it Layout.fillWidth or a maximumWidth to let it shrink; it elides from there.
Item {
    id: btn
    property string text: ""
    property string hint: ""
    property string icon: ""
    property real iconRotation: 0      // turn the glyph (a busy ✦ steps round)
    property string tone: "neutral"
    property bool primary: false
    property bool checked: false
    property string size: "m"
    property bool action: false
    property var audit: action ? "action" : null
    readonly property alias hovered: hit.containsMouse
    readonly property alias pressed: hit.pressed
    readonly property color hue: tone === "neutral" ? Ui.c.foreground : Ui.tone(tone)
    readonly property int h: size === "s" ? Ui.minTouch : size === "l" ? Ui.touchLarge : Ui.touch
    readonly property real pad: size === "s" ? Ui.gapS : Ui.gapM
    signal clicked()

    implicitHeight: Math.max(h, row.implicitHeight + Ui.gapS)
    implicitWidth: Math.max(implicitHeight, row.implicitWidth + 2 * pad)
    opacity: enabled ? 1 : 0.4
    Accessible.role: Accessible.Button
    Accessible.name: text || hint

    Rectangle {
        anchors.fill: parent
        radius: Ui.radiusS
        color: btn.primary || btn.checked ? Qt.alpha(btn.hue, hit.containsMouse ? 0.34 : 0.22)
             : hit.containsMouse ? Ui.c.lighter_background : "transparent"
        border.width: Ui.line
        border.color: btn.primary || btn.checked ? btn.hue : Ui.c.selection
    }
    RowLayout {
        id: row
        anchors.centerIn: parent
        width: Math.min(implicitWidth, btn.width - 2 * btn.pad)
        spacing: Ui.gapS
        Text {
            visible: btn.icon !== ""
            text: btn.icon
            rotation: btn.iconRotation
            color: btn.tone === "neutral" ? Ui.c.accent : btn.hue
            font { family: Ui.font; pixelSize: btn.size === "l" ? Ui.title : Ui.bodyLarge; bold: true }
        }
        Text {
            visible: btn.text !== ""
            Layout.fillWidth: true
            Layout.minimumWidth: Math.min(implicitWidth, Ui.dp(24))
            text: btn.text
            elide: Text.ElideRight
            color: btn.primary || btn.checked ? Ui.c.bright_foreground : btn.tone === "neutral" ? Ui.c.foreground : btn.hue
            font { family: Ui.font; pixelSize: btn.size === "l" ? Ui.bodyLarge : Ui.label; bold: true; letterSpacing: 0.6 * Ui.scale }
        }
        Text {
            visible: btn.hint !== ""
            text: btn.hint
            color: Ui.c.dark_foreground
            font { family: Ui.font; pixelSize: Ui.caption; bold: true }
        }
    }
    MouseArea {
        id: hit
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: btn.clicked()
    }
}
