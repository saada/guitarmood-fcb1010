"""The real window, driven by keys and clicks on a display of its own: sway without a screen, a scratch HOME, made-up songs, and
runner/side/stand_ins.py as rigd and TONE3000. Needs sway, wtype and grim, and installs nothing.

    python golden/app/window.py APP GUARD SCRATCH     [own]     (from blood/; under a minute; own: only the rig on a made-up laptop). It needs the packages alsa-midi and numpy.

It can't reach the desktop it's started from: sway gets a clean environment, its own config and its own XDG_RUNTIME_DIR, no input
devices and no screen, and every key and click goes to that display's socket by its whole path. What systemd's user session has in
its environment is compared before and after, by names and a hash. At the end everything it started must be gone.
Pictures and what the window said stay in SCRATCH.
"""

import csv
import hashlib
import http.client
import http.server
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "runner/side"))
import leave  # noqa: E402

leave.nothing()

HERE = Path(__file__).resolve().parent
BLOOD = HERE.parents[1]
APP, GUARD, SCRATCH = (Path(p).resolve() for p in sys.argv[1:4])
MODE = sys.argv[4:]
sys.argv = [sys.argv[0], str(APP), str(GUARD), str(APP)]  # as life.py reads them: SIDE GUARD ROUTER
sys.path[:0] = [str(BLOOD / "runner/side"), str(HERE)]
try:
    from alsa_midi import ControlChangeEvent, ProgramChangeEvent  # noqa: E402
except ImportError:
    sys.exit("this Python has no alsa_midi: uv run --with alsa-midi --with numpy python golden/app/window.py ...")
import life  # noqa: E402
import made as files  # noqa: E402

RUN = SCRATCH / "run"
DISPLAY = RUN / "wayland-1"
PHONE_ON, PHONE_OFF = (91, 196), (90, 669)
VIBE_FIELD, VIBE_INSTALL = (200, 212), (130, 632)
KEY_FIELD, CONNECT = (290, 418), (108, 456)
REPAIR = (100, 632)
SECTION_LATER, SECTION_SAVE = (883, 457), (245, 669)
checks, wrong = 0, []


def ok(what, good, more=""):
    global checks
    checks += 1
    if not good:
        wrong.append(what)
        print(f"  wrong: {what} {more}", flush=True)


def session():
    """The user session's environment: its names and a hash, never a value."""
    out = sorted(subprocess.run(["systemctl", "--user", "show-environment"], capture_output=True).stdout.splitlines())
    return [x.split(b"=")[0] for x in out], hashlib.sha256(b"\n".join(out)).hexdigest()


def clean(**more):
    env = {"PATH": life.TRAPS + "/usr/bin", "LANG": "C.UTF-8", "HOME": str(SCRATCH / "home"), "XDG_RUNTIME_DIR": str(RUN), "GUITARMOOD_REMOTE_HOST": "127.0.0.1"}
    return env | {f"XDG_{x.upper()}_HOME": str(SCRATCH / f"xdg-{x}") for x in ("config", "data", "state", "cache")} | more


