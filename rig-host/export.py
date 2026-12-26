# /// script
# requires-python = ">=3.10"
# dependencies = ["alsa-midi>=1.0.4", "numpy"]
# ///
"""rigd's config from the rig's own sources: each TONE3000 instance's state (qtractor_rig.tone3000_state,
the blob Qtractor's session carries), its DAW tails (qtractor_rig.build_tails), the CCs the FCB router
sends, and every LV2 plugin of the session (qtractor_rig.session_xml) with its port values and MIDI
bindings, in the session's order:
  front:            the Heavy track's plugins before its Tuner Mute insert (gate, guitar match, whammy).
                    They run once, and every instance hears their output, as through the session's inserts.
  instances[].pre:  a track's plugins between its last insert and TONE3000.
  instances[].post: the plugins after TONE3000 and its tails.
  bus:              the Rig bus (compressor, volume, limiter).
  fx:               the effects section, when a preset has an "fx" object (src/fx.rs).
Writes ~/Music/fcb-rig/rigd/{config.json, heavy.t3kb, clean.t3kb, harmony.t3kb}.

Usage: uv run rig-host/export.py [OUT_DIR]
The tails' WAVs are written where `qtractor_rig.py build` writes them (the same files, byte for byte).
"""

import json
import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import fcb_router  # noqa: E402
import qtractor_rig as qr  # noqa: E402
import tone3000 as t3k  # noqa: E402

MIDI_MAPS = {"heavy": qr.HEAVY_MIDI_MAP, "clean": qr.TONE3000_MIDI_MAP, "harmony": qr.TONE3000_MIDI_MAP}
TRACKS = {"heavy": "Heavy", "clean": "Clean", "harmony": "Harmony"}
FRONT_END = "Tuner Mute"  # the Heavy track's insert where the shared front end stops
KINDS = {"CONTROLLER": "cc", "CONTROL14": "cc14", "PITCHBEND": "pitchbend"}
TAIL_URI = "http://gareus.org/oss/lv2/zeroconvolv#CfgStereo"  # rigd convolves the tails itself


def downshift():
    """Who plays a retune below 0 (D122): "rigd", its own shifter with the attacks on time, when RIG_DOWNSHIFT or
    ~/Music/fcb-rig/downshift says so, else "tone3000", as always."""
    f = qr.SESSION_DIR / "downshift"
    word = os.environ.get("RIG_DOWNSHIFT") or (f.read_text().strip() if f.is_file() else "")
    return "rigd" if word == "rigd" else "tone3000"


def binding(c):
    """One Qtractor MIDI controller: CC (7 or 14 bit) or pitch bend → a port, or "activate" (bypass)."""
    kind = KINDS.get(c.get("type"))
    if kind is None:
        sys.exit(f"controller type {c.get('type')} ({c.get('name')}) has no rigd equivalent yet")
    flag = lambda k: c.findtext(k) == "1"
    return {"port": "activate" if c.get("name") == "Activate" else int(c.get("index")), "kind": kind,
            "channel": int(c.findtext("channel")), "cc": int(c.findtext("param")),
            "log": flag("logarithmic"), "invert": flag("invert"), "hook": flag("hook"), "latch": flag("latch")}


def slot(p):
    return {"uri": p.findtext("filename"), "label": p.findtext("label"), "activated": p.findtext("activated") == "1",
            "params": {q.get("index"): float(q.text) for q in p.findall("params/param")},  # not a controller's <param>
            "bindings": [binding(c) for c in p.iter("controller")]}


def chains(xml):
    """The session's LV2 plugins, split where rigd runs them (see the module doc)."""
    root = ET.fromstring(xml)
    out = {"front": [], "instances": {}, "bus": []}
    for name, track in TRACKS.items():
        t = next(t for t in root.iter("track") if t.get("name") == track)
        pre, post, at = [], [], "pre"
        for p in t.find("plugins"):
            kind, label = p.get("type"), p.findtext("label")
            if kind == "Insert":
                if name == "heavy" and label == FRONT_END:
                    out["front"], pre = pre, []
                elif at == "pre" and label not in ("Guitar",):
                    pre = []  # only what follows the last insert feeds TONE3000 directly
                continue
            if kind == "CLAP":
                at = "post"
            elif kind == "LV2" and p.findtext("filename") != TAIL_URI:
                (pre if at == "pre" else post).append(slot(p))
        out["instances"][name] = {"pre": pre, "post": post}
    rig = next(b for b in root.iter("audio-bus") if b.get("name") == "Rig")
    out["bus"] = [slot(p) for p in rig.find("output-plugins")]
    return out


