"""rig.py's ports, monitor, pull, send and syx beside `guitarmood rig`'s, on MIDI ports made here.

    uv run --with python-rtmidi --with numpy python blood/golden/app/pedal_midi.py APP

Nothing is sent to a port of anybody else's: every command that sends names this run's own port, whose name has a random word in
it, or must send nothing. `ports` lists what's there and sends nothing. Files go to a folder in /dev/shm that's removed.
"""
import json
import os
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "runner/side"))
import leave  # noqa: E402

leave.nothing()

import rtmidi

app, source = Path(sys.argv[1]).resolve(), Path(__file__).resolve().parents[3]
tag = f"Stand-in {secrets.token_hex(4)}"
work = Path(tempfile.mkdtemp(prefix="pedal-midi-", dir="/dev/shm"))
repo, home = work / "repo", work / "home"
shutil.copytree(source / "rigs", repo / "rigs")
shutil.copytree(source / "lib", repo / "lib")
for f in source.glob("*.py"):
    shutil.copy(f, repo / f.name)
env = {"HOME": str(home), "PATH": "/usr/bin", "RIG_REPO": str(repo), "PYTHONPATH": os.environ.get("PYTHONPATH", ""), "PYTHONDONTWRITEBYTECODE": "1",
       "PYTHONUNBUFFERED": "1", "LANG": "C.UTF-8"}
old, new = [sys.executable, str(repo / "rig.py")], [str(app), "rig"]
checks, wrong = 0, 0

heard = []
ear = rtmidi.MidiIn(name=tag)
ear.ignore_types(sysex=False)
ear.set_callback(lambda e, _: heard.append(bytes(e[0])))
ear.open_virtual_port("pedal in")
mouth = rtmidi.MidiOut(name=tag)
mouth.open_virtual_port("pedal out")
time.sleep(0.2)


def ok(what, good, more=""):
    global checks, wrong
    checks += 1
    if not good:
        wrong += 1
        print(f"  wrong: {what} {str(more)[:900]}")


def run(argv, stdin=""):
    """-> code, words, the messages that came"""
    heard.clear()
    r = subprocess.run(argv, input=stdin, capture_output=True, text=True, env=env, cwd=repo, timeout=20)
    time.sleep(0.2)
    return r.returncode, r.stdout, r.stderr, list(heard)


def listening(argv, say, until=None):
    """Starts it, plays `say` once it listens, and ends it with Ctrl-C, or waits for its own end."""
    before = connected()
    p = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env, cwd=repo)
    end = time.time() + 10
    while connected() == before and time.time() < end:
        time.sleep(0.02)
    time.sleep(0.3)
    for m in say:
        mouth.send_message(m)
        time.sleep(0.004)
    time.sleep(0.5)
    if until is None:
        p.send_signal(signal.SIGINT)
    out, err = p.communicate(timeout=10)
    return p.returncode, out, err


def connected():
    """Who listens to the stand-in's way out."""
    text = Path("/proc/asound/seq/clients").read_text()
    return [x.strip() for part in text.split("Client ") if tag in part for x in part.splitlines() if "Connecting To" in x]


