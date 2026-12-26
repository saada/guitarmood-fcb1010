"""D126: rigd with the Blood cut filter against rigd without it, render by render, bit by bit.

  uv run experiments/d126/parity.py RUST_RIGD BLOOD_RIGD SCRATCH OUT.csv [--rig]

--rig adds `rigd render` through TONE3000, with the exported config read (never written) and a scratch HOME.
Synthetic input only. Refuses while the rig runs, and stops if it starts.
"""
# /// script
# dependencies = ["numpy", "soundfile"]
# ///
import copy, csv, json, os, subprocess, sys, time
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import quiet  # noqa: E402

SR = 48000
RUST, BLOOD, S, OUT = sys.argv[1], sys.argv[2], Path(sys.argv[3]).resolve(), Path(sys.argv[4])
ENV = os.environ | {"HOME": str(S / "home"), "XDG_CONFIG_HOME": str(S / "home/.config"), "LV2_PATH": f"{Path.home()}/.lv2:/usr/lib/lv2:/usr/local/lib/lv2"}


def run(rigd, *args):
    quiet.refuse("d126 parity")
    p = subprocess.Popen(["nice", "-n", "19", rigd, *map(str, args)], env=ENV, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    while p.poll() is None:
        time.sleep(0.2)
        if quiet.live():
            p.kill(), p.wait()
            sys.exit("the rig started: stopped")
    text = p.stdout.read().decode(errors="replace")
    if p.returncode:
        sys.exit(f"{args[:2]}: {text[-800:]}")


def compare(a, b):
    """-> samples, samples whose bits differ, the largest difference in dBFS, the render's peak."""
    x, y = (sf.read(p, dtype="float32", always_2d=True)[0] for p in (a, b))
    if x.shape != y.shape:
        return x.size, max(x.size, y.size), 0.0, 0.0
    d = np.abs(x.astype(float) - y).max()
    return x.size, int((x.view(np.uint32) != y.view(np.uint32)).sum()), 20 * np.log10(d) if d else -np.inf, 20 * np.log10(np.abs(x).max() + 1e-12)


rng = np.random.default_rng(126)
(S / "home/.config").mkdir(parents=True, exist_ok=True)
n = 20 * SR
t = np.arange(n)
pluck = rng.normal(size=n) * np.exp(-(t % 12000) / 5000) * 0.2
tone = 0.3 * np.sin(2 * np.pi * np.cumsum(82 * 2 ** (np.floor(t / 24000) % 24 / 12)) / SR) * np.exp(-(t % 24000) / 9000)
x = np.stack([pluck + tone, 0.8 * tone + 0.5 * pluck], 1).astype("float32")
x[14 * SR:] = 0  # six seconds of tails
sf.write(S / "in.wav", x, SR, subtype="FLOAT")
sf.write(S / "di.wav", x[:, 0], SR, subtype="FLOAT")
room = rng.normal(size=(2 * SR, 2)) * 10 ** (-3 * np.arange(2 * SR) / (2 * SR))[:, None]
sf.write(S / "room.wav", (0.3 * room).astype("float32"), SR, subtype="FLOAT")

lvl = {"db": 2.5, "low_cut_hz": 80, "mid_db": 3}
rev = {"ir": "room", "db": -14, "predelay_ms": 30, "low_cut_hz": 120, "high_cut_hz": 8000, "from_delay": 0.4}
dly = {"time": ["1/8.", "1/4"], "feedback": 0.5, "low_cut_hz": 150, "high_cut_hz": 6000, "duck_db": 6}
CASES = {
    "level": {"level": lvl},
    "double": {"double": {"mode": "wide", "db": -6, "low_cut_hz": 200, "high_cut_hz": 5000}},
    **{f"mod {m}": {"mod": {"mode": m}} for m in ("ce2", "ce1", "jc120", "tri", "dimension", "flanger", "phaser")},
    "delay digital": {"delay": dly},
    "delay tape": {"delay": dly | {"type": "tape"}},
    "delay bbd": {"delay": {"type": "bbd", "time": 300}},
    "reverb": {"reverb": rev},
    "all": {"level": lvl, "double": {}, "mod": {"mode": "tri"}, "delay": dly | {"type": "tape"}, "reverb": rev},
}
exported = json.loads((Path.home() / "Music/fcb-rig/rigd/config.json").read_text())
base = {"plugin": "", "guitar_port": "", "out_ports": ["", ""], "instances": [],
        "ccs": {"control_channel": 0, "select": 81, "tuner_mute": 29, "harmony": 25}}
KNOBS = ["3@level.low_cut_hz=400", "4@delay.high_cut_hz=2500", "5@reverb.high_cut_hz=3000", "6@double.low_cut_hz=20",
         "7@delay.low_cut_hz=600", "8@level.low_cut_hz=20", "9@level.low_cut_hz=150", "10@delay.high_cut_hz=20000"]
rows, bad = [], 0


def fx_case(name, presets, events, other=None):
    global bad
    paths = []
    for tag, rigd, ps in (("rust", RUST, presets), ("blood", BLOOD, other or presets)):
        cfg = S / f"{tag}.json"
        cfg.write_text(json.dumps(base | {"fx": {"start": 0, "irs": [{"name": "room", "file": str(S / "room.wav"), "seconds": 2.0}], "presets": ps}}))
        paths.append(S / f"{tag}.wav")
        run(rigd, "fx", "render", cfg, S / "in.wav", paths[-1], *events)
    r = compare(*paths)
    rows.append(["fx render", name, r[0], r[1], f"{r[2]:.1f}", f"{r[3]:.1f}"])
    print(*rows[-1], flush=True)
    return r[1]


for name, p in CASES.items():
    bad += fx_case(name, [{"pc": 0} | p], [])
    bad += fx_case(name + ", knobs moving", [{"pc": 0} | p], KNOBS)
four = [{"pc": k, "level": lvl, "delay": dly | {"time": 200 + 90 * k, "high_cut_hz": 3000 + 900 * k}, "reverb": rev | {"high_cut_hz": 4000 + 1000 * k}} for k in range(4)]
bad += fx_case("a new preset every second", four, [f"{s}@C0:{s % 4:02X}" for s in range(1, 14)])
off = copy.deepcopy(CASES["all"])
off["level"]["low_cut_hz"] = 80.08
control = fx_case("CONTROL: low cut 0.1 % off (must differ)", [{"pc": 0} | CASES["all"]], [], [{"pc": 0} | off])

if "--rig" in sys.argv:
    cfg = exported
    cfg["fx"] = {"start": 0, "irs": [{"name": "room", "file": str(S / "room.wav"), "seconds": 2.0}], "presets": [{"pc": 0} | CASES["all"]]}
    (S / "rig.json").write_text(json.dumps(cfg))
    for inst in ("heavy", "clean"):
        for tag, rigd in (("rust", RUST), ("rust2", RUST), ("blood", BLOOD)):
            run(rigd, "render", S / "rig.json", inst, S / "di.wav", S / f"rig-{tag}.wav", *KNOBS)
        for other in ("rust2", "blood"):
            r = compare(S / "rig-rust.wav", S / f"rig-{other}.wav")
            rows.append(["render", f"{inst}: Rust against {'itself' if other == 'rust2' else 'Blood'}", r[0], r[1], f"{r[2]:.1f}", f"{r[3]:.1f}"])
            print(*rows[-1], flush=True)
with open(OUT, "w", newline="") as f:
    csv.writer(f).writerows([["command", "case", "samples", "samples_that_differ", "largest_difference_dbfs", "peak_dbfs"], *rows])
print("fx render:", "PASS" if not bad and control else "FAIL", f"({bad} samples differ, control {control})")
