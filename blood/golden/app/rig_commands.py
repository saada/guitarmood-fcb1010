"""qtractor_rig.py's build, up, down, host and router beside `guitarmood rig`'s: the same made-up laptop for each, and then
every file, every word and every call of systemd, cargo and the compiler compared.

    uv run --with numpy --with alsa-midi python blood/golden/app/rig_commands.py APP SCRATCH [CASE ...]

Nothing real can be reached. HOME, the repo and PATH are SCRATCH's own, and PATH holds only stand-ins that write down how they
were called. "The host" is a sleeping process of ours, so a signal reaches that and nothing else. The captures are links to
~/.cache/tone3000-rig, read only; SCRATCH holds what's made of them, so it stays out of the repo. In rig.qtr the three states
are compared unpacked, because two deflaters pick different matches.
"""
import base64
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "runner/side"))
import leave  # noqa: E402

leave.nothing()

STAND_IN = '''#!PYTHON -S
import json, os, sys, time, subprocess, shutil
name, args = os.path.basename(sys.argv[0]), sys.argv[1:]
at = os.environ["STAND"]
scene = json.load(open(at + "/scene.json"))
def log():
    keep = {k: os.environ[k] for k in ("BLOOD_CACHE_MAX_GB",) if k in os.environ} if name == "blood" else {}
    open(at + "/log", "a").write(json.dumps([name, args, os.getcwd() if name in ("cargo", "blood", "fcb-router") else "", keep]) + "\\n")
def alive(pid):
    try: return open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError: return False
def running(who):
    try: pid = int(open(f"{at}/run-{who}").read())
    except (OSError, ValueError): return None
    return pid if alive(pid) else None
def launch(who):
    argv = [sys.executable, "-S", at + "/host.py"] if who == "qtractor" or scene.get("stuck") else [at + "/sleeper/" + scene.get("exe", "rust") + "/rigd", "120"]
    p = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    open(f"{at}/run-{who}", "w").write(str(p.pid)); open(at + "/pids", "a").write(f"{p.pid}\\n")
    if who == "rigd":
        d = os.environ["HOME"] + "/Music/fcb-rig/rigd"; os.makedirs(d, exist_ok=True)
        json.dump({"pid": p.pid}, open(d + "/state.json", "w"))
if name == "pgrep":
    who = args[-1]
    if who == "rigd" and os.path.exists(at + "/late"):  # comes back by itself after some looks
        n = int(open(at + "/late").read()) - 1
        open(at + "/late", "w").write(str(n))
        if n == 0: launch("rigd")
    if who == "TONE3000" and scene.get("standalone"): print(4242); sys.exit(0)
    pid = running(who)
    if pid is None: sys.exit(1)
    print(pid)
elif name == "aconnect":
    print("client 0: 'System' [type=kernel]\\n    0 'Timer           '")
    if scene.get("router"): print("client 131: 'FCB Router' [type=user,pid=1]\\n    0 'from pedal      '")
    if running("rigd"): print("client 129: 'rigd' [type=user,pid=2]\\n    0 'FCB             '")
    if running("qtractor"): print("client 130: 'Qtractor' [type=user,pid=3]\\n    0 'FCB             '")
elif name == "pw-dump":
    print(json.dumps(scene.get("graph", [])))
elif name == "systemctl":
    log()
    if "show" in args: print(scene.get("unit", "inactive"))
    elif args[-1] == "rigd" and not scene.get("outlives"):
        pid = running("rigd")
        if pid: os.kill(pid, 9)
elif name == "systemd-run":
    log()
    if scene.get("systemd"): print("Failed to start transient service unit: made up", file=sys.stderr); sys.exit(1)
    unit = next(a for a in args if a.startswith("--unit="))[7:]
    if unit in ("rigd", "qtractor-rig") and scene.get("start") != "never":
        if scene.get("start") == "late": open(at + "/late", "w").write("9")
        else: launch("rigd" if unit == "rigd" else "qtractor")
elif name == "cargo":
    log()
    if scene.get("cargo") == "fails": print("error: made up\\nerror: could not compile `rigd`", file=sys.stderr); sys.exit(101)
elif name == "blood":
    log()
    if scene.get("compiler") == "fails": print("error: made up\\n" + "x" * 700 + "\\nroot cause: a made-up mistake", file=sys.stderr); sys.exit(1)
    shutil.copy(at + "/stand-in" if "router.app.main" in args else at + "/sleeper/rust/rigd", args[args.index("-o") + 1])
elif name == "fcb-router":
    log()
else:
    log()
'''
HOST = '''import json, os, signal, sys, time
at = os.environ["STAND"]; scene = json.load(open(at + "/scene.json"))
def save(*_):
    p = os.environ["HOME"] + "/Music/fcb-rig/rig.qtr"
    time.sleep(0.3); open(p, "w").write("<session>saved</session>\\n")
signal.signal(signal.SIGUSR1, save)
if scene.get("stuck"): signal.signal(signal.SIGTERM, signal.SIG_IGN)
end = time.time() + 120
while time.time() < end: time.sleep(1)
'''
RAW = [{"id": 7, "type": "PipeWire:Interface:Node", "info": {"props": {"node.name": "alsa_input.made-up", "node.description": "Made: up Pro"}}},
       {"id": 8, "type": "PipeWire:Interface:Node", "info": {"props": {"node.name": "split", "media.class": "Audio/Source", "node.description": "INPUT",
        "api.alsa.split.name": "alsa_input.made-up", "api.alsa.split.position": "[AUX1]"}}},
       {"id": 9, "type": "PipeWire:Interface:Port", "info": {"props": {"node.id": 7, "port.name": "capture_AUX1", "port.direction": "out", "audio.channel": "AUX1"}}}]

