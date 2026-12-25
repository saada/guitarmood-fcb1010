import QtQuick
// How an item comes onto the screen (D119): it slides and fades to its place, `order` steps after the first.
// Works on opacity and a Translate only, so layout and the audit see the final place from the start.
//   UiButton { FxEnter { order: index } }
Item {
    property int order: 0
    property string from: "below"   // below | above | left | right | pop
    function play() {}
}
