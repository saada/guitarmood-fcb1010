"""The real filming screens on a display of their own, filming made-up clips through stand-ins and driven by clicks and keys, one a line:
click X Y, key NAMES, type TEXT, wait S, picture NAME. The display
and its rules are golden/app/window.py's: no desktop, no camera, no sound device, no network, and nothing left at the end.

    python golden/filming/live/window.py APP CLIPS SCRATCH [SHORTS [NAME]] < steps     (from blood/; APP-film beside APP; CLIPS from clips.py; about two minutes)
"""
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP, CLIPS, SCRATCH = (Path(p).resolve() for p in sys.argv[1:4])
OPEN = [f"open={sys.argv[5]}"] if len(sys.argv) > 5 else []
FILMED = Path(sys.argv[4]).resolve() if len(sys.argv) > 4 and sys.argv[4] else None
sys.argv = [sys.argv[0], str(APP), "/usr/bin/false", str(SCRATCH)]
sys.path[:0] = [str(HERE.parents[1] / "app"), str(HERE)]
import clips  # noqa: E402
import window as w  # noqa: E402


def main():
    was = w.session()
    with w.Desk() as desk:
        shorts = clips.home(CLIPS, SCRATCH / "home", pause=2.0)
        if FILMED:  # Takes filmed before, by run.sh
            subprocess.run(["cp", "-a", FILMED / "takes", shorts], check=True)
        env = w.clean(WAYLAND_DISPLAY=str(w.DISPLAY))
        g = w.BLOOD / "golden"
        log = open(SCRATCH / "app.log", "w")
        p = subprocess.Popen([str(APP), "window", f"board={g}/applogic/view.json", f"presets={g}/applogic/presets.json", f"song={w.BLOOD}/screens/highway/demo.json",
                              f"history={SCRATCH}/history", "log=1", "look=plain", *OPEN], env=env, cwd=SCRATCH, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=log, start_new_session=True)
        try:
            script = sys.stdin.read().splitlines()
            for line in script:
                what, *rest = line.split("#")[0].split() or [""]
                if what == "click":
                    desk.click(int(rest[0]), int(rest[1]))
                elif what == "key":
                    desk.key(*rest)
                elif what == "wait":
                    time.sleep(float(rest[0]))
                elif what == "picture":
                    desk.picture(rest[0])
                elif what == "type":
                    subprocess.run(["wtype", "-s", "60", " ".join(rest)], env=desk.env, check=True)
        finally:
            p.terminate()
            try:
                print("ended", p.wait(8))
            except subprocess.TimeoutExpired:
                p.kill()
                print("killed")
    w.ok("the user session's environment is as it was", w.session() == was)
    left = subprocess.run(["pgrep", "-af", "filming/live/stand_ins.py|guitarmood-film"], capture_output=True, text=True).stdout
    print("left:", left or "nothing")


if __name__ == "__main__":
    main()
