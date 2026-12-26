"""rigsim.py's bus and measurements, guitar_match.py and quiet.py next to the port, on made-up audio and any DI WAVs given.

    HOME=SCRATCH/home python blood/golden/presets/bench.py SCRATCH GOLDEN MATCH [WAV ...]

GOLDEN and MATCH are `presets.golden.main` and `presets.bench.main`, built. The WAVs are only read.
Set before the first run: numbers the old code rounds (levels to 0.01 dB, matches to 0.1 dB, counts, names, words) must be equal.
Samples may differ by 1e-9 of full scale, and unrounded dB by 1e-9 dB: numpy's transform and sums add in another order, which
moves the last few of a double's 53 bits, and 1e-9 is still a hundred thousand times finer than a rounding step.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

scratch, blood, program = Path(sys.argv[1]).resolve(), sys.argv[2], Path(sys.argv[3]).resolve()
wavs = sys.argv[4:]
top = Path(__file__).resolve().parents[3]
os.environ["RIGSIM_CACHE"] = str(scratch / "sim")
sys.path.insert(0, str(top))
import guitar_match as gm  # noqa: E402
import quiet  # noqa: E402
import rigsim as rs  # noqa: E402

work = scratch / "bench"
shutil.rmtree(work, ignore_errors=True)
work.mkdir(parents=True)
rng = np.random.default_rng(7)
SR = 48000
wrong = checks = 0
worst = {}


def put(name, x):
    (work / f"{name}.f64").write_bytes(np.asarray(x, "<f8").tobytes())


def got(name):
    return np.frombuffer((work / f"{name}.f64").read_bytes(), "<f8")


def same(what, a, b):
    global wrong, checks
    checks += 1
    if a != b:
        wrong += 1
        print("DIFFERENT", what, "\n  old:", str(a)[-500:], "\n  new:", str(b)[-500:])


def near(kind, what, a, b, limit=1e-9):
    global wrong, checks
    checks += 1
    a, b = np.asarray(a, float), np.asarray(b, float)
    off = float(np.abs(a - b).max()) if a.shape == b.shape and a.size else (0.0 if a.shape == b.shape else np.inf)
    worst[kind] = max(worst.get(kind, 0.0), off)
    if not off <= limit:
        wrong += 1
        print("DIFFERENT", what, "by", off)


def play(notes, gain=1.0, tilt=0.0, hum=1e-4, each=0.4):
    """Plucked strings: decaying harmonics that run sharp, with a pickup's tilt."""
    n = int(each * SR)
    t = np.arange(n) / SR
    out = []
    for m in notes:
        f0, x = 440 * 2 ** ((m - 69) / 12), np.zeros(n)
        for k in range(1, 30):
            f = k * f0 * (1 + 3e-5 * k * k)
            if f > 10000:
                break
            x += np.sin(2 * np.pi * f * t + rng.uniform(0, 6)) * 10 ** ((-1.1 * k + tilt * np.log2(f / 500)) / 20) * np.exp(-t * (1.5 + 0.25 * k))
        out.append(x * np.minimum(t * 400, 1) * rng.uniform(0.7, 1.0))
    x = np.concatenate(out)
    return gain * x / np.abs(x).max() * 0.5 + hum * rng.standard_normal(len(x))


OPEN = [35, 40, 45, 50, 55, 59, 64]
takes = {
    "jp": play(OPEN * 2 + [47, 52, 57, 62, 67] * 2), "bright": play(OPEN * 3 + [47, 52], 0.4, 3.0), "dark": play(OPEN * 5, 1.4, -4.0),
    "neighbors": play([m + 1 for m in OPEN] * 4, 0.7), "two": play([m + 2 for m in OPEN] * 2, 0.7), "far": play([80, 81, 83] * 3), "hiss": 0.002 * rng.standard_normal(SR * 3),
    "rang": np.concatenate([1e-4 * rng.standard_normal(SR * 2), play([40], 0.1)]), "short": 1e-4 * rng.standard_normal(3000), "tiny": np.full(1000, 1e-3),
    "clipped": np.clip(play(OPEN * 2, 3.0), -1, 1),
}
for i, w in enumerate(wavs):
    x, rate = gm.read_wav(w)
    takes[f"wav{i}"] = x[4 * SR:12 * SR]  # short, so the check is
for n, x in takes.items():
    put(n, x)
jp = takes["jp"]
stereo = {"plain": (jp, jp), "wide": (jp, np.roll(jp, 200) * 0.3), "loud": (jp * 4, takes["dark"][:len(jp)] if len(takes["dark"]) >= len(jp) else jp * 3),
          "noise": (0.5 * rng.standard_normal(SR * 2), 0.1 * rng.standard_normal(SR * 2)), "one": (jp[:SR], np.zeros(SR)), "brief": (jp[:9000], jp[:9000])}
if wavs:
    x = takes["wav0"][:4 * SR]
    stereo["wav"] = (x, 0.7 * x)
ir = (rng.standard_normal(9000) * np.exp(-np.arange(9000) / 1500) * 0.05, rng.standard_normal(9000) * np.exp(-np.arange(9000) / 900) * 0.05)
put("ir.l", ir[0])
put("ir.r", ir[1])
ask, old = {"stereo": [], "takes": list(takes), "pairs": [], "fits": []}, {}
for i, (n, (a, b)) in enumerate(stereo.items()):
    b = b[:len(a)]
    a = a[:len(b)]
    put(f"{n}.l", a)
    put(f"{n}.r", b)
    stages = [{"mix": 0.25, "irs": "ir"}, {"mix": 1.0, "irs": "ir"}][: i % 3]
    cut = [0.0, 7000.0, 2500.0, 12000.0][i % 4]
    ask["stereo"].append({"name": n, "stages": stages, "hicut": cut})
    y = rs.high_cut(rs.daw_tails(np.stack([a, b], axis=1).astype(float), [{"mix": s["mix"], "irs": ir} for s in stages]), cut)
    lim = rs.limiter(y)
    old[n] = y, lim, rs.volume_headroom(y), rs.measure(lim), rs.k_weight(lim)
