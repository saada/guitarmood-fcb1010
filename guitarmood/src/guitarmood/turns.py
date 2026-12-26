"""A pedalboard knob turned live: the playing preset's setting, heard at once and kept.

The knobs themselves (which ones, their tone.csv columns and ranges, how a turn becomes a cell)
are the repo's `knobs.py`, which an agent also turns (`uv run knobs.py STEM delay.mix=0.12`), so the
owner and Vibe turn the same knobs the same way. This module makes a turn heard while the rig runs:

- A delay's or room's MIX (experiments D90). TONE3000's MIDI map and plugin parameters reach a
  block's power, never its mix, so the turn writes the tone.csv cell (knobs.turn), patches that
  block's mix in the live preset file and nothing else (as retune.py does), and the engine reloads
  the preset: its own Program Change re-reads the file, then the switches flipped since the load
  are pressed again, because a Program Change resets every block to the preset.
  A block the build moved to the DAW tails (D25, an always-on reverb over 1 s) is an empty insert
  in the preset: rigd sets that convolver's mix live instead (CC TAIL_MIX_CC + n on the instance's
  tail channel), with no reload. Under Qtractor it applies at the next start.
- The effects section's knobs (D121: the delay, reverb, double, chorus and LEAD of a preset with `fx`):
  its CCs on channel 12, kept in rigd's copy of the preset too (fx.set_messages), with no reload. Under
  Qtractor there is no effects section: they are kept in tone.csv only.
- The High Cut's FREQ (D91): a DAW stage after TONE3000, set by its CC (qtractor_rig.hicut_ccs),
  with no reload, on either host.

A MIX knob shows and sets the block's mix as TONE3000 plays it: (1 - mix) dry + mix wet, where the
wet is the generated echo or the reverb IR after TONE3000's normalisation.

A reset (experiments D92) puts knobs back as shipped: their tone.csv cells as committed at HEAD
(knobs.reset), heard the same way as a turn. Every turn and reset is a HISTORY entry ("knob",
history.py) that keeps the cells it changed, so an undo puts back those cells only, then plays them.
"""

import threading
import time
from pathlib import Path

from .board import fx, qr, t3k
import history  # noqa: E402 - the repo's, on the path board.py set up
import knobs as kb  # noqa: E402

# what HISTORY and the toasts call a knob
LABEL = {"delay.db": "Delay LEVEL", "delay.time": "Delay TIME", "delay.feedback": "Delay FDBK", "reverb.db": "Reverb LEVEL",
         "double.db": "Double LEVEL", "mod.mix": "Chorus MIX", "lead.db": "Lead LEVEL", "lead.delay": "Lead delay LEVEL",
         "delay.mix": "Delay MIX",
         "delay2.mix": "Delay 2 MIX", "room.mix": "Room MIX", "hicut.freq": "High Cut FREQ"}

MIX = {"echo": "delay.mix", "echo2": "delay2.mix", "ambience": "room.mix"}  # block role -> its MIX knob
SIDES = (("left", "ChainBlocks"), ("right", "RightChainBlocks"))


def how(knob):
    """How a turn of `knob` is heard live: "reload", "cc" or None (at the next build only)."""
    return kb.KNOBS[knob][3] if knob in kb.KNOBS else None


def spec(knob, v, dial=None):
    """What the pedalboard's QML Knob needs to turn `knob` (Pedalboard.qml): its value, range, a
    wheel notch's step, and how the dial shows it (0..10 = (v - lo) * dial)."""
    col, _, step, _ = kb.KNOBS[knob]
    unit, lo, hi = t3k.TONE_COLUMNS[col][1:4]
    return {"knob": knob, "v": float(v), "lo": lo, "hi": hi, "step": step,
            "dial": dial if dial is not None else 10 / (hi - lo), "unit": "%" if unit == "0-1" else "" if unit.startswith("0-") else unit,
            "how": how(knob)}  # "reload" keeps the value sooner once the wheel stops: it's heard only then


def say(knob, v):
    """A knob's value as the pedalboard reads it: 12%, 7 kHz, 380 ms."""
    if v is None:
        return "?"
    unit = t3k.TONE_COLUMNS[kb.column(knob)][1]
    if unit == "0-1":
        return f"{round(v * 100, 1):g}%"
    if unit == "Hz":
        return f"{round(v / 1000, 2):g} kHz" if v >= 1000 else f"{round(v):g} Hz"
    return f"{round(v, 2):g} {unit}" if unit in ("ms", "dB") else f"{round(v, 3):g}"