# case: (command, {what's so}). "running": what runs before; "files": files in ~/Music/fcb-rig; "env"; "blood": a Blood build is there
HOSTED = {"files": {"host": "blood\n"}, "blood": True, "exe": "blood"}
CASES = {
    "build": (["build"], {"env": {"RIG_GUITAR": "split"}}),
    "build-raw-port": (["build"], {"graph": RAW}),
    "build-no-state": (["build"], {"no_state": True}),
    "build-running": (["build"], {"running": "rigd"}),
    "build-stale": (["build"], {"stale": True}),
    "up": (["up"], {"graph": RAW}),
    "up-alone": (["up", "--no-helper"], {"env": {"RIG_QUANTUM": "256"}}),
    "up-other-host": (["up"], {"running": "qtractor"}),
    "up-running": (["up"], {"running": "rigd"}),
    "up-build-fails": (["up"], {"stale": True}),
    "up-cargo-fails": (["up"], {"cargo": "fails"}),
    "up-no-cargo": (["up"], {"cargo": "absent"}),
    "up-no-binary": (["up"], {"cargo": "fails", "no_binary": True}),
    "up-systemd-fails": (["up"], {"systemd": True}),
    "up-never": (["up"], {"start": "never"}),
    "up-downshift": (["up"], {"files": {"downshift": "rigd\n"}}),
    "up-blood": (["up"], HOSTED),
    "up-blood-fails": (["up"], HOSTED | {"compiler": "fails", "exe": "rust"}),
    "up-blood-never-built": (["up"], {"files": {"host": "blood\n"}, "compiler": "fails"}),
    "up-blood-late": (["up"], HOSTED | {"start": "late", "unit": "activating"}),
    "up-blood-never": (["up"], HOSTED | {"start": "never", "unit": "failed"}),
    "up-python-router": (["up"], {"files": {"router": "python\n"}}),
    # the one case that isn't Python's: its helper runs the Blood router, and here the program's own does it all
    "up-blood-router": (["up"], HOSTED | {"files": {"host": "blood\n", "router": "blood\n"}, "own_helper": True}),
    "up-blood-router-env": (["up"], {"env": {"FCB_ROUTER": "blood"}, "own_helper": True}),
    "up-qtractor": (["up"], {"files": {"host": "qtractor\n"}, "standalone": True}),
    "down": (["down"], {"running": "rigd"}),
    "down-nothing": (["down"], {}),
    "down-outlives": (["down"], {"running": "rigd", "outlives": True}),
    "down-stuck": (["down"], {"running": "rigd", "outlives": True, "stuck": True}),
    "down-blood-between": (["down"], HOSTED | {"unit": "activating"}),
    "down-blood-nothing": (["down"], HOSTED | {"unit": "failed"}),
    "down-qtractor": (["down"], {"files": {"host": "qtractor\n"}, "running": "qtractor"}),
    "map": (["map"], {}),
    "record": (["record"], {"running": "rigd"}),
    "record-nothing": (["record"], {}),
    "record-qtractor": (["record"], {"files": {"host": "qtractor\n"}, "running": "qtractor"}),
    "stop": (["stop"], {"running": "rigd", "files": {"a.wav": "1", "c.wav": "2", "b.wav": "3", "notes.txt": "4"}}),
    "stop-no-takes": (["stop"], {"running": "rigd"}),
    "stop-nothing": (["stop"], {}),
    "host": (["host"], {}),
    "host-file": (["host"], {"files": {"host": "qtractor\n"}}),
    "host-env": (["host"], {"files": {"host": "qtractor\n"}, "env": {"RIG_HOST": "blood"}}),
    "host-odd-file": (["host"], {"files": {"host": "reaper\n"}}),
    "host-odd": (["host", "reaper"], {}),
    "host-running": (["host", "qtractor"], {"running": "rigd"}),
    "host-other-running": (["host", "blood"], {"running": "qtractor"}),
    "host-qtractor": (["host", "qtractor"], {}),
    "host-blood": (["host", "blood"], {"files": {"rigd/blood-rigd-in-use": "made up\n"}}),
    "host-blood-fails": (["host", "blood"], {"files": {"rigd/blood-rigd-in-use": "made up\n", "host": "rigd\n"}, "compiler": "fails"}),
    "router": (["router"], {}),
    "router-env": (["router"], {"env": {"FCB_ROUTER": "blood"}}),
    "router-odd": (["router", "rust"], {}),
    "router-running": (["router", "blood"], {"router": True}),
    "router-python": (["router", "python"], {"files": {"router": "blood\n"}}),
    "router-blood": (["router", "blood"], {}),
    "router-blood-fails": (["router", "blood"], {"compiler": "fails"}),
}

