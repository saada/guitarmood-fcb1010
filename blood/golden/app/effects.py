"""What the rig hears of every press: today's Python and the Blood program on the same presses, message for message.

  python blood/golden/app/effects.py APP SCRATCH [walk|crash|start]     APP: the built `guitarmood`; SCRATCH: an empty folder

Four runs, each on ALSA ports made here, never the pedal's or the rig's: qtractor_rig.helper with its router, GuitarMood's router,
board and engine, and `guitarmood rig helper`, whose router the window runs too; and that router again with each press
as the window's click asks for it. The walk presses every bank's every switch: each
preset twice, straight away and with SW7 to SW9 pressed before the next one, then two presses at once, then the rig gone and back.
After a crash Blood does more than Python, which sends the new rig nothing: every effect is switched on, the rig crashes, and what it
hears when it's back must leave it as it was, by a small model of the rig (`Model`). `start` crashes it at a bad moment for each thing a rig
that starts has to be told, with a made-up calibrated guitar in the scratch home.
Needs alsa-midi, and aseqsend. EFFECTS_MORE: options for the router, to see it fail (`--layout` with one that's wrong).
"""

import copy
import csv
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "runner/side"))
import leave  # noqa: E402

leave.nothing()

REPO = Path(__file__).resolve().parents[3]
APP, SCRATCH = str(Path(sys.argv[1]).resolve()), Path(sys.argv[2]).resolve()
PART = (sys.argv[3:] or ["all"])[0]
HOME = SCRATCH / "home"
(HOME / "Music/fcb-rig").mkdir(parents=True, exist_ok=True)
os.environ.update(HOME=str(HOME), RIG_HOST="rigd", FCB_ROUTER="python", GUITARMOOD_NO_BUILD="1", QT_QPA_PLATFORM="offscreen")
sys.path[:0] = [str(REPO), str(REPO / "guitarmood/src")]
import fcb_router as fr  # noqa: E402
import fx  # noqa: E402
import qtractor_rig as qr  # noqa: E402
from alsa_midi import (ControlChangeEvent, EventType, PortCaps, PortType, ProgramChangeEvent, SequencerClient)  # noqa: E402

TAG = str(os.getpid())
PEDAL, RIG = f"Walk pedal {TAG}", f"Walk rig {TAG}"
STATE = SCRATCH / "state.json"
SONG = {85, 86, 87, 88}
MUTE = 29
CONFIG_PITCH = next((round(float(x["pitch_st"] or 0)) for x in csv.DictReader(open(REPO / "rigs/tone.csv")) if x["preset"].strip() == "*"), 0)  # what `up` builds
wrong = 0


def check(what, ok, detail=""):
    global wrong
    wrong += not ok
    print(("ok    " if ok else "WRONG ") + what + (f": {detail}" if detail and not ok else ""), flush=True)


class Pedal:
    def __init__(self):
        self.client = SequencerClient(PEDAL)
        self.port = self.client.create_port("out", PortCaps.READ | PortCaps.SUBS_READ, PortType.MIDI_GENERIC)

    def send(self, m):
        self.client.event_output(ProgramChangeEvent(channel=m[1], value=m[2]) if m[0] == "pc" else
                                 ControlChangeEvent(channel=m[1], param=m[2], value=m[3]), port=self.port)
        self.client.drain_output()


