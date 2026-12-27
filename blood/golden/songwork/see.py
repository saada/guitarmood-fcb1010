"""Studio and Notes in the real window, by clicks and keys on a private display (golden/app/window.py's, and its rules), on a made-up
song in a scratch HOME. The programs beside it are stand-ins, and what plays goes to a null output.

    python golden/songwork/see.py APP SCRATCH songs|jobs     (from blood/)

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
APP, SCRATCH, WHICH = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), sys.argv[3]
sys.argv = [sys.argv[0], str(APP), str(APP), str(SCRATCH)]
sys.path[:0] = [str(HERE), str(HERE.parent / "app")]
import made  # noqa: E402
import window  # noqa: E402

HOME = SCRATCH / "home"
FAKES = SCRATCH / "fakes"
RECORDS, SHORTS = HOME / "Projects/shorts/records", HOME / "Music/fcb-rig/shorts"
SONG = "made-up-song"
REPO = HERE.parents[2]
STAND_INS = {
    "pgrep": "#!/bin/sh\ntest -e \"$HOME/live\" && echo '7 rigd run config.json'\n",
    "notify-send": "#!/bin/sh\n",
    "systemd-run": "#!/bin/sh\nexit 1\n",  # so a worker is a plain process of its own
    "claude": "#!/bin/sh\necho '{\"type\":\"system\",\"subtype\":\"init\"}'\nsleep 1\necho '{\"name\": \"Solo\", \"first_note\": 12.5, \"end\": 20, \"bpm\": 120}' > result.json\n",
    "uv": """#!/bin/sh
