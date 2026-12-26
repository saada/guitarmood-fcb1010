# /// script
# requires-python = ">=3.10"
# ///
"""The effects section's presets, as data (experiments D120, D121): what a preset's `fx` object says,
and the MIDI that sets it live. rigd plays it (rig-host/src/fx.rs); this file only reads and writes it.

Names, CCs and ranges come from the one table rigd compiles, rig-host/src/fx/params.rs, so the two can't
drift apart. A preset's `fx` is two whole scenes: the rhythm, and the lead (the rhythm with `lead` laid
over it). SW8 picks the scene, SW9 switches delay.on, SW7 mod.on (rig.FX_SWITCHES); fcb_router.py turns
those presses into the absolute CCs below, on MIDI channel 12.

  uv run fx.py [STEM ...]     what each preset's effects are, rhythm and lead
"""

import functools
import re
import sys
from pathlib import Path

PARAMS_RS = Path(__file__).resolve().parent / "rig-host/src/fx/params.rs"
CHANNEL = 11              # MIDI channel 12, 0-based (rig-host/src/fx.rs)
CC_LEAD, CC_STORE, CC_FINE = 110, 118, 119
BLOCKS = ("level", "double", "mod", "delay", "reverb")
SWITCHES = {"lead": CC_LEAD, "delay": None, "mod": None}  # what the pedal switches; delay and mod: their .on CC


@functools.cache
def _rust():
    return PARAMS_RS.read_text()


@functools.cache
def choices():
    """{"MODES": [...], ...}: the names a choice parameter takes."""
    return {n: re.findall(r'"([^"]+)"', body) for n, body in re.findall(r"pub const (\w+): &\[&str\] = &\[(.*?)\];", _rust())}


@functools.cache
def params():
    """{name: {"cc", "kind": lin|log|switch|choice|ir, "min", "max", "default", "names"}}"""
    out = {}
    for name, cc, kind, arg, lo, hi, d in re.findall(
            r'"([a-z_.]+)"\s+(\d+) Kind::(\w+)(?:\((\w+)\))?, ([-\d.]+), ([-\d.]+), ([-\d.]+);', _rust()):
        out[name] = {"cc": int(cc), "kind": kind.lower(), "min": float(lo), "max": float(hi), "default": float(d),
                     "names": choices().get(arg, [])}
    return out


@functools.cache
def _characters():
    """{("mod.mode", "ce1"): {param: value}}: what a type or mode brings where the preset is silent."""
    ids = dict(re.findall(r'^\s+(\w+)\s+"([a-z_.]+)"\s+\d+ Kind', _rust(), re.M))
    body = _rust().split("fn character", 1)[1].split("fn overlay", 1)[0]
    num = lambda t: {"LC_OFF": 20.0, "HC_OFF": 20000.0}.get(t) if t.endswith("OFF") else float(t)  # noqa: E731
    out = {}
    for who, i, sets in re.findall(r"\((\w+), (\d+|_)\) => &\[(.*?)\],\n", body):
        key = "delay.type" if who == "DLY_TYPE" else "mod.mode"
        names = params()[key]["names"]
        out[key, names[0 if i == "_" else int(i)]] = {ids[p]: num(v) for p, v in re.findall(r"\((\w+), ([\w.]+)\)", sets)}
    sets = re.search(r"\n\s+_ => &\[(.*?)\],\n", body)
    out["mod.mode", "ce2"] = {ids[p]: num(v) for p, v in re.findall(r"\((\w+), ([\w.]+)\)", sets[1])}
    return out


def _lay(scene, obj, inherit):
    for block, v in obj.items():
        if block == "bpm":
            scene["bpm"] = v
        if block not in BLOCKS:
            continue
        if f"{block}.on" in params():
            scene[f"{block}.on"] = True
        for key in ("mode", "type"):
            name = f"{block}.{key}"
            if (name, v.get(key, scene.get(name))) in _characters():
                new = v.get(key, scene[name])
                if not inherit or new != scene[name]:
                    scene[name] = new
                    scene.update(_characters()[name, new])
        for k, x in v.items():
            if k == "time":
                scene["delay.time"] = list(x) if isinstance(x, list) else [x, x]
            else:
                scene[f"{block}.{k}"] = x