class Rig:
    """The host's port: it only listens."""

    fx, slow = None, False  # slow: it says nothing of a new pitch yet

    def __init__(self):
        self.plug()

    def crash(self):
        self.client.close()

    def ready(self):
        """rigd writes its state file when all of it plays."""
        self.pid = getattr(self, "pid", 1000) + 1
        self.pitch = CONFIG_PITCH
        self.say()

    def say(self):
        STATE.with_suffix(".new").write_text(json.dumps({"plugins": {}, "pid": self.pid, "pitch": self.pitch, "fx": self.fx}))
        STATE.with_suffix(".new").rename(STATE)

    def plug(self):
        self.client = SequencerClient(RIG)
        self.port = self.client.create_port("FCB", PortCaps.WRITE | PortCaps.SUBS_WRITE, PortType.MIDI_GENERIC)
        self.address = f"{self.client.client_id}:{self.port.port_id}"

    def heard(self, wait=0.0):
        out = []
        while (e := self.client.event_input(timeout=wait or 0.002)) is not None:
            wait = 0.0
            if e.type == EventType.PGMCHANGE:
                out.append(("pc", e.channel, e.value))
            elif e.type == EventType.CONTROLLER:
                out.append(("cc", e.channel, e.param, e.value))
            elif e.type == EventType.PITCHBEND:
                out.append(("pb", e.channel, e.value + 0x2000))
            elif e.type == EventType.CONTROL14:
                out.append(("c14", e.channel, e.param, e.value))
            elif e.type == EventType.SYSEX and bytes(e.data)[:3] == b"\xf0\x7d\x01":
                out.append(("pitch", bytes(e.data)[3] - 64))
                self.pitch = out[-1][1]
                if not self.slow:
                    self.say()
        return out


pedal, rig = Pedal(), Rig()
rig.ready()
qr.qtractor_port = lambda: rig.address
fr.DEST = (RIG, "FCB")  # so the router puts the whammy at rest here, as it does for the rig
qr.tuner_on = lambda: None
qr.tuner_off = lambda proc: None


def press(player, at):
    player.press(at) if isinstance(player, Clicks) else pedal.send(fr.address(*at))


class Python:
    """`settle()` returns when everything the presses so far caused has been sent."""

    def __init__(self, name):
        self.name, self.bursts, self.wanted = name, 0, 0

    def router(self, on_events, on_status=None):
        def done(addr, events):
            on_events(addr, events)
            if addr is not None:
                self.bursts += 1
        # LEARN's and FILM's presses do nothing to the rig: neither run practices here
        self.r = fr.Router(on_events=done, on_status=on_status, source=PEDAL, dest=(RIG, "FCB"), name=f"Walk {self.name} {TAG}", watch=False)
        self.r._pedal = lambda action: ("shorts", action)
        return self.r

    def settle(self, n):
        self.wanted += n
        end = time.monotonic() + 5
        while self.bursts < self.wanted:
            if time.monotonic() > end:
                sys.exit(f"{self.name}: a press got lost")
            time.sleep(0.001)
        self.after()

    def stop(self):
        self.r.stop()
        self.r.closed.wait(3)


class Helper(Python):
    def __init__(self):
        super().__init__("helper")
        fr.router_class = lambda: self.router
        qr.signal = type("S", (), {"SIGTERM": 15, "signal": staticmethod(lambda *a: None)})
        start = qr.start_router

        def started(work):
            self.work = work
            return start(work)
        qr.start_router = started
        self.t = threading.Thread(target=qr.helper, daemon=True)
        self.t.start()
        end = time.monotonic() + 10  # a busy laptop takes its time
        while not hasattr(self, "r") and time.monotonic() < end:
            time.sleep(0.05)
        self.r.ready.wait(5)
        self.after()

    def after(self):
        """A burst of no events that says when its turn has come."""
        seen = threading.Event()

        class Mark:
            def __iter__(self):
                seen.set()
                return iter(())
        self.work.put(Mark())
        if not seen.wait(10):
            sys.exit("helper: stuck")


class Mood(Python):
    """GuitarMood's own parts, without its window: the engine's queue and the board's state."""

    def __init__(self):
        super().__init__("GuitarMood")
        from guitarmood import engine
        from guitarmood.board import Board
        from guitarmood.state import RigState
        self.engine = engine.Engine(lambda s: None, lambda e: None, lambda d: None)
        self.engine.port, self.engine.in_app_tuner = rig.address, True
        self.engine._take_preview = lambda seen: seen.set()
        self.state = RigState(Board())
        self.engine.on_event = lambda ev: (a := self.state.feed(ev)) and self.engine.act(a)
        qr.send_song(rig.address, min(self.engine.settings), self.engine.settings)  # as _bring_up starts a rig
        threading.Thread(target=self.engine._act_loop, daemon=True).start()
        self.router(self.engine._routed)
        threading.Thread(target=self.r.run, daemon=True).start()
        self.r.ready.wait(5)

    def after(self):
        seen = threading.Event()
        self.engine.actions.put(("preview", seen))
        if not seen.wait(10):
            sys.exit("GuitarMood: stuck")


