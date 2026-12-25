# /// script
# requires-python = ">=3.10,<3.12"
# dependencies = ["basic-pitch[onnx]==0.4.0", "numpy<2", "setuptools<81", "soundfile"]
# ///
"""Notes: what the record's guitar plays, for GuitarMood's NOTES view (experiments D61).

A song's Demucs guitar stem is transcribed once by basic-pitch (Spotify's polyphonic note model, on
TensorFlow CPU here: ~20 s for a whole song, model load included) with the settings D61 chose, and cached beside
the stems as notes.json, on the Record's own clock (the stem's 25 ms encoder delay taken off, D60).
Each note then gets a suggested string and fret on the owner's seven-string (B E A D G B E): a
fingering that keeps the hand in one position, a suggestion and not the record's tab.

D61 (no tab exists for these records, so agreement, not truth): against the onsets coach.py scores
against, basic-pitch's notes are 78 % precise and find 79 % of them, on the same pitch class at 81 %
of the matches; drawn as chroma they match the stem at 0.62 (coach's single pitch per onset: 0.54,
wrong alignment: 0.39).

  uv run notes.py transcribe SONG_ID     (again with --again)
  uv run notes.py show SECTION_ID [--top] the Section as ASCII tab (--top: its top line only)
  uv run notes.py tracks FILE              a Guitar Pro / MusicXML file's tracks (D107: tabs.py)
  uv run notes.py import SONG_ID FILE [--track N]   the real tab, laid on the record (D107)
"""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import studio  # noqa: E402
import tabs  # noqa: E402

SETTINGS = {"onset_threshold": 0.45, "frame_threshold": 0.3, "minimum_note_length": 40,  # D61 "loose"
            "minimum_frequency": 58.0, "maximum_frequency": 1400.0}
VERSION = 1  # bump when SETTINGS or the cache's shape change: old caches are made again
TUNING = (35, 40, 45, 50, 55, 59, 64)  # B1 E2 A2 D3 G3 B3 E4: string 7 (low B) .. string 1 (high E)
FRETS = 24
CHORD_GAP = 0.03  # s: notes starting this close are one attack (a chord)
CHORD_MAX = 4     # the loudest notes of an attack that get a fret (the rest stay in the roll)
WIDE = 4          # frets a hand spans without stretching
SR = 22050
PARTIALS = (12, 19, 24, 28, 31, 36)  # semitones over a note where its harmonics sit
GHOST_RATIO = 0.5   # (D61: synthetic passages, mean note F1 0.678 -> 0.692; 0.6+ costs open chords) a note at a partial of a louder sounding note, under this share of its level, is that note's harmonic


def ghosts(notes, ratio=GHOST_RATIO, partials=PARTIALS, gap=CHORD_GAP):
    """Indices of notes that are another note's harmonics: they start while a note PARTIALS below them
    sounds (started up to `gap` after it at most), at under `ratio` of its level. Distortion makes
    basic-pitch hear a riff note's 2nd-5th harmonics as quiet notes of their own (D61)."""
    order = sorted(range(len(notes)), key=lambda i: notes[i][0])
    out = set()
    for k, i in enumerate(order):
        t, _, m, a = notes[i][:4]
        for j in order[:k + 1][::-1][:40] + order[k + 1:k + 6]:
            if j == i:
                continue
            tj, dj, mj, aj = notes[j][:4]
            if tj > t + gap or tj + dj < t:
                continue
            if m - mj in partials and a < ratio * aj:
                out.add(i)
                break
    return out


def cache_path(song_id):
    return studio.stems_dir(song_id) / "notes.json"


def cached(song_id):
    """The song's notes if transcribed (with this VERSION), else None."""
    try:
        n = json.loads(cache_path(song_id).read_text())
    except (OSError, ValueError):
        return None
    return n if n.get("version") == VERSION else None


