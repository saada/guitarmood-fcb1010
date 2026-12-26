"""bootstrap-blood.sh on made-up laptops: what it refuses with nothing changed, a first run, and a second one.

    python blood/golden/app/bootstrap_blood.py APP SCRATCH     APP: the built `guitarmood`, with -film and -guard beside it; SCRATCH: an empty folder

HOME, the repo and PATH are SCRATCH's own. PATH has no Python and no curl, and the compiler, TONE3000, cargo, the mixer and the
process list are stand-ins that write down how they were called. The captures are links to ~/.cache/tone3000-rig, read only.
"""
import base64
import json
import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "runner/side"))
import leave  # noqa: E402

leave.nothing()

SOURCE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(SOURCE))
APP, SCRATCH = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
BIN, HOME, REPO, AT = SCRATCH / "bin", SCRATCH / "home", SCRATCH / "repo", SCRATCH / "at"
TOOLS = "bash sh env cat grep awk sed tar gzip sha256sum setsid sleep mktemp mkdir mv rm cp chmod dirname realpath nice seq touch ln ls id uname head tr cut".split()
checks = wrong = 0


def ok(what, good, more=""):
    global checks, wrong
    checks += 1
    wrong += not good
    if not good:
        print("WRONG", what, str(more)[-900:], flush=True)


