"""The pedalboard's MIX knobs: the playing preset's delay and reverb wet/dry, live (experiments D90).

TONE3000's MIDI map and plugin parameters reach a block's power, never its mix, so a knob turn:
1. writes the preset's tone.csv cell (`echo_mix`, `echo2_mix`, `amb_mix`), so `tone3000.py build`,
   rigsim and the next rig start all agree with the knob. Where the preset's verb_db rescales the
   block (an always-on reverb, D30), the cell is the one that resolves to the knob's mix;
2. patches that block's mix in the live preset file, and nothing else in it (as retune.py does);
3. reloads the preset: its own Program Change re-reads the file (D90), then the toggles switched
   since it loaded are pressed again, because a Program Change resets every block to the preset;
4. a block the build moved to the DAW tails (D25, an always-on reverb over 1 s) is an empty insert
   in the preset: rigd sets that convolver's mix live instead (CC TAIL_MIX_CC + n on the
   instance's tail channel), with no reload. Under Qtractor it applies at the next start.

The knob shows and sets the block's mix as TONE3000 plays it: (1 - mix) dry + mix wet, where the
wet is the generated echo or the reverb IR after TONE3000's normalisation.
"""

import copy
import csv
import io
import json
from pathlib import Path

from .board import qr, t3k

COLUMN = {"echo": "echo_mix", "echo2": "echo2_mix", "ambience": "amb_mix"}  # role -> tone.csv column
STEP = 0.01  # the knob's step (a wheel notch), as a mix
SIDES = (("left", "ChainBlocks"), ("right", "RightChainBlocks"))


def adjustable(block):
    """Does a MIX knob drive this block? Delays (not the D41 level lift, a dry impulse) and
    ambience IRs: the blocks a tone.csv mix column sets."""
    role, kind = block.get("role"), block.get("type")
    if role in ("echo", "echo2"):
        return kind == "echo" and not (block.get("wet_db") is not None and block["wet_db"] <= -60)
    return role == "ambience" and kind == "ir"


def column(role):
    return COLUMN[role]


def targets(rig, role):
    """[(side, index, block)] of the preset's blocks a role's column sets, both lanes."""
    col = COLUMN[role]
    hits = {id(b) for b in t3k.tone_targets(rig, col)}
    return [(side, i, b) for side, _ in SIDES for i, b in enumerate(rig.get(side, [])) if id(b) in hits]


def _resolve(stem, sheet, col, cell):
    """The preset resolved with its `col` cell at `cell` (None = empty)."""
    sheet = copy.deepcopy(sheet)
    row = sheet["rows"].setdefault(stem, {})
    if cell is None:
        row.pop(col, None)
    else:
        row[col] = cell
    raw = json.loads((t3k.RIGS / f"{stem}.json").read_text()) | {"_file": f"{stem}.json"}
    return t3k.apply_tone(raw, sheet)


def built_mix(rig, role):
    """The mix the role's first block plays at in a resolved rig."""
    hit = targets(rig, role)
    return float(hit[0][2].get("mix", 1.0)) if hit else None


def cell_for(stem, role, mix, sheet=None):
    """The tone.csv cell that makes the preset's `role` block play at `mix`. A plain block takes it
    as written; an always-on reverb that verb_db rescales (monotonically) is solved for."""
    sheet = sheet or t3k.tone_sheet()
    col = COLUMN[role]
    _, _, lo, hi = t3k.TONE_COLUMNS[col][:4]
    got = lambda c: built_mix(_resolve(stem, sheet, col, c), role)  # noqa: E731
    if abs(got(mix) - mix) < 1e-4:
        return round(mix, 4)
    a, b = lo, hi * 0.999  # verb_db can't rescale a mix of 1 (scale_mix)
    for _ in range(40):
        m = (a + b) / 2
        a, b = (m, b) if got(m) < mix else (a, m)
    return round((a + b) / 2, 4)


def write_cell(key, col, value, path=None):
    """Set one tone.csv cell (row `key`, a preset stem) and leave every other byte as it was. A
    preset with no row gets one at the end."""
    path = Path(path or t3k.TONE_CSV)
    text = path.read_text()
    lines = text.splitlines(keepends=True)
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
    cells[header.index(col)] = "" if value is None else f"{value:g}"
    out = io.StringIO()
    csv.writer(out, lineterminator=line[len(line.rstrip("\r\n")):] or "\n").writerow(cells)
    lines[i] = out.getvalue()
    t3k.atomic_write(path, "".join(lines).encode())


def patch_preset(rig, role, folder=None):
    """Set the role's blocks' mix in the live preset file to what the resolved `rig` plays.
    -> [(side, index)] of the blocks moved to the DAW (empty inserts there: their tails)."""
    path = Path(folder or t3k.PRESETS) / f"{t3k.preset_id(rig['name'])}.t3kpreset"
    node = t3k.load_t3kb(path.read_bytes())
    chains = {c.type: c for c in node.child("ChainSnapshot").children}
    moved, dirty = [], False
    for side, i, b in targets(rig, role):
        chain = chains.get(dict(SIDES)[side])
        blk = chain.children[i] if chain is not None and i < len(chain.children) else None
        if blk is None or blk.get("type") == "insert":
            moved.append((side, i))
            continue
        if blk.get("type") != "ir":
            raise ValueError(f"{path.name}: block {i} of the {side} chain is a {blk.get('type')}, not the {role}")
        mix = float(b.get("mix", 1.0))
        if blk.get("mix") != mix:
            blk.set("mix", mix)
            dirty = True
    if dirty:
        t3k.atomic_write(path, t3k.dump_preset(node))
    return moved


def tail_messages(rig, role, channel, tails=None):
    """rigd's live mix for the role's blocks that run as DAW tails on instance `channel`:
    [("cc", tail channel, TAIL_MIX_CC + n, mix * 127)]. Matched by label among the preset's tails."""
    tails = qr.load_tail_map() if tails is None else tails
    inst = tails.get(channel)
    if not inst or channel not in qr.TAIL_CHANNELS:
        return []
    mine = inst["pcs"].get(str(rig["pc"]), inst["pcs"].get(rig["pc"], []))
    out = []
    for _, _, b in targets(rig, role):
        label = b.get("label", b.get("role"))
        hit = [n for n in mine if label in inst["convolvers"][n].get("labels", [])]
        n = hit[0] if hit else (mine[0] if len(mine) == 1 else None)
        if n is None or n >= qr.TAIL_MIX_CC:
            continue
        msg = ("cc", qr.TAIL_CHANNELS[channel], qr.TAIL_MIX_CC + n, max(0, min(127, round(float(b.get("mix", 0)) * 127))))
        if msg not in out:
            out.append(msg)
    return out


def set_mix(stem, role, mix):
    """tone.csv + the live preset for one knob turn -> (the resolved rig, [(side, index)] moved to
    the DAW). On a failure tone.csv goes back as it was."""
    if role not in COLUMN:
        raise ValueError(f"no MIX knob on a {role}")
    col = COLUMN[role]
    _, _, lo, hi = t3k.TONE_COLUMNS[col][:4]
    mix = max(lo, min(hi, round(float(mix), 4)))
    sheet = t3k.tone_sheet()
    if sheet["errors"]:
        raise t3k.ToneError(sheet["errors"])
    before = t3k.TONE_CSV.read_bytes()
    cell = cell_for(stem, role, mix, sheet)
    write_cell(stem, col, cell)
    try:
        rig = next(r for r in t3k.load_rigs() if t3k.rig_stem(r) == stem)
        return rig, patch_preset(rig, role)
    except Exception:
        t3k.atomic_write(t3k.TONE_CSV, before)
        raise