def ir_entry(spec):
    """A preset's `reverb.ir` object, {"tone_id", "model_id"} or {"file"} with an optional "seconds"
    → rigd's `irs` entry. rigd reads the original file, every channel of it, and trims it itself."""
    if spec.get("file"):
        path = t3k.local_path(spec)
        name = path.stem
    else:
        model = t3k.model_of(spec["tone_id"], spec["model_id"])
        t3k.model_file(model)  # into the cache, if it isn't there
        path = t3k.CACHE / (model.get("storage_name") or model["model_url"].rsplit("/", 1)[-1])
        name = f"{spec['tone_id']}/{spec['model_id']}"
    seconds = float(spec.get("seconds", 2.5))
    return {"name": f"{name}@{seconds:g}", "file": str(path), "seconds": seconds}


def fx_section(rigs):
    """rigd's `fx` from the presets that carry an "fx" object (rig-host/README.md, The effects
    section), or None when none does: then rigd runs no section and sounds as it always has."""
    irs, presets = {}, []
    for rig in rigs:
        if "fx" not in rig:
            continue
        fx = json.loads(json.dumps(rig["fx"]))
        for scene in (fx, fx.get("lead", {})):
            ir = scene.get("reverb", {}).get("ir")
            if isinstance(ir, dict):
                entry = ir_entry(ir)
                irs[entry["name"]] = entry
                scene["reverb"]["ir"] = entry["name"]
        presets.append({"pc": rig["pc"], "name": rig["name"], **fx})
    return {"irs": list(irs.values()), "presets": presets} if presets else None


def config(out, guitar=None):
    """guitar: the guitar's JACK ports, best first (qtractor_rig.guitar_ports(): the raw capture
    channel, then the split source). rigd links the first it can (D97)."""
    out.mkdir(parents=True, exist_ok=True)
    guitar = qr.guitar_ports() if guitar is None else guitar
    tails = qr.build_tails()
    lv2 = chains(qr.session_xml(tails))
    instances = []
    for scene, midi_map in MIDI_MAPS.items():
        state = qr.tone3000_state(midi_map, scene)
        if state is None:
            sys.exit("no TONE3000 standalone state (run the standalone once): nothing to start the instances from")
        path = out / f"{scene}.t3kb"
        path.write_bytes(state)
        ch = qr.T3K_CHANNEL[scene]
        instances.append({
            "name": scene, "role": scene, "channel": ch, "tail_channel": qr.TAIL_CHANNELS[ch], "state": str(path),
            "tails": [{"file": c["file"], "mix": c["mix"], "enabled": bool(c.get("enabled"))}
                      for c in tails.get(ch, {}).get("convolvers", [])],
            **lv2["instances"][scene],
        })
    slots = [*lv2["front"], *(p for i in instances for p in i["pre"] + i["post"]), *lv2["bus"]]
    for name, cc in qr.EFFECT_STATE.items():  # a song change's absolute off (D121), beside the switch that flips it
        for p in (p for p in slots if p["label"].lower() == name):
            p["bindings"].append({"port": "activate", "kind": "cc", "channel": 0, "cc": cc, "log": False,
                                  "invert": False, "hook": False, "latch": True})
    fx = fx_section(t3k.load_rigs())
    return {
        **({"fx": fx} if fx else {}),
        "plugin": str(qr.TONE3000_CLAP),
        "guitar_port": ":".join(guitar[0]),
        "guitar_ports": [":".join(g) for g in guitar],
        "out_ports": [f"{qr.OUTPUT}:playback_FL", f"{qr.OUTPUT}:playback_FR"],
        "seq_client": "rigd",  # the router finds it by name (rig_host.MIDI_DEST)
        "record_dir": str(qr.SESSION_DIR),  # takes land where Qtractor's did (practice.py, render.py)
        "ccs": {"control_channel": 0, "select": t3k.SCENE_SELECT_CC, "tuner_mute": qr.CC_TUNER_MUTE,
                "harmony": qr.CC_HARMONY, "harmony_state": qr.EFFECT_STATE["harmony"], "volume_msb": fcb_router.VOLUME_CC, "volume_lsb": fcb_router.VOLUME_CC + 32},
        "front": lv2["front"],
        "instances": instances,
        "downshift": downshift(),
        "bus": lv2["bus"],
    }


def main(argv):
    out = Path(argv[0]).expanduser() if argv else qr.SESSION_DIR / "rigd"
    cfg = config(out)
    (out / "config.json").write_text(json.dumps(cfg, indent=1) + "\n")
    for i in cfg["instances"]:
        print(f"{i['name']}: channel {i['channel'] + 1}, {len(i['tails'])} tails, state {Path(i['state']).stat().st_size} bytes,"
              f" pre {[s['label'] for s in i['pre']]}, post {[s['label'] for s in i['post']]}")
    print(f"front {[s['label'] for s in cfg['front']]}, bus {[s['label'] for s in cfg['bus']]}")
    print(f"guitar: {' or '.join(cfg['guitar_ports'])}, the first rigd can link")
    print(f"wrote {out / 'config.json'}")


if __name__ == "__main__":
    main(sys.argv[1:])
