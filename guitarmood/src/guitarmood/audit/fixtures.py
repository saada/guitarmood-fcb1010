"""The layout audit's data: a realistic, self-contained GuitarMood world under one folder, and the
environment that opens each panel on it (experiments D93). Everything here is SIMULATED.

  build(root)  -> the BASE env (call it before each render: it is quick once built, and it restores the
                  drop log a render appends to): every path GuitarMood reads or writes redirected under root, filled
                  the way the owner's folders look after months of use: many rows, so lists scroll,
                  and long names (a ~64-character song title, Section, guitar, drop, history and vibe
                  lines), because the audit hunts for text and buttons escaping their boxes.
  panels(root) -> {name: the EXTRA env that opens that panel on top of build()'s}.

  uv run --project guitarmood python -m guitarmood.audit.fixtures ROOT OUTDIR [WxH]
                  builds ROOT and renders every panel once (default 1280x800) into OUTDIR/<name>.png.

The renders are display only (GUITARMOOD_NO_RIG=1): no rig is started or stopped, no MIDI is sent,
nothing reaches the audio graph (GUITARMOOD_CAPTURE_SOURCE replaces pw-record; GUITARMOOD_SILENCE=0).
The owner's folders (~/.config/guitarmood, ~/Music/fcb-rig, ~/Projects/shorts, ~/.config/TONE3000,
~/.cache/guitarmood) are never read or written; the repo's rigs/*.json are read as they are.

What each panel shows:
  board           bank 6 "Guitar Heroes" (the replayed FCB log's first 150 lines: Eruption, Delay on),
                  album covers (generated art) on the hero card and the setlist, the health strip
                  (the machine's own pw-top and USB state: live, not simulated), GET STARTED chip
  shorts          the Section library: 13 d75 songs at every stage + "The Dance of Eternity (Live at
                  Budokan 2004, Remastered Edition)", its long-named current Section, 40 passes over
                  five weeks, click/trainer/guide on, weak spots from 8 passes' notes files
  plan            TODAY'S PLAN built from that library and log
  phone           SHORTS -> PHONE with the remote on (127.0.0.1, a random port)
  notes           the current Section's real tab (D107: the bench riff, C standard, laid on SIMULATED notes)
  notes-auto      the same Section's AUTO guess (a cached notes.json: 16ths over 20 bars), bars, marks
  takes           four Takes of the current Section (a keeper, a rendered Short with a failed QC, a
                  dropped Angle) plus the d75 songs' Takes
  short           the keeper's SHORT preview: 9 QC checks (fails, warns, long details), 6 shot frames
  short-confirm   the same, with its "upload anyway?" asked
  film            FILM IT's pre-flight on the current Section: three Angles (one camera not plugged
                  in), the frames from GUITARMOOD_FILM_SHOTS (no camera is opened)
  cameras         the CAMERAS panel: two phones (SRT, unused ports 9871/9872) and a USB camera with a
                  long name that isn't plugged in (a made-up device path)
  studio          STUDIO on the 4-minute song: its waveform (computed from a generated mp3) and a
                  cached beat grid (no beat tracking runs)
  pipeline        every song from imported to public (d75's thirteen stages + the long one)
  progress        PROGRESS: trends and bests from the pass log
  getstarted      SETUP: the checklist ticked from these files (pedal set up, guitars, songs, Takes); real-time
                  and the USB sound cards are this machine's own (D103)
  history         42 undoable changes: Sections, guitars, tab fixes and VIBE installs (some undone)
  drops           30 drops, cuts, USB trouble, graph changes and silences over three days
  fcb             the FCB setup guide's first step (the setup is done; `rig.py ports` lists MIDI ports)
  guitars         the JP70 (reference), the shipped Boden with a calibrated saved override, and two
                  saved guitars, one with a very long name
  tuner           SW10's tuner on a steady 109.4 Hz tone (A2, ~10 cents flat) from a tiny generator
  vibe            five vibe jobs (done, installed, failed, cancelled), the newest's long log, with
                  TONE3000 connected (a SIMULATED token that never expires: no network call)
  search          search with an empty query (every preset)
  search-query    search for "satan" (four presets)
  setlist         the SETLIST sheet (L): every bank, the current one lit (Main.qml, D93)
  highway         LEARN's note highway over the bank-9 stage (D106): a SIMULATED judged pass of the dense
                  Section (tests/fixtures/fake_live.py), held mid-pass, stand-in levels at level 2 of 3
  highway-results the same pass over: the results card
  doctor          the DOCTOR sheet on SIMULATED live facts (doctor-crackles.json): 51 drops with Firefox at
                  188 % CPU, a low disk, the chain and every check (D103)
  doctor-stop     the board under the doctor's stage banner: the guitar not patched into the rig (D103)
  learn-home      LEARN's home (D105): today's plan, next up, the current Section, Sections, songs, progress
  tone            the TONE mode's page: ToneView (D102) with its words on Eruption (display only: the words
                  resolved for it, four words in its HISTORY, one undone) (D105)
  setup           SETUP, the page the mode bar's ⚙ opens: the checklist (SetupView, D103) (D105)
  board-chips     the board with every health part warning at once (long words, 35 ms, a hot CPU) (D105)
  games           MINI-GAMES (D111): the three games' cards, with the pedal in bank 9 (their jobs on the foot strip)
  games-card-*    a game's start card (hunt, pocket, shapes); games-hunt / -pocket / -shapes a round mid-way and
                  games-end-* its end card: pinned by the real rules on SIMULATED notes (minigames_bridge.demo)

Not covered by env (read only, harmless): the Omarchy theme (~/.local/state/omarchy), the tuner's A4
setting (~/.config/guitarmood/tuner.json), MIDI port names (`rig.py ports`) and /dev/v4l (the CAMERAS
panel's device list). The machine's journals, USB sysfs, pw-top, /proc and the doctor's slow reads are
off since D105: GUITARMOOD_HEALTH_STATE gives health (and so the doctor) a fixed state, so a rig running
on the machine can't change a render.
"""

import contextlib
import importlib.util
import io
import json
import math
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

VERSION = "9"  # bump when what build() makes changes: an older root is rebuilt
REPO = Path(__file__).resolve().parents[4]
FCB_LOG = REPO / "guitarmood/tests/fixtures/fcb-live.log"
FILM_LOG = REPO / "guitarmood/tests/fixtures/fcb-film.log"  # bank 8 FILM: SW1 (D100)
LEARN_LOG = REPO / "guitarmood/tests/fixtures/fcb-learn.log"  # then UP to bank 9: SW1, SW3 (the screen follows, D99)
MIDI_LINES = 150  # the log's first 150 lines: bank 6, Eruption, Delay on, the tuner off (its end is SW10 on)

SONG_ID = "the-dance-of-eternity-live-at-budokan-2004-remastered-edition"
SONG_TITLE = "The Dance of Eternity (Live at Budokan 2004, Remastered Edition)"
SONG_SECONDS = 240.0
BPM = 120.0
SECTIONS = [  # id, name, cue, first_note, end, order
    ("dance-of-eternity-unison-run", "Dance of Eternity: the odd-time unison run into the ragtime bit", 61.0, 63.0, 103.0, 1),
    ("dance-of-eternity-intro-riff", "Dance of Eternity intro riff", 3.0, 5.0, 29.0, 2),
    ("dance-of-eternity-solo", "Dance of Eternity solo", 150.0, 152.0, 196.0, 3),
]
CURRENT = SECTIONS[0][0]
TONE = """import array, math, sys, time
sr, n, f = 48000, 1024, float(sys.argv[2]) if len(sys.argv) > 2 else 109.4
end = time.monotonic() + float(sys.argv[1] if len(sys.argv) > 1 else 60)
step, ph, sent, t0, out = 2 * math.pi * f / sr, 0.0, 0, time.monotonic(), sys.stdout.buffer
while time.monotonic() < end:
    block = array.array("f", (0.3 * math.sin(ph + step * i) for i in range(n)))
    ph = (ph + step * n) % (2 * math.pi)
    try:
        out.write(block.tobytes())
        out.flush()
    except (BrokenPipeError, OSError):
        break
    sent += n
    ahead = sent / sr - (time.monotonic() - t0)
    if ahead > 0:
        time.sleep(ahead)
"""


