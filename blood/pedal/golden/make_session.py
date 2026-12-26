"""Golden data for the session's part of the pedal port: session.json, today's rig.qtr text from qtractor_rig.py for
made-up guitars, tails and TONE3000 states, and the CCs and Qtractor.conf it writes.

    HOME=/tmp/empty python blood/pedal/golden/make_session.py [--check]
"""
import copy
import io
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path

import make
from make import R, guitar_in

import guitars
import qtractor_rig as q

STATES = {}
REAL_STATE = q.tone3000_state
q.tone3000_state = lambda midi_map, scene: STATES[scene]
q.qcompress = lambda raw: raw


def guitar():
    while True:
        g = guitar_in(R.randrange(100))
        try:
            return g, guitars.resolve(copy.deepcopy(g))
        except ValueError:
            continue


def session_case(k):
    raw, resolved = guitar()
    guitars.active = lambda: resolved
    for scene in ("heavy", "clean", "harmony"):
        STATES[scene] = None if R.random() < 0.2 else f"{scene}+/{k}=="
    tails = [[{"file": f"/x/tails/{c}-{i}.wav", "mix": R.choice((0.0771, R.random(), 1.0, 0.0)), "label": R.choice(("Hall & \"Plate\" <L>", "é" * 70, "Echo")),
               "enabled": R.random() < 0.5} for i in range(R.randrange(4))] for c in range(3)]
    by_channel = {c: {"convolvers": [{**t, "labels": [t["label"]]} for t in ts]} for c, ts in enumerate(tails) if ts}
    q.ZC_BUFFERED, by_port, chorus = R.randrange(2), R.random() < 0.3, R.random() < 0.5
    q.TAIL_SWITCH = "enable" if by_port else "activate"
    hicut = {"heavy": R.uniform(5, 25000), "clean": R.choice((7000.0, 10000.0, 16000.0))}
    q.start_hicut = lambda scene: hicut[scene]
    q.CLEAN_CHAIN = [q.CLEAN_T3K, (*q.CLEAN_CHORUS[:2], chorus, *q.CLEAN_CHORUS[3:])]
    q.SESSION_DIR, q.TONE3000_CLAP = "/x/fcb-rig & co", "/x/TONE3000.clap"
    guitar_in_port = R.choice((q.GUITAR, ("Split <1>", 'in "a"')))
    text = q.session_xml(by_channel, guitar_in_port)
    port = lambda p: {"client": p[0], "port": p[1]}
    return {"input": {"dir": q.SESSION_DIR, "tone3000": q.TONE3000_CLAP, "guitar_in": port(guitar_in_port), "output": q.OUTPUT, "fcb": port(q.ROUTER),
                      "guitar": raw, "states": dict(STATES), "heavy_hicut": hicut["heavy"], "clean_hicut": hicut["clean"], "clean_chorus_on": chorus,
                      "tails": tails, "buffered_tails": q.ZC_BUFFERED, "tails_by_port": by_port}, "xml": text}


def start_states():
    """tone3000_state on made-up settings and presets: the tree it hands to dump_t3kb, as its parameters and MIDI map."""
    t3k = q.t3k
    Node, out = t3k.Node, []
    settings, presets = Path.home() / "settings", Path.home() / "presets"
    settings.write_text('<x name="filterState" val="AA"/>')
    presets.mkdir(exist_ok=True)
    t3k.SETTINGS, t3k.PRESETS, t3k.juce_b64decode, t3k.dump_t3kb = settings, presets, lambda _: b"state", lambda tree: tree
    names = ["inputLevel", "pitchEnabled", "pitchSemitones", "outputLevel", "gateEnabled", "bass", "new1", "new2", *t3k.GLOBAL_PARAMS]
    for k in range(30):
        saved = [(n, R.random()) for n in dict.fromkeys(R.sample(names, 7))]
        preset = [(n, R.choice((R.random(), 1))) for n in dict.fromkeys(R.sample(names, 7))]
        tuned = {n: R.choice((1.0, -2.0)) for n in R.sample(["pitchEnabled", "pitchSemitones", "bass"], R.randrange(4))}
        tree = lambda name, ps: Node(name, children=[Node("PARAM").set("id", n).set("value", v) for n, v in ps])
        t3k.load_t3kb = lambda raw: (Node("S", children=[Node("MidiMappings"), Node("ChainSnapshot"), tree("PARAMETERS", saved)]) if raw == b"state"
                                     else Node("P", children=[Node("ChainSnapshot"), tree("Params", preset)]))
        t3k.preset_params = lambda rig: tuned
        rigs = [{"name": f"Rig {n}", "pc": n, "scene": R.choice(("heavy", "clean", None))} for n in range(4)]
        t3k.load_rigs = lambda *_: rigs
        rig = next((r for r in rigs if r["scene"] == "heavy"), None)
        path = presets / f"{t3k.preset_id(rig['name'])}.t3kpreset" if rig else None
        has = R.random() < 0.8
        if path:
            path.unlink(missing_ok=True)
            if has:
                path.write_bytes(b"preset")
        got = REAL_STATE(q.HEAVY_MIDI_MAP, "heavy")
        ps = [{"id": n.get("id"), "value": n.get("value")} for n in got.child("PARAMETERS").children]
        as_list = lambda pairs: [{"id": n, "value": v} for n, v in pairs]
        out.append({"saved": as_list(saved), "preset": as_list(preset) if path and has else None, "tuned": as_list(tuned.items()),
                    "globals": as_list(t3k.GLOBAL_PARAMS.items()), "params": ps})
    return out


