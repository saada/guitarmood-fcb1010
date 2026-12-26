// One panel alone in a window, for guitarmood-host and compare.py: the same file under Python and under C++.
import QtQuick
import QtQuick.Window

Window {
    id: stage
    property string panel: ""
    readonly property alias item: loader.item
    visible: true
    color: Ui.c.background
    Binding { target: Ui; property: "width"; value: stage.width }
    Binding { target: Ui; property: "height"; value: stage.height }
    Binding { target: Fx; property: "off"; value: still }  // no motion in a picture
    Loader {
        id: loader
        anchors.fill: parent
        source: stage.panel
    }
}