app, scratch = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
source, real = Path(__file__).resolve().parents[3], Path.home()
base, home, repo, stand = scratch / "base", scratch / "home", scratch / "repo", scratch / "stand"
clean = {"HOME": str(home), "PATH": str(stand / "bin"), "STAND": str(stand), "BLOOD": str(stand / "bin/blood"), "RIG_REPO": str(repo), "LANG": "C.UTF-8",
         "PYTHONPATH": os.environ.get("PYTHONPATH", ""), "PYTHONDONTWRITEBYTECODE": "1"}


def python(code, env=clean):
    return subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {str(repo)!r})\n{code}"], capture_output=True, text=True, env=env, cwd=repo)


def make_base():
    """The laptop as it is before each run: a repo with this checkout's files, and a home with the presets installed."""
    for d in ("lib", "rigs"):
        shutil.copytree(source / d, base / "repo" / d)
    for f in source.glob("*.py"):
        shutil.copy(f, base / "repo" / f.name)
    (base / "repo/rig-host").mkdir()
    for f in ("export.py", "blood-host.sh"):
        shutil.copy(source / "rig-host" / f, base / "repo/rig-host" / f)
    (base / "repo/blood/router/app").mkdir(parents=True)
    sleep = shutil.which("sleep")
    for d in (base / "repo/rig-host/target/release", stand / "sleeper/rust", stand / "sleeper/blood"):
        d.mkdir(parents=True)
        shutil.copy(sleep, d / "rigd")
    h = base / "home"
    for d in (".config/TONE3000/Presets", ".config/guitarmood/guitars", ".config/rncbc.org", ".cache/tone3000-rig", "Music/fcb-rig"):
        (h / d).mkdir(parents=True)
    for f in (real / ".cache/tone3000-rig").iterdir():
        if f.is_file():
            (h / ".cache/tone3000-rig" / f.name).symlink_to(f)
    if (real / "Music/fcb-rig/packs").exists():
        (h / "Music/fcb-rig/packs").symlink_to(real / "Music/fcb-rig/packs")
    (h / ".config/rncbc.org/Qtractor.conf").write_text("[Default]\nAutoMonitor=true\nMine=1\n\n[AutoSave]\nPeriod=5\nEnabled=true\n[Other]\nx=y\n")
    (stand / "bin").mkdir()
    (stand / "stand-in").write_text(STAND_IN.replace("PYTHON", sys.executable))
    (stand / "stand-in").chmod(0o755)
    (stand / "host.py").write_text(HOST)
    for n in ("pgrep", "systemctl", "systemd-run", "aconnect", "pw-dump", "cargo", "blood", "aseqsend"):
        (stand / "bin" / n).symlink_to(stand / "stand-in")
    (stand / "scene.json").write_text("{}")
    (base / "builds").mkdir()
    (h / ".cache/tone3000-rig/builds").symlink_to(base / "builds")  # Python's own cache: 0.3 s a preset, and twice a build
    fresh({})
    state = next(c["saved"] for c in json.loads((source / "blood/pedal/golden/rig.json").read_text())["states"])
    r = python(f"""import base64, tone3000 as t
t.urllib.request.urlopen = t.access_token = None
t.SETTINGS.write_text('<PROPERTIES><VALUE name="filterState" val="' + t.juce_b64encode(base64.b64decode({state!r})) + '"/></PROPERTIES>')
rigs = t.load_rigs()
for r in rigs: (t.PRESETS / (t.preset_id(r['name']) + '.t3kpreset')).write_bytes(t.dump_preset(t.build_preset(r)))
print(t.AUDIO['audioInputDeviceName'])""")
    assert r.returncode == 0, r.stderr[-2000:]
    shutil.rmtree(h / ".config/TONE3000")
    shutil.copytree(home / ".config/TONE3000", h / ".config/TONE3000")
    (base / "input").write_text(r.stdout.strip())
    # a preset as an old library has it: with an impulse response still inside
    r = python("""import tone3000 as t
r = t.load_rigs()[3]
f = t.PRESETS / (t.preset_id(r['name']) + '.t3kpreset')
p = t.load_t3kb(f.read_bytes())
p.child('ChainSnapshot').children[0].children[0].set('type', 'ir')
open('""" + str(base / "stale") + """', 'wb').write(t.dump_preset(p))
print(f.name)""")
    assert r.returncode == 0, r.stderr[-2000:]
    (base / "stale-id").write_text(r.stdout.strip())