# ---------------------------------------------------------------- paths
def _paths(root):
    r = Path(root).resolve()
    return {"root": r, "config": r / "config", "state": r / "state", "cache": r / "cache", "data": r / "data",
            "records": r / "data/records", "shorts": r / "data/shorts", "shots": r / "shots", "fcb-rig": r / "fcb-rig"}


def _uv_cache():
    """uv's own cache: XDG_CACHE_HOME moves under root, uv must not (it would install everything again)."""
    if d := os.environ.get("UV_CACHE_DIR"):
        return d
    try:
        out = subprocess.run(["uv", "cache", "dir"], capture_output=True, text=True, timeout=20, check=False).stdout.strip()
        if out:
            return out
    except (OSError, subprocess.SubprocessError):
        pass
    return str(Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "uv")


def env_for(root):
    """The BASE env for root (build() makes the data it points at)."""
    p = _paths(root)
    c, s, k = p["config"], p["state"], p["cache"]
    return {
        "GUITARMOOD_NO_RIG": "1",
        "GUITARMOOD_MIDI_SOURCE": f"head -{MIDI_LINES} {shlex.quote(str(FCB_LOG))}",
        "RIG_HOST": "rigd",
        "GUITARMOOD_GUITARS": str(c / "guitars"),
        "GUITARMOOD_GIG": str(c / "gig"),  # GIG's records (D110): put back before each render (_restore)
        "GUITARMOOD_COVERS": str(c / "covers"),
        "GUITARMOOD_NO_COVERS": "1",
        "TONE3000_AUTH": str(c / "tone3000.json"),
        "TONE3000_LOG": str(p["root"] / "TONE3000.log"),
        "GUITARMOOD_YOUTUBE": str(c / "youtube"),
        "GUITARMOOD_YOUTUBE_STATUS": "Signed in: Seven-String Playthroughs (SIMULATED)",
        "GUITARMOOD_FCB_SETUP": str(c / "fcb-setup.json"),
        "GUITARMOOD_ONBOARDING": str(c / "onboarding.json"),
        "GUITARMOOD_DROPS": str(s / "drops.jsonl"),
        "GUITARMOOD_HISTORY": str(s / "history"),
        "GUITARMOOD_SILENCE": "0",
        "GUITARMOOD_HEALTH_STATE": str(p["root"] / "health-quiet.json"),  # no live pw-top, USB, journal or /proc
        "GUITARMOOD_MINIGAMES": str(p["root"] / "minigames.json"),  # the mini-games' bests (D111, SIMULATED)
        "GUITARMOOD_CAPTURE_SOURCE": "true",  # nothing ever opens pw-record on the rig's input
        "GUITARMOOD_STUDIO_AO": "null",
        "GUITARMOOD_REMOTE_HOST": "127.0.0.1",
        "GUITARMOOD_REMOTE_PORT": "0",
        "GUITARMOOD_REMOTE_CACHE": str(k / "remote"),
        "GUITARMOOD_RESCORE": "0",
        "SHORTS_NO_WORKER": "1",
        "GUITARMOOD_FILM_THUMBS": str(k / "film-thumbs"),
        "GUITARMOOD_VIBE_DIR": str(k / "vibe"),
        "GUITARMOOD_SUGGEST_DIR": str(k / "suggest"),
        "GUITARMOOD_RECORDINGS": str(p["fcb-rig"]),
        "SHORTS_SECTION": str(p["shorts"] / "section.json"),
        "SHORTS_RECORDS": str(p["records"]),
        "XDG_CACHE_HOME": str(k),  # studio's peaks and grids, the cameras' thumbs
        "UV_CACHE_DIR": _uv_cache(),
    }


