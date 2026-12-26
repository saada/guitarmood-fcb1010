"""One rigd with RIGD_DSP_LIB and without it, offline, bit by bit: python blood/dsp/parity/rigd.py RIGD LIBDSP.so SCRATCH [LIBRIGFX.so]

Made-up notes through `rigd shift`, `rigd ears` and `rigd render` (the exported config, read only, with a scratch HOME) at
TUNING -4 and 0 and with TUNING moving, a Program Change every second. TONE3000 is in the render, so each case first
compares Rust with itself. With the effects library too, it's both on against both off instead: without the
reverb the same bits, with it no sample further off than 1e-6 (-120 dBFS). Refuses while the rig runs. Needs numpy.
"""
import json, os, struct, subprocess, sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import quiet  # noqa: E402

SR = 48000
RIGD, LIB, S = sys.argv[1], sys.argv[2], Path(sys.argv[3]).resolve()
FX = sys.argv[4] if len(sys.argv) > 4 else ""
(S / "home/.config").mkdir(parents=True, exist_ok=True)
ENV = {k: v for k, v in os.environ.items() if k not in ("RIGD_DSP_LIB", "RIGD_FX_LIB")} | {
    "HOME": str(S / "home"), "XDG_CONFIG_HOME": str(S / "home/.config"), "LV2_PATH": f"{Path.home()}/.lv2:/usr/lib/lv2:/usr/local/lib/lv2"}


def run(blood, *args):
    quiet.refuse("dsp parity")
    p = subprocess.run(["nice", "-n", "19", RIGD, *map(str, args)], env=ENV | ({"RIGD_DSP_LIB": LIB, "RIGD_FX_LIB": FX} if blood else {}),
                       capture_output=True, text=True, timeout=120)
    if p.returncode or blood != ("onsets from Blood" in p.stderr) or "trapped" in p.stdout + p.stderr:
        sys.exit(f"{args[:2]} blood={blood}: {p.returncode} {p.stderr[-600:]}")
    if FX and args[0] == "render" and '"fx"' in Path(args[1]).read_text() and blood != ("all from Blood" in p.stderr):
        sys.exit(f"{args[:2]}: the effects library: {p.stderr[-600:]}")
    return p.stdout


def read(path):
    """The samples of a float WAV as rigd writes it."""
    b = Path(path).read_bytes()
    at = b.index(b"data", 12)
    return np.frombuffer(b[at + 8:at + 8 + struct.unpack("<I", b[at + 4:at + 8])[0]], "<f4")


def differ(a, b):
    x, y = (read(p) for p in (a, b))
    return x.size, int((x.view(np.uint32) != y.view(np.uint32)).sum()) if x.shape == y.shape else x.size, float(np.abs(x).max()), float(np.abs(x.astype(float) - y).max()) if x.shape == y.shape else 9.0


rng = np.random.default_rng(7)
n = 10 * SR
t = np.arange(n)
f = 61.74 * 2 ** ((t // 12000 * 5 % 24) / 12)
x = 0.3 * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-(t % 12000) / 5000) + 0.1 * rng.normal(size=n) * np.exp(-(t % 12000) / 300)
di = x.astype("<f4").tobytes()
(S / "di.wav").write_bytes(b"RIFF" + struct.pack("<I4s4sIHHIIHH4sI", 36 + len(di), b"WAVE", b"fmt ", 16, 3, 1, SR, 4 * SR, 4, 32, b"data", len(di)) + di)
bad = 0
if FX:
    cfg = json.loads((Path.home() / "Music/fcb-rig/rigd/config.json").read_text()) | {"downshift": "rigd"}
    dry = {k: v for k, v in cfg.items() if k != "fx"}
    no_reverb = cfg | {"fx": cfg["fx"] | {"presets": [{k: ({a: b for a, b in v.items() if a != "reverb"} if k == "lead" else v)
                                                       for k, v in p.items() if k != "reverb"} for p in cfg["fx"]["presets"]]}}
    midi = ["F4:3C", "4.2@F4:40", "6.1@F4:39", *(f"{s}@C{c}:{s % 10:02X}" for s in range(1, 10) for c in (0, 1))]
    for name, c, limit in (("no effects", dry, 0), ("no reverb", no_reverb, 0), ("all of them", cfg, 1e-6)):
        (S / "rig.json").write_text(json.dumps(c))
        for inst in ("heavy", "clean"):
            for b in (0, 1):
                run(b, "render", S / "rig.json", inst, S / "di.wav", S / f"{b}.wav", *midi)
            size, d, peak, worst = differ(S / "0.wav", S / "1.wav")
            bad += worst > limit
            print(f"{inst}, {name}: {d} of {size} samples differ, by {20 * np.log10(worst + 1e-30):.1f} dBFS at most; peak {peak:.3f}", flush=True)
    sys.exit(print("PASS" if not bad else "FAIL") or bool(bad))
for st in (-4, 0, -12):
    for b in (0, 1):
        run(b, "shift", S / "di.wav", S / f"{b}.wav", st)
    size, d, *_ = differ(S / "0.wav", S / "1.wav")
    bad += d
    print(f"rigd shift {st}: {d} of {size} samples differ")
rust, blood = (run(b, "ears", "onsets", S / "di.wav") for b in (0, 1))
bad += rust != blood
print(f"rigd ears onsets: {len(rust.splitlines())} onsets, {'the same text' if rust == blood else 'DIFFERENT'}")
rust, blood = ([json.loads(q) for q in run(b, "ears", "tuner", S / "di.wav").splitlines()] for b in (0, 1))
off = [k for k, (p, q) in enumerate(zip(rust, blood)) if p["db"] != q["db"] or abs(p["hz"] - q["hz"]) > 1e-6]
bad += len(off) + (len(rust) != len(blood))
print(f"rigd ears tuner: {len(off)} of {len(rust)} readings differ")

cfg = json.loads((Path.home() / "Music/fcb-rig/rigd/config.json").read_text())
cfg["downshift"] = "rigd"
(S / "rig.json").write_text(json.dumps(cfg))
changes = [f"{s}@C{c}:{(3 * s) % 8:02X}" for s in range(1, 10) for c in (0, 1)]
tuning = lambda st: f"F4:{st + 64:02X}"  # noqa: E731
moving = [tuning(-4), f"2.5@{tuning(0)}", f"4.2@{tuning(-7)}", f"6.1@{tuning(-4)}", f"8@{tuning(0)}"]
for name, midi in (("TUNING -4", [tuning(-4)]), ("TUNING 0", [tuning(0)]), ("TUNING moving", moving)):
    for inst in ("heavy", "clean"):
        for tag, b in (("a", 0), ("b", 0), ("c", 1)):
            run(b, "render", S / "rig.json", inst, S / "di.wav", S / f"{tag}.wav", *midi, *changes)
        size, same, peak, _ = differ(S / "a.wav", S / "b.wav")
        _, d, *_ = differ(S / "a.wav", S / "c.wav")
        bad += d
        print(f"rigd render {inst}, {name}: {d} of {size} samples differ (Rust with itself {same}), peak {peak:.3f}", flush=True)
print("PASS" if not bad else "FAIL")
sys.exit(bool(bad))
