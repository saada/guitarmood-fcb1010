.pragma library
// UiIcon's drawings (D119), on a 24 x 24 grid: s = stroked (2 px, round caps), f = filled. One weight for all of them.
// Loaded once for the whole app; a name that isn't here is a caller's own glyph (UiButton shows it as text).

function gear() {  // eight teeth, worked out once
    let d = ""
    const n = 8, R = 9.6, r = 7.1
    for (let i = 0; i < n; i++) {
        const a = i * 2 * Math.PI / n
        const pt = (rad, off) => (12 + rad * Math.cos(a + off)).toFixed(2) + " " + (12 + rad * Math.sin(a + off)).toFixed(2)
        d += (i ? "L" : "M") + pt(r, -0.27) + "L" + pt(R, -0.17) + "L" + pt(R, 0.17) + "L" + pt(r, 0.27)
    }
    return d + "Z" + circle(12, 12, 2.9)
}
function star() {
    let d = ""
    for (let i = 0; i < 10; i++) {
        const a = -Math.PI / 2 + i * Math.PI / 5, rad = i % 2 ? 4.1 : 9.4
        d += (i ? "L" : "M") + (12 + rad * Math.cos(a)).toFixed(2) + " " + (12.6 + rad * Math.sin(a)).toFixed(2)
    }
    return d + "Z"
}
function circle(x, y, r) {
    return "M" + (x - r) + " " + y + "a" + r + " " + r + " 0 1 0 " + 2 * r + " 0a" + r + " " + r + " 0 1 0 " + (-2 * r) + " 0Z"
}
const glass = circle(10.5, 10.5, 6.5) + "M15.4 15.4L20.5 20.5"

const paths = {
    "gear": { s: gear() },
    "search": { s: glass },
    "zoom-in": { s: glass + "M10.5 7.8V13.2M7.8 10.5H13.2" },
    "zoom-out": { s: glass + "M7.8 10.5H13.2" },
    "close": { s: "M5.5 5.5L18.5 18.5M18.5 5.5L5.5 18.5" },
    "check": { s: "M4 12.8L9.5 18.2L20 6.5" },
    "warn": { s: "M12 3.8L21.5 20H2.5ZM12 10V14M12 16.9V17" },
    "star": { f: star(), s: star() },
    "star-empty": { s: star() },
    "play": { f: "M7.5 5L19 12L7.5 19Z", s: "M7.5 5L19 12L7.5 19Z" },
    "pause": { f: "M6 5H10V19H6ZM14 5H18V19H14Z" },
    "stop": { f: "M6.5 6.5H17.5V17.5H6.5Z", s: "M6.5 6.5H17.5V17.5H6.5Z" },
    "record": { f: circle(12, 12, 7) },
    "restart": { s: "M19.5 13A7.6 7.6 0 1 1 17.2 6.6L19.8 9.2M19.8 4.2V9.2H14.8" },
    "back": { s: "M15 5L8 12L15 19" },
    "menu": { s: "M4 6.5H20M4 12H20M4 17.5H20" },
    "note": { s: "M9.2 17.5V5.8L19 3.8V15.5", f: circle(6.7, 17.6, 2.9) + circle(16.5, 15.6, 2.9) },
    "lock": { s: "M5.5 11H18.5V20.5H5.5ZM8.3 11V7.7A3.7 3.7 0 0 1 15.7 7.7V11M12 14.8V16.7" },
    "bolt": { f: "M13.5 3L5.5 13.4H11L10.3 21L18.5 10.4H13Z", s: "M13.5 3L5.5 13.4H11L10.3 21L18.5 10.4H13Z" },
    "trophy": { s: "M7 4H17V10A5 5 0 0 1 7 10ZM7 6H3.6V7.2A3.6 3.6 0 0 0 7.2 10.8M17 6H20.4V7.2A3.6 3.6 0 0 1 16.8 10.8M12 15V20M8 20.3H16" },
    "metronome": { s: "M9.2 3.8H14.8L18.8 20.2H5.2ZM6.5 15.2H17.5M12 15.2L18 6.8" },
    "camera": { s: "M3 8H7L9 5H15L17 8H21V19H3Z" + circle(12, 13.3, 3.4) },
    "guitar": { s: "M12.6 10.1C10.9 8.3 8.7 8.7 8.2 10.7C7.8 12.3 6.2 12 4.6 13.4C2.3 15.4 2.4 18.4 4 20C5.6 21.6 8.6 21.7 10.6 19.4C12 17.8 11.7 16.2 13.3 15.8C15.3 15.3 15.7 13.1 13.9 11.4M13.3 10.7L19.2 4.8M17.6 3.2L20.8 6.4", f: circle(8.8, 15.2, 1.5) },
    "pedal": { s: "M6 3H18V21H6Z" + circle(12, 15.6, 2.3), f: circle(9.4, 7.6, 1.5) + circle(14.6, 7.6, 1.5) },
    "mic": { s: "M12 3A3 3 0 0 1 15 6V11A3 3 0 0 1 9 11V6A3 3 0 0 1 12 3ZM5.8 11A6.2 6.2 0 0 0 18.2 11M12 17.3V21M8.5 21H15.5" },
    "flame": { s: "M12 2.8C12.8 6.6 18.2 8.7 18.2 14.4A6.2 6.2 0 0 1 5.8 14.4C5.8 11.8 7 10.2 8.3 8.7C8.7 10.4 9.5 11.1 10.4 11.3C11.4 8.8 10.7 5.6 12 2.8Z" },
    "arrow-left": { s: "M20 12H4.5M11 5.5L4.5 12L11 18.5" },
    "arrow-right": { s: "M4 12H19.5M13 5.5L19.5 12L13 18.5" },
    "arrow-up": { s: "M12 20V4.5M5.5 11L12 4.5L18.5 11" },
    "arrow-down": { s: "M12 4V19.5M5.5 13L12 19.5L18.5 13" },
    // more than the contract's list, for the shell
    "plus": { s: "M12 5V19M5 12H19" },
    "minus": { s: "M5 12H19" },
    "clock": { s: circle(12, 12, 8.5) + "M12 7.2V12L15.4 14" },
    "phone": { s: "M7 3H17V21H7ZM11 17.8H13" },
    "sliders": { s: "M6 4V9M6 14.4V20M12 4V12.2M12 17.6V20M18 4V5.6M18 11V20" + circle(6, 11.7, 2.4) + circle(12, 14.9, 2.4) + circle(18, 8.3, 2.4) }
}

// the glyphs older callers still pass: the same meaning, drawn
const glyphs = { "⌕": "search", "🔍": "search", "⚙": "gear", "✕": "close", "×": "close", "✓": "check", "⚠": "warn", "★": "star",
                 "☆": "star-empty", "▶": "play", "■": "stop", "●": "record", "↻": "restart", "◂": "back", "☰": "menu", "♪": "note",
                 "▲": "arrow-up", "▼": "arrow-down", "↑": "arrow-up", "↓": "arrow-down", "←": "arrow-left", "→": "arrow-right" }

function nameOf(icon) { return paths[icon] ? icon : glyphs[icon] || "" }
function line(name) { const p = paths[name]; return p && p.s ? p.s : "" }
function solid(name) { const p = paths[name]; return p && p.f ? p.f : "" }
