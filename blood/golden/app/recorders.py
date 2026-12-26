"""No recorder outlives the program that started it. A recorder that nothing is linked to writes nothing, so a closed pipe never ends it:
experiments D148. Each program that listens is started on a stand-in that stays silent, then asked to end, or killed outright.
The same for APP-film's cameras and phone relays, whose stand-in hangs: it hears no SIGINT, as ffmpeg doesn't while its camera is stuck (D150).
`early`: it's killed before `setpriv` has asked the kernel for its signal, which a slow stand-in for `setpriv` makes long enough to hit (D152).

    python golden/app/recorders.py APP   (under a minute; no camera, phone, network, rig, sound server or home folder is used)
"""
import json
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
checks = wrong = 0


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
    # a Section, a phone and a camera, for APP-film
    shorts, place = d / "shorts", d / "place.json"
    (shorts / "sections").mkdir(parents=True)
    (d / "song.flac").touch()
    (shorts / "sections/made.json").write_text(json.dumps({"name": "Made", "record": str(d / "song.flac"), "cue": 0.0, "first_note": 0.5, "end": 9.0, "order": 0, "bpm": 120}))
    phone = {"name": "fretboard", "kind": "srt", "port": 9001, "role": "fretboard"}
    camera = {"name": "wide", "kind": "v4l2", "device": "/made/up/camera", "size": "1280x720", "fps": 30, "role": "wide"}
    hung = d / "bin/hung"
    hung.write_text("#!/bin/sh\ntrap '' INT\necho $$ >\"$HOME/up\"\nwhile :; do sleep 0.2; done\n")
    hung.chmod(0o755)
    rig = d / "bin/rig"
    rig.write_text("#!/bin/sh\nexec sleep 600\n")
    rig.chmod(0o755)
    place.write_text(json.dumps({"shorts": str(shorts), "records": str(d), "cache": str(d / "cache"), "trash": str(d / "trash"), "camera": str(hung), "rig": [str(rig)], "player": ["true"], "found": "",
                                 "clips": str(d), "channel": "", "outbox": str(d / "outbox.json"), "wide": 108, "high": 192, "kind": "x264", "pause": 0.1, "silent_ok": True}))
    film = [f"{APP}-film", str(place)]
    for name, words, limit, angles in (
            ("the doctor's tap", [APP, "doctor", "tap", "in"], 1, []), ("the mini-games' ear", [APP, "ear", "new", "512"], 1, []),
            ("a guitar's noise", [APP, "guitar", "noise", str(d), str(Path(__file__).resolve().parents[3]), "jp70", "512"], 1, []),
            ("the phones' relays", [*film, "relays"], 4, [phone]), ("a Take's camera", [*film, "one", "made"], 4, [camera]), ("a phone's recorder", [*film, "one", "made"], 4, [phone]),
            ("a camera's picture", [*film, "preflight", "made"], 1, [camera])):
        for how in (signal.SIGTERM, signal.SIGKILL, "early"):
            for x in ("up", "asked", "bin/setpriv"):
                (d / x).unlink(missing_ok=True)
            if how == "early":
                (d / "bin/setpriv").write_text('#!/bin/sh\necho $$ >"$HOME/asked"\n/usr/bin/sleep 0.3\nexec /usr/bin/setpriv "$@"\n')
                (d / "bin/setpriv").chmod(0o755)
            (shorts / "angles.json").write_text(json.dumps(angles))
            p = subprocess.Popen(words, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if how == "early":
                up = until((d / "asked").exists, 5)
                p.kill()
                p.wait(5)
                time.sleep(0.6)  # the stand-in is through, and what it starts has started
                up = up and not (d / "up").exists()
            else:
                up = until(lambda: (d / "up").exists() and (d / "up").read_text(), 5)
                time.sleep(0.1)
                p.send_signal(how)
                p.wait(5)
            gone = until(lambda: not mine(mark.encode()), limit)
            left = mine(mark.encode())
            good = bool(up) and gone
            checks += 1
            wrong += not good
            print("ok   " if good else "WRONG", f"{name}, {getattr(how, 'name', how)}:", ("it never starts" if how == "early" else "its recorder ends too") if good else f"left {left}" if left or how == "early" else f"never recorded: {p.stderr.read()[-300:]}")
            for x in left:
                os.kill(x, signal.SIGKILL)
print(f"{checks} checks, {wrong} wrong")
sys.exit(wrong > 0)
