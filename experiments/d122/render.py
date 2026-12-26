# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "scipy", "soundfile"]
# ///
"""D122 through the whole rig: Train of Thought's amp (`rigd render`, D117's configs), the guitar at -4 by
TONE3000's shifter (today) and by rigd's own (`"downshift": "rigd"`), and unshifted. Offline; reads the live
config's tails and states, writes none. Refuses to start while the rig is live.

  D122=SCRATCH D117=D117-SCRATCH uv run experiments/d122/render.py    -> SCRATCH/render.csv, SCRATCH/wav/*.wav

plk: the chain with amp and cab empty, so the pick noise is measurable: each pluck's delay against the
unshifted chain's. Chords: energy off the harmonic grid through the amp (the amp's own distortion of a power
chord is harmonic on f0/2, the lower note's octave below, so what's off it is the shifter's)."""
import csv
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bench as b  # noqa: E402

S, S117 = Path(os.environ["D122"]), Path(os.environ["D117"])
RIGD = os.environ.get("RIGD", str(S / "target/release/rigd"))
DOWN4 = "F4:3C"  # the broadcast's retune, -4 (midi.rs PITCH)
ENV = os.environ | {"HOME": str(S117 / "home"), "XDG_CONFIG_HOME": str(S117 / "home/.config"), "LV2_PATH": f"{Path.home()}/.lv2:/usr/lib/lv2"}


def render(cfg, di, tag, down=None, midi=(), rigd=RIGD):
    if b.live():
        sys.exit("the rig is live")
    c = json.loads((S117 / f"cfg/{cfg}/config.json").read_text())
    if down:
        c["downshift"] = down
    p = S / f"cfg-{tag}.json"
    p.write_text(json.dumps(c))
    out = S / f"wav/{tag}.wav"
    r = subprocess.run(["nice", "-n19", rigd, "render", str(p), "heavy", str(di), str(out), *midi], env=ENV, capture_output=True, text=True)
    p.unlink()
    if r.returncode:
        sys.exit(r.stdout[-800:] + r.stderr[-800:])
    return sf.read(out)[0][36000:]


def grid_off(y, f0, a=1.2, z=3.2):
    seg = y[int(a * b.R):int(z * b.R), 0]
    N = 1 << 18
    P = np.abs(np.fft.rfft(seg * np.blackman(len(seg)), N)) ** 2
    f = np.fft.rfftfreq(N, 1 / b.R)
    s = (f > 40) & (f < 6000)
    near = np.abs(f / f0 - np.round(f / f0)) * f0 < 5
    return round(float(10 * np.log10(P[s & ~near].sum() / P[s].sum())), 1)


def main():
    (S / "wav").mkdir(exist_ok=True)
    rows = []
    ways = {"unshifted": (None, ()), "today -4": (None, (DOWN4,)), "rigd -4": ("rigd", (DOWN4,))}
    # the chain without an amp
    x, at = b.material()["plucks"]
    x2, at2 = b.material()["re-picked"]
    for name, (x, at) in {"plucks": (x, at), "re-picked": (x2, at2)}.items():
        di = S / f"wav/di-{name}.wav"
        sf.write(di, x.astype(np.float32), b.R, subtype="FLOAT")
        base = None
        for way, (down, midi) in ways.items():
            y = render("36-plk-blank-p0", di, f"blank-{name}-{way.replace(' ', '')}", down, midi)[:, 0]
            ratio = 1.0 if way == "unshifted" else 2 ** (-4 / 12)
            d, missed, doubled = b.attacks(x * np.abs(y).max() / np.abs(x).max(), y, at, ratio)
            base = np.median(d) if base is None else base
            rows.append({"what": f"{name}, no amp: added delay ms", "way": way, "median": round(float(np.median(d) - base), 2), "p90": round(float(np.percentile(d, 90) - base), 2),
                         "worst": round(float(d.max() - base), 1), "missed": missed, "doubled": doubled, "of": len(at), "chain ms": round(float(base), 2)})
            print(rows[-1], flush=True)
    # a held power chord, harmonic to the last digit, through the amp
    t = np.arange(4 * b.R) / b.R
    note = lambda f: sum(np.sin(2 * np.pi * f * k * t + k) * np.exp(-t * (1.2 + .25 * k)) / k for k in range(1, 25) if f * k < 9000)
    for name, f in (("E5", 82.41), ("B5 low", 61.74)):
        x = np.r_[np.zeros(b.R // 2), note(f) + note(f * 1.5) + note(2 * f)]
        di = S / f"wav/di-{name.replace(' ', '')}.wav"
        sf.write(di, (0.3 * x / np.abs(x).max()).astype(np.float32), b.R, subtype="FLOAT")
        for way, (down, midi) in ways.items():
            y = render("36-solo-p0-m0", di, f"tot-{name.replace(' ', '')}-{way.replace(' ', '')}", down, midi)
            rows.append({"what": f"{name} through Train of Thought: off the grid dB", "way": way, "median": grid_off(y, f / 2 * (1 if way == "unshifted" else 2 ** (-4 / 12)))})
            print(rows[-1], flush=True)
    # a state that starts at -4 (what a build writes after TUNING -4): taken over at the start, no message sent
    y = render("36-solo-p-4-m0", S / "wav/di-E5.wav", "tot-E5-rigd-4-from-state", "rigd")
    rows.append({"what": "E5 through Train of Thought: off the grid dB", "way": "rigd -4 from the saved state", "median": grid_off(y, 82.41 / 2 * 2 ** (-4 / 12))})
    print(rows[-1], flush=True)
    # off: this binary against the one before D122 (RIGD_BASE), and that one against itself. The left channel:
    # the right one is TONE3000's own doubler, whose drift is random, so two runs of one binary differ there
    base = os.environ.get("RIGD_BASE")
    if base:
        for way, midi in (("unshifted", ()), ("-4 by TONE3000", (DOWN4,))):
            y = [render("36-solo-p0-m0", b.DI / "di-ref.wav", f"null-{i}", None, midi, r)[:, 0] for i, r in enumerate((base, base, RIGD))]
            db = lambda d: round(float(20 * np.log10(np.abs(d).max() + 1e-12)), 1)
            rows.append({"what": "downshift absent, new rigd minus old, left, peak dBFS (worst: old minus old)", "way": way, "median": db(y[2] - y[0]), "worst": db(y[1] - y[0])})
            print(rows[-1], flush=True)
        for i in range(3):
            (S / f"wav/null-{i}.wav").unlink()
    # the owner's playing through the amp, to hear
    for name, (x, _) in b.played().items():
        di = S / f"wav/di-{name.replace(' ', '')}.wav"
        sf.write(di, x.astype(np.float32), b.R, subtype="FLOAT")
        ref = None
        for way, (down, midi) in ways.items():
            y = render("36-solo-p0-m0", di, f"tot-{name.replace(' ', '')}-{way.replace(' ', '')}", down, midi)
            if way == "today -4":
                ref = b.thirds(y[:, 0])
            if way == "rigd -4":
                d = b.thirds(y[:, 0]) - ref
                rows.append({"what": f"{name} through Train of Thought: rigd against today, thirds 80 Hz-8 kHz", "way": way, "median": round(float(d.mean()), 2),
                             "worst": round(float(np.abs(d - d.mean()).max()), 2)})
                print(rows[-1], flush=True)
    with (S / "render.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, ["what", "way", "median", "p90", "worst", "missed", "doubled", "of", "chain ms"], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
