"""D129: from an edit of one line of the delay to rigd playing it, today's way (Rust) and with the Blood library.

  uv run experiments/d129/edit.py MAIN_RIG_HOST MAIN_TARGET RIGD BLOOD SCRATCH OUT.csv

MAIN_RIG_HOST: a copy of main's rig-host, built once into MAIN_TARGET. RIGD: this branch's binary.
Each round writes a new value, builds, starts rigd and renders half a second. It counts only if the sound changed.
Not in it: starting the live rig with its TONE3000s, which is the same both ways. Refuses while the rig runs.
"""
# /// script
# dependencies = ["numpy", "soundfile"]
# ///
import csv, json, os, re, shutil, statistics, subprocess, sys, time
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import quiet  # noqa: E402

MAIN, TARGET, RIGD, BLOOD, S, OUT = [Path(p).resolve() for p in sys.argv[1:7]]
S.mkdir(parents=True, exist_ok=True)
shutil.rmtree(S / "blood", ignore_errors=True)
shutil.copytree(ROOT / "blood", S / "blood")
x = np.random.default_rng(129).normal(size=(24000, 2)) * 0.1
sf.write(S / "in.wav", x.astype("float32"), 48000, subtype="FLOAT")
cfg = json.loads((Path.home() / "Music/fcb-rig/rigd/config.json").read_text())
cfg["fx"] = {"start": 0, "irs": [], "presets": [{"pc": 0, "delay": {"type": "tape", "time": 100, "mod_ms": 3}}]}
(S / "cfg.json").write_text(json.dumps(cfg))
cargo = [Path.home() / ".cargo/bin/cargo", "build", "--release", "--locked", "--offline", "-q"]
WAYS = {
    "Rust, all of rigd": (MAIN / "src/fx/delay.rs", cargo, MAIN, {"CARGO_TARGET_DIR": str(TARGET)}, TARGET / "release/rigd"),
    "Blood library": (S / "blood/rigfx/delay.blood", [BLOOD, "build", "rigfx", "--release", "--emit", "cdylib", "-o", S / "fx.so"], S / "blood",
                      {"BLOOD_CACHE_MAX_GB": "2", "RIGD_FX_LIB": str(S / "fx.so")}, RIGD),
}
rows, last, k = [], {}, 0
for i in range(5):
    for way, (src, build, cwd, env, rigd) in WAYS.items():
        quiet.refuse("d129 edit")
        env = os.environ | env
        k += 1
        text, n = re.subn(r"0\.27\d* \* sine", f"0.27{k:03d} * sine", src.read_text())
        assert n == 1
        t0 = time.perf_counter()
        src.write_text(text)
        subprocess.run(build, cwd=cwd, env=env, check=True, stdout=subprocess.DEVNULL)
        t1 = time.perf_counter()
        p = subprocess.run([rigd, "fx", "render", S / "cfg.json", S / "in.wav", S / "out.wav"], env=env, check=True, capture_output=True, text=True)
        t2 = time.perf_counter()
        assert ("from Blood" in p.stderr) == (way == "Blood library"), p.stderr
        y = sf.read(S / "out.wav", dtype="float32")[0].tobytes()
        assert last.get(way) != y, "the edit didn't reach the sound"
        last[way] = y
        if i:  # the first round warms both caches
            rows.append([way, i, f"{t1 - t0:.3f}", f"{t2 - t1:.3f}", f"{t2 - t0:.3f}"])
with open(OUT, "w", newline="") as f:
    csv.writer(f).writerows([["way", "round", "build_s", "start_and_render_s", "total_s"], *rows])
for way in WAYS:
    v = [float(r[4]) for r in rows if r[0] == way]
    print(f"{way}: median {statistics.median(v):.2f} s ({min(v):.2f}-{max(v):.2f})")
