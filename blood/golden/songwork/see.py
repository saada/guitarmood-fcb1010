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
    desk.click(531, 374)
    window.ok("Play plays, without a sound device", until(lambda: any("mpv" in k and "--ao=null" in k for k in kids(m.p.pid)), 3), kids(m.p.pid))
    time.sleep(2)
    desk.picture("4-playing")
    desk.click(531, 374)
    window.ok("and stops", until(lambda: not any("mpv" in k for k in kids(m.p.pid)), 3), kids(m.p.pid))
    # the Section, and the song's notes as basic-pitch would have heard them
    ask("save", song=SONG, edit={"name": "The riff", "first_note": 2.0, "end": 14.0, "cue": 1.0, "remove": "guitar", "bpm": 120.0})
    stems = RECORDS / "stems" / SONG
    stems.mkdir(parents=True, exist_ok=True)
    (stems / "notes.json").write_text(json.dumps({"version": 1, "song": SONG, "notes": [[round(0.5 + 0.25 * i, 4), 0.2, 40 + i * 7 % 24, 0.6] for i in range(100)]}))
    time.sleep(2.5)
    desk.picture("5-section")
    ask("practice", section=next((SHORTS / "sections").glob("*.json")).stem)
    desk.click(82, 18)
    m.until("at learn |")
    desk.key("n")
    window.ok("N opens Notes", m.until("at learn/notes |"))
    time.sleep(1.5)
    desk.picture("6-notes")
    fixes = stems / "notes.corrections.json"
    desk.click(149, 283)
    time.sleep(0.3)
    desk.key("5")
    window.ok("a note is corrected", until(lambda: fixes.exists() and '"fret": 5' in fixes.read_text().replace('":5', '": 5'), 3))
    time.sleep(1)
    desk.picture("6b-corrected")
    desk.key("ctrl", "z")
    window.ok("and Ctrl+Z takes it back", until(lambda: not fixes.exists(), 3))
    desk.key("Escape")
    time.sleep(0.5)
    desk.click(110, 669)
    time.sleep(0.4)
    desk.click(400, 127)
    type_in(desk, str(HOME / "tab.gp5"))
    time.sleep(0.4)
    desk.picture("7-tab-path")
    desk.click(1100, 127)
    time.sleep(2.5)
    desk.picture("8-track")
    desk.click(600, 312)
    window.ok("a picked track is kept", until(lambda: (stems / "tab.json").exists(), 8))
    time.sleep(1.5)
    desk.picture("9-tab")


if __name__ == "__main__":
    sys.exit(main())