class Desk:
    """The private display."""

    def __enter__(self):
        for d in ("home", "run", "xdg-config", "xdg-data", "xdg-state", "xdg-cache"):
            (SCRATCH / d).mkdir(parents=True)
        RUN.chmod(0o700)
        config = SCRATCH / "sway.config"
        config.write_text("output HEADLESS-1 resolution 1200x700 position 0 0\nxwayland disable\ndefault_border none\nfocus_follows_mouse no\n")
        env = clean(WLR_BACKENDS="headless", WLR_LIBINPUT_NO_DEVICES="1", WLR_RENDER_DRM_DEVICE="/dev/dri/renderD128")
        self.sway = subprocess.Popen(["/usr/bin/sway", "-c", str(config)], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                     stderr=open(SCRATCH / "sway.log", "w"), start_new_session=True)
        for _ in range(100):
            if DISPLAY.is_socket():
                break
            time.sleep(0.05)
        time.sleep(0.3)
        self.env = clean(WAYLAND_DISPLAY=str(DISPLAY))
        # the seat has a pointer only while somebody holds one
        self.mouse = subprocess.Popen([sys.executable, str(HERE / "hands.py"), str(DISPLAY), "1200", "700"], env=clean(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.click(600, 690)
        return self

    def tell(self, *words):
        ipc = str(next(RUN.glob("sway-ipc.*.sock")))
        return subprocess.run(["swaymsg", "-s", ipc, *words], env=clean(), capture_output=True, text=True, check=True).stdout

    def hand(self, *words):
        """A line of hands.py."""
        self.mouse.stdin.write(" ".join(map(str, words)) + "\n")
        self.mouse.stdin.flush()
        self.mouse.stdout.readline()

    def click(self, x, y):
        self.hand("click", x, y)

    def drag(self, x, y, x2, y2):
        self.hand("drag", x, y, x2, y2)

    def key(self, *keys):
        """"ctrl", "z" is Ctrl+Z. wtype makes a new keyboard each time, and a key within its first moment is lost 5 times in 30: not with 60 ms before it."""
        args = ["-s", "60"] + [x for m in keys[:-1] for x in ("-M", m)] + ["-k", keys[-1]] + [x for m in keys[:-1] for x in ("-m", m)] + ["-s", "30"]
        subprocess.run(["wtype", *args], env=self.env, check=True)

    def picture(self, name):
        subprocess.run(["grim", str(SCRATCH / f"{name}.png")], env=self.env, check=True)

    def pixels(self, where):
        return subprocess.run(["grim", "-t", "ppm", "-g", where, "-"], env=self.env, capture_output=True, check=True).stdout.split(b"\n", 3)[3]

    def __exit__(self, *_):
        self.mouse.stdin.close()
        self.mouse.wait(5)
        self.sway.terminate()
        self.sway.wait(5)


class Mood:
    """One GuitarMood on it, with the rig's programs of a life.Case."""

    def __init__(self, desk, name, *more, case=None, made_up=True, repo=BLOOD.parent):
        self.desk, self.log = desk, SCRATCH / f"{name}.log"
        g = BLOOD / "golden"
        args = [f"board={g}/applogic/view.json", f"presets={g}/applogic/presets.json", f"song={BLOOD}/screens/highway/demo.json",
                f"history={SCRATCH}/history", "log=1", *(["made-up=1"] if made_up else [])]
        env = clean(WAYLAND_DISPLAY=str(DISPLAY))
        if case:
            env |= case.env | {"XDG_RUNTIME_DIR": str(RUN), "GUITARMOOD_SYS": f"{case.dir}/sys"}
            args += ["rig=1", f"repo={repo}", f"python={sys.executable}", f"guard={GUARD}", f"stand-ins={life.HERE}/stand_ins.py",
                     f"layout={g}/router/layout.json", f"own={case.own}", f"pedal={case.pedal}", f"client={case.rig}"]
        args += more  # the last word counts
        self.began = time.monotonic()
        self.p = subprocess.Popen([str(APP), "window", *args], env=env, cwd=case.dir if case else SCRATCH, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.DEVNULL, stderr=open(self.log, "w"), start_new_session=True)

    def at(self):
        lines = [x for x in self.log.read_text().splitlines() if x.startswith("at ")]
        return lines[-1] if lines else ""

    def on_screen(self):
        """The display shows the window. Its log can be ahead of that: with the laptop busy, "rig live" came before the first picture, and a click
        then went to the empty desktop (experiments D145). Neither the log nor sway's tree says when: the picture does, once it has more than one color."""
        if not getattr(self, "seen", False):
            px = self.desk.pixels("0,0 200x40")
            self.seen = any(px[i:i + 3] != px[:3] for i in range(3, len(px), 3))
        return self.seen

    def until(self, text, limit=6.0):
        """The last thing it says of itself has `text` in it, and the display shows it. -> seconds since it was started, or None"""
        end = time.monotonic() + limit
        while time.monotonic() < end:
            if text in self.at() and self.on_screen():
                return time.monotonic() - self.began
            time.sleep(0.005)
        return None

    def ends(self, limit):
        try:
            return self.p.wait(limit)
        except subprocess.TimeoutExpired:
            self.p.kill()
            return "killed"

    def memory(self):
        m = Path(f"/proc/{self.p.pid}/smaps_rollup").read_text()
        return round(int(re.search(r"^Pss: +(\d+)", m, re.M)[1]) / 1024)

    def cpu(self):
        f = Path(f"/proc/{self.p.pid}/stat").read_text().rsplit(") ", 1)[1].split()
        return (int(f[11]) + int(f[12])) / os.sysconf("SC_CLK_TCK")


# what is clicked or typed, where that must lead, and the picture's name
BAR = {"Play": 60, "Learn": 180, "Film": 300, "Tone": 413, "Gig": 522, "Doctor": 617, "History": 1129, "Setup": 1174}
PITCH = {1200: 891, 600: 358}  # the Pitch button, with a shift or without
TOUR = [
    (("click", "History"), "at history |", "history"),
    (("key", "Escape"), "at play |", ""),
    (("click", "Doctor"), "at doctor |", "doctor"),
    (("click", "Tone"), "at tone |", "tone"),
    (("click", "Gig"), "at gig |", "gig"),
    (("click", "Film"), "at film |", "filming"),
    (("click", "Learn"), "at learn |", "home"),
    (("click", "Setup"), "at learn/setup |", "setup"),
    (("key", "Escape"), "at learn |", ""),
    (("key", "p"), "at learn/progress |", "progress"),
    (("key", "Escape"), "at learn |", ""),
    (("key", "shift", "s"), "at learn/studio |", "studio"),
    (("click", "Learn"), "at learn |", ""),
    (("key", "n"), "at learn/notes |", "notes"),
    (("click", "Learn"), "at learn |", ""),
    (("key", "i"), "at learn/pipeline |", "songs"),
    (("key", "ctrl", "2"), "at learn |", ""),
    (("key", "s"), "at learn/options |", ""),
    (("key", "ctrl", "1"), "at play |", ""),
    (("key", "g"), "at guitars |", "guitars"),
    (("key", "Escape"), "at play |", "board"),
    (("key", "Up"), "bank 2 |", "board-other-bank"),
]


def tour(desk, m):
    for what, where, name in TOUR:
        if what[0] == "click":
            desk.click(BAR[what[1]], 18)
        else:
            desk.key(*what[1:])
        ok(f"{' '.join(what)} leads to “{where}”", m.until(where, 3.0), "but " + m.at()[:80])
        if name:
            time.sleep(0.3)
            desk.picture(name)
    shots = [n for _, _, n in TOUR if n]
    ok("every screen looks different", len({(SCRATCH / f"{n}.png").read_bytes() for n in shots}) == len(shots))


def undo(desk, m):
    """A real change in a real store, taken back and put back by keys."""
    f, e = SCRATCH / "file", SCRATCH / "history/20260101-010000-000000000-abcd"
    f.write_text("after")
    e.mkdir(parents=True)
    (e / "0.bak").write_text("before")
    (e / "meta.json").write_text(json.dumps({"id": e.name, "t": 1767225600.0, "kind": "section", "title": "Changed the section Verse",
                                             "files": [{"path": str(f), "saved": "0.bak"}], "undoes": "", "is_undo": False}))
    desk.key("h")
    m.until("at history |")
    time.sleep(0.4)
    desk.key("ctrl", "z")
    time.sleep(0.6)
    ok("Ctrl+Z puts the file back", f.read_text() == "before")
    desk.picture("history-undone")
    desk.key("ctrl", "shift", "z")
    time.sleep(0.6)
    ok("Ctrl+Shift+Z takes that back", f.read_text() == "after")


def quiet(m):
    """No program of its own, no camera, no sound device, no network: what it was asked for went nowhere."""
    pid = m.p.pid
    kids = [k for t in Path(f"/proc/{pid}/task").iterdir() for k in (t / "children").read_text().split()]
    fds = []
    for f in Path(f"/proc/{pid}/fd").iterdir():
        try:
            fds.append(os.readlink(f))
        except FileNotFoundError:  # closed since the folder was read
            pass
    inet = {x.split()[9] for n in ("tcp", "tcp6", "udp", "udp6") for x in Path(f"/proc/{pid}/net/{n}").read_text().splitlines()[1:]}
    bad = [f for f in fds if f.startswith(("/dev/video", "/dev/snd")) or (f.startswith("socket:[") and f[8:-1] in inet)]
    ok("no camera, sound, network or program", not kids and not bad, (kids, bad))


def asked(desk, m):
    """What could reach outside is asked for by a click, and must reach nothing."""
    desk.click(BAR["Film"], 18)
    m.until("at film |")
    time.sleep(0.4)
    desk.click(143, 633)
    ok("Start filming says it isn't connected", m.until("says Filming", 2), m.at())
    quiet(m)
    desk.key("i")
    m.until("pipeline |")
    time.sleep(0.4)
    desk.click(133, 507)
    ok("Upload says it isn't connected", m.until("says That song's next step", 2), m.at())
    quiet(m)


# every place `try-it` can open. Not all of them have a key or a button on the bar
PLACES = [("takes", "at film/takes |"), ("cameras", "/cameras |"), ("learn-stage", "at learn stage |"), ("games", "at learn/games |"),
          ("vibe", "/vibe |"), ("fcb", "/fcb |"), ("search", "at find |"), ("setlist", "at setlist |"), ("section", "at section |"), ("band", "at band |"), ("keys", "at keys |"),
          ("board", "at play |"), ("learn", "at learn |"), ("film", "at film |"), ("tone", "at tone |"), ("gig", "at gig |"), ("gear", "at gear |"), ("studio", "/studio |"),
          ("notes", "/notes |"), ("pipeline", "/pipeline |"), ("options", "/options |"), ("progress", "/progress |"), ("setup", "/setup |"), ("drops", "/drops |"),
          ("guitars", "at guitars |"), ("pitch", "at pitch |"), ("phone", "at phone |"), ("plan", "at plan |"), ("metronome", "/metronome |"), ("history", "at history |"), ("doctor", "at doctor |"), ("done", "at day |")]


def places(desk):
    for name, where in PLACES:
        m = Mood(desk, name, "look=plain", *([f"open={name}"] if name != "board" else []))
        ok(f"open={name}", m.until(where), m.at())
        time.sleep(0.5)
        ok(f"{name} has a page and no alarm", "| empty  |" in m.at() and "| alarm  |" in m.at(), m.at())
        desk.picture(name)
        quiet(m)
        m.p.terminate()
        ok(f"{name} ends", m.ends(5) != "killed")


def practice(desk):
    """Practice in a look around: its made-up player plays, is scored, and waits. The plan runs."""
    m = Mood(desk, "gig-pitch", "look=plain", "open=gig")
    m.until("at gig |")
    time.sleep(0.5)
    desk.click(870, 225)  # the song whose record is a semitone down
    time.sleep(0.4)
    desk.picture("gig-pitch")
    m.p.terminate()
    m.ends(5)
    m = Mood(desk, "practice", "look=forge", "open=learn-stage")
    m.until("at learn stage |")
    time.sleep(0.5)
    desk.key("p")
    ok("Practice plays", m.until("practice plays 5 passes") and m.until("says A made-up song and player"), m.at())
    time.sleep(3)
    roads = [desk.pixels("300,150 600x450") for _ in range(2) if not time.sleep(0.3)]
    ok("its road moves", roads[0] != roads[1])
    desk.picture("practice-plays")
    desk.key("l")  # the weak bars
    ok("a pass is scored", m.until("practice plays 6 passes", 14), m.at())
    ok("with its card", m.until("card true", 3), m.at())
    time.sleep(0.4)
    desk.picture("practice-result")
    m.until("card false", 5)  # it makes way for the next pass
    desk.click(558, 78)  # "Wait for me"
    ok("“Wait for me” stands at a note", m.until("practice stands", 12), m.at())
    desk.picture("practice-waits")
    ok("and goes on when it's played", m.until("practice plays", 3), m.at())
    quiet(m)
    m.p.terminate()
    ok("it ends", m.ends(5) != "killed")


def real(desk):
    """The rig's screens on a home folder that has next to nothing, with no rig: they read it, and a dead end says so in words."""
    home = SCRATCH / "home"
    log = home / ".local/state/guitarmood/drops.jsonl"
    log.parent.mkdir(parents=True)
    log.write_text(json.dumps({"id": "a", "t": time.time() - 60, "kind": "cut", "title": "An example cable fell out", "clues": ["a made-up cable"]}) + "\n")
    shots = []
    for name, where in (("guitars", "at guitars |"), ("search", "at find |"), ("learn", "at learn |"), ("band", "at band |"), ("drops", "/drops |"), ("fcb", "/fcb |")):
        m = Mood(desk, f"real-{name}", "look=plain", f"open={name}", f"repo={BLOOD.parent}", made_up=False)
        ok(f"{name} opens without made-up content", m.until(where), m.at())
        time.sleep(1.2)
        desk.picture(f"real-{name}")
        shots.append((SCRATCH / f"real-{name}.png").read_bytes())
        quiet(m)
        m.p.terminate()
        ok(f"{name} ends", m.ends(5) != "killed")
    ok("each has its own page", len(set(shots)) == len(shots))
    ok("looking writes nothing", [str(f.relative_to(home)) for f in home.rglob("*") if f.is_file() and "/.cache/" not in str(f) and "guitars" in str(f)] == [] and log.exists())


def laptop(c):
    """A made-up laptop in the case's folder: a copy of the repo's rigs/, a home of its own, and a trap for every Python. -> repo, home"""
    import shutil
    repo, h = c.dir / "repo", c.dir
    if not repo.exists():
        shutil.copytree(BLOOD.parent / "rigs", repo / "rigs")
    (repo / "blood/out").mkdir(parents=True, exist_ok=True)
    (repo / "blood/out/rigd").write_text("never run: systemd-run is a stand-in")
    for d in (".config/TONE3000/Presets", ".config/guitarmood/guitars", ".cache/tone3000-rig", "Music/fcb-rig/rigd"):
        (h / d).mkdir(parents=True)
    files.captures(h)
    (h / "Music/fcb-rig/rigd/state.json").symlink_to(h / "state.json")
    files.settings(h)
    for name in ("python", "python3", "uv", "cargo", "pw-dump"):
        f = c.dir / "bin" / name
        f.write_text(f'#!/bin/sh\necho "{name} $*" >> "{c.dir}/trap"\n{"echo []" if name == "pw-dump" else "exit 1"}\n')
        f.chmod(0o755)
    return repo, h


def own(desk):
    """The rig's life with what GuitarMood really runs, on a made-up laptop: a copy of the repo's rigs/ and a home of its own, where
    every Python on the PATH is a trap. Only systemd, the host and aseqsend are stand-ins."""
    c = life.Case("own")
    try:
        repo, h = laptop(c)
        m = Mood(desk, "own", f"repo={repo}", "python=python3", "stand-ins=", "layout=", case=c)
        ok("the rig is live", m.until("rig live", 20), m.at())
        ok("the pedal's router is up", m.until("pedal true", 8), m.at())
        ok("a press reaches the rig", c.plays())
        trap = (c.dir / "trap").read_text() if (c.dir / "trap").exists() else ""
        ok("the traps work", "pw-dump" in trap, trap)
        ok("no Python, uv or cargo ran", not re.search(r"^(python3?|uv|cargo) ", trap, re.M), trap)
        ok("every preset is installed", len(list((h / ".config/TONE3000/Presets").glob("*.t3kpreset"))) == files.presets(repo))
        ok("the config and the states are there", all((h / "Music/fcb-rig/rigd" / f).stat().st_size > 1000 for f in ("config.json", "heavy.t3kb")))
        ok("and nothing for Qtractor", not list(h.rglob("*.qtr")) and not list(h.rglob("Qtractor.conf")))
        log = c.log()
        want = ("systemd-run --user --quiet --collect --unit=rigd -p Restart=on-failure -p RestartSec=1 -p StartLimitIntervalSec=300 -p StartLimitBurst=3 -p TimeoutStopSec=8 "
                f"--setenv=PIPEWIRE_QUANTUM=512/48000 {repo}/blood/out/rigd run {h}/Music/fcb-rig/rigd/config.json\n")
        ok("the unit is what `up` starts", want in log, log)
        time.sleep(1)
        sent = [x.split() for x in (c.dir / "heard").read_text().splitlines()]
        first = [x for x in sent if x[:2] == ["cc", "0"]]
        ok("the first song and the guitar are sent, by the router alone", all(sum(x[2] == str(cc) for x in first) == 1 for cc in (*range(85, 89), *range(108, 115), 119)) and "aseqsend" not in c.log(), sent)
        ok("and its pitch shift, as the sheet has it", re.findall(r" pitch (\S+)", c.log()) == [str(round(float(star(repo) or 0)))], c.log()[-300:])
        desk.picture("own-live")
        (repo / "rigs/tone.csv").touch()
        time.sleep(3)
        ok("an edit reads the layout again", m.until("pedal true", 3) and c.plays(), m.at())
        ok("and no Python ran for it", "python" not in ((c.dir / "trap").read_text() if (c.dir / "trap").exists() else ""))
        desk.tell("[app_id=guitarmood] kill")
        ok("the close button ends it", m.ends(12) == 0)
        time.sleep(0.5)
        ok("nothing is left after close", not left(c), left(c))
        for w in c.wrong:
            ok(f"{c.name}: {w}", False)
    finally:
        c.close()


def installed(desk):
    """`install` in a home of its own, over an old launcher, and then the desktop entry itself is run: the owner's board from the checkout
    and a made-up preset, the rig, a walk, and nothing left. Only the launcher's own program, systemd and the host are stand-ins."""
    import shlex
    import shutil
    c = life.Case("installed")
    try:
        repo, h = laptop(c)
        plug(c)
        made = next(f for f in sorted((repo / "rigs").glob("*.json")) if json.loads(f.read_text())["pc"] == 9)
        made.write_text(json.dumps(json.loads(made.read_text()) | {"reference": "The rhythm tone of Nowhere (The Made Up Band, 1999)"}))
        (repo / "blood/app/files").mkdir(parents=True)
        for f in ("guitarmood.svg", "bank_names.json"):
            shutil.copy(BLOOD / "app/files" / f, repo / "blood/app/files" / f)
        app = c.dir / "made/guitarmood"
        app.parent.mkdir()
        shutil.copy(APP, app)
        shutil.copy(GUARD, f"{app}-guard")
        # the names of our own ports: the real ones are the owner's pedal and rig
        names = f"own='{c.own}' pedal='{c.pedal}' client='{c.rig}' log=1 history={c.dir}/history"
        f = c.dir / "bin/omarchy-launch-or-focus"
        f.write_text(f'#!/bin/bash\necho "launch $1" >> "{c.dir}/launched"\neval "exec $2 {names}"\n')
        f.chmod(0o755)
        (c.dir / "bin/update-desktop-database").write_text("#!/bin/sh\n")
        (c.dir / "bin/update-desktop-database").chmod(0o755)
        entry = h / ".local/share/applications/guitarmood.desktop"
        entry.parent.mkdir(parents=True)
        entry.write_text("[Desktop Entry]\nExec=something-old\n")
        # as the owner's laptop is: what the old ways of choosing a host and a router left, and the first GuitarMood's rules
        for f in ("host", "router"):
            (h / "Music/fcb-rig" / f).write_text("blood\n")
        hypr = h / ".config/hypr/hyprland.lua"
        hypr.parent.mkdir(parents=True)
        hypr.write_text("a = 1\n\n-- GuitarMood (begin): managed by `uv run guitarmood install`\no.window(\"qtractor\")\n-- GuitarMood (end)\nb = 2\n")
        env = clean(WAYLAND_DISPLAY=str(DISPLAY)) | c.env | {"XDG_RUNTIME_DIR": str(RUN), "GUITARMOOD_SYS": f"{c.dir}/sys", "RIG_REPO": str(repo),
                                                                      "RIGD_DSP_LIB": "/nowhere/libdsp.so", "RIGD_FX_LIB": "/nowhere/librigfx.so"}

        def install(*more):
            r = subprocess.run([app, "install", *more], env=env, capture_output=True, text=True)
            return r.returncode == 0, next((x[5:] for x in entry.read_text().splitlines() if x.startswith("Exec=")), ""), r.stderr
        good, line, said = install()
        ok("install over an old launcher", good and str(app) in line, said)
        ok("and again: the same", install()[:2] == (True, line))
        ok("the old window rules are gone, and nothing else is", hypr.read_text() == "a = 1\nb = 2\n", hypr.read_text())
        before = {f: f.read_bytes() for f in repo.rglob("*") if f.is_file()}
        del env["RIG_REPO"]  # a launcher has none
        m = Mood.__new__(Mood)
        m.desk, m.log, m.began = desk, SCRATCH / "installed.log", time.monotonic()
        m.p = subprocess.Popen(shlex.split(line), env=env, cwd=h, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=open(m.log, "w"), start_new_session=True)
        ok("the entry opens the board", m.until("at play | bank ", 8), m.log.read_text()[-600:])
        ok("the rig is live", m.until("rig live", 25), m.at())
        ok("the pedal's router is up", m.until("pedal true", 8), m.at())
        walk = json.loads(subprocess.run([app, "rig", "board"], env=env | {"RIG_REPO": str(repo)}, capture_output=True, text=True).stdout)["songs"]
        lost = []
        for s in walk:
            c.client.event_output(ProgramChangeEvent(channel=15, value=s["bank"] * 10 + s["sw"] - 1), port=c.port)
            c.client.drain_output()
            name = next(x["label"] for x in s["switches"] if x["sw"] == s["sw"])
            if not m.until(f"bank {s['bank']} | plays {name} |", 2) or f"pc 0 {s['pc']}\n" not in (c.dir / "heard").read_text():
                lost.append((s["bank"], s["sw"], name, m.at()[:80]))
        ok(f"a walk of all {len(walk)} songs: the rig plays each and the board shows it", len(walk) > 30 and not lost, lost[:3])
        made_up = next(s for s in walk if s["pc"] == 9)
        c.client.event_output(ProgramChangeEvent(channel=15, value=made_up["bank"] * 10 + made_up["sw"] - 1), port=c.port)
        c.client.drain_output()
        time.sleep(0.6)
        desk.picture("installed")
        ok("the made-up preset is on it", "The Made Up Band · 1999" in json.dumps(made_up, ensure_ascii=False), made_up)
        ok("no Python, uv or cargo ran", not re.search(r"^(python3?|uv|cargo) ", (c.dir / "trap").read_text(), re.M))
        desk.tell("[app_id=guitarmood] kill")
        ok("the close button ends it", m.ends(12) == 0)
        time.sleep(0.5)
        ok("nothing is left", not left(c), left(c))
        ok("nothing in the checkout has changed", before == {f: f.read_bytes() for f in repo.rglob("*") if f.is_file()})
        for w in c.wrong:
            ok(f"{c.name}: {w}", False)
    finally:
        c.close()


def left(case):
    return [" ".join(Path(w).name for w in c.split()[:4]) for c in life.ours(case.dir).values()]


def rig(desk, result):
    """With the rig's life: started, played on, closed, and killed."""
    c = life.Case("window")
    try:
        m = Mood(desk, "rig", case=c)
        result["rig live after, s"] = round(m.until("rig live", 15) or -1, 2)
        ok("the pedal's router is up", m.until("pedal true", 8), m.at())
        ok("a press reaches the rig", c.plays())
        # the pedal's own address for bank 2, switch 1: the router maps it, the rig gets it, and the board shows it
        c.client.event_output(ProgramChangeEvent(channel=15, value=20), port=c.port)
        c.client.drain_output()
        ok("the board follows the pedal", m.until("bank 2 | plays ", 3) and "plays  |" not in m.at(), m.at())
        time.sleep(0.4)
        desk.picture("board-live")
        # SW10: the tuner hears the rig's ears, and stops hearing them when it's off
        c.client.event_output(ControlChangeEvent(channel=15, param=106, value=2), port=c.port)
        c.client.drain_output()
        ok("SW10 shows the tuner", m.until("at tuner |", 3), m.at())
        time.sleep(1.0)
        desk.picture("tuner")
        ok("it listens to the rig", "a tuner listens" in c.log())
        c.client.event_output(ControlChangeEvent(channel=15, param=106, value=2), port=c.port)
        c.client.drain_output()
        ok("SW10 again shows the board", m.until("at play |", 3), m.at())
        time.sleep(0.5)
        ok("and it doesn't listen any more", "the tuner left" in c.log())
        result["memory of GuitarMood, MB"] = m.memory()
        result["programs while it plays"] = len(left(c))
        desk.tell("[app_id=guitarmood] kill")
        ok("the close button ends it", m.ends(12) == 0)
        time.sleep(0.5)
        result["left after close"] = left(c)
        ok("nothing is left after close", not left(c), left(c))
        m = Mood(desk, "killed", case=c)
        ok("it starts again", m.until("rig live", 15) and m.until("pedal true", 8), m.at())
        m.p.kill()
        m.p.wait()
        time.sleep(1.5)
        result["left after kill -9"] = left(c)
        ok("the rig plays on after kill -9, without a router or a guard", any("rigd" in x for x in left(c)) and not any(re.match("exe|guard|guitarmood", x) for x in left(c)), left(c))
        m = Mood(desk, "joined", case=c)
        ok("the next start joins that rig", m.until("rig live", 15) and m.until("pedal true", 8) and c.log().count("systemd-run") == 2, m.at())
        m.p.send_signal(signal.SIGTERM)
        ok("SIGTERM ends it", m.ends(12) == 0)
        time.sleep(0.5)
        ok("and nothing is left", not left(c), left(c))
        for w in c.wrong:
            ok(f"{c.name}: {w}", False)
    finally:
        c.close()


def plug(c, there=True):
    """A made-up audio interface in a made-up /sys, or none."""
    card = c.dir / "sys/class/sound/card1"
    if card.is_symlink():
        card.unlink()
    card.parent.mkdir(parents=True, exist_ok=True)
    face = c.dir / "sys/devices/3-1/3-1:1.0"
    (face / "sound/card1").mkdir(parents=True, exist_ok=True)
    (face / "bInterfaceClass").write_text("01\n")
    (c.dir / "sys/devices/3-1/product").write_text("Example 2i2 USB\n")
    if not (face / "sound/card1/device").exists():
        (face / "sound/card1/device").symlink_to(face)
    if there:
        card.symlink_to(face / "sound/card1")


def drops(c):
    """The drop log's file, as today's GuitarMood reads it: the last word on each, oldest first."""
    f = Path(c.env["HOME"]) / ".local/state/guitarmood/drops.jsonl"
    got = {}
    for line in f.read_text().splitlines() if f.exists() else []:
        e = json.loads(line)
        got[e["id"]] = e
    return sorted(got.values(), key=lambda e: e["t"])


def kernel(c, text, ago=0.0):
    with (c.dir / "kernel").open("a") as f:
        f.write(f"{time.time() - ago:.6f} {text}\n")


def silences(c, m, desk):
    """What the doctor hears and what the kernel says, and the file they go to."""
    ok("the cut from before the window is in the log, with its end", [(e["title"], round(e["back"] - e["t"])) for e in drops(c) if e["kind"] == "cut"] == [("Example 2i2 USB dropped off USB", 4)], drops(c))
    ok("late samples are in it, with what was going on", any(e["kind"] == "drop" and e["count"] > 0 and e["clues"] and e["ctx"]["quantum"] == 512 for e in drops(c)), drops(c))
    ok("each tap is linked once", sorted((c.dir / "tap-links").read_text().splitlines()) == [
        "Example:capture_1 guitarmood-silence-in:input_MONO", "rigd-bus:out_l guitarmood-silence-out:input_FL", "rigd-bus:out_r guitarmood-silence-out:input_FR"])
    ok("as D64 measured them", all("node.autoconnect = false" in x and "--latency 1024/48000" in x for x in c.log().splitlines() if "pw-record" in x) and c.log().count("pw-record") == 2)
    ok("two taps run", sum("pw-record" in x for x in left(c)) == 2, left(c))
    (c.dir / "playing").touch()
    time.sleep(3)
    ok("playing, and the rig sounds: no silence", not any(e["kind"] == "silence" for e in drops(c)) and "nothing comes out" not in m.at(), m.at())
    (c.dir / "dead").touch()
    ok("the guitar plays and nothing comes out: the doctor says so", m.until("light stop The guitar comes in but nothing comes out", 5), m.at())
    desk.picture("doctor-silent")
    (c.dir / "dead").unlink()
    ok("sound again: it's in the log", c.wait("the silence is logged", lambda: any(e["kind"] == "silence" for e in drops(c)), 5) is not False)
    s = [e for e in drops(c) if e["kind"] == "silence"]
    ok("once, with its length", len(s) == 1 and s[0]["count"] == 1 and re.fullmatch(r"The rig went silent for \d\.\d s while you played", s[0]["title"]), s)
    ok("and the doctor counts it", m.until("light warn The rig went silent 1 time while you played", 4), m.at())
    (c.dir / "playing").unlink()
    time.sleep(1.5)
    (c.dir / "dead").touch()
    time.sleep(2)
    ok("a guitar that rests is no silence", len([e for e in drops(c) if e["kind"] == "silence"]) == 1)
    (c.dir / "dead").unlink()
    kernel(c, "usb 3-1: USB disconnect, device number 7")
    ok("the interface leaves USB: in the log at once", c.wait("the cut is logged", lambda: len([e for e in drops(c) if e["kind"] == "cut"]) == 2, 4) is not False)
    kernel(c, "usb 3-1: new high-speed USB device number 8 using xhci_hcd")
    ok("and back", c.wait("its end is logged", lambda: all(e.get("back") for e in drops(c) if e["kind"] == "cut"), 4) is not False)


def doctor(desk):
    """The doctor on a stand-in rig: all good, the interface unplugged, late samples, a lost link and its fix, and the rig down."""
    c = life.Case("doctor")
    plug(c)
    kernel(c, "usb 3-1: USB disconnect, device number 5", 7200)
    kernel(c, "usb 3-1: new high-speed USB device number 6 using xhci_hcd", 7196)
    kernel(c, "usb 3-9: USB disconnect, device number 2", 7000)
    try:
        m = Mood(desk, "doctor", "open=doctor", case=c, made_up=False)
        ok("the doctor opens beside a live rig", m.until("rig live", 15) and m.until("pedal true", 8), m.at())
        ok("the light is good", m.until("light ok All good", 8), m.at())
        desk.picture("doctor-good")
        plug(c, False)
        ok("unplugged: the light says so", m.until("light stop The Example 2i2 is unplugged", 8), m.at())
        desk.picture("doctor-unplugged")
        desk.key("Escape")
        m.until("at play |")
        time.sleep(0.4)
        desk.picture("banner-unplugged")
        plug(c)
        ok("plugged in again: good again", m.until("light ok All good", 9), m.at())
        (c.dir / "late").touch()
        ok("late samples: a warning with a count", m.until("light warn Crackles: ", 6), m.at())
        ok("and no banner over the page", "banner no" in m.at(), m.at())
        desk.picture("light-late")
        (c.dir / "late").unlink()
        (c.dir / "unlinked").write_text("rigd-front:in")
        ok("a lost link stops the sound", m.until("light stop The guitar isn't patched into the rig", 9), m.at())
        ok("nothing was linked by itself", "pw-link" not in c.log())
        time.sleep(0.4)
        desk.picture("banner-link")
        (c.dir / "unlinked").unlink()
        ok("linked again: the light no longer stops", m.until("light warn Crackles", 9), m.at())
        silences(c, m, desk)
        os.kill(c.pid("unit"), signal.SIGKILL)
        os.kill(c.pid("rigd"), signal.SIGKILL)
        ok("the rig down: the light says so", m.until("light stop The rig stopped", 8), m.at())
        time.sleep(0.4)
        desk.picture("banner-down")
        ok("and the taps end with it", c.wait("no tap is left", lambda: not any("pw-record" in x or " tap " in x for x in left(c)), 5) is not False, left(c))
        m.p.terminate()
        ok("SIGTERM ends it", m.ends(15) != "killed")
        c.gone(5)
        for w in c.wrong:
            ok(f"{c.name}: {w}", False)
    finally:
        c.close()


def gives_up(desk):
    """What can't start says so in red: a rigd that crashes, comes back, crashes until systemd stops trying, and starts again afterwards; then a router
    that keeps ending; then a rig whose config can't be made. What's left of an earlier crash never keeps the next start from working."""
    c = life.Case("gives-up")
    plug(c)
    (c.dir / "Music/fcb-rig").mkdir(parents=True, exist_ok=True)
    for f in ("host", "router"):  # as the old ways left them on the laptop
        (c.dir / "Music/fcb-rig" / f).write_text("blood\n")
    c.env |= {"RIGD_DSP_LIB": "/nowhere/libdsp.so", "RIGD_FX_LIB": str(c.dir / "stderr")}
    try:
        m = Mood(desk, "gives-up", "open=play", case=c, made_up=False)
        ok("a rig: all good", m.until("rig live", 15) and m.until("light ok All good", 9) and "banner no" in m.at(), m.at())
        (c.dir / "crashes").touch()
        os.kill(c.pid("rigd"), signal.SIGKILL)
        ok("rigd crashed: it says that it's starting again", m.until("light stop The rig stopped: it's starting again", 8) and "banner yes" in m.at(), m.at())
        ok("systemd stopped trying: it says that, in red", m.until("light stop The rig can't stay up: it stopped three times", 15) and "banner yes" in m.at(), m.at())
        time.sleep(0.4)
        desk.picture("banner-gives-up")
        m.p.terminate()
        ok("SIGTERM ends it", m.ends(15) != "killed")
        c.gone(5)
        (c.dir / "crashes").unlink()
        m = Mood(desk, "gives-up-again", "open=play", case=c, made_up=False)
        ok("the next start works, whatever the last one left", m.until("rig live", 15) and m.until("light ok All good", 9), m.at())
        me, end = str(APP), time.monotonic() + 20
        router = lambda: next((p for p, x in life.ours(c.dir).items() if " router run" in x or x.startswith(f"{me} router")), None)
        killed = 0
        while time.monotonic() < end and "light stop The pedal is dead" not in m.at():
            if (p := router()) and "pedal true" in m.at():
                os.kill(p, signal.SIGKILL)
                killed += 1
                m.until("pedal false", 2)
            time.sleep(0.05)
        ok("a router that keeps ending: the pedal is dead, in red", "light stop The pedal is dead: its router can't start" in m.at() and "banner yes" in m.at() and killed >= 3, f"{killed} {m.at()}")
        time.sleep(0.4)
        desk.picture("banner-dead-pedal")
        ok("one that stays up again: all good", m.until("light ok All good", 12), m.at())
        m.p.terminate()
        ok("SIGTERM ends it", m.ends(15) != "killed")
        c.gone(5)
        (c.dir / "faults/session-fails").touch()
        m = Mood(desk, "gives-up-build", "open=play", case=c, made_up=False)
        ok("a rig that can't be made says why, in red", m.until("light stop The rig didn't start", 15) and "banner yes" in m.at(), m.at())
        time.sleep(0.4)
        desk.picture("banner-no-start")
        m.p.terminate()
        ok("SIGTERM ends it", m.ends(15) != "killed")
        c.gone(5)
        for w in c.wrong:
            ok(f"{c.name}: {w}", False)
    finally:
        c.close()


def scan(desk, size=(1200, 700)):
    """Reads the QR code on the screen, as a phone's camera does. -> its text, or "" without one"""
    raw = desk.pixels(f"0,0 {size[0]}x{size[1]}")
    raw = raw[len(raw) - size[0] * size[1] * 3:]
    white = [raw[i * 3:i * 3 + 3] == b"\xff\xff\xff" for i in range(size[0] * size[1])]
    rows = [y for y in range(size[1]) if sum(white[y * size[0]:(y + 1) * size[0]]) > 60]
    if not rows:
        return ""
    y0, line = rows[0], white[rows[0] * size[0]:(rows[0] + 1) * size[0]]
    x0 = line.index(True)
    side = line[x0:].index(False)
    for n in (21, 25, 29, 33, 37, 41):
        cell = side / (n + 8)
        m = [[not white[int(y0 + (y + 4.5) * cell) * size[0] + int(x0 + (x + 4.5) * cell)] for x in range(n)] for y in range(n)]
        if cell == int(cell) and all(m[0][:7]) and not any(m[1][1:6]) and all(m[0][-7:]) and all(m[-1][:7]):
            break
    else:
        return ""
    mask = int("".join(str(int(m[8][x])) for x in (2, 3, 4)), 2) ^ 5
    flips = [lambda x, y: (x + y) % 2, lambda x, y: y % 2, lambda x, y: x % 3, lambda x, y: (x + y) % 3, lambda x, y: (y // 2 + x // 3) % 2,
             lambda x, y: x * y % 2 + x * y % 3, lambda x, y: (x * y % 2 + x * y % 3) % 2, lambda x, y: ((x + y) % 2 + x * y % 3) % 2]

    def fixed(x, y):
        return (x < 9 and y < 9) or (x >= n - 8 and y < 9) or (x < 9 and y >= n - 8) or x == 6 or y == 6 or (n > 21 and n - 9 <= x < n - 4 and n - 9 <= y < n - 4)

    bits, up, right = "", True, n - 1
    while right > 0:
        for i in range(n):
            y = n - 1 - i if up else i
            bits += "".join(str(int(m[y][x] ^ (flips[mask](x, y) == 0))) for x in (right, right - 1) if not fixed(x, y))
        up, right = not up, 5 if right == 8 else right - 2
    words = [int(bits[i:i + 8], 2) for i in range(0, len(bits) - 7, 8)]
    blocks, each = {21: (1, 16), 25: (1, 28), 29: (1, 44), 33: (2, 32), 37: (2, 43), 41: (4, 27)}[n]
    data = "".join(f"{words[i * blocks + b]:08b}" for b in range(blocks) for i in range(each))
    size_ = int(data[4:12], 2)
    return bytes(int(data[12 + 8 * i:20 + 8 * i], 2) for i in range(size_)).decode("latin-1")


def ask_phone(port, path, cookie="", body=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    c.request("POST" if body else "GET", path, body, {"Cookie": cookie} if cookie else {})
    r = c.getresponse()
    return r, r.read()


def takes_of(c):
    """Two made-up Takes in the case's home, each with the rig's sound. -> their folders"""
    out = []
    for i in (1, 2):
        d = Path(c.env["HOME"]) / f"Music/fcb-rig/shorts/takes/riff/2026010{i}-100000"
        d.mkdir(parents=True)
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=196:duration=2", "-ar", "48000", str(d / "Rig Print-1.wav")], check=True)
        (d / "take.json").write_text(json.dumps({"take": i, "section": {"id": "riff", "name": "Riff", "record": "/nowhere/made-up.flac", "cue": 0, "end": 2}, "recorded": f"2026-01-0{i} 10:00",
                                                 "angles": {}, "audio": ["Rig Print-1.wav"]}))
        out.append(d)
    return out


def phone(desk):
    """The phone page beside a stand-in rig: off until it's turned on, on this laptop alone, one code for one phone. And what a phone does."""
    c = life.Case("phone")
    plug(c)
    takes = takes_of(c)
    library(c)
    # Film's own program, with a stand-in for what plays a Section and records the rig: it ends when the case says so
    home, sh = Path(c.env["HOME"]), c.dir / "made-up-rig"
    sh.write_text(f'#!/usr/bin/env -S --default-signal=INT bash\ntrap "exit 130" INT\ncp "{takes[0]}/Rig Print-1.wav" "$1/" 2>/dev/null || cp "{takes[1]}/Rig Print-1.wav" "$1/"\necho "$1" >"{c.dir}/rolling"\nwhile [ ! -e "{c.dir}/section-over" ]; do sleep 0.05; done\n')
    sh.chmod(0o755)
    (home / ".config/guitarmood").mkdir(parents=True, exist_ok=True)
    (home / ".config/guitarmood/film-place.json").write_text(json.dumps({"shorts": f"{home}/Music/fcb-rig/shorts", "records": f"{home}/Projects/shorts/records", "cache": f"{home}/.cache/guitarmood",
                                                                         "trash": f"{home}/.local/share/Trash", "rig": [str(sh)]}))
    try:
        m = Mood(desk, "phone", "open=phone", case=c, made_up=False)
        ok("the phone page opens, off", m.until("rig live", 15) and m.until("at phone |", 3) and scan(desk) == "", m.at())
        time.sleep(0.4)
        desk.picture("phone-off")
        desk.click(*PHONE_ON)
        url = ""
        for _ in range(60):
            time.sleep(0.1)
            url = scan(desk)
            if url:
                break
        port = int(url.split(":")[2].split("/")[0]) if url.startswith("http://127.0.0.1:") else 0
        ok("the code on the screen can be read", port > 0 and re.fullmatch(r"http://127\.0\.0\.1:\d+/\?c=[0-9a-f]{32}", url))
        if not port:
            return
        heard = [x.split()[1] for x in Path("/proc/net/tcp").read_text().splitlines()[1:] if x.split()[3] == "0A" and x.split()[1].endswith(f":{port:04X}")]
        ok("it listens on this laptop alone", heard == [f"0100007F:{port:04X}"], str(heard))
        ok("nobody comes in without the code", ask_phone(port, "/")[0].status == 403 and ask_phone(port, "/api/state?t=paired")[0].status == 403)
        code = url.split("127.0.0.1")[1].split("/", 1)[1]
        r, _ = ask_phone(port, "/" + code)
        me = r.getheader("Set-Cookie", "").split(";")[0]
        ok("one scan lets one phone in", r.status == 303 and me and ask_phone(port, "/?t=paired", me)[0].status == 200)
        ok("a second phone needs another code", ask_phone(port, "/" + code)[0].status == 403)
        time.sleep(0.5)
        ok("and the screen has it", scan(desk) not in ("", url))
        state = json.loads(ask_phone(port, "/api/state?t=paired", me)[1])
        ok("the phone sees the rig and the board", state["live"] and len(state["play"]["banks"]) > 3 and state["play"]["banks"][0]["sw"], str(state)[:200])
        said = json.loads(ask_phone(port, "/api/action?t=paired", me, '{"action": "pitch", "arg": "-1"}')[1])
        ok("what isn't on its list is refused", not said["ok"] and said["error"])

        def act(action, arg=""):
            return json.loads(ask_phone(port, "/api/action?t=paired", me, json.dumps({"action": action, "arg": arg}))[1])

        def now():
            return json.loads(ask_phone(port, "/api/state?t=paired", me)[1])
        ok("Practice's own presses go through", act("click", "on")["ok"])
        ok("the pedal's router is up", m.until("pedal true", 8), m.at())
        before = c.log().count("preset ")
        said = act("press", "2:1")
        ok("a phone's press is the pedal's: the rig gets it and the board shows it", said["ok"] and m.until("bank 2 | plays ", 3) and c.wait("the preset", lambda: c.log().count("preset ") > before, 5), f"{said} {m.at()}")
        ok("an empty switch does nothing, and says so", act("press", "1:4")["error"] == "that switch is empty in this bank")
        c.wait("the phone lists the Takes", lambda: len(now()["takes"]) == 2, 8)
        rows, whole = now()["takes"], now()
        ok("newest first", [x["take"] for x in rows] == [2, 1] and rows[0]["label"] == "guitar only", str(rows)[:300])
        leaks = {k: str(v)[:200] for k, v in whole.items() if str(c.dir) in json.dumps(v)}
        ok("a phone sees no folder of this laptop", not leaks, str(leaks))
        r, sound = ask_phone(port, f"/media/{rows[0]['id']}?t=paired", me)
        ok("a Take plays on the phone", r.status == 200 and r.getheader("Content-Type") == "audio/mp4" and sound[4:8] == b"ftyp", f"{r.status} {len(sound)}")
        ok("nobody else can hear it", ask_phone(port, f"/media/{rows[0]['id']}")[0].status == 403)
        ok("the owner keeps one", act("take_keep", rows[0]["id"])["ok"])
        c.wait("the Take is the keeper", lambda: json.loads((takes[1] / "take.json").read_text()).get("keeper") is True and any(x["keeper"] for x in now()["takes"]), 8)
        ok("without a session nothing is thrown away", ask_phone(port, "/api/action", "", json.dumps({"action": "take_delete", "arg": rows[1]["id"]}))[0].status == 403 and takes[0].exists())
        ok("and throws one away", act("take_delete", rows[1]["id"])["ok"])
        c.wait("it's in the trash, and off the phone", lambda: not takes[0].exists() and len(now()["takes"]) == 1, 8)
        ok("it can be put back", any(f.name == "take.json" for f in (Path(c.env["HOME"]) / ".local/share/Trash").rglob("*")))
        ok("an upload asks for the sign-in first", "Sign in to YouTube" in act("take_upload", rows[0]["id"])["error"])
        # this board's presets are made up, so they have no words; app/phone_tests.blood has the words' own requests
        ok("Tone follows for the phone without its screen", act("tone_open")["ok"] and c.wait("Tone", lambda: (now()["tone"] or {}).get("live"), 5), str(now()["tone"])[:300])
        ok("a word that isn't there is refused", "no word" in act("tone_word", "purple")["error"])
        ok("Film can't start before its checks", "Open FILM IT first" in act("film", "start")["error"] or "The rig isn't running" in act("film", "start")["error"], str(act("film", "start")))
        c.wait("Practice has its Section", lambda: now()["current"], 8)
        ok("no Take to discard", act("discard")["error"] == "No Take to discard")
        ok("Record on the phone starts a Take", act("record")["ok"])
        c.wait("it records, and the phone shows it", lambda: (now()["take"] or {}).get("state") == "recording" and (c.dir / "rolling").exists(), 8)
        dropped = Path((c.dir / "rolling").read_text().strip())
        ok("Discard throws it away", act("discard")["ok"] and c.wait("it's gone", lambda: not dropped.exists() and now()["take"] is None, 8))
        (c.dir / "rolling").unlink()
        ok("the next one", act("record")["ok"])
        c.wait("records", lambda: (now()["take"] or {}).get("state") == "recording" and (c.dir / "rolling").exists(), 8)
        fresh = Path((c.dir / "rolling").read_text().strip())
        (c.dir / "section-over").touch()
        c.wait("at the Section's end it waits for the owner", lambda: (now()["take"] or {}).get("state") == "pending", 8)
        ok("undecided until then", json.loads((fresh / "take.json").read_text())["keeper"] is False)
        ok("Keep keeps it", act("record")["ok"] and c.wait("it's the keeper", lambda: json.loads((fresh / "take.json").read_text())["keeper"] is True and now()["take"] is None, 8))
        c.wait("and it's in the phone's Takes", lambda: any(x["keeper"] and x["recorded"] == json.loads((fresh / "take.json").read_text())["recorded"][:len(x["recorded"])] for x in now()["takes"]), 8)
        # a phone gone wild: presses, wrong codes and pages, as fast as they go
        def busy():
            a = Path(f"/proc/{m.p.pid}/stat").read_text().rsplit(")", 1)[1].split()
            return (int(a[11]) + int(a[12])) / os.sysconf("SC_CLK_TCK")
        used, began, over = busy(), time.monotonic(), threading.Event()

        def wild(path, body):
            while not over.is_set():
                try:
                    ask_phone(port, path, me if body else "", body)
                except OSError:
                    pass
        crew = [threading.Thread(target=wild, args=x, daemon=True) for x in [("/api/action?t=paired", '{"action": "refresh", "arg": ""}')] * 4 + [("/?c=" + "0" * 32, None)] * 4]
        for x in crew:
            x.start()
        time.sleep(1)
        before = c.log().count("preset ")
        t = time.monotonic()
        c.client.event_output(ProgramChangeEvent(channel=0, value=9), port=c.port)
        c.client.drain_output()
        c.wait("the pedal's press meanwhile", lambda: c.log().count("preset ") > before, 3)
        pressed = time.monotonic() - t
        time.sleep(3)
        share = (busy() - used) / (time.monotonic() - began)
        over.set()
        for x in crew:
            x.join(8)
        print(f"beside a phone gone wild: the window takes {share:.0%} of a core, and the pedal's press reaches the rig in {pressed * 1000:.0f} ms")
        ok("a phone gone wild doesn't hold the window or the rig up", share < 0.25 and pressed < 0.1, f"{share:.0%}, {pressed:.3f} s")
        ok("the laptop's own screen stayed where it was", "at phone |" in m.at(), m.at())
        ok("no pitch moved", " pitch " not in c.log(), "")
        desk.picture("phone-on")
        desk.click(*PHONE_OFF)
        time.sleep(1.0)
        ok("off: no code, no server", scan(desk) == "" and not any(x.split()[1].endswith(f":{port:04X}") and x.split()[3] == "0A" for x in Path("/proc/net/tcp").read_text().splitlines()[1:]))
        words = m.log.read_text() + c.log()
        ok("neither the code nor the address is in a log", code[3:] not in words and f":{port}" not in words)
        m.p.terminate()
        ok("SIGTERM ends it", m.ends(15) != "killed")
        c.gone(5)
        for w in c.wrong:
            ok(f"{c.name}: {w}", False)
    finally:
        c.close()


def program(case, name, text):
    """A stand-in on the case's PATH, before the real one."""
    f = case.dir / "bin" / name
    f.write_text("#!/bin/sh\n" + text)
    f.chmod(0o755)


# Claude, git and gh of a made-up kind: they write down what they're asked, and an agent ends when the case says so
CLAUDE = """echo "claude $TONE3000_NO_LIVE $PWD" >>"$LIFE_DIR/said"
echo $$ >"$LIFE_DIR/agent"
while [ "$1" != --add-dir ]; do shift; done
echo '{"type":"assistant","message":{"content":[{"type":"text","text":"Listening to the record."}]}}'
while [ ! -e "$LIFE_DIR/enough" ]; do sleep 0.1; done
echo '{"summary":"A glassy clean","pr_url":"https://example.com/pull/7","pr_number":7,"bank":3,"switch":5}' >"$2/result.json"
echo '{"type":"result","is_error":false,"duration_ms":61000,"total_cost_usd":1.25}'
"""
GIT = """echo "git $*" >>"$LIFE_DIR/said"
case "$1 $2" in
  "rev-parse --git-common-dir") echo "$LIFE_DIR/repo/.git";;
  "worktree add") mkdir -p "$6";;
  "worktree remove") rm -r "$4";;
esac
"""
GH = """echo "gh $*" >>"$LIFE_DIR/said"
[ "$2" = view ] && echo 0123456789abcdef
[ "$2" = create ] && echo https://example.com/pull/8
exit 0
"""


TAKE_BACK = (1035, 148)  # the first row's button in HISTORY


def vibe(desk):
    """A build from its words to the PR, with stand-ins for Claude, git and gh. It outlives the window."""
    c = life.Case("vibe")
    plug(c)
    try:
        (c.dir / "repo/.git").mkdir(parents=True)
        for name, text in (("claude", CLAUDE), ("git", GIT), ("gh", GH)):
            program(c, name, text)

        def said():
            f = c.dir / "said"
            return f.read_text() if f.exists() else ""

        m = Mood(desk, "vibe", "open=vibe", case=c, made_up=False)
        ok("Vibe opens beside a live rig", m.until("rig live", 15) and m.until("at tone/vibe |", 3), m.at())
        time.sleep(0.5)
        desk.picture("vibe-empty")
        desk.click(*VIBE_FIELD)
        time.sleep(0.2)
        subprocess.run(["wtype", "-s", "80", "-d", "15", "a glassy clean for the verse"], env=desk.env, check=True)
        time.sleep(0.3)
        desk.key("ctrl", "Return")
        c.wait("the agent starts", lambda: (c.dir / "agent").exists(), 8)
        agent = int((c.dir / "agent").read_text())
        time.sleep(1.8)
        desk.picture("vibe-building")
        ok("its worktree comes off origin/main", "git fetch -q origin main\n" in said() and "origin/main" in said())
        ok("the agent works in it, and can't reach the live rig", f"claude 1 {c.dir}/repo/.claude/worktrees/vibe-" in said(), said())
        m.p.terminate()
        ok("SIGTERM ends the window", m.ends(15) != "killed")
        ok("the build goes on", Path(f"/proc/{agent}").exists())
        (c.dir / "enough").touch()
        c.wait("the build ends", lambda: not Path(f"/proc/{agent}").exists(), 5)
        m = Mood(desk, "vibe-after", "open=vibe", case=c, made_up=False)
        ok("the next window finds it", m.until("rig live", 15) and m.until("at tone/vibe |", 3))
        time.sleep(1.5)
        desk.picture("vibe-done")
        ok("nothing went in by itself", "gh " not in said(), said())
        desk.click(*VIBE_INSTALL)
        c.wait("one press merges its PR", lambda: "gh pr merge 7 --squash --delete-branch" in said(), 5)
        c.wait("history has it", lambda: any("Installed: a glassy clean" in f.read_text() for f in c.dir.rglob("meta.json")), 5)
        ok("it was merged once", said().count("gh pr merge") == 1)
        time.sleep(1)
        m.p.terminate()
        m.ends(15)
        for w in c.wrong:
            ok(f"{c.name}: {w}", False)
    finally:
        c.close()


def taken_back(desk):
    """An installed tone, taken back from HISTORY: one click, its PR (stand-ins for git and gh), and
    the rig starts again on what's left."""
    c = life.Case("taken-back")
    plug(c)
    try:
        (c.dir / "repo/.git").mkdir(parents=True)
        for name, text in (("git", GIT), ("gh", GH)):
            program(c, name, text)
        store = c.dir / ".local/state/guitarmood/history"
        e = store / "20260102-030405-000000000-abcd"
        e.mkdir(parents=True)
        (e / "meta.json").write_text(json.dumps({"id": e.name, "t": time.time() - 3600, "kind": "tone", "title": "Installed: a made-up tone", "files": [], "pr": 7, "sha": "0123456789abcdef", "job": ""}))
        said = lambda: (c.dir / "said").read_text() if (c.dir / "said").exists() else ""
        program(c, "gh", "[ -e $LIFE_DIR/refuse ] && { echo made-up trouble >&2; exit 1; }\n" + GH)
        (c.dir / "refuse").touch()
        m = Mood(desk, "taken-back", "open=history", f"history={store}", case=c, made_up=False)
        ok("history opens beside a live rig", m.until("rig live", 15) and m.until("at history |", 3), m.at())
        time.sleep(0.5)
        desk.picture("taken-back")
        ok("nothing happens by itself", said() == "")
        desk.click(*TAKE_BACK)
        c.wait("it asks for a PR", lambda: "git worktree remove" in said(), 8)
        time.sleep(0.6)
        desk.picture("taken-back-refused")
        ok("GitHub refuses: nothing is marked, and the rig plays on", "undone_by" not in (e / "meta.json").read_text() and c.log().count("systemd-run") == 1 and c.plays())
        (c.dir / "refuse").unlink()
        desk.click(*TAKE_BACK)
        c.wait("the revert goes in", lambda: "gh pr merge https://example.com/pull/8 --squash --delete-branch" in said(), 8)
        c.wait("history has it", lambda: "undone_by" in (e / "meta.json").read_text(), 5)
        c.wait("the rig starts again", lambda: c.log().count("systemd-run") == 2, 20)
        time.sleep(0.5)
        ok("and is live, in a window of its own again", m.until("rig live", 15) and m.until("pedal true", 8) and c.plays(), m.at())
        desk.picture("taken-back-done")
        ok("one PR each time, one merge", said().count("gh pr merge") == 1, said())
        m.p.terminate()
        ok("SIGTERM ends it", m.ends(15) != "killed")
        c.gone(5)
        for w in c.wrong:
            ok(f"{c.name}: {w}", False)
    finally:
        c.close()


def made_up_youtube(c):
    """A Take with a Short in the case's home, and a made-up YouTube it's signed in to. -> the Take, the server, what it's asked, what it was asked to do"""
    import urllib.request
    shorts = c.dir / "Music/fcb-rig/shorts"
    take = shorts / "takes/night-song/20260101-100000"
    take.mkdir(parents=True)
    (shorts / "sections").mkdir()
    riff = {"id": "night-song", "name": "Night Song solo", "artist": "Nobody", "song": "Night Song", "record": "/nowhere.flac", "cue": 1.0, "first_note": 2.0, "end": 8.0}
    (shorts / "sections/night-song.json").write_text(json.dumps(riff))
    (take / "take.json").write_text(json.dumps({"take": 1, "section": riff, "keeper": True, "recorded": "2026-01-01 10:00:00"}))
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i", "color=c=red:s=90x160:r=5:d=2", str(take / "short.mp4")], check=True)
    (take / "thumb.jpg").write_bytes(b"made-up picture")
    (c.dir / ".cache/guitarmood").mkdir(parents=True)
    note = c.dir / ".cache/guitarmood/open-next.json"
    note.write_text(json.dumps({"short": str(take)}))
    account = c.dir / "account"
    account.mkdir()
    (account / "token.json").write_text(json.dumps({"token": "made-up-token", "refresh_token": "r", "token_uri": "https://oauth2.googleapis.com/token", "client_id": "x", "client_secret": "y", "expiry": "2099-01-01T00:00:00Z"}))
    (c.dir / "t").write_text("made-up-token")
    server = subprocess.Popen([sys.executable, str(BLOOD / "golden/filming/youtube_fake.py"), str(c.dir / "port"), str(c.dir / "t"), "https://youtube.googleapis.com"])
    c.wait("the made-up YouTube", lambda: (c.dir / "port").exists(), 5)
    base = f"http://127.0.0.1:{(c.dir / 'port').read_text()}"
    ask = lambda path, body=None: json.loads(urllib.request.urlopen(base + path, json.dumps(body).encode() if body is not None else None).read())  # noqa: E731
    busy = [503, {"error": {"errors": [{"reason": "backendError"}]}}]
    slow = [[200, {"items": [{"processingDetails": {"processingStatus": "processing"}}]}]] * 150
    ask("/script", {"upload": [busy], "videos.list": [*slow, [200, {"items": [{"processingDetails": {"processingStatus": "succeeded"}}]}]], "channels.list": [[200, {"items": [{"snippet": {"title": "Made Up"}}]}]]})
    calls = lambda: [x[0] for x in ask("/log")["log"] if x[0] != "channels.list"]  # noqa: E731
    c.env |= {"GUITARMOOD_YOUTUBE": str(account), "GUITARMOOD_YOUTUBE_STAND_IN": base}
    return take, server, ask, calls


def published(desk):
    """A Short from Takes to a made-up YouTube: only after UPLOAD and a yes, private, and it goes on when the window closes."""
    c = life.Case("published")
    plug(c)
    server = None
    try:
        take, server, ask, calls = made_up_youtube(c)
        m = Mood(desk, "published", "open=takes", case=c, made_up=False)
        ok("the Short opens beside a live rig", m.until("rig live", 15) and m.until("/takes |", 3), m.at())
        time.sleep(3)
        desk.picture("publish-1")
        ok("nothing goes up by itself", calls() == [])
        desk.click(*UPLOAD)
        time.sleep(0.8)
        desk.picture("publish-2")
        ok("UPLOAD asks first", calls() == [])
        desk.click(*YES_UPLOAD)
        time.sleep(0.8)
        desk.picture("publish-3")
        c.wait("the yes sends it", lambda: "videos.insert" in calls(), 8)
        m.p.terminate()
        ok("SIGTERM ends the window", m.ends(15) != "killed")
        ok("while YouTube is still busy with it", "thumbnails.set" not in calls(), calls()[-3:])
        c.wait("and it's finished without it", lambda: (take / "youtube.json").exists() and json.loads((take / "youtube.json").read_text()).get("thumbnail") == "set", 20)
        ok("it's private, and went up once", json.loads((take / "youtube.json").read_text())["privacy"] == "private" and calls().count("piece") == 1, calls())
        ok("the sign-in stayed in its header", ask("/log")["wrong"] == [], ask("/log"))
        c.gone(8, "youtube_fake")
        for w in c.wrong:
            ok(f"{c.name}: {w}", False)
    finally:
        if server:
            server.terminate()
            server.wait()
        c.close()


def phone_upload(desk):
    """UPLOAD from a phone: one request sends nothing, the phone's own yes sends that file once, and nobody else's does."""
    c = life.Case("phone-upload")
    plug(c)
    server = None
    try:
        take, server, ask, calls = made_up_youtube(c)
        (c.dir / ".cache/guitarmood/open-next.json").unlink()
        m = Mood(desk, "phone-upload", "open=phone", case=c, made_up=False)
        ok("the phone page opens beside a live rig", m.until("rig live", 15) and m.until("at phone |", 3), m.at())
        time.sleep(0.4)
        desk.click(*PHONE_ON)

        def new_phone(last=""):
            url = c.wait("a code on the screen", lambda: (lambda u: u if u not in ("", last) else "")(scan(desk)), 8) and scan(desk)
            port, code = int(url.split(":")[2].split("/")[0]), "/" + url.split("127.0.0.1")[1].split("/", 1)[1]
            return port, ask_phone(port, code)[0].getheader("Set-Cookie", "").split(";")[0], url
        port, me, url = new_phone()
        time.sleep(0.6)
        _, other, _ = new_phone(url)
        ok("two phones are in", me and other and me != other)

        def act(action, arg="", who=None):
            return json.loads(ask_phone(port, "/api/action?t=paired", who or me, json.dumps({"action": action, "arg": arg}))[1])
        c.wait("the phone lists the Take", lambda: json.loads(ask_phone(port, "/api/state?t=paired", me)[1])["takes"], 8)
        one = json.loads(ask_phone(port, "/api/state?t=paired", me)[1])["takes"][0]["id"]
        c.wait("the sign-in is known", lambda: act("take_upload", one).get("confirm"), 8)
        q = act("take_upload", one)
        ok("the question names the Short, the channel and Private", "confirm" in q and not q["ok"] and q["confirm"]["title"] and "Night Song solo" in q["confirm"]["name"] and q["confirm"]["channel"] == "Made Up" and q["confirm"]["privacy"] == "Private", q)
        q.setdefault("confirm", {"yes": "0"})
        ok("and no folder", str(c.dir) not in json.dumps(q), q)
        for what, said in (("another phone's yes", lambda: act("take_upload_yes", q["confirm"]["yes"], other)), ("the word again, now spent", lambda: act("take_upload_yes", q["confirm"]["yes"])),
                           ("no word", lambda: act("take_upload_yes")), ("a made-up word", lambda: act("take_upload_yes", "0" * 32)), ("the old way past the check", lambda: act("take_upload_anyway", one))):
            got = said()
            ok(f"{what} is refused", not got["ok"] and got["error"] and "confirm" not in got, got)
        q = act("take_upload", one)
        short = take / "short.mp4"
        was, at = short.read_bytes(), short.stat()
        short.write_bytes(was[:-1] + bytes([was[-1] ^ 1]))
        os.utime(short, ns=(at.st_atime_ns, at.st_mtime_ns))  # as long and as old as before: only what's in it changed
        got = act("take_upload_yes", q["confirm"]["yes"])
        ok("a yes for a file that changed since is refused", not got["ok"] and "changed" in got["error"], got)
        r = subprocess.run([str(APP), "youtube", "publish", str(take), "--send", "--only=" + "0" * 64], env=c.env, capture_output=True, text=True)
        ok("and the program that sends looks for itself", r.returncode == 1 and "changed since you said yes" in r.stderr, r)
        short.write_bytes(was)
        q = act("take_upload", one)
        time.sleep(1)
        ok("so far nothing was sent", calls() == [], calls())
        got = []
        twice = [threading.Thread(target=lambda: got.append(act("take_upload_yes", q["confirm"]["yes"]))) for _ in range(2)]
        for t in twice:
            t.start()
        for t in twice:
            t.join(10)
        ok("two presses at once: one yes", sorted(x["ok"] for x in got) == [False, True], got)
        c.wait("it's sent", lambda: "videos.insert" in calls(), 8)
        q = act("take_upload", one)
        if "confirm" in q:  # still going up: even a new yes adds nothing
            act("take_upload_yes", q["confirm"]["yes"])
        c.wait("and finished", lambda: (take / "youtube.json").exists() and json.loads((take / "youtube.json").read_text()).get("thumbnail") == "set", 20)
        ok("private, and up once", json.loads((take / "youtube.json").read_text())["privacy"] == "private" and calls().count("piece") == 1 and calls().count("videos.insert") == 2, calls()[:9])  # the first was told to come back: the server is busy once
        got = act("take_upload", one)
        ok("one that's up isn't asked about again", "confirm" not in got and "Already uploaded" in got["error"], got)
        m.p.terminate()
        ok("SIGTERM ends the window", m.ends(15) != "killed")
        c.gone(8, "youtube_fake")
        for w in c.wrong:
            ok(f"{c.name}: {w}", False)
    finally:
        if server:
            server.terminate()
            server.wait()
        c.close()


UPLOAD, YES_UPLOAD = (135, 632), (463, 547)


class Tone3000(http.server.BaseHTTPRequestHandler):
    """TONE3000's sign-in, made up, on this laptop: pending twice, then yes. It looks for the secrets in every program's arguments."""
    KEY, DEVICE, TOKEN = "made-up-key-12345", "made-up-device-1", "made-up-access-1"
    asked, seen = [], []

    def log_message(self, *_):
        pass

    def do_POST(self):
        cls = type(self)
        body = self.rfile.read(int(self.headers.get("content-length") or 0)).decode()
        for f in Path("/proc").glob("[0-9]*/cmdline"):
            try:
                words = f.read_bytes().decode(errors="replace")
            except OSError:
                continue
            cls.seen += [x for x in (cls.KEY, cls.DEVICE, cls.TOKEN) if x in words]
        cls.asked.append((self.path, body))
        n = sum(p.endswith("/token") for p, _ in cls.asked)
        if self.path.endswith("/device_authorization"):
            code, out = (200, {"device_code": cls.DEVICE, "user_code": "ABCD-1234", "verification_uri": "https://example.com/device", "expires_in": 60, "interval": 1}) \
                if f"client_id={cls.KEY}" in body else (400, {"error": "invalid_client"})
        else:
            code, out = (400, {"error": "authorization_pending"}) if n < 3 else (200, {"access_token": cls.TOKEN, "refresh_token": "made-up-refresh-1", "expires_in": 3600})
        out = json.dumps(out).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


def connect(desk):
    """Vibe's Connect against a TONE3000 on this laptop, with a stand-in for the browser: a wrong key, then the right one."""
    c = life.Case("connect")
    plug(c)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Tone3000)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    auth = c.dir / "sign-in/tone3000.json"
    c.env |= {"TONE3000_STAND_IN": f"http://127.0.0.1:{server.server_address[1]}", "TONE3000_AUTH": str(auth)}
    program(c, "xdg-open", 'echo "$*" >>"$LIFE_DIR/opened"\n')
    try:
        m = Mood(desk, "connect", "open=vibe", case=c, made_up=False)
        ok("Vibe opens", m.until("rig live", 15) and m.until("at tone/vibe |", 3), m.at())
        time.sleep(0.6)
        ok("nobody was asked anything yet", Tone3000.asked == [])

        def put(key):
            desk.click(*KEY_FIELD)
            time.sleep(0.2)
            desk.key("ctrl", "a")
            subprocess.run(["wtype", "-s", "80", "-d", "15", key], env=desk.env, check=True)
            time.sleep(0.3)
            desk.click(*CONNECT)
        put("not-the-right-key")
        c.wait("a wrong key is asked about", lambda: len(Tone3000.asked) == 1, 6)
        time.sleep(0.5)
        desk.picture("connect-refused")
        ok("it opens no page, and keeps nothing", not (c.dir / "opened").exists() and not auth.exists())
        put(Tone3000.KEY)
        c.wait("the page opens in the browser", lambda: (c.dir / "opened").exists(), 6)
        ok("at the address it gave", (c.dir / "opened").read_text() == "https://example.com/device\n")
        time.sleep(0.4)
        desk.picture("connect-code")
        c.wait("the sign-in is kept", auth.exists, 10)
        ok("for its owner alone", auth.stat().st_mode & 0o777 == 0o600 and json.loads(auth.read_text())["access_token"] == Tone3000.TOKEN)
        time.sleep(0.5)
        desk.picture("connect-in")
        ok("it asked until the code was typed, and no more", [p.rsplit("/", 1)[1] for p, _ in Tone3000.asked] == ["device_authorization"] * 2 + ["token"] * 3, str(len(Tone3000.asked)))
        ok("no program had the key or a secret in its arguments", Tone3000.seen == [])
        words = m.log.read_text() + c.log()
        ok("nor has a log", not any(x in words for x in (Tone3000.KEY, Tone3000.DEVICE, Tone3000.TOKEN)))
        m.p.terminate()
        ok("SIGTERM ends it", m.ends(15) != "killed")
        c.gone(5)
        for w in c.wrong:
            ok(f"{c.name}: {w}", False)
    finally:
        server.shutdown()
        c.close()


def repair(desk):
    """The app without Film's helper: the page says what doesn't work, and one press builds it, here with a stand-in for blood/build-app."""
    global APP
    real, d = APP, SCRATCH / "bare"
    (d / "repo/blood").mkdir(parents=True)
    shutil.copy2(real, d / "guitarmood")
    f = d / "repo/blood/build-app"
    f.write_text(f'#!/bin/sh\necho "$*" >>"{d}/asked"\nsleep 1\n[ -e "{d}/broken" ] && {{ echo "error: x" >&2; exit 1; }}\ncp "{real}-film" "$1-film"\n')
    f.chmod(0o755)
    (d / "broken").touch()
    APP = d / "guitarmood"
    try:
        m = Mood(desk, "repair", "open=film", f"repo={d / 'repo'}", made_up=False)
        ok("Film opens", m.until("at film |", 6), m.at())
        time.sleep(0.5)
        desk.picture("repair")
        ok("and nothing asks the owner to build", "build" not in m.at(), m.at())
        desk.click(*REPAIR)
        time.sleep(0.4)
        desk.picture("repair-busy")
        time.sleep(1.4)
        desk.picture("repair-failed")
        (d / "broken").unlink()
        desk.click(*REPAIR)
        time.sleep(2.2)
        desk.picture("repair-done")
        ok("two presses, two builds of this app's helper alone", (d / "asked").read_text() == f"{APP} film\n" * 2)
        ok("the helper is there", (d / "guitarmood-film").exists())
        m.p.terminate()
        ok("SIGTERM ends it", m.ends(15) != "killed")
    finally:
        APP = real


def repair_real(desk):
    """Repair as the owner would press it: the real blood/build-app, in a scratch HOME with an empty cache. Only by name: it takes minutes."""
    global APP
    real, d = APP, SCRATCH / "real-repair"
    d.mkdir()
    shutil.copy2(real, d / "guitarmood")
    (SCRATCH / "home/.local").mkdir(parents=True, exist_ok=True)
    (SCRATCH / "home/.local/opt").symlink_to(Path.home() / ".local/opt")  # the compiler, only read
    APP = d / "guitarmood"
    try:
        m = Mood(desk, "repair-real", "open=film", f"repo={BLOOD.parent}", made_up=False)
        ok("Film opens", m.until("at film |", 6), m.at())
        time.sleep(0.5)
        desk.click(*REPAIR)
        began = time.monotonic()
        while time.monotonic() - began < 380 and not (d / "guitarmood-film").exists():
            time.sleep(0.5)
        print(f"the repair took {time.monotonic() - began:.0f} s")
        time.sleep(3)
        desk.picture("repair-real")
        ok("the helper is there", (d / "guitarmood-film").exists(), str(list(d.iterdir())))
        r = subprocess.run([str(d / "guitarmood-film"), f"home:{SCRATCH}/home", "sections"], capture_output=True, text=True, timeout=20)
        ok("and it answers", "sections" in r.stdout, r.stdout[:200] + r.stderr[:200])
        ok("nothing else was built", sorted(x.name for x in d.iterdir()) == ["guitarmood", "guitarmood-film"], str(list(d.iterdir())))
        m.p.terminate()
        ok("SIGTERM ends it", m.ends(15) != "killed")
    finally:
        APP = real


def library(c):
    """A made-up song with two Sections in the case's home, Practice on the second. -> its id"""
    wav = c.dir / "in.flac"
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=196:duration=30,volume='0.2+0.8*mod(t,1)':eval=frame", "-metadata",
                    "title=Made-up Song", "-metadata", "artist=Nobody", str(wav)], check=True)

    def ask(do, **more):
        r = subprocess.run([str(APP), "songs", "one", str(BLOOD.parent), json.dumps({"do": do, **more})], env=c.env | {"SHORTS_NO_WORKER": "1"}, capture_output=True, text=True, check=True)
        r = json.loads(r.stdout)
        assert not r["error"], r
        return r

    song = ask("add", path=str(wav))["song"]["id"]
    for name, first, end in (("Intro", 2.0, 8.0), ("Riff", 12.0, 20.0)):
        last = ask("save", song=song, edit={"id": "", "name": name, "cue": first - 1, "first_note": first, "end": end, "remove": "guitar", "bpm": 120})["section"]["id"]
    ask("practice", section=last)
    return last


def section(desk):
    """The Section editor on a made-up song: it opens on Practice's Section, and a moved marker is in the file once it's saved."""
    c = life.Case("section")
    plug(c)
    try:
        last = library(c)
        file = next(f for f in c.dir.rglob(f"sections/{last}.json"))
        before = json.loads(file.read_text())
        m = Mood(desk, "section", "open=section", case=c, made_up=False)
        ok("the Section editor opens beside a live rig", m.until("rig live", 15) and m.until("at section |", 3), m.at())
        time.sleep(2.5)
        desk.picture("section-live")
        desk.click(*SECTION_LATER)
        time.sleep(0.2)
        ok("a marker that moved isn't saved yet", json.loads(file.read_text()) == before)
        desk.click(*SECTION_SAVE)
        c.wait("Save writes it", lambda: json.loads(file.read_text()) != before, 5)
        after = json.loads(file.read_text())
        ok("the end is 0.1 s later, and nothing else moved", abs(after["end"] - before["end"] - 0.1) < 0.002 and after["name"] == "Riff" and after["cue"] == before["cue"], f"{before} {after}")
        time.sleep(0.3)
        desk.picture("section-saved")
        ok("no pitch moved", " pitch " not in c.log())
        m.p.terminate()
        ok("SIGTERM ends it", m.ends(15) != "killed")
        c.gone(5)
        for w in c.wrong:
            ok(f"{c.name}: {w}", False)
    finally:
        c.close()


SAVE_PRACTICE, START_RIG = (300, 1369), (129, 173)


def rig_off(desk):
    """Save and practice while the rig is off: the Section is Practice's, its page says why nothing plays, and "Start the rig" there starts it."""
    c = life.Case("rig-off")
    plug(c)
    try:
        last = library(c)
        file = next(f for f in c.dir.rglob("shorts/section.json") if f.is_file())
        file.unlink()
        fault = c.dir / "faults"
        fault.mkdir(exist_ok=True)
        (fault / "rigd-fails").touch()
        desk.tell("output", "HEADLESS-1", "resolution", "1200x1700")
        m = Mood(desk, "rig-off", "open=studio", "look=forge", case=c, made_up=False)
        ok("the rig didn't start", m.until("rig error", 25), m.at())
        time.sleep(2)
        click = lambda x, y: desk.click(x, round(y * 700 / 1700))
        click(400, 153)  # the banner's Hide
        time.sleep(0.4)
        click(800, 560)  # the Section's row
        time.sleep(1)
        desk.picture("rig-off-studio")
        click(*SAVE_PRACTICE)
        c.wait("Save and practice makes it Practice's Section with the rig off", file.exists, 5)
        ok("and opens the practice stage", m.until("at learn stage |", 3), m.at())
        time.sleep(1.5)
        desk.picture("rig-off-stage")
        seen = len(c.log())
        click(*START_RIG)
        ok("Start the rig starts it", m.until("rig live", 25), m.at())
        ok("the host was started once more", c.log()[seen:].count("systemd-run --user") == 1, c.log()[seen:])
        time.sleep(1.5)
        desk.picture("rig-off-started")
        m.p.poll() is None and m.p.terminate()
        c.gone(15)
        for w in c.wrong:
            ok(f"{c.name}: {w}", False)
    finally:
        desk.tell("output", "HEADLESS-1", "resolution", "1200x700")
        c.close()


LIVE = ["", "learn", "learn-stage", "plan", "metronome", "studio", "notes", "section", "film", "takes", "pipeline", "cameras", "gig", "games", "tone", "gear", "vibe",
        "guitars", "fcb", "search", "pitch", "setlist", "drops", "phone", "keys", "band", "history", "doctor", "setup"]


def sheet(desk):
    """Every live screen as the window draws it, a picture each, beside the stand-in rig and a made-up song: `only sheet`, or `only sheet_forge`."""
    look = "forge" if MODE[-1:] == ["sheet_forge"] else "plain"
    c = life.Case("sheet")
    plug(c)
    try:
        library(c)
        for name in LIVE:
            m = Mood(desk, f"sheet-{name}", f"open={name or 'play'}", f"look={look}", case=c, made_up=False)
            ok(f"{name or 'play'} opens beside a live rig", m.until("rig live", 15), m.at())
            time.sleep(1.6)
            desk.picture(f"sheet-{look}-{name or 'play'}")
            m.p.terminate()
            ok(f"{name or 'play'} ends", m.ends(15) != "killed")
    finally:
        c.close()


sheet_forge = sheet


def full(desk):
    """Every live screen with a life in it, wide and narrow: full.py. `only full [PLACE...]` or `only full_forge`."""
    sys.modules["window"] = sys.modules["__main__"]  # one count of the checks
    import full as f
    f.full(desk)


full_forge = full


def clicks(desk):
    """The board's switches clicked, beside the same presses on the pedal: the rig hears the same, once each."""
    c = life.Case("clicks")
    heard = c.dir / "heard"
    try:
        m = Mood(desk, "clicks", case=c)
        ok("the rig is live", m.until("rig live", 15) and m.until("pedal true", 8), m.at())
        ok("a press reaches the rig", c.plays())
        time.sleep(1.8)  # the whammy's stage has been put at rest

        def hears(act):
            n = heard.stat().st_size
            act()
            time.sleep(0.2)
            return heard.read_bytes()[n:].decode().split("\n")[:-1]

        def pedal(bank, sw):
            c.client.event_output(ProgramChangeEvent(channel=15, value=bank * 10 + sw - 1) if sw <= 5 else ControlChangeEvent(channel=15, param=96 + sw, value=bank), port=c.port)
            c.client.drain_output()
        table = {(b, s) for b, s, ev in json.loads((BLOOD / "golden/router/layout.json").read_text())["layout"] if ev}
        desk.picture("clicks-board")
        for way in CLICKS:
            wrong_here, n = [], 0
            for bank in range(1, 8):
                pedal(bank, 1)
                time.sleep(0.25)
                for sw in (6, 7, 7, 8, 9, 3, 2, 10):
                    if (bank, sw) not in table:
                        continue
                    pedal(bank, 1)
                    time.sleep(0.15)
                    want = hears(lambda: pedal(bank, sw))
                    if sw == 10:  # out of the tuner, back to the board
                        pedal(bank, 10)
                        time.sleep(0.3)
                    pedal(bank, 1)
                    time.sleep(0.15)
                    got = hears(lambda: way[1](desk, sw))
                    n += 1
                    if want != got or not want:
                        wrong_here.append((bank, sw, want, got))
                    if sw == 10:  # out of the tuner again
                        pedal(bank, 10)
                        time.sleep(0.2)
            ok(f"{n} switches {way[0]} are the pedal's", n > 30 and not wrong_here, (len(wrong_here), wrong_here[:3]))
        # another bank, only looked at, plays nothing; a switch in it plays
        pedal(1, 1)
        time.sleep(0.3)
        ok("another bank plays nothing", hears(lambda: desk.key("Up")) == [] and m.until("bank 2 |", 2), m.at())
        want = hears(lambda: pedal(2, 1))
        pedal(1, 1)
        time.sleep(0.3)
        desk.key("Up")
        m.until("bank 2 |", 2)
        ok("its switch plays from it", hears(lambda: foot(desk, 1)) == want and m.until("bank 2 | plays ", 2), m.at())
        m.p.send_signal(signal.SIGTERM)
        ok("SIGTERM ends it", m.ends(12) == 0)
        for w in c.wrong:
            ok(f"{c.name}: {w}", False)
    finally:
        c.close()


def chain(desk):
    """The board's chain of gear slides sideways under a touchpad and a wheel, and nothing else happens: no knob turns, nothing opens."""
    row = "24,264 822x146"  # the chain at 1200x700

    def seen(*hand):
        if hand:
            desk.hand(*hand)
        desk.hand("swipe", 600, 200, 0, 0)  # out of the way: what's under the pointer looks brighter
        time.sleep(0.35)
        return desk.pixels(row)
    m = Mood(desk, "chain", "look=forge")
    ok("the board opens", m.until("at play |"), m.at())
    time.sleep(0.8)
    x, y = 300, 340
    start, at = seen(), m.at()
    desk.picture("chain-start")
    ok("a swipe back at the start does nothing", seen("swipe", x, y, -200, 0) == start)
    ok("two fingers sideways slide it", seen("swipe", x, y, 150, 6) != start)
    desk.picture("chain-swiped")
    ok("and back, to the point", seen("swipe", x, y, -150, 0) == start)
    ok("a tilted wheel slides it", seen("tilt", x, y, 15) != start)
    ok("and back", seen("tilt", x, y, -15) == start)
    ok("a plain wheel slides it", seen("wheel", x, y, 15) != start)
    ok("and back", seen("wheel", x, y, -15) == start)
    held = subprocess.Popen(["wtype", "-M", "shift", "-s", "900", "-m", "shift"], env=desk.env)
    time.sleep(0.3)
    ok("Shift and a wheel slide it", seen("wheel", x, y, 15) != start)
    held.wait(5)
    ok("and back, without it", seen("wheel", x, y, -15) == start)
    end = seen("swipe", x, y, 4000, 0)
    desk.picture("chain-end")
    ok("it stops at its end", end != start and seen("swipe", x, y, 300, 0) == end)
    ok("sideways over the setlist moves nothing", seen("swipe", 1050, 200, -300, 0) == end)
    ok("nothing opened, and nothing was said", m.at() == at, m.at())
    m.p.terminate()
    ok("it ends", m.ends(5) != "killed")


def foot(desk, sw):
    """The middle of a switch on the drawn board."""
    desk.click((98, 270, 442, 615, 787)[(sw - 1) % 5], 632 if sw <= 5 else 513)


CLICKS = [("clicked", foot)]


def covers(desk):
    """Made-up pictures in the covers' folder: the board shows the one of what plays, and the setlist a bank's. Nothing is fetched."""
    import re as rx
    c = life.Case("covers")
    try:
        folder = c.dir / ".config/guitarmood/covers"
        folder.mkdir(parents=True)
        albums = {k: v for k, v in json.loads((BLOOD.parent / "rigs/albums/index.json").read_text()).items() if not k.startswith("_")}
        slug = lambda r: rx.sub(r"[^a-z0-9]+", "-", f"{r['artist']} {r['album']}".lower()).strip("-")
        name = "Van Halen I Brown"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=0xff00ff:s=500x480", "-frames:v", "1", str(folder / f"{slug(albums[name])}.png")], check=True)
        other = next(slug(r) for r in albums.values() if slug(r) != slug(albums[name]))
        (folder / f"{other}.jpg").write_text("not a picture")
        pink = lambda: (lambda px: sum(px[i] > 200 and px[i + 1] < 60 and px[i + 2] > 200 for i in range(0, len(px) - 2, 3)))(desk.pixels("0,0 1200x700"))
        m = Mood(desk, "covers", case=c)
        ok("the rig is live", m.until("rig live", 15) and m.until("pedal true", 8), m.at())
        time.sleep(1.5)
        layout = json.loads((BLOOD / "golden/router/layout.json").read_text())["layout"]
        pcs = {x["pc"]: x.get("cover") for x in json.loads((BLOOD / "golden/applogic/view.json").read_text())["board"]["presets"]}
        at = lambda good: next((b, s) for b, s, ev in layout if s <= 5 and any(e[:2] == ["pc", 0] and good(pcs.get(e[2])) for e in ev))
        press = lambda at: (c.client.event_output(ProgramChangeEvent(channel=15, value=at[0] * 10 + at[1] - 1), port=c.port), c.client.drain_output(), time.sleep(1.2))
        press(at(lambda x: x not in (None, f"cover:{name}")))
        desk.picture("cover-none")
        bare = pink()
        press(at(lambda x: x == f"cover:{name}"))
        desk.picture("cover")
        ok("the board shows the record's cover", pink() > bare + 5000, (bare, pink()))
        press((at(lambda x: x == f"cover:{name}")[0], 6))
        ok("and keeps it at the next press", pink() > bare + 5000, pink())
        desk.key("l")
        m.until("at setlist |", 2)
        time.sleep(0.8)
        desk.picture("cover-setlist")
        ok("the setlist has it at its bank", 1000 < pink() < 4000, pink())
        ok("no picture is no harm", m.p.poll() is None)
        m.p.send_signal(signal.SIGTERM)
        ok("SIGTERM ends it", m.ends(12) == 0)
        for w in c.wrong:
            ok(f"{c.name}: {w}", False)
    finally:
        c.close()


def cover_comes(desk):
    """A cover that isn't here comes from a made-up site while the window is open; the ones that don't come change nothing."""
    from covers_fake import Sites
    c = life.Case("cover-comes")
    sites = None
    try:
        albums = json.loads((BLOOD.parent / "rigs/albums/index.json").read_text())
        name = "Van Halen I Brown"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=0xff00ff:s=500x480,noise=alls=9", "-frames:v", "1", str(c.dir / "pink.png")], check=True)
        sites = Sites({albums[name]["album"]: (c.dir / "pink.png").read_bytes(), "": "no art"})
        sites.year = lambda album: next(str(r["year"]) for r in albums.values() if isinstance(r, dict) and r["album"] == album)
        c.env |= {"GUITARMOOD_COVERS_STAND_IN": sites.base}
        pink = lambda: (lambda px: sum(px[i] > 200 and px[i + 1] < 60 and px[i + 2] > 200 for i in range(0, len(px) - 2, 3)))(desk.pixels("0,0 1200x700"))
        m = Mood(desk, "cover-comes", case=c)
        ok("the rig is live", m.until("rig live", 15) and m.until("pedal true", 8), m.at())
        layout = json.loads((BLOOD / "golden/router/layout.json").read_text())["layout"]
        pcs = {x["pc"]: x.get("cover") for x in json.loads((BLOOD / "golden/applogic/view.json").read_text())["board"]["presets"]}
        b, s = next((b, s) for b, s, ev in layout if s <= 5 and any(e[:2] == ["pc", 0] and pcs.get(e[2]) == f"cover:{name}" for e in ev))
        c.client.event_output(ProgramChangeEvent(channel=15, value=b * 10 + s - 1), port=c.port)
        c.client.drain_output()
        folder = c.dir / ".config/guitarmood/covers"
        c.wait("the cover comes", lambda: folder.exists() and len(list(folder.glob("*.png"))) == 1, 20)
        c.wait("and is on the board", lambda: pink() > 5000, 25)
        desk.picture("cover-comes")
        ok("no part of one is left", [p.suffix for p in folder.iterdir() if p.is_file()] == [".png"])
        ok("each search went out once", len({a[0] for a in sites.asked}) == len(sites.asked), len(sites.asked))
        m.p.send_signal(signal.SIGTERM)
        ok("SIGTERM ends it", m.ends(12) == 0)
        for w in c.wrong:
            ok(f"{c.name}: {w}", False)
    finally:
        if sites:
            sites.close()
        c.close()


def pedal_guide(desk):
    """The FCB1010's setup, to a stand-in pedal on a port made here: nothing goes out before the yes, then the whole map to that port alone."""
    from alsa_midi import PortCaps as Caps
    from alsa_midi import SysExEvent
    c = life.Case("pedal-guide")
    plug(c)
    try:
        ear = c.client.create_port("in", Caps.WRITE | Caps.SUBS_WRITE)
        got = bytearray()

        def came():
            while c.client.event_input_pending(True):
                e = c.client.event_input()
                if isinstance(e, SysExEvent):
                    got.extend(e.data)
            return len(got)
        m = Mood(desk, "pedal-guide", "open=fcb", case=c, made_up=False)
        ok("the setup opens beside a live rig", m.until("rig live", 15) and m.until("/fcb |", 3), m.at())
        time.sleep(1.2)
        desk.picture("pedal-1")
        for i, at in enumerate(PEDAL_CLICKS):
            desk.click(*at)
            time.sleep(0.7)
            desk.picture(f"pedal-{i + 2}")
            if i < len(PEDAL_CLICKS) - 1:
                ok(f"click {i + 1} sends nothing", came() == 0, came())
        c.wait("the yes sends the map", lambda: came() >= 2352, 6)
        want = subprocess.run([str(APP), "rig", "syx", str(c.dir / "map.syx")], env=c.env, capture_output=True, text=True)
        ok("it's the universal address map, once", want.returncode == 0 and bytes(got) == (c.dir / "map.syx").read_bytes(), (len(got), want.stderr))
        time.sleep(1.5)
        desk.picture("pedal-sent")
        for at in PEDAL_TO_TEST:
            desk.click(*at)
            time.sleep(0.8)
        desk.picture("pedal-test")
        c.wait("the test listens", lambda: any("monitor" in x for x in life.ours(c.dir).values()), 5)
        for sw in range(5):
            c.client.event_output(ProgramChangeEvent(channel=15, value=sw), port=c.port)
            c.client.event_output(ControlChangeEvent(channel=15, param=102 + sw, value=0), port=c.port)
        c.client.event_output(ProgramChangeEvent(channel=15, value=10), port=c.port)
        for cc in (7, 27):
            for v in (0, 127):
                c.client.event_output(ControlChangeEvent(channel=0, param=cc, value=v), port=c.port)
        c.client.drain_output()
        time.sleep(1)
        desk.picture("pedal-tested")
        desk.click(*PEDAL_FINISH)
        done = c.dir / ".config/guitarmood/fcb-setup.json"
        c.wait("the test passes and it's kept", lambda: done.exists() and json.loads(done.read_text())["how"] == "guide" and "Life pedal" in done.read_text(), 5)
        c.wait("and it listens no more", lambda: not any("monitor" in x for x in life.ours(c.dir).values()), 5)
        ok("nothing more was sent", came() == 2352, came())
        m.p.terminate()
        ok("SIGTERM ends it", m.ends(15) != "killed")
        c.gone(5)
        for w in c.wrong:
            ok(f"{c.name}: {w}", False)
    finally:
        c.close()


# the pedal's port, Next, Send the layout…, Send it to …; then It's saved, Done; then Finish
PEDAL_CLICKS, PEDAL_TO_TEST, PEDAL_FINISH = [(200, 497), (90, 632), (120, 632), (300, 632)], [(100, 632), (80, 632)], (90, 632)


WATCH_IT = (667, 488)


def paying(desk):
    """Progress out of a made-up pass log, a pass that comes while it's open, a song's own cover, and its video in a stand-in for the browser."""
    import datetime
    import gig_world
    c = life.Case("paying")
    plug(c)
    try:
        gig_world.make(c.dir, str(APP), BLOOD.parent)
        shorts, records = c.dir / "Music/fcb-rig/shorts", c.dir / "Projects/shorts/records"
        song = records / "made-alpha.flac"
        art = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(song), "-f", "lavfi", "-i", "color=c=0xff00ff:s=400x400,noise=alls=9", "-frames:v", "1", "-map", "0:a", "-map", "1:v",
                              "-c:a", "copy", "-c:v", "mjpeg", "-disposition:v", "attached_pic", str(c.dir / "with.flac")], capture_output=True, text=True)
        ok("the made-up song has a picture", art.returncode == 0, art.stderr)
        (c.dir / "with.flac").rename(song)
        riff = {"name": "Alpha riff", "record": str(song), "cue": 1.0, "first_note": 2.0, "end": 8.0}
        (shorts / "sections/alpha-riff.json").write_text(json.dumps(riff | {"id": "alpha-riff"}))
        (shorts / "section.json").write_text(json.dumps(riff))
        day = datetime.datetime.now().replace(hour=0, minute=1)
        row = lambda n, score: json.dumps({"t": (day + datetime.timedelta(seconds=n)).isoformat(timespec="seconds"), "section": "alpha-riff", "name": "Alpha riff", "key": f"{song}|1.000|8.000", "speed": 0.8,
                                           "loop": None, "score": score, "clean": score > 90, "rule": 3, "seconds": 9.0, "timing": {"within_25ms": 0.7}, "pitch_ok": 0.95}) + "\n"
        log = shorts / "practice-log.jsonl"
        log.write_text("".join(row(n, 80 + n) for n in range(12)))
        before = log.read_bytes()
        take = shorts / "takes/alpha-riff/20260101-100000"
        take.mkdir(parents=True)
        (take / "take.json").write_text(json.dumps({"section": riff | {"id": "alpha-riff"}, "keeper": True, "recorded": "2026-01-01 10:00:00"}))
        (take / "short.mp4").write_bytes(b"0")
        (take / "youtube.json").write_text(json.dumps({"url": "https://youtube.com/shorts/made-up", "privacy": "public"}))
        m = Mood(desk, "paying", "open=progress", case=c, made_up=False)
        ok("Progress opens beside a live rig", m.until("rig live", 15) and m.until("/progress |", 3), m.at())
        time.sleep(1.5)
        desk.picture("progress-live")
        ok("it has the passes", m.p.poll() is None and "Reading" not in m.at() and "can't" not in m.at(), m.at())
        one = desk.pixels("0,0 1200x700")
        with log.open("a") as f:
            f.write(row(13, 97))
        time.sleep(3.0)
        ok("a new pass shows up by itself", desk.pixels("0,0 1200x700") != one)
        desk.picture("progress-more")
        ok("reading changes nothing", log.read_bytes().startswith(before) and not (shorts / "practice-rescore.jsonl").exists())
        desk.key("Escape")
        desk.key("i")
        m.until("/pipeline |", 3)
        time.sleep(3.5)
        desk.picture("songs-cover")
        px = desk.pixels("0,0 1200x700")
        ok("the song's own cover shows", sum(px[i] > 200 and px[i + 1] < 70 and px[i + 2] > 200 for i in range(0, len(px) - 2, 3)) > 1500)
        ok("and is kept as Python keeps it", len(list((c.dir / ".config/guitarmood/covers/songs").glob("made-alpha-*.jpg"))) == 1 and len(list((c.dir / ".config/guitarmood/covers/songs").glob("*.none"))) == 2)
        opened = c.dir / "opened"
        ok("no browser by itself", not opened.exists())
        desk.click(*WATCH_IT)
        c.wait("the video's address goes to the browser", lambda: opened.exists() and opened.read_text() == "https://youtube.com/shorts/made-up\n", 3)
        m.p.terminate()
        ok("SIGTERM ends it", m.ends(15) != "killed")
        c.gone(5)
        for w in c.wrong:
            ok(f"{c.name}: {w}", False)
    finally:
        c.close()


