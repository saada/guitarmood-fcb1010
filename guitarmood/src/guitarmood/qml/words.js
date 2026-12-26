.pragma library
// The practice data's words (plan.py, pipeline.py, highway.py write them in capitals for the pedal and the phone) as the
// screen says them (D119): sentence case, and their " · " lists as separate parts to lay out.

const KEEP = [[/\bsection/g, "Section"], [/\bsections/g, "Sections"], [/\bbacking/g, "Backing"], [/\bshort\b/g, "Short"], [/\bstudio\b/g, "Studio"],
              [/\byoutube\b/g, "YouTube"], [/\bdb\b/g, "dB"], [/\bsw(\d)/g, "SW$1"]]

function say(t) {  // "FIND WEAK SPOTS" -> "Find weak spots"; what's already in mixed case stays as it is
    t = String(t || "")
    if (t !== t.toUpperCase()) return t
    t = t.toLowerCase()
    for (const [re, word] of KEEP) t = t.replace(re, word)
    return t.charAt(0).toUpperCase() + t.slice(1)
}
function parts(t) { return String(t || "").split(" · ").filter(x => x !== "" && x !== "whole" && x !== "whole Section") }
function minutes(m) { return m >= 90 ? (Math.round(m / 6) / 10) + " h" : Math.round(m || 0) + " min" }
function count(n, one, many) { return n + " " + (n === 1 ? one : many || one + "s") }
function clock(s) { s = Math.max(0, Math.round(s)); return Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0") }