def panels(root):
    """name -> the env that opens it, on top of build(root)'s."""
    p = _paths(root)
    keeper = _take_dir(p["shorts"], 2)
    tone = f"python3 -I {shlex.quote(str(p['root'] / 'tone.py'))} 60 109.4"
    out = {"board": {}}
    for name in ("shorts", "plan", "notes", "takes", "cameras", "pipeline", "progress", "getstarted", "history",
                 "drops", "fcb", "guitars", "vibe"):
        out[name] = {"GUITARMOOD_PANEL": name}
    out["notes-auto"] = {"GUITARMOOD_PANEL": "notes", "GUITARMOOD_NO_TAB": "1"}  # the AUTO guess (D107)
    out["phone"] = {"GUITARMOOD_PANEL": "phone", "GUITARMOOD_REMOTE": "1"}
    out["short"] = {"GUITARMOOD_SHORT": str(keeper)}
    out["short-confirm"] = {"GUITARMOOD_SHORT": str(keeper), "GUITARMOOD_SHORT_CONFIRM": "1"}
    out["film"] = {"GUITARMOOD_PANEL": "film", "GUITARMOOD_FILM_SHOTS": str(p["shots"])}
    out["studio"] = {"GUITARMOOD_PANEL": "studio", "GUITARMOOD_STUDIO_SONG": SONG_ID}
    out["studio-section"] = {**out["studio"], "GUITARMOOD_STUDIO_SECTION": CURRENT}  # editing one: its SOUND (D100)
    out["tuner"] = {"GUITARMOOD_TUNER": "1", "GUITARMOOD_CAPTURE_SOURCE": tone}
    out["search"] = {"GUITARMOOD_SEARCH": ""}
    out["search-query"] = {"GUITARMOOD_SEARCH": "satan"}
    out["search-song"] = {"GUITARMOOD_SEARCH": "trooper"}  # a song from rigs/songs.csv, with its tip (D100)
    out["setlist"] = {"GUITARMOOD_PANEL": "setlist"}  # the setlist sheet (L, D93): a board without room for it beside
    # the pedal in bank 9: the board becomes LEARN's practice stage by itself (no panel opened)
    out["learn"] = {"GUITARMOOD_MIDI_SOURCE": f"sh -c {shlex.quote(f'head -{MIDI_LINES} {shlex.quote(str(FCB_LOG))}; cat {shlex.quote(str(LEARN_LOG))}')}"}
    # (FILM opens FILM IT's pre-flight by itself, D105: its frames come from the fixture, no camera is opened)
    out["film-bank"] = {"GUITARMOOD_MIDI_SOURCE": f"sh -c {shlex.quote(f'head -{MIDI_LINES} {shlex.quote(str(FCB_LOG))}; cat {shlex.quote(str(FILM_LOG))}')}",
                        "GUITARMOOD_FILM_SHOTS": str(p["shots"])}
    out["pitch"] = {"GUITARMOOD_PANEL": "pitch"}  # the PITCH SHIFT sheet (D99)
    # LEARN's note highway (D106) over the bank-9 stage: a SIMULATED judged pass (tests/fixtures/fake_live.py,
    # made for the current Section's dense tab), held 9.3 s past the first note, with stand-in levels (level 2 of 3)
    out["highway"] = {**out["learn"], "GUITARMOOD_PANEL": "learn-stage", "GUITARMOOD_HIGHWAY": "1", "GUITARMOOD_FAKE_LIVE": "auto",
                      "GUITARMOOD_FAKE_LIVE_AT": "9.3", "GUITARMOOD_FAKE_LEVELS": "1"}
    out["highway-results"] = {**out["highway"], "GUITARMOOD_FAKE_LIVE_AT": "finish"}  # the pass over: its card
    # DOCTOR (audit #11): SIMULATED facts laid over the live ones (doctor_bridge: GUITARMOOD_DOCTOR_FACTS)
    out["doctor"] = {"GUITARMOOD_PANEL": "doctor", "GUITARMOOD_DOCTOR_FACTS": _doctor_facts(p, "crackles")}
    out["doctor-stop"] = {"GUITARMOOD_DOCTOR_FACTS": _doctor_facts(p, "unlinked")}  # the board under a stage banner
    out["tone"] = {"GUITARMOOD_PANEL": "tone"}  # the TONE mode's page: ToneView (D102, D105)
    out["tone-page"] = {"GUITARMOOD_PANEL": "tone", "GUITARMOOD_TONE_PAGE": "1"}  # the same since D105 (kept for D102's tests)
    # D104: DONE FOR TODAY pressed at start: the queue finishing (SIMULATED jobs, no worker) and the recap
    out["done-finishing"] = {"GUITARMOOD_PANEL": "done", "GUITARMOOD_SESSION_JOBS": str(p["root"] / "session-jobs.json")}
    out["done-recap"] = {"GUITARMOOD_PANEL": "recap", "GUITARMOOD_SESSION_JOBS": str(p["root"] / "session-jobs-none.json")}
    # D105: the modes and the pages over them. LEARN's home (the pedal elsewhere, clicked), SETUP, every health chip
    out["learn-home"] = {"GUITARMOOD_PANEL": "learn-home"}
    out["setup"] = {"GUITARMOOD_PANEL": "setup"}
    out["board-chips"] = {"GUITARMOOD_HEALTH_STATE": str(p["root"] / "health-all.json")}  # every health part warns
    # D111: the mini-games' page (LEARN's), with the pedal in bank 9 (the foot strip shows the games' jobs). Each state is
    # pinned by the real rules on scripted notes (minigames_bridge.demo): no ear, no click, nothing runs
    for name, demo in (("games", "pick"), ("games-card-hunt", "card:hunt"), ("games-card-pocket", "card:pocket"),
                       ("games-card-shapes", "card:shapes"), ("games-hunt", "round:hunt-string"), ("games-pocket", "round:pocket"),
                       ("games-shapes", "round:shapes"), ("games-end-hunt", "end:hunt"), ("games-end-pocket", "end:pocket"),
                       ("games-end-shapes", "end:shapes")):
        out[name] = {"GUITARMOOD_MIDI_SOURCE": out["learn"]["GUITARMOOD_MIDI_SOURCE"], "GUITARMOOD_PANEL": "games",
                     "GUITARMOOD_GAMES_DEMO": demo}
    # D110: GIG, the fifth mode, with the pedal in bank 9 (LEARN's, GIG's while it's on screen). Its songs; a run held 70 s in on a SIMULATED judge (fake_live.gig_log, level 3);
    # the whole song judged at once: the end screen (NEW RECORD over the fixture's 4,800)
    out["gig"] = {**out["learn"], "GUITARMOOD_GIG": str(p["config"] / "gig-gig"), "GUITARMOOD_PANEL": "gig", "GUITARMOOD_GIG_DEMO": "list", "GUITARMOOD_GIG_SONG": SONG_ID}
    out["gig-run"] = {**out["learn"], "GUITARMOOD_GIG": str(p["config"] / "gig-gig-run"), "GUITARMOOD_PANEL": "gig", "GUITARMOOD_GIG_DEMO": "run:70", "GUITARMOOD_GIG_SONG": SONG_ID}
    out["gig-end"] = {**out["learn"], "GUITARMOOD_GIG": str(p["config"] / "gig-gig-end"), "GUITARMOOD_PANEL": "gig", "GUITARMOOD_GIG_DEMO": "end", "GUITARMOOD_GIG_SONG": SONG_ID}
    order = ["board", "shorts", "plan", "phone", "notes", "notes-auto", "takes", "short", "short-confirm", "film", "cameras", "studio", "studio-section",
             "pipeline", "progress", "getstarted", "history", "drops", "fcb", "guitars", "tuner", "vibe", "search",
             "search-query", "search-song", "setlist", "learn", "film-bank", "pitch", "highway", "highway-results", "doctor", "doctor-stop", "tone", "tone-page",
             "done-finishing", "done-recap", "learn-home", "setup", "board-chips",
             "games", "games-card-hunt", "games-card-pocket", "games-card-shapes", "games-hunt", "games-pocket", "games-shapes",
             "games-end-hunt", "games-end-pocket", "games-end-shapes",
             "gig", "gig-run", "gig-end"]
    return {k: out[k] for k in order if k in out}


# The mini-games' scores (D111, SIMULATED): a best for each, NOTE HUNT ON A STRING's own, POCKET's sync
MINIGAMES = {"best": {"hunt": {"score": 4180, "at": 1765900000}, "hunt:string": {"score": 1960, "at": 1765900000},
                      "pocket": {"score": 23650, "at": 1765900000}, "shapes": {"score": 2870, "at": 1765900000}},
             "rounds": [], "sync": [0.012], "options": {"game": "hunt"}}


# The health strip's state (health.Health via GUITARMOOD_HEALTH_STATE, D105): fixed, so a rig running on the
# machine (its dropouts, USB, CPU) never changes a render. "quiet": all fine; "all": every part warns at once,
# with the longest words each can have (board-chips guards that the bar and the banner still fit).
HEALTH = {
    "quiet": {"audio": {"level": "ok"}, "usb": {"level": "ok"}, "preset": {"level": "ok"}, "disk": {"level": "ok"},
              "rig": {"level": "off", "detail": "the rig isn't running"}, "warning": "", "level": "ok", "logged": 0,
              "latency_ms": None},
    "all": {"audio": {"level": "warn", "detail": "62 dropouts in the last minute, rigd at 95 % of each 512-frame cycle", "xruns": 62},
            "usb": {"level": "warn", "detail": "The Focusrite Scarlett 2i2 4th Gen USB reconnected 3 times in the last 10 minutes"},
            "preset": {"level": "warn", "detail": "The Dance of Eternity (Live at Budokan 2004, Remastered Edition) didn't load: TONE3000 logged nothing in 2.5 s"},
            "disk": {"level": "warn", "detail": "4.1 GB free where Takes and recordings go: about 20 minutes of filming"},
            "rig": {"level": "ok", "detail": ""}, "level": "warn", "logged": 128, "latency_ms": 35.2,
            "warning": "62 dropouts in the last minute, rigd at 95 % of each 512-frame cycle",
            "vitals": {"temp": 91.0, "quantum": 512, "top": [["firefox", 88.0], ["Web Content", 41.0], ["rigd", 23.0]]}},
}

DOCTOR_FACTS = {  # SIMULATED: what the doctor would read on a live rig (doctor.py's facts)
    "crackles": {"engine": "live", "rig_running": True, "interface": {"present": True, "name": "Scarlett 2i2 USB", "known": True},
                 "links": {"guitar_in": True, "out": True}, "capture": {"found": True, "muted": False, "volume": 1.0},
                 "tuner": False, "volume_db": 0.0, "in_peak": -17.8, "in_db": -24.1, "out_db": -19.5, "xruns": 51, "load": 62,
                 "quantum": 512, "rig_quantum": 512, "temp": 95.2, "throttled": False,
                 "top": [["firefox", 188], ["Web Content", 96], ["rigd", 23]], "preset": {"level": "ok", "detail": "Loaded: Eruption"},
                 "disk": {"level": "warn", "free_gb": 3.2}, "fcb": True, "router": True, "journal": ""},
    "unlinked": {"engine": "live", "rig_running": True, "interface": {"present": True, "name": "Scarlett 2i2 USB", "known": True},
                 "links": {"guitar_in": False, "out": True}, "capture": {"found": True, "muted": False, "volume": 1.0},
                 "tuner": False, "volume_db": 0.0, "in_peak": -18.0, "out_db": -96.0, "xruns": 0, "load": 41,
                 "quantum": 512, "rig_quantum": 512, "temp": 64.0, "fcb": True, "router": True,
                 "journal": "rigd found no guitar port to link"},
}


