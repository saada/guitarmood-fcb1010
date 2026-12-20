"""D113 mockups: what a live stream and its production frames would look like, drawn offscreen with
GuitarMood's own QML where it exists (HighwayView, Pedalboard, GuitarArt, the Ui tokens) and new
mockup overlays where it doesn't. Cameras are placeholders (a neutral gradient with the JP70 drawn
in, labelled CAMERA: ...): no camera is opened and no owner video is read.

  cd guitarmood && QT_QPA_PLATFORM=offscreen uv run python ../experiments/d113/mockups.py OUT_DIR

Writes OUT_DIR/{a-playing,b-performance,c-talking,d1-short-today,d2-vertical-live}.png (each with a
legend strip under the frame: what is real, what is a mockup, what is a placeholder) and
contact-sheet.png. The Short (d1) is render.py's own tab strip (tab_ass, burned by ffmpeg's ass
filter as the render does) over the placeholder camera, so it is what the render makes today.
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GM = ROOT / "guitarmood"
sys.path[:0] = [str(GM / "tests"), str(GM / "tests/fixtures"), str(GM / "src"), str(ROOT)]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Property, QObject, QRectF, Qt, QTimer, QUrl, Signal, Slot  # noqa: E402
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter  # noqa: E402
from PySide6.QtQml import QQmlApplicationEngine  # noqa: E402

import qml_highway as qh  # noqa: E402
import guitars  # noqa: E402
from guitarmood import theme  # noqa: E402
from guitarmood.board import Board  # noqa: E402
from guitarmood.state import RigState  # noqa: E402

QML = GM / "src/guitarmood/qml"
SONG, ARTIST, ALBUM = "This Dying Soul", "Dream Theater", "Train of Thought (2003)"
AT_S = 12.6  # song time of the frames, after the first note: a streak going
PRESET_PC = 36  # rigs/36-train-of-thought.json: the song's preset in rigs/songs.csv
SETLIST = [  # (song, artist, preset, state): rigs/songs.csv
    ("This Dying Soul", "Dream Theater", "Train of Thought", "played"),
    ("Pull Me Under", "Dream Theater", "Images and Words", "next"),
    ("Under a Glass Moon", "Dream Theater", "Images and Words", ""),
    ("Hallowed Be Thy Name", "Iron Maiden", "Maiden Clean", ""),
    ("Crazy Train", "Ozzy Osbourne", "Crazy Train", ""),
]

# Every frame's legend: (kind, what). kind: real (GuitarMood's own component, unchanged), mock (drawn
# for this mockup: not built), place (a placeholder).
LEGENDS = {
    "a-playing": [("real", "note highway + accuracy/streak HUD (HighwayView, D106; FakeLive replay)"),
                  ("real", "rig badge (Pedalboard + gear.py, the preset's own chain)"),
                  ("mock", "now-playing card, LIVE/REC bug, PiP frame"),
                  ("place", "cameras")],
    "b-performance": [("mock", "lower third, LIVE bug"), ("place", "camera")],
    "c-talking": [("real", "rig badge (Pedalboard)"), ("mock", "setlist, up next, today card"),
                  ("place", "camera")],
    "d1-short-today": [("real", "the Short as render.py makes it (tab_ass)"),
                       ("place", "camera")],
    "d2-vertical-live": [("real", "note highway + HUD (HighwayView)"), ("mock", "now-playing strip, LIVE bug, PiP"),
                         ("place", "cameras")],
}
SIZES = {"a-playing": (1920, 1080), "b-performance": (1920, 1080), "c-talking": (1920, 1080),
         "d1-short-today": (1080, 1920), "d2-vertical-live": (1080, 1920)}


class FakeRig(QObject):
    """What Pedalboard reads from `rig`: no knob is turning."""
    changed = Signal()

    @Property("QVariantMap", notify=changed)
    def status(self):
        return {"knob": {}}

    @Slot(str, float)
    def setKnob(self, *_):
        pass

    @Slot(str, float)
    def previewKnob(self, *_):
        pass

    @Slot("QVariantList")
    def resetKnobs(self, *_):
        pass

    @Slot(int)
    def pressSwitch(self, *_):
        pass


def chain():
    """The playing preset's chain as GuitarMood's pedalboard draws it (state.RigState.chain), on the JP70,
    trimmed to what a badge shows: the guitar, the pedal that is on, both amps, the cab, the room."""
    s = RigState(Board())
    s.heavy_pc = PRESET_PC
    s.guitar = guitars.get(guitars.REFERENCE)
    keep, out = {"guitar", "drive", "amp", "cab", "ambience"}, []
    for e in s.chain():
        if e["role"] in keep and not (e["role"] == "cab" and any(o["role"] == "cab" for o in out)):
            out.append(e)
    return out


SCENE = r"""
import QtQuick
import QtQuick.Window
import QtQuick.Layouts
Window {
    id: win
    visible: true
    color: "black"
    property string scene: "a-playing"
    property var chain: []
    property var badgeChain: []
    property var look: ({})
    property var legend: []
    property var setlist: []
    property var song: ({ name: "", artist: "", album: "" })
    property int frameW: 1920
    property int frameH: 1080
    readonly property int legendH: 64
    Binding { target: Ui; property: "width"; value: win.frameW }
    Binding { target: Ui; property: "height"; value: win.frameH }
    readonly property real k: Math.min(frameW, frameH) / 1080   // 1 at 1080p, either way up

    // ---------------------------------------------------------------- a camera placeholder
    component Cam: Rectangle {
        id: cam
        property string label: "CAMERA: WIDE"
        property string sub: ""
        property real tilt: -16
        property real artScale: 0.62
        property string corner: "tl"   // where the label sits: tl, tc, bl
        clip: true
        gradient: Gradient {
            GradientStop { position: 0; color: "#2f343c" }
            GradientStop { position: 0.6; color: "#1d2026" }
            GradientStop { position: 1; color: "#121317" }
        }
        Rectangle {  // a soft key light, top left
            width: cam.width * 1.1; height: width; radius: width / 2
            x: -width * 0.25; y: -height * 0.55; color: "#ffe8c8"; opacity: 0.06
        }
        Repeater {  // thirds
            model: 2
            Rectangle { x: cam.width * (index + 1) / 3; width: 1; height: cam.height; color: "white"; opacity: 0.07 }
        }
        Repeater {
            model: 2
            Rectangle { y: cam.height * (index + 1) / 3; height: 1; width: cam.width; color: "white"; opacity: 0.07 }
        }
        GuitarArt {
            look: win.look; horizontal: true
            width: Math.min(cam.width, cam.height * 1.9) * cam.artScale; height: width * 0.38
            anchors.centerIn: parent; anchors.verticalCenterOffset: cam.height * 0.08
            rotation: cam.tilt; opacity: 0.55
        }
        Column {
            x: cam.corner === "tc" ? (cam.width - width) / 2 : Math.max(10, cam.height * 0.03)
            y: cam.corner === "bl" ? cam.height - height - Math.max(10, cam.height * 0.03) : Math.max(10, cam.height * 0.03)
            spacing: 2
            Text { text: cam.label; color: "#d8dce3"; opacity: 0.85; font.family: Ui.font; font.bold: true
                   font.pixelSize: Math.max(12, Math.min(30, cam.height * 0.035)); font.letterSpacing: 2 }
            Text { text: cam.sub; color: "#a9b0bb"; opacity: 0.75; font.family: Ui.font; visible: text !== ""
                   font.pixelSize: Math.max(10, Math.min(20, cam.height * 0.022)) }
        }
        Text {  // so nobody takes it for a real frame
            anchors.right: parent.right; anchors.bottom: parent.bottom; anchors.margins: Math.max(8, cam.height * 0.025)
            text: "PLACEHOLDER"; color: "#a9b0bb"; opacity: 0.45; font.family: Ui.font
            font.pixelSize: Math.max(10, Math.min(18, cam.height * 0.02)); font.letterSpacing: 3
        }
    }

    // ---------------------------------------------------------------- overlay pieces (mockups)
    component Card: Rectangle {
        color: Qt.rgba(0.05, 0.055, 0.07, 0.82)
        radius: 14 * win.k
        border.width: 1; border.color: Qt.rgba(1, 1, 1, 0.08)
    }
    component LiveBug: Row {
        spacing: 10 * win.k
        property string clock: "00:42:17"
        Rectangle {
            height: 40 * win.k; width: liveT.implicitWidth + 30 * win.k; radius: 8 * win.k; color: "#d23c3c"
            Row {
                anchors.centerIn: parent; spacing: 8 * win.k
                Rectangle { width: 12 * win.k; height: width; radius: width / 2; color: "white"; anchors.verticalCenter: parent.verticalCenter }
                Text { id: liveT; text: "LIVE"; color: "white"; font.family: Ui.font; font.bold: true; font.pixelSize: 22 * win.k; font.letterSpacing: 2 }
            }
        }
        Rectangle {
            height: 40 * win.k; width: clockT.implicitWidth + 24 * win.k; radius: 8 * win.k; color: Qt.rgba(0, 0, 0, 0.6)
            Text { id: clockT; anchors.centerIn: parent; text: parent.parent.clock; color: "#e8e8e8"
                   font.family: Ui.font; font.pixelSize: 22 * win.k }
        }
    }
    component Chip: Rectangle {
        property alias text: chipT.text
        property color tint: Ui.c.accent
        height: chipT.implicitHeight + 10 * win.k; width: chipT.implicitWidth + 22 * win.k; radius: height / 2
        color: Qt.rgba(tint.r, tint.g, tint.b, 0.18); border.width: 1; border.color: Qt.rgba(tint.r, tint.g, tint.b, 0.55)
        Text { id: chipT; anchors.centerIn: parent; color: "#eef0f3"; font.family: Ui.font; font.bold: true
               font.pixelSize: 17 * win.k; font.letterSpacing: 1 }
    }
    component Badge: Card {  // the rig: GuitarMood's own pedalboard, the playing preset's chain
        id: badge
        property string title: ""
        property var chain: win.chain
        implicitHeight: titleT.height + board.height + 26 * win.k
        Text { id: titleT; x: 14 * win.k; y: 10 * win.k; text: badge.title; color: "#b9c0cb"; font.family: Ui.font
               font.pixelSize: 15 * win.k; font.bold: true; font.letterSpacing: 2 }
        Pedalboard {
            id: board
            chain: badge.chain; c: Ui.c; fontFamily: Ui.font
            x: 8 * win.k; y: titleT.y + titleT.height + 4 * win.k
            width: badge.width - 16 * win.k; height: 128 * win.k
        }
    }

    // ---------------------------------------------------------------- the frame
    Item {
        id: frame
        width: win.frameW; height: win.frameH
        clip: true

        Cam {  // the camera alone: the Short's picture (d1)
            anchors.fill: parent; visible: win.scene === "cam"
            label: "CAMERA: WIDE (9:16 crop)"; sub: "BRIO · centre crop · V4L2"; tilt: -62; artScale: 0.95
        }

        // ===== a. PLAYING (16:9): main camera, a second angle, the highway, now playing, accuracy, the rig
        Item {
            anchors.fill: parent; visible: win.scene === "a-playing"
            Cam { anchors.fill: parent; label: "CAMERA: WIDE"; sub: "BRIO · 1920x1080 · 30 fps · V4L2"; tilt: -12; artScale: 0.5; corner: "tc" }
            Rectangle {  // the PiP: the second angle
                x: parent.width - width - 36 * win.k; y: 36 * win.k
                width: 440 * win.k; height: 248 * win.k; radius: 14 * win.k; color: "#0c0d10"
                border.width: 3 * win.k; border.color: Ui.c.accent
                Cam { anchors.fill: parent; anchors.margins: 3 * win.k; radius: 11 * win.k
                      label: "CAMERA: FRETBOARD"; sub: "iPhone · Moblin · SRT"; tilt: 0; artScale: 0.9 }
            }
            LiveBug { x: 36 * win.k; y: 36 * win.k; clock: "00:42:17" }
            Card {  // now playing
                x: 36 * win.k; y: 96 * win.k; width: 620 * win.k; height: npCol.implicitHeight + 36 * win.k
                Column {
                    id: npCol; x: 22 * win.k; y: 18 * win.k; width: parent.width - 44 * win.k; spacing: 8 * win.k
                    Text { text: "NOW PLAYING"; color: Ui.c.accent; font.family: Ui.font; font.bold: true
                           font.pixelSize: 16 * win.k; font.letterSpacing: 3 }
                    Text { text: win.song.name; color: "white"; font.family: Ui.font; font.bold: true; font.pixelSize: 50 * win.k
                           width: parent.width; elide: Text.ElideRight }
                    Text { text: win.song.artist + " · " + win.song.album; color: "#c8cdd5"; font.family: Ui.font
                           font.pixelSize: 24 * win.k; width: parent.width; elide: Text.ElideRight }
                    Flow {
                        width: parent.width; spacing: 8 * win.k
                        Chip { text: "B STANDARD · 7"; tint: Ui.c.cyan }
                        Chip { text: "SPEED 100 %"; tint: Ui.c.green }
                        Chip { text: "MAIN RIFF"; tint: Ui.c.yellow }
                    }
                }
            }
            Badge {
                x: 36 * win.k; y: 96 * win.k + npCol.implicitHeight + 36 * win.k + 14 * win.k
                width: 760 * win.k; height: implicitHeight; chain: win.badgeChain
                title: "RIG · TRAIN OF THOUGHT"
            }
            HighwayView {
                anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
                anchors.margins: 24 * win.k
                height: parent.height * 0.36
                backdrop: Qt.rgba(0.04, 0.045, 0.06, 0.86)
                showResults: false
            }
        }

        // ===== b. PERFORMANCE (16:9): the camera first, a lower third
        Item {
            anchors.fill: parent; visible: win.scene === "b-performance"
            Cam { anchors.fill: parent; label: "CAMERA: WIDE"; sub: "BRIO · 1920x1080 · 30 fps · V4L2"; tilt: -14; artScale: 0.62 }
            LiveBug { x: parent.width - width - 36 * win.k; y: 36 * win.k; clock: "00:51:03" }
            Item {  // the lower third
                x: 72 * win.k; y: parent.height - 220 * win.k; width: 1100 * win.k; height: 150 * win.k
                Rectangle { width: 8 * win.k; height: parent.height; radius: 4 * win.k; color: Ui.c.accent }
                Rectangle {
                    x: 20 * win.k; width: ltCol.implicitWidth + 56 * win.k; height: parent.height; radius: 10 * win.k
                    gradient: Gradient {
                        orientation: Gradient.Horizontal
                        GradientStop { position: 0; color: Qt.rgba(0.04, 0.045, 0.06, 0.88) }
                        GradientStop { position: 1; color: Qt.rgba(0.04, 0.045, 0.06, 0.55) }
                    }
                    Column {
                        id: ltCol; x: 28 * win.k; anchors.verticalCenter: parent.verticalCenter; spacing: 6 * win.k
                        Text { text: win.song.name.toUpperCase(); color: "white"; font.family: Ui.font; font.bold: true
                               font.pixelSize: 58 * win.k; font.letterSpacing: 2 }
                        Text { text: win.song.artist + "  ·  Sterling JP70 seven-string  ·  rig: Train of Thought (Road King ×2)"
                               color: "#cfd4db"; font.family: Ui.font; font.pixelSize: 24 * win.k }
                    }
                }
            }
        }

        // ===== c. BETWEEN SONGS (16:9): the camera, the setlist, what's next
        Item {
            anchors.fill: parent; visible: win.scene === "c-talking"
            Rectangle { anchors.fill: parent; color: "#0d0e12" }
            Cam {
                x: 36 * win.k; y: 36 * win.k; width: parent.width * 0.6; height: width * 9 / 16; radius: 18 * win.k
                label: "CAMERA: WIDE"; sub: "BRIO · talking to camera"; tilt: -20; artScale: 0.5; corner: "bl"
            }
            LiveBug { x: 60 * win.k; y: 60 * win.k; clock: "00:47:40" }
            Card {  // up next
                id: nextCard
                x: parent.width * 0.6 + 64 * win.k; y: 36 * win.k
                width: parent.width - x - 36 * win.k; height: nextCol.implicitHeight + 40 * win.k
                Column {
                    id: nextCol; x: 24 * win.k; y: 20 * win.k; width: parent.width - 48 * win.k; spacing: 8 * win.k
                    Text { text: "UP NEXT"; color: Ui.c.accent; font.family: Ui.font; font.bold: true; font.pixelSize: 16 * win.k; font.letterSpacing: 3 }
                    Text { text: win.setlist.length > 1 ? win.setlist[1][0] : ""; color: "white"; font.family: Ui.font; font.bold: true
                           font.pixelSize: 46 * win.k; width: parent.width; elide: Text.ElideRight }
                    Text { text: win.setlist.length > 1 ? win.setlist[1][1] + " · rig: " + win.setlist[1][2] : ""; color: "#c8cdd5"
                           font.family: Ui.font; font.pixelSize: 22 * win.k; width: parent.width; elide: Text.ElideRight }
                    Flow { width: parent.width; spacing: 8 * win.k
                        Chip { text: "E STANDARD · NO RETUNE"; tint: Ui.c.cyan }
                        Chip { text: "BEST 94 %"; tint: Ui.c.green } }
                }
            }
            Card {  // the setlist
                x: nextCard.x; y: nextCard.y + nextCard.height + 20 * win.k
                width: nextCard.width; height: setCol.implicitHeight + 40 * win.k
                Column {
                    id: setCol; x: 24 * win.k; y: 20 * win.k; width: parent.width - 48 * win.k; spacing: 12 * win.k
                    Text { text: "TONIGHT"; color: "#b9c0cb"; font.family: Ui.font; font.bold: true; font.pixelSize: 16 * win.k; font.letterSpacing: 3 }
                    Repeater {
                        model: win.setlist
                        Row {
                            spacing: 14 * win.k
                            readonly property string st: modelData[3]
                            Text { width: 36 * win.k; text: st === "played" ? "✓" : st === "next" ? "▸" : (index + 1) + ""
                                   color: st === "played" ? Ui.c.green : st === "next" ? Ui.c.accent : "#7d8490"
                                   font.family: Ui.font; font.bold: true; font.pixelSize: 26 * win.k; horizontalAlignment: Text.AlignRight }
                            Column {
                                Text { text: modelData[0]; color: st === "played" ? "#8e959f" : "white"; font.family: Ui.font
                                       font.bold: st === "next"; font.pixelSize: 26 * win.k; font.strikeout: false }
                                Text { text: modelData[1]; color: "#8e959f"; font.family: Ui.font; font.pixelSize: 17 * win.k }
                            }
                        }
                    }
                }
            }
            Badge {
                x: 36 * win.k; y: 36 * win.k + parent.width * 0.6 * 9 / 16 + 24 * win.k
                width: parent.width * 0.6; height: Math.min(implicitHeight, parent.height - y - 36 * win.k)
                title: "LAST SONG'S RIG · TRAIN OF THOUGHT"
            }
            Card {
                x: nextCard.x; y: parent.height - height - 36 * win.k; width: nextCard.width; height: todayRow.implicitHeight + 36 * win.k
                Row {
                    id: todayRow; x: 24 * win.k; anchors.verticalCenter: parent.verticalCenter; spacing: 34 * win.k
                    Repeater {
                        model: [["1 / 5", "SONGS"], ["92 %", "LAST PASS"], ["41", "BEST STREAK"]]
                        Column {
                            Text { text: modelData[0]; color: "white"; font.family: Ui.font; font.bold: true; font.pixelSize: 40 * win.k }
                            Text { text: modelData[1]; color: "#8e959f"; font.family: Ui.font; font.pixelSize: 15 * win.k; font.letterSpacing: 2 }
                        }
                    }
                }
            }
        }

        // ===== d2. VERTICAL LIVE (9:16): camera on top, the highway under it
        Item {
            anchors.fill: parent; visible: win.scene === "d2-vertical-live"
            Rectangle { anchors.fill: parent; color: "#0d0e12" }
            Cam { x: 0; y: 0; width: parent.width; height: parent.height * 0.58
                  label: "CAMERA: WIDE (9:16 crop)"; sub: "BRIO · centre crop · V4L2"; tilt: -62; artScale: 0.95 }
            Rectangle {
                x: parent.width - width - 30 * win.k; y: 150 * win.k; width: 300 * win.k; height: 300 * win.k * 16 / 9 * 0.62
                radius: 14 * win.k; color: "#0c0d10"; border.width: 3 * win.k; border.color: Ui.c.accent
                Cam { anchors.fill: parent; anchors.margins: 3 * win.k; radius: 11 * win.k
                      label: "FRETBOARD"; sub: "iPhone · SRT"; tilt: -90; artScale: 1.3 }
            }
            LiveBug { x: 30 * win.k; y: 150 * win.k; clock: "00:42:17" }
            Card {
                x: 30 * win.k; y: parent.height * 0.58 - height / 2; width: parent.width - 60 * win.k; height: vCol.implicitHeight + 30 * win.k
                Column {
                    id: vCol; x: 22 * win.k; y: 15 * win.k; width: parent.width - 44 * win.k; spacing: 6 * win.k
                    Text { text: win.song.name; color: "white"; font.family: Ui.font; font.bold: true; font.pixelSize: 52 * win.k; width: parent.width; elide: Text.ElideRight }
                    Text { text: win.song.artist + " · B standard · rig: Train of Thought"; color: "#c8cdd5"; font.family: Ui.font
                           font.pixelSize: 26 * win.k; width: parent.width; elide: Text.ElideRight }
                }
            }
            HighwayView {
                x: 18 * win.k; width: parent.width - 36 * win.k
                y: parent.height * 0.58 + 110 * win.k; height: parent.height - y - 250 * win.k
                backdrop: Qt.rgba(0.04, 0.045, 0.06, 0.9)
                showResults: false
            }
            Rectangle {  // what a phone's live player covers: its chat and buttons
                x: 18 * win.k; width: parent.width - 36 * win.k; y: parent.height - 230 * win.k; height: 210 * win.k
                color: "transparent"; radius: 12 * win.k; border.width: 2; border.color: Qt.rgba(1, 1, 1, 0.18)
                Text { anchors.centerIn: parent; text: "the phone app's chat and buttons cover this band"
                       color: "#8e959f"; font.family: Ui.font; font.pixelSize: 24 * win.k }
            }
        }
    }

    // ---------------------------------------------------------------- the legend, under the frame
    Rectangle {
        y: win.frameH; width: win.frameW; height: win.legendH; color: "#f3f3f0"
        Row {
            x: 18; anchors.verticalCenter: parent.verticalCenter; spacing: 22
            Text { text: "D113 MOCKUP"; color: "#222"; font.family: Ui.font; font.bold: true; font.pixelSize: 18; anchors.verticalCenter: parent.verticalCenter }
            Repeater {
                model: win.legend
                Row {
                    spacing: 7; anchors.verticalCenter: parent.verticalCenter
                    Rectangle { width: 16; height: 16; radius: 3; anchors.verticalCenter: parent.verticalCenter
                                color: modelData[0] === "real" ? "#1f9e5a" : modelData[0] === "mock" ? "#d98a00" : "#8a8f99" }
                    Text { text: (modelData[0] === "real" ? "REAL: " : modelData[0] === "mock" ? "NOT BUILT: " : "PLACEHOLDER: ") + modelData[1]
                           color: "#222"; font.family: Ui.font; font.pixelSize: 15; anchors.verticalCenter: parent.verticalCenter
                           width: Math.min(implicitWidth, (win.frameW - 200) / Math.max(1, win.legend.length) - 30); elide: Text.ElideRight }
                }
            }
        }
    }
}
"""


def legend_strip(img, legend, w, y, h=64):
    """The legend under a frame that QML didn't draw (the Short)."""
    p = QPainter(img)
    p.fillRect(0, y, w, h, QColor("#f3f3f0"))
    f = QFont(theme.font() if hasattr(theme, "font") else "monospace")
    f.setPixelSize(18)
    f.setBold(True)
    p.setFont(f)
    p.setPen(QColor("#222"))
    p.drawText(QRectF(18, y, 200, h), Qt.AlignVCenter, "D113 MOCKUP")
    x = 200
    f.setBold(False)
    f.setPixelSize(15)
    p.setFont(f)
    for kind, text in legend:
        p.fillRect(QRectF(x, y + h / 2 - 8, 16, 16), QColor({"real": "#1f9e5a", "mock": "#d98a00"}.get(kind, "#8a8f99")))
        label = {"real": "REAL: ", "mock": "NOT BUILT: "}.get(kind, "PLACEHOLDER: ") + text
        p.drawText(QRectF(x + 23, y, w - x - 30, h), Qt.AlignVCenter, label)
        x += 23 + p.fontMetrics().horizontalAdvance(label) + 24
    p.end()


