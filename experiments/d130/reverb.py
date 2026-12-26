"""D130: the Blood reverb against main's rigd, with the owner's presets and their impulse responses.

  uv run experiments/d130/reverb.py MAIN_RIGD BLOOD_RIGD SCRATCH OUT.csv

Limit, the plan's: no sample further than -120 dBFS from Rust's. The control is the same Rust with the reverb a hair louder,
so that it ends at -119. The exported config is read, never written. Synthetic input. Refuses while the rig runs.
"""
# /// script
# dependencies = ["numpy", "soundfile"]
# ///
import copy, csv, json, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import quiet  # noqa: E402

MAIN, BLOOD, S, OUT = sys.argv[1], sys.argv[2], Path(sys.argv[3]).resolve(), sys.argv[4]
LIMIT = -120.0
SR = 48000
rng = np.random.default_rng(130)
t = np.arange(12 * SR)
x = 0.35 * rng.normal(size=t.size) * np.exp(-(t % 12000) / 4000) + 0.4 * np.sin(2 * np.pi * np.cumsum(82 * 2 ** (np.floor(t / 24000) % 24 / 12)) / SR) * np.exp(-(t % 24000) / 9000)
x[6 * SR:] = 0
x = np.stack([x, 0.9 * np.roll(x, 7)], 1)
x *= 0.89 / np.abs(x).max()
sf.write(S / "in.wav", x.astype("float32"), SR, subtype="FLOAT")
cfg = json.loads((Path.home() / "Music/fcb-rig/rigd/config.json").read_text())
fx = cfg["fx"]


def render(rigd, name, f, events):
    c, o = S / f"{name}.json", S / f"{name}.wav"
    c.write_text(json.dumps(cfg | {"fx": f}))
    quiet.refuse("d130 reverb")
    p = subprocess.run([rigd, "fx", "render", c, S / "in.wav", o, *events], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr[-500:]
    assert (rigd == BLOOD) == ("all from Blood" in p.stderr), p.stderr
    y = sf.read(o, dtype="float32", always_2d=True)[0].astype(float)
    o.unlink()
    return y


def db(v):
    return 20 * np.log10(np.abs(v).max() + 1e-15)


def case(k, name, f, events=(), other=None):
    a = render(MAIN, f"{k}a", f, events)
    b = render(MAIN if other else BLOOD, f"{k}b", other or f, events)
    rev = render(MAIN, f"{k}c", f | {"presets": [strip(p) for p in f["presets"]]}, events)
    d = a - b
    return [name, f"{db(d):.1f}", f"{10 * np.log10((d ** 2).mean() + 1e-30):.1f}", f"{db(a - rev):.1f}", f"{db(a):.1f}"]


def strip(p):
    """The same preset without its reverb."""
    p = copy.deepcopy(p)
    p.pop("reverb", None)
    if isinstance(p.get("lead"), dict):
        p["lead"].pop("reverb", None)
    return p


presets = fx["presets"]
jobs = [(f"preset {i + 1}", fx | {"start": p["pc"], "presets": [p]}, ()) for i, p in enumerate(presets) if p.get("reverb")]
pcs = [p["pc"] for p in presets if p.get("reverb")]
for every in (0.7, 0.31):
    for start in (0, 11, 23):
        at = np.arange(every, 11, every)
        jobs.append((f"another preset every {every} s, mid-tail, from {start}", fx, [f"{s:.2f}@C0:{pcs[(start + j) % len(pcs)]:02X}" for j, s in enumerate(at)]))
with ThreadPoolExecutor(8) as pool:
    rows = list(pool.map(lambda j: case(j[0], *j[1]), enumerate(jobs)))
    loud = max(rows, key=lambda r: float(r[3]))
    k = rows.index(loud)
    f = copy.deepcopy(jobs[k][1])
    hair = 20 * np.log10(1 + 10 ** ((-119 - float(loud[3])) / 20))
    for p in f["presets"]:
        if p.get("reverb"):
            p["reverb"]["db"] = p["reverb"].get("db", -15) + hair
    control = case(999, f"CONTROL: Rust, the reverb of '{loud[0]}' {hair:.6f} dB louder (must fail)", jobs[k][1], jobs[k][2], f)
with open(OUT, "w", newline="") as o:
    csv.writer(o).writerows([["case", "largest_difference_dbfs", "rms_difference_dbfs", "reverb_peak_dbfs", "peak_dbfs"], *rows, control])
worst = max(rows, key=lambda r: float(r[1]))
print(len(rows), "cases, worst:", *worst)
print("worst mid-tail:", *max((r for r in rows if "mid" in r[0]), key=lambda r: float(r[1])))
print(*control)
print("PASS" if float(worst[1]) <= LIMIT < float(control[1]) else "FAIL")
