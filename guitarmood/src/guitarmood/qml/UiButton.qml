import QtQuick
import QtQuick.Layouts
import QtQuick.Effects
import "icons.js" as Icons

// A button (D93): one height per size (never under Ui.minTouch), a label that elides rather than
// escapes when the button is squeezed, an optional icon before and key hint after.
//
//   UiButton { text: "Undo"; hint: "Ctrl+Z"; onClicked: undoHistory.undoLast() }
//   UiButton { text: "Install & play it"; tone: "good"; primary: true; action: true }
//   UiButton { icon: "search"; hint: "/"; size: "s"; Accessible.name: "Find" }   // an icon button
//   UiButton { text: "Wah"; checked: on; tone: "magic" }              // a toggle that's on
//
// size: s (Ui.minTouch) | m (Ui.touch, the default) | l (Ui.touchLarge)
// tone: neutral | accent | good | warn | bad | info | magic | any palette key
// action: true marks a modal's action (Close, Save, Upload…): the layout audit checks it's on screen.
// icon: a UiIcon name ("play", "gear"…), drawn; any other string is shown as a text glyph.
// primary is the one filled button of a view; the others are quiet. It answers at once (D119): it lights under the
// pointer, sinks while it's held and springs back; Tab reaches it (a ring), Enter or Space presses it.
// In a Layout, give it Layout.fillWidth or a maximumWidth to let it shrink; it elides from there.
Item {
    id: btn
    property string text: ""
    property string hint: ""
    property string icon: ""
    property real iconRotation: 0      // turn the icon (a busy one steps round)
    property string tone: "neutral"
    property bool primary: false
    property bool checked: false
    property string size: "m"
    property bool action: false
    property var audit: action ? "action" : null
    readonly property alias hovered: hit.containsMouse
    readonly property bool pressed: hit.pressed || keyed.running
    readonly property color hue: primary && tone === "neutral" ? Ui.c.accent : tone === "neutral" ? Ui.c.foreground : Ui.tone(tone)
    readonly property color ink: primary ? Ui.onHue(hue) : checked ? Ui.c.bright_foreground : tone === "neutral" ? Ui.c.foreground : hue
    readonly property bool lit: hovered || activeFocus
    readonly property int h: size === "s" ? Ui.minTouch : size === "l" ? Ui.touchLarge : Ui.touch
    readonly property real pad: size === "s" ? Ui.gapS : Ui.gapM
    readonly property int iconPx: size === "l" ? Ui.title : Ui.bodyLarge
    signal clicked()

    implicitHeight: Math.max(h, row.implicitHeight + Ui.gapS)
    implicitWidth: Math.max(implicitHeight, row.implicitWidth + 2 * pad)
    opacity: enabled ? 1 : 0.4
    activeFocusOnTab: true
    Keys.onReturnPressed: event => tapKey(event)
    Keys.onEnterPressed: event => tapKey(event)
    Keys.onSpacePressed: event => tapKey(event)
    function tapKey(event) { if (event.isAutoRepeat) return; if (Fx.on) keyed.restart(); clicked() }
    Timer { id: keyed; interval: Fx.tap }  // a key's press shows as long as a tap
    Accessible.role: Accessible.Button
    Accessible.name: text || hint
    Accessible.onPressAction: clicked()

    Item {  // the face sinks; the hit area under the pointer never moves
        id: face
        anchors.fill: parent
        scale: btn.pressed ? 0.95 : 1
        Behavior on scale { enabled: Fx.on; NumberAnimation { duration: btn.pressed ? Fx.tap : Fx.quick; easing.type: btn.pressed ? Fx.out : Fx.pop } }

        Loader {  // the main button's light, while it's about to be pressed
            anchors.fill: parent
            active: btn.primary
            sourceComponent: RectangularShadow {
                radius: Ui.radiusS; blur: Ui.dp(16); color: btn.hue
                visible: opacity > 0
                opacity: btn.lit && btn.enabled ? 0.5 : 0
                Behavior on opacity { enabled: Fx.on; NumberAnimation { duration: Fx.quick; easing.type: Fx.out } }
            }
        }
        Rectangle {
            anchors.fill: parent
            radius: Ui.radiusS
            color: btn.primary ? (btn.pressed ? Qt.darker(btn.hue, 1.12) : btn.lit ? Qt.lighter(btn.hue, 1.1) : btn.hue)
                 : btn.checked ? Qt.alpha(btn.hue, btn.lit ? 0.34 : 0.24)
                 : Qt.alpha(Ui.c.foreground, btn.pressed ? 0.22 : btn.lit ? 0.17 : 0.08)
            border.width: btn.checked && !btn.primary ? Ui.line : 0
            border.color: btn.hue
            Behavior on color { enabled: Fx.on; ColorAnimation { duration: Fx.tap } }
        }
        RowLayout {
            id: row
            anchors.centerIn: parent
            width: Math.min(implicitWidth, btn.width - 2 * btn.pad)
            spacing: Ui.gapS
            Loader {
                active: btn.icon !== ""
                visible: active
                rotation: btn.iconRotation
                sourceComponent: Icons.nameOf(btn.icon) ? drawn : glyph
                Component { id: drawn; UiIcon { name: btn.icon; size: btn.iconPx; color: btn.ink } }
                Component { id: glyph; Text { text: btn.icon; color: btn.ink; font { family: Ui.font; pixelSize: btn.iconPx; bold: true } } }
            }
            Text {
                visible: btn.text !== ""
                Layout.fillWidth: true
                Layout.minimumWidth: Math.min(implicitWidth, Ui.dp(24))
                text: btn.text
                elide: Text.ElideRight
                color: btn.ink
                font { family: Ui.font; pixelSize: btn.size === "l" ? Ui.bodyLarge : Ui.label; bold: true }
            }
            Text {
                visible: btn.hint !== ""
                text: btn.hint
                color: btn.primary ? btn.ink : Ui.c.light_foreground
                opacity: 0.75
                font { family: Ui.font; pixelSize: Ui.caption }
            }
        }
    }
    Rectangle {  // the keyboard's ring
        anchors { fill: parent; margins: -Ui.dp(3) }
        visible: btn.activeFocus
        radius: Ui.radiusS + Ui.dp(3)
        color: "transparent"
        border { width: 2 * Ui.line; color: Ui.c.accent }
    }
    MouseArea {
        id: hit
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: btn.clicked()
    }
}