def transcribe(song_id, again=False, progress=lambda text: None):
    """basic-pitch over the song's guitar stem. -> the cache dict."""
    if not again:
        n = cached(song_id)
        if n:
            return n
    stem = studio.stems_dir(song_id) / "guitar.flac"
    if not stem.is_file():
        raise FileNotFoundError(f"{song_id} has no guitar stem yet (its Backing makes it)")
    from basic_pitch import ICASSP_2022_MODEL_PATH
    from basic_pitch.inference import Model, predict
    lag = float(studio.stem_lag(song_id))
    progress("transcribing")
    t0 = time.monotonic()
    with tempfile.TemporaryDirectory() as tmp:  # basic-pitch reads WAV most reliably
        wav = Path(tmp) / "guitar.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-i", str(stem), "-ac", "1", "-ar", str(SR), str(wav)], check=True)
        _, _, events = predict(str(wav), Model(ICASSP_2022_MODEL_PATH), **SETTINGS)
    notes = sorted([round(float(s) - lag, 4), round(float(e) - float(s), 4), int(m), round(float(a), 3)]
                   for s, e, m, a, *_ in events)
    out = {"version": VERSION, "song": song_id, "settings": SETTINGS, "stem_lag": lag, "made": time.time(),
           "seconds": round(time.monotonic() - t0, 1), "notes": [n for n in notes if n[0] + n[1] > 0]}
    p = cache_path(song_id)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(out))
    os.replace(tmp, p)
    return out


# ---------------------------------------------------------------- fingering
def positions(midi, tuning=None):
    """Every (string index 0 = the lowest string, fret) that plays a note (on TUNING, low to high)."""
    return [(s, midi - open_) for s, open_ in enumerate(tuning or TUNING) if 0 <= midi - open_ <= FRETS]


def _reach(shape):
    """Where the index finger may sit to fret a shape without moving: (lowest, highest) fret, or
    None for open strings only. A hand covers WIDE frets (index at p: p .. p + WIDE - 1)."""
    fretted = [f for _, f in shape if f > 0]
    if not fretted:
        return None
    lo, hi = max(1, max(fretted) - WIDE + 1), min(fretted)
    return (min(lo, hi), hi)  # wider than a hand: a stretch (_shape_cost), index on the lowest fret


def _place(p, reach):
    """The index finger's new fret from p, moving as little as the shape needs."""
    if reach is None:
        return p
    if p is None:
        return max(reach[0], reach[1] - 1)
    return min(max(p, reach[0]), reach[1])


def _shape_cost(shape):
    """A chord's own cost: its stretch, and a little for playing high up the neck."""
    frets = [f for _, f in shape]
    fretted = [f for f in frets if f > 0]
    span = max(fretted) - min(fretted) if fretted else 0
    return max(0, span - WIDE) * 3.0 + 0.4 * span + 0.03 * (sum(fretted) / len(fretted) if fretted else 0)


def _shapes(midis, keep=24, choices=None, tuning=None):
    """Ways to fret one attack (distinct strings), cheapest first. choices: per note, the positions it
    may take (a pinned note: its own one), else every position that plays it."""
    out = [()]
    for k, m in enumerate(midis):
        opts = choices[k] if choices is not None and choices[k] is not None else positions(m, tuning)
        out = [s + (p,) for s in out for p in opts if all(p[0] != q[0] for q in s)]
        if not out:
            return []
        out = sorted(out, key=_shape_cost)[:keep * 4]
    return sorted(out, key=_shape_cost)[:keep]


def attacks(notes, gap=CHORD_GAP):
    """Notes ([t, d, midi, amp]) grouped by attack: [[index, ...], ...] in time order."""
    order = sorted(range(len(notes)), key=lambda i: notes[i][0])
    out = []
    for i in order:
        if out and notes[i][0] - notes[out[-1][0]][0] <= gap:
            out[-1].append(i)
        else:
            out.append([i])
    return out


PREFER = 8.0  # what playing a note off the string it was asked on costs (a real tab moved to another tuning)


