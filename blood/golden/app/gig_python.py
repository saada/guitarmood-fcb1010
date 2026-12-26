"""Today's GuitarMood plays the same song with the same made-up player as gig.py, and the two records.json are compared.

    python golden/app/gig_python.py APP BLOOD_RECORDS SCRATCH      (about 30 s; SCRATCH is new, and is its HOME)

One difference is meant and isn't in records.json: Python's Gig sends the song's saved pitch to the rig, and Blood's never does,
because the pitch shift is one setting for the whole rig (app/gig_tests.blood holds it to that).

mpv and the ears are gig_world's, so nothing here can reach a sound device or the rig.
"""

import json
import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
APP, THEIRS, HOME = (Path(x).resolve() for x in sys.argv[1:4])
HOME.mkdir(parents=True)
for k in [k for k in os.environ if k.startswith(("XDG_", "GUITARMOOD", "SHORTS", "WAYLAND", "DISPLAY", "PIPEWIRE", "DBUS"))]:
    del os.environ[k]
RUN = Path(tempfile.mkdtemp(prefix="gig-", dir="/dev/shm"))
os.environ |= {"HOME": str(HOME), "XDG_RUNTIME_DIR": str(RUN), "RIG_QUANTUM": "128", "QT_QPA_PLATFORM": "offscreen", "PATH": f"{HOME}/bin:/usr/bin"}
sys.path[:0] = [str(REPO), str(REPO / "guitarmood/src"), str(HERE)]
import gig_world  # noqa: E402

gig_world.make(HOME, str(APP), REPO)
(HOME / "bin").mkdir()
gig_world.quiet_mpv(HOME / "bin")

from PySide6.QtCore import QCoreApplication  # noqa: E402
from guitarmood import gig_bridge, highway_bridge, live_bridge  # noqa: E402

app = QCoreApplication([])
notes = gig_world.plan(gig_world.song(str(APP), REPO, HOME, "made-alpha"))
ears = gig_world.Ears(RUN / "ears.sock", notes, lambda: next(RUN.glob("fcb-gig-*.sock")))
live = live_bridge.Live(practice=lambda: gig.current_run(), ears=lambda: str(RUN / "ears.sock"))
road = highway_bridge.Highway(store=HOME / "highway.json")
gig = gig_bridge.Gig(live=live, highway=road)
off = []
live.noteJudged.connect(lambda e: off.append(e.get("dt_ms")))
gig.refresh()
gig.select("made-alpha")
gig.start()
began, paused = time.monotonic(), 0
while gig._phase != "done" and time.monotonic() - began < 45:
    app.processEvents()
    time.sleep(0.002)
    if gig._speed == 100 and gig._phase == "playing" and (gig._player.position() or 0) > 3.2:
        gig.nudgeSpeed(-1)
    if not paused and gig._phase == "playing" and (gig._player.position() or 0) > 6.5:
        paused = 1
        gig.pause()
    elif paused == 1:
        paused = 2
        gig.resume()
phase = gig._phase
gig.shutdown()
live.stop()
ears.close()
mine = json.loads((HOME / ".config/guitarmood/gig/records.json").read_text())
theirs = json.loads(THEIRS.read_text())


def timeless(x):
    if isinstance(x, dict):
        return {k: timeless(v) for k, v in x.items() if k != "t"}
    return [timeless(v) for v in x] if isinstance(x, list) else x


same = json.dumps(timeless(mine)) == json.dumps(timeless(theirs))
print("Python", phase, json.dumps(timeless(mine)))
print("Blood ", json.dumps(timeless(theirs)))
print("the same, key for key and in the same order" if same else "different")
for f in RUN.iterdir():
    f.unlink()
RUN.rmdir()
off = sorted(x for x in off if isinstance(x, (int, float)) and abs(x) < 30)
print("ms off, Python's middle note and the range:", *([off[len(off) // 2], off[0], off[-1]] if off else ["none"]))
sys.exit(0 if same else 1)