case "$*" in *'python -c pass') exit 0 ;; esac  # it has Demucs
[ -e "$HOME/break" ] && { echo 'no memory left' >&2; exit 4; }
i=0; while [ $i -lt 16 ]; do printf ' 25%%|##  | 11.7/46.8 [00:10<00:30]' >&2; sleep 0.5; i=$((i + 1)); done
while [ "$1" != -o ]; do shift; done
d="$2/htdemucs_6s/$(basename "$3" .flac)"; mkdir -p "$d"
for s in drums bass other vocals guitar piano; do cp "$HOME/stem.wav" "$d/$s.wav"; done
""",
}
plain_env = window.clean


def clean(**more):
    e = plain_env(**more)
    return e | {"PATH": f"{FAKES}:/usr/bin"}


def ask(do, **more):
    r = subprocess.run([str(APP), "songs", "one", str(REPO), json.dumps({"do": do, **more})], env=clean(SHORTS_NO_WORKER="1"), capture_output=True, text=True, check=True)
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
        for name, text in STAND_INS.items():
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
        {"songs": songs, "jobs": jobs}[WHICH](desk, m)
        m.p.terminate()
        window.ok("SIGTERM ends it", m.ends(5) != "killed")
    window.ok("the user session's environment is as it was", window.session() == was)
    left = subprocess.run(["pgrep", "-af", str(SCRATCH)], capture_output=True, text=True).stdout.splitlines()
    window.ok("nothing is left running", [x for x in left if "see.py" not in x] == [], left)
    print(f"{window.checks} checks, {len(window.wrong)} wrong")
    return 1 if window.wrong else 0


def type_in(desk, text):
    subprocess.run(["wtype", "-s", "60", text, "-s", "60"], env=desk.env, check=True)


def songs(desk, m):
    """A song added and played, a note corrected and put back, a tab imported."""
    desk.click(103, 632)
    time.sleep(0.4)
    desk.click(400, 146)
    type_in(desk, str(HOME / "in.flac"))
    time.sleep(0.4)
    desk.picture("2-path")
    desk.click(1100, 146)
    window.ok("a pasted path adds the song", until(lambda: (RECORDS / f"{SONG}.flac").exists(), 5))
    window.ok("and its Backing is made", until(lambda: len(list((RECORDS / "backing").glob("*.flac"))) == 2, 25))
    time.sleep(2.5)
    desk.picture("3-song")
    desk.click(531, 393)
    window.ok("Play plays, without a sound device", until(lambda: any("mpv" in k and "--ao=null" in k for k in kids(m.p.pid)), 3), kids(m.p.pid))
    time.sleep(2)
    desk.picture("4-playing")
    desk.click(531, 393)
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
    desk.click(141, 321)
    time.sleep(0.3)
    desk.key("5")
    window.ok("a note is corrected", until(lambda: fixes.exists() and '"fret": 5' in fixes.read_text().replace('":5', '": 5'), 3))
    time.sleep(1)
    desk.picture("6b-corrected")
    desk.key("ctrl", "z")
    window.ok("and Ctrl+Z takes it back", until(lambda: not fixes.exists(), 3))
    desk.key("Escape")
    time.sleep(0.5)
    desk.click(110, 632)
    time.sleep(0.4)
    desk.click(400, 146)
    type_in(desk, str(HOME / "tab.gp5"))
    time.sleep(0.4)
    desk.picture("7-tab-path")
    desk.click(1100, 146)
    time.sleep(2.5)
    desk.picture("8-track")
    desk.click(600, 312)
    window.ok("a picked track is kept", until(lambda: (stems / "tab.json").exists(), 8))
    time.sleep(1.5)
    desk.picture("9-tab")


def jobs(desk, m):
    """A Backing cancelled, failed and made; Ask Claude; Save and practice; a bar looped and checked."""
    # a page tall enough to have all of Studio on it. The pointer's own space stays 700 high, so its y is scaled
    desk.tell("output", "HEADLESS-1", "resolution", "1200x1700")
    time.sleep(0.6)
    click = lambda x, y: desk.click(x, round(y * 700 / 1700))
    queue = SHORTS / f"backing-queue/{SONG}.json"
    state = lambda: json.loads(queue.read_text())["state"] if queue.exists() else "gone"
    (HOME / "live").touch()
    click(103, 1369)
    time.sleep(0.4)
    click(400, 146)
    type_in(desk, str(HOME / "in.flac"))
    time.sleep(0.4)
    click(1100, 146)
    window.ok("a pasted path adds the song", until(lambda: (RECORDS / f"{SONG}.flac").exists(), 5))
    window.ok("its Backing waits while the rig is live", until(lambda: queue.exists() and "waits" in queue.read_text(), 8))
    time.sleep(2.5)
    desk.picture("a1-waiting")
    click(*CANCEL)
    window.ok("Cancel takes it off the queue", until(lambda: state() == "gone", 3), state())
    (HOME / "live").unlink()
    (HOME / "break").touch()
    time.sleep(6)  # the worker looks again every five seconds, and ends
    desk.picture("a2-cancelled")
    click(*MAKE)
    window.ok("a model run that fails is said", until(lambda: state() == "failed", 12), state())
    time.sleep(2.5)
    desk.picture("a3-failed")
    (HOME / "break").unlink()
    click(*AGAIN)
    window.ok("and can be tried again", until(lambda: len(list((RECORDS / "backing").glob("*.flac"))) == 2, 25))
    time.sleep(2.5)
    desk.picture("a4-song")
    click(800, 972)
    type_in(desk, "the solo")
    time.sleep(0.4)
    click(551, 1008)
    window.ok("Ask Claude starts its command", until(lambda: list((HOME / ".cache/guitarmood/suggest").glob("*/job.json")), 5))
    time.sleep(0.4)
    desk.picture("b1-asking")
    time.sleep(5)
    desk.picture("b2-answer")
    click(*SAVE)
    window.ok("Save and practice makes it Practice's Section", until(lambda: (SHORTS / "section.json").exists(), 5))
    window.ok("and opens the practice stage", m.until("at learn stage |", 3), m.at())
    time.sleep(0.5)
    desk.picture("b3-practice")
    if not (SHORTS / "section.json").exists():  # with the rig closed the window only says "start it first" (app/learn.blood): the rest needs the Section
        ask("practice", section=next((SHORTS / "sections").glob("*.json")).stem)
    # its beats and the song's notes, as the analysis would have found them
    sec = json.loads((SHORTS / "section.json").read_text())
    beats = [round(12.5 + 0.5 * i, 3) for i in range(16)]
    f = made.grid_file(sec, SHORTS / "grids")
    f.parent.mkdir(exist_ok=True)
    f.write_text(json.dumps({"beats": beats, "downbeats": beats[::4], "first_note": 12.5, "steady": True}))
    stems = RECORDS / "stems" / SONG
    (stems / "notes.json").write_text(json.dumps({"version": 1, "song": SONG, "notes": [[round(0.5 + 0.25 * i, 4), 0.2, 40 + i * 7 % 24, 0.6] for i in range(100)]}))
    desk.key("Escape")
    click(82, 18)
    m.until("at learn |")
    desk.key("n")
    window.ok("N opens Notes", m.until("at learn/notes |"))
    time.sleep(1.5)
    desk.picture("c1-notes")
    click(*BAR)
    state_file = SHORTS / "practice-state.json"
    window.ok("a bar's number loops it", until(lambda: state_file.exists() and "[0, 0]" in " ".join(state_file.read_text().split()).replace("[ ", "[").replace(" ]", "]"), 3), state_file.exists() and state_file.read_text())
    time.sleep(0.8)
    click(*CHECK)
    fixes = stems / "notes.corrections.json"
    window.ok("Check keeps the bar as checked", until(lambda: fixes.exists() and json.loads(fixes.read_text())["verified"] == [12.5], 3), fixes.exists() and fixes.read_text())
    time.sleep(0.8)
    desk.picture("c2-checked")


CANCEL = MAKE = AGAIN = (575, 229)
SAVE, BAR, CHECK = (300, 1369), (105, 204), (210, 163)


if __name__ == "__main__":
    sys.exit(main())
