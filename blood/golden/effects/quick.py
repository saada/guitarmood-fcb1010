"""The effects' samples, bit for bit, against digests kept in kept.json. They were written on the day the same code gave the Rust rigd's own samples
(the tag old-python: blood/golden/effects/quick.py, full.sh). After a change that's meant to be heard: python3 quick.py PLUG SCRATCH keep

    python3 golden/effects/quick.py PLUG SCRATCH [keep]        PLUG: host.plugin.main
"""
import array, hashlib, json, math, random, struct, subprocess, sys
from pathlib import Path

PLUG, S, KEPT = sys.argv[1], Path(sys.argv[2]), Path(__file__).with_name("kept.json")
SR = 48000


def write(path, channels):
    a = array.array("f", [v for frame in zip(*channels) for v in frame]).tobytes()
    n = len(channels)
    path.write_bytes(b"RIFF" + struct.pack("<I4s4sIHHIIHH4sI", 36 + len(a), b"WAVE", b"fmt ", 16, 3, n, SR, 4 * n * SR, 4 * n, 32, b"data", len(a)) + a)


rng = random.Random(1)
n = 4 * SR
di = [0.3 * math.sin(2 * math.pi * 61.74 * 2 ** ((i // 12000 * 5 % 24) / 12) * i / SR) * math.exp(-(i % 12000) / 5000) + 0.1 * rng.gauss(0, 1) * math.exp(-(i % 12000) / 300) for i in range(n)]
di[3 * SR:] = [0.0] * SR  # the tails alone
write(S / "di.wav", [di])
write(S / "room.wav", [[0.3 * rng.gauss(0, 1) * 10 ** (-3 * i / SR) for i in range(SR)] for _ in (0, 1)])
(S / "state").write_text("gain 1.0")
wet = {"level": {"db": 2.5, "low_cut_hz": 80, "mid_db": 3}, "double": {}, "mod": {"mode": "tri"},
       "delay": {"type": "tape", "time": ["1/8.", "1/4"], "feedback": 0.5, "low_cut_hz": 150, "high_cut_hz": 6000, "duck_db": 6}}
near = json.loads(json.dumps(wet))
near["level"]["low_cut_hz"] = 80.08
other = {"pc": 1, "mod": {"mode": "phaser"}, "delay": {"type": "bbd", "time": 300}}
room = {"ir": "room", "db": -14, "predelay_ms": 30, "low_cut_hz": 120, "high_cut_hz": 8000, "from_delay": 0.4}


def render(presets):
    c = {"plugin": str(S / "echo.clap"), "guitar_port": "", "out_ports": ["", ""], "instances": [{"name": "amp", "role": "heavy", "channel": 0, "tail_channel": 1, "state": str(S / "state")}], "bus": [], "ccs": {"control_channel": 0, "select": 81, "tuner_mute": 29, "harmony": 25},
         "fx": {"start": 0, "irs": [{"name": "room", "file": str(S / "room.wav"), "seconds": 1.0}], "presets": presets}}
    (S / "c.json").write_text(json.dumps(c))
    p = subprocess.run([PLUG, "section", "live", S / "c.json", S / "di.wav", S / "out", "1.5@C0:01", "2.2@C0:00"], capture_output=True, text=True, timeout=60)
    if p.returncode:
        sys.exit(p.stderr[-600:])
    x = (S / "out").read_bytes()
    return hashlib.sha256(x).hexdigest(), max(map(abs, array.array("f", x)))


got = {"dry": render([{"pc": 0}, {"pc": 1}]), "without a reverb": render([{"pc": 0} | wet, other]), "with one": render([{"pc": 0, "reverb": room} | wet, other | {"reverb": room}])}
if sys.argv[3:] == ["keep"]:
    KEPT.write_text(json.dumps({k: v[0] for k, v in got.items()}, indent=1) + "\n")
want = json.loads(KEPT.read_text())
bad = [k for k in want if got[k][0] != want[k]]
if render([{"pc": 0} | near, other])[0] == want["without a reverb"]:
    bad.append("CONTROL: a filter 0.1 % off wasn't noticed")
if len(set(want.values())) != 3 or not all(0.0001 < v[1] < 4 for v in got.values()):
    bad.append(f"silent, or an effect that does nothing: {got}")
for b in bad:
    print("not the same samples:", b)
print(f"{len(want) + 2} checks, {len(bad)} wrong")
sys.exit(bool(bad))
