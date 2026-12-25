import QtQuick
// A number that counts to its new value (D119). `value` is the truth at once (tests and screen readers); `shown` is what's drawn.
//   FxCount { id: score; value: run.score }   UiText { text: Math.round(score.shown).toLocaleString() }
Item {
    property real value: 0
    readonly property real shown: value
    readonly property bool counting: false
}