def fingering(notes, fixed=None, tuning=None, prefer=None):
    """A string and fret per note, keeping the hand in position: a Viterbi path over each attack's
    shapes, its cost the shapes' stretch plus how far the hand moves. The hand covers WIDE frets, so
    a note inside them costs no move, and an open string leaves the hand where it is.
    fixed: {note index: (string 1-7, fret)} the owner set by hand (notes.corrections.json): those
    notes keep their place, and the notes around them are fingered to fit.
    tuning: the strings low to high (default TUNING, the owner's seven-string); prefer: per note, the
    string (1 = the highest) it should stay on if it can (PREFER a note it moves).
    -> [(string 1-7 where 1 is high E, fret) or None (out of range, or past CHORD_MAX)] per note."""
    fixed = fixed or {}
    tuning = tuple(tuning or TUNING)
    n_str = len(tuning)

    def pinned(i):
        return [(n_str - fixed[i][0], fixed[i][1])] if i in fixed else None

    def own_cost(g, shape):
        c = _shape_cost(shape)
        if prefer is not None:
            c += sum(PREFER for i, (s, _) in zip(g, shape) if prefer[i] and n_str - s != prefer[i])
        return c
    groups = []
    for g in attacks(notes):
        g = sorted(g, key=lambda i: (i not in fixed, -notes[i][3]))[:CHORD_MAX]  # a pinned note always gets its fret
        g = sorted(set(g), key=lambda i: notes[i][2])
        while g and not _shapes([notes[i][2] for i in g], choices=[pinned(i) for i in g], tuning=tuning):  # unplayable together:
            g.remove(min(g, key=lambda i: (i in fixed, notes[i][3])))  # drop the quietest (a pinned one last)
        shapes = _shapes([notes[i][2] for i in g], keep=48 if prefer else 24, choices=[pinned(i) for i in g], tuning=tuning) if g else [()]
        groups.append((g, shapes, [own_cost(g, s) for s in shapes]))
    if not groups:
        return []
    cost = list(groups[0][2])
    hands = [_place(None, _reach(s)) for s in groups[0][1]]  # the index finger's fret (None: not placed yet)
    back = []
    for k in range(1, len(groups)):
        new, ptr, new_hands = [], [], []
        for s, sc in zip(groups[k][1], groups[k][2]):
            reach = _reach(s)
            best, arg, at = None, 0, None
            for j, c in enumerate(cost):
                p = _place(hands[j], reach)
                move = 0.0 if p is None or hands[j] is None else abs(p - hands[j])
                v = c + move + (1.0 if move > 0 else 0.0)  # a shift costs its frets and a little more
                if best is None or v < best:
                    best, arg, at = v, j, p
            new.append(best + sc)
            ptr.append(arg)
            new_hands.append(at)
        cost, hands = new, new_hands
        back.append(ptr)
    j = min(range(len(cost)), key=cost.__getitem__)
    pick = [0] * len(groups)
    pick[-1] = j
    for k in range(len(groups) - 1, 0, -1):
        j = back[k - 1][j]
        pick[k - 1] = j
    out = [None] * len(notes)
    for (g, shapes, _), j in zip(groups, pick):
        if not g:
            continue
        for i, (s, f) in zip(g, shapes[j]):
            out[i] = (n_str - s, f)
    return out