def scenes(fx):
    """(rhythm, lead): every parameter's value in each, as rigd resolves them (params.rs `scenes`).
    Choices are names, switches are bools, `delay.time` is a [left, right] pair (ms or a note value)."""
    base = {n: (p["names"][int(p["default"])] if p["kind"] == "choice" else bool(p["default"]) if p["kind"] == "switch"
                else None if p["kind"] == "ir" else p["default"]) for n, p in params().items()}
    base["delay.time"] = [base["delay.ms_l"], base["delay.ms_r"]]
    rhythm = dict(base)
    _lay(rhythm, fx, False)
    lead, over = dict(rhythm), fx.get("lead", {})
    for block, name in (("mod", "mod.mode"), ("delay", "delay.type")):
        if block in over and block not in fx:
            lead.update(_characters()[name, lead[name]])
    _lay(lead, over, True)
    return rhythm, lead


BEATS = {"1/32": .125, "1/16t": 1 / 6, "1/16": .25, "1/8t": 1 / 3, "1/16.": .375, "1/8": .5, "1/4t": 2 / 3, "1/8.": .75,
         "1/4": 1, "1/2t": 4 / 3, "1/4.": 1.5, "1/2": 2, "1/2.": 3, "1/1": 4}


def times_ms(scene):
    """The two sides' delay times in ms."""
    return [BEATS[t] * 60000 / scene["bpm"] if isinstance(t, str) else float(t) for t in scene["delay.time"]]


def validate(fx):
    """Mistakes in a preset's `fx` object, each naming its field (rigd checks it again: `rigd fx check`)."""
    errs = []
    for where, obj in (("fx", fx), ("fx.lead", fx.get("lead", {}))):
        for block, v in obj.items():
            if block in ("lead", "note") and where == "fx":
                continue
            if block == "bpm":
                v, block = {"": v}, "bpm"
            elif block not in BLOCKS or not isinstance(v, dict):
                errs.append(f"{where}.{block}: no such block ({', '.join(BLOCKS)}, bpm, lead, note)")
                continue
            for k, x in v.items():
                name = f"{block}.{k}".rstrip(".")
                if name == "delay.time":
                    for t in x if isinstance(x, list) else [x]:
                        if not (t in BEATS if isinstance(t, str) else 20 <= t <= 2700):
                            errs.append(f"{where}.delay.time {t!r}: ms in 20..2700 or a note value ({', '.join(BEATS)})")
                    continue
                p = params().get(name)
                if p is None:
                    errs.append(f"{where}.{name}: no such parameter")
                elif p["kind"] == "choice" and x not in p["names"]:
                    errs.append(f"{where}.{name} {x!r}: one of {', '.join(p['names'])}")
                elif p["kind"] == "switch" and not isinstance(x, bool):
                    errs.append(f"{where}.{name}: true or false")
                elif p["kind"] == "ir" and not (isinstance(x, dict) and (x.get("file") or x.get("tone_id") and x.get("model_id"))):
                    errs.append(f"{where}.{name}: {{tone_id, model_id}} or {{file}}")
                elif p["kind"] in ("lin", "log") and not (isinstance(x, (int, float)) and p["min"] <= x <= p["max"]):
                    errs.append(f"{where}.{name} = {x!r}: outside {p['min']:g}..{p['max']:g}")
    return errs


def messages(name, value):
    """The MIDI that sets one parameter live (params.rs to_midi): the fine half first, then the CC."""
    import math
    p = params()[name]
    if p["kind"] == "switch":
        return [("cc", CHANNEL, p["cc"], 127 if value else 0)]
    if p["kind"] == "choice":
        return [("cc", CHANNEL, p["cc"], p["names"].index(value) if isinstance(value, str) else int(value))]
    x = (value - p["min"]) / (p["max"] - p["min"]) if p["kind"] == "lin" else \
        math.log(value / p["min"]) / math.log(p["max"] / p["min"])
    raw = round(max(0.0, min(1.0, x)) * 16383)
    return [("cc", CHANNEL, CC_FINE, raw & 127), ("cc", CHANNEL, p["cc"], raw >> 7)]


def set_time(delay, ms):
    """A `delay` block's time as one number: the left side's, the right keeping its ratio to it (a pair
    like I&W's 420 / 560 ms stays a pair)."""
    t = delay.get("time")
    if isinstance(t, list) and all(isinstance(x, (int, float)) for x in t) and t[0]:
        delay["time"] = [ms, round(min(2700.0, max(20.0, ms * t[1] / t[0])), 1)] if t[0] != t[1] else [ms, ms]
    else:
        delay["time"] = ms