class Blood(Python):
    command = ["rig", "helper"]

    def __init__(self, more=()):
        super().__init__("Blood")
        env = {**os.environ, "RIG_REPO": str(REPO), "FCB_ROUTER": "blood"}
        self.log = open(SCRATCH / "blood.txt", "w")
        self.p = subprocess.Popen([APP, *self.command, "--state", str(STATE), "--own", f"Walk Blood {TAG}", "--pedal", PEDAL, "--rig", RIG, *more, *os.environ.get("EFFECTS_MORE", "").split()], env=env, stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=self.log, text=True, start_new_session=True)
        self.linked = threading.Event()
        threading.Thread(target=self.read, daemon=True).start()
        if not self.linked.wait(20):
            sys.exit(f"Blood: it didn't start, see {self.log.name}")

    def read(self):
        for line in self.p.stdout:
            self.log.write(line)
            self.log.flush()
            if line.startswith("status links 1 1"):
                self.linked.set()
            if line.startswith("event ") and not line.startswith("event -"):
                self.bursts += 1

    def after(self):
        pass

    def tell(self, line):
        self.p.stdin.write(line + "\n")
        self.p.stdin.flush()

    def stop(self):
        os.killpg(self.p.pid, 15)
        self.p.wait(5)
        self.log.close()


class Clicks(Blood):
    """The window's router, and its line for a switch that is clicked."""

    command = ["router", "run", "--hooks", "--repo", str(REPO), "--program", APP]

    def press(self, at):
        self.tell("press %d %d" % at)


def walk():
    """[(what, presses at once)]"""
    presets = [(b, s) for b in range(10) for s in range(1, 6)]
    out = [((b, s), [(b, s)]) for b in range(10) for s in (*range(1, 11), 6, 7, 8, 9, 10)]
    for at in presets:
        out += [(at, [at]), (("again", at), [at])]
    for at in presets:  # the last preset's effects turned, one more each time round, and then this one
        for sw in (7, 8, 9)[:1 + (at[0] + at[1]) % 3]:
            out.append((("stomp", at[0], sw), [(at[0], sw)]))
        out.append((at, [at]))
    for a, b in zip(presets, presets[7:]):
        out.append((("quick", a, b), [a, b]))
        out.append((("quick", b, b), [b, b]))
    return out


def run(player):
    rows = [("start", rig.heard(0.8 if isinstance(player, Blood) else 0.0) + rig.heard(1.8))]
    for what, at in walk():
        for a in at:
            press(player, a)
        player.settle(len(at))
        rows.append((what, rig.heard()))
    rig.crash()  # and is back
    time.sleep(1.5)
    rig.plug()
    rig.ready()
    if isinstance(player, Mood):
        player.engine.port = rig.address
    rows.append(("rig back", rig.heard(4.0) + rig.heard(2.0)))
    for what, at in walk()[:30]:
        press(player, at[0])
        player.settle(1)
        rows.append((("after the crash", what), rig.heard()))
    player.stop()
    time.sleep(0.3)
    return rows


def parts(events):
    """The router's own messages, and what's sent beside them."""
    extra = [e for e in events if e[0] == "cc" and e[1] == 0 and (e[2] in SONG or e[2] == MUTE)]
    return [e for e in events if e not in extra], extra