def record(stem, names, title, **extra):
    """Before tone.csv changes: a HISTORY entry ("knob") keeping the cells `names` will write, as
    text (None = empty), so an undo puts back exactly those. -> its id (None: not kept)."""
    path = str(Path(t3k.TONE_CSV).resolve())
    cells = [{"path": path, "row": stem, "col": kb.column(k), "text": kb.read_cell(stem, kb.column(k))} for k in names]
    return history.record("knob", title, [], cells=cells, stem=stem, knobs=list(names), **extra)


def set_knob(stem, knob, v):
    """tone.csv + the live preset for one knob turn -> (the resolved rig, [(side, index)] of its
    blocks moved to the DAW). On a failure tone.csv goes back as it was."""
    if how(knob) is None:
        raise ValueError(f"{knob} doesn't turn live")
    before = t3k.TONE_CSV.read_bytes()
    rig = kb.turn(stem, {knob: v})
    if how(knob) != "reload":
        return rig, []
    try:
        return rig, patch_preset(rig, knob)
    except Exception:
        t3k.atomic_write(t3k.TONE_CSV, before)
        raise


def reset_knobs(stem, names):
    """tone.csv + the live preset for a reset (knobs.reset: the cells as shipped) -> (the resolved
    rig, {knob: [(side, index)] of its blocks moved to the DAW}). On a failure tone.csv goes back."""
    before = t3k.TONE_CSV.read_bytes()
    rig = kb.reset(stem, names)
    try:
        return rig, {k: patch_preset(rig, k) if how(k) == "reload" else [] for k in names}
    except Exception:
        t3k.atomic_write(t3k.TONE_CSV, before)
        raise


def apply_knobs(stem, names):
    """The live preset for knobs whose cells are already written (an undo put them back): the rig
    as tone.csv resolves it now, its blocks patched -> (rig, {knob: moved})."""
    rig = next(r for r in t3k.load_rigs() if t3k.rig_stem(r) == stem)
    return rig, {k: patch_preset(rig, k) if how(k) == "reload" else [] for k in names}


_defaults_lock = threading.Lock()
_defaults = {"head": None, "head_t": 0.0, "head_key": None, "by": {}}


def defaults(stem, ttl=2.0):
    """{knob: its default} for the pedalboard (knobs.defaults), {} if tone.csv has no committed
    version. Cached against tone.csv's mtime, and HEAD is read again at most every `ttl` s, so the
    board can ask on every refresh."""
    path = Path(t3k.TONE_CSV)
    try:
        st = path.stat()
    except OSError:
        return {}
    with _defaults_lock:
        now = time.monotonic()
        c = _defaults
        if c["head_key"] != str(path) or now - c["head_t"] > ttl:
            try:
                head = kb.head_text(path)
            except kb.NoHead:
                head = None
            if head != c["head"] or c["head_key"] != str(path):
                c["by"] = {}
            c["head"], c["head_t"], c["head_key"] = head, now, str(path)
        if c["head"] is None:
            return {}
        key = (stem, st.st_mtime_ns, st.st_size)
        if key not in c["by"]:
            try:
                c["by"][key] = kb.defaults(stem, [k for k in kb.KNOBS if how(k)], head=kb.rows(c["head"]))
            except Exception:  # noqa: BLE001 - a broken tone.csv: no defaults, never a broken board
                c["by"][key] = {}
        return c["by"][key]


def mark_defaults(gear, stem):
    """Give each live knob on a pedal (gear.describe's) its default: spec.live.def (Pedalboard.qml's
    marker and reset)."""
    d = None
    for k in gear.get("knobs", []):
        if (live := k.get("live")) is not None:
            d = defaults(stem) if d is None else d
            if live["knob"] in d:
                live["def"] = d[live["knob"]]
    return gear


def patch_preset(rig, knob, folder=None):
    """Set the knob's blocks' mix in the live preset file to what the resolved `rig` plays.
    -> [(side, index)] of the blocks moved to the DAW (empty inserts there: their tails)."""
    path = Path(folder or t3k.PRESETS) / f"{t3k.preset_id(rig['name'])}.t3kpreset"
    node = t3k.load_t3kb(path.read_bytes())
    chains = {c.type: c for c in node.child("ChainSnapshot").children}
    moved, dirty = [], False
    for side, i, b in kb.targets(rig, knob):
        chain = chains.get(dict(SIDES)[side])
        blk = chain.children[i] if chain is not None and i < len(chain.children) else None
        if blk is None or blk.get("type") == "insert":
            moved.append((side, i))
            continue
        if blk.get("type") != "ir":
            raise ValueError(f"{path.name}: block {i} of the {side} chain is a {blk.get('type')}, not the {knob}")
        mix = float(b.get("mix", 1.0))
        if blk.get("mix") != mix:
            blk.set("mix", mix)
            dirty = True
    if dirty:
        t3k.atomic_write(path, t3k.dump_preset(node))
    return moved