def top_line(notes, above=2, gap=CHORD_GAP):
    """Indices of the notes on the top line (the "skyline"): a note is under it when a note more than
    `above` semitones higher is ringing as it starts. The stem holds every guitar, and under a
    solo that's the rhythm part."""
    order = sorted(range(len(notes)), key=lambda i: notes[i][0])
    keep = []
    for k, i in enumerate(order):
        t, _, m = notes[i][:3]
        under = False
        for j in order[max(0, k - 40):k + 6]:
            if j == i:
                continue
            tj, dj, mj = notes[j][:3]
            if mj > m + above and tj <= t + gap and tj + dj > t:
                under = True
                break
        if not under:
            keep.append(i)
    # where the line rests, the part under it comes to the top: drop what sits an octave or more
    # under the line's median over the 3 s around it
    out = []
    for i in keep:
        t, m = notes[i][0], notes[i][2]
        near = sorted(notes[j][2] for j in keep if abs(notes[j][0] - t) <= 1.5)
        if m >= near[len(near) // 2] - 12:
            out.append(i)
    return out


def song_of(section):
    """The studio song a Section is cut from: its song_id, else its Record's file name."""
    return section.get("song_id") or Path(section["record"]).stem


def rig_shift():
    """The rig's pitch shift now, in semitones, or None when nobody knows (the CLI, tests). GuitarMood
    replaces this with the live one (app.py), so the suggested frets are the ones that sound right on the
    rig as it's set (experiments D115)."""
    return None


def fitting_mode(plan, shift):
    """How a tab is fingered for a rig shifted `shift` semitones: "recorded" (the record's shapes) when that's
    exactly the shift those shapes need, "mine" (B E A D G B E at the record's pitch) with no shift, None
    when neither sounds right (or the shift isn't known)."""
    if shift is None:
        return None
    if shift and shift == plan.get("shift") and not plan.get("retune"):
        return "recorded"
    return "mine" if not shift else None


def section_notes(section, song_id=None, lead=0.0, part="all", corrections=None, mode=None):
    """The Section's notes (first_note - lead .. end) with their fingering and the owner's corrections
    (notes.corrections.json: they win), or None if the song has neither a tab nor a transcription.
    A real tab (tabs.py: imported from a Guitar Pro or MusicXML file, D107) wins over the AUTO guess.
    part: "all", or "top" (an AUTO guess's top line only, its own fingering; notes the owner touched stay).
    mode: "recorded" (the record's tuning and shapes) or "mine" (fingered on the owner's seven-string);
    default: the Section's "tab_mode" (GIG's), the song's choice (tabs.settings), else "recorded" for a real
    tab, and for AUTO what fits the rig's pitch shift (fitting_mode, D115), "mine" when that's unknown.
    -> {"notes": [{"id", "t", "d", "midi" (the record's pitch), "amp", "string" (1 = high E .. 7 = low B,
    the owner's string), "fret", "tech", "techs", "edited", "added", ...}], "from", "to", "source": "file"|"auto",
    "mode", "tuning" (the record's: tabs.song_tuning), "plan" (tabs.as_recorded), "score" (the drawn bars,
    a real tab's only: an AUTO one is drawn on the beat grid by the caller)}.
    Each note's "di" is the pitch the owner's guitar makes at its string and fret (B E A D G B E, the plan's
    retune in "recorded" mode): "midi" minus the plan's shift as recorded, "midi" itself in "mine"."""
    sn = _section_notes(section, song_id, lead, part, corrections, mode)
    if sn is not None:
        tuned = list(tabs.OWNER)
        if sn["mode"] == "recorded":
            for st, _, to in (sn.get("plan") or {}).get("retune", []):
                tuned[st - 1] = to
        for x in sn["notes"]:
            s_ = x.get("string")
            x["di"] = tuned[s_ - 1] + x["fret"] if s_ and 1 <= s_ <= len(tuned) and x.get("fret") is not None else None
    return sn


def _section_notes(section, song_id, lead, part, corrections, mode):
    song_id = song_id or song_of(section)
    tab = tabs.load(song_id)
    st = tabs.settings(song_id)
    tun = tabs.song_tuning(song_id, tab)
    plan = tabs.as_recorded(tun["strings"]) or {"offset": 0, "shift": 0, "retune": [], "unused": []}
    shift = section.get("pitch_st")
    mode = mode or section.get("tab_mode") or st.get("mode") or (
        "recorded" if tab else fitting_mode(plan, rig_shift() if shift is None else int(shift)) or "mine")
    a = float(section.get("first_note", section["cue"])) - lead
    b = float(section["end"])
    c = load_corrections(song_id) if corrections is None else corrections
    if tab is not None:
        return _file_notes(tab, a, b, c, mode, tun, plan)
    n = cached(song_id)
    if n is None:
        return None
    sel = [x for x in n["notes"] if a - 0.001 <= x[0] < b]
    ids = [note_id(x[0], x[2]) for x in sel]
    edits = resolve(c, sel)
    g = ghosts(sel)
    rows = []  # (t, d, midi, amp, id, edit, added)
    for i, (x, nid) in enumerate(zip(sel, ids)):
        e = edits.get(nid)
        if e is not None and e.get("del"):
            continue
        if i in g and e is None:
            continue
        t, d, m, amp = x[:4]
        if e is not None and e.get("string"):
            m = edit_midi(e)
        rows.append((t, d, m, amp, nid, e, False))
    for x in c.get("added") or []:
        if a - 0.001 <= x["t"] < b:
            rows.append((x["t"], x["d"], edit_midi(x), 0.6, x["id"], x, True))
    rows.sort(key=lambda r: (r[0], r[2]))
    if part == "top":
        top = set(top_line([list(r[:4]) for r in rows]))
        rows = [r for i, r in enumerate(rows) if i in top or r[5] is not None]
    # the record's own tuning, high string first: only a known one (an assumed E standard isn't the record's),
    # and only if it can sound every note heard (a note under its low string says the tuning is wrong)
    lowest = min(tun["strings"]) if tun["strings"] else 0
    if (mode == "recorded" and tun["strings"] != list(tabs.OWNER) and tun.get("source") != "assumed"
            and sum(r[2] < lowest for r in rows) <= 0.02 * len(rows)):
        shown = list(tun["strings"])
        k = plan["offset"]
    else:
        mode, shown, k = "mine", list(tabs.OWNER), 0
    low_high = tuple(reversed(shown))
    fixed = {}
    for i, r in enumerate(rows):
        e = r[5]
        if e is not None and e.get("string"):
            s_on = int(e["string"]) - k
            if 1 <= s_on <= len(shown) and shown[s_on - 1] + int(e["fret"]) == r[2]:
                fixed[i] = (s_on, int(e["fret"]))  # set on this tuning: it keeps its place
    fing = fingering([list(r[:4]) for r in rows], fixed, tuning=low_high)
    return {"from": a, "to": b, "source": "auto", "mode": mode, "tuning": tun, "plan": plan, "shown": shown, "first": k + 1,
            "score": None,
            "notes": [{"id": nid, "t": t, "d": d, "midi": m, "amp": amp,
                       "string": f[0] + k if f else 0, "fret": f[1] if f else -1,
                       "tech": (e or {}).get("tech", ""), "techs": [(e or {}).get("tech")] if (e or {}).get("tech") else [],
                       "edited": e is not None, "added": added}
                      for (t, d, m, amp, nid, e, added), f in zip(rows, fing)]}


def edit_midi(e):
    """The pitch an edit (or an added note) asks for: its own midi when it was made on another tuning,
    else its string and fret on the owner's seven-string."""
    if e.get("midi") is not None:
        return int(e["midi"])
    return midi_at(e["string"], e["fret"])


def _file_notes(tab, a, b, c, mode, tun, plan):
    """section_notes for a real tab: its notes in [a, b) on the record's clock, the owner's edits on top."""
    sc = tabs.section_score(a, b, tab, mode=mode, fingering=_finger_high_first)
    edits = c.get("edits") or {}
    k = sc["offset"]
    shown = sc["tuning"]
    keep, by_id = [], {}
    for x in sc["notes"]:
        if not a - 0.001 <= x["t"] < b:
            continue
        e = edits.get(x["id"])
        if e is not None and e.get("del"):
            continue
        x = {**x, "amp": 0.8, "edited": e is not None, "added": False}
        if e is not None and e.get("string"):
            m = edit_midi(e)
            s_on = int(e["string"]) - k
            if 1 <= s_on <= len(shown) and shown[s_on - 1] + int(e["fret"]) == m:
                x["string"], x["fret"] = int(e["string"]), int(e["fret"])
            else:
                pos = [(i + 1 + k, m - o) for i, o in enumerate(shown) if 0 <= m - o <= FRETS]
                x["string"], x["fret"] = min(pos, key=lambda q: abs(q[0] - x["string"])) if pos else (0, -1)
            x["midi"] = m
        if e is not None and "tech" in e:
            x["tech"] = e["tech"]
            x["techs"] = [e["tech"]] if e["tech"] else []
        keep.append(x)
        by_id[x["id"]] = x
    for x in c.get("added") or []:
        if a - 0.001 <= x["t"] < b:
            m = edit_midi(x)
            keep.append({"id": x["id"], "t": x["t"], "d": x["d"], "midi": m, "amp": 0.6, "string": int(x["string"]),
                         "fret": int(x["fret"]), "tech": x.get("tech", ""), "techs": [x["tech"]] if x.get("tech") else [],
                         "edited": True, "added": True})
    keep.sort(key=lambda x: (x["t"], -x["string"]))
    # the drawn bars follow the edits: a moved note shows its new fret, a deleted one goes, an added one joins its beat
    for bar in sc["bars"]:
        for beat in bar["beats"]:
            ns = []
            for n in beat["notes"]:
                if n["id"] in by_id:
                    x = by_id[n["id"]]
                    n = {**n, "s": x["string"], "f": x["fret"], "edited": x["edited"]}
                    if x["edited"] and "tech" in (edits.get(n["id"]) or {}):
                        n["techs"] = list(x["techs"])
                elif (edits.get(n["id"]) or {}).get("del"):
                    continue
                ns.append(n)
            beat["notes"] = ns
            beat["rest"] = beat["rest"] and not ns
    for x in keep:
        if not x["added"]:
            continue
        bar = next((bb for bb in sc["bars"] if bb["t0"] - 1e-3 <= x["t"] < bb["t1"]), None)
        if bar is None:
            continue
        beat = min(bar["beats"], key=lambda bt: abs(bt["t"] - x["t"]), default=None)
        n = {"id": x["id"], "s": x["string"], "rs": x["string"] - k, "f": x["fret"], "tie": False, "techs": x["techs"],
             "bend": 0.0, "midi": x["midi"], "edited": True, "added": True}
        if beat is not None and abs(beat["t"] - x["t"]) <= 0.06:
            beat["notes"] = [m for m in beat["notes"] if m["s"] != n["s"]] + [n]
            beat["rest"] = False
        else:
            span = (bar["t1"] - bar["t0"]) or 1.0
            xf = (x["t"] - bar["t0"]) / span
            bar["beats"].append({"x": round(xf, 5), "q": xf * 4, "t": x["t"], "value": 16, "dots": 0, "tup": 0, "rest": False,
                                 "grace": False, "voice": 2, "techs": [], "notes": [n], "nb": 0, "g": -1, "bl": 0, "br": 0})
            bar["beats"].sort(key=lambda bt: bt["x"])
    return {"from": a, "to": b, "source": "file", "mode": sc["mode"], "tuning": tun, "plan": plan, "shown": shown,
            "first": k + 1, "notes": keep,
            "score": {"bars": sc["bars"], "strings": sc["strings"], "labels": sc["labels"], "first": k + 1},
            "file": tab.get("file", ""), "track_name": tab.get("track_name", ""),
            "align": {key: (tab.get("align") or {}).get(key) for key in ("offset", "scale", "error_ms", "found", "method")}}


def _finger_high_first(rows, tuning_high_first, prefer):
    """fingering() on a tuning given high string first, prefer as string numbers (1 = high)."""
    return fingering(rows, tuning=tuple(reversed(tuning_high_first)), prefer=prefer)


# ---------------------------------------------------------------- the owner's corrections (Live Tab, Phase 1)
# notes.corrections.json beside notes.json: what the owner changed on the tab. A re-transcription
# never touches it, and an edit finds its note again by pitch within MATCH_S of its old time.
CORRECTIONS_VERSION = 1
MATCH_S = 0.02
TECHS = ("", "h", "p", "b", "b½", "b1½", "r", "/", "\\", "~", "pm")  # hammer, pull, bend 1/½/1½ steps, release, slides, vibrato, palm mute


def corrections_path(song_id):
    return studio.stems_dir(song_id) / "notes.corrections.json"


def load_corrections(song_id):
    try:
        c = json.loads(corrections_path(song_id).read_text())
    except (OSError, ValueError):
        return {"v": CORRECTIONS_VERSION, "edits": {}, "added": [], "verified": []}
    return {"v": CORRECTIONS_VERSION, "edits": c.get("edits") or {}, "added": c.get("added") or [],
            "verified": c.get("verified") or []}


def save_corrections(song_id, c):
    p = corrections_path(song_id)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(c, indent=1))
    os.replace(tmp, p)
    return p


