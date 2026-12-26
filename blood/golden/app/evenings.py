"""Every command of docs/blood-trial.md, as it stands there, in a made-up home: python blood/golden/app/evenings.py SCRATCH RIGD

SCRATCH is a new folder, RIGD the Rust rigd. The page's blocks run in their order, in this repo. HOME is SCRATCH's, and so is the PATH's `systemctl` (it keeps the
environment in a file), `pgrep` (nothing runs) and `update-desktop-database`. The compiler, its cache and uv's are the real ones, offline.
"""
import math
import os
import re
import subprocess
import sys
import wave
from pathlib import Path

REPO, REAL = Path(__file__).resolve().parents[3], Path.home()
SCRATCH, RIGD = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
HOME, BIN = SCRATCH / "home", SCRATCH / "bin"
for d in (BIN, HOME / ".local/share/applications", HOME / ".local/lib", HOME / ".local/bin", HOME / ".cache"):
    d.mkdir(parents=True)
(HOME / ".local/opt").symlink_to(REAL / ".local/opt")
for d in (".cache/blood", ".local/share/blood"):
    if (REAL / d).exists():
        (HOME / d).parent.mkdir(parents=True, exist_ok=True)
        (HOME / d).symlink_to(REAL / d)
KEPT = HOME / "manager"
for name, text in {
    "systemctl": f'[ "$1" = --user ] || exit 9\ncase $2 in set-environment) echo "$3" >"{KEPT}";; unset-environment) grep -q "^$3=" "{KEPT}" && rm "{KEPT}";; *) exit 9;; esac',
    "pgrep": "exit 1", "update-desktop-database": "exit 0", "uv": f'exec "{subprocess.check_output(["which", "uv"], text=True).strip()}" "$@"',
}.items():
    (BIN / name).write_text(f"#!/bin/sh\n{text}\n")
    (BIN / name).chmod(0o755)
ENV = {"HOME": str(HOME), "PATH": f"{BIN}:/usr/bin", "LANG": "C.UTF-8", "UV_OFFLINE": "1", "UV_CACHE_DIR": str(REAL / ".cache/uv"), "UV_PYTHON_INSTALL_DIR": str(REAL / ".local/share/uv/python"),
       "BLOOD_CACHE_MAX_GB": "3", "PYTHONDONTWRITEBYTECODE": "1"}
checks = wrong = 0


def ok(what, good, more=""):
    global checks, wrong
    checks += 1
    wrong += not good
    print("ok   " if good else "WRONG", what, "" if good else str(more)[-800:], flush=True)


def says(f):
    return f.read_text().strip() if f.exists() else ""


def ears():
    """What the Rust rigd says of its library, reading a made-up A with what the made-up manager would start it with."""
    tone = SCRATCH / "a.wav"
    with wave.open(str(tone), "wb") as w:
        w.setparams((1, 2, 48000, 0, "NONE", ""))
        w.writeframes(b"".join(int(9000 * math.sin(k * 2 * math.pi * 110 / 48000)).to_bytes(2, "little", signed=True) for k in range(48000)))
    more = dict([says(KEPT).split("=", 1)]) if says(KEPT) else {}
    r = subprocess.run([RIGD, "ears", "tuner", str(tone)], env=ENV | more, capture_output=True, text=True, timeout=20)
    return r.stderr if '"hz":' in r.stdout else "no reading: " + r.stderr


ENTRY, RIG = HOME / ".local/share/applications/guitarmood.desktop", HOME / "Music/fcb-rig"
LIB = HOME / ".local/lib/libdsp.so"
AFTER = [
    ("1 look", lambda: LIB.exists()),
    ("1 on", lambda: says(KEPT) == f"RIGD_DSP_LIB={LIB}" and "shifter, tuner and onsets from Blood" in ears()),
    ("1 back", lambda: says(KEPT) == "" and "from Blood" not in ears() and "no reading" not in ears()),
    ("2 on", lambda: says(RIG / "router") == "blood" and (REPO / "blood/router/app/fcb-router").exists()),
    ("2 back", lambda: says(RIG / "router") == "python"),
    ("3 on", lambda: says(RIG / "host") == "blood" and (REPO / "rig-host/target/blood/rigd").exists()),
    ("3 back", lambda: says(RIG / "host") == "rigd"),
    ("4 look", lambda: all((HOME / f".local/bin/guitarmood{x}").exists() for x in ("", "-film", "-guard", "-click"))),
    ("4 on", lambda: f"{HOME}/.local/bin/guitarmood window look=forge rig=1 repo={REPO} " in says(ENTRY)),
    ("4 back", lambda: "uv run" in says(ENTRY) and "window rig=1" not in says(ENTRY)),
]
blocks = re.findall(r"^```sh\n(.*?)^```", (REPO / "docs/blood-trial.md").read_text(), re.M | re.S)
HERE = re.findall(r'^`(cd "\$\(sed .*)`\.$', (REPO / "docs/blood-trial.md").read_text(), re.M)
ok("the page has one way into the folder", len(HERE) == 1, HERE)
ok("the page has the blocks this knows", len(blocks) == len(AFTER), len(blocks))
for (what, good), text in zip(AFTER, blocks):
    ok(f"{what}: one line", text.count("\n") == 1, text)
    r = subprocess.run(["bash", "-c", text], cwd=REPO, env=ENV, capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL)
    ok(f"{what}: {text.strip()}", r.returncode == 0 and good(), f"{r.returncode} {r.stdout} {r.stderr} {ears() if what == '1 on' else ''}")
    if what in ("4 on", "4 back"):  # the launcher names the folder in two ways
        r = subprocess.run(["bash", "-c", f"cd / && {HERE[0]} && pwd"], env=ENV, capture_output=True, text=True)
        ok(f"after {what}, the page's way into the folder", r.stdout.strip() == str(REPO), r.stdout + r.stderr)
print(f"{checks} checks, {wrong} wrong")
sys.exit(wrong > 0)