def fresh(case):
    for d, to in (("home", home), ("repo", repo)):
        shutil.rmtree(to, ignore_errors=True)
        shutil.copytree(base / d, to, symlinks=True)
    for f in ("log", "late", "run-rigd", "run-qtractor"):
        (stand / f).unlink(missing_ok=True)
    scene = json.loads(json.dumps(case).replace('"INPUT"', json.dumps((base / "input").read_text()) if (base / "input").exists() else '""'))
    (stand / "scene.json").write_text(json.dumps(scene))
    for name, text in case.get("files", {}).items():
        f = home / "Music/fcb-rig" / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
        if name.endswith(".wav"):
            os.utime(f, (1e9 + int(text), 1e9 + int(text)))
    if case.get("blood"):
        (repo / "rig-host/target/blood").mkdir(parents=True)
        shutil.copy(stand / "sleeper/rust/rigd", repo / "rig-host/target/blood/rigd")
    if case.get("no_binary"):
        (repo / "rig-host/target/release/rigd").unlink()
    if case.get("no_state"):
        (home / ".config/TONE3000/TONE3000.settings").write_text("<PROPERTIES/>")
    if case.get("stale"):
        shutil.copy(base / "stale", home / f".config/TONE3000/Presets/{(base / 'stale-id').read_text()}")
    cargo = stand / "bin/cargo"
    cargo.unlink(missing_ok=True)
    if case.get("cargo") != "absent":
        cargo.symlink_to(stand / "stand-in")
    if who := case.get("running"):
        started = subprocess.run([sys.executable, "-S", "-c", STAND_IN.split("if name == \"pgrep\":")[0].replace("name, args = os.path.basename(sys.argv[0]), sys.argv[1:]", "") + f"launch({who!r})"],
                                 env=clean, capture_output=True, text=True)
        assert started.returncode == 0, started.stderr
        (home / "Music/fcb-rig/rig.qtr").write_text("<session>before</session>\n")
        time.sleep(0.2)