def _doctor_facts(p, name):
    path = p["root"] / f"doctor-{name}.json"
    _json(path, DOCTOR_FACTS[name])
    return str(path)


# ---------------------------------------------------------------- helpers
def _run(cmd):
    subprocess.run(["nice", "-n", "19", *cmd], check=True, stdin=subprocess.DEVNULL,
                   env={**os.environ, "OMP_NUM_THREADS": "1"})


def _jpg(path, src="testsrc2=s=1080x1920:d=1", vf="null", size="270:480"):
    path.parent.mkdir(parents=True, exist_ok=True)
    _run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i", src, "-frames:v", "1",
          "-vf", f"{vf},scale={size}", "-q:v", "5", str(path)])


def _json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")


def _stamp(t, fmt="%Y-%m-%d %H:%M:%S"):
    return time.strftime(fmt, time.localtime(t))


def _take_dir(shorts, n):
    return shorts / "takes" / CURRENT / f"20261215-21{n:02d}00"


def _repo_modules():
    if str(REPO) not in sys.path:
        sys.path.insert(0, str(REPO))
    import practice
    import practice_coach
    import qc
    import studio_analysis
    import weak_spots
    return practice, practice_coach, qc, studio_analysis, weak_spots


# ---------------------------------------------------------------- the build
def build(root):
    """Make root's data (once per VERSION) and return the BASE env."""
    p = _paths(root)
    p["root"].mkdir(parents=True, exist_ok=True)
    marker = p["root"] / ".fixtures-version"
    env = env_for(root)
    for name, state in HEALTH.items():  # cheap: every build, whatever the version
        _json(p["root"] / f"health-{name}.json", state)
    _json(p["root"] / "minigames.json", MINIGAMES)  # every build too: a render never changes the next one's bests
    if marker.is_file() and marker.read_text().strip() == VERSION:
        _restore(p)
        return env
    for k in ("config", "state", "cache", "data", "shots", "fcb-rig"):
        shutil.rmtree(p[k], ignore_errors=True)
        p[k].mkdir(parents=True)
    now = time.time()
    (p["root"] / "tone.py").write_text(TONE)
    _shorts_tree(p, now)
    _covers(p)
    _config(p, now)
    _drops(p, now)
    _history(p, now)
    _vibe(p, now)
    (p["root"] / "TONE3000.log").write_text("".join(f"[{_stamp(now - 600 + 30 * i)}] Loaded preset: {n}\n" for i, n in
                                                    enumerate(["Van Halen I Brown", "Eruption", "Eruption"])))
    _json(p["root"] / "session-jobs.json", [  # D104: the queue while DONE FOR TODAY finishes it (SIMULATED)
        {"id": f"render--{CURRENT}--20261215-210400", "kind": "render", "name": "The Dance of Eternity · odd-time unison run · 20261215-210400",
         "state": "running", "progress": 0.42, "note": "encoding on the GPU", "queued": now - 600},
        {"id": SONG_ID, "kind": "backing", "state": "waiting", "progress": 0.0, "note": "", "queued": now - 300},
        {"id": "render--other--1", "kind": "render", "name": "Back in Black solo · 1", "state": "done", "progress": 1.0,
         "finished": now + 3600 * 24 * 365, "queued": now - 900}])
    _json(p["root"] / "session-jobs-none.json", [])  # the queue finished: the recap itself
    _gig(p, now)
    _restore(p)
    marker.write_text(VERSION + "\n")
    return env


def _gig(p, now):
    """GIG (D110): three of d75's songs get stems (two AUTO guesses, one with no tab yet) so the song list has
    every kind of card, and SIMULATED records: the long song's real tab at levels 1-3, an AUTO one apart."""
    rec = p["records"]
    for sid, kind in (("pull-me-under", "auto"), ("eruption", "auto"), ("hysteria", "none")):
        d = rec / "stems" / sid
        d.mkdir(parents=True, exist_ok=True)
        (d / "guitar.flac").write_bytes(b"fLaC SIMULATED")
        if kind == "auto":
            _json(d / "notes.json", {"version": 1, "song": sid, "settings": {"SIMULATED": True}, "stem_lag": 0.0, "made": now,
                                     "seconds": 0.0, "notes": [[0.1 + 0.2 * k, 0.15, 40 + k, 0.7] for k in range(4)]})
    stamp = _stamp(now - 86400, "%Y-%m-%dT%H:%M:%S")
    recs = {f"{SONG_ID}|L1|100|file": {"score": 48210, "stars": 5, "accuracy": 97, "best_streak": 212, "t": stamp},
            f"{SONG_ID}|L2|100|file": {"score": 39870, "stars": 4, "accuracy": 89, "best_streak": 141, "t": stamp},
            # level 3 (GIG's first level): under the SIMULATED end screen's run, so it shows NEW RECORD
            f"{SONG_ID}|L3|100|file": {"score": 4800, "stars": 3, "accuracy": 74, "best_streak": 11, "t": stamp},
            "pull-me-under|L3|100|auto": {"score": 2300, "stars": 3, "accuracy": 75, "best_streak": 3, "t": stamp}}
    _json(p["config"] / "gig" / "records.fixture.json", {"version": 1, "records": recs, "runs": [], "SIMULATED": True})


def _restore(p):
    """Put back what a render changes: Health appends the drops it sees live on this machine (pw-top's
    dropout counts on the real audio graph) to GUITARMOOD_DROPS. Call build() before each render."""
    shutil.copyfile(p["state"] / "drops.fixture.jsonl", p["state"] / "drops.jsonl")
    src = p["config"] / "gig" / "records.fixture.json"  # GIG's end screen writes its run (D110): each GIG panel
    if src.is_file():                                     # renders on its own copy of the records as built
        for name in ("gig", "gig-run", "gig-end"):  # atomically: parallel renders call this while others read
            d = p["config"] / f"gig-{name}"
            d.mkdir(parents=True, exist_ok=True)
            tmp = d / f".records.{os.getpid()}.{threading.get_ident()}.tmp"  # the audit builds from threads
            shutil.copyfile(src, tmp)
            os.replace(tmp, d / "records.json")


