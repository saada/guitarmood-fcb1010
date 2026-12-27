"""Programs that stand in for the real ones in life.py. They touch the folder in LIFE_DIR, their own ALSA ports and nothing else.

    systemd-run, systemctl, pgrep   by those names, first on PATH: a unit is a small supervisor that starts its program again
                                    when it's killed, as rigd's unit does
    rigd, tone3000                  a host with a MIDI port and a state file, and the plugin it starts
    pw-top, pw-link, pw-dump, journalctl   what the doctor reads: a table in which rigd is late once a second while `late` is in the folder,
                                    the rig's links without what `unlinked` names, no mixer, a journal of one line and what `journal` holds,
                                    and the kernel's and PipeWire's out of the files `kernel` and `pipewire`
    pw-record                       the silence watch's two taps: see pw_record
    aseqsend                        writes down what it was told to send
    presets, session                write down that they ran
"""

import csv
import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

ME = Path(__file__).resolve()
DIR = Path(os.environ["LIFE_DIR"])
FAULTS = DIR / "faults"


def fault(name):
    """A fault that life.py asked for, once."""
    f = FAULTS / name
    if f.exists():
        f.unlink()
        return True
    return False


def note(what):
    with open(DIR / "log", "a") as f:
        f.write(f"{time.monotonic():.3f} {what}\n")


def alive(pid):
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(") ", 1)[1][0] not in "ZX"
    except OSError:
        return False


def pid_in(name):
    try:
        p = int((DIR / name).read_text())
    except (OSError, ValueError):
        return None
    return p if alive(p) else None


def program(name, *args, **kw):
    return subprocess.Popen([sys.executable, str(ME), name, *args], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, **kw)


def systemd_run(args):
    note("systemd-run" + "".join(" " + a for a in args))
    if fault("no-unit"):
        sys.exit("Failed to start transient service unit: made up")
    if pid_in("unit"):
        sys.exit("Unit rigd.service was already loaded")
    if fault("slow-unit"):
        time.sleep(1)
    program("unit", start_new_session=True, stderr=subprocess.DEVNULL)
    for _ in range(100):
        if pid_in("unit"):
            return
        time.sleep(0.02)


def unit():
    (DIR / "unit").write_text(str(os.getpid()))
    child, going, starts = None, True, 0

    def end(*_):
        nonlocal going
        going = False
        if child and child.poll() is None:
            child.terminate()
    signal.signal(signal.SIGTERM, end)
    while going:
        child = program("rigd")
        if not going:  # told to stop before there was a child to tell
            child.terminate()
        code = child.wait()
        starts = starts + 1 if (DIR / "crashes").exists() else 0
        if code == 0 or not going:
            break
        if starts > 3:  # systemd's own limit: the one that ran, and three that didn't come up
            with open(DIR / "journal", "a") as f:
                f.write("rigd.service: Start request repeated too quickly.\n")
            break
        time.sleep(0.3)
    (DIR / "unit").unlink(missing_ok=True)


def systemctl(args):
    if "show" in args:
        print("inactive" if not pid_in("unit") else "active" if pid_in("rigd") else "activating")
        return
    note("systemctl " + " ".join(args))
    if args[-1] == "rigd" and (p := pid_in("unit")):
        os.kill(p, signal.SIGTERM)
        for _ in range(300):
            if not alive(p):
                return
            time.sleep(0.02)


def pgrep(_args):
    p = pid_in("rigd")
    if p:
        print(f"{p} /stand-in/rigd run config.json")
    sys.exit(0 if p else 1)


def ears():
    """rigd's ears for a tuner: an A string, 5 cents flat, every 1024 samples."""
    import socket
    import threading
    path = DIR / "ears.sock"
    path.unlink(missing_ok=True)
    s = socket.socket(socket.AF_UNIX)
    s.bind(str(path))
    s.listen()

    def one(c):
        try:
            if c.makefile().readline() == "tuner\n":
                note("a tuner listens")
                while True:
                    c.sendall(b'{"hz": 109.6827, "db": -20.0}\n')
                    time.sleep(1024 / 48000)
        except OSError:
            note("the tuner left")

    def serve():
        while True:
            threading.Thread(target=one, args=(s.accept()[0],), daemon=True).start()
    threading.Thread(target=serve, daemon=True).start()
    return str(path)


