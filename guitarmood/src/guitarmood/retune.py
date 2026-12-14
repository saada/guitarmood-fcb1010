"""Guitar tuning: the tuning the guitar is in, and TONE3000's input pitch shifter.

The TUNING buttons say what the guitar plugged in is tuned to (its profile's `tuning`: the
owner retunes the strings). They move no sound: the tuner, FILM IT's tuning check and the
buttons follow the profile, and nothing restarts.

The pitch shifter is separate and off unless something turns it on: tone.csv's `pitch_st`, in
semitones from whatever the guitar is in (a record tuned off standard, the `eb` tag, gets -1 as
opt-in). The `*` row's cell shifts the whole rig; when it isn't 0 the buttons show it with an
off button. The shifter adds 11-31 ms while it is on.

Applying a shift: the shifter is global in TONE3000 (an input stage before both chains), and no
Program Change touches it: rewriting the presets and reloading them left every instance at its
old pitch (D33). Each instance takes the value when it starts, from the preset the session starts
on, so GuitarMood restarts the rig (engine.Engine._retune) and then reads every instance's pitch
shifter back from the saved session.
"""

import base64
import csv
import io
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path

from .board import qr, t3k

NOTES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
FLATS = {"Db": "C#", "Eb": "D#", "Gb": "F#", "Ab": "G#", "Bb": "A#"}
STANDARD = (5, 5, 5, 4, 5)  # E A D G B E, each string's step up from the one below
CHOICES = (-2, -1, 0, 1, 2)  # the buttons, from the string count's own standard (seven: A..C#)
LOWEST, HIGHEST = -12, 12  # tone.csv's pitch_st range
# TONE3000 instance label in the Qtractor session -> its MIDI channel (qtractor_rig.T3K_CHANNEL).
INSTANCES = {"TONE3000 Heavy": qr.T3K_CHANNEL["heavy"], "TONE3000 Clean": qr.T3K_CHANNEL["clean"],
             "TONE3000 Harmony": qr.T3K_CHANNEL["harmony"]}


# ---------------------------------------------------------------- the guitar's own tuning
def pitch_class(note):
    return NOTES.index(FLATS.get(note, note))


def steps(strings):
    """Standard tuning's steps for `strings` strings (seven: 5 5 5 5 4 5, low B up)."""
    return ((5,) * max(0, strings - 6) + STANDARD)[-(strings - 1):] if strings > 1 else ()


def home(strings):
    """The low string's pitch class in plain standard: six E, seven B, eight F#."""
    return (40 - 5 * (strings - 6)) % 12


def strings_of(guitar):
    return int(guitar.get("strings") or len((guitar.get("tuning") or "").split()) or 7)


def standard(st, strings=7):
    """"C F A# D# G# C F": standard tuning `st` semitones from the string count's own."""
    pc = (home(strings) + st) % 12
    out = [NOTES[pc]]
    for step in steps(strings):
        pc = (pc + step) % 12
        out.append(NOTES[pc])
    return " ".join(out)


def offset(tuning, strings=None):
    """Semitones from the string count's own standard (-6..5), or None for a tuning that isn't
    standard (drop D and the like)."""
    names = (tuning or "").split()
    strings = strings or len(names)
    try:
        pcs = [pitch_class(n) for n in names]
    except ValueError:
        return None
    if len(pcs) != strings or any((b - a) % 12 != s for a, b, s in zip(pcs, pcs[1:], steps(strings))):
        return None
    return (pcs[0] - home(strings) + 6) % 12 - 6


def guitar_tuning(guitar):
    """What the TUNING buttons show for this guitar profile."""
    strings = strings_of(guitar)
    tuning = guitar.get("tuning") or standard(0, strings)
    st = offset(tuning, strings)
    name = f"{tuning.split()[0]} standard" if st is not None else tuning
    choices = [{"st": c, "note": NOTES[(home(strings) + c) % 12], "tuning": standard(c, strings),
                "name": f"{NOTES[(home(strings) + c) % 12]} standard"} for c in CHOICES]
    return {"st": st, "name": name, "tuning": tuning, "strings": strings, "choices": choices}


# ---------------------------------------------------------------- the pitch shifter
def name(st):
    """The rig's shift, for the status line."""
    return "no pitch shift" if not st else f"{st:+d} semitone{'' if abs(st) == 1 else 's'}"


def current(path=None):
    """The rig-wide tuning in tone.csv's `*` row, in semitones from the guitar's own (0 = none)."""
    v = t3k.tone_sheet(path)["star"].get("pitch_st")
    return round(v or 0)


