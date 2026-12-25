pragma Singleton
import QtQuick

// GuitarMood's responsive tokens (D93): one place that knows the window's size and turns it into
// breakpoints, a scale, type sizes, spacing, radii, the touch minimum and the theme. Every file in
// this folder sees it as `Ui` (qmldir), no import needed. README-UI.md shows how to use it.
//
// Main.qml binds `width` and `height` to the window's logical size (QT_SCALE_FACTOR is already
// folded in), so everything here follows a Hyprland retile live.
QtObject {
    id: ui

    // ---------------------------------------------------------------- the window (Main.qml binds these)
    property real width: 1280
    property real height: 800

    // ---------------------------------------------------------------- breakpoints
    // From width AND height: a 1920x540 strip is as cramped as a small tile, only the other way.
    //   xs  w < 760  or h < 460   a third or quarter tile: one column, the essentials
    //   s   w < 1100 or h < 620   half tiles (960x1080, 1920x540, 800x500, 1024x640)
    //   m   w < 1600 or h < 960   laptop and 1440x900
    //   l   w < 2400 or h < 1300  full 1080p
    //   xl  larger                1440p and up
    readonly property string size: width < 760 || height < 460 ? "xs"
                                 : width < 1100 || height < 620 ? "s"
                                 : width < 1600 || height < 960 ? "m"
                                 : width < 2400 || height < 1300 ? "l" : "xl"
    readonly property int level: ["xs", "s", "m", "l", "xl"].indexOf(size)  // compare: Ui.level >= 2 is "m or bigger"
    readonly property bool narrow: width < 760          // no room for two columns side by side
    readonly property bool short: height < 560          // no room for stacked rows: keep things on one line
    readonly property bool portrait: height > width * 1.05
    readonly property bool wide: width >= height * 1.45  // room for a side column (a setlist)

    // ---------------------------------------------------------------- scale
    // 1 at 1440x900. Small tiles don't shrink text below legibility (0.9 floor): they lay out
    // differently instead (the breakpoints). Big screens grow, capped at 1.6.
    readonly property real scale: Math.max(0.9, Math.min(1.6, Math.min(width / 1440, height / 900)))
    function px(base) { return Math.max(minFont, Math.round(base * scale)) }  // a font size from a 1440x900 size
    function dp(base) { return Math.round(base * scale) }                      // a length from a 1440x900 length

    // the compatibility alias: the old Main.qml `u` (an unmigrated panel still sizes in n * u)
    readonly property bool compact: width < 700 || height < 430
    readonly property bool legacyWide: !compact && width > height * 1.45
    readonly property real u: Math.min(1.6, compact ? Math.max(0.55, Math.min(width / 560, height / 380))
                                                    : Math.max(0.45, Math.min(width / (legacyWide ? 1760 : 1320), height / 820)))

    // ---------------------------------------------------------------- type scale (logical px)
    readonly property int minFont: 11       // the audit's floor (audit/lint.py MIN_FONT)
    readonly property int caption: px(12)   // timestamps, footnotes, key hints
    readonly property int label: px(13)     // CAPS labels and buttons (bold, letter-spaced)
    readonly property int body: px(14)      // running text
    readonly property int bodyLarge: px(16) // a card's second line, a chip's value
    readonly property int title: px(20)     // a modal's or card's title
    readonly property int headline: px(30)  // the bank's name
    readonly property int display: px(46)   // the playing sound
    // Stage type (D99): what the owner reads mid-song from 2 m, hands on the guitar. It follows the
    // window's height (and width, for a strip), not Ui.scale's 0.9-1.6 band: the audit's two-metre
    // view wants 96-200 px on a laptop at full screen. A text that must fit a box shrinks with
    // Ui.fitPx (never under the role below it), so a long name gets smaller, not cut.
    //   hero   one value per view: the speed, the score, the take countdown (128 px at 1280x800, 200 at 1440p)
    //   stage  the rest of the glance: switch jobs, clean x/3, the loop, the playing sound (60 px at 1280x800)
    readonly property int hero: Math.round(Math.max(56, Math.min(200, height * 0.16, width * 0.12)))
    readonly property int stage: Math.round(Math.max(28, Math.min(96, height * 0.075, width * 0.05)))
    // the biggest size up to `max` at which `text` (bold, in Ui.font) fits `room` px wide; never under `min`.
    // `ink` is a TextMetrics' advanceWidth for the text at 100 px (FitText.qml does this for you).
    function fitPx(ink100, room, max, min) {
        if (ink100 <= 0 || room <= 0) return max
        return Math.max(min, Math.min(max, Math.floor(100 * room / ink100)))
    }
    readonly property real tracking: Math.max(0.8, 1.5 * scale)  // letterSpacing for CAPS labels

    // ---------------------------------------------------------------- spacing, radius, lines
    readonly property int gapXs: dp(4)
    readonly property int gapS: dp(8)
    readonly property int gapM: dp(12)
    readonly property int gapL: dp(18)
    readonly property int gapXl: dp(24)
    readonly property int margin: level <= 0 ? dp(10) : level === 1 ? dp(14) : dp(22)  // a page's edge
    readonly property int radiusS: dp(6)
    readonly property int radiusM: dp(10)
    readonly property int radiusL: dp(16)
    readonly property int line: Math.max(1, Math.round(scale))  // a border

    // ---------------------------------------------------------------- touch
    readonly property int minTouch: 28                          // the audit's floor (lint.MIN_TARGET)
    readonly property int touch: Math.max(minTouch, dp(32))     // a button's height
    readonly property int touchLarge: Math.max(36, dp(44))

    // ---------------------------------------------------------------- theme (theme.py: Omarchy, live)
    readonly property var c: typeof rig !== "undefined" && rig && rig.colors ? rig.colors : fallback
    readonly property string font: typeof rig !== "undefined" && rig && rig.font ? rig.font : "monospace"
    readonly property var fallback: ({  // Tokyo Night (theme.FALLBACK), for a harness without `rig`
        accent: "#7aa2f7", background: "#1a1b26", dark_background: "#13141c", darker_background: "#0e0e14",
        lighter_background: "#24283b", selection: "#292e42", muted: "#414868", foreground: "#a9b1d6",
        dark_foreground: "#565f89", light_foreground: "#b4bee6", bright_foreground: "#c0caf5",
        red: "#f7768e", yellow: "#e0af68", orange: "#eb927b", green: "#9ece6a", cyan: "#449dab",
        blue: "#7aa2f7", magenta: "#ad8ee6", bright_cyan: "#0db9d7", bright_green: "#b9f27c",
        bright_magenta: "#bb9af7", bright_yellow: "#ff9e64", bright_red: "#ff7a93" })
    // a tone name to a colour: "accent", "good", "warn", "bad", "info", "magic", any palette key, or a
    // "#rrggbb" colour as it is (a fixed hue, e.g. SHORTS' colour-blind-safe weak-spot scale)
    function tone(name) {
        const map = { good: c.green, warn: c.yellow, bad: c.red, info: c.cyan, magic: c.magenta, neutral: c.foreground }
        return map[name] || c[name] || (String(name).charAt(0) === "#" ? name : c.accent)
    }
    // an older all-caps label ("OPEN THE DOCTOR", "TO PLAY") as a sentence: "Open the doctor"; names keep their capitals
    function calm(text) {
        const t = String(text || "")
        if (!/[A-Z]{2}/.test(t) || /[a-z]/.test(t)) return t
        return (t.charAt(0) + t.slice(1).toLowerCase()).replace(/\b(fcb1010|midi|usb|exp|sw\d+|cpu|studio|youtube)\b/gi,
                w => w.toLowerCase() === "studio" ? "Studio" : w.toLowerCase() === "youtube" ? "YouTube" : w.toUpperCase())
    }
    // the text colour that reads best on a solid fill of `hue` (a primary button): the palette's darkest or its brightest
    function onHue(hue) {
        const lum = k => {
            const f = v => v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4)
            return 0.2126 * f(k.r) + 0.7152 * f(k.g) + 0.0722 * f(k.b)
        }
        const ratio = (a, b) => (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05)
        const h = lum(Qt.color(hue)), lo = Qt.color(c.darker_background), hi = Qt.color(c.bright_foreground)
        return ratio(h, lum(lo)) >= ratio(h, lum(hi)) ? lo : hi
    }
}