def program(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!/bin/bash\nAT='{AT}'\n{text}\n")
    path.chmod(0o755)


LOG = 'echo "${0##*/} $*" >>"$AT/log"\n'
for d in (BIN, AT):
    d.mkdir(parents=True)
for t in TOOLS:
    (BIN / t).symlink_to(shutil.which(t))
program(BIN / "pgrep", '[ -e "$AT/runs-${!#}" ] && echo 4242')
program(BIN / "clang", 'echo "${CLANG_IS:-23.1.5}"')
program(BIN / "hyprctl", f'''if [ "$1" = clients ]; then printf 'Window abc123 -> Tone:\\n\\tclass: TONE3000\\n'; else {LOG.strip()}; touch "$AT/close"; fi''')
program(BIN / "cargo", LOG + '[ ! -e "$AT/no-crates" ]')
program(BIN / "pw-dump", "echo '[]'")
for n in ("aconnect", "wpctl", "amixer", "systemctl", "systemd-run"):
    program(BIN / n, LOG)
COMPILER = f'''if [ "$1" = --version ]; then echo "blood ${{BLOOD_IS:-0.0.23}} (made up)"; exit; fi
{LOG}while [ $# -gt 0 ]; do case $1 in app.main) x=;; filming.hands.main) x=-film;; shell.guard.main) x=-guard;; rigd.main) x=-guard;; -o) out=$2;; esac; shift; done
cp '{APP}'"$x" "$out"'''

# TONE3000's release, made up: it writes its settings when its window closes
sys.modules.pop("tone3000", None)
os.environ["HOME"], real = str(SCRATCH / "nobody"), Path.home()
import tone3000 as t  # noqa: E402

saved = next(c["saved"] for c in json.loads((SOURCE / "blood/pedal/golden/rig.json").read_text())["states"])
(AT / "settings").write_text('<PROPERTIES><VALUE name="filterState" val="' + t.juce_b64encode(base64.b64decode(saved)) + '"/></PROPERTIES>')
release = SCRATCH / "TONE3000-v0.0.12-linux-x64"
program(release / "TONE3000", f'''# 0.0.12
{LOG}touch "$AT/runs-TONE3000"
while [ ! -e "$AT/close" ]; do sleep 0.1; done
mkdir -p "$HOME/.config/TONE3000/Presets"; cp "$AT/settings" "$HOME/.config/TONE3000/TONE3000.settings"
rm -f "$AT/close" "$AT/runs-TONE3000"''')
program(release / "install.sh", LOG + 'mkdir -p "$HOME/.local/bin"; cp TONE3000 "$HOME/.local/bin/TONE3000"')
tarball = SCRATCH / "TONE3000-given.tar.gz"
with tarfile.open(tarball, "w:gz") as f:
    f.add(release, release.name)


def fresh():
    for d in (HOME, REPO):
        shutil.rmtree(d, ignore_errors=True)
    for f in AT.glob("*"):
        if f.name != "settings":
            f.unlink()
    (REPO / "blood").mkdir(parents=True)
    (REPO / "rig-host").mkdir()
    shutil.copytree(SOURCE / "rigs", REPO / "rigs", ignore=shutil.ignore_patterns(".tune-history"))
    shutil.copy(SOURCE / "bootstrap-blood.sh", REPO)
    shutil.copy(SOURCE / "blood/build-app", REPO / "blood")
    program(HOME / ".local/opt/blood-0.0.23/blood", COMPILER)
    (HOME / ".local/opt/wgpu-native-29.0.1.1/lib").mkdir(parents=True)
    (HOME / ".cache/tone3000-rig/builds").mkdir(parents=True)
    for f in (real / ".cache/tone3000-rig").iterdir():
        if f.is_file():
            (HOME / ".cache/tone3000-rig" / f.name).symlink_to(f)
    if (real / "Music/fcb-rig/packs").exists():
        (HOME / "Music/fcb-rig").mkdir(parents=True)
        (HOME / "Music/fcb-rig/packs").symlink_to(real / "Music/fcb-rig/packs")


def files():
    return {str(p.relative_to(SCRATCH)): (p.stat().st_mtime_ns, p.stat().st_size) for d in (HOME, REPO) for p in d.rglob("*") if p.is_file() and not p.is_symlink()}


def run(*args, **more):
    env = {"HOME": str(HOME), "PATH": str(BIN), "LANG": "C.UTF-8", "T3K_FIRST_RUN_S": "1", "TMPDIR": str(SCRATCH)} | more
    r = subprocess.run([str(REPO / "bootstrap-blood.sh"), *args], env=env, cwd=SCRATCH, capture_output=True, text=True, timeout=100)
    log = (AT / "log").read_text().splitlines() if (AT / "log").exists() else []
    (AT / "log").unlink(missing_ok=True)
    return r, log


def refused(what, say, *args, before=lambda: None, **more):
    fresh()
    before()
    was = files()
    r, log = run(*args, **more)
    ok(f"{what}: it stops and says so", r.returncode == 1 and all(s in r.stderr for s in say), (r.returncode, r.stdout, r.stderr))
    ok(f"{what}: nothing is changed or started", files() == was and not log, log)


given = str(tarball)
for who in ("rigd", "qtractor", "[g]uitarmood( |$)"):
    refused(f"{who} runs", ["is running"], given, before=lambda: (AT / f"runs-{who}").touch())
refused("no compiler", ["Nothing is changed yet", "Blood 0.0.23, unpacked as", "sha256"], given, before=lambda: shutil.rmtree(HOME / ".local/opt/blood-0.0.23"))
refused("another compiler", ["is blood 0.0.24"], given, BLOOD_IS="0.0.24")
refused("no wgpu", ["wgpu-native 29.0.1.1"], given, before=lambda: shutil.rmtree(HOME / ".local/opt/wgpu-native-29.0.1.1"))
refused("an old clang", ["clang 19 or newer"], given, CLANG_IS="18.1.8")
refused("no TONE3000", ["TONE3000 v0.0.12, as ", "https://github.com/tone-3000/"])
refused("half a download", ["checksum"], before=lambda: ((HOME / "Downloads").mkdir(), shutil.copy(tarball, HOME / "Downloads/TONE3000-v0.0.12-linux-x64.tar.gz")))
refused("somebody else's guitarmood", ["is something else"], given, before=lambda: program(HOME / ".local/bin/guitarmood", "echo theirs"))

fresh()
r, log = run(given)
app = HOME / ".local/bin/guitarmood"
ok("a first run ends well", r.returncode == 0 and "==> Done. Next:" in r.stdout, (r.returncode, r.stdout, r.stderr))
ok("the app and its three", all((app.parent / f"guitarmood{x}").exists() for x in ("", "-film", "-guard", "-click")))
ok("the linker's wrapper names this home", str(HOME) in (HOME / ".local/opt/wgpu-native-29.0.1.1/clang-wgpu").read_text())
steps = [w.split()[0] for w in log]
ok("compiler, then TONE3000, then the mixer, then cargo", list(dict.fromkeys(s for s in steps if s in ("blood", "install.sh", "TONE3000", "hyprctl", "amixer", "cargo"))) == ["blood", "install.sh", "TONE3000", "hyprctl", "amixer", "cargo"], log)
ok("TONE3000's own window is the one that's closed", [w for w in log if w.startswith("hyprctl")] == ['hyprctl dispatch hl.dsp.window.close({ window = "address:0xabc123" })'], log)
ok("cargo fetches nothing", "cargo build --release --offline" in log, log)
ok("nothing is switched or started for them", not any(s.startswith("systemd") for s in steps) and not (HOME / ".local/share/applications/guitarmood.desktop").exists()
   and not any((HOME / "Music/fcb-rig" / f).exists() for f in ("host", "router")), log)
names = [json.loads(f.read_text())["name"] for f in (REPO / "rigs").glob("*.json")]
made = {p.name for p in (HOME / ".config/TONE3000/Presets").glob("*.t3kpreset")}
ok("every preset", {t.preset_id(n) + ".t3kpreset" for n in names} <= made, (len(names), len(made)))
ok("TONE3000 is set for this rig", "Scarlett" in (HOME / ".config/TONE3000/TONE3000.settings").read_text())
ok("the session", "<session" in (HOME / "Music/fcb-rig/rig.qtr").read_text())  # `rig up` writes rigd's config, as Python's does
ok("nothing left behind", not list(SCRATCH.glob("tmp.*")))
presets = {p.name: p.stat().st_size for p in (HOME / ".config/TONE3000/Presets").glob("*.t3kpreset")}
r, log = run()
ok("again, with no tarball: it installs nothing twice", r.returncode == 0 and not any(w.startswith(("install.sh", "TONE3000", "hyprctl")) for w in log), (r.returncode, r.stdout, r.stderr, log))
now = {p.name: p.stat().st_size for p in (HOME / ".config/TONE3000/Presets").glob("*.t3kpreset")}
ok("and has the same presets", now == presets, [k for k in now | presets if now.get(k) != presets.get(k)])
(AT / "no-crates").touch()
r, log = run()
ok("no crates: it says rigd isn't built", r.returncode == 1 and "Not built: rigd" in r.stdout and "Done but for rigd" in r.stdout and "Done. Next" not in r.stdout, (r.returncode, r.stdout))
(BIN / "cargo").unlink()
r, log = run()
ok("no Rust: the same", r.returncode == 1 and "No Rust here" in r.stdout and "Done but for rigd" in r.stdout, (r.returncode, r.stdout))
print(f"{checks} checks, {wrong} wrong")
sys.exit(1 if wrong else 0)
