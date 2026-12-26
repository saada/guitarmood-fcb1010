# /// script
# requires-python = ">=3.10"
# ///
"""The pedalboard's knobs: one table, so the owner (GuitarMood's pedalboard) and an agent (Vibe,
this CLI) turn the same knob the same way.

A knob is a name the pedalboard shows ("delay.mix", "hicut.freq") over one rigs/tone.csv column.
Turning it writes that preset's cell, and nothing else in the file. Where the preset's verb_db
rescales the block (an always-on reverb, experiments D30), the cell is the one that resolves to
the value asked for, so the knob reads back what it was turned to.

  uv run knobs.py STEM                       every knob the preset has, with its value; * marks a
                                             knob off its default (the preset as shipped)
  uv run knobs.py STEM delay.db=-12 hicut.freq=6000
                                             turn knobs (tone.csv only; GuitarMood's pedalboard
                                             also makes the turn heard live, guitarmood turns.py)
  uv run knobs.py STEM --reset [KNOB ...]    put knobs back as shipped (all the preset's knobs if
                                             none is named)
  uv run knobs.py --list                     the knobs, their columns and ranges

STEM is a preset's file stem, name or PC (`tone3000.py tune` takes the same). The rig picks the
change up at its next build, or at once when the owner turns the same knob in GuitarMood.

A knob's default is the preset as shipped: what it reads with its tone.csv cell as committed at
HEAD of this checkout, the rest of tone.csv as it is now (experiments D92). tone.csv carries
voicing a reset must keep, so the default is never the raw JSON; the owner's turns live in the
working tree, so HEAD is what they turn back to. A reset writes HEAD's cell text back as it was
(or empties the cell where HEAD has none) and touches no other cell.
"""

import copy
import csv
import io
import json
import subprocess
import sys
from pathlib import Path

import tone3000 as t3k

# name: (tone.csv column, what it is, the pedalboard's step per wheel notch, how GuitarMood plays a
# turn: "reload" = the preset reloads with the block patched (D90), "cc" = a DAW stage's CC (no
# reload), None = at the next build only)
KNOBS = {
    # rigd's effects section (the preset's `fx`, D121): dB against the dry guitar
    "delay.db": ("delay_db", "the delay's first repeat, dB against the guitar", 0.5, "cc"),
    "delay.time": ("delay_ms", "the delay's time, ms (the left side's; the right keeps its ratio)", 5, "cc"),
    "delay.feedback": ("delay_fb", "the delay's repeats (0-0.95)", 0.02, "cc"),
    "reverb.db": ("reverb_db", "the reverb, dB against the guitar", 0.5, "cc"),
    "double.db": ("double_db", "the double (the second guitar), dB against the guitar", 0.5, "cc"),
    "mod.mix": ("mod_mix", "the chorus's (or flanger's) wet/dry (0-1)", 0.02, "cc"),
    "lead.db": ("lead_db", "LEAD's level lift, dB (SW8)", 0.25, "cc"),
    "lead.delay": ("lead_delay_db", "LEAD's own delay level, dB against the guitar", 0.5, "cc"),
    # a preset with its effects still inside TONE3000 (no `fx`: rigs/archive, older ones)
    "delay.mix": ("echo_mix", "the delay's wet/dry (0-1), D90", 0.01, "reload"),
    "delay2.mix": ("echo2_mix", "the DELAY pedal's wet/dry (0-1), D90", 0.01, "reload"),
    "room.mix": ("amb_mix", "the room's wet/dry (0-1), D30/D90", 0.01, "reload"),
    "hicut.freq": ("hicut_hz", "the High Cut's cutoff, Hz: a 24 dB/oct low-pass after everything, D91", 200, "cc"),
}
ROLE = {"echo_mix": "echo", "echo2_mix": "echo2", "amb_mix": "ambience"}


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
    if t3k.TONE_COLUMNS[col][5] in (t3k.DAW, t3k.FX):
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
    if role == t3k.FX:
        if knob == "lead.delay" and (rig.get("fx") or {}).get("lead", {}).get("delay", {}).get("db") is None:
            return None  # the lead's delay is the rhythm's: one knob, delay.db
        return t3k.fx_value(rig, field)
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


def _text(v):
    """A cell as written: a number as %g, text (a cell read back from git) as it was, None = empty."""
    return "" if v is None else v.strip() if isinstance(v, str) else f"{v:g}"


def write_cells(key, values, path=None):
    """Set cells of one tone.csv row (`key`, a preset stem): {column: number, cell text or None =
    empty}, and leave every other byte as it was. A preset with no row gets one at the end; a preset
    row left with every cell empty (tags too) is taken out, as if it had never been written."""
    path = Path(path or t3k.TONE_CSV)
    text = path.read_text()
    new = cells_text(text, key, values, path.name)
    if new != text:
        t3k.atomic_write(path, new.encode())


def cells_text(text, key, values, name="tone.csv"):
    """write_cells on a tone.csv's text: -> the text with those cells set (GuitarMood's A/B builds
    a sheet that is never written, D102)."""
    lines = text.splitlines(keepends=True)
    header = [h.strip() for h in next(csv.reader([lines[0]]))]
    for col in values:
        if col not in header:
            raise ValueError(f"{name} has no column {col}")
    i = next((n for n, line in enumerate(lines) if (c := next(csv.reader([line]), [])) and c[0].strip() == key), None)
    if i is None:
        if not any(_text(v) for v in values.values()):
            return text  # nothing to write and no row to write it in
        if lines and not lines[-1].endswith("\n"):
            lines[-1] += "\n"
        lines.append(f"{key}\n")
        i = len(lines) - 1
    line = lines[i]
    cells = next(csv.reader([line]), [])
    cells += [""] * (len(header) - len(cells))
    for col, v in values.items():
        cells[header.index(col)] = _text(v)
    if not key.startswith(("*", "@", "#")) and not any(c.strip() for c in cells[1:]):
        del lines[i]
    else:
        out = io.StringIO()
        csv.writer(out, lineterminator=line[len(line.rstrip("\r\n")):] or "\n").writerow(cells)
        lines[i] = out.getvalue()
    return "".join(lines)


