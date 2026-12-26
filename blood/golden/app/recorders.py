"""No recorder outlives the program that started it. A recorder that nothing is linked to writes nothing, so a closed pipe never ends it:
experiments D148. Each program that listens is started on a stand-in that stays silent, then asked to end, or killed outright.

    python golden/app/recorders.py APP   (5 s; nothing of the rig, the sound server or the home folder is used)
"""
import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "runner/side"))
import leave  # noqa: E402

leave.nothing()
APP = str(Path(sys.argv[1]).resolve())
wrong = 0


def mine(mark):
    """The living processes started with `mark` in their environment."""
    out = {}
    for p in Path("/proc").iterdir():
        try:
            if p.name.isdigit() and mark in (p / "environ").read_bytes().split(b"\0") and (p / "stat").read_text().rsplit(") ", 1)[1][0] not in "ZX":
                out[int(p.name)] = (p / "cmdline").read_bytes().replace(b"\0", b" ").decode().strip()
        except OSError:
            pass
    return out


def until(cond, s):
    end = time.monotonic() + s
    while not (good := cond()) and time.monotonic() < end:
        time.sleep(0.01)
    return good


with tempfile.TemporaryDirectory(prefix="blood-recorders-", dir="/dev/shm") as d:
    d = Path(d)
    (d / "bin").mkdir()
    for name, text in (("pw-record", 'echo $$ >"$HOME/up"; exec sleep 600'), ("pw-link", "exit 0"), ("pactl", "exit 0")):
        (d / "bin" / name).write_text(f"#!/bin/sh\n{text}\n")
        (d / "bin" / name).chmod(0o755)
    silent = str(d / "bin/pw-record")
    mark = f"RECORDERS_CHECK={d}"
    env = {"HOME": str(d), "PATH": f"{d}/bin:/usr/bin", "RECORDERS_CHECK": str(d), "SHORTS_CAPTURE": silent, "GUITARMOOD_CAPTURE_SOURCE": silent}
    for name, words in (("the doctor's tap", ["doctor", "tap", "in"]), ("the mini-games' ear", ["ear", "new", "512"]),
                        ("a guitar's noise", ["guitar", "noise", str(d), str(Path(__file__).resolve().parents[3]), "jp70", "512"])):
        for how in (signal.SIGTERM, signal.SIGKILL):
            (d / "up").unlink(missing_ok=True)
            p = subprocess.Popen([APP, *words], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            up = until(lambda: (d / "up").exists() and (d / "up").read_text(), 5)
            time.sleep(0.1)
            p.send_signal(how)
            p.wait(5)
            gone = until(lambda: not mine(mark.encode()), 1)
            left = mine(mark.encode())
            good = bool(up) and gone
            wrong += not good
            print("ok   " if good else "WRONG", f"{name}, {how.name}:", "its recorder ends too" if good else f"left {left}" if up else f"never recorded: {p.stderr.read()[-300:]}")
            for x in left:
                os.kill(x, signal.SIGKILL)
print(f"6 checks, {wrong} wrong")
sys.exit(wrong > 0)
