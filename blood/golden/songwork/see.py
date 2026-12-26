"""Studio and Notes in the real window, by clicks and keys on a private display (golden/app/window.py's, and its rules), on a made-up
song in a scratch HOME. The programs beside it are check.py's stand-ins, and what plays goes to a null output.

    PYTHONPATH=<repo>:<repo>/guitarmood/src python golden/songwork/see.py APP SCRATCH     (from blood/)

Pictures stay in SCRATCH.
"""

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP, SCRATCH = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
sys.argv = [sys.argv[0], str(APP), str(APP), str(SCRATCH)]
sys.path[:0] = [str(HERE), str(HERE.parent / "app")]
import check  # noqa: E402
import window  # noqa: E402

HOME = SCRATCH / "home"
FAKES = SCRATCH / "fakes"
RECORDS, SHORTS = HOME / "Projects/shorts/records", HOME / "Music/fcb-rig/shorts"
SONG = check.SONG
plain_env = window.clean


def clean(**more):
    e = plain_env(**more)
    return e | {"PATH": f"{FAKES}:/usr/bin"}


def ask(do, **more):
    r = subprocess.run([str(APP), "songs", "one", str(check.REPO), json.dumps({"do": do, **more})], env=clean(SHORTS_NO_WORKER="1"), capture_output=True, text=True, check=True)
    r = json.loads(r.stdout)
    assert not r["error"], r
    return r


def kids(pid):
    out = []
    for t in Path(f"/proc/{pid}/task").iterdir():
        for k in (t / "children").read_text().split():
            try:
                out += [Path(f"/proc/{k}/cmdline").read_text().replace("\0", " ")] + kids(k)
            except OSError:
                pass
    return out


def until(want, limit=20):
    end = time.monotonic() + limit
    while time.monotonic() < end:
        if want():
            return True
        time.sleep(0.05)
    return False


def main():
    SCRATCH.mkdir()
    was = window.session()
    window.clean = clean
    with window.Desk() as desk:
        FAKES.mkdir()
        for name, text in check.FAKES.items():
            (FAKES / name).write_text(text)
            (FAKES / name).chmod(0o755)
        for f, note, extra in ((HOME / "in.flac", 196, ["-metadata", "title=Made-up Song", "-metadata", "artist=Nobody"]), (HOME / "stem.wav", 220, ["-ac", "2"])):
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", f"sine=frequency={note}:duration=30:sample_rate=44100", *extra, str(f)], check=True)
        shutil.copy(HERE.parent / "tabs/files/v510-0.gp5", HOME / "tab.gp5")
        m = window.Mood(desk, "songs", "made-up=0")
        window.ok("the window opens", m.until("at play |"))
        time.sleep(0.8)
        desk.key("shift", "s")
        m.until("at learn/studio |")
        time.sleep(1)
        desk.picture("1-empty")
        steps(desk, m)
        m.p.terminate()
        window.ok("SIGTERM ends it", m.ends(5) != "killed")
    window.ok("the user session's environment is as it was", window.session() == was)
    left = subprocess.run(["pgrep", "-af", str(SCRATCH)], capture_output=True, text=True).stdout.splitlines()
    window.ok("nothing is left running", [x for x in left if "see.py" not in x] == [], left)
    print(f"{window.checks} checks, {len(window.wrong)} wrong")
    return 1 if window.wrong else 0


def type_in(desk, text):
    subprocess.run(["wtype", "-s", "60", text, "-s", "60"], env=desk.env, check=True)


def steps(desk, m):
    desk.click(103, 669)
    time.sleep(0.4)
    desk.click(400, 127)
    type_in(desk, str(HOME / "in.flac"))
    time.sleep(0.4)
    desk.picture("2-path")
    desk.click(1100, 127)
    window.ok("a pasted path adds the song", until(lambda: (RECORDS / f"{SONG}.flac").exists(), 5))
    window.ok("and its Backing is made", until(lambda: len(list((RECORDS / "backing").glob("*.flac"))) == 2, 25))
    time.sleep(2.5)
    desk.picture("3-song")


if __name__ == "__main__":
    sys.exit(main())
