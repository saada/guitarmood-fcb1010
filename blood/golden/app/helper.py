"""The pedal's side of a rig without GuitarMood (`guitarmood rig helper`): SW10's tuner window beside qtractor_rig.tuner_on and tuner_off,
call for call, and LEARN's Practice. On window.py's private display; every program it could reach is a stand-in, and the ALSA ports are
made here.

    python golden/app/helper.py APP GUARD SCRATCH      (as window.py; under a minute)

"Chromatic" is a small real window (mpv's, playing nothing), so it can be seen to come and go. The record plays into no sound device.
"""

import json
import os
import signal
import subprocess
import sys
import time

import window
from window import SCRATCH, Desk, ok
import gig_world
import learn
import life  # window.py found it
from alsa_midi import EventType, PortCaps, SequencerClient

REPO = window.BLOOD.parent
FRETWISE = ".config/omarchy/plugins/io.github.waynekruger.fretwise"
GUITAR = "Scarlett 2i2 3rd Gen Input 2 Mic/Inst/Line"
PORT = "ALSA plug-in [chromatic]:input_MONO"

STAND_IN = """#!/bin/bash
[ "$1" = list ] || [ "$1 $2" = "-i " ] || echo "NAME $*" >> "$LIFE_DIR/calls"
cd "$LIFE_DIR"
case "NAME $1" in
"pactl list")
    printf 'Source #1\\n\\tName: made_mic\\n\\tDescription: A Microphone\\n\\nSource #2\\n\\tName: made_guitar\\n\\tDescription: %s\\n' "$([ -f no-guitar ] && echo Other || echo "GUITAR")";;
"flatpak info") [ -f chromatic ];;
"flatpak kill") [ -f tuner.pid ] && kill "$(cat tuner.pid)" 2>/dev/null; rm -f tuner.pid;;
"flatpak run") echo $$ > tuner.pid; exec /usr/bin/mpv --no-config --no-terminal --ao=null --vo=wlshm --idle=yes --force-window=immediate --geometry=300x200 --wayland-app-id=chromatic-stand-in;;
"pw-link -i") [ -f tuner.pid ] && echo "PORT";;
"pw-link -l") printf 'made_guitar:capture_MONO\\n  |-> other:in\\nPORT\\n  |<- made_mic:capture_MONO\\n  |<- made_guitar:capture_MONO\\nother:in\\n  |<- made_mic:capture_MONO\\n';;
esac
"""


def soon(good, limit=6.0):
    end = time.monotonic() + limit
    while time.monotonic() < end:
        try:
            if good():
                return True
        except (OSError, StopIteration, ValueError):
            pass
        time.sleep(0.02)
    return False


class Laptop(life.Case):
    """A case with a home, the stand-ins and the rig's port."""

    def __init__(self, name, *have):
        super().__init__(name)
        for p in ("pactl", "flatpak", "pw-link", "notify-send", *(["omarchy-shell", "omarchy-bar"] if "fretwise" in have else [])):
            f = self.dir / "bin" / p
            f.write_text(STAND_IN.replace("NAME", p).replace("GUITAR\"", GUITAR + "\"").replace("PORT", PORT))
            f.chmod(0o755)
        for p in ("bash", "sh", "cat", "rm", "env", "aconnect"):  # and nothing else of the laptop's own
            (self.dir / "bin" / p).symlink_to(f"/usr/bin/{p}")
        for h in have:
            (self.dir / h).touch()
        if "fretwise" in have:
            (self.dir / FRETWISE).mkdir(parents=True)
        (self.dir / "Music/fcb-rig/rigd").mkdir(parents=True, exist_ok=True)
        (self.dir / "Music/fcb-rig/rigd/state.json").write_text('{"pid": 1, "plugins": {}}')  # it's up
        self.env |= {"PATH": f"{self.dir}/bin", "XDG_RUNTIME_DIR": str(window.RUN), "WAYLAND_DISPLAY": str(window.DISPLAY), "RIG_HOST": "rigd"}
        self.host = SequencerClient(self.rig)
        self.hears = self.host.create_port("FCB", PortCaps.WRITE | PortCaps.SUBS_WRITE)

    def helper(self):
        self.out = self.dir / "helper.txt"
        self.p = subprocess.Popen([str(window.APP), "rig", "helper", "--own", self.own, "--pedal", self.pedal, "--rig", self.rig], env=self.env | {"RIG_REPO": str(REPO)}, cwd=self.dir,
                                  stdin=subprocess.DEVNULL, stdout=open(self.out, "w"), stderr=subprocess.STDOUT, start_new_session=True)
        return self.wait("the helper has both ports", lambda: "status links 1 1" in self.out.read_text())

    def press(self, bank, sw):
        e = window.ProgramChangeEvent(channel=15, value=10 * bank + sw - 1) if sw < 6 else window.ControlChangeEvent(channel=15, param=96 + sw, value=bank)
        self.client.event_output(e, port=self.port)
        self.client.drain_output()

    def heard(self):
        out = []
        while (e := self.host.event_input(timeout=0.01)) is not None:
            if e.type in (EventType.CONTROLLER, EventType.PGMCHANGE):
                out.append(("cc", e.param, e.value) if e.type == EventType.CONTROLLER else ("pc", e.channel, e.value))
        return out

    def calls(self):
        f = self.dir / "calls"
        out = f.read_text().splitlines() if f.exists() else []
        f.write_text("")
        return out

    def close(self):
        self.on = False
        self.host.close()
        super().close()