def pw_top():
    late = 0
    while True:
        late += (DIR / "late").exists()
        print("S   ID  QUANT   RATE    WAIT    BUSY   W/Q   B/Q  ERR FORMAT           NAME")
        print("R   60    512  48000  90.1us  45.0us  0.01  0.01    0    S32LE 2 48000 alsa_output.example")
        print(f"R   70    512  48000  90.1us 900.0us  0.01  0.12 {late:4d}    F32P 1 48000  + rigd-front", flush=True)
        time.sleep(0.5)


def pw_link(args):
    links = [("Example:capture_1", "rigd-front:in"), ("rigd-bus:out_l", "Example:playback_FL"), ("rigd-bus:out_r", "Example:playback_FR")]
    gone = (DIR / "unlinked").read_text().split() if (DIR / "unlinked").exists() else []
    made = DIR / "tap-links"
    if args == ["-l"]:
        for a, b in links + [x.split(" ") for x in (made.read_text().splitlines() if made.exists() else [])]:
            if b not in gone:
                print(f"{a}\n  |-> {b}\n{b}\n  |<- {a}")
    elif args == ["-i"]:
        for p in sorted(DIR.glob("tap-ports-*")):
            print(p.read_text(), end="")
    elif args[1].startswith("guitarmood-silence"):
        with made.open("a") as f:
            f.write(" ".join(args) + "\n")
    else:
        note("pw-link " + " ".join(args))


