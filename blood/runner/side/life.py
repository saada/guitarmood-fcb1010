"""The rig's life with real processes: runner.side as GuitarMood, stand_ins.py as everything around it, and the real Blood router and
guard on ALSA ports made here. Never the pedal's or the rig's.

    python blood/runner/side/life.py SIDE GUARD ROUTER [NAME...]     (alsa_midi's Python; from anywhere)

All of it runs in a folder of its own, with HOME there. Every process a case starts carries that folder in its environment, so what is
left at the end is found whoever started it. A watcher counts routers and hosts the whole time: two of either is a failure.
"""

import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import leave  # noqa: E402

leave.nothing()

from alsa_midi import ControlChangeEvent, PortCaps, SequencerClient

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
SIDE, GUARD, ROUTER = (str(Path(p).resolve()) for p in sys.argv[1:4])
CLIENTS = Path("/proc/asound/seq/clients")
# LIFE_TRAPS: a folder with a `python3`, a `uv` and so on that only tell on whoever runs them, found before the real ones
TRAPS = os.environ["LIFE_TRAPS"] + ":" if "LIFE_TRAPS" in os.environ else ""


def ours(folder):
    """Every living process of this case: pid -> its command line."""
    mark, out = f"LIFE_DIR={folder}\0".encode(), {}
    for p in Path("/proc").iterdir():
        if not p.name.isdigit():
            continue
        try:
            if mark in (p / "environ").read_bytes() and (p / "stat").read_text().rsplit(") ", 1)[1][0] not in "ZX":
                out[int(p.name)] = (p / "cmdline").read_bytes().replace(b"\0", b" ").decode().strip()
        except OSError:
            pass
    return out


