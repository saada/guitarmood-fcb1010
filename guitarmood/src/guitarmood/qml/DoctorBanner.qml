import QtQuick
import QtQuick.Layouts

// The stage banner (audit #11): whatever page is up, when something stops the sound, its one cause and
// fix at stage size across the top, with the fix's button, readable from the pedalboard. It shows while
// `doctor.banner` is true (a stop-level cause the owner hasn't hidden); ✕ hides it until the cause changes.
//
//   DoctorBanner { anchors { left: parent.left; right: parent.right; top: parent.top } onOpenDoctor: doctor.setOpen(true) }
Rectangle {
    id: banner
    objectName: "doctorBanner"
    readonly property var d: typeof doctor !== "undefined" ? doctor : null
    signal openDoctor()

    visible: !!d && d.banner
    implicitHeight: col.implicitHeight + 2 * Ui.gapM
    height: implicitHeight
    color: Ui.c.background
    border.width: Math.max(3, Ui.dp(4))
    border.color: Ui.c.red
    MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons }  // the board under it waits
    Rectangle { anchors.fill: parent; anchors.margins: parent.border.width; color: Qt.alpha(Ui.c.red, 0.16) }

    ColumnLayout {
        id: col
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: Ui.gapM; leftMargin: Ui.margin; rightMargin: Ui.margin }
        spacing: Ui.gapXs
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.gapM
            Text {
                objectName: "bannerHeadline"
                Layout.fillWidth: true
                text: banner.d ? "■ " + banner.d.headline : ""
                font.family: Ui.font
                font.bold: true
                font.pixelSize: Math.round(Math.max(Ui.title, Math.min(Ui.stage, banner.width / 22)))
                color: Ui.c.red
                wrapMode: Text.WordWrap
                maximumLineCount: 2
                elide: Text.ElideRight
            }
            UiButton {
                Layout.alignment: Qt.AlignTop
                icon: "✕"
                size: "s"
                Accessible.name: "Hide until the cause changes"
                onClicked: banner.d.hideBanner()
            }
        }
        UiText {
            Layout.fillWidth: true
            visible: text !== "" && !Ui.short
            role: "bodyLarge"
            color: Ui.c.bright_foreground
            wrapMode: Text.WordWrap
            maximumLineCount: 2
            text: banner.d ? banner.d.fix : ""
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.gapS
            UiButton {
                visible: !!banner.d && banner.d.action !== ""
                text: banner.d ? (banner.d.busy ? "WORKING…" : banner.d.actionLabel) : ""
                primary: true
                tone: "bad"
                size: Ui.short ? "m" : "l"
                enabled: !!banner.d && banner.d.busy === ""
                width: Math.min(implicitWidth, parent.width)
                onClicked: banner.d.runFix(banner.d.action)
            }
            UiButton {
                text: "WHAT I CHECKED"
                size: Ui.short ? "m" : "l"
                width: Math.min(implicitWidth, parent.width)
                onClicked: banner.openDoctor()
            }
            UiText {
                visible: !!banner.d && banner.d.said !== ""
                width: Math.min(implicitWidth, parent.width)
                height: Ui.touch
                role: "body"; tone: "info"
                text: banner.d ? "→ " + banner.d.said : ""
            }
        }
    }
}
