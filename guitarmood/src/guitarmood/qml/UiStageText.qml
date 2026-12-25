import QtQuick

// Stage type (D99, on the D93 primitives): a value the owner reads from 2 m with both hands on the
// guitar (the speed, the score, a switch's job). It's set at `max` (Ui.hero or Ui.stage) and shrinks
// to fit its width when the text is wider, down to `min`, where it elides. Give it a width (a
// Layout.fillWidth, an anchors pair or a width binding): its size comes from its width, never the
// other way round: in a Layout, give it `Layout.fillWidth` and a `Layout.preferredWidth` (its implicit
// width follows its size, which follows its width). No letterSpacing: the fit measures plain glyphs.
//
//   UiStageText { Layout.fillWidth: true; Layout.preferredWidth: 1; max: Ui.hero; text: "85 %" }
//   UiStageText { width: cell.width - 2 * Ui.gapS; text: "CHORUS"; tone: on ? "good" : "" ; dim: !on }
Text {
    id: t
    property int max: Ui.stage
    property int min: Ui.label
    property string tone: ""
    property bool dim: false  // an unlit switch: the label in the dim colour
    // hero values are meant to be large: up to 200 px on a 1440p screen, over the lint's 160 px rule
    property var audit: ["font-large"]

    font.family: Ui.font
    font.bold: true
    // the fitted size is set after the layout settles, not by a binding: the size changes the implicit
    // width, a Layout may answer with a new width at once, and a binding would see itself in that loop
    property int fitted: max
    property bool twoLines: false
    // `fitHeight`: its height is given (anchors, or a Layout's fillHeight with a preferredHeight), so the
    // size also keeps the line inside it (a footswitch's cell). `lines: 2` (with fitHeight): a long name may
    // break at a space onto a second line when that reads bigger ("Who's Crying Now" on a footswitch); the
    // split is the one with the shortest longer line, sized by its share of the glyphs
    property bool fitHeight: false
    property int lines: 1
    function refit() {
        const lo = Math.min(min, max)
        if (width <= 0) { fitted = max; twoLines = false; return }
        const line = ink.height / 100  // a line's height per px of size
        // the biggest size whose `n` lines stay inside `height`: a drawn line's height is a whole number of px, so a
        // size that only just fits on paper would lose its second line on screen (D119)
        const tall = n => { let px = Math.floor(height / (n * line)); while (px > 1 && n * Math.ceil(px * line + 0.01) > height) px--; return px }
        const top = fitHeight && height > 0 && line > 0 ? Math.max(lo, Math.min(max, tall(1))) : max
        const one = Ui.fitPx(ink.advanceWidth, width, top, lo)
        const words = String(text).split(" ")
        if (lines < 2 || !fitHeight || words.length < 2 || one >= top) { fitted = one; twoLines = false; return }
        const total = String(text).length
        let best = total
        for (let i = 1; i < words.length; i++) {
            const a = words.slice(0, i).join(" ").length, b = words.slice(i).join(" ").length
            best = Math.min(best, Math.max(a, b))
        }
        const two = Math.min(Ui.fitPx(ink.advanceWidth * best / total * 1.04, width, max, lo), tall(2))
        twoLines = two > one * 1.15
        fitted = twoLines ? two : one
    }
    wrapMode: twoLines ? Text.WordWrap : Text.NoWrap
    maximumLineCount: twoLines ? 2 : 1
    onWidthChanged: Qt.callLater(refit)
    onMaxChanged: Qt.callLater(refit)
    onMinChanged: Qt.callLater(refit)
    onHeightChanged: if (fitHeight) Qt.callLater(refit)
    Component.onCompleted: refit()
    font.pixelSize: fitted
    color: tone ? Ui.tone(tone) : dim ? Ui.c.dark_foreground : Ui.c.bright_foreground
    elide: Text.ElideRight
    verticalAlignment: Text.AlignVCenter

    TextMetrics {  // the text at 100 px: its width scales with the size, so one measure fits any width
        id: ink
        font.family: t.font.family
        font.bold: true
        font.pixelSize: 100
        text: t.text
        onMetricsChanged: Qt.callLater(t.refit)
    }
}