def note_id(t, midi):
    """A model note's name in the corrections: its time to the ms and its pitch."""
    return f"{float(t):.3f}:{int(midi)}"


def midi_at(string, fret):
    """The note string (1 = high E .. 7 = low B) plays at fret."""
    return TUNING[len(TUNING) - int(string)] + int(fret)


def resolve(c, model):
    """The corrections' edits keyed by the ids of these model notes ([t, d, midi, amp]): exact, else the
    same pitch within MATCH_S (the model's times moved, as a re-transcription may)."""
    edits = c.get("edits") or {}
    out = {}
    if not edits:
        return out
    by_pitch = {}
    for x in model:
        by_pitch.setdefault(int(x[2]), []).append(float(x[0]))
    for k, e in edits.items():
        t, m = k.split(":")
        t, m = float(t), int(m)
        near = [u for u in by_pitch.get(m, []) if abs(u - t) <= MATCH_S]
        if near:
            out[note_id(min(near, key=lambda u: abs(u - t)), m)] = e
    return out


def edit(c, nid, **change):
    """Change one tab note (model or added) in the corrections c, in place: string and fret together,
    tech, or delete=True. -> c."""
    if nid.startswith("a"):
        rows = c.setdefault("added", [])
        row = next((x for x in rows if x["id"] == nid), None)
        if row is None:
            raise KeyError(nid)
        if change.get("delete"):
            rows.remove(row)
            return c
        row.update({k: v for k, v in change.items() if k in ("string", "fret", "tech", "d", "midi")})
        return c
    e = dict(c.setdefault("edits", {}).get(nid) or {})
    if change.get("delete"):
        e = {"del": True}
    else:
        e.pop("del", None)
        e.update({k: v for k, v in change.items() if k in ("string", "fret", "tech", "midi")})
    c["edits"][nid] = e
    return c


