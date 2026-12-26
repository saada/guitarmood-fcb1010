"""leave.py: a made-up check with a plain child, one that's deaf to every signal it can be, and one in a session of its own, ended in
each way there is. Nothing may be left.

    python blood/runner/side/leave_check.py
"""
import os
import secrets
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
tag = f"leave-{secrets.token_hex(4)}"
CHECK = f'''import sys; sys.path.insert(0, {str(HERE)!r})
import leave; leave.nothing()
import os, subprocess, time
deaf = "import signal, sys, time\\nfor s in (1, 2, 15): signal.signal(s, signal.SIG_IGN)\\nopen(sys.argv[2], 'w').close(); time.sleep(100)"
at = sys.argv[2]
ps = [subprocess.Popen([sys.executable, "-c", "import time; time.sleep(100)", {tag!r}]), subprocess.Popen([sys.executable, "-c", deaf, {tag!r}, at + "/deaf"])]
# its parent is gone at once, and it has a session of its own
subprocess.run(["setsid", "-f", sys.executable, "-c", deaf, {tag!r}, at + "/far"])
while not (os.path.exists(at + "/deaf") and os.path.exists(at + "/far")): time.sleep(0.02)
open(at + "/pid", "w").write(str(os.getpid())); os.rename(at + "/pid", at + "/ready")
try:
    if sys.argv[1] == "fails": raise ValueError("made up")
    if sys.argv[1] == "passes": sys.exit(0)
    if sys.argv[1] == "tidy":
        subprocess.run(["pkill", "-9", "-f", {tag!r} + " " + at + "/(deaf|far)$"]); ps[0].kill()
        [p.wait() for p in ps]; sys.exit(0)
    time.sleep(100)
finally:
    open(at + "/finally", "w").close()
'''


def left():
    out = []
    for p in Path("/proc").iterdir():
        if p.name.isdigit() and int(p.name) != os.getpid():
            try:
                if tag in (p / "cmdline").read_bytes().decode(errors="replace"):
                    out.append(int(p.name))
            except OSError:
                pass
    return out


wrong = 0
for way, code, tidy in (("passes", 1, True), ("tidy", 0, True), ("fails", 1, True), ("TERM", 143, True), ("INT", 143, True), ("timeout", 124, True), ("KILL", -9, True),
                        ("KILL the group", -9, True), ("KILL the check itself", 137, False)):
    at = Path(f"/dev/shm/{tag}")
    at.mkdir()
    argv = [sys.executable, "-c", CHECK, way, str(at)]
    p = subprocess.Popen(["timeout", "2", *argv] if way == "timeout" else argv, stderr=subprocess.DEVNULL, start_new_session=True)
    end = time.time() + 10
    while not (at / "ready").exists() and time.time() < end:
        time.sleep(0.01)
    if way in ("TERM", "INT", "KILL"):
        p.send_signal(getattr(signal, "SIG" + way))
    if way == "KILL the group":
        os.killpg(p.pid, signal.SIGKILL)
    if way == "KILL the check itself":
        os.kill(int((at / "ready").read_text()), signal.SIGKILL)
    got = p.wait(15)
    end = time.time() + 3
    while left() and time.time() < end:
        time.sleep(0.02)
    rest, cleaned = left(), (at / "finally").exists()
    good = got == code and not rest and cleaned == tidy
    wrong += not good
    print(f"{'ok   ' if good else 'WRONG'} {way}: code {got}, {len(rest)} left, its `finally` {'ran' if cleaned else 'did not run'}")
    for pid in rest:
        os.kill(pid, signal.SIGKILL)
    for f in at.iterdir():
        f.unlink()
    at.rmdir()
print(f"{wrong} wrong")
sys.exit(1 if wrong else 0)
