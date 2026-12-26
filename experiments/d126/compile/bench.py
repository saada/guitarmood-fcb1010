"""D126 compile times: one line of the same filter changed, in Rust and in Blood, alone and inside rigd.

  uv run experiments/d126/compile/bench.py BLOOD SCRATCH OUT.csv

Works on copies in SCRATCH. Every timed build must produce a different binary from the one before. Refuses while the rig runs.
"""
import csv, hashlib, os, re, shutil, statistics, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import quiet  # noqa: E402

BLOOD, S, OUT = sys.argv[1], Path(sys.argv[2]).resolve(), sys.argv[3]
N = 3
shutil.rmtree(S / "src", ignore_errors=True)
shutil.copytree(ROOT / "rig-host", S / "src/rig-host", ignore=shutil.ignore_patterns("target"))
shutil.copytree(ROOT / "blood", S / "src/blood")
shutil.copy(Path(__file__).parent / "cut.rs", S / "src/cut.rs")
DSP, CUT, ALONE = S / "src/rig-host/src/fx/dsp.rs", S / "src/blood/cut/cut.blood", S / "src/cut.rs"
bin_ = Path.home() / ".cargo/bin"
ENV = os.environ | {"BLOOD": BLOOD, "BLOOD_CACHE_MAX_GB": "2", "CARGO_TARGET_DIR": str(S / "target"), "PATH": f"{bin_}:{os.environ['PATH']}"}
count = 0


def edit(path):
    """The glide's rate: one line, a new value each time."""
    global count
    count += 1
    text = path.read_text()
    new, k = re.subn(r"0\.08\d*(f32)?( \* \((?:self|c)\.to)", lambda m: f"0.08{count:03d}{m[1] or ''}{m[2]}", text)
    assert k == 1 and new != text
    path.write_text(new)


def sh(cmd, cwd):
    quiet.refuse("d126 compile times")
    t = time.perf_counter()
    p = subprocess.run(cmd, cwd=cwd, env=ENV, capture_output=True, text=True)
    s = time.perf_counter() - t
    if p.returncode:
        sys.exit(f"{cmd}: {p.stderr[-1500:]}")
    return s


digest = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
cargo, rig, blood = str(bin_ / "cargo"), S / "src/rig-host", S / "src/blood"
rustc = [str(bin_ / "rustc"), "--crate-type", "staticlib", "-C", "opt-level=3", "-C", "panic=abort", str(ALONE), "-o", str(S / "libcut_rust.a")]
build = [BLOOD, "build", "cut", "--release", "--emit"]
exe = S / "target/release/rigd"
ROWS = [
    ("the filter alone, optimized static library", "Rust", ALONE, rustc, S, S / "libcut_rust.a"),
    ("the filter alone, optimized static library", "Blood", CUT, [*build, "staticlib", "-o", str(S / "libcut.a")], blood, S / "libcut.a"),
    ("the filter alone, optimized shared library", "Blood", CUT, [*build, "cdylib", "-o", str(S / "libcut.so")], blood, S / "libcut.so"),
    ("check only", "Blood", CUT, [BLOOD, "check", "cut"], blood, None),
    ("check only, rigd", "Rust", DSP, [cargo, "check", "--release"], rig, None),
    ("rigd rebuilt and linked", "Rust", DSP, [cargo, "build", "--release"], rig, exe),
    ("rigd rebuilt and linked", "Blood in rigd", CUT, [cargo, "build", "--release", "--features", "blood"], rig, exe),
]
out = []
for what, lang, path, cmd, cwd, made in ROWS:
    sh(cmd, cwd)  # everything else built and warm
    times = []
    for _ in range(N):
        before = digest(made) if made else None
        edit(path)
        times.append(sh(cmd, cwd))
        assert not made or digest(made) != before, "the same binary: nothing was rebuilt"
    out.append([what, lang, f"{statistics.median(times):.2f}", f"{min(times):.2f}", f"{max(times):.2f}", N, f"{os.getloadavg()[0]:.1f}"])
    print(*out[-1], flush=True)
with open(OUT, "w", newline="") as f:
    csv.writer(f).writerows([["build", "language", "median_s", "min_s", "max_s", "repeats", "load_1min"], *out])
