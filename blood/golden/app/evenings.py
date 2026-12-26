"""Every command of docs/blood-trial.md, as it stands there, in a made-up home: python blood/golden/app/evenings.py SCRATCH COMMIT

SCRATCH is a new folder, COMMIT the tag old-python or the commit it will name. The page's blocks run in their order in a clone of this repo's last commit, whose
own tag old-python is COMMIT. HOME is SCRATCH's, and so is the PATH's `systemctl`, `pgrep` (nothing runs) and `update-desktop-database`. The compilers, their
caches and uv's are the real ones, offline. About four minutes.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

SOURCE, REAL = Path(__file__).resolve().parents[3], Path.home()
SCRATCH, COMMIT = Path(sys.argv[1]).resolve(), sys.argv[2]
HOME, BIN, REPO, OLD = SCRATCH / "home", SCRATCH / "bin", SCRATCH / "rig", SCRATCH / "old-python"
for d in (BIN, HOME / ".local/share/applications", HOME / ".local/lib", HOME / ".local/bin", HOME / ".cache"):
    d.mkdir(parents=True)
(HOME / ".local/opt").symlink_to(REAL / ".local/opt")
for d in (".cache/blood", ".local/share/blood", ".cargo", ".rustup"):
    if (REAL / d).exists():
        (HOME / d).parent.mkdir(parents=True, exist_ok=True)
        (HOME / d).symlink_to(REAL / d)
for name, text in {
    "systemctl": "exit 0",
    "pgrep": "exit 1", "update-desktop-database": "exit 0", "uv": f'exec "{subprocess.check_output(["which", "uv"], text=True).strip()}" "$@"',
}.items():
    (BIN / name).write_text(f"#!/bin/sh\n{text}\n")
    (BIN / name).chmod(0o755)
ENV = {"HOME": str(HOME), "PATH": f"{BIN}:/usr/bin", "LANG": "C.UTF-8", "UV_OFFLINE": "1", "UV_CACHE_DIR": str(REAL / ".cache/uv"), "UV_PYTHON_INSTALL_DIR": str(REAL / ".local/share/uv/python"),
       "BLOOD_CACHE_MAX_GB": "3", "PYTHONDONTWRITEBYTECODE": "1", "CARGO_NET_OFFLINE": "true"}
checks = wrong = 0


def ok(what, good, more=""):
    global checks, wrong
    checks += 1
    wrong += not good
    print("ok   " if good else "WRONG", what, "" if good else str(more)[-800:], flush=True)


def says(f):
    return f.read_text().strip() if f.exists() else ""


def git(*a):
    subprocess.run(["git", *map(str, a)], check=True, capture_output=True)


git("clone", "-q", "--shared", SOURCE, REPO)
git("-C", REPO, "tag", "old-python", subprocess.check_output(["git", "-C", SOURCE, "rev-parse", COMMIT], text=True).strip())
ENTRY, RIG = HOME / ".local/share/applications/guitarmood.desktop", HOME / "Music/fcb-rig"
NEW = f"{HOME}/.local/bin/guitarmood window rig=1 repo={REPO} "


def old_app():
    """The old GuitarMood really opens, offscreen and without a rig."""
    shot = SCRATCH / "old.png"
    more = {"QT_QPA_PLATFORM": "offscreen", "GUITARMOOD_NO_RIG": "1", "GUITARMOOD_MIDI_SOURCE": f"cat {OLD}/guitarmood/tests/fixtures/fcb-live.log", "GUITARMOOD_SNAPSHOT": f"{shot},1200x700",
            "GUITARMOOD_SILENCE": "0", "XDG_RUNTIME_DIR": str(SCRATCH)}
    subprocess.run(["uv", "run", "--project", str(OLD / "guitarmood"), "guitarmood"], env=ENV | more, cwd=OLD, capture_output=True, timeout=60)
    return shot.exists()


AFTER = [
    ("the way back, made ready", lambda: (OLD / "rig-host/target/release/rigd").exists() and not ENTRY.exists()),
    ("the switch", lambda: NEW in says(ENTRY) and all((HOME / f".local/bin/guitarmood{x}").exists() for x in ("", "-film", "-guard", "-click"))),
    ("back", lambda: says(RIG / "host") == "rigd" and says(RIG / "router") == "python" and f"{OLD}/guitarmood" in says(ENTRY) and "window rig=1" not in says(ENTRY) and old_app()),
    ("forward again", lambda: NEW in says(ENTRY) and str(OLD) not in says(ENTRY)),
    ("the old folder gone", lambda: not OLD.exists() and NEW in says(ENTRY)),
]
blocks = re.findall(r"^```sh\n(.*?)^```", (SOURCE / "docs/blood-trial.md").read_text(), re.M | re.S)
ok("the page has the blocks this knows", len(blocks) == len(AFTER), len(blocks))
for (what, good), text in zip(AFTER, blocks):
    ok(f"{what}: one line", text.count("\n") == 1, text)
    r = subprocess.run(["bash", "-c", text], cwd=REPO, env=ENV, capture_output=True, text=True, timeout=400, stdin=subprocess.DEVNULL)
    ok(f"{what}: {text.strip()}", r.returncode == 0 and good(), f"{r.returncode} {r.stdout} {r.stderr} {says(ENTRY)}")
print(f"{checks} checks, {wrong} wrong")
sys.exit(wrong > 0)