def short_today(out, notes_at, work):
    """d1: the Short as render.py makes it: the placeholder camera framed 1080x1920, its tab strip
    (render.tab_ass) burned in by ffmpeg's ass filter, one frame at `notes_at` s."""
    import render
    tab, bars, _beats = qh.riff_tab()
    first = tab[0]["t"]
    notes = [{"t": round(n["t"] - first + 0.5, 4), "string": n["string"], "fret": n["fret"], "tech": n["tech"]} for n in tab]
    dur = bars[-1] - first + 4 * qh.BEAT
    script, rep = render.tab_ass(notes, [{"out": 0.0, "src": 0.0, "len": dur}], dur, f"{SONG} · {ARTIST}", "Main riff",
                                 size=(1080, 1920), loop=True, bar_s=4 * qh.BEAT)
    ass = work / "short.ass"
    ass.write_text(script)
    cam = work / "cam-vertical.png"
    frame = work / "short.png"
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-loop", "1", "-i", str(cam), "-vf",
                    f"ass=filename={ass}", "-ss", f"{notes_at:.2f}", "-frames:v", "1", "-update", "1", str(frame)],
                   check=True, cwd=work)
    img = QImage(str(frame)).convertToFormat(QImage.Format_RGB32)
    full = QImage(1080, 1920 + 64, QImage.Format_RGB32)
    full.fill(QColor("black"))
    p = QPainter(full)
    p.drawImage(0, 0, img)
    p.end()
    legend_strip(full, LEGENDS["d1-short-today"], 1080, 1920)
    full.save(str(out))
    return rep


