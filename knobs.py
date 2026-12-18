# /// script
# requires-python = ">=3.10"
# ///
"""The pedalboard's knobs: one table, so the owner (GuitarMood's pedalboard) and an agent (Vibe,
this CLI) turn the same knob the same way.

A knob is a name the pedalboard shows ("delay.mix", "hicut.freq") over one rigs/tone.csv column.
Turning it writes that preset's cell, and nothing else in the file. Where the preset's verb_db
rescales the block (an always-on reverb, experiments D30), the cell is the one that resolves to
the value asked for, so the knob reads back what it was turned to.

  uv run knobs.py STEM                       every knob the preset has, with its value
  uv run knobs.py STEM delay.mix=0.12 hicut.freq=6000
                                             turn knobs (tone.csv only; GuitarMood's pedalboard
                                             also makes the turn heard live, guitarmood turns.py)
  uv run knobs.py --list                     the knobs, their columns and ranges

STEM is a preset's file stem, name or PC (`tone3000.py tune` takes the same). The rig picks the
change up at its next build, or at once when the owner turns the same knob in GuitarMood.
"""

import copy
import csv
import io
import json
import sys
from pathlib import Path

import tone3000 as t3k

# name: (tone.csv column, what it is, the pedalboard's step per wheel notch, how GuitarMood plays a
# turn: "reload" = the preset reloads with the block patched (D90), "cc" = a DAW stage's CC (no
# reload), None = at the next build only)
KNOBS = {
    "delay.mix": ("echo_mix", "the delay's wet/dry (0-1), D90", 0.01, "reload"),
    "delay.time": ("echo_ms", "the delay's time, ms", 10, None),
    "delay.feedback": ("echo_fb", "the delay's repeats (0-0.8)", 0.02, None),
    "delay2.mix": ("echo2_mix", "the DELAY pedal's wet/dry (0-1), D90", 0.01, "reload"),
    "room.mix": ("amb_mix", "the room's wet/dry (0-1), D30/D90", 0.01, "reload"),
    "hicut.freq": ("hicut_hz", "the High Cut's cutoff, Hz: a 24 dB/oct low-pass after everything, D91", 200, "cc"),
}
ROLE = {"echo_mix": "echo", "echo_ms": "echo", "echo_fb": "echo", "echo2_mix": "echo2", "amb_mix": "ambience"}


def column(knob):
    if knob not in KNOBS:
        raise KeyError(f"no knob {knob!r}: {', '.join(KNOBS)}")
    return KNOBS[knob][0]


def lift(block):
    """The D41 level lift: an echo block that is a dry impulse, not a delay. No delay knobs."""
    return block.get("wet_db") is not None and block["wet_db"] <= -60


def adjustable(block):
    """Do the pedalboard's knobs drive this block? Delays (not the lift) and ambience IRs."""
    role, kind = block.get("role"), block.get("type")
    if role in ("echo", "echo2"):
        return kind == "echo" and not lift(block)
    return role == "ambience" and kind == "ir"


def targets(rig, knob):
    """[(side, index, block)]: the preset's blocks a knob's column sets, both lanes ([] for a DAW knob)."""
    col = column(knob)
    if t3k.TONE_COLUMNS[col][5] == t3k.DAW:
        return []
    hits = {id(b) for b in t3k.tone_targets(rig, col)}
    return [(side, i, b) for side in ("left", "right") for i, b in enumerate(rig.get(side, []))
            if id(b) in hits and adjustable(b)]


def value(rig, knob):
    """What the knob reads on a resolved preset: its first block's field (None = the preset hasn't one)."""
    col = column(knob)
    field, role = t3k.TONE_COLUMNS[col][7], t3k.TONE_COLUMNS[col][5]
    if role == t3k.DAW:
        return float(rig.get("daw", {}).get(field, t3k.DAW_DEFAULTS[field]))
    hit = targets(rig, knob)
    return float(hit[0][2].get(field, t3k.FIELD_DEFAULTS.get(field, 0))) if hit else None


def knobs(rig):
    """{knob: value} for every knob the preset has."""
    return {k: v for k in KNOBS if (v := value(rig, k)) is not None}


def clamp(knob, v):
    lo, hi = t3k.TONE_COLUMNS[column(knob)][2:4]
    return max(lo, min(hi, float(v)))


