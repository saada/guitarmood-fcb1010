import QtQuick
// A drawn icon by name (D119), instead of emoji and font glyphs that look different on every machine.
//   UiIcon { name: "gear"; size: Ui.bodyLarge; color: Ui.c.accent }
// names: gear search close check warn star star-empty play pause stop restart back menu note lock bolt trophy metronome
//        zoom-in zoom-out camera guitar pedal mic flame arrow-left arrow-right arrow-up arrow-down
Item {
    property string name: ""
    property real size: Ui.bodyLarge
    property color color: Ui.c.foreground
    implicitWidth: size; implicitHeight: size
}