def names_of(field):
    """The parameters a preset field sets: "delay.time" is the two sides' times."""
    return ["delay.ms_l", "delay.ms_r"] if field == "delay.time" else [field]


def scenes_of(fx, field):
    """(the scenes a field of the preset sets: 0 rhythm, 1 lead, its name without "lead."). A rhythm value
    that the lead doesn't override is the lead's too."""
    if field.startswith("lead."):
        return [1], field.removeprefix("lead.")
    block, key = field.split(".")
    return ([0] if key in fx.get("lead", {}).get(block, {}) else [0, 1]), field


def _values(scene, name):
    if name == "delay.time":
        return list(zip(names_of(name), times_ms(scene)))
    return [(name, scene[name])]


def set_messages(fx, field, state):
    """One field of a preset, already changed in `fx`, set in the running rigd and kept in its copy of the
    preset (CC_STORE), so the next Program Change plays it too. `state`: Pedal.on, what plays now. The
    scene playing now comes last and gets SW7's and SW9's states back; both switches are at the scene's own
    while it is stored, or a stomp would become part of the preset."""
    want, name = scenes_of(fx, field)
    now = int(state["lead"])
    both, out = scenes(fx), []
    for s in sorted(want, key=lambda s: s == now):
        out += switch_messages("lead", s)
        for what in ("delay", "mod"):
            out += switch_messages(what, both[s][f"{what}.on"])
        for n, v in _values(both[s], name):
            out += messages(n, v)
        out.append(("cc", CHANNEL, CC_STORE, 127))
    return out + restore_messages(state)


def restore_messages(state):
    """What plays now, again: after a reload, or a scene that was visited to be stored."""
    return [m for what in ("lead", "delay", "mod") for m in switch_messages(what, state[what])]


def preview_messages(fx, field, value, state):
    """A field still turning: its value alone, heard now, nothing kept. [] when the scene that plays has
    its own value for it."""
    want, name = scenes_of(fx, field)
    if int(state["lead"]) not in want:
        return []
    if name == "delay.time":
        d = {"time": times_ms(scenes(fx)[int(state["lead"])])}
        set_time(d, value)
        return [m for n, v in zip(names_of(name), d["time"]) for m in messages(n, v)]
    return messages(name, value)


def switch_messages(what, on):
    """The absolute CC for one footswitch job: "lead", "delay" or "mod"."""
    return [("cc", CHANNEL, CC_LEAD if what == "lead" else params()[f"{what}.on"]["cc"], 127 if on else 0)]


def switch_state(fx):
    """[rhythm, lead], each {"delay": on, "mod": on}: what the pedal's lamps say after a preset change,
    and after SW8 (a scene change sets the whole scene, whatever SW7 and SW9 had done)."""
    return [{w: bool(s[f"{w}.on"]) for w in ("delay", "mod")} for s in scenes(fx)]


class Pedal:
    """The lead, delay and modulation switches' state, so a press can be sent as an absolute value. Pure.
    presets: {PC: {"scenes": [rhythm, lead] (switch_state), "boost": bool}}, "boost" = the preset loads a
    lead pedal in TONE3000's slot 1, off, that goes on with the lead. A preset without `fx` (one rolled back
    to before D121) has {"scenes", "legacy": {job: CC}} instead: the toggles inside TONE3000. The state follows the messages that
    reach the rig, so a preset change resets it exactly as rigd and TONE3000 reset themselves."""

    BOOST_CC = 22  # TONE3000's own toggle (tone3000.MIDI_MAP): a press flips it, a Program Change resets it

    def __init__(self, presets=None):
        self.presets = {int(k): v for k, v in (presets or {}).items()}
        self.pc = None
        self.adopted = False  # the state came from a running rigd (GuitarMood)
        self.on = {"lead": False, "delay": False, "mod": False}

    def scene(self, pc, lead):
        return dict(self.presets.get(pc, {}).get("scenes", [{}, {}])[lead]) or {"delay": False, "mod": False}

    def follow(self, events):
        for e in events:
            if e[0] == "pc" and e[1] == 0:
                self.pc = e[2]
                self.on = {"lead": False, **self.scene(self.pc, 0)}
            elif e[0] == "cc" and e[1] == 0 and e[3] >= 64 and "legacy" in self.presets.get(self.pc, {}):
                for what, cc in self.presets[self.pc]["legacy"].items():
                    self.on[what] ^= cc == e[2]
            elif e[0] == "cc" and e[1] == CHANNEL:
                if e[2] == CC_LEAD:
                    lead = e[3] >= 64
                    self.on = {"lead": lead, **self.scene(self.pc, lead)}
                for what in ("delay", "mod"):
                    if e[2] == params()[f"{what}.on"]["cc"]:
                        self.on[what] = e[3] >= 64

    def press(self, what):
        """One stomp on "lead", "delay" or "mod" -> the messages to send (follow() them)."""
        if old := self.presets.get(self.pc, {}).get("legacy"):
            return [("cc", 0, old[what], 127)]
        out = switch_messages(what, not self.on[what])
        if what == "lead" and self.presets.get(self.pc, {}).get("boost"):
            out = [("cc", 0, self.BOOST_CC, 127)] + out
        return out

    def resolve(self, events):
        """A layout burst with ("fx", what) markers -> the messages, with the state following them."""
        out = []
        for e in events:
            got = self.press(e[1]) if e[0] == "fx" else [e]
            self.follow(got)
            out += got
        return out


