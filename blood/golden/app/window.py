"""The real window, driven by keys and clicks on a display of its own: sway without a screen, a scratch HOME, made-up songs, and
runner/side/stand_ins.py as rigd and TONE3000. Needs sway, wtype and grim, and installs nothing.

    uv run --project ../guitarmood python golden/app/window.py APP GUARD SCRATCH     [own]     (from blood/; under a minute; own: only the rig without Python)

It can't reach the desktop it's started from: sway gets a clean environment, its own config and its own XDG_RUNTIME_DIR, no input
devices and no screen, and every key and click goes to that display's socket by its whole path. What systemd's user session has in
its environment is compared before and after, by names and a hash. At the end everything it started must be gone.
Pictures and what the window said stay in SCRATCH.
"""

import csv
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
BLOOD = HERE.parents[1]
APP, GUARD, SCRATCH = (Path(p).resolve() for p in sys.argv[1:4])
MODE = sys.argv[4:]
sys.argv = [sys.argv[0], str(APP), str(GUARD), str(APP)]  # as life.py reads them: SIDE GUARD ROUTER
sys.path[:0] = [str(BLOOD / "runner/side"), str(HERE)]
try:
    from alsa_midi import ControlChangeEvent, ProgramChangeEvent  # noqa: E402
except ImportError:
    sys.exit("this Python has no alsa_midi. Run it from blood/ with `uv run --project ../guitarmood python golden/app/window.py ...`")
import life  # noqa: E402
import pitch as files  # noqa: E402

RUN = SCRATCH / "run"
DISPLAY = RUN / "wayland-1"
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
    env = {"PATH": "/usr/bin", "LANG": "C.UTF-8", "HOME": str(SCRATCH / "home"), "XDG_RUNTIME_DIR": str(RUN)}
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

    def click(self, x, y):
        self.mouse.stdin.write(f"click {x} {y}\n")
        self.mouse.stdin.flush()
        self.mouse.stdout.readline()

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
            env |= case.env | {"XDG_RUNTIME_DIR": str(RUN)}
            args += ["rig=1", f"repo={repo}", f"python={sys.executable}", f"guard={GUARD}", f"stand-ins={life.HERE}/stand_ins.py",
                     f"layout={g}/router/layout.json", f"own={case.own}", f"pedal={case.pedal}", f"client={case.rig}"]
        args += more  # the last word counts
        self.began = time.monotonic()
        self.p = subprocess.Popen([str(APP), "window", *args], env=env, cwd=case.dir if case else SCRATCH, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.DEVNULL, stderr=open(self.log, "w"), start_new_session=True)

    def at(self):
        lines = [x for x in self.log.read_text().splitlines() if x.startswith("at ")]
        return lines[-1] if lines else ""

    def until(self, text, limit=6.0):
        """The last thing it says of itself has `text` in it. -> seconds since it was started, or None"""
        end = time.monotonic() + limit
        while time.monotonic() < end:
            if text in self.at():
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
BAR = {"Play": 30, "Learn": 82, "Film": 134, "Tone": 183, "Gig": 228, "History": 1103, "Doctor": 1030, "Setup": 1167}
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
    fds = [os.readlink(f) for f in Path(f"/proc/{pid}/fd").iterdir()]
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
    desk.click(133, 487)
    ok("Upload says it isn't connected", m.until("says That song's next step", 2), m.at())
    quiet(m)


# reached by a name: no key or button leads there from the bar
PLACES = [("takes", "at film/takes |"), ("cameras", "/cameras |"), ("learn-stage", "at learn stage |"), ("games", "at learn/games |"),
          ("vibe", "/vibe |"), ("fcb", "/fcb |"), ("search", "at find |"), ("setlist", "at setlist |"), ("section", "at section |"), ("band", "at band |"), ("keys", "at keys |")]


def places(desk):
    for name, where in PLACES:
        m = Mood(desk, name, "look=plain", f"open={name}")
        ok(f"open={name}", m.until(where), m.at())
        time.sleep(0.8)
        desk.picture(name)
        quiet(m)
        m.p.terminate()
        ok(f"{name} ends", m.ends(5) != "killed")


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