def resolve(stem, sheet, col, cell):
    """The preset resolved with its `col` cell at `cell` (None = empty)."""
    sheet = copy.deepcopy(sheet)
    row = sheet["rows"].setdefault(stem, {})
    if cell is None:
        row.pop(col, None)
    else:
        row[col] = cell
    raw = json.loads((t3k.RIGS / f"{stem}.json").read_text()) | {"_file": f"{stem}.json"}
    return t3k.apply_tone(raw, sheet)


def cell_for(stem, knob, v, sheet=None):
    """The tone.csv cell that makes the preset's knob read `v`. A plain block takes it as written;
    a mix that verb_db rescales (monotonically) is solved for."""
    sheet = sheet or t3k.tone_sheet()
    col = column(knob)
    v = round(clamp(knob, v), 4)
    got = lambda c: value(resolve(stem, sheet, col, c), knob)  # noqa: E731
    if got(v) is None:
        raise ValueError(f"{stem} has no {knob}")
    if abs(got(v) - v) < 1e-4 or not col.endswith("mix"):
        return v
    lo, hi = t3k.TONE_COLUMNS[col][2:4]
    a, b = lo, hi * 0.999  # verb_db can't rescale a mix of 1 (scale_mix)
    for _ in range(40):
        m = (a + b) / 2
        a, b = (m, b) if got(m) < v else (a, m)
    return round((a + b) / 2, 4)


def write_cell(key, col, v, path=None):
    """Set one tone.csv cell (row `key`, a preset stem) and leave every other byte as it was. A
    preset with no row gets one at the end."""
    path = Path(path or t3k.TONE_CSV)
    lines = path.read_text().splitlines(keepends=True)
    header = [h.strip() for h in next(csv.reader([lines[0]]))]
    if col not in header:
        raise ValueError(f"{path.name} has no column {col}")
    i = next((n for n, line in enumerate(lines) if (c := next(csv.reader([line]), [])) and c[0].strip() == key), None)
    if i is None:
        if lines and not lines[-1].endswith("\n"):
            lines[-1] += "\n"
        lines.append(f"{key}\n")
        i = len(lines) - 1
    line = lines[i]
    cells = next(csv.reader([line]), [])
    cells += [""] * (len(header) - len(cells))
    cells[header.index(col)] = "" if v is None else f"{v:g}"
    out = io.StringIO()
    csv.writer(out, lineterminator=line[len(line.rstrip("\r\n")):] or "\n").writerow(cells)
    lines[i] = out.getvalue()
    t3k.atomic_write(path, "".join(lines).encode())


def turn(stem, settings):
    """Turn knobs on one preset: {knob: value} -> the resolved rig. tone.csv only; on any failure
    it goes back byte for byte."""
    sheet = t3k.tone_sheet()
    if sheet["errors"]:
        raise t3k.ToneError(sheet["errors"])
    before = t3k.TONE_CSV.read_bytes()
    try:
        for knob, v in settings.items():
            write_cell(stem, column(knob), cell_for(stem, knob, v, sheet))
            sheet = t3k.tone_sheet()
        return next(r for r in t3k.load_rigs() if t3k.rig_stem(r) == stem)
    except BaseException:
        t3k.atomic_write(t3k.TONE_CSV, before)
        raise


def show(rig):
    for k, v in knobs(rig).items():
        print(f"  {k:15} {v:g}")


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    if argv[0] == "--list":
        for k, (col, what, step, live) in KNOBS.items():
            lo, hi = t3k.TONE_COLUMNS[col][2:4]
            print(f"  {k:15} {col:10} {lo:g}..{hi:g}  {what}")
        return 0
    rig = t3k.find_rig(t3k.load_rigs(), argv[0])
    stem = rig and t3k.rig_stem(rig)
    if not stem:
        sys.exit(f"no preset {argv[0]!r} with its own rigs/*.json (generated presets follow their source)")
    settings = {}
    for a in argv[1:]:
        k, sep, v = a.partition("=")
        if not sep or k not in KNOBS:
            sys.exit(f"{a!r}: want KNOB=VALUE, KNOB one of {', '.join(KNOBS)}")
        settings[k] = float(v)
    print(f"{rig['name']} ({stem}, PC {rig['pc']})")
    if settings:
        missing = [k for k in settings if value(rig, k) is None]
        if missing:
            sys.exit(f"{rig['name']} has no {', '.join(missing)}")
        before = knobs(rig)
        rig = turn(stem, settings)
        for k in settings:
            print(f"  {k:15} {before[k]:g} -> {value(rig, k):g}")
    else:
        show(rig)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