def contact_sheet(paths, out):
    """All five frames on one sheet, the 16:9 ones in a 2x2-ish grid, the 9:16 ones beside them."""
    imgs = [QImage(str(p)) for p in paths]
    h16 = 540
    tiles = []
    for im in imgs:
        s = (h16 if im.width() > im.height() else 2 * h16 + 20) / im.height()
        tiles.append(im.scaled(int(im.width() * s), int(im.height() * s), Qt.KeepAspectRatio, Qt.SmoothTransformation))
    wide = [t for t, im in zip(tiles, imgs) if im.width() > im.height()]
    tall = [t for t, im in zip(tiles, imgs) if im.width() <= im.height()]
    W = 2 * max(t.width() for t in wide) + 60 + sum(t.width() + 20 for t in tall)
    H = max(2 * h16 + 20, max(t.height() for t in tall)) + 40
    sheet = QImage(W, H + 0 * (len(wide) > 4), QImage.Format_RGB32)
    sheet.fill(QColor("#262626"))
    p = QPainter(sheet)
    cw = max(t.width() for t in wide)
    cells = [(20, 20), (40 + cw, 20), (20, 40 + h16), (40 + cw, 40 + h16)]
    for t, (x, y) in zip(wide, cells):
        p.drawImage(x, y, t)
    x = 2 * cw + 60
    for t in tall:
        p.drawImage(x, 20, t)
        x += t.width() + 20
    p.end()
    sheet.save(str(out))