def own(desk):
    """The rig's life with what GuitarMood really runs, on a made-up laptop: a copy of the repo's rigs/ and a home of its own, where
    every Python on the PATH is a trap. Only systemd, the host and aseqsend are stand-ins."""
    import base64
    import shutil
    c = life.Case("own")
    try:
        repo, h = c.dir / "repo", c.dir
        shutil.copytree(BLOOD.parent / "rigs", repo / "rigs")
        for d in ("rig-host/target/release", "blood"):
            (repo / d).mkdir(parents=True)
        (repo / "rig-host/target/release/rigd").write_text("never run: systemd-run is a stand-in")
        for d in (".config/TONE3000/Presets", ".config/guitarmood/guitars", ".cache/tone3000-rig", "Music/fcb-rig/rigd"):
            (h / d).mkdir(parents=True)
        real_home = Path(os.environ.get("HOME_REAL") or Path.home())
        for f in (real_home / ".cache/tone3000-rig").iterdir():
            if f.is_file():
                (h / ".cache/tone3000-rig" / f.name).symlink_to(f)
        if (real_home / "Music/fcb-rig/packs").exists():
            (h / "Music/fcb-rig/packs").symlink_to(real_home / "Music/fcb-rig/packs")
        (h / "Music/fcb-rig/rigd/state.json").symlink_to(h / "state.json")
        sys.path.insert(0, str(BLOOD.parent))
        import tone3000
        saved = next(x["saved"] for x in json.loads((BLOOD / "pedal/golden/rig.json").read_text())["states"])
        (h / ".config/TONE3000/TONE3000.settings").write_text(f'<PROPERTIES><VALUE name="filterState" val="{tone3000.juce_b64encode(base64.b64decode(saved))}"/></PROPERTIES>')
        for name in ("python", "python3", "uv", "cargo", "pw-dump"):
            f = c.dir / "bin" / name
            f.write_text(f'#!/bin/sh\necho "{name} $*" >> "{c.dir}/trap"\n{"echo []" if name == "pw-dump" else "exit 1"}\n')
            f.chmod(0o755)
        m = Mood(desk, "own", f"repo={repo}", "python=python3", "stand-ins=", "layout=", case=c)
        ok("the rig is live", m.until("rig live", 20), m.at())
        ok("the pedal's router is up", m.until("pedal true", 8), m.at())
        ok("a press reaches the rig", c.plays())
        trap = (c.dir / "trap").read_text() if (c.dir / "trap").exists() else ""
        ok("the traps work", "pw-dump" in trap, trap)
        ok("no Python ran", "python" not in trap and "uv" not in trap, trap)
        ok("every preset is installed", len(list((h / ".config/TONE3000/Presets").glob("*.t3kpreset"))) == len(tone3000.load_rigs()))
        ok("the session and the config are there", all((h / "Music/fcb-rig" / f).stat().st_size > 1000 for f in ("rig.qtr", "rigd/config.json", "rigd/heavy.t3kb")))
        log = c.log()
        want = ("systemd-run --user --quiet --collect --unit=rigd -p Restart=on-abnormal -p RestartSec=1 -p StartLimitIntervalSec=300 -p StartLimitBurst=3 "
                f"--setenv=PIPEWIRE_QUANTUM=512/48000 {repo}/rig-host/target/release/rigd run {h}/Music/fcb-rig/rigd/config.json\n")
        ok("the unit is what `up` starts", want in log, log)
        time.sleep(1)
        sent = re.findall(r"aseqsend (B0 .*)", c.log())
        song = [x for x in sent if x.split()[1] in ("55", "56", "57", "58")]
        ok("the first song and the guitar are sent", len(song) == 4 and len(sent) == 12, sent)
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
            ok(w, False)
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
            ok(w, False)
    finally:
        c.close()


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
            ok(w, False)
    finally:
        c.close()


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
            ok(w, False)
    finally:
        c.close()


def star(repo):
    rows = list(csv.reader((repo / "rigs/tone.csv").read_text().splitlines()))
    return next(r for r in rows if r and r[0] == "*")[rows[0].index("pitch_st")]


def pitch(desk):
    """The owner's pitch shift, live: the stand-in rig's MIDI port hears it, then a scratch tone.csv and made-up presets have it. A
    preset change leaves it, and the next start comes up there."""
    c = life.Case("pitch")
    try:
        repo = files.copy(c.dir)
        files.python(c.dir, "make", HOME=str(c.dir))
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
        c.wait("nothing is left", lambda: not left(c), 5)
        ok("the repo's own rigs/ are untouched", whole == {f: f.read_bytes() for f in (BLOOD.parent / "rigs").rglob("*") if f.is_file()})
        for w in c.wrong:
            ok(w, False)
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
        if MODE[:1] == ["covers"]:
            covers(desk)
        if MODE[:1] == ["clicks"]:
            clicks(desk)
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
            real(desk)
            try_it(desk)
            rig(desk, result)
            pitch(desk)
            clicks(desk)
            covers(desk)
            own(desk)
    ok("the user session's environment is as it was", session() == was)
    print(json.dumps(result))
    print(f"{checks} checks, {len(wrong)} wrong")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(opens() if MODE[:1] == ["opens"] else main())
