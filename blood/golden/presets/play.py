"""rigsim.py next to `guitarmood rigsim`, both with the real TONE3000: the Python's in pedalboard (VST3), the Blood's in `rigd play` (CLAP).

    HOME=REAL_HOME PYTHONPATH=pedalboard+numpy python blood/golden/presets/play.py SCRATCH FOLDER [PRESET ...]

FOLDER holds gm, gm-click (blood/build-app FOLDER/gm) and plug (host.plugin.main). Everything runs in a box: no network, no display, an empty home
with a new TONE3000's own state, and of the owner's only the downloaded captures, the packs and the bench take, read only.

Two runs of one TONE3000 aren't the same either: the Python's own renders of a preset are up to 0.4 LU apart. But most of its renders are one same number, so each side runs TIMES times (an odd number), and the middle ones are compared.
0.1 is the smallest step that rigsim shows.
"""
import json
import os
import shutil
import statistics
import subprocess
import sys
from pathlib import Path

scratch, folder = (Path(p).resolve() for p in sys.argv[1:3])
chosen = sys.argv[3:] or ["*"]
real, repo = Path.home(), Path(__file__).resolve().parents[3]
TIMES = int(os.environ.get("TIMES", 5))
LIMIT = {"lufs": 0.1, "left_lufs": 0.1, "right_lufs": 0.1, "peak_dbfs": 0.3, "crest_db": 0.3, "centroid_hz": 15, "low": 0.1, "lowmid": 0.1, "mid": 0.1, "presence": 0.1, "air": 0.1, "pre_peak_dbfs": 0.3}
t = scratch / "t"
shutil.rmtree(t, ignore_errors=True)
for d in ("home/.config/TONE3000", "home/.cache/tone3000-rig", "home/Music/fcb-rig", "home/.vst3", "home/.clap"):
    (t / d).mkdir(parents=True)
for f in (real / ".cache/tone3000-rig").iterdir():
    if f.is_file():
        (t / "home/.cache/tone3000-rig" / f.name).symlink_to(f"/cache/{f.name}")
interpreter = Path(sys.executable).resolve()
ro = [interpreter.parents[1], *os.environ["PYTHONPATH"].split(":"), real / ".local/opt/wgpu-native-29.0.1.1"]


def box(*args, env=()):
    cmd = ["nice", "-n", "19", "bwrap", "--ro-bind", "/usr", "/usr", "--ro-bind", "/etc/fonts", "/etc/fonts", "--ro-bind", "/etc/ld.so.cache", "/etc/ld.so.cache", "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib", "/lib64",
           "--symlink", "usr/bin", "/bin", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--bind", str(t), "/t", "--ro-bind", str((real / ".clap/TONE3000.clap").resolve()), "/t/home/.clap/TONE3000.clap",
           "--ro-bind", str(real / ".vst3/TONE3000.vst3"), "/t/home/.vst3/TONE3000.vst3", "--ro-bind", str(folder), "/gm", "--ro-bind", str(repo), "/repo", "--ro-bind", str(real / ".cache/tone3000-rig"), "/cache",
           "--ro-bind", str(real / "Music/fcb-rig/packs"), "/t/home/Music/fcb-rig/packs", "--ro-bind", str(real / "Music/fcb-rig/di-ref.wav"), "/t/home/Music/fcb-rig/di-ref.wav"]
    for r in ro:
        cmd += ["--ro-bind", str(r), str(r)]
    cmd += ["--unshare-all", "--die-with-parent", "--clearenv", "--chdir", "/repo"]
    for k, v in {"HOME": "/t/home", "PATH": "/usr/bin", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": os.environ["PYTHONPATH"], "OPENBLAS_NUM_THREADS": "1", "RIG_REPO": "/repo", "T3K_BUILD_CACHE": "0", "RIG_DOWNSHIFT": "tone3000", **dict(env)}.items():
        cmd += ["--setenv", k, v]
    return subprocess.run([*cmd, *map(str, args)], capture_output=True, text=True, timeout=110)


r = box("/gm/plug", "save", "/t/home/.clap/TONE3000.clap", "/t/state")
if r.returncode:
    sys.exit(r.stderr)
state = (t / "state").read_bytes()
(t / "put.py").write_text("import sys, html\nsys.path.insert(0, '/repo')\nimport tone3000 as t3k\n"
                          "t3k.SETTINGS.write_text('<V name=\"filterState\" val=\"%s\"/>' % html.escape(t3k.juce_b64encode(open('/t/state', 'rb').read())))\n")
r = box(interpreter, "/t/put.py")
if r.returncode:
    sys.exit(r.stderr)


def run(side, *more):
    who = ["/gm/gm", "rigsim"] if side.startswith("blood") else [interpreter, "/repo/rigsim.py"]
    r = box(*who, *chosen, "--before", "none", "--jobs", "2", *more, env={"RIGSIM_CACHE": f"/t/{side}"})
    last = t / side / "last-clip.json"
    if r.returncode or not last.exists():
        sys.exit(f"{side}: {r.stdout[-1500:]}\n{r.stderr[-1500:]}")
    print(side, r.stdout.strip().splitlines()[-1])
    return json.loads(last.read_text())


runs = [run(f"python{k}") for k in range(TIMES)]
theirs = [run(f"blood{k}") for k in range(TIMES)]
worst, own, bad = {}, {}, []
for name in runs[0]:
    x, y = [r[name] for r in runs], [r[name] for r in theirs]
    for r in x:
        if not r["loaded"]:
            print("the Python waited in vain for", name, r["load_errors"])
    if not all(r.get("loaded") for r in y):
        bad.append((name, "not loaded", y))
        continue
    for k, most in LIMIT.items():
        p, q = [r[k] for r in x], [r[k] for r in y]
        d = abs(statistics.median(p) - statistics.median(q))
        worst[k] = max(worst.get(k, (0, "")), (round(d, 2), name))
        own[k] = max(own.get(k, 0), round(max(p) - min(p), 2))
        if d > most:
            bad.append((name, k, "Python", p, "Blood", q))
# tune: one word, and rigsim's own table under it; then back
shutil.copytree(repo, t / "repo", ignore=lambda d, names: [n for n in names if Path(d) == repo and n not in ("rigs", "blood", "tone3000.py") or Path(d) == repo / "blood" and n != "presets"])
for words in (["10-nirvana", "warmer"], ["--undo"]):
    r = box("/gm/gm", "tone3000", "tune", *words, env={"RIG_REPO": "/t/repo", "RIGSIM_CACHE": "/t/tuned"})
    print(r.stdout)
    if r.returncode or "from cache in" not in r.stdout or "ERROR" in r.stdout or "Not " in r.stdout or "→" not in r.stdout:
        bad.append((words, r.stdout, r.stderr[-800:]))
for w in bad:
    print("WRONG", *w)
print("furthest apart, middle to middle: ", {k: v[0] for k, v in worst.items()})
print("the Python from itself, at most:  ", own)
print(f"{len(runs[0])} presets, {TIMES} times each, {len(bad)} wrong")
sys.exit(1 if bad or set(runs[0]) != set(theirs[0]) else 0)
