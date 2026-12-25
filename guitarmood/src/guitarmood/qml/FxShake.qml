import QtQuick
// A knock for a hit, a miss or a big moment (D119): put it on the item that should move.
//   FxShake { id: knock; target: card }   knock.go(1)      strength 0..1; never moves the note lanes or a control being pressed
Item {
    property Item target: null
    function go(strength) {}
}
