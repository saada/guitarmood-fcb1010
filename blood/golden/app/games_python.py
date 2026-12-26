"""Today's GuitarMood plays the same 24 beats of Pocket with the same made-up player as games.py, and the kept rounds are compared:
the numbers of Pocket, and for every game which numbers are kept, in which order.

    python golden/app/games_python.py BLOOD_SCORES SCRATCH      (about 30 s; SCRATCH is new, and is its HOME)

GuitarMood's games hear a recorder where Blood hears rigd's ears, so the ear here is gig_world's, one block later: that is how much
later a recorder gives the same sample.
"""

import json
import os
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
THEIRS, HOME = (Path(x).resolve() for x in sys.argv[1:3])
HOME.mkdir(parents=True)
for k in [k for k in os.environ if k.startswith(("XDG_", "GUITARMOOD", "SHORTS", "WAYLAND", "DISPLAY", "PIPEWIRE", "DBUS"))]:
    del os.environ[k]
RUN = Path(tempfile.mkdtemp(prefix="games-", dir="/dev/shm"))
os.environ |= {"HOME": str(HOME), "XDG_RUNTIME_DIR": str(RUN), "RIG_QUANTUM": "128", "QT_QPA_PLATFORM": "offscreen", "PATH": f"{HOME}/bin:/usr/bin"}
sys.path[:0] = [str(REPO), str(REPO / "guitarmood/src"), str(HERE)]
import gig_world  # noqa: E402

(HOME / "bin").mkdir()
gig_world.quiet_mpv(HOME / "bin")

from PySide6.QtCore import QCoreApplication  # noqa: E402
from guitarmood import live_bridge, minigames, minigames_bridge  # noqa: E402

app = QCoreApplication([])
BEATS = minigames.beat_plan(75.0)
STOP_AT = [b for b in BEATS if not b["count"]][23]["t"] + 0.3
ears = gig_world.Ears(RUN / "ears.sock", gig_world.strokes(BEATS), lambda: next(RUN.glob("guitarmood-games-*.sock")), sweep=True)


class Ear:
    def __init__(self, on_note, pitch):
        self.on_note = on_note

    def start(self):
        self.s = socket.socket(socket.AF_UNIX)
        self.s.connect(str(RUN / "ears.sock"))
        self.s.sendall(b"judge 1.0\n")
        threading.Thread(target=self.read, daemon=True).start()

    def read(self):
        clock = minigames_bridge.lj.SampleClock()
        try:
            for line in self.s.makefile("r"):
                x = json.loads(line)
                clock.add(x["c"][1], x["c"][0])
                for o in x.get("o", ()):
                    at = clock.time_of(o["i"]) + 128 / 48000
                    self.on_note({**o, "arrival": at, "pluck_at": at - live_bridge.capture_s() - live_bridge.ONSET_BIAS, "read": "onset", "at": time.monotonic()})
        except (OSError, ValueError):
            pass

    def stop(self):
        self.s.shutdown(socket.SHUT_RDWR)


games = minigames_bridge.Games(ear=Ear)
games.setShown(True)


def play(name, over):
    games.pick(name)
    games.go()
    end = time.monotonic() + 40
    while not over() and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.002)
    games.stop()


t = time.monotonic()
play("hunt", lambda: time.monotonic() - t > 6)
play("pocket", lambda: games._met is not None and (games._met.position() or 0) >= STOP_AT)
t = time.monotonic()
play("shapes", lambda: time.monotonic() - t > 6)
games.shutdown()
ears.close()
mine = json.loads((HOME / ".config/guitarmood/minigames.json").read_text())["rounds"]
theirs = json.loads(THEIRS.read_text())["rounds"]
wrong = 0
for a, b in zip(mine, theirs, strict=True):
    same = list(a) == list(b) and [type(v) for v in a.values()] == [type(v) for v in b.values()]
    wrong += not same
    print(a["game"], "keeps the same things" if same else f"differs: {list(a.items())} / {list(b.items())}")
a, b = mine[1], theirs[1]
off = {k: (a[k], b[k]) for k in a if k != "at" and a[k] != b[k]}
print("Pocket, Python", json.dumps(a))
print("Pocket, Blood ", json.dumps(b))
print("differs in", off or "nothing")
for f in RUN.iterdir():
    f.unlink()
RUN.rmdir()
sys.exit(wrong)
