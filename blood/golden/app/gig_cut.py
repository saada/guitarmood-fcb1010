"""Three cuts in the real window: mpv killed in the middle of a song, mpv killed after the last note, and the app killed (SIGKILL) the
moment its results are on the screen. The last two must keep their score.

    python golden/app/gig_cut.py APP GUARD SCRATCH      (as window.py; about 80 s)
"""

import json
import os
import signal
import subprocess
import sys
import time

import window
from window import SCRATCH, Desk, Mood, ok
import gig_world
import life  # window.py found it

APP, REPO = str(window.APP), window.BLOOD.parent


def main():
    with Desk() as desk:
        c = life.Case("gig")
        window.plug(c)
        c.env["RIG_QUANTUM"] = "128"
        ears = None
        try:
            gig_world.make(c.dir, APP, REPO)
            gig_world.quiet_mpv(c.dir / "bin")
            packet = gig_world.song(APP, REPO, c.dir, "made-alpha")
            find = lambda: next(iter(list(c.dir.glob("fcb-gig-*.sock")) + list(window.RUN.glob("fcb-gig-*.sock"))))
            gig = c.dir / ".config/guitarmood/gig"
            runs = lambda: len(json.loads((gig / "records.json").read_text())["runs"])
            m = Mood(desk, "cut", "look=forge", "made-up=0", case=c)
            ok("the rig is live", m.until("rig live", 15), m.at())
            state = json.loads((c.dir / "state.json").read_text())
            (c.dir / "state.json").write_text(json.dumps(state | {"ears": str(c.dir / "judge.sock")}))
            ears = gig_world.Ears(c.dir / "judge.sock", gig_world.plan(packet), find)
            desk.click(window.BAR["Gig"], 18)
            ok("Gig opens", m.until("at gig |"), m.at())
            time.sleep(1.5)

            def kill_at(s):
                """This case's own mpv, found by its socket's path."""
                end, p = time.monotonic() + 35, None
                while time.monotonic() < end:
                    try:
                        p = p or gig_world.Mpv(find())
                        if (p.get("time-pos") or 0) >= s:
                            sock = str(find())
                            for pid in subprocess.run(["pgrep", "-f", f"^/usr/bin/mpv.*{sock}"], capture_output=True, text=True).stdout.split():
                                os.kill(int(pid), signal.SIGKILL)
                            return True
                    except (OSError, StopIteration, ValueError):
                        p = None
                    time.sleep(0.005)

            desk.key("Return")
            ok("a song plays and mpv is killed", kill_at(4))
            time.sleep(2)
            desk.picture("killed-in-the-middle")
            ok("no score", runs() == 0)
            desk.key("Return")
            last = max(n["t"] for n in packet["notes"])
            ok("Enter starts it again, and mpv is killed after the last note", kill_at(last + 0.05))
            time.sleep(3)
            desk.picture("killed-after-the-last-note")
            ok("the score is kept", runs() == 1, runs())
            button = lambda: desk.pixels("60,622 4x4")
            orange = button()
            desk.key("Return")
            time.sleep(3)
            ok("the third run is on", button() != orange)
            end = time.monotonic() + 40
            while button() != orange and time.monotonic() < end:
                pass
            m.p.kill()
            m.p.wait(5)
            ok("killed as its results came up: the score is kept", runs() == 2, runs())
            ok("and nothing says it was cut off", not (gig / "playing.txt").exists())
        finally:
            if ears:
                ears.close()
            c.close()
    print(f"{window.checks} checks, {len(window.wrong)} wrong")
    return 1 if window.wrong else 0


if __name__ == "__main__":
    sys.exit(main())
