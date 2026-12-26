"""The doctor's fixes, doctor_bridge.py's and Blood's (learning.bench fix), against stand-in programs: what each runs, in
order, and what it says must be the same. PATH holds the stand-ins and nothing else, so no real program can run.

    PYTHONPATH=.:guitarmood/src python blood/golden/learning/check_fixes.py BENCH_PROGRAM SCRATCH_FOLDER
"""
import json
import os
import random
import subprocess
import sys
from pathlib import Path

BENCH, DIR = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
os.environ.pop("RIG_GUITAR", None)
os.environ["RIG_HOST"] = "rigd"
from guitarmood import doctor_bridge as db  # noqa: E402

qr = db._qr()
BIN, LOG = DIR / "bin", DIR / "log"
STAND_IN = """#!/bin/sh
printf '%s' "${0##*/}" >> "$FIX_DIR/log"
for a in "$@"; do printf '|%s' "$a" >> "$FIX_DIR/log"; done
echo >> "$FIX_DIR/log"
case "${0##*/} $1" in
  "pw-link -l") while IFS= read -r l; do printf '%s\\n' "$l"; done < "$FIX_DIR/links"; exit 0;;
  "pw-dump "*) while IFS= read -r l; do printf '%s\\n' "$l"; done < "$FIX_DIR/dump"; exit 0;;
esac
while IFS= read -r l; do [ "$l" = "${0##*/} $*" ] && { echo "said on stdout"; echo "$REFUSAL" >&2; exit 1; }; done < "$FIX_DIR/refused"
exit 0
"""
INPUT, OUTPUT = qr.t3k.AUDIO["audioInputDeviceName"], qr.OUTPUT
SPLIT, RAW = f"{INPUT}:capture_MONO", "Made-up Interface:capture_AUX1"
OUTS = [(qr.rig_host.RIG_OUT[0], f"{OUTPUT}:playback_FL"), (qr.rig_host.RIG_OUT[1], f"{OUTPUT}:playback_FR")]
bad = checked = 0


def dump(r, kind):
    """pw-dump's objects, with the input split from a device's channel, alone, or not there."""
    if kind == "broken":
        return "[{\n"
    source = {"node.description": INPUT, "media.class": "Audio/Source", "node.name": "split"}
    if kind in ("split", "no port", "no parent", "two channels"):
        source.update({"api.alsa.split.name": "device", "api.alsa.split.position": "[ AUX1 ]" if kind != "two channels" else "[ AUX0, AUX1 ]"})
    out = [{"id": 0, "type": "PipeWire:Interface:Core", "info": None}, {"id": 5, "type": "PipeWire:Interface:Node", "info": {"props": {"node.description": INPUT, "media.class": "Audio/Sink"}}}]
    if kind != "gone":
        out.append({"id": 61, "type": "PipeWire:Interface:Node", "info": {"props": source, "params": {"Props": [{"mute": True, "channelVolumes": [.2]}, {}]}}})
    if kind != "no parent":
        out.append({"id": 60, "type": "PipeWire:Interface:Node", "info": {"props": {"node.name": "device", "node.description": "Made-up Interface"}}})
    for i, (node, way, ch) in enumerate(((60, "in", "AUX1"), (60, "out", "AUX0"), (61, "out", "AUX1")) + (() if kind == "no port" else ((60, "out", "AUX1"),))):
        out.append({"id": 70 + i, "type": "PipeWire:Interface:Port", "info": {"props": {"node.id": node, "port.direction": way, "audio.channel": ch, "port.name": f"capture_{ch}"}}})
    r.shuffle(out)
    return json.dumps(out, indent=1) + "\n"  # the stand-in reads whole lines


def links(pairs):
    out = []
    for a, b in pairs:
        out += [a, f"  |-> {b}", b, f"  |<- {a}"]
    return "\n".join(out) + "\n"


def used():
    text = LOG.read_text() if LOG.exists() else ""
    LOG.unlink(missing_ok=True)
    return text


def both(name, fix, old, refusal="no such port"):
    global bad, checked
    env = {"PATH": str(BIN), "HOME": str(DIR), "FIX_DIR": str(DIR), "REFUSAL": refusal}
    kept = dict(os.environ)
    os.environ.update(env)
    try:
        want = old()
    finally:
        os.environ.clear()
        os.environ.update(kept)
    ran = used()
    split = os.environ.get("RIG_GUITAR") == "split"
    rh = qr.rig_host
    (DIR / "rig.json").write_text(json.dumps({"guitar_in": rh.GUITAR_IN, "also": ["rigd-bus:di"], "out": rh.RIG_OUT, "input": INPUT, "output": OUTPUT, "split_only": split}))
    r = subprocess.run([str(BENCH), "fix", str(DIR / "rig.json"), fix], capture_output=True, text=True, timeout=30, env=env)
    got, now = r.stdout.removesuffix("\n"), used()
    good = (got, now) == (want, ran)
    checked, bad = checked + 1, bad + (not good)
    if not good:
        print("BAD ", name, "\n  said", repr(got), r.stderr, "\n  NOT ", repr(want), "\n  ran\n" + now, " NOT\n" + ran)
    return want, ran


def main():
    global bad
    BIN.mkdir(exist_ok=True)
    programs = ("pw-link", "pw-dump", "wpctl", "pw-metadata", "journalctl", "systemctl", "pactl")
    for p in programs:
        (BIN / p).write_text(STAND_IN)
        (BIN / p).chmod(0o755)
    r = random.Random(4)
    told, seen = set(), set()
    every = [(SPLIT, "rigd-front:in"), (RAW, "rigd-front:in"), ("guitarmood-silence-in:out", "rigd-front:in"), *OUTS]
    refusable = [f"pw-link {a} {b}" for a in (SPLIT, RAW) for b in ("rigd-front:in", "rigd-bus:di")] + [f"pw-link {a} {b}" for a, b in OUTS] + ["wpctl set-mute 61 0", "wpctl set-volume 61 1.0"]
    for k in range(60):
        (DIR / "links").write_text(links([x for x in every if r.random() < .3]))
        kind = r.choice(("split", "split", "alone", "gone", "no port", "no parent", "two channels", "broken"))
        (DIR / "dump").write_text(dump(r, kind))
        (DIR / "refused").write_text("".join(x + "\n" for x in refusable if r.random() < (.35, 0, .8)[k % 3]))
        if k % 10 == 9:
            os.environ["RIG_GUITAR"] = "split"
        for name, fix in (("relink", db.relink), ("open_input", db.open_input)):
            words, ran = both(f"{name} {k} ({kind})", name, fix)
            told.add(words)
            seen |= set(ran.splitlines())
        os.environ.pop("RIG_GUITAR", None)
    q = "pw-metadata -n settings 0 clock.force-quantum 1024"
    for n, refused in ((1024, ""), (1024, q), (512, q)):
        (DIR / "refused").write_text(refused + "\n")
        both(f"the buffer at {n}", str(n), lambda: (lambda ok, text: "set" if ok else text)(*db.force_quantum(n)), "é" * 200)
    (BIN / "wpctl").unlink()
    (DIR / "dump").write_text(dump(r, "split"))
    both("no wpctl", "open_input", db.open_input)
    print(f"{checked} fixes, {bad} wrong; {len(seen)} different commands, {len(told)} different answers")
    for x in sorted(told):
        print("  ", x)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