def _shorts_tree(p, now):
    practice, pc, qc, sa, ws = _repo_modules()
    # d75's thirteen songs, one per stage (SIMULATED passes, Takes, QC, uploads)
    spec = importlib.util.spec_from_file_location("d75_fixture", REPO / "experiments/d75/fixture.py")
    d75 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(d75)
    with contextlib.redirect_stdout(io.StringIO()):
        d75.main(p["data"])
    rec, shorts = p["records"], p["shorts"]

    # the long one: 4 minutes of a swelling tone (a waveform worth drawing), title and artist tags, a cover
    song = rec / f"{SONG_ID}.mp3"
    cover = p["root"] / "song-cover.png"  # a file, not a lavfi source: a generated cover cuts the mp3 to one frame
    _run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i", "color=c=0x7dcfff:s=320x320:d=1",
          "-frames:v", "1", str(cover)])
    _run(["ffmpeg", "-v", "error", "-nostdin", "-y",
          "-f", "lavfi", "-i", f"sine=f=110:r=22050:d={SONG_SECONDS}", "-i", str(cover),
          "-map", "0:a", "-map", "1:v", "-c:v", "png", "-disposition:v", "attached_pic",
          "-af", "tremolo=f=0.13:d=0.85,volume=0.6", "-c:a", "libmp3lame", "-b:a", "32k",
          "-metadata", f"title={SONG_TITLE}", "-metadata", "artist=Dream Theater - Topic", str(song)])
    backing = rec / "backing" / f"{SONG_ID}.no-guitar.flac"
    backing.write_bytes(b"fLaC SIMULATED")
    (rec / "backing" / f"{SONG_ID}.no-guitar-no-vocals.flac").write_bytes(b"fLaC SIMULATED")
    secs = {}
    for sid, name, cue, first, end, order in SECTIONS:
        s = {"name": name, "record": str(song), "cue": cue, "first_note": first, "end": end, "order": order,
             "backing_record": str(backing), "song_id": SONG_ID}
        if sid == CURRENT:  # a Section's own sound (D100), shown in STUDIO
            s.update(sound={"bank": 0, "switch": 3, "pc": 36, "name": "Train of Thought"}, pitch_st=-1)
        secs[sid] = s
        _json(shorts / "sections" / f"{sid}.json", s)
    cur = secs[CURRENT]
    _json(shorts / "section.json", {**cur, "id": CURRENT})
    key = f"{cur['record']}|{cur['cue']:.3f}|{cur['end']:.3f}"
    _json(shorts / "practice-state.json", {"hear": "backing", "click": "count-in", "trainer": True, "guide": 50,
                                           "latency_ms": 9.4, "speeds": {key: 0.85}, "loops": {},
                                           # the stem mixer (D102): drums down, vocals out, for this Section
                                           "mixes": {key: {"guitar": 50, "drums": 40, "bass": 100, "vocals": 0}}})
    for part in ("guitar", "drums", "vocals"):  # the stems studio keeps (SIMULATED bytes: nothing plays them)
        (rec / "stems" / SONG_ID).mkdir(parents=True, exist_ok=True)
        (rec / "stems" / SONG_ID / f"{part}.flac").write_bytes(b"fLaC SIMULATED")

    # the beat: 120 bpm 4/4 from 1.0 s, as Practice's grid cache and STUDIO's song grid
    beat = 60.0 / BPM
    beats = [round(1.0 + i * beat, 4) for i in range(int((SONG_SECONDS - 2) / beat))]
    downs = beats[::4]
    for sid, s in secs.items():
        sec = {**s, "cue": float(s["cue"]), "end": float(s["end"])}
        _json(pc._grid_file(sec, shorts / "grids"), {"beats": beats, "downbeats": downs, "steady": True, "bpm": BPM,
                                                     "version": pc.GRID_VERSION, "SIMULATED": True})
    xdg = os.environ.get("XDG_CACHE_HOME")
    os.environ["XDG_CACHE_HOME"] = str(p["cache"])  # studio_analysis reads it when it names the cache
    try:
        st = song.stat()
        grid_cache = p["cache"] / "guitarmood/analysis" / f"{SONG_ID}-{st.st_size}-{st.st_mtime_ns}-0-grid{sa.SONG_GRID_VERSION}.json"
    finally:
        os.environ.pop("XDG_CACHE_HOME") if xdg is None else os.environ.__setitem__("XDG_CACHE_HOME", xdg)
    _json(grid_cache, {"beats": [[b, True] for b in beats], "bars": downs, "beat": beat, "steady_share": 1.0,
                       "source": "SIMULATED", "stem_lag": 0.0, "version": sa.SONG_GRID_VERSION})

    # the tab: 16ths over the whole song, a riff that climbs and falls on the seven strings (notes.py's cache)
    riff = [35, 47, 50, 52, 54, 52, 50, 47, 40, 52, 55, 57, 59, 57, 55, 52]
    notes = []
    t = 1.0
    while t < SONG_SECONDS - 1:
        bar = int((t - 1.0) / (4 * beat))
        m = riff[round((t - 1.0) / (beat / 4)) % len(riff)] + (5 if bar % 4 == 2 else 7 if bar % 4 == 3 else 0)
        notes.append([round(t, 4), round(beat / 4 * 0.9, 4), m, 0.6 + 0.3 * ((bar + int(t * 4)) % 3) / 2])
        t += beat / 4
    _json(rec / "stems" / SONG_ID / "notes.json", {"version": 1, "song": SONG_ID, "settings": {"SIMULATED": True},
                                                   "stem_lag": 0.0, "made": now, "seconds": 0.0, "notes": notes})
    # a real tab for the song (D107): the bench riff (C standard, repeats, a tempo change), laid by tabs.align on
    # SIMULATED notes of it played from the current Section's first note. GUITARMOOD_NO_TAB=1 shows the AUTO view.
    import tabs
    tab = json.loads((Path(__file__).resolve().parents[3] / "tests/fixtures/d107-riff.tab.json").read_text())
    lead = float(secs[CURRENT]["first_note"])
    played = [[round(lead + a["ts"] * 1.01, 4), 0.2, a["midi"], 0.6] for k, a in enumerate(tabs.attacks(tab)) if k % 5]
    tab["align"] = tabs.align(tab, played, beats)
    _json(rec / "stems" / SONG_ID / "tab.json", tab)
    _json(rec / "stems" / SONG_ID / "tab.settings.json", {"mode": "recorded", "track_name": tab["track_name"]})

    # 40 passes over five weeks, slower to faster, and 8 passes' notes files (weak spots on bars 3 and 6)
    log = []
    for i in range(40):
        tt = now - (35 - i * 35 / 40) * 86400 - 3600
        sp = min(1.0, round((0.6 + 0.3 * i / 39) * 20) / 20)
        clean = i % 3 == 2 or i > 34
        line = {"t": _stamp(tt, "%Y-%m-%dT%H:%M:%S"), "section": CURRENT, "name": cur["name"], "key": key, "speed": sp,
                "loop": None, "score": round(58 + 30 * i / 39 + (6 if clean else 0), 1), "clean": clean, "expected": 312,
                "hit": 300 if clean else 270, "timing": {"within_25ms": 0.8 if clean else 0.66}, "pitch_ok": 0.71,
                "rule": 3, "seconds": round((cur["end"] - cur["first_note"]) / sp, 1)}
        if i == 37:
            line["best"] = "New best: clean at 90 %"
        log.append(line)
    # D104: takes logged as takes (MOCK TAKEs and FILM IT Takes), a few points under practice at their speed,
    # the camera gap closing over the weeks
    for i, gap, kind in ((20, 12.0, "mock"), (28, 9.0, "mock"), (34, 6.5, "film"), (38, 3.0, "mock")):
        src = log[i]
        tt = time.mktime(time.strptime(src["t"], "%Y-%m-%dT%H:%M:%S")) + 120
        log.append({**src, "t": _stamp(tt, "%Y-%m-%dT%H:%M:%S"), "score": round(src["score"] - gap, 1), "clean": False,
                    "take": kind, "best": ""})
    # D104: today's session for the DONE FOR TODAY recap: passes at 90-95 %, a first clean 95 %, a MOCK TAKE
    for j, (ago_min, sp, sc, cl, kind) in enumerate([(95, 0.9, 84.0, True, ""), (80, 0.9, 86.5, True, ""), (64, 0.95, 79.0, False, ""),
                                                     (50, 0.95, 88.0, True, ""), (35, 0.95, 89.5, True, ""), (20, 0.95, 83.0, False, "mock")]):
        line = {**{k: v for k, v in log[39].items() if k != "take"}, "t": _stamp(now - ago_min * 60, "%Y-%m-%dT%H:%M:%S"), "speed": sp, "score": sc, "clean": cl, "best": "",
                "seconds": round((cur["end"] - cur["first_note"]) / sp, 1), **({"take": kind} if kind else {})}
        log.append(line)
    log.sort(key=lambda e: e["t"])
    with (shorts / "practice-log.jsonl").open("a") as f:
        f.write("".join(json.dumps(e) + "\n" for e in log))
    start = cur["first_note"]
    bar_starts = [d for d in downs if d >= start - 0.05 and d < cur["end"]]
    sec_notes = [n for n in notes if start <= n[0] < cur["end"]]
    folder = shorts / "passes" / practice.slug(cur["name"])
    for k in range(8):
        stamp = _stamp(now - (8 - k) * 3 * 3600, "%Y%m%d-%H%M%S")
        r = {"v": ws.NOTES_VERSION, "pass": stamp, "speed": 0.8 + 0.0125 * k, "pitch_ok": 0.72, "SIMULATED": True,
             "t": [], "bar": [], "beat": [], "midi": [], "ms": [], "ok": []}
        for j, (nt, _, m, _) in enumerate(sec_notes):
            b = max(i for i, d in enumerate(bar_starts) if d <= nt + 1e-6) if nt >= bar_starts[0] else 0
            weak = b in (2, 5) and (j + k) % 3 != 0
            r["t"].append(nt)
            r["bar"].append(b)
            r["beat"].append(round((nt - bar_starts[b]) / beat, 3))
            r["midi"].append(m)
            r["ms"].append(None if weak and j % 2 else (38.0 if weak else 6.0 - (j % 5) * 3))
            r["ok"].append(None if weak and j % 2 else not weak)
        ws.save(folder / f"{stamp}.wav", r)
    _di(folder / f"{_stamp(now - 1200, '%Y%m%d-%H%M%S')}.wav")

    # the current Section's Takes: a keeper with a rendered Short whose QC failed, and three more
    sec_info = {**cur, "id": CURRENT}
    for n, ago_h, kept in ((1, 70, False), (2, 50, True), (3, 26, False), (4, 2, False)):
        d = _take_dir(shorts, n)
        d.mkdir(parents=True, exist_ok=True)
        angles = {"fretboard": "fretboard.mp4", "picking": "picking.mp4", "wide-brio-on-the-mic-stand": "wide.mkv"}
        for f in angles.values():
            (d / f).write_bytes(b"SIMULATED")
        _json(d / "take.json", {"take": n, "section": sec_info, "recorded": _stamp(now - ago_h * 3600), "audio": [],
                                "angles": angles, "dropped": ["picking"] if n == 4 else [], "keeper": kept,
                                "SIMULATED": True})
        if n in (2, 3):
            (d / "short.mp4").write_bytes(b"SIMULATED")
            _json(d / "short.json", {"rendered": _stamp(now - ago_h * 3600 + 900),
                                     "warnings": ["the wide camera's clock drifted 0.4 s: synced by sound instead"]})
            _jpg(d / "thumb.jpg", vf="hue=h=200")
    keeper = _take_dir(shorts, 2)
    # D101: the keeper's Short is the hook cut with the tab, and its three test cuts are made
    _json(keeper / "short.json", {**json.loads((keeper / "short.json").read_text()),
                                   "cut": {"kind": "hook", "hook": {"start": 18.0, "end": 19.5}, "segments": []},
                                   "tab": {"events": 212, "bars": 20, "verified": 14}, "encoder": {"kind": "vaapi", "codec": "h264"}})
    cuts = []
    for i, name in enumerate(("straight", "hook", "tab")):
        (keeper / "cuts" / f"{name}.mp4").parent.mkdir(exist_ok=True)
        (keeper / "cuts" / f"{name}.mp4").write_bytes(b"SIMULATED")
        _jpg(keeper / "cuts" / f"{name}.jpg", vf=f"hue=h={40 + i * 90}")
        cuts.append({"name": name, "file": str(keeper / "cuts" / f"{name}.mp4"), "thumb": str(keeper / "cuts" / f"{name}.jpg"),
                     "duration": 40.0 if name == "straight" else 41.5})
    _json(keeper / "cuts" / "cuts.json", {"cuts": cuts, "titles": [
        "Dream Theater – The Dance of Eternity (Live at Budokan 2004) (SIMULATED)",
        "The Dance of Eternity odd-time unison run on a seven-string",
        "Can I play Dream Theater's The Dance of Eternity odd-time unison run?"]})
    link = keeper.parent / "keeper"
    if not link.is_symlink():
        os.symlink(keeper.name, link)
    shots = []
    for i, (a, b, angle) in enumerate([(0, 6.5, "wide-brio-on-the-mic-stand"), (6.5, 12, "fretboard"), (12, 19, "picking"),
                                       (19, 27.5, "fretboard"), (27.5, 33, "wide-brio-on-the-mic-stand"), (33, 40, "fretboard")]):
        _jpg(keeper / "shots" / f"{i:03d}.jpg", vf=f"hue=h={i * 55}")
        shots.append({"start": a, "end": b, "angle": angle, "frame": f"shots/{i:03d}.jpg"})
    item = qc.item
    checks = [
        item("clipping", "The guitar clipped at the interface", "fail", 3, 0,
             "3 runs of clipped samples on the DI (the longest 4.1 ms at 0:17, in the odd-time unison run's top note)",
             "Turn the interface's input gain down a notch and film it again", "refilm", at=17.2),
        item("sync:fretboard", "The fretboard camera drifts out of sync", "fail", 140, 45,
             "the fretboard phone's picture drifts 140 ms behind the sound over the Short (40 ms at the start, "
             "180 ms by the end): Moblin dropped frames while the phone was warm", "Render again without the fretboard camera",
             "render_without", angle="fretboard"),
        item("balance", "The guitar sits under the Backing", "warn", -2.6, -1.0,
             "the guitar is 2.6 dB under the Backing, measured in the master; the render meant +1 dB over it",
             "Render it again", "render"),
        item("frozen:picking", "The picking camera froze", "warn", 0.4, 0.3, "0.4 s of identical frames at 0:31 while the "
             "picking camera is on screen", "", ""),
        item("edges", "The last note is cut off", "warn", -9, -12, "the last note still rings 9 dB under its peak "
             "when the Short ends", "Move the Section's end marker a bar later in the STUDIO", "studio"),
        item("loop_seam", "The loop bumps", "warn", 3.4, "under 3 dB, 30 ms", "the level drops 4.1 dB where it starts again "
             "(-3.4 dB against its other downbeats); the beat stays within 4 ms", fix="Render it again opening on the next best hook",
             fix_kind="render_with", set={"cut": "hook", "hook_rank": 1}, button="TRY ANOTHER HOOK"),
        item("tab", "The tab isn't all checked", "warn", "14/20", "20/20", "6 of its 20 bars aren't checked by ear in NOTES: "
             "the tab on screen may have wrong notes", fix="Check the bars in NOTES (VERIFIED), then render again; or render "
             "without the tab", fix_kind="render_with", set={"tab": "off"}, button="RENDER WITHOUT THE TAB"),
        item("format", "1080x1920 at 60 fps, H.264 + AAC", "ok", "1080x1920@60", None),
        item("duration", "Length", "ok", 40.0, 60.0, "40.0 s: the Section from its first note"),
        item("loudness", "Loudness", "ok", -14.1, -14.0, "-14.1 LUFS"),
        item("true_peak", "True peak", "ok", -1.3, -1.0, "-1.3 dBTP"),
    ]
    rendered = _stamp(now - 50 * 3600 + 900)
    qc.write(keeper, qc.verdict(checks, take=str(keeper), rendered=rendered, checked=rendered, shots=shots))
    _json(keeper / "upload.json", {"title": "Dance of Eternity (Live at Budokan 2004): the odd-time unison run, seven-string (SIMULATED)"})
    t3 = _take_dir(shorts, 3)
    qc.write(t3, qc.verdict(checks[7:], take=str(t3), rendered=_stamp(now - 26 * 3600 + 900),
                            checked=_stamp(now - 26 * 3600 + 900)))

    # the Angles (no camera is ever opened: FILM IT reads shots/, the made-up USB device isn't there)
    _json(shorts / "angles.json", [
        {"name": "fretboard", "kind": "srt", "port": 9871, "role": "fretboard"},
        {"name": "picking", "kind": "srt", "port": 9872, "role": "picking", "rotate": 90},
        {"name": "wide-brio-on-the-mic-stand", "kind": "v4l2", "role": "wide", "size": "1920x1080", "fps": 30,
         "device": "/dev/v4l/by-id/usb-SIMULATED_Logitech_BRIO_Ultra_HD_Pro_Webcam_0123456789ABCDEF-video-index0"}])
    _jpg(p["shots"] / "fretboard.jpg", vf="crop=iw/2:ih/2:iw/4:0")
    _jpg(p["shots"] / "picking.jpg", src="testsrc=s=1080x1920:d=1", vf="eq=brightness=0.02")


