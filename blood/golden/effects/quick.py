"""The Blood effects and pitch parts against the Rust ones in the same rigd, on four seconds of made-up guitar: a few seconds, not
the minutes of experiments/d126, d130 and dsp/parity, which try every effect, preset and tuning.

  python3 golden/effects/quick.py RIGD LIBRIGFX.so LIBDSP.so SCRATCH

Every sample has to have the same bits, except with the reverb: there none may be further off than 1e-6 (-120 dBFS), the plan's
limit. A control, the same preset with one filter 0.1 % off, has to be reported as different.
"""
import array, json, math, os, random, struct, subprocess, sys
from pathlib import Path

RIGD, FX, DSP, S = sys.argv[1], sys.argv[2], sys.argv[3], Path(sys.argv[4])
SR = 48000
ENV = {k: v for k, v in os.environ.items() if k not in ("RIGD_FX_LIB", "RIGD_DSP_LIB")} | {"HOME": str(S)}
checks = wrong = 0


def check(what, ok, *why):
    global checks, wrong
    checks += 1
    if not ok:
        wrong += 1
        print(what, *why)


def write(path, channels):
    a = array.array("f", [v for frame in zip(*channels) for v in frame]).tobytes()
    n = len(channels)
    path.write_bytes(b"RIFF" + struct.pack("<I4s4sIHHIIHH4sI", 36 + len(a), b"WAVE", b"fmt ", 16, 3, n, SR, 4 * n * SR, 4 * n, 32, b"data", len(a)) + a)


def read(path):
    b = path.read_bytes()
    at = b.index(b"data", 12)
    return array.array("f", b[at + 8:at + 8 + struct.unpack("<I", b[at + 4:at + 8])[0]])


def run(blood, *args):
    p = subprocess.run([RIGD, *map(str, args)], env=ENV | ({"RIGD_FX_LIB": FX, "RIGD_DSP_LIB": DSP} if blood else {}), capture_output=True, text=True, timeout=60)
    if p.returncode:
        sys.exit(f"{args[:2]}, Blood {blood}: {p.stderr[-600:]}")
    used = "all from Blood" if args[0] == "fx" else "onsets from Blood"
    if blood != (used in p.stderr) or "trapped" in p.stderr:
        sys.exit(f"{args[:2]}: asked for Blood {blood}, and rigd said {p.stderr[-600:]!r}")
    return p.stdout


def worst(a, b):
    return max(map(abs, map(float.__sub__, a, b)), default=9.0) if len(a) == len(b) else 9.0


rng = random.Random(1)
n = 4 * SR
di = [0.3 * math.sin(2 * math.pi * 61.74 * 2 ** ((i // 12000 * 5 % 24) / 12) * i / SR) * math.exp(-(i % 12000) / 5000) + 0.1 * rng.gauss(0, 1) * math.exp(-(i % 12000) / 300) for i in range(n)]
di[3 * SR:] = [0.0] * SR  # the tails alone
write(S / "di.wav", [di])
write(S / "in.wav", [di, di[7:] + di[:7]])
write(S / "room.wav", [[0.3 * rng.gauss(0, 1) * 10 ** (-3 * i / SR) for i in range(SR)] for _ in (0, 1)])

wet = {"level": {"db": 2.5, "low_cut_hz": 80, "mid_db": 3}, "double": {}, "mod": {"mode": "tri"},
       "delay": {"type": "tape", "time": ["1/8.", "1/4"], "feedback": 0.5, "low_cut_hz": 150, "high_cut_hz": 6000, "duck_db": 6}}
room = {"ir": "room", "db": -14, "predelay_ms": 30, "low_cut_hz": 120, "high_cut_hz": 8000, "from_delay": 0.4}
near = json.loads(json.dumps(wet))
near["level"]["low_cut_hz"] = 80.08


def render(blood, name, presets):
    c = {"plugin": "", "guitar_port": "", "out_ports": ["", ""], "instances": [], "ccs": {"control_channel": 0, "select": 81, "tuner_mute": 29, "harmony": 25},
         "fx": {"start": 0, "irs": [{"name": "room", "file": str(S / "room.wav"), "seconds": 1.0}], "presets": presets}}
    (S / "c.json").write_text(json.dumps(c))
    run(blood, "fx", "render", S / "c.json", S / "in.wav", S / name, "0.8@level.low_cut_hz=400", "1.5@C0:01", "2.2@C0:00")
    return read(S / name)


other = {"pc": 1, "mod": {"mode": "phaser"}, "delay": {"type": "bbd", "time": 300}}
rust = render(False, "a.wav", [{"pc": 0} | wet, other])
check("the effects without a reverb", rust.tobytes() == render(True, "b.wav", [{"pc": 0} | wet, other]).tobytes(), "aren't the same bits")
check("CONTROL: a filter 0.1 % off", rust.tobytes() != render(True, "b.wav", [{"pc": 0} | near, other]).tobytes(), "wasn't noticed")
all_ = [{"pc": 0, "reverb": room} | wet, other | {"reverb": room}]
d = worst(render(False, "a.wav", all_), wet_all := render(True, "b.wav", all_))
check("with the reverb", d <= 1e-6, f"off by {d}")
check("the reverb is heard", worst(wet_all, rust) > 1e-3)
for blood in (False, True):
    run(blood, "shift", S / "di.wav", S / f"{blood}.wav", -4)
check("four semitones down", read(S / "False.wav").tobytes() == read(S / "True.wav").tobytes(), "aren't the same bits")
a, b = (run(x, "ears", "onsets", S / "di.wav") for x in (False, True))
check("the onsets", a == b and a.count("\n") > 3, a[:200], b[:200])
a, b = ([json.loads(x) for x in run(y, "ears", "tuner", S / "di.wav").splitlines()] for y in (False, True))
check("the tuner", len(a) == len(b) > 3 and all(p["db"] == q["db"] and abs(p["hz"] - q["hz"]) <= 1e-6 for p, q in zip(a, b)))
print(f"{checks} checks, {wrong} wrong")
sys.exit(bool(wrong))