class Case:
    def __init__(self, name):
        self.name, self.wrong, self.moods = name, [], []
        self.dir = Path(tempfile.mkdtemp(prefix="blood-life-", dir="/dev/shm"))
        tag = self.dir.name[-8:]
        self.own, self.pedal, self.rig = f"Life router {tag}", f"Life pedal {tag}", f"Life rig {tag}"
        (self.dir / "bin").mkdir()
        (self.dir / "faults").mkdir()
        for p in "systemd-run systemctl pgrep aseqsend pw-top pw-link pw-dump pw-record journalctl".split():
            f = self.dir / "bin" / p
            f.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{HERE}/stand_ins.py" {p} "$@"\n')
            f.chmod(0o755)
        # no check may open the owner's browser: the address is written down
        browser = self.dir / "bin/xdg-open"
        browser.write_text(f'#!/bin/sh\necho "$1" >> "{self.dir}/opened"\n')
        browser.chmod(0o755)
        self.env = {"PATH": f"{TRAPS}{self.dir}/bin:/usr/bin", "HOME": str(self.dir), "LIFE_DIR": str(self.dir), "LIFE_RIG": self.rig,
                    "GUITARMOOD_PORTS": tag}  # the pedal's setup sees this case's ports only
        self.client = SequencerClient(self.pedal)
        self.port = self.client.create_port("out", PortCaps.READ | PortCaps.SUBS_READ)
        self.on, self.n = True, 0
        self.watcher = threading.Thread(target=self.watch, daemon=True)
        self.watcher.start()

    def bad(self, what):
        if what not in self.wrong:
            self.wrong.append(what)

    def check(self, ok, what):
        if not ok:
            self.bad(what)

    def watch(self):
        while self.on:
            text = CLIENTS.read_text()
            self.check(text.count(f'"{self.own}"') < 2, "two routers")
            self.check(text.count(f'"{self.rig}"') < 2, "two hosts")
            m = re.search(rf'"{re.escape(self.rig)}".*?(?=\nClient|\Z)', text, re.S)
            self.check(not m or sum(len(x.split(",")) for x in re.findall(r"Connected From: (.*)", m[0])) < 2, "two ways into the rig")
            time.sleep(0.002)

    # ---- GuitarMood
    def start(self, *more, faults=()):
        for f in faults:
            (self.dir / "faults" / f).touch()
        for f in ("news", "asks"):
            if not self.moods:
                (self.dir / f).write_text("")
        layout = REPO / "blood/golden/router/layout.json"
        p = subprocess.Popen([SIDE, str(self.dir), str(REPO), sys.executable, GUARD, ROUTER, self.own, self.pedal, self.rig, str(layout), *more],
                             env=self.env, cwd=self.dir, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=open(self.dir / "stderr", "a"),
                             start_new_session=True)
        self.moods.append(p)
        return p

    def ask(self, line):
        with open(self.dir / "asks", "a") as f:
            f.write(line + "\n")

    def news(self):
        return (self.dir / "news").read_text()

    def log(self):
        f = self.dir / "log"
        return f.read_text() if f.exists() else ""

    def wait(self, what, cond, limit=12):
        end = time.monotonic() + limit
        while time.monotonic() < end:
            if cond():
                return True
            time.sleep(0.01)
        self.bad(f"never: {what}")
        return False

    def gone(self, limit, but=None):
        """The window has ended: every program of the case has too, within `limit` s. Else each one left is named, with its parent, state and age."""
        end = time.monotonic() + limit
        while left := {p: words for p, words in ours(self.dir).items() if not but or but not in words}:
            if time.monotonic() > end:
                now = subprocess.run(["ps", "-ww", "-o", "pid,ppid,pgid,sid,stat,etimes,wchan:20,args", "-p", ",".join(map(str, left))], capture_output=True, text=True).stdout
                self.bad(f"left {limit} s after the window ended:\n{now or left}")
                return False
            time.sleep(0.01)
        return True

    def until(self, text, count=1, limit=12):
        return self.wait(text, lambda: self.news().count(text) >= count, limit)

    def live(self, count=1):
        """Live, with the pedal's way through."""
        return self.until('engine: live,', count) and self.plays()

    def plays(self, limit=8):
        """A message from the pedal reaches the rig, once."""
        end = time.monotonic() + limit
        while time.monotonic() < end:
            self.n += 1
            self.client.event_output(ControlChangeEvent(channel=5, param=self.n // 100 + 1, value=self.n % 100), port=self.port)
            self.client.drain_output()
            time.sleep(0.06)
            got = self.log().count(f"midi {self.n // 100 + 1} {self.n % 100}\n")
            if got > 1:
                self.bad("a press came twice")
            if got:
                return True
        self.bad("never: a press reaches the rig")
        return False

    def pid(self, name):
        try:
            return int((self.dir / name).read_text())
        except (OSError, ValueError):
            return None

    def router(self):
        return next((p for p, c in ours(self.dir).items() if c.startswith(ROUTER)), None)

    def ends(self, p, limit=15):
        """GuitarMood is over, by itself."""
        try:
            code = p.wait(limit)
        except subprocess.TimeoutExpired:
            return self.bad("GuitarMood doesn't end")
        self.check(code == 0, f"it ended with {code}: {(self.dir / 'stderr').read_text()[-300:]}")

    def empty(self, limit=5):
        if not self.wait("nothing is left", lambda: not ours(self.dir), limit):
            self.bad("left: " + "; ".join(" ".join(Path(w).name for w in c.split()[:5]) for c in ours(self.dir).values()))

    def close(self):
        """The end of the case: whatever is left of it goes, by its process id."""
        self.on = False
        self.watcher.join()
        self.client.close()
        for _ in range(20):
            left = ours(self.dir)
            for p in left:
                try:
                    os.kill(p, signal.SIGKILL)
                except OSError:
                    pass
            for m in self.moods:
                m.poll()
            if not left:
                break
            time.sleep(0.05)
        if not self.wrong:
            subprocess.run(["rm", "-r", str(self.dir)], check=True)


# ------------------------------------------------------------------ the cases

def start_play_close(c):
    p = c.start()
    c.live()
    log = c.log()
    c.check(log.index("presets") < log.index("session") < log.index("systemd-run") < log.index("aseqsend B0 50 40") < log.index("aseqsend B0 51 41")
            < log.index("aseqsend B0 52 42"), "the start's order")
    c.ask("close")
    c.ends(p)
    news = c.news()
    c.check(news.rstrip().endswith("Bye") and "CloseParts" in news, "the last news")
    c.empty(0.5)


def signals(c):
    p = c.start()
    c.live()
    p.send_signal(signal.SIGTERM)
    p.send_signal(signal.SIGHUP)
    c.ends(p)
    c.empty(0.5)


def children_crash(c):
    p = c.start()
    c.live()
    c.ask("router preset_bank 2")
    for n in (1, 2):
        os.kill(c.router(), signal.SIGKILL)
        c.until("status ready", n + 1)
        c.plays()
    os.kill(c.pid("tone3000"), signal.SIGKILL)
    c.wait("the plugin is back", lambda: "tone3000 again" in c.log())
    c.plays()
    was = c.pid("rigd")
    os.kill(was, signal.SIGKILL)
    c.wait("the host is back", lambda: (c.pid("rigd") or was) != was)
    c.plays()
    c.ask("close")
    c.ends(p)
    c.empty(0.5)


def own_programs(c):
    p = c.start()
    c.live()
    c.ask("keep a /usr/bin/cat")
    c.ask("tell a hello there")
    c.until('Line { id: a, text: hello there }')
    c.ask("end a")
    c.until('Ended { id: a,')
    c.ask("keep deaf /usr/bin/env --ignore-signal=TERM sleep 50")
    time.sleep(0.2)
    c.ask("end deaf")
    c.until('Ended { id: deaf, code: -1')
    c.ask("after bell 50")
    c.until('Fired { 0: bell }')
    c.ask("keep b /usr/bin/sleep 50")
    time.sleep(0.2)
    c.ask("close")
    c.ends(p)
    c.empty(0.5)


def script(c, name, text):
    f = c.dir / name
    f.write_text("#!/bin/sh\n" + text)
    f.chmod(0o755)
    return f


def started_or_not(c):
    p = c.start()
    c.until("engine: starting")
    c.ask("keep slow /usr/bin/sleep 50")
    c.until("Started { 0: slow }")
    c.check("Ended { id: slow" not in c.news(), "it still runs")
    # its last words and its end come after the start, however short it was
    for i in range(5):
        c.ask(f"keep s{i} /usr/bin/echo word{i}")
        c.until(f"Ended {{ id: s{i}, code: 0")
        news = c.news()
        c.check(0 < news.find(f"Started {{ 0: s{i} }}") < news.find(f"word{i}") < news.find(f"Ended {{ id: s{i},"), f"started, said, ended: {[x for x in news.splitlines() if f's{i}' in x or f'word{i}' in x]}")
    c.ask(f"keep own {script(c, 'own', 'exit 127')}")
    c.until("Ended { id: own, code: 127")
    c.check("Started { 0: own }" in c.news(), "one that ends with 127 did start")
    (c.dir / "text").write_text("not a program")
    words = script(c, "words", "echo last words >&2; exit 3")
    for i in range(40):
        c.ask(f"keep e{i} {words}")
    for i in range(40):
        c.until(f"Ended {{ id: e{i}, code: 3, err: last words")
    for how in ("keep", "raw", "camera"):
        for name, path in (("none", "/nowhere/x"), ("plain", c.dir / "text"), ("word", "no-such-command")):
            c.ask(f"{how} {how}-{name} {path}")
            c.until(f"Ended {{ id: {how}-{name}, code: -1")
            c.check(f"Started {{ 0: {how}-{name} }}" not in c.news(), f"{how} {name} never started")
    c.live()
    c.ask("close")
    c.ends(p)
    c.empty(0.5)


def raw_bytes(c):
    """Everything a recorder says, as it is: not text, no line ends, some of it just before its end."""
    p = c.start()
    c.live()
    data = bytes(range(256)) * 12000 + b"\n\xff\x00"
    (c.dir / "sound").write_bytes(data)
    c.ask(f"raw rec /usr/bin/cat {c.dir}/sound")
    c.until("Ended { id: rec, code: 0")
    got = [x.split() for x in c.news().splitlines() if x.startswith("Bytes rec ")]
    c.check(sum(int(x[2]) for x in got) == len(data), f"{sum(int(x[2]) for x in got)} bytes of {len(data)}")
    c.check(sum(int(x[3]) for x in got) == sum(data), "the bytes themselves")
    c.check("Line { id: rec" not in c.news() and "Started { 0: rec }" in c.news(), "no lines")
    c.ask("close")
    c.ends(p)
    c.empty(0.5)


def camera(c):
    """Ended so that it can close its file, wherever the end comes from; killed with all it started when it won't."""
    good = script(c, "camera", f"trap 'echo whole > {c.dir}/$1; exit 0' INT\necho half > {c.dir}/$1\npwd; nice\nwhile :; do sleep 0.05; done\n")
    deaf = script(c, "deaf", "trap '' INT\nsleep 50 &\nsleep 50\nsleep 50\n")
    count = script(c, "count", f"trap 'exit 0' INT\nwhile :; do echo x >> {c.dir}/ticks; sleep 0.02; done\n")
    p = c.start()
    c.live()
    c.ask(f"camera a {good} a.mp4")
    c.until("Line { id: a, text: 19 }")
    c.check("Line { id: a, text: /dev/shm }" in c.news(), "its folder")
    c.ask("end a")
    c.until("Ended { id: a, code: 0")
    c.check((c.dir / "a.mp4").read_text() == "whole\n", "a whole file")
    c.ask(f"camera b {deaf}")
    c.until("Started { 0: b }")
    c.wait("what it started", lambda: sum("sleep 50" in x for x in ours(c.dir).values()) == 2)
    c.ask("end b")
    c.until("Ended { id: b, code: -1")
    c.wait("the deaf one is gone with its own", lambda: not any("sleep 50" in x for x in ours(c.dir).values()), 1)
    c.ask(f"camera w {count}")
    size = lambda: len((c.dir / "ticks").read_text()) if (c.dir / "ticks").exists() else 0  # noqa: E731
    c.wait("work", lambda: size() > 5)
    c.ask("pause w on")
    time.sleep(0.3)
    was = size()
    time.sleep(0.3)
    c.check(size() == was, "it stands still")
    c.ask("pause w off")
    c.wait("it goes on", lambda: size() > was)
    c.ask("pause w on")
    time.sleep(0.2)
    c.ask("end w")
    c.until("Ended { id: w, code: 0", limit=3)
    c.ask(f"camera last {good} last.mp4")
    c.until("Line { id: last, text: 19 }")
    os.kill(p.pid, signal.SIGKILL)
    p.wait()
    c.wait("the file is whole after a crash too", lambda: (c.dir / "last.mp4").read_text() == "whole\n", 3)
    c.check(not any("camera" in x for x in ours(c.dir).values()) or c.wait("the camera is off", lambda: not any("camera" in x for x in ours(c.dir).values()), 1), "off")
    (c.dir / "asks").write_text("")
    q = c.start()
    c.until("Joined the running rig")
    c.ask("close")
    c.ends(q)
    c.empty(0.5)


def rest_and_play(c):
    p = c.start()
    c.live()
    c.ask("rest")
    c.until('engine: off,')
    c.wait("the rig is off", lambda: list(ours(c.dir)) == [p.pid])
    c.ask("play")
    c.live(2)
    c.check("Fresh" in c.news(), "a fresh board")
    c.ask("close")
    c.ends(p)
    c.empty(0.5)


def restart(c):
    p = c.start()
    c.live()
    c.ask("restart 3,2")
    c.live(2)
    c.check(b"GUITARMOOD_GOTO=3,2\0" in Path(f"/proc/{p.pid}/environ").read_bytes(), "the place to press")
    c.check(p.poll() is None, "the same process")
    c.ask("close")
    c.ends(p)
    c.empty(0.5)


def second_launch(c):
    a = c.start()
    c.live()
    b = c.start()
    c.until("Another GuitarMood runs this rig")
    time.sleep(2.5)
    c.plays()
    b.send_signal(signal.SIGTERM)
    c.ends(b)
    c.plays()
    c.check(a.poll() is None, "the first one stays")
    a.send_signal(signal.SIGTERM)
    c.ends(a)
    c.empty(0.5)


def router_from_before(c):
    """Another program has the router's name: ours waits, and takes over once it's gone."""
    layout = REPO / "blood/golden/router/layout.json"
    old = subprocess.Popen([ROUTER, "--hooks", "--layout", str(layout), "--pedal", "nobody", "--own", c.own, "--rig", "nobody"],
                           env=c.env, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=open(c.dir / "stderr", "a"))
    c.wait("the old router", lambda: f'"{c.own}"' in CLIENTS.read_text())
    p = c.start()
    c.until("another router is running")
    c.until("engine: live,")
    time.sleep(2.5)
    c.check(sum(x.startswith(ROUTER) for x in ours(c.dir).values()) == 1, "ours waits")
    old.kill()
    old.wait()
    c.plays()
    c.ask("close")
    c.ends(p)
    c.empty(0.5)


def killed_live(c):
    """As today: the rig plays on, and the next GuitarMood joins it and closes it."""
    p = c.start()
    c.live()
    c.ask("keep mine /usr/bin/sleep 50")
    time.sleep(0.2)
    os.kill(p.pid, signal.SIGKILL)
    p.wait()
    c.wait("only the rig stays", lambda: all("stand_ins.py" in x for x in ours(c.dir).values()), 3)
    c.plays()
    (c.dir / "asks").write_text("")
    q = c.start()
    c.until("Joined the running rig")
    c.until("status ready", 2)
    c.plays()
    c.ask("close")
    c.ends(q)
    c.empty(0.5)


def killed_live_guarded(c):
    p = c.start("guard-live")
    c.live()
    c.ask("keep mine /usr/bin/sleep 50")
    time.sleep(0.2)
    os.kill(p.pid, signal.SIGKILL)
    p.wait()
    c.empty()


def closed_guarded(c):
    p = c.start("guard-live")
    c.live()
    c.ask("close")
    c.ends(p)
    c.empty(0.5)


def at(moment, fault, how):
    """Closed or killed in the middle of the start: `moment` is what has just happened."""
    def run(c):
        p = c.start(faults=fault)
        c.wait(moment, lambda: moment in c.log())
        if how != "close":
            # "end": the whole process group, as when a session ends
            (os.kill if how == "kill" else os.killpg)(p.pid, signal.SIGKILL)
            p.wait()
            c.empty()
        else:
            t0 = time.monotonic()
            c.ask("close")
            c.ends(p)
            c.check(time.monotonic() - t0 < 6, "closing took too long")
            c.empty(0.5)
        c.check('engine: live,' not in c.news(), "it was live already: the case is worth nothing")
    return run


def fails(fault, says):
    def run(c):
        p = c.start(faults=[fault])
        c.until('engine: error,')
        c.check(says in c.news(), f"it says why: {c.news()[-300:]}")
        c.wait("a failed start leaves nothing", lambda: list(ours(c.dir)) == [p.pid], 5)
        c.ask("close")
        c.ends(p)
        c.empty(0.5)
    return run


def presets_fail(c):
    p = c.start(faults=["presets-fails"])
    c.live()
    c.check("made-up mistake" in c.news(), "it warns")
    c.ask("close")
    c.ends(p)
    c.empty(0.5)


def stuck_host(c):
    """A host that doesn't hear SIGTERM is killed."""
    p = c.start(faults=["stuck"])
    c.live()
    c.ask("close")
    c.ends(p, 30)
    c.empty(1)


CASES = {
    "start, play, close": start_play_close, "signals": signals, "every child crashes": children_crash, "the window's own programs": own_programs,
    "started or not": started_or_not, "raw bytes": raw_bytes, "a camera": camera, "rest and play again": rest_and_play, "restart": restart, "a second launch": second_launch, "a router from before": router_from_before, "killed while live": killed_live,
    "killed while live, guarded": killed_live_guarded, "closed, guarded": closed_guarded,
    "no unit": fails("no-unit", "made up"), "the host ends at once": fails("rigd-fails", "did not come up"),
    "no session": fails("session-fails", "made-up mistake"), "no presets": presets_fail, "a stuck host": stuck_host,
    **{f"{how} {name}": at(moment, fault, how) for how in ("close", "kill", "end") for name, moment, fault in (
        ("in the presets", "presets", ["presets-slow"]), ("in the session", "session", ["session-slow"]),
        ("as the unit starts", "systemd-run", ["slow-unit"]), ("as the host starts", " rigd ", ["half"]))},
}


def main():
    names = sys.argv[4:] or list(CASES)

    def one(name):
        c, t0 = Case(name), time.monotonic()
        try:
            CASES[name](c)
        except Exception as e:  # noqa: BLE001 - it's a failure of the case, and the rest go on
            c.bad(f"{type(e).__name__}: {e}")
        finally:
            c.close()
        print(f"{'WRONG' if c.wrong else 'ok   '} {name} ({time.monotonic() - t0:.1f} s)" + "".join(f"\n      {w}" for w in c.wrong)
              + (f"\n      {c.dir}" if c.wrong else ""), flush=True)
        return bool(c.wrong)
    with ThreadPoolExecutor(2) as pool:
        wrong = sum(pool.map(one, names))
    print(f"{wrong} wrong of {len(names)}")
    sys.exit(bool(wrong))


if __name__ == "__main__":
    main()