try:
    for _ in range(20):  # other programs' ports come and go, even between two looks: once the list holds still, the two agree
        a, b = run([*old, "ports"]), run([*new, "ports"])
        if a[:2] == b[:2] == run([*old, "ports"])[:2]:
            break
    ok("ports", a[:2] == b[:2] and tag in a[1], (a, b))
    port = [x for x in json.loads(b[1])["out"] if tag in x]
    ok("the stand-in is one port", len(port) == 1, port)

    f = work / "old.syx"
    a = run([*old, "syx", "--universal", str(f)])
    b = run([*new, "syx", "--universal", str(work / "new.syx")])
    ok("syx", a[0] == b[0] == 0 and f.read_bytes() == (work / "new.syx").read_bytes() and len(f.read_bytes()) == 2352 and a[1].replace("old.syx", "new.syx") == b[1], (a, b))
    run([*new, "syx"])
    ok("syx without a name", (home / "Music/fcb-rig/fcb1010-universal.syx").read_bytes() == f.read_bytes())
    dump = f.read_bytes()

    a, b = (run([*x, "send", "--port", tag.lower(), "--yes"]) for x in (old, new))
    ok("send --yes", a == b and a[3] == [dump], (a[:3], b[:3], [len(x) for x in a[3]], [len(x) for x in b[3]]))
    a, b = (run([*x, "send", "--port", tag], "\n") for x in (old, new))
    ok("send, with Enter", a[0] == b[0] == 0 and a[3] == b[3] == [dump] and a[1].replace("uv run rig.py", "guitarmood rig") == b[1], (a[1], b[1]))
    b = run([*new, "send", "--port", tag])
    ok("send, and stdin ends before Enter", b[0] == 1 and b[3] == [] and "Nothing was sent" in b[2], b)
    b = run([*new, "send"], "\n")
    ok("send without a port is a dry run", b[0] == 0 and b[3] == [] and "Nothing was sent" in b[1] and port[0] in b[1], b)
    b = run([*new, "send", "--yes"], "\n")
    ok("so is --yes without a port", b[0] == 0 and b[3] == [] and "Nothing was sent" in b[1], b)
    for words in (["send", "--legacy"], ["send", "--port", tag, "--yes", "--legacy"], ["syx", "--legacy"]):
        b = run([*new, *words], "\n")
        ok(" ".join(words), b[0] == 2 and b[3] == [] and "never sent" in b[2], b)
    for name in ("no such port " + tag, ""):
        b = run([*new, "send", "--port", name, "--yes"], "\n")
        ok(f"--port {name!r}", b[0] in (1, 2) and b[3] == [], b)
    second = rtmidi.MidiIn(name=tag)
    second.open_virtual_port("another")
    a, b = (run([*x, "send", "--port", tag, "--yes"]) for x in (old, new))
    ok("two ports with that name", a[0] == b[0] == 1 and a[3] == b[3] == [] and "matched 2" in b[2], (a, b))
    second.close_port()
    second.delete()

    sys.path.insert(0, str(repo))
    import rig
    say = []
    for bank in range(10):
        for sw in range(1, 11):
            kind, ch, *v = rig.address(bank, sw)
            say.append([(0xC0 if kind == "pc" else 0xB0) | ch, *v])
    say += [[0x90, 64, 100], [0x91, 64, 0], [0x82, 64, 5], [0xA0, 1, 2], [0xD3, 9], [0xE0, 0, 64], [0xE0, 5, 0], [0xEF, 127, 127], [0xB0, 7, 99], [0xBF, 106, 12], [0xBF, 1, 2], [0xC0, 3]]
    for more in ([], ["--json"]):
        a, b = (listening([*x, "monitor", "--port", tag, *more], say) for x in (old, new))
        ok(f"monitor {more}", a == b and len(a[1].splitlines()) >= len(say), next(((x, y) for x, y in zip(a[1].splitlines(), b[1].splitlines()) if x != y), (len(a[1].splitlines()), len(b[1].splitlines()), a[0], b[0], a[2], b[2])))

    other = rig.universal()
    other.preset[36].cc1_value = 9
    changed = bytes(other.get_raw_sysex())
    for name, data in (("the map", dump), ("another", changed), ("cut short", dump[:900] + b"\xf7")):
        got = []
        for x in (old, new):
            (repo / "device-backup.syx").unlink(missing_ok=True)
            r = listening([*x, "pull", "--port", tag], [[0xC0, 1], list(data)], until="its end")
            got.append((*r, (repo / "device-backup.syx").read_bytes() if (repo / "device-backup.syx").exists() else None))
        a, b = got
        if name == "another":  # Python goes on with the old layout, which Blood doesn't have
            ok("pull another", a[3] == b[3] == data and a[0] == b[0] and a[1].split(" Comparing")[0] in b[1], (a[1][-900:], b[1][-300:]))
        else:
            ok(f"pull {name}", a == b and (a[3] == data if name == "the map" else a[3] is None and a[0] == 1), (a[:3], b[:3]))
    p = listening([*new, "pull", "--port", tag], [])
    ok("pull, and Ctrl-C", p[0] == 1 and "Nothing received" in p[2], p)
finally:
    ear.close_port()
    mouth.close_port()
    shutil.rmtree(work)
print(f"{checks} checks, {wrong} wrong")
sys.exit(1 if wrong else 0)