def star(repo):
    rows = list(csv.reader((repo / "rigs/tone.csv").read_text().splitlines()))
    return next(r for r in rows if r and r[0] == "*")[rows[0].index("pitch_st")]


def pitch_button(desk):
    """The bar's Pitch button in the real window, shifted and not, on a wide and a narrow one: from every place one click opens its page, and
    neither the rig nor the sheet hears of it."""
    places = [(("ctrl", "1"), "at play |"), (("ctrl", "2"), "at learn"), (("ctrl", "3"), "at film"), (("ctrl", "4"), "at tone |"), (("ctrl", "5"), "at gig |"), (("g",), "at guitars |"),
              (("h",), "at history |"), (("d",), "at doctor |"), (("slash",), "at find |"), (("l",), "at setlist |")]
    try:
        for st in (0, -4):
            c = life.Case(f"pitch-button{st}")
            plug(c)
            try:
                repo = files.repo(c.dir)
                files.build(APP, c.dir, repo)
                files.tune(APP, c.dir, repo, st)
                sheet = (repo / "rigs/tone.csv").read_bytes()
                m = Mood(desk, f"pitch-button{st}", case=c, made_up=False, repo=repo)
                ok(f"{st}: the rig is live", m.until("rig live", 15) and m.until("pedal true", 8), m.at())
                for wide in (1200, 600):
                    desk.tell("output", "HEADLESS-1", "resolution", f"{wide}x700")
                    time.sleep(0.8)
                    for keys, where in places:
                        desk.key(*keys)
                        ok(f"{st}, {wide}: {' '.join(keys)}", m.until(where, 4), m.at())
                        if where == "at play |":
                            time.sleep(0.3)
                            desk.picture(f"pitch-button{st}-{wide}")
                        desk.click(PITCH[wide] * 1200 // wide, 18)  # the pointer is made for 1200
                        ok(f"{st}, {wide}, {where}: a click opens Pitch shift", m.until("at pitch |", 4), m.at())
                        if where == "at play |":
                            time.sleep(0.3)
                            desk.picture(f"pitch-page{st}-{wide}")
                        desk.key("Escape")
                        ok(f"{st}, {wide}: Escape closes it", m.until("at ", 1) and "at pitch |" not in m.at() or time.sleep(0.3) or "at pitch |" not in m.at(), m.at())
                ok(f"{st}: looking moved nothing", " pitch " not in c.log() and (repo / "rigs/tone.csv").read_bytes() == sheet and json.loads((c.dir / "state.json").read_text())["pitch"] == st)
                m.p.terminate()
                ok(f"{st}: SIGTERM ends it", m.ends(12) != "killed")
            finally:
                c.close()
    finally:
        desk.tell("output", "HEADLESS-1", "resolution", "1200x700")


def pitch(desk):
    """The owner's pitch shift, live: the stand-in rig's MIDI port hears it, then a scratch tone.csv and made-up presets have it. A
    preset change leaves it, and the next start comes up there."""
    c = life.Case("pitch")
    plug(c)
    try:
        repo = files.repo(c.dir)
        files.build(APP, c.dir, repo)
        whole = {f: f.read_bytes() for f in (BLOOD.parent / "rigs").rglob("*") if f.is_file()}

        def heard():
            return [x.split()[-1] for x in c.log().splitlines() if " pitch " in x]

        def at_rig():
            return json.loads((c.dir / "state.json").read_text())["pitch"]
        m = Mood(desk, "pitch", "open=pitch", case=c, made_up=False, repo=repo)
        ok("the pitch shift opens", m.until("at pitch |") and m.until("rig live", 15) and m.until("pedal true", 8), m.at())
        c.plays()
        desk.picture("pitch-none")
        for _ in range(2):
            desk.key("bracketleft")
        ok("two presses are one retune", m.until("says Down 2 semitones", 6) and heard() == ["-2"], f"{m.at()} {heard()}")
        ok("and the sheet has it", star(repo) == "-2", star(repo))
        desk.picture("pitch-down")
        c.client.event_output(ProgramChangeEvent(channel=0, value=9), port=c.port)
        c.client.drain_output()
        ok("a preset change reaches the rig", c.wait("the preset", lambda: "preset 9" in c.log(), 5))
        desk.key("Escape")
        m.until("at play |")
        for k in ("Up", "l", "g"):
            desk.key(k)
        time.sleep(0.5)
        ok("the pitch stays", at_rig() == -2 and heard() == ["-2"] and star(repo) == "-2")
        m.p.terminate()
        ok("SIGTERM ends it", m.ends(12) != "killed")
        c.wait("the rig is down", lambda: not left(c), 5)
        m = Mood(desk, "pitch-again", "open=pitch", case=c, made_up=False, repo=repo)
        ok("the next start is live", m.until("rig live", 15) and m.until("pedal true", 8), m.at())
        ok("at the same pitch", at_rig() == -2)
        time.sleep(0.4)
        desk.picture("pitch-again")
        desk.key("bracketright")
        ok("and a press counts from there", m.until("says Down 1 semitone", 6) and star(repo) == "-1", m.at())
        (c.dir / "faults/deaf").touch()
        desk.key("bracketright")
        ok("a rig that doesn't take it: the page says so", m.until("the rig didn't take it", 8), m.at())
        desk.picture("pitch-deaf")
        m.p.terminate()
        ok("SIGTERM ends that too", m.ends(12) != "killed")
        c.gone(5)
        ok("the repo's own rigs/ are untouched", whole == {f: f.read_bytes() for f in (BLOOD.parent / "rigs").rglob("*") if f.is_file()})
        for w in c.wrong:
            ok(f"{c.name}: {w}", False)
    finally:
        c.close()


def guitar(desk):
    """A guitar calibrated live: its sound is a made-up take from a stand-in recorder, and the match reaches the stand-in rig."""
    c = life.Case("guitar")
    plug(c)
    try:
        repo = files.repo(c.dir)
        (c.dir / "take.f32").write_bytes(files.take([35, 40, 45, 50, 55, 59, 64] * 3, 0.08, 0.6))
        (c.dir / "hush.f32").write_bytes(files.take([64] * 4, 0.0, 1.0))
        # the first listening hears the take, the second the muted strings
        (c.dir / "recorder").write_text(f"#!/bin/sh\nif [ -e {c.dir}/heard ]; then cat {c.dir}/hush.f32; else touch {c.dir}/heard; cat {c.dir}/take.f32; fi\n")
        (c.dir / "recorder").chmod(0o755)
        c.env["GUITARMOOD_CAPTURE_SOURCE"] = str(c.dir / "recorder")
        home = Path(c.env["HOME"]) / ".config/guitarmood/guitars"
        m = Mood(desk, "guitar", "look=plain", "open=guitars", case=c, made_up=False, repo=repo)
        ok("Guitars opens on the rig", m.until("at guitars |") and m.until("rig live", 15) and m.until("pedal true", 8), m.at())
        time.sleep(0.8)
        desk.picture("guitar-before")
        desk.click(700, 284)  # Match this guitar
        time.sleep(1.5)
        desk.picture("guitar-measured")
        before = c.log()
        desk.click(100, 671)  # Use level
        time.sleep(1.2)
        desk.picture("guitar-kept")
        kept = json.loads((home / "jp70.json").read_text()) if (home / "jp70.json").exists() else {}
        ok("the match is kept", kept.get("calibration", {}).get("quality") == "good", kept)
        ok("and the rig has it", c.log()[len(before):].count(" midi ") >= 7 or "aseqsend" in c.log()[len(before):], c.log()[-300:])
        desk.click(702, 405)  # Measure noise
        time.sleep(1.0)
        desk.picture("guitar-noise")
        ok("the gate is kept", "threshold_db" in json.loads((home / "jp70.json").read_text()).get("gate", {}))
        m.p.terminate()
        ok("SIGTERM ends it", m.ends(12) != "killed")
        c.gone(5)
        for w in c.wrong:
            ok(f"{c.name}: {w}", False)
    finally:
        c.close()


def try_it(desk):
    """The owner's command to look around, with this app: it opens, and takes its home folder with it when it's closed."""
    tmp = SCRATCH / "try"
    tmp.mkdir()
    p = subprocess.Popen([str(BLOOD / "try-it"), "forge", "gig"], env=desk.env | {"TRY_APP": str(APP), "TMPDIR": str(tmp)}, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=open(SCRATCH / "try-it.log", "w"), start_new_session=True)
    end = time.monotonic() + 6
    while time.monotonic() < end and "guitarmood" not in desk.tell("-t", "get_tree"):
        time.sleep(0.05)
    time.sleep(0.8)
    desk.picture("try-it")
    # the made-up song plays, and its player's score climbs
    desk.key("Return")
    time.sleep(5.5)
    desk.picture("try-it-gig")
    roads = [desk.pixels("300,150 600x450") for _ in range(2) if not time.sleep(0.3)]
    ok("Gig plays in try-it", roads[0] != roads[1])
    ok("try-it has a home of its own", len(list(tmp.iterdir())) == 1, list(tmp.iterdir()))
    desk.tell("[app_id=guitarmood] kill")
    try:
        code = p.wait(6)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGTERM)
        code = "still open"
    ok("try-it closes, and leaves nothing", code == 0 and not list(tmp.iterdir()), code)