def add(c, t, string, fret, d=0.25, tech="", midi=None):
    """A note the model missed (midi: its pitch, when it was set on a tuning other than the owner's). -> its id."""
    rows = c.setdefault("added", [])
    nid = f"a{float(t):.3f}:{int(string)}"
    rows[:] = [x for x in rows if x["id"] != nid]
    row = {"id": nid, "t": round(float(t), 3), "d": float(d), "string": int(string), "fret": int(fret), "tech": tech}
    if midi is not None:
        row["midi"] = int(midi)
    rows.append(row)
    rows.sort(key=lambda x: x["t"])
    return nid


def set_verified(c, bar_start, on=True):
    """Mark the bar starting at song time bar_start checked by ear (or not)."""
    key = round(float(bar_start), 2)
    v = [x for x in c.get("verified") or [] if abs(x - key) > 0.005]
    if on:
        v.append(key)
    c["verified"] = sorted(v)
    return c


def is_verified(c, bar_start):
    return any(abs(x - float(bar_start)) <= 0.005 for x in c.get("verified") or [])


# ---------------------------------------------------------------- the listen check
def synth(notes, a, b, sr=48000):
    """The tab's notes between song times a and b as a plucked string (Karplus-Strong), mono float32,
    so a corrected bar can be heard against the record's own guitar."""
    import numpy as np
    n = max(1, int((b - a) * sr))
    out = np.zeros(n + sr, dtype=np.float64)
    rng = np.random.default_rng(7)
    for x in notes:
        if not a - 0.001 <= x["t"] < b:
            continue
        f = 440.0 * 2 ** ((x["midi"] - 69) / 12)
        period = max(2, int(round(sr / f)))
        length = int(min(max(x["d"], 0.15), 2.0) * sr)
        buf = rng.uniform(-1, 1, period)
        y = np.empty(length)
        for i in range(0, length, period):  # each time round the string, it's averaged with itself: a pluck that dies away
            y[i:i + period] = buf[: min(period, length - i)]
            buf = 0.996 * 0.5 * (buf + np.roll(buf, -1))
        y *= np.linspace(1, 0, length) ** 0.5 * 0.3
        k = int((x["t"] - a) * sr)
        out[k:k + length] += y[: max(0, len(out) - k)]
    out = out[:n]
    peak = float(np.abs(out).max()) or 1.0
    return (out / peak * 0.5).astype(np.float32)