prints = {n: gm.fingerprint(x) for n, x in takes.items()}
shipped = json.loads((top / "rigs/guitars/jp70.fingerprint.json").read_text())
fp = lambda n: json.loads(json.dumps(prints[n]))
couples = [(fp(a), fp(b)) for a, b in (("jp", "jp"), ("bright", "jp"), ("dark", "jp"), ("neighbors", "jp"), ("two", "jp"), ("far", "jp"), ("hiss", "jp"), ("jp", "hiss"), ("clipped", "jp"), ("tiny", "jp"))]
couples += [(fp(n), shipped) for n in ("bright", "dark", *[f"wav{i}" for i in range(len(wavs))])]
ask["pairs"] = [{"new": a, "ref": b} for a, b in couples]
for _ in range(12):
    ask["fits"].append({"target": (rng.standard_normal(21) * rng.choice([1, 4, 12])).tolist(), "weights": rng.uniform(0.1, 3, 21).tolist()})
eq, freqs = [3.0, -2.5, 0.0, 6.0, -6.0, 1.5], np.geomspace(10, 23900, 200)
ask |= {"eq": eq, "freqs": freqs.tolist()}
ask["lines"] = ["12 rigd run /x/config.json", "12 /usr/bin/rigd run", "12 [rigd]", "12 rigd render x run", "12 rigd bench x y run", "12 qtractor", "12 /usr/bin/qtractor rig.qtr", "12 rigd --rt run", "12", "", "9 rigd click"]
odd = takes["jp"][:30011]
put("odd", odd)
(work / "ask.json").write_text(json.dumps(ask))
r = subprocess.run([blood, "--bench", str(work)], capture_output=True, text=True)
if r.returncode:
    sys.exit((r.stdout + r.stderr)[-3000:])
new = json.loads((work / "answer.json").read_text())
for n, (y, lim, volume, m, k) in old.items():
    near("samples", (n, "tails and High Cut"), y[:, 0], got(f"{n}.cut"))
    near("samples", (n, "limiter"), lim[:, 1], got(f"{n}.limited"))
    near("samples", (n, "K-weighting"), k[:, 0], got(f"{n}.k"))
    same((n, "volume"), [list(v) for v in volume.values()], new[n]["volume"])
    same((n, "measure"), [m[c] for c in ("lufs", "peak_dbfs", "left_lufs", "right_lufs", "crest_db", "centroid_hz", *rs.EDGES)], new[n]["measure"])
for n, g in zip(takes, new["takes"]):
    a, at = gm.attacks(takes[n], times=True)
    near("dB", (n, "attacks"), np.stack([a, at], axis=1).ravel(), g["attacks"])
    same((n, "fingerprint"), json.dumps(prints[n]), json.dumps(g["fingerprint"]))
    same((n, "gate"), sorted(gm.noise_gate(takes[n]).items()), sorted(g["gate"].items()))


def undated(d):
    return json.dumps(d | {"at": "now"}, sort_keys=True)


for i, ((a, b), g) in enumerate(zip(couples, new["pairs"])):
    same((i, "compare"), undated(gm.compare(a, b)), undated(g["compare"]))
    same((i, "calibrate"), undated(gm.calibrate(a, b)), undated(g["calibrate"]))
    same((i, "calibrate, a take of its own"), undated(gm.calibrate(a, b, a)), undated(g["toned"]))
    same((i, "calibrate, with the tone"), undated(gm.calibrate(a, b, b)), undated(g["phrase"]))
for q, g in zip(ask["fits"], new["fits"]):
    near("dB", "fit_bands", gm.fit_bands(q["target"], q["weights"]), g)
near("dB", "response_db", gm.response_db(eq, freqs), new["curve"])
near("samples", "apply_match", gm.apply_match(odd, {"gain_db": 2.5, "eq_db": eq}), got("odd.matched"))
same("hosting", [quiet.hosting(x) for x in ask["lines"]], new["hosting"])
same("why", quiet.why("a bench"), new["why"])
gm.write_wav(work / "a b.wav", takes["bright"][:SR * 6])
args = [str(work / "a b.wav"), *wavs[:1]]
said = {}
for side, cmd in (("old", [sys.executable, str(top / "guitar_match.py")]), ("new", [str(program)])):
    p = subprocess.run([*cmd, "fingerprint", str(work / f"{side}.json"), *args], capture_output=True, text=True)
    c = subprocess.run([*cmd, "compare", str(top / "rigs/guitars/jp70.fingerprint.json"), *args], capture_output=True, text=True)
    lost = subprocess.run([*cmd, "fingerprint"], capture_output=True, text=True)
    said[side] = p.returncode, p.stdout.replace(f"{side}.json", "X"), (work / f"{side}.json").read_text(), [x for x in c.stdout.splitlines() if '"at"' not in x], lost.returncode
for what, a, b in zip(("exit", "words", "fingerprint", "compare", "usage exit"), said["old"], said["new"]):
    same(("command line", what), a, b)
print("furthest apart:", {k: f"{v:.1e}" for k, v in worst.items()}, "allowed 1e-9;", f"{len(takes)} takes, {len(couples)} pairs, {len(stereo)} mixes")
print(f"{checks} checks, {wrong} wrong")
sys.exit(wrong != 0)