def opens():
    """How long until the first picture of the board, five times: `window.py APP GUARD SCRATCH opens [gpu=any]`."""
    with Desk() as desk:
        took = []
        for i in range(5):
            m = Mood(desk, f"open{i}", "look=plain", *MODE[1:])
            # the sound's big name on the display itself: a window is there a while before its first picture
            while time.monotonic() < m.began + 8 and len(set(desk.pixels("20,120 400x100"))) < 8:
                pass
            took.append(round(time.monotonic() - m.began, 2))
            desk.picture(f"open{i}")
            m.p.terminate()
            m.ends(5)
    print(f"the board is on the display after {sorted(took)[2]} s (five times: {took})")


def main():
    if SCRATCH.exists() and any(SCRATCH.iterdir()):
        sys.exit(f"{SCRATCH} isn't empty")
    was = session()
    result = {}
    with Desk() as desk:
        ok("the display has no screen", [o["name"] for o in json.loads(desk.tell("-t", "get_outputs"))] == ["HEADLESS-1"])
        if MODE[:1] == ["own"]:
            own(desk)
        for look in () if MODE else ("plain", "forge"):
            m = Mood(desk, look, f"look={look}")
            result[f"{look} opens after, s"] = round(m.until("at play |") or -1, 2)
            time.sleep(0.8)
            ok("it's on the private display", f"WAYLAND_DISPLAY={DISPLAY}\0".encode() in Path(f"/proc/{m.p.pid}/environ").read_bytes())
            if look == "plain":
                tour(desk, m)
                undo(desk, m)
                asked(desk, m)
                at = m.cpu()
                time.sleep(3)
                result["idle, % of a core"] = round((m.cpu() - at) / 3 * 100, 1)
                result["memory, MB"] = m.memory()
            else:
                desk.picture("board-forge")
            m.p.terminate()
            ok(f"{look}: SIGTERM ends it", m.ends(5) != "killed")
        if not MODE:
            places(desk)
            practice(desk)
            real(desk)
            try_it(desk)
            chain(desk)
            rig(desk, result)
            pitch(desk)
            pitch_button(desk)
            clicks(desk)
            covers(desk)
            cover_comes(desk)
            pedal_guide(desk)
            published(desk)
            phone_upload(desk)
            paying(desk)
            guitar(desk)
            own(desk)
            installed(desk)
            taken_back(desk)
            doctor(desk)
            gives_up(desk)
            phone(desk)
            vibe(desk)
            connect(desk)
            repair(desk)
            section(desk)
            rig_off(desk)
    ok("the user session's environment is as it was", session() == was)
    print(json.dumps(result))
    print(f"{checks} checks, {len(wrong)} wrong")
    return 1 if wrong else 0


def only(names):
    """These cases by themselves: `window.py APP GUARD SCRATCH only phone doctor`."""
    with Desk() as desk:
        for x in names[:1] if names[0].startswith("full") else names:  # what follows `full` is places
            globals()[x](desk)
    print(f"{checks} checks, {len(wrong)} wrong")
    return 1 if wrong else 0


if __name__ == "__main__":
    if MODE[:1] == ["only"]:
        sys.exit(only(MODE[1:]))
    sys.exit(opens() if MODE[:1] == ["opens"] else main())