def ascii_tab(sn, per_line=48, step=0.125):
    names = ["e", "B", "G", "D", "A", "E", "B"]
    cols = int((sn["to"] - sn["from"]) / step) + 1
    grid = [["-"] * cols for _ in names]
    for x in sn["notes"]:
        if x["string"]:
            c = int((x["t"] - sn["from"]) / step)
            row = grid[x["string"] - 1]
            txt = str(x["fret"])
            for k, ch in enumerate(txt):
                if c + k < cols:
                    row[c + k] = ch
    out = []
    for a in range(0, cols, per_line):
        out += [f"{n}|{''.join(r[a:a + per_line])}|" for n, r in zip(names, grid)] + [""]
    return "\n".join(out)


def main(argv):
    args = argv[1:]
    if len(args) >= 2 and args[0] == "transcribe":
        n = transcribe(args[1], again="--again" in args, progress=lambda t: print(t, flush=True))
        print(f"{len(n['notes'])} notes in {n['seconds']} s -> {cache_path(args[1])}")
        return 0
    if len(args) in (2, 3) and args[0] == "show":
        import practice
        s = next((x for x in practice.library() if x["id"] == args[1]), None)
        if s is None:
            print(f"no Section {args[1]}", file=sys.stderr)
            return 1
        sn = section_notes(s, part="top" if "--top" in args else "all")
        if sn is None:
            print("not transcribed: uv run notes.py transcribe SONG_ID", file=sys.stderr)
            return 1
        print(ascii_tab(sn))
        return 0
    if args and args[0] in ("tracks", "import", "align") and len(args) >= 2:
        # tabs.py reads Guitar Pro through PyGuitarPro, in its own uv environment (not basic-pitch's)
        here = Path(__file__).resolve().parent
        return subprocess.run(["uv", "run", "--quiet", str(here / "tabs.py"), *args], cwd=here).returncode
    print(__doc__.split("\n\n")[-1])
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