def main(argv):
    out = Path(argv[0]) if argv else Path("/tmp/d113/mockups")
    out.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="d113-mock-"))
    app = QGuiApplication(sys.argv[:1])
    feed, hw, _calls, section = qh.world(source="file")
    section["name"] = f"{SONG}: main riff"
    hw.refresh()
    rig = app.rig = FakeRig()  # kept alive with the app
    engine = QQmlApplicationEngine()
    ctx = engine.rootContext()
    ctx.setContextProperty("live", feed)
    ctx.setContextProperty("highway", hw)
    ctx.setContextProperty("rig", rig)
    errors = []
    engine.warnings.connect(lambda ws: errors.extend(w.toString() for w in ws))
    engine.loadData(SCENE.encode(), QUrl.fromLocalFile(str(QML / "D113Mockup.qml")))
    if not engine.rootObjects():
        sys.exit("\n".join(errors) or "the mockup didn't load")
    win = engine.rootObjects()[0]
    jp70 = guitars.get(guitars.REFERENCE)
    win.setProperty("look", jp70.get("look") or {})
    full = chain()
    win.setProperty("chain", full)
    win.setProperty("badgeChain", [e for e in full if e["role"] != "guitar"])
    win.setProperty("setlist", [list(s) for s in SETLIST])
    win.setProperty("song", {"name": SONG, "artist": ARTIST, "album": ALBUM})
    order = ["a-playing", "b-performance", "c-talking", "d2-vertical-live"]
    done = []

    def show(i):
        if i == len(order):
            return finish()
        name = order[i]
        w, h = SIZES[name]
        win.setProperty("frameW", w)
        win.setProperty("frameH", h)
        win.setProperty("legend", [list(x) for x in LEGENDS[name]])
        win.setProperty("scene", name)
        win.setWidth(w)
        win.setHeight(h + 64)
        feed.seek(section["first_note"] + AT_S, running=False)
        QTimer.singleShot(1400, lambda: grab(i, name))

    def grab(i, name):
        p = out / f"{name}.png"
        win.grabWindow().save(str(p))
        done.append(p)
        show(i + 1)

    def finish():
        win.setProperty("frameW", 1080)
        win.setProperty("frameH", 1920)
        win.setProperty("legend", [])
        win.setProperty("scene", "cam")
        win.setWidth(1080)
        win.setHeight(1920 + 64)

        def snap():
            win.grabWindow().copy(0, 0, 1080, 1920).save(str(work / "cam-vertical.png"))
            rep = short_today(out / "d1-short-today.png", 6.2, work)
            paths = [out / f"{n}.png" for n in ("a-playing", "b-performance", "c-talking", "d1-short-today", "d2-vertical-live")]
            contact_sheet(paths, out / "contact-sheet.png")
            print(json.dumps({"out": str(out), "files": [str(p) for p in paths] + [str(out / "contact-sheet.png")],
                              "short_tab": {k: rep[k] for k in ("events", "px_per_s", "strings")},
                              "qml_warnings": errors[:20]}, indent=1))
            app.exit(0)
        QTimer.singleShot(800, snap)

    QTimer.singleShot(300, lambda: show(0))
    app.exec()


if __name__ == "__main__":
    main(sys.argv[1:])