class Model:
    """What plays, from what the rig has heard. A heavy preset sets TONE3000's own switches and the effects section, SW8 brings its
    scene's own delay and modulation, and a knob that's kept is there at the preset's next load."""

    HOST = {20: 105, 21: 106, 92: 107, 25: 116}
    OWN = {22, 23, 24, 26, 31}

    def __init__(self):
        self.pcs, self.ccs, self.over, self.fx, self.kept, self.fine = {}, {}, set(), {}, {}, 0
        self.pitch, self.bend, self.stage = CONFIG_PITCH, 8192, {115: 0, 118: 0}

    def scene(self, lead):
        p = PRESETS.get(self.pcs.get(0), {})
        self.fx = {110: 127 * lead, **({k: 127 * v for k, v in ((40, p["scenes"][lead]["delay"]), (20, p["scenes"][lead]["mod"]))} if "scenes" in p else {}),
                   **self.kept.get((self.pcs.get(0), lead), {})}

    def hear(self, events):
        for kind, ch, *rest in events:
            if kind == "pitch":
                self.pitch = ch
            elif kind == "pb":
                self.bend = rest[0]
            elif kind == "pc":
                self.pcs[ch] = rest[0]
                if ch == 0:
                    self.over -= self.OWN
                    self.scene(0)
            elif kind == "c14":
                self.ccs[ch, rest[0]] = rest[1]
            elif kind == "cc" and ch == fx.CHANNEL:
                cc, v = rest
                if cc == fx.CC_LEAD:
                    self.scene(int(v > 63))
                elif cc == fx.CC_STORE:
                    self.kept[self.pcs.get(0), int(self.fx[110] > 0)] = {k: v for k, v in self.fx.items() if k not in (110, 40, 20)}
                elif cc == fx.CC_FINE:
                    self.fine = v
                else:
                    self.fx[cc] = v if cc in (40, 20) else (v, self.fine)
                    self.fine = 0
            elif kind == "cc" and ch == 0 and (rest[0] in self.HOST or rest[0] in self.OWN):
                self.over ^= {rest[0]} if rest[1] > 63 else set()
            elif kind == "cc" and ch == 0 and rest[0] in self.stage:
                self.stage[rest[0]] = rest[1]
            elif kind == "cc" and rest[0] != 28:  # the tuner's tap
                self.ccs[ch, rest[0]] = rest[1]
                self.over -= {k for k, v in self.HOST.items() if ch == 0 and v == rest[0]}
        return self

    def plays(self):
        own = {k: v for k, v in self.kept.items() if k[0] == self.pcs.get(0)}  # another preset's knobs are in its file: the next start has them
        return copy.deepcopy({"presets": self.pcs, "controllers": {k: v for k, v in self.ccs.items() if v or k in SONG}, "over": self.over, "fx": self.fx, "kept": own,
                              "pitch": self.pitch, "bend": self.bend, "whammy": self.stage})


LAYOUT = json.loads(subprocess.run([sys.executable, str(REPO / "rig.py"), "layout"], capture_output=True, text=True, check=True).stdout)
PRESETS = {int(k): v for k, v in LAYOUT["fx"].items()}
table = {(b, s): [tuple(e) for e in ev] for b, s, ev in LAYOUT["layout"]}


def crash(player, model, times=1, ready=True):
    """The rig goes and comes back. -> what a fresh one has heard then"""
    for i in range(times):
        rig.crash()
        time.sleep(1.2)
        rig.plug()
        time.sleep(1.2)  # up as a port, and its plugins not yet
        early = rig.heard()
        if early:
            bad.append(("told before it was up", what, early))
    rig.ready()
    at, events = time.monotonic(), []
    while time.monotonic() < at + 1.0:
        events += rig.heard(0.05)
    fresh = Model().hear(events)
    if fresh.plays() != model.plays():
        bad.append((what, model.plays(), fresh.plays()))
    return fresh