def _di(path, seconds=8.0):
    """A pass's DI: plucked notes at about the owner's level (FILM IT's input check)."""
    import wave
    sr = 48000
    frames = bytearray()
    for i in range(int(seconds * sr)):
        t = i / sr
        k = int(t * 4)
        tt = t - k / 4
        f = 82.4 * 2 ** ((k * 7) % 24 / 12)
        v = 0.45 * math.sin(2 * math.pi * f * tt) * math.exp(-tt / 0.15)
        frames += int(max(-1, min(1, v)) * 32767).to_bytes(2, "little", signed=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(bytes(frames))


def _covers(p):
    """Art for every record in rigs/albums/index.json, named the way covers.py looks for it."""
    data = json.loads((REPO / "rigs/albums/index.json").read_text())
    seen = []
    for k, rec in data.items():
        if k.startswith("_"):
            continue
        slug = re.sub(r"[^a-z0-9]+", "-", f"{rec['artist']} {rec['album']}".lower()).strip("-")  # covers.slug
        if slug in seen:
            continue
        seen.append(slug)
        _jpg(p["config"] / "covers" / f"{slug}.jpg", src="testsrc2=s=500x500:d=1", vf=f"hue=h={len(seen) * 37 % 360}",
             size="300:300")


def _config(p, now):
    c = p["config"]
    _json(c / "fcb-setup.json", {"done": _stamp(now - 60 * 86400), "how": "guide", "port": "USB Midi Cable"})
    _json(c / "tone3000.json", {"client_id": "SIMULATED", "access_token": "SIMULATED", "expires_at": 4102444800})
    (c / "youtube").mkdir(parents=True, exist_ok=True)
    g = c / "guitars"
    boden = json.loads((REPO / "rigs/guitars/boden-n27.json").read_text())
    for v, (gain, eq) in zip(boden["voices"], ((-3.4, [-1.2, 0.4, 1.1, -0.6, -1.8, -2.4]), (-5.1, [-2.0, 0.2, 1.4, -0.3, -2.2, -3.0]))):
        v["match"] = {"gain_db": gain, "eq_db": eq}
        v["calibration"] = {"at": _stamp(now - 20 * 86400, "%Y-%m-%dT%H:%M:%S"), "level_db": gain, "level_notes": 14,
                            "quality": "good", "seconds": 41.0, "attacks": 96, "peak_dbfs": -4.2, "warnings": [],
                            "mode": "tone"}
        v["gate"] = {"threshold_db": -61.0, "floor_db": -71.5, "at": _stamp(now - 20 * 86400, "%Y-%m-%dT%H:%M:%S")}
    _json(g / "boden-n27.json", boden)
    _json(g / "ibanez-rg7421-painkiller.json", {
        "id": "ibanez-rg7421-painkiller", "name": "Ibanez RG7421 Seven-String (Bareknuckle Painkiller swap, 2019 refret)",
        "setting": "bridge humbucker, tone on 10", "strings": 7, "tuning": "B E A D G B E", "scale": "25.5\"",
        "notes": "Made in GuitarMood. SIMULATED.", "match": {"gain_db": -2.2, "eq_db": [-0.8, 0.0, 0.9, 0.4, -1.1, -1.6]},
        "calibration": {"at": _stamp(now - 9 * 86400, "%Y-%m-%dT%H:%M:%S"), "level_db": -2.2, "level_notes": 11,
                        "quality": "fair", "seconds": 37.5, "attacks": 71, "peak_dbfs": -6.0,
                        "warnings": ["the low B was picked softer than the JP70's take: its level is matched on 6 strings"],
                        "mode": "level"},
        "look": {"shape": "superstrat", "colors": ["#1b1b1b", "#3a3a3a"], "hardware": "#111111", "finish": "Black, SIMULATED"}})
    _json(g / "fender-player-strat-hss.json", {
        "id": "fender-player-strat-hss", "name": "Fender Player Stratocaster HSS", "setting": "", "strings": 6,
        "tuning": "E A D G B E", "notes": "Made in GuitarMood, not calibrated yet. SIMULATED.",
        "match": {"gain_db": 0.0, "eq_db": [0.0] * 6}})
    (g / "active").write_text("jp70\n")


def _drops(p, now):
    kinds = [
        ("drop", "Dropout on the rig's output", ["Qtractor was near its deadline (83 % of each cycle)",
                                                "Firefox at 140 % CPU, Web Content at 96 % CPU"]),
        ("drop", "Dropout on the rig's output", ["a preset was loading (Satan 50 Modern, 0.4 s before)"]),
        ("cut", "The audio interface disconnected (Focusrite Scarlett 2i2 4th Gen USB on the desk hub)",
         ["the USB hub above it (Genesys Logic USB2.1 Hub on 3-1.1.4) reset, and took its devices with it"]),
        ("usb", "USB trouble on the audio interface's hub: device descriptor read/64, error -71",
         ["a device on the same hub failed to connect (3-1.1.4.3): a loose cable or a hub without enough power"]),
        ("graph", "The audio graph changed under the rig: quantum 1024, not the rig's 128",
         ["the audio graph runs at quantum 1024, not the rig's 128: something changed it (an OBS PulseAudio capture did that once)",
          "OBS Studio joined the audio graph 0.8 s before"]),
        ("silence", "The guitar came in, the rig's output didn't",
         ["no clear cause: the guitar came in, the rig's output didn't (a plugin, a bypass, a level?)"]),
        ("drop", "Dropout on the rig's output", ["the CPU throttled for heat (97 °C)"]),
    ]
    events = []
    for i in range(30):
        kind, title, clues = kinds[i % len(kinds)]
        t = now - 3 * 86400 + i * 8400 + 137 * (i % 5)
        ev = {"id": f"{t:.3f}-{kind}-{i}", "t": t, "last": t + 4, "count": 1 + (i * 7) % 5, "kind": kind,
              "title": title, "key": f"{kind}-{i % len(kinds)}", "clues": clues, "SIMULATED": True,
              "ctx": {"preset": {"name": "Eruption", "ago": 31.2}, "load": 41 + i % 40, "quantum": 128,
                      "temp": 71.0 + i % 25, "top": [["firefox", 88], ["Web Content", 41], ["rigd", 23]]}}
        if kind == "cut":
            ev["ports"] = ["3-1.1.4.1.2"]
            ev["parts"] = ["Genesys Logic USB2.1 Hub (3-1.1.4) reset", "FCB1010 USB MIDI cable (3-1.1.4.2) disconnected",
                           "Logitech BRIO (3-1.1.4.4) disconnected"]
            if i % 2:
                ev["back"] = t + (900 if i % 4 == 1 else 4.2)
        events.append(ev)
    # the newest event's "last" in the future: Health reads the machine's journals only after the log's
    # last event, so none of this machine's real drops join the fixture
    events[-1]["last"] = 4102444800.0
    path = p["state"] / "drops.fixture.jsonl"  # _restore() copies it to drops.jsonl
    path.write_text("".join(json.dumps(e) + "\n" for e in events))


def _history(p, now):
    titles = [
        ("section", "Saved Section “Dance of Eternity: the odd-time unison run into the ragtime bit” (new markers)"),
        ("guitar", "Calibrated “Ibanez RG7421 Seven-String (Bareknuckle Painkiller swap, 2019 refret)”: level, 11 notes"),
        ("tone", "Installed vibe: Eruption lead with less fizz on top and a tighter low B (rigs/27-eruption.json, tone.csv)"),
        ("tab", "Corrected the tab of “Dance of Eternity solo”: bar 7, the bend is on the G string at fret 14"),
        ("section", "Deleted Section “Hysteria riff (old markers, before the Backing)”"),
        ("guitar", "Measured the noise of “Strandberg Boden Original N2.7” Voice 2: gate at -61 dB"),
        ("tone", "Installed vibe: a whole bank of 80s arena rock (Def Leppard, Journey, Bon Jovi) on bank 7"),
    ]
    root = p["state"] / "history"
    for i in range(42):
        kind, title = titles[i % len(titles)]
        t = now - (42 - i) * 5 * 3600
        d = root / f"{_stamp(t, '%Y%m%d-%H%M%S')}-{i:09d}-{i:04x}"
        meta = {"id": d.name, "t": t, "kind": kind, "title": title, "files": [], "SIMULATED": True}
        if kind == "tone":
            meta.update(pr=180 + i, sha="0" * 40, job="")
        if i % 9 == 4:
            meta["undone_by"] = "later"
        if i % 11 == 10:
            meta.update(is_undo=True, title="Undo: " + title)
        _json(d / "meta.json", meta)
    # TONE words on Eruption (D102): this sitting's, newest last, one undone; the cells are SIMULATED text
    words = [("less fizz", ["High Cut 7 kHz → 6 kHz", "8 kHz shelf -1.5 dB → -3 dB", "3.5 kHz presence +0 dB → -0.5 dB"]),
             ("more gain", ["drive into the amp +0 dB → +3 dB", "level +0 dB → -1 dB"]),
             ("brighter", ["3.5 kHz presence -0.5 dB → +0.5 dB", "8 kHz shelf -3 dB → -1.5 dB"]),
             ("tighter", ["100 Hz +0 dB → -1.5 dB", "gate hold 50 ms → 30 ms", "gate release 100 ms → 60 ms"])]
    for i, (word, diff) in enumerate(words):
        t = now - (len(words) - i) * 90
        d = root / f"{_stamp(t, '%Y%m%d-%H%M%S')}-{900 + i:09d}-{900 + i:04x}"
        meta = {"id": d.name, "t": t, "kind": "tone", "title": f"Eruption: {word} (" + ", ".join(diff) + ")", "files": [],
                "cells": [{"path": "/tmp/SIMULATED/tone.csv", "row": "27-eruption", "col": "eq_8k", "text": None}],
                "stem": "27-eruption", "word": word, "pc": 27, "diff": diff, "SIMULATED": True}
        if word == "brighter":
            meta["undone_by"] = "later"
        _json(d / "meta.json", meta)


def _vibe(p, now):
    root = p["cache"] / "vibe"
    jobs = [
        ("tune", "done", 0.5, ("make the Eruption lead less fizzy on top and give it a touch more mid push, like the Van Halen I "
                               "record, but tighter on the low B when I palm mute")),
        ("song", "installed", 30, "Pull Me Under, Dream Theater, Images and Words: the main riff and the solo"),
        ("bank", "failed", 54, "a bank of 80s arena rock: Def Leppard, Journey, Bon Jovi, Europe and Whitesnake"),
        ("pedal", "cancelled", 80, "an Ibanez Tube Screamer in front of the amp on the preset I'm playing, off at load"),
        ("album", "done", 130, "Rust in Peace, Megadeth, rhythm at load and the Tornado of Souls solo as the LEAD pedal"),
    ]
    for kind, state, ago_h, prompt in jobs:
        created = now - ago_h * 3600
        jid = _stamp(created, "%Y%m%d-%H%M%S-") + "-".join(prompt.lower().split()[:4]).replace(",", "")
        d = root / jid
        job = {"id": jid, "prompt": prompt, "kind": kind, "created": created, "pid": None,
               "worktree": f"/tmp/SIMULATED/vibe-{jid}", "branch": f"vibes/{jid}", "model": "opus"}
        if kind in ("tune", "pedal"):
            job["current"] = "\"Eruption\" (rigs/27-eruption.json, its tone.csv row \"27-eruption\", PC 27, bank 6 SW2; the heavy channel)"
        if state == "installed":
            job["installed"] = True
        if state == "cancelled":
            job["cancelled"] = True
        _json(d / "job.json", job)
        events = [
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "I'll start by reading AGENTS.md, "
             "rigs/README.md and the newest notebook entries, then render the preset as it is now with the owner's DI."}]}},
            {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {
                "command": "nice -n 19 uv run rigsim.py \"27-eruption\" --exact --wav /tmp/SIMULATED/ab/before"}}]}},
            {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "WebSearch", "input": {
                "query": "Eddie Van Halen 1978 Eruption Marshall Super Lead variac MXR Phase 90 Echoplex settings"}}]}},
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "Before: -14.2 LUFS, 3.5-8 kHz share 21.4 %. "
             "The fizz is the 4-6 kHz band of the cab IR; `tune fizz` moves eq_3k5 and hicut.freq together, then I'll "
             "check the low B palm mutes on the D29 bench."}]}},
            {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {
                "command": "uv run tone3000.py tune \"27-eruption\" less-fizz x2 --no-sim && uv run knobs.py 27-eruption hicut.freq=6500"}}]}},
            {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Edit", "input": {
                "file_path": "rigs/tone.csv"}}]}},
        ] * 3
        if state in ("done", "installed"):
            events.append({"type": "result", "is_error": False, "duration_ms": 1_260_000, "total_cost_usd": 4.87,
                           "result": "done"})
            _json(d / "result.json", {"pr_url": "https://github.com/SIMULATED/pull/201", "pr_number": 201,
                                      "summary": "Less fizz on top (3.5-8 kHz share 21.4 % -> 17.9 %) and a little more "
                                                 "650 Hz push, at the same level (-14.2 -> -14.1 LUFS). SIMULATED.",
                                      "changes": ["eq_3k5 -1.5 dB", "hicut.freq 8000 -> 6500 Hz", "eq_650 +1.0 dB"],
                                      "presets": [{"name": "Eruption", "pc": 27, "bank": 6, "switch": 2, "lufs": -14.1}],
                                      "bank": 6, "switch": 2, "new_bank": False,
                                      "ab": {"before": "/tmp/SIMULATED/before.wav", "after": "/tmp/SIMULATED/after.wav",
                                             "lufs_before": -14.2, "lufs_after": -14.1}, "not_measured": "SIMULATED"})
        elif state == "failed":
            events.append({"type": "result", "is_error": True, "duration_ms": 2_400_000, "total_cost_usd": 7.02,
                           "result": "SIMULATED: the TONE3000 downloads were refused (403) and no cached capture is close "
                                     "enough to Journey's Escape-era Marshall: stopping rather than shipping something worse"})
        (d / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events))
        (d / "stderr.log").write_text("")


# ---------------------------------------------------------------- render every panel once
def render_all(root, out, size="1280x800", ms=2500):
    """Every panel once at size into out/<name>.png, serially and at idle priority."""
    env = {**os.environ, **build(root)}
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    made = []
    for name, extra in panels(root).items():
        png = out / f"{name}.png"
        run_env = {**env, **extra, "QT_QPA_PLATFORM": "offscreen", "GUITARMOOD_SNAPSHOT": f"{png},{size}",
                   "GUITARMOOD_SNAPSHOT_MS": str(ms), "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"}
        subprocess.run(["chrt", "-i", "0", "nice", "-n", "19", "uv", "run", "--quiet", "guitarmood"], env=run_env,
                       cwd=REPO / "guitarmood", stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=120, check=False)
        print(png if png.is_file() else f"{name}: no PNG", flush=True)
        made.append(png)
    return made


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    render_all(sys.argv[1], sys.argv[2], *(sys.argv[3:4]))