def tail_messages(rig, knob, channel, tails=None):
    """rigd's live mix for the knob's blocks that run as DAW tails on instance `channel`:
    [("cc", tail channel, TAIL_MIX_CC + n, mix * 127)]. Matched by label among the preset's tails."""
    tails = qr.load_tail_map() if tails is None else tails
    inst = tails.get(channel)
    if not inst or channel not in qr.TAIL_CHANNELS:
        return []
    mine = inst["pcs"].get(str(rig["pc"]), inst["pcs"].get(rig["pc"], []))
    out = []
    for _, _, b in kb.targets(rig, knob):
        label = b.get("label", b.get("role"))
        hit = [n for n in mine if label in inst["convolvers"][n].get("labels", [])]
        n = hit[0] if hit else (mine[0] if len(mine) == 1 else None)
        if n is None or n >= qr.TAIL_MIX_CC:
            continue
        msg = ("cc", qr.TAIL_CHANNELS[channel], qr.TAIL_MIX_CC + n, max(0, min(127, round(float(b.get("mix", 0)) * 127))))
        if msg not in out:
            out.append(msg)
    return out


def is_fx(knob):
    return t3k.TONE_COLUMNS[kb.column(knob)][5] == t3k.FX


def fx_messages(rig, state):
    """Every effects knob of the preset as it is now, for a change that didn't name one (a word, an A/B)."""
    if not state or not rig.get("fx") or not qr.rig_host.RIGD:
        return []
    return [m for k in kb.KNOBS if is_fx(k) and kb.value(rig, k) is not None
            for m in fx.set_messages(rig["fx"], t3k.TONE_COLUMNS[kb.column(k)][7], state)]


def preview_messages(rig, knob, v, channel, rigd=None, tails=None, state=None):
    """What makes `v` heard while the knob is still turning (D97), with nothing written: the High
    Cut's CCs, or on rigd the tail mix CC of a moved reverb. [] for a block inside TONE3000, whose
    every value is a preset reload: it is heard once, at the release (set_knob). The release still
    commits the value as before (tone.csv, HISTORY, the live preset)."""
    if rig is None or how(knob) is None:
        return []
    v = kb.clamp(knob, v)
    if is_fx(knob):
        return fx.preview_messages(rig["fx"], t3k.TONE_COLUMNS[kb.column(knob)][7], v, state) if state and rig.get("fx") else []
    if how(knob) == "cc":
        if knob != "hicut.freq":
            return []
        return [("cc", 0, cc, x) for cc, x in qr.hicut_ccs(channel, rig["pc"], {rig["pc"]: v})]
    if not (qr.rig_host.RIGD if rigd is None else rigd):
        return []
    tails = qr.load_tail_map() if tails is None else tails
    inst = tails.get(channel)
    if not inst or channel not in qr.TAIL_CHANNELS:
        return []
    mine = inst["pcs"].get(str(rig["pc"]), inst["pcs"].get(rig["pc"], []))
    out = []
    for _, _, b in kb.targets(rig, knob):
        label = b.get("label", b.get("role"))
        hit = [n for n in mine if n < qr.TAIL_MIX_CC and label in inst["convolvers"][n].get("labels", [])]
        if not hit:
            return []  # this block plays inside TONE3000: no preview, the release reloads it
        msg = ("cc", qr.TAIL_CHANNELS[channel], qr.TAIL_MIX_CC + hit[0], max(0, min(127, round(v * 127))))
        if msg not in out:
            out.append(msg)
    return out


def cc_messages(rig, knob, channel, state=None):
    """A knob's CCs: the High Cut's for instance `channel` (MIDI ch 1, like the FCB's), or the effects
    section's (`state`: fx.Pedal.on, which scene plays)."""
    if is_fx(knob):
        return fx.set_messages(rig["fx"], t3k.TONE_COLUMNS[kb.column(knob)][7], state) if state and rig.get("fx") else []
    if knob != "hicut.freq":
        return []
    return [("cc", 0, cc, v) for cc, v in qr.hicut_ccs(channel, rig["pc"], {rig["pc"]: kb.value(rig, knob)})]