if PART in ("all", "walk"):
    runs = {}
    for make in (Helper, Mood, Blood, Clicks):
        t = time.monotonic()
        runs[make.__name__] = run(make())
        print(f"{make.__name__}: {len(runs[make.__name__])} steps, {sum(len(e) for _, e in runs[make.__name__])} messages, {time.monotonic() - t:.0f} s", flush=True)

    new = runs["Blood"]
    settings = qr.song_settings()
    for name in ("Helper", "Mood"):
        old, bad, quick = runs[name], [], 0
        for (what, a), (_, b) in zip(old, new):
            if what == "rig back":  # more than Python, on purpose: below
                continue
            if what == "start":  # and at the start: Python sends the song, and the whammy at rest
                a, b = [e for e in a if e not in b], []
            if what[0] == "quick":  # today two processes race, so only each one's own order is known
                quick += 1
                a, b = parts(a), parts(b)
            if a != b:
                bad.append(f"{what}\n        Python {a}\n        Blood  {b}")
        check(f"{len(old)} steps as {name}'s, in order ({quick} of two presses at once)", not bad and len(old) == len(new), f"{len(bad)} differ\n      " + "\n      ".join(bad[:4]))

    clicks = runs["Clicks"]
    bad = [f"{a[0]}\n        pedal {a[1]}\n        click {b[1]}" for a, b in zip(new[1:], clicks[1:]) if a != b]  # the first song is `rig send-song`'s, for the window
    check(f"{len(clicks) - 1} steps clicked as on the pedal, in order, once each", not bad and len(new) == len(clicks), f"{len(bad)} differ\n      " + "\n      ".join(bad[:4]))

    songs = [e for what, events in new for e in events if e[0] == "pc" and e[1] == 0 and e[2] in settings]
    bad = []
    for what, events in new:
        for i, e in enumerate(events):
            if e[0] == "pc" and e[1] == 0 and e[2] in settings:
                until = next((k for k in range(i + 1, len(events)) if events[k][:2] == ("pc", 0)), len(events))
                ms, scale = settings[e[2]]
                want = [("cc", 0, 85, round(ms / 1000 * 127))] + [("cc", 0, c, qr.scale_cc(scale)) for c in (86, 87, 88)]
                if parts(events[i:until])[1] != want:
                    bad.append((what, events[i:until]))
    check(f"{len(songs)} song presets, each with its own echo and harmony before the next preset", songs and not bad, str(bad[:2]))

    # a song change turns off each toggle the DAW holds (experiments D121); the effects on SW7 to SW9 start again with the PC, in the host
    off, bad, on = set(qr.EFFECT_STATE.values()), [], 0
    for what, events in new:
        if not (isinstance(what, tuple) and len(what) == 2 and isinstance(what[0], int) and what[1] <= 5 and any(e[:2] == ("pc", 0) for e in events)):
            continue
        on += 1
        after = events[next(i for i, e in enumerate(events) if e[:2] == ("pc", 0)):]
        if {e[2] for e in after if e[0] == "cc" and e[1] == 0 and e[2] in off and e[3] == 0} != off:
            bad.append((what, events))
    check(f"{on} preset presses, each with every toggle switched off", on > 40 and not bad, str(bad[:2]))

    # the router ends by itself: the helper ends with it, badly, and systemd starts both again
    last = Blood()
    children = [int(p) for p in subprocess.run(["pgrep", "-P", str(last.p.pid)], capture_output=True, text=True).stdout.split()]
    for p in children:
        os.kill(p, 9)
    check("a router that ends takes the helper with it, for systemd to start both again", len(children) == 1 and last.p.wait(5) == 1)