def python(c, what):
    """Today's code for the same, in the same laptop."""
    code = ("import sys, qtractor_rig as q\n"
            "try:\n    p = q.tuner_on()\n    print('on', flush=True)\n    input()\n    q.tuner_off(p)\nexcept SystemExit as e:\n    print(e, flush=True)\n")
    return subprocess.Popen([sys.executable, "-c", code], env=c.env | {"PYTHONPATH": f"{REPO}:{os.environ.get('PYTHONPATH', '')}", "PYTHONDONTWRITEBYTECODE": "1"}, cwd=c.dir,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)


def tuner(desk):
    shown = lambda: "chromatic-stand-in" in desk.tell("-t", "get_tree")
    for name, have in (("Fretwise", ["fretwise", "chromatic"]), ("Chromatic", ["chromatic"]), ("no tuner at all", []), ("Chromatic without the guitar", ["chromatic", "no-guitar"])):
        c = Laptop("tuner", *have)
        real = name == "Chromatic"
        try:
            p = python(c, name)
            said = p.stdout.readline().strip()
            ok(f"{name}: Python {'shows it' if real else 'has no window here'}", soon(shown) if real else not shown(), said)
            want = [c.calls()]
            p.communicate("\n", timeout=10)
            ok(f"{name}: and takes it away", soon(lambda: not shown()))
            want.append(c.calls())
            c.helper()
            c.heard()
            got = []
            for on in (True, False):
                c.press(1, 10)
                c.wait("the helper says so", lambda: c.out.read_text().count("tuner ") >= 2 - on)
                if real:
                    ok(f"{name}: SW10 {'shows its window' if on else 'takes it away'}", soon(shown if on else lambda: not shown()))
                    if on:
                        desk.picture("chromatic")
                ok(f"{name}: and {'mutes' if on else 'plays'} the rig", ("cc", 29, 127 * on) in (x := c.heard()) or ("cc", 28, 127) in x, x)
                got.append(c.calls())
            if "no-guitar" in have:  # Python ends there, with its tuner open: the helper dies. Blood opens none, and lives
                print(f"      without the guitar's input, Python says “{said}” after {want[0]}, Blood after {got[0]}")
                ok(f"{name}: the helper plays on", c.p.poll() is None and not shown())
            else:
                ok(f"{name}: the same calls as Python's", got == want, f"\n   {want}\n   {got}")
            c.p.send_signal(signal.SIGTERM)
            c.p.wait(5)
            c.empty()
            for w in c.wrong:
                ok(f"{name}: {w}", False)
        finally:
            c.close()


def practice(desk):
    c = Laptop("practice")
    try:
        c.env["PATH"] += ":/usr/bin"
        shorts = learn.world(c.dir)
        (c.dir / "Music/fcb-rig/rigd").mkdir(exist_ok=True)
        sock = lambda: next(c.dir.rglob("fcb-practice.sock"))
        state = lambda what: next(iter(json.loads((shorts / "practice-state.json").read_text()).get(what, {}).values()), None)
        at = lambda: gig_world.Mpv(sock()).get("time-pos")
        c.helper()
        ok("nothing of Practice runs before it's asked for", not any("practice" in x and "serve" in x for x in life.ours(c.dir).values()))
        c.press(learn.LEARN, 1)
        ok("SW1 plays the Section", soon(lambda: at() is not None), c.out.read_text()[-400:])
        t = at()
        ok("and it goes on", soon(lambda: at() > t + 0.3))
        was = gig_world.Mpv(sock()).get("speed")
        c.press(learn.LEARN, 3)
        ok("SW3 is faster", soon(lambda: gig_world.Mpv(sock()).get("speed") > was), was)
        faster = state("speeds")
        c.press(learn.LEARN, 2)
        ok("SW2 is slower", soon(lambda: state("speeds") < faster), (faster, state("speeds")))
        time.sleep(0.5)
        desk.picture("practice")
        c.heard()
        c.press(learn.LEARN, 5)
        ok("SW5 goes on to the plan's next part", soon(lambda: "Plan 2/3" in c.out.read_text()), c.out.read_text()[-300:])

        c.press(learn.LEARN, 1)
        ok("SW1 stops it", soon(lambda: not any("/mpv" in x or x.startswith("mpv") for x in life.ours(c.dir).values())), life.ours(c.dir))
        c.press(8, 1)
        ok("FILM says what it needs", soon(lambda: "filming needs GuitarMood's window" in c.out.read_text()), c.out.read_text()[-300:])
        c.press(1, 1)
        ok("and a preset still plays", soon(lambda: any(x[0] == "pc" for x in c.heard())))
        c.heard()
        (shorts / "section.json").write_text((shorts / "sections/alpha-verse.json").read_text())  # it has a preset, and its record is tuned down
        got = []
        c.press(learn.LEARN, 1)
        ok("SW1 plays another Section", soon(lambda: at() is not None), c.out.read_text()[-300:])
        ok("with its own preset on the rig", soon(lambda: got.extend(c.heard()) or ("pc", 0, 7) in got), (got, c.out.read_text()[-300:]))
        ok("and the pitch shift stays the owner's", "pitch" not in c.out.read_text())
        os.kill(c.p.pid, signal.SIGTERM)
        c.p.wait(5)
        c.empty()
        for w in c.wrong:
            ok(w, False)
    finally:
        c.close()


def main():
    was = window.session()
    with Desk() as desk:
        if window.MODE[:1] != ["practice"]:
            tuner(desk)
        if window.MODE[:1] != ["tuner"]:
            practice(desk)
    ok("the user session's environment is as it was", window.session() == was)
    print(f"{window.checks} checks, {len(window.wrong)} wrong")
    return 1 if window.wrong else 0


if __name__ == "__main__":
    sys.exit(main())
