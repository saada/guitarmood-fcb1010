import QtQuick

// A pill: a fact, a tag, a status (D93). Not clickable unless `clickable`, and then its hit area
// is at least Ui.minTouch tall while the pill itself stays slim (the pill is centred in it).
//
//   UiChip { text: "E standard" }
//   UiChip { text: "Eb · pitch shifted"; tone: "warn"; filled: true }
//   UiChip { icon: "warn"; text: "Audio 82 %"; tone: "warn"; clickable: true; onClicked: win.dropsOpen = true }
//   UiChip { text: "Drive"; checked: true; tone: "good" }                 // lit
//
// The text elides if the chip is given less width than it wants (maximumWidth in a Layout).
Item {
    id: chip
    property string text: ""
    property string tone: "neutral"
    property bool filled: false      // a tinted fill (a fact you should notice)
    property bool checked: false     // lit: the tone's border and a stronger fill
    property bool outlined: true      // false: a stronger fill
    property bool clickable: false
    property bool bold: true
    property string size: "m"        // s (caption) | m (label)
    property string icon: ""         // a UiIcon name before the text
    property color hue: tone === "neutral" ? Ui.c.light_foreground : Ui.tone(tone)
    readonly property alias hovered: hit.containsMouse
    signal clicked()

    activeFocusOnTab: clickable
    Keys.onReturnPressed: if (clickable) clicked()
    Keys.onEnterPressed: if (clickable) clicked()
    Keys.onSpacePressed: if (clickable) clicked()
    implicitWidth: label.implicitWidth + 2 * Ui.gapS + Ui.gapXs + (mark.active ? mark.width + Ui.gapXs : 0)
    implicitHeight: clickable ? Math.max(Ui.minTouch, pill.implicitHeight) : pill.implicitHeight

    Rectangle {
        id: pill
        anchors.verticalCenter: parent.verticalCenter
        width: parent.width
        implicitHeight: label.implicitHeight + Ui.gapXs * 1.5
        height: implicitHeight
        radius: height / 2
        color: chip.checked ? Qt.alpha(chip.hue, 0.24) : chip.filled ? Qt.alpha(chip.hue, 0.16)
             : Qt.alpha(Ui.c.foreground, hit.containsMouse ? 0.18 : chip.outlined ? 0.06 : 0.12)
        // no box around a plain fact (D119): the border is a state (lit), or the keyboard's focus
        border.width: chip.activeFocus ? 2 * Ui.line : chip.checked ? Ui.line : 0
        border.color: chip.activeFocus ? Ui.c.accent : chip.hue
        scale: hit.pressed ? 0.95 : 1
        Behavior on color { enabled: Fx.on; ColorAnimation { duration: Fx.tap } }
        Behavior on scale { enabled: Fx.on; NumberAnimation { duration: Fx.tap; easing.type: Fx.out } }
        Loader {
            id: mark
            active: chip.icon !== ""
            anchors { left: parent.left; leftMargin: Ui.gapS; verticalCenter: parent.verticalCenter }
            sourceComponent: UiIcon { name: chip.icon; size: label.font.pixelSize * 1.15; color: label.color }
        }
        Text {
            id: label
            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter
                      leftMargin: Ui.gapS + (mark.active ? mark.width + Ui.gapXs : 0); rightMargin: Ui.gapS }
            horizontalAlignment: Text.AlignHCenter
            text: chip.text
            elide: Text.ElideRight
            color: chip.checked ? Ui.c.bright_foreground : chip.tone === "neutral" ? Ui.c.light_foreground : chip.hue
            font { family: Ui.font; pixelSize: chip.size === "s" ? Ui.caption : Ui.label; bold: chip.bold }
        }
    }
    MouseArea {
        id: hit
        anchors.fill: parent
        enabled: chip.clickable
        hoverEnabled: chip.clickable
        cursorShape: Qt.PointingHandCursor
        onClicked: chip.clicked()
    }
}