if PART in ("all", "crash"):
    one = Clicks()
    one.tell("begin")
    one.tell("start")
    time.sleep(1.8)
    model = Model().hear(rig.heard())
    bad, n = [], 0
    scenes = [(b, s) for (b, s), ev in table.items() if s <= 5 and any(e[:2] == ("pc", 0) for e in ev)]
    some = [next(a for a in scenes if a[0] == b) for b in sorted({a[0] for a in scenes})]
    for k, at in enumerate(some[:6]):
        each = [(), (6,), (7,), (8,), (9,), (6, 7, 8, 9)] if k < 2 else [(6, 7, 8, 9)]
        for on in each:
            what = (at, on)
            for sw in (at[1], *on):
                one.press((at[0], sw))
                one.settle(1)
                model.hear(rig.heard())
            model = crash(one, model)
            n += 1
    check(f"after {n} crashes, each effect on alone and all together, the rig plays as it did", not bad, str(bad[:2]))

    bad, what = [], "two crashes in a row, the second before the rig was up, with the tuner on, the volume down and a knob turned"
    at = some[1]
    for a in (at, (at[0], 9)):
        one.press(a)
        one.settle(1)
    pedal.send(("cc", 0, fr.VOLUME_CC, 40))
    one.tell("send cc 11 110 0;cc 11 40 0;cc 11 20 0;cc 11 119 5;cc 11 41 77;cc 11 118 127;cc 11 110 0;cc 11 40 127;cc 11 20 0")
    one.press((at[0], 10))
    one.settle(1)
    time.sleep(0.6)  # the volume glides
    model.hear(rig.heard())
    again = crash(one, model, times=2)
    check(what, not bad, str(bad[:2]))
    bad, what = [], "and a third one after that"
    crash(one, again)
    check(what, not bad and again.ccs.get((0, MUTE)) == 127 and (0, fr.VOLUME_CC) in again.ccs and again.kept, str(bad[:2]))
    bad, what = [], "a preset pressed while the rig is away plays when it's back"
    rig.crash()
    time.sleep(1.2)
    one.press(some[2])
    one.settle(1)
    rig.plug()
    rig.ready()
    events = rig.heard(3.0) + rig.heard(1.0)
    check(what, next(e for e in table[some[2]] if e[0] == "pc") in events, str(events))
    one.stop()