def ccs(pairs):
    return [list(p) for p in pairs]


def sweeps():
    out = []
    for _ in range(80):
        c = {"rate_hz": R.uniform(0.01, 6), "depth_ms": R.uniform(0.1, 20), "mix": R.random()}
        v = {"rate_hz": R.uniform(0.01, 20), "depth": R.uniform(0, 10), "mix": R.random()}
        hz = R.uniform(0, 26000)
        out.append({"chorus": {"rate_hz": c["rate_hz"], "depth": c["depth_ms"], "mix": c["mix"]}, "vibe": v, "hz": hz, "chorus_ccs": ccs(q.chorus_ccs(1, {1: c})),
                    "clean_ccs": ccs(q.clean_chorus_ccs(1, {1: c})), "vibe_ccs": ccs(q.vibe_ccs(1, {1: v})),
                    "hicut": [ccs(q.hicut_ccs(ch, 1, {1: hz})) for ch in range(3)], "plays_hz": q.hicut_hz(q.hicut_cc(hz))})
    return out


def confs():
    q.QTRACTOR_CONF = Path.home() / "Qtractor.conf"
    out = []
    for text in (None, "", "[Default]\nAutoMonitor=true\nOther=1\n\n[Options]\nMidi\\MmcMode=0\nx\n[Plugins]\n[Z]\nEnabled=no\n",
                 "[AutoSave]\nEnabled\n[Default]\nSessionBackup=true=x"):
        q.QTRACTOR_CONF.unlink(missing_ok=True)
        if text is not None:
            q.QTRACTOR_CONF.write_text(text)
        q.patch_conf()
        out.append({"before": text or "", "after": q.QTRACTOR_CONF.read_text()})
    return out


def shown_maps():
    out = []
    for on in (False, True):
        q.CLEAN_CHAIN = [q.CLEAN_T3K, (*q.CLEAN_CHORUS[:2], on, *q.CLEAN_CHORUS[3:])]
        text = io.StringIO()
        with redirect_stdout(text):
            q.show_map()
        out.append(text.getvalue())
    return out


def tail_cases():
    out = []
    for n in range(8):
        used = R.sample(range(n), R.randrange(n + 1))
        got = q.tail_ccs(1, 5, {1: {"pcs": {5: used}, "convolvers": [0] * n}})
        out.append({"used": used, "count": n, "ccs": ccs(e[2:] for e in got)})
    return out


def build():
    return {"sessions": [session_case(k) for k in range(9)], "sweeps": sweeps(), "confs": confs(), "starts": start_states(), "shown": shown_maps(), "tails": tail_cases(),
            "scales": [{"name": s, "cc": q.scale_cc(s)} for s in q.FAT1_SCALES],
            "maps": {"heavy": ccs(q.HEAVY_MIDI_MAP), "clean": ccs(q.TONE3000_MIDI_MAP)}}


if __name__ == "__main__":
    text = json.dumps(build(), ensure_ascii=False, separators=(",", ":")) + "\n"
    path = make.HERE / "session.json"
    if "--check" in sys.argv:
        sys.exit(0 if path.read_text() == text else "session.json isn't what the Python gives today")
    path.write_text(text)
    print(f"wrote {path} ({len(text.encode())} bytes)")