def adopted(section):
    """What a rigd that was already running plays (state.json's "fx"), as the messages that lead there."""
    if not section or section.get("preset") is None:
        return []
    p = section.get("params", {})
    return [("pc", 0, section["preset"])] + restore_messages(
        {"lead": section.get("lead", False), "delay": p.get("delay.on", False), "mod": p.get("mod.on", False)})


def pedal_presets(rigs):
    """What Pedal needs of every preset: {PC: {"scenes", "boost"}}, or {"scenes", "legacy"} without `fx`."""
    import rig
    own_delay = {pc for bank, _, pc, _ in rig.SONGS if any(cc == rig.DELAY_CC for _, cc, _ in rig.toggles(bank))}
    out = {}
    for r in rigs:
        if "fx" not in r:
            blocks = {b.get("role"): b for b in r.get("left", [])}
            two = "echo2" in blocks  # the album banks' chain: slot 5 the lift, slot 6 the delay
            delay = blocks.get("echo2" if two else "echo", {})
            out[r["pc"]] = {"scenes": [{"delay": bool(delay) and delay.get("enabled", True), "mod": False}] * 2,
                            "legacy": {"lead": 26 if two or r["pc"] not in own_delay else 22, "delay": 30 if two else 24, "mod": 31}}
            continue
        first = (r.get("left") or [{}])[0]
        clean = r.get("instance") == "clean" or r.get("scene") in ("clean", "acoustic")  # its slot 1 isn't on the FCB's channel
        out[r["pc"]] = {"scenes": switch_state(r["fx"]),
                        "boost": first.get("role") == "boost" and first.get("type") != "insert" and not first.get("enabled", True) and not clean}
    return out


def say_time(t):
    return f"{t:g} ms" if not isinstance(t, str) else t


def describe(scene):
    """One scene in words."""
    out = []
    if scene["level.db"] or scene["level.mid_db"]:
        out.append(f"level {scene['level.db']:+g} dB" + (f", mids {scene['level.mid_db']:+g} dB at {scene['level.mid_hz']:g} Hz" if scene["level.mid_db"] else ""))
    if scene["double.on"]:
        out.append(f"double {scene['double.mode']} {scene['double.ms']:g} ms {scene['double.db']:g} dB")
    if scene["mod.on"]:
        out.append(f"{scene['mod.mode']} {scene['mod.rate_hz']:g} Hz, depth {scene['mod.depth']:g}, mix {scene['mod.mix']:g}")
    if scene["delay.on"]:
        t = scene["delay.time"]
        out.append(f"{scene['delay.type']} delay {say_time(t[0])}" + (f" / {say_time(t[1])}" if t[0] != t[1] else "")
                   + f", {scene['delay.db']:g} dB, feedback {scene['delay.feedback']:g}")
    if scene["reverb.on"]:
        out.append(f"reverb {scene['reverb.db']:g} dB")
    return "; ".join(out) or "dry"


def main(argv):
    import tone3000 as t3k
    for r in t3k.load_rigs():
        if r.get("fx") and (not argv or {t3k.rig_stem(r), str(r["pc"])} & set(argv)):
            a, b = scenes(r["fx"])
            print(f"{r['pc']:>3} {r['name']}\n      rhythm  {describe(a)}\n      lead    {describe(b)}")


if __name__ == "__main__":
    main(sys.argv[1:])
