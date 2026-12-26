"""The real filming screens on a display of their own, filming made-up clips through stand-ins and driven by clicks and keys, one a line:
click X Y, key NAMES, type TEXT, wait S, picture NAME, expect WORDS (in what the window says of itself).
With GUARD in the environment (runner's guard program) the stand-in rig of runner/side is up too, and `pedal BANK SWITCH` is a press. The display
and its rules are golden/app/window.py's: no desktop, no camera, no sound device, no network, and nothing left at the end. With CAMERAS=WORK, cameras.py's folder, the cameras are its made-up ones instead of clips: found, opened and recorded.

    python golden/filming/live/window.py APP CLIPS SCRATCH [SHORTS [NAME]] < steps     (from blood/; APP-film beside APP; CLIPS from clips.py; about two minutes)
"""
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP, CLIPS, SCRATCH = (Path(p).resolve() for p in sys.argv[1:4])
OPEN = [f"open={sys.argv[5]}"] if len(sys.argv) > 5 else []
FILMED = Path(sys.argv[4]).resolve() if len(sys.argv) > 4 and sys.argv[4] else None
GUARD = os.environ.get("GUARD", "")
sys.argv = [sys.argv[0], str(APP), GUARD or "/usr/bin/false", str(SCRATCH)]
sys.path[:0] = [str(HERE.parents[1] / "app"), str(HERE)]
import clips  # noqa: E402
import window as w  # noqa: E402


def main():
    was = w.session()
    with w.Desk() as desk:
        case = w.life.Case("film") if GUARD else None
        home = case.dir if case else SCRATCH / "home"
        if os.environ.get("CAMERAS"):
            sys.argv = [sys.argv[0], f"{APP}-film", os.environ["CAMERAS"]]
            import cameras
            cameras.world()
            shorts = cameras.home("", home)[1]
            if case:  # the cues are written down, not played
                (home / "bin/pw-play").write_text(f'#!/bin/sh\necho "$@" >> "{home}/played"\n')
                (home / "bin/pw-play").chmod(0o755)
        else:
            shorts = clips.home(CLIPS, home, pause=2.0)
        if FILMED:  # Takes filmed before, by run.sh
            subprocess.run(["cp", "-a", FILMED / "takes", shorts], check=True)
        env = w.clean(WAYLAND_DISPLAY=str(w.DISPLAY))
        more = []
        if case:
            env |= case.env | {"XDG_RUNTIME_DIR": str(w.RUN)}
            more = ["rig=1", f"repo={w.BLOOD.parent}", f"python={sys.executable}", f"guard={GUARD}", f"stand-ins={w.life.HERE}/stand_ins.py",
                    f"layout={w.BLOOD}/golden/router/layout.json", f"own={case.own}", f"pedal={case.pedal}", f"client={case.rig}"]
        # without them the window would find the real systemctl on PATH
        if case and not all((case.dir / "bin" / x).exists() for x in ("systemctl", "systemd-run")):
            sys.exit("the stand-in systemctl is gone")
        g = w.BLOOD / "golden"
        log = open(SCRATCH / "app.log", "w")
        p = subprocess.Popen([str(APP), "window", f"board={g}/applogic/view.json", f"presets={g}/applogic/presets.json", f"song={w.BLOOD}/screens/highway/demo.json",
                              f"history={SCRATCH}/history", "log=1", "look=plain", *OPEN, *more], env=env, cwd=SCRATCH, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=log, start_new_session=True)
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
                elif what == "pedal":
                    bank, sw = int(rest[0]), int(rest[1])
                    e = w.ProgramChangeEvent(channel=15, value=bank * 10 + sw - 1) if sw < 6 else w.life.ControlChangeEvent(channel=15, param=96 + sw, value=bank)
                    case.client.event_output(e, port=case.port)
                    case.client.drain_output()
                elif what == "expect":
                    words, end = " ".join(rest), time.monotonic() + 15
                    while words not in (SCRATCH / "app.log").read_text().splitlines()[-1] and time.monotonic() < end:
                        time.sleep(0.02)
                    w.ok(f"{words!r}", time.monotonic() < end, (SCRATCH / "app.log").read_text().splitlines()[-1])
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
            if case:
                time.sleep(1)
                print("left of the rig:", w.left(case) or "nothing", *case.wrong)
                subprocess.run(["cp", "-a", str(case.dir), str(SCRATCH / "home-after")])
                case.close()
    w.ok("the user session's environment is as it was", w.session() == was)
    left = subprocess.run(["pgrep", "-af", "filming/live/stand_ins.py|guitarmood-film|/clips/relay-|room-wide.wav|room-picking.wav|room-fretboard.wav|(^|/)gm-film"], capture_output=True, text=True).stdout
    print("left:", left or "nothing")


if __name__ == "__main__":
    main()