def unpacked(xml):
    big = re.compile(rb">([A-Za-z0-9+/=\s]{2000,})<")
    return big.sub(lambda m: b">" + zlib.decompress(base64.b64decode(m[1])[4:]).hex().encode() + b"<", xml)


def seen(argv, case):
    """Everything a run leaves: its code and words, the calls, and every file."""
    fresh(case)
    r = subprocess.run(argv, capture_output=True, text=True, env=clean | case.get("env", {}), cwd=repo)
    for pid in (stand / "pids").read_text().split() if (stand / "pids").exists() else ():
        try:  # only what the stand-ins started, and it's still that
            if str(stand) in Path(f"/proc/{pid}/cmdline").read_text():
                os.kill(int(pid), signal.SIGKILL)
        except OSError:
            pass
    (stand / "pids").unlink(missing_ok=True)
    words = r.stderr if case.get("systemd") else r.stdout + r.stderr
    if "Traceback" in words:
        words = "a traceback: " + words.strip().splitlines()[-1]
    files = {}
    for root in (home, repo):
        for f in root.rglob("*"):
            if f.is_file() and not f.is_symlink() and "__pycache__" not in f.parts and f.name != "state.json":
                files[str(f.relative_to(scratch))] = unpacked(f.read_bytes()) if f.name == "rig.qtr" else f.read_bytes()
    calls = [json.loads(line) for line in (stand / "log").read_text().splitlines()] if (stand / "log").exists() else []
    return r.returncode, re.sub(r"pid \d+", "pid N", words).replace("`qtractor_rig.py ", "`guitarmood rig ").strip(), calls, files


if not base.exists():
    if scratch.exists() and any(scratch.iterdir()):
        sys.exit(f"{scratch} isn't empty")
    make_base()
bad, took = 0, time.time()
for name in sys.argv[3:] or CASES:
    command, case = CASES[name]
    old = [sys.executable, str(repo / "qtractor_rig.py"), *command]
    if "--no-helper" in command:
        old = [sys.executable, "-c", f"import sys; sys.path.insert(0, {str(repo)!r}); import qtractor_rig; qtractor_rig.up(helper=False)"]
    new = [str(app), "rig", *command, *(["--python", sys.executable] if command[0] == "up" else [])]
    t = time.time()
    a = seen(old, case)
    t, mid = time.time() - t, time.time()
    b = seen(new, case)
    wrong = []
    if case.get("own_helper"):  # what Python's `up` asks of systemd, but for the program
        for call in a[2]:
            words = call[1]
            if "--unit=qtractor-rig-helper" in words:
                at = next(i for i, w in enumerate(words) if w.startswith("--setenv=RIG_HOST")) + 1
                words[at:] = [f"--setenv=RIG_REPO={repo}", "--setenv=RIG_QUANTUM=512", str(app), "rig", "helper"]
    if case.get("systemd"):  # Python's is a traceback: the words are Blood's own
        a, b = (a[0], "", *a[2:]), (b[0], "", *b[2:])
    for what, x, y in zip(("code", "words", "calls"), a, b):
        if x != y:
            wrong.append(f"{what}\n    python {x}\n    blood  {y}")
    for f in sorted(a[3].keys() | b[3].keys()):
        x, y = a[3].get(f), b[3].get(f)
        if x == y:
            continue
        if x is None or y is None:
            wrong.append(f"{f}: only {'Blood' if x is None else 'Python'} has it")
            continue
        at = next((i for i, (p, q) in enumerate(zip(x, y)) if p != q), min(len(x), len(y)))
        wrong.append(f"{f} differs at byte {at} of {len(x)}/{len(y)}\n    python {x[max(0, at - 60):at + 80]}\n    blood  {y[max(0, at - 60):at + 80]}")
    bad += bool(wrong)
    print(f"{'WRONG' if wrong else 'ok   '} {name}: code {b[0]}, {len(b[2])} calls, {len(b[3])} files, {t:.1f} s and {time.time() - mid:.1f} s | {b[1].splitlines()[-1][:150] if b[1] else ''}")
    for w in wrong[:6]:
        print("  " + w)
print(f"{bad} wrong, {time.time() - took:.0f} s")
sys.exit(1 if bad else 0)