def write_star(st, path=None):
    """Set the `*` row's pitch_st cell and leave every other byte of tone.csv as it was."""
    if not LOWEST <= st <= HIGHEST:
        raise ValueError(f"{st} semitones is outside {LOWEST}..{HIGHEST}")
    path = Path(path or t3k.TONE_CSV)
    lines = path.read_text().splitlines(keepends=True)
    header = [h.strip() for h in next(csv.reader([lines[0]]))]
    col = header.index("pitch_st")
    for i, line in enumerate(lines):
        cells = next(csv.reader([line]), [])
        if cells and cells[0].strip() == "*":
            cells += [""] * (len(header) - len(cells))
            cells[col] = str(st)
            out = io.StringIO()
            csv.writer(out, lineterminator=line[len(line.rstrip("\r\n")):]).writerow(cells)
            lines[i] = out.getvalue()
            t3k.atomic_write(path, "".join(lines).encode())
            return
    raise ValueError(f"{path.name} has no `*` row")


PITCH_PARAMS = ("pitchEnabled", "pitchSemitones")


def write_presets(folder=None, rigs=None):
    """Set the pitch shifter in every live preset to what rigs/ + tone.csv now resolve it to,
    and touch nothing else in them: a full rebuild (`tone3000.py build`, `tune --apply`) takes
    ~12 s and would also ship any rigs/ edit not built yet. -> how many files changed."""
    folder = Path(folder or t3k.PRESETS)
    changed = 0
    for rig in rigs or t3k.load_rigs():
        path = folder / f"{t3k.preset_id(rig['name'])}.t3kpreset"
        if not path.exists():
            continue
        want = t3k.preset_params(rig)
        node = t3k.load_t3kb(path.read_bytes())
        params = node.child("Params")
        have = {q.get("id"): q for q in params.children}
        dirty = False
        for k in PITCH_PARAMS:
            v = float(want.get(k, 0.0))
            if k not in have:
                params.children.append(t3k.Node("Param").set("id", k).set("value", v))
                dirty = True
            elif have[k].get("value") != v:
                have[k].set("value", v)
                dirty = True
        if dirty:
            t3k.atomic_write(path, t3k.dump_preset(node))
            changed += 1
    return changed


def set_tuning(st):
    """tone.csv + the presets. On a failure, tone.csv goes back and the presets with it."""
    before = t3k.TONE_CSV.read_bytes()
    write_star(st)
    try:
        return write_presets()
    except Exception:
        t3k.atomic_write(t3k.TONE_CSV, before)
        write_presets()
        raise


def instances(session):
    """{label: {"preset", "on", "st"}} for each TONE3000 instance in a saved Qtractor session
    (a path or parsed root): its loaded preset and its pitch shifter, from the plugin state."""
    root = ET.parse(session).getroot() if isinstance(session, (str, Path)) else session
    out = {}
    for p in root.iter("plugin"):
        label = p.findtext("label") or ""
        cfg = next((c for c in p.iter("config") if c.get("key") == "state"), None)
        if label not in INSTANCES or cfg is None or not (cfg.text or "").strip():
            continue
        state = t3k.load_t3kb(zlib.decompress(base64.b64decode(cfg.text)[4:]))  # qCompress: 4-byte length
        params = {q.get("id"): q.get("value") for q in state.child("PARAMETERS").children}
        out[label] = {"preset": state.get("activePresetName"), "on": bool(params.get("pitchEnabled")),
                      "st": round(params.get("pitchSemitones") or 0)}
    return out


def expected(preset, rigs=None):
    """(on, st) the pitch shifter should be at with this preset loaded, from rigs/ + tone.csv."""
    rig = next((r for r in rigs or t3k.load_rigs() if r["name"] == preset), None)
    if rig is None:
        return None
    params = t3k.preset_params(rig)
    on = bool(params.get("pitchEnabled"))
    return on, round(params.get("pitchSemitones") or 0) if on else 0


def mismatches(loaded, rigs=None):
    """The instances whose pitch shifter doesn't match their preset as rigs/ now builds it."""
    rigs = rigs or t3k.load_rigs()
    bad = []
    for label, got in loaded.items():
        want = expected(got["preset"], rigs)
        have = (got["on"], got["st"] if got["on"] else 0)
        if want is not None and have != want:
            bad.append(f"{label.removeprefix('TONE3000 ')} ({got['preset']}) at {have[1]:+d} st, wants {want[1]:+d}")
    return bad