def write_cell(key, col, v, path=None):
    """Set one tone.csv cell (row `key`, a preset stem) and leave every other byte as it was."""
    write_cells(key, {col: v}, path)


def read_cell(key, col, path=None):
    """One cell's text as written (None = empty, or no such row)."""
    path = Path(path or t3k.TONE_CSV)
    return rows(path.read_text()).get(key, {}).get(col)


def rows(text):
    """{row key: {column: cell text}} of a tone.csv's text, blank cells left out."""
    lines = list(csv.reader(text.splitlines()))
    header = [h.strip() for h in lines[0]] if lines else []
    out = {}
    for cells in lines[1:]:
        key = cells[0].strip() if cells else ""
        if key and not key.startswith("#"):
            out.setdefault(key, {c: t.strip() for c, t in zip(header[1:], cells[1:]) if t.strip()})
    return out


# ---------------------------------------------------------------- defaults: the preset as shipped
class NoHead(RuntimeError):
    """tone.csv isn't committed in a git checkout: there's no shipped value to go back to."""


def head_text(path=None):
    """tone.csv as committed at HEAD of the checkout it's in. NoHead if it isn't in one."""
    path = Path(path or t3k.TONE_CSV).resolve()
    try:
        top = subprocess.run(["git", "-C", str(path.parent), "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, check=True).stdout.strip()
        rel = path.relative_to(Path(top).resolve()).as_posix()
        r = subprocess.run(["git", "-C", top, "show", f"HEAD:{rel}"], capture_output=True, text=True)
    except (OSError, subprocess.CalledProcessError, ValueError):
        r = None
    if r is None or r.returncode:
        raise NoHead(f"{path.name} has no committed version to go back to (not in a git checkout?)")
    return r.stdout


def head_rows(path=None):
    """{row key: {column: cell text}} as committed at HEAD."""
    return rows(head_text(path))


def default(stem, knob, sheet=None, head=None):
    """What the knob reads as shipped: the preset with its cell as committed at HEAD, every other
    cell as it is now. None = the preset has no such knob."""
    sheet = sheet or t3k.tone_sheet()
    head = head_rows() if head is None else head
    col = column(knob)
    text = head.get(stem, {}).get(col)
    return value(resolve(stem, sheet, col, None if text is None else t3k.parse_number(text)), knob)


def defaults(stem, names=None, sheet=None, head=None):
    """{knob: its default} for `names` (every knob the preset has if None)."""
    sheet = sheet or t3k.tone_sheet()
    head = head_rows() if head is None else head
    names = names or list(KNOBS)
    return {k: d for k in names if (d := default(stem, k, sheet, head)) is not None}


def off(knob, v, d):
    """Is a knob reading `v` off its default `d`? (closer than a hundredth of a wheel notch = on it)"""
    return d is not None and v is not None and abs(v - d) > KNOBS[knob][2] / 100


def reset(stem, names=None):
    """Put knobs back as shipped: each one's tone.csv cell as committed at HEAD, as text, or empty
    where HEAD has none. `names` None = every knob the preset has. Only those cells change; on any
    failure tone.csv goes back byte for byte. -> the resolved rig."""
    sheet = t3k.tone_sheet()
    if sheet["errors"]:
        raise t3k.ToneError(sheet["errors"])
    rig = next((r for r in t3k.load_rigs(sheet) if t3k.rig_stem(r) == stem), None)
    if rig is None:
        raise ValueError(f"no preset {stem}")
    names = list(names) if names else list(knobs(rig))
    if missing := [k for k in names if value(rig, k) is None]:
        raise ValueError(f"{stem} has no {', '.join(missing)}")
    shipped = head_rows().get(stem, {})
    before = t3k.TONE_CSV.read_bytes()
    try:
        write_cells(stem, {column(k): shipped.get(column(k)) for k in names})
        return next(r for r in t3k.load_rigs() if t3k.rig_stem(r) == stem)
    except BaseException:
        t3k.atomic_write(t3k.TONE_CSV, before)
        raise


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
    stem = t3k.rig_stem(rig)
    try:
        d = defaults(stem)
    except NoHead as e:
        d = {}
        print(f"  ({e}: no defaults)")
    for k, v in knobs(rig).items():
        mark = f"  * shipped {d[k]:g}" if off(k, v, d.get(k)) else ""
        print(f"  {k:15} {v:g}{mark}")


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
    if "--reset" in argv[1:]:
        names = [a for a in argv[1:] if a != "--reset"]
        if bad := [a for a in names if a not in KNOBS]:
            sys.exit(f"{', '.join(bad)}: not a knob ({', '.join(KNOBS)})")
        if missing := [k for k in names if value(rig, k) is None]:
            sys.exit(f"{rig['name']} has no {', '.join(missing)}")
        print(f"{rig['name']} ({stem}, PC {rig['pc']})")
        before = knobs(rig)
        try:
            rig = reset(stem, names or None)
        except NoHead as e:
            sys.exit(str(e))
        for k in names or before:
            was, now = before[k], value(rig, k)
            print(f"  {k:15} {was:g} -> {now:g}" if off(k, was, now) else f"  {k:15} {now:g} (already as shipped)")
        return 0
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
