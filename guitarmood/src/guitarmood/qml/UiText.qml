import QtQuick

// A Text in the type scale (D93). `role` picks size, weight, tracking and colour; it elides by
// default, so a long name gets "…" instead of spilling out of its box (give it a width: a
// Layout.fillWidth, an anchors pair or a width binding).
//
//   UiText { role: "title"; text: "HISTORY" }
//   UiText { role: "caption"; tone: "warn"; text: "⚠ 2 drops"; Layout.fillWidth: true }
//   UiText { role: "body"; wrapMode: Text.WordWrap; Layout.fillWidth: true; text: longHelp }
//
// roles: caption | label (CAPS, bold, tracked) | body | bodyLarge | title | headline | display
// tone: "" (the role's colour) | good | warn | bad | info | magic | accent | any palette key
Text {
    id: t
    property string role: "body"
    property string tone: ""
    readonly property bool strong: role === "label" || role === "title" || role === "headline" || role === "display"

    font.family: Ui.font
    font.pixelSize: role === "caption" ? Ui.caption : role === "label" ? Ui.label : role === "bodyLarge" ? Ui.bodyLarge
                  : role === "title" ? Ui.title : role === "headline" ? Ui.headline : role === "display" ? Ui.display : Ui.body
    font.bold: strong
    font.letterSpacing: role === "label" ? Ui.tracking : 0
    color: tone ? Ui.tone(tone)
         : role === "caption" || role === "label" ? Ui.c.dark_foreground
         : role === "body" || role === "bodyLarge" ? Ui.c.foreground : Ui.c.bright_foreground
    elide: Text.ElideRight
    verticalAlignment: Text.AlignVCenter
}
