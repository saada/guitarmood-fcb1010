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
def positions(midi):
    """Every (string index 0 = low B, fret) that plays a note."""
    return [(s, midi - open_) for s, open_ in enumerate(TUNING) if 0 <= midi - open_ <= FRETS]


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


def _shapes(midis, keep=24):
    """Ways to fret one attack (distinct strings), cheapest first."""
    out = [()]
    for m in midis:
        out = [s + (p,) for s in out for p in positions(m) if all(p[0] != q[0] for q in s)]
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


def fingering(notes):
    """A string and fret per note, keeping the hand in position: a Viterbi path over each attack's
    shapes, its cost the shapes' stretch plus how far the hand moves. The hand covers WIDE frets, so
    a note inside them costs no move, and an open string leaves the hand where it is.
    -> [(string 1-7 where 1 is high E, fret) or None (out of range, or past CHORD_MAX)] per note."""
    groups = []
    for g in attacks(notes):
        g = sorted(g, key=lambda i: -notes[i][3])[:CHORD_MAX]
        g = sorted(set(g), key=lambda i: notes[i][2])
        while g and not _shapes([notes[i][2] for i in g]):  # unplayable together: drop the quietest
            g.remove(min(g, key=lambda i: notes[i][3]))
        groups.append((g, _shapes([notes[i][2] for i in g]) if g else [()]))
    if not groups:
        return []
    cost = [_shape_cost(s) for s in groups[0][1]]
    hands = [_place(None, _reach(s)) for s in groups[0][1]]  # the index finger's fret (None: not placed yet)
    back = []
    for k in range(1, len(groups)):
        new, ptr, new_hands = [], [], []
        for s in groups[k][1]:
            reach = _reach(s)
            best, arg, at = None, 0, None
            for j, c in enumerate(cost):
                p = _place(hands[j], reach)
                move = 0.0 if p is None or hands[j] is None else abs(p - hands[j])
                v = c + move + (1.0 if move > 0 else 0.0)  # a shift costs its frets and a little more
                if best is None or v < best:
                    best, arg, at = v, j, p
            new.append(best + _shape_cost(s))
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
    for (g, shapes), j in zip(groups, pick):
        if not g:
            continue
        for i, (s, f) in zip(g, shapes[j]):
            out[i] = (len(TUNING) - s, f)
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


def section_notes(section, song_id=None, lead=0.0, part="all"):
    """The Section's notes (first_note - lead .. end) with their fingering, or None if the song isn't
    transcribed. part: "all", or "top" (the top line only, its own fingering).
    -> {"notes": [{"t", "d", "midi", "amp", "string", "fret"}], "from", "to"}."""
    song_id = song_id or song_of(section)
    n = cached(song_id)
    if n is None:
        return None
    a = float(section.get("first_note", section["cue"])) - lead
    b = float(section["end"])
    sel = [x for x in n["notes"] if a - 0.001 <= x[0] < b]
    g = ghosts(sel)
    sel = [x for i, x in enumerate(sel) if i not in g]
    if part == "top":
        sel = [sel[i] for i in sorted(top_line(sel))]
    fing = fingering(sel)
    return {"from": a, "to": b, "notes": [{"t": t, "d": d, "midi": m, "amp": amp,
                                            "string": f[0] if f else 0, "fret": f[1] if f else -1}
                                           for (t, d, m, amp), f in zip(sel, fing)]}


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
    print(__doc__.split("\n\n")[-1])
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