def pw_record(args):
    """A tap on the sound: a tone in the guitar's while `playing` is in the folder, and in the rig's too unless `dead` is. Nothing until it's linked."""
    import array
    import math
    name = re.search(r"node.name = (\S+)", args[args.index("-P") + 1])[1]
    n = int(args[args.index("--channels") + 1])
    ports = [f"{name}:input_{x}" for x in (["MONO"] if n == 1 else ["FL", "FR"])]
    (DIR / f"tap-ports-{name}").write_text("".join(p + "\n" for p in ports))
    note("pw-record " + " ".join(args))
    made = DIR / "tap-links"
    while not (made.exists() and all(p in made.read_text() for p in ports)):
        time.sleep(0.02)
    tone = array.array("f", [0.1 * math.sin(k // n * 0.0288) for k in range(1024 * n)]).tobytes()
    due = time.monotonic()
    while True:
        on = (DIR / "playing").exists() and (n == 1 or not (DIR / "dead").exists())
        sys.stdout.buffer.write(tone if on else bytes(len(tone)))
        sys.stdout.buffer.flush()
        due += 1024 / 48000
        time.sleep(max(0, due - time.monotonic()))


def journal(args):
    """The kernel's or PipeWire's journal: the lines "SECONDS MESSAGE" of the file `kernel` or `pipewire`, from --since on and as they come."""
    f = DIR / ("kernel" if "_TRANSPORT=kernel" in args else "pipewire")
    since, about = float(args[args.index("--since") + 1][1:]), re.compile(args[args.index("-g") + 1])
    note("journal " + f.name)
    told = 0
    while True:
        lines = f.read_text().splitlines() if f.exists() else []
        for x in lines[told:]:
            t, m = x.split(" ", 1)
            if float(t) >= since and about.search(m):
                print(json.dumps({"MESSAGE": m, "__REALTIME_TIMESTAMP": str(int(float(t) * 1e6))}), flush=True)
        told = len(lines)
        time.sleep(0.1)


def pitch_kept():
    """Where rigd starts: what tone.csv says, when the case has a copy of it."""
    f = DIR / "repo/rigs/tone.csv"
    if not f.exists():
        return 0
    rows = list(csv.reader(f.read_text().splitlines()))
    return round(float(next(r for r in rows if r and r[0] == "*")[rows[0].index("pitch_st")] or 0))


def rigd():
    from alsa_midi import EventType, PortCaps, SequencerClient
    pitch = pitch_kept()
    if fault("rigd-fails"):
        sys.exit(0)
    if (DIR / "crashes").exists():
        time.sleep(1)
        with open(DIR / "journal", "a") as f:
            f.write("thread 'main' panicked at made up\n")
        sys.exit(1)
    (DIR / "rigd").write_text(str(os.getpid()))
    note(f"rigd {os.getpid()}")
    stuck = fault("stuck")
    going = True

    def end(*_):
        nonlocal going
        going = going and stuck
    signal.signal(signal.SIGTERM, end)
    plugin = program("tone3000", str(os.getpid()))
    client = SequencerClient(os.environ["LIFE_RIG"])
    port = client.create_port("FCB", PortCaps.WRITE | PortCaps.SUBS_WRITE)
    time.sleep(0.3)
    if not fault("half"):  # up as a process, and never ready
        state = {"pid": os.getpid(), "plugins": {"Tuner Mute": False}, "ears": ears(), "pitch": pitch}
        (DIR / "state.json").write_text(json.dumps(state))
    while going:
        if plugin.poll() is not None:  # rigd starts a plugin's process again
            note("tone3000 again")
            plugin = program("tone3000", str(os.getpid()))
        e = client.event_input(timeout=0.02)
        if e is not None and e.type in (EventType.CONTROLLER, EventType.PGMCHANGE):
            with open(DIR / "heard", "a") as f:  # every one, whole: `cc CH CC VALUE`, `pc CH PROGRAM`
                f.write(f"cc {e.channel} {e.param} {e.value}\n" if e.type == EventType.CONTROLLER else f"pc {e.channel} {e.value}\n")
        if e is not None and e.type == EventType.CONTROLLER:
            note(f"midi {e.param} {e.value}")
        if e is not None and e.type == EventType.PGMCHANGE:
            note(f"preset {e.value}")
        if e is not None and e.type == EventType.SYSEX and bytes(e.data)[:3] == b"\xf0\x7d\x01" and not fault("deaf"):
            state["pitch"] = bytes(e.data)[3] - 64
            note(f"pitch {state['pitch']}")
            (DIR / "state.tmp").write_text(json.dumps(state))
            (DIR / "state.tmp").rename(DIR / "state.json")
    plugin.kill()
    plugin.wait()
    del port
    client.close()


def tone3000():
    (DIR / "tone3000").write_text(str(os.getpid()))
    while os.getppid() == int(sys.argv[2]):  # the host that started it, also when that died before this line
        time.sleep(0.05)


def main():
    name, args = sys.argv[1], sys.argv[2:]
    if name in ("presets", "session"):
        note(name)
        if fault(f"{name}-slow"):
            time.sleep(20)
        if fault(f"{name}-fails"):
            sys.exit(f"{name}: made-up mistake")
    elif name == "aseqsend":
        note("aseqsend " + " ".join(args[2:]))
        assert re.fullmatch(r"\d+:0", args[1])
        if args[2:5] == ["F0", "7D", "01"]:  # a retune really goes there, and only to our own rig
            assert re.search(rf'^Client +{args[1][:-2]} : "{re.escape(os.environ["LIFE_RIG"])}"', Path("/proc/asound/seq/clients").read_text(), re.M)
            os.execv("/usr/bin/aseqsend", ["aseqsend", *args])
    elif name in ("systemctl", "pgrep"):
        {"systemctl": systemctl, "pgrep": pgrep}[name](args)
    elif name == "pw-top":
        pw_top()
    elif name == "pw-link":
        pw_link(args)
    elif name == "pw-dump":
        print("[]")
    elif name == "journalctl":
        journal(args) if "-f" in args else print("a made-up line\n" + ((DIR / "journal").read_text() if (DIR / "journal").exists() else ""), end="")
    elif name == "pw-record":
        pw_record(args)
    elif name == "systemd-run":
        systemd_run(args)
    else:
        {"unit": unit, "rigd": rigd, "tone3000": tone3000}[name]()


if __name__ == "__main__":
    main()