if PART in ("all", "start"):
    import guitars
    folder = guitars.user_dir()
    assert folder.is_relative_to(SCRATCH)

    def calibrated(gain, job="whammy"):
        guitars.save({"id": "made-up", "name": "Made up", "exp_a": job, "match": {"gain_db": gain, "eq_db": [1, -2, 0, 0, 3, 0]}, "gate": {"threshold_db": -60.0}})
        return [("cc", 0, cc, v) for cc, v in guitars.input_ccs(guitars.get("made-up"))]

    mine = calibrated(-4.0)
    guitars.set_active("made-up")
    one = Clicks()
    one.tell("begin\nstart")
    time.sleep(1.5)
    said = rig.heard(0.5)
    model = Model().hear(said)
    songs = qr.song_settings()
    ms, scale = songs[min(songs)]
    song = [("cc", 0, 85, round(ms / 1000 * 127)), *(("cc", 0, c, qr.scale_cc(scale)) for c in (86, 87, 88))]
    want = [*mine, ("cc", 0, 118, 127), ("cc", 0, 115, 127), ("pitch", CONFIG_PITCH), ("pc", 0, min(songs)), *song]
    check("the first start: the guitar, EXP A, the pitch, the preset and the song, once each", all(said.count(e) == 1 for e in want), str([e for e in want if said.count(e) != 1]))

    def moment(what, sure=lambda m: True):
        """What the rig has heard so far is what it must have again."""
        global model, bad
        bad = []
        model.hear(rig.heard())
        model = crash(one, model)
        check(what, not bad and sure(model), str(bad[:2]) + str(model.plays() if not bad else ""))

    now = lambda m, ccs: all(m.ccs.get(e[1:3]) == e[3] for e in ccs)
    crash.__globals__["what"] = "start"
    moment("a calibrated guitar's match and gate, the bar and its arm", lambda m: now(m, mine) and m.stage == {115: 127, 118: 127})

    # calibrated again, and the rig gone in that moment: nobody has told it, and the newest is what it gets
    mine = calibrated(5.0)
    model.hear(mine)
    moment("a guitar calibrated at the moment of the crash", lambda m: now(m, mine))

    pedal.send(("cc", 0, fr.EXP_A_CC, 0))
    time.sleep(0.5)
    model.hear(rig.heard())
    held = model.bend
    moment("the bar held down through the crash", lambda m: m.bend == held != 8192)
    pedal.send(("cc", 0, fr.EXP_A_CC, 127))
    time.sleep(0.5)
    one.tell("arm")
    time.sleep(0.3)
    moment("the bar let go of with SW6", lambda m: m.stage == {115: 0, 118: 127} and m.bend == 8192)

    # the owner's press, and the rig gone before its state file says so
    rig.slow = True
    one.tell("pitch 3")
    time.sleep(0.3)
    moment("a pitch the rig never said it had", lambda m: m.pitch == 3)
    time.sleep(1.5)  # its state file still says the config's
    moment("and again, while the new rig's file still says the old one", lambda m: m.pitch == 3)
    rig.slow = False
    rig.say()
    time.sleep(1.5)
    rig.pitch = 1  # by the Python retune, not through this router
    rig.say()
    time.sleep(1.5)
    model.pitch = 1
    moment("a pitch someone else moved", lambda m: m.pitch == 1)

    # EXP B still on its way
    pedal.send(("cc", 0, fr.VOLUME_CC, 127))
    time.sleep(0.6)
    rig.heard()
    pedal.send(("cc", 0, fr.VOLUME_CC, 30))
    time.sleep(0.03)
    rig.crash()
    time.sleep(1.2)
    rig.plug()
    rig.ready()
    low = Model().hear(rig.heard(2.5) + rig.heard(0.5))
    pedal.send(("cc", 0, fr.VOLUME_CC, 31))  # one step on: it's where it would have been
    time.sleep(0.6)
    last = rig.heard()
    after = Model().hear(last)
    a, b = low.ccs.get((0, fr.VOLUME_CC)), after.ccs.get((0, fr.VOLUME_CC))
    check("EXP B gliding when the rig went: it's where the pedal is", a and b and 0 < b - a < 400, f"{a} {b}")
    model = low.hear(last)

    one.press((0, 10))
    one.settle(1)
    moment("the tuner's mute, straight after SW10", lambda m: m.ccs.get((0, MUTE)) == 127)
    said = one.p and rig.heard()
    one.press((0, 10))
    one.settle(1)
    model.hear(rig.heard())
    moment("and off again", lambda m: not m.ccs.get((0, MUTE)))

    # a switch that turns something over, pressed when the new rig's port is there and its plugins aren't: it reads both later
    turns = next((b, s) for (b, s), ev in table.items() if s > 6 and any(e[:2] == ("cc", 0) and e[2] in Model.HOST.keys() | Model.OWN for e in ev))
    one.press((turns[0], 1))
    one.settle(1)
    model.hear(rig.heard())
    rig.crash()
    time.sleep(1.2)
    rig.plug()
    time.sleep(1.3)
    one.press(turns)
    one.settle(1)
    early = rig.heard()
    rig.ready()
    fresh = Model().hear(early + rig.heard(1.5) + rig.heard(0.3))
    model.hear([e for e in table[turns] if e[0] == "cc" and e[1] == 0])
    check(f"a switch pressed while the new rig isn't up yet, {turns}: turned over once", fresh.over == model.over and fresh.over, f"{fresh.over} {model.over}")

    # another guitar, with the wah
    model = fresh
    mine = calibrated(2.0, "wah")
    time.sleep(3)
    moment("a guitar whose EXP A is the wah", lambda m: now(m, mine) and m.stage == {115: 0, 118: 0} and m.bend == 8192)
    one.stop()
    time.sleep(0.5)
    rig.heard()

    # the rig's own helper: a rig that has just started hears everything, and one that has played on hears no preset
    first = Blood()
    said = rig.heard(2.5) + rig.heard(0.5)
    check("the helper beside a rig that has just started: everything", ("pc", 0, min(songs)) in said and all(e in said for e in [*mine, *song]), str(said))
    pedal.send(fr.address(*turns[:1], 2))
    time.sleep(0.5)
    rig.heard()
    first.stop()
    rig.fx = {"preset": 5, "lead": False, "params": {}}
    rig.say()
    second = Blood()
    time.sleep(2.5)  # joining counts as an event of its own
    said = rig.heard()
    check("the helper again beside the same rig: the guitar, and neither a preset nor a song", all(e in said for e in mine) and not [e for e in said if e[0] == "pc" or e in song], str(said))
    second.stop()

print(f"{wrong} wrong")
sys.exit(1 if wrong else 0)
