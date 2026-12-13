# /// script
# requires-python = ">=3.10"
# dependencies = ["alsa-midi>=1.0.4", "numpy"]
# ///
"""rigd's config from the rig's own sources: each TONE3000 instance's state (qtractor_rig.tone3000_state,
the blob Qtractor's session carries), its DAW tails (qtractor_rig.build_tails) and the CCs the FCB router
sends. Writes ~/Music/fcb-rig/rigd/{config.json, heavy.t3kb, clean.t3kb, harmony.t3kb}.

Usage: uv run rig-host/export.py [OUT_DIR]
The tails' WAVs are written where `qtractor_rig.py build` writes them (the same files, byte for byte).
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import fcb_router  # noqa: E402
import qtractor_rig as qr  # noqa: E402
import tone3000 as t3k  # noqa: E402

MIDI_MAPS = {"heavy": qr.HEAVY_MIDI_MAP, "clean": qr.TONE3000_MIDI_MAP, "harmony": qr.TONE3000_MIDI_MAP}


def config(out):
    out.mkdir(parents=True, exist_ok=True)
    tails = qr.build_tails()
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
        })
    return {
        "plugin": str(qr.TONE3000_CLAP),
        "guitar_port": f"{qr.GUITAR[0]}:{qr.GUITAR[1]}",
        "out_ports": [f"{qr.OUTPUT}:playback_FL", f"{qr.OUTPUT}:playback_FR"],
        "midi_source": f"{fcb_router.CLIENT}:",
        "ccs": {"control_channel": 0, "select": t3k.SCENE_SELECT_CC, "tuner_mute": qr.CC_TUNER_MUTE,
                "harmony": qr.CC_HARMONY, "volume_msb": fcb_router.VOLUME_CC, "volume_lsb": fcb_router.VOLUME_CC + 32},
        "instances": instances,
    }


def main(argv):
    out = Path(argv[0]).expanduser() if argv else qr.SESSION_DIR / "rigd"
    cfg = config(out)
    (out / "config.json").write_text(json.dumps(cfg, indent=1) + "\n")
    for i in cfg["instances"]:
        print(f"{i['name']}: channel {i['channel'] + 1}, {len(i['tails'])} tails, state {Path(i['state']).stat().st_size} bytes")
    print(f"wrote {out / 'config.json'}")


if __name__ == "__main__":
    main(sys.argv[1:])
