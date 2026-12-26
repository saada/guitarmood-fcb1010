"""Inside take.sh's box: `take.py files` or `take.py late`. Every sound, song and Section here is made up."""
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

import numpy as np

sys.path.insert(0, "/repo")
HOME, BIN = Path("/t/home"), Path("/t/bin")
SESSION = HOME / "Music/fcb-rig"
SHORTS = SESSION / "shorts"
CLIENT = "rigd-take-test"
OUT = "Scarlett 2i2 3rd Gen Headphones / Line 1-2"  # the name alone: what's behind it plays to nowhere
ENV = {**os.environ, "GUITARMOOD_TAKE_CLIENT": CLIENT, "RIG_HOST": "blood"}
CUE, END, RATE = 2.0, 5.0, 48000
checks = wrong = 0


def ok(what, good, more=""):
    global checks, wrong
    checks += 1
    wrong += not good
    print(f"{'ok   ' if good else 'WRONG'} {what} {more if not good or more else ''}".rstrip(), flush=True)
    return good


def until(what, limit=8.0):
    end = time.monotonic() + limit
    while time.monotonic() < end:
        if x := what():
            return x
        time.sleep(0.02)
    return None


def wav(path):
    """-> (the head's bytes, the samples a channel each)"""
    b = Path(path).read_bytes()
    n = int.from_bytes(b[64:68], "little")
    ch = int.from_bytes(b[22:24], "little")
    return b[:68], np.frombuffer(b[68:68 + n - n % (4 * ch)], "<f4").reshape(-1, ch), len(b)


def state():
    try:
        return json.loads((SESSION / "rigd/state.json").read_text())
    except (OSError, ValueError):
        return {}


def running(name):
    return subprocess.run(["pgrep", "-x", name], capture_output=True, text=True).stdout.split()


def mmc(*commands):
    port = next(x.split()[1].rstrip(":") for x in subprocess.run(["aconnect", "-l"], capture_output=True, text=True).stdout.splitlines() if x.startswith("client") and CLIENT in x)
    for c in commands:
        subprocess.run(["aseqsend", "-p", f"{port}:0", "F0", "7F", "7F", "06", c, "F7"], check=True)
        time.sleep(0.1)


def nothing_left(what):
    until(lambda: not running("mpv") and not state().get("recording") and not running("guitarmood"), 6)
    ok(f"{what}: no player and no recorder is left", not running("mpv") and not state().get("recording") and not running("guitarmood"),
       str((running("mpv"), state().get("recording"), running("guitarmood"))) if running("mpv") or state().get("recording") or running("guitarmood") else "")


class Rig:
    def __init__(self, config):
        self.p, self.env = None, {}
        self.config = config

    def start(self):
        d = SESSION / "rigd"
        d.mkdir(parents=True, exist_ok=True)
        (d / "config.json").write_text(json.dumps(self.config))
        (d / "state.json").unlink(missing_ok=True)
        self.log = open("/t/rigd.log", "a")
        self.p = subprocess.Popen([str(BIN / "rigd"), "run", str(d / "config.json")], stdout=self.log, stderr=subprocess.STDOUT, env={**os.environ, **self.env})
        if not until(lambda: CLIENT in subprocess.run(["aconnect", "-l"], capture_output=True, text=True).stdout and state(), 20):
            sys.exit("rigd didn't start:\n" + Path("/t/rigd.log").read_text()[-2000:])
        for side in ("l", "r") if not self.config["instances"] else ():  # no amp here: the guitar goes straight into the bus
            until(lambda: subprocess.run(["pw-link", "guitar:out", f"rigd-bus:in_{side}"], capture_output=True).returncode == 0, 5)
        time.sleep(0.5)

    def stop(self, sig=signal.SIGINT):
        self.p.send_signal(sig)
        self.p.wait(10)


def world(loop_s=10):
    for d in (SHORTS / "sections", HOME / "Projects/shorts/records", HOME / ".config/guitarmood", HOME / ".local/share"):
        d.mkdir(parents=True, exist_ok=True)
    rnd = np.random.default_rng(7)
    t = np.arange(loop_s * RATE) / RATE
    guitar = (0.2 * np.sin(2 * np.pi * (90 + 40 * t) * t) + 0.02 * rnd.standard_normal(len(t))).astype("<f4")
    Path("/t/guitar.f32").write_bytes(guitar.tobytes())
    song = np.stack([0.25 * np.sin(2 * np.pi * (300 + 50 * t) * t), 0.25 * np.sin(2 * np.pi * (500 - 20 * t) * t)], 1) + 0.03 * rnd.standard_normal((len(t), 2))
    record = HOME / "Projects/shorts/records/paper lanterns.flac"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(RATE), "-ac", "2", "-i", "-", str(record)], input=song.astype("<f4").tobytes(), check=True)
    s = {"name": "Paper Lanterns: Solo", "record": str(record), "cue": CUE, "end": END}
    (SHORTS / "sections/lanterns.json").write_text(json.dumps(s))
    (SHORTS / "section.json").write_text(json.dumps(s))
    (SHORTS / "angles.json").write_text("[]")
    # on the clock the rig is on: the owner's player and rig share one interface. With a clock of its own, wiring the player joins two, and
    # that costs the rig a cycle
    subprocess.run(["pw-cli", "create-node", "adapter", "{ factory.name=support.null-audio-sink node.name=interface node.description=\"%s\" media.class=Audio/Sink "
                    "object.linger=true node.group=pipewire.dummy audio.position=[ FL FR ] }" % OUT], check=True, capture_output=True)
    return guitar


def player(cycles):
    p = subprocess.Popen([str(BIN / "guitar"), "/t/guitar.f32", "/t/heard.f32", str(cycles), CLIENT], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    p.stdout.readline()
    p.stdin.write("go\n")
    p.stdin.flush()
    return p


class One:
    """`guitarmood-film home:HOME one lanterns`, as the window runs it."""

    def __init__(self, **how):
        self.lines = []
        self.p = subprocess.Popen([str(BIN / "guitarmood-film"), f"home:{HOME}", "one", "lanterns"], stdout=subprocess.PIPE, text=True, env=ENV, **how)
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for x in self.p.stdout:
            self.lines.append(json.loads(x))

    def state(self):
        for x in reversed(self.lines):
            if "one" in x:
                return x["one"]["state"]
            if "error" in x:
                return "error"
        return "recording" if self.lines else ""

    def why(self):
        return next((x["one"]["why"] if "one" in x else x["error"] for x in reversed(self.lines) if "one" in x or "error" in x), "")

    def say(self, word):
        (SHORTS / "film/.word").write_text(word)

    def rolls(self):
        return until(lambda: state().get("recording"), 8)


def takes():
    d = SHORTS / "takes/paper-lanterns-solo"
    return sorted(x for x in d.iterdir() if x.is_dir() and not x.is_symlink()) if d.exists() else []


def whole(what, d, least=0.0):
    """Every WAV of a Take can be opened to its end, the three are as long as each other, and take.json names them."""
    info = json.loads((d / "take.json").read_text())
    names = info["audio"]
    got = [wav(d / n) for n in names]
    good = len(names) == 3 and all(int.from_bytes(h[4:8], "little") + 8 == 68 + x.size * 4 and x.size for h, x, _ in got) and len({len(x) for _, x, _ in got}) == 1
    long = len(got[0][1]) / RATE if got else 0
    return ok(f"{what}: three WAVs, whole and equally long, named in take.json", good and long >= least, f"{names} {long:.2f} s {[(n, x.shape) for (_, x, n) in got]}" if not good or long < least else f"({long:.2f} s)")


def by_python():
    import practice
    import qtractor_rig
    import rig_host
    rig_host.CLIENT = CLIENT
    qtractor_rig.QUANTUM = 512
    said = []
    p = practice.Practice(section=SHORTS / "section.json", notify=said.append, angles=[], cue=lambda: None, cues=lambda *a: None)
    print("     ", p.press("record"))
    until(lambda: p.take and p.take["state"] == "pending", 20)
    print("     ", *said)
    d = p.take["dir"]
    p.press("record")
    until(lambda: (d.parent / "keeper").is_symlink() and os.readlink(d.parent / "keeper") == d.name, 5)  # the last it does; it writes take.json in place
    p.close()
    return d


def follows(part, all_):
    """-> (whether every sample of `part` is the loop `all_`'s, in its order, and what was skipped). A busy laptop's audio server leaves out
    whole blocks of 512 for everyone, which isn't the files' doing (`late` counts that): the sound then goes on elsewhere in the loop, or
    a block is silent. Anything else, like one sample shifted, is wrong."""
    twice, k, skips = np.concatenate([all_, all_]), 0, 0
    while k < len(part):
        block = part[k:k + 512]
        at = next((int(i) for i in np.flatnonzero(all_ == block[0]) if np.array_equal(twice[i:i + len(block)], block)), None)
        if at is None:
            if np.any(block):
                return False, f"samples {k} to {k + len(block)} aren't the guitar's"
            skips, k = skips + 1, k + 512
            continue
        n = min(len(part) - k, len(all_))
        off = np.flatnonzero(twice[at:at + n] != part[k:k + n])
        if len(off) and off[0] % 512:
            return False, f"it leaves the guitar at sample {k + off[0]}, inside a block"
        skips += bool(len(off))
        k += int(off[0]) if len(off) else n
    return True, f"({skips} blocks skipped by the busy server)" if skips else ""


def told():
    """What the app says when it opens."""
    return json.loads(subprocess.run([str(BIN / "guitarmood-film"), f"home:{HOME}", "left"], capture_output=True, text=True, env=ENV).stdout)["left"]


def goes_missing(rig):
    print("== sound goes missing in the middle, as on a laptop that's too busy")
    f = SHORTS / "sections/lanterns.json"
    short = f.read_text()
    f.write_text(json.dumps(json.loads(short) | {"end": CUE + 6}))

    def rows():
        return json.loads(subprocess.run([str(BIN / "guitarmood-film"), f"home:{HOME}", "list"], capture_output=True, text=True, env=ENV).stdout)["takes"]

    def freeze(s):
        """The rig gets no processor for so long: the sound server goes on without it."""
        rig.p.send_signal(signal.SIGSTOP)
        time.sleep(s)
        rig.p.send_signal(signal.SIGCONT)

    def marked(what, d, least, most):
        n = json.loads((d / "take.json").read_text()).get("lost_s", 0)
        ok(f"{what}: take.json has the seconds that are missing", least <= n <= most, f"{n} s")
        row = next(x for x in rows() if x["dir"] == str(d))
        ok(f"{what}: among the Takes and on the phone it has failed", row.get("lost_s") == n and row["qc"]["state"] == "fail" and "of sound" in row["qc"]["line"], str(row["qc"]))
        return n
    one = One()
    one.rolls()
    time.sleep(1)
    freeze(1.0)
    until(lambda: one.state() == "pending", 15)
    d = takes()[-1]
    ok("it runs to the Section's end, and it's said", one.state() == "pending" and one.why().startswith("Lost ") and "of sound" in one.why(), str(one.lines[-1:]))
    whole("it", d, 4.0)
    n = marked("a second lost", d, 0.8, 1.4)
    one.say("stop")
    one.p.wait(5)
    ok("kept because the owner wants it, and said again", one.state() == "kept" and "of sound" in one.why(), str(one.lines[-1:]))
    marked("kept", d, n, n)
    one = One()
    one.rolls()
    time.sleep(1)
    freeze(0.6)
    time.sleep(0.5)
    one.say("stop")
    until(lambda: one.p.poll() is not None, 12)
    ok("a press ends one: it's said too", one.state() == "kept" and "of sound" in one.why(), str(one.lines[-1:]))
    marked("a press ends one", takes()[-1], 0.4, 1.0)
    one = One()
    one.rolls()
    time.sleep(0.5)
    freeze(0.6)
    time.sleep(0.5)
    one.p.send_signal(signal.SIGSTOP)
    os.kill(int(running("guitarmood")[0]), 9)
    one.p.kill()
    text = told()
    ok("both die in one: the app says that too when it opens", "of sound" in text, text)
    marked("both die in one", takes()[-1], 0.4, 1.0)
    keeper = SHORTS / "takes/paper-lanterns-solo/keeper"
    before = os.readlink(keeper)
    film = subprocess.Popen([str(BIN / "guitarmood-film"), f"home:{HOME}", "session", "lanterns"], stdout=subprocess.PIPE, text=True, env=ENV)
    said = []
    threading.Thread(target=lambda: said.extend(film.stdout), daemon=True).start()
    until(lambda: state().get("recording"), 8)
    time.sleep(1)
    freeze(0.6)
    until(lambda: any('"between"' in x for x in said), 15)
    ok("FILM goes on to the next Take, and says why this one doesn't count", any("of sound" in x and "never the keeper" in x for x in said) and any('"between"' in x for x in said), "".join(said[-2:])[:400])
    (SHORTS / "film/.word").write_text("stop")
    until(lambda: film.poll() is not None, 20)
    ok("and keeps nothing of it", os.readlink(keeper) == before and not json.loads((takes()[-1] / "take.json").read_text())["keeper"], "".join(said[-1:])[:300])
    f.write_text(short)
    nothing_left("sound missing")


def files(only=""):
    """All of it, or with `only` just the Takes that lose sound."""
    guitar = world(40)
    hands = player(48000 * 400 // 512)
    base = {"plugin": "", "guitar_port": "guitar:out", "out_ports": ["listener:in_l", "listener:in_r"], "seq_client": CLIENT, "record_dir": str(SESSION),
            "ccs": {"control_channel": 0, "select": 81, "tuner_mute": 29, "harmony": 25, "harmony_state": 116, "volume_msb": 7, "volume_lsb": 39}, "front": [], "instances": [], "bus": []}
    rig = Rig(base)
    rig.start()
    if only:
        goes_missing(rig)
        rig.stop()
        hands.stdin.close()
        hands.kill()
        return

    print("== the same Section by Python and by Blood")

    def clean(d):
        x = np.flatnonzero(np.abs(wav(next(d.glob("*Record_Print*")))[1]).max(1))
        return follows(wav(next(d.glob("*DI*")))[1][:, 0], guitar) == (True, "") and x[-1] - x[0] >= (END - CUE) * RATE - 2  # the player's own block too

    for _ in range(5):  # until the server skipped no block, or the songs can't be compared
        a = by_python()
        if clean(a):
            break
        until(lambda: not state().get("recording"), 5)  # or Python counts these three among the next Take's, which grew meanwhile
        time.sleep(1)
    for _ in range(5):
        one = One()
        until(lambda: one.state() in ("pending", "error"), 20)
        if one.state() == "error" or clean(takes()[-1]):
            break
        one.say("stop")
        one.p.wait(5)
    made = len(takes())
    ok("the Section ran out, and it waits for its word", one.state() == "pending" and one.why() == "", str(one.lines[-1:]))
    one.say("stop")
    one.p.wait(5)
    b = takes()[-1]
    if not ok("Blood made a Take of its own", b != a and one.state() == "kept", str(one.lines[-1:])):
        return  # or Python would be compared with itself
    pa, pb = json.loads((a / "take.json").read_text()), json.loads((b / "take.json").read_text())
    ok("take.json has the same fields in the same order", list(pa) == list(pb) and pa["section"] == {k: v for k, v in pb["section"].items() if k in pa["section"]}, f"\n{pa}\n{pb}" if list(pa) != list(pb) else "")
    plain = lambda n: re.sub(r"\d+", "N", n)  # noqa: E731
    ok("the same names", [plain(x) for x in pa["audio"]] == [plain(x) for x in pb["audio"]] and len(pa["audio"]) == 3, str((pa["audio"], pb["audio"])))
    ok("the same folders' form, and the keeper is the last kept", plain(a.name) == plain(b.name) and os.readlink(a.parent / "keeper") == b.name)
    whole("Python's", a, END - CUE)
    whole("Blood's", b, END - CUE)
    ok("no copy: the Take and the session share the files", all((b / n).stat().st_ino == (SESSION / n).stat().st_ino for n in pb["audio"]))
    A, B = ({plain(n): wav(d / n) for n in i["audio"]} for d, i in ((a, pa), (b, pb)))
    ok("the same format", all(A[n][0][8:60] == B[n][0][8:60] for n in A))
    di = "rig-DI-N.wav"
    for who, X in (("Python's", A), ("Blood's", B)):
        ok(f"{who} DI is the guitar, bit for bit", *follows(X[di][1][:, 0], guitar))
    ok("the rig's sound is the same samples as DI here, where no amp is between", all(np.array_equal(X["rig-Rig_Print-N.wav"][1][:, 0], X[di][1][:, 0]) for X in (A, B)))
    song = [X["rig-Record_Print-N.wav"][1] for X in (A, B)]
    first = [int(np.flatnonzero(np.abs(x).max(1) > 0)[0]) for x in song]
    last = [int(np.flatnonzero(np.abs(x).max(1) > 0)[-1]) + 1 for x in song]
    n = min(last[0] - first[0], last[1] - first[1])
    d = float(np.abs(song[0][first[0]:first[0] + n] - song[1][first[1]:first[1] + n]).max())
    ok("the song: the same length and the same samples", abs((last[0] - first[0]) - (last[1] - first[1])) <= 1 and d < 1e-6, f"{last[0] - first[0]} and {last[1] - first[1]} samples, {d:.1e} apart at most")
    ms = [1000 * x / RATE for x in (*first, *(len(s) - e for s, e in zip(song, last)))]
    # both look every 100 ms whether the song is over
    ok("it begins and ends as Python's: recording first, then the song, and a little after it", all(0 < x < 600 for x in ms), "ms before the song: {:.0f} and {:.0f}, after it: {:.0f} and {:.0f}".format(*ms))
    gains = json.loads((SHORTS / "practice-state.json").read_text())["gains"]
    ok("one level, measured once and kept", len(gains) == 1, str(gains))

    print("== each app opens the other's Take")
    import render
    found = render.audio_files(b)
    ok("Python finds Blood's three sounds and reads their length", all(found.values()) and all(abs(render.wav_seconds(f) - render.wav_seconds(found["di"])) < 1e-9 for f in found.values()), str(found) if not all(found.values()) else "")
    mine = json.loads(subprocess.run([str(BIN / "guitarmood-film"), f"home:{HOME}", "list"], capture_output=True, text=True, env=ENV).stdout)["takes"]
    ok("Blood lists them all, Python's too", len(mine) == made, f"{len(mine)} of {made}")

    print("== a press ends it early")
    one = One()
    one.rolls()
    time.sleep(1)
    one.say("stop")
    until(lambda: one.p.poll() is not None, 12)
    ok("kept", one.state() == "kept", str(one.lines[-1:]))
    whole("stopped after a second", takes()[-1], 0.9)
    nothing_left("stopped")
    early = 0
    for wait in (0, 0.1, 0.2, 0.3, 0.4, 0.5):  # before the player, while it's wired, as the host begins
        n = len(takes())
        one = One()
        until(lambda: one.lines, 5)
        time.sleep(wait)
        one.say("stop")
        until(lambda: one.p.poll() is not None, 12)
        if one.state() == "kept":
            whole(f"stopped {wait} s after the press, a short Take", takes()[-1], 0.05)
        else:
            early += ok(f"stopped {wait} s after the press, before it began: no Take, and it's said", "before it began" in one.why() and len(takes()) == n, str(one.lines[-1:]))
        nothing_left(f"stopped after {wait} s")
    print(f"      {early} of 6 were stopped before they began")

    print("== two presses of Record")
    n = len(takes())
    one = One()
    one.rolls()
    two = One()
    until(lambda: two.p.poll() is not None, 12)
    ok("the second is refused", two.state() == "error" and "recording already" in two.why(), two.why())
    ok("and the first records on", one.state() == "recording" and state().get("recording") is True)
    until(lambda: one.state() == "pending", 10)
    one.say("redo")
    until(lambda: one.p.poll() is not None, 5)
    ok("discarded: it's in the trash, and no Take of either is left", len(takes()) == n and one.state() == "discarded", f"{n} {len(takes())} {one.lines[-1:]}")
    nothing_left("two presses")

    print("== killed with -9")
    one = One()
    one.rolls()
    time.sleep(1)
    one.p.kill()
    nothing_left("the app's program dies")
    until(lambda: not (SHORTS / "film/.recording").read_text(), 8)
    whole("and its Take", takes()[-1], 0.9)
    one = One()
    one.rolls()
    time.sleep(1)
    os.kill(int(running("guitarmood")[0]), 9)
    until(lambda: one.state() == "pending", 15)
    ok("the recorder dies: the Take waits for its word, and says why", one.state() == "pending" and "recorder stopped" in one.why(), str(one.lines[-1:]))
    whole("and its Take", takes()[-1], 0.9)
    nothing_left("the recorder dies")
    one.say("stop")
    one.p.wait(5)
    one = One()
    one.rolls()
    time.sleep(1)
    one.p.send_signal(signal.SIGSTOP)  # so neither sees the other go
    rec = int(running("guitarmood")[0])
    os.kill(rec, 9)
    one.p.kill()
    until(lambda: not running("mpv"), 0.8)  # the Section has 2 s to go
    ok("both die: the player went with them", not running("mpv"))
    d = takes()[-1]
    ok("the host still records, and the Take has no sound yet", state().get("recording") is True and json.loads((d / "take.json").read_text())["audio"] == [])
    subprocess.run([str(BIN / "guitarmood-film"), f"home:{HOME}", "sections"], capture_output=True, env=ENV)
    nothing_left("the app opens again")
    whole("and the Take that was left behind", d, 1.0)

    print("== both die, and the app doesn't open again")

    def both_die():
        """-> the Take they leave"""
        one = One()
        one.rolls()
        time.sleep(0.5)
        one.p.send_signal(signal.SIGSTOP)  # so neither sees the other go
        os.kill(int(running("guitarmood")[0]), 9)
        one.p.kill()
        return takes()[-1]

    def by_itself(what, d, why, least, most, says):
        ok(f"{what}: rigd says why it ended", Path("/t/rigd.log").read_text().rstrip().split("\n")[-2:] == [f"rigd: the take ends: {why}", "rigd: take saved"], Path("/t/rigd.log").read_text()[-300:])
        ok(f"{what}: disarmed, so the next play doesn't record", state()["armed"] is False)
        text = told()
        whole(what, d, least)
        long = wav(next(d.glob("*DI*")))[1]
        ok(f"{what}: it's as long as that took", least <= len(long) / RATE <= most, f"{len(long) / RATE:.1f} s")
        ok(f"{what}: with the guitar in it to the end", *follows(long[:, 0], guitar))
        ok(f"{what}: the app says it, once", text.startswith("GuitarMood stopped while Take ") and says in text and told() == "", text)
    t = time.monotonic()
    d = both_die()
    time.sleep(20)
    ok("after 20 s it still records: a busy moment ends nothing", state().get("recording") is True)
    until(lambda: not state().get("recording"), 20)
    ok("after 30 s it has ended", 29 < time.monotonic() - t < 36, f"{time.monotonic() - t:.1f} s")
    by_itself("nobody there", d, "nobody has said to go on for 30 s", 29, 34, "seconds are in Takes")

    print("== a Section of 33 s, with the recorder there: nothing cuts it")
    f = SHORTS / "sections/lanterns.json"
    short = f.read_text()
    f.write_text(json.dumps(json.loads(short) | {"end": CUE + 33}))
    one = One()
    until(lambda: one.state() == "pending", 45)
    ok("it runs to its end", one.state() == "pending" and one.why() == "", str(one.lines[-1:]))
    one.say("stop")
    one.p.wait(5)
    whole("and it", takes()[-1], 33.0)
    f.write_text(short)

    print("== recorded by others, who say nothing: as before")
    mmc("06", "02")
    time.sleep(33)
    ok("after 33 s it still records", state().get("recording") is True)
    mmc("01", "07")
    until(lambda: not state().get("recording"), 5)
    ok("until it's told to stop", state().get("recording") is False)

    goes_missing(rig)

    print("== the longest Take")
    rig.stop()
    rig.env = {"RIGD_TAKE_MOST": "2"}
    rig.start()
    d = both_die()
    until(lambda: not state().get("recording"), 10)
    by_itself("as long as a Take gets", d, "it's as long as a take gets", 1.9, 2.5, "seconds are in Takes")
    one = One()
    one.rolls()
    until(lambda: one.state() == "pending", 10)
    ok("with the app there, it hears that the rig ended it", one.state() == "pending" and "The rig stopped recording" in one.why(), str(one.lines[-1:]))
    one.say("stop")
    one.p.wait(5)
    whole("and it", takes()[-1], 1.9)
    rig.stop()
    rig.env = {}
    rig.start()

    print("== the rig dies in the middle")
    one = One()
    one.rolls()
    time.sleep(2)
    rig.stop(signal.SIGKILL)
    until(lambda: one.state() == "pending", 15)
    ok("the Take ends there, and says why", one.state() == "pending" and "The rig stopped" in one.why(), str(one.lines[-1:]))
    whole("what it had is a Take", takes()[-1], 1.0)
    i = json.loads((takes()[-1] / "take.json").read_text())["audio"]
    x = {plain(n): wav(takes()[-1] / n)[1] for n in i}
    ok("and its samples are right to the last one", *follows(x[di][:, 0], guitar))
    ok("no player is left", not running("mpv"))
    one.say("stop")
    one.p.wait(5)
    n = len(takes())
    one = One()
    until(lambda: one.p.poll() is not None, 8)
    ok("with the rig off nothing records, and it says so", one.state() == "error" and "The rig is off" in one.why() and len(takes()) == n, one.why())

    print("== a full disk")
    rig.start()
    free = lambda: shutil.disk_usage(SESSION).free  # noqa: E731
    fill = lambda name, left: subprocess.run(["fallocate", "-l", str(free() - left), str(HOME / name)], check=True)  # noqa: E731
    d = both_die()
    fill("big", 1_900_000_000)
    until(lambda: not state().get("recording"), 5)
    by_itself("both die on a disk that fills", d, "the disk is almost full", 0.5, 6, "The disk is almost full: make room")
    (HOME / "big").unlink()
    one = One()
    one.rolls()
    fill("big", 1_900_000_000)
    until(lambda: one.state() == "pending", 15)
    ok("almost full in the middle: it ends while there's room", one.state() == "pending" and "disk is almost full" in one.why(), str(one.lines[-1:]))
    whole("and is a Take", takes()[-1], 0.5)
    one.say("stop")
    one.p.wait(5)
    n = len(takes())
    one = One()
    until(lambda: one.p.poll() is not None, 8)
    ok("almost full before: refused, no Take", one.state() == "error" and "make room" in one.why() and len(takes()) == n, one.why())
    (HOME / "big").unlink()
    one = One()
    one.rolls()
    time.sleep(1.2)
    fill("big", 40_000_000)  # it takes a moment, in which the Take grows
    fill("rest", 200_000)
    until(lambda: one.state() in ("pending", "error"), 15)
    d = takes()[-1]
    ok("full at once: it says so", "disk" in one.why(), str(one.lines[-1:]))
    (HOME / "big").unlink()
    (HOME / "rest").unlink()
    one.say("stop")
    until(lambda: one.p.poll() is not None, 12)
    ok("with room again it's kept", one.state() == "kept", str(one.lines[-1:]))
    whole("and what fitted is a Take", d, 0.5)
    x = {plain(n): wav(d / n)[1] for n in json.loads((d / "take.json").read_text())["audio"]}
    ok("with the right samples", *(follows(x[di][:, 0], guitar) if x else (False, "")))
    nothing_left("a full disk")

    print("== started where an interrupt is ignored, as from a script")
    one = One(preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_IGN))
    one.rolls()
    time.sleep(0.5)
    one.say("stop")
    until(lambda: one.p.poll() is not None, 12)
    ok("it stops all the same", one.state() == "kept", str(one.lines[-1:]))
    whole("and is a Take", takes()[-1], 0.4)
    nothing_left("a script's")
    rig.stop()
    hands.stdin.close()
    hands.kill()


# Said before the first run (experiments D146). LATE: cycles in which one of rigd's clients wasn't done in time; WORST: ms from a
# client's wake-up to its end, endure.sh's own; MORE: ms that a Take may add to the slowest 1 % of the cycles.
LATE, WORST, MORE = 0, 7.0, 0.5
EARS = 2.0  # % of a core for both taps; D64 found 0.5 for the Python's


def ears(on, tapped):
    """The doctor's two taps on the sound (app/silence.blood), as GuitarMood keeps them beside the rig. -> their processes"""
    return [subprocess.Popen([str(BIN / "guitarmood"), "doctor", "tap", w], stdout=open(tapped / f"tap-{w}", "w"), stderr=open(tapped / "tap-err", "a"), start_new_session=True) for w in ("in", "out")] if on else []


def ticks(mine):
    """The processor time that the taps and what they started have had, in hundredths of a second."""
    n = 0
    for p in Path("/proc").glob("[0-9]*/stat"):
        try:
            f = p.read_text().rsplit(")", 1)[1].split()
        except OSError:
            continue
        if int(f[3]) in mine:
            n += int(f[11]) + int(f[12])
    return n


def taps():
    """As the owner has it: the taps run since the rig came up, and a Take begins beside them. Both beginnings are inside the look."""
    late([("alone1", 0, 0), ("taps1", 1, 0), ("take1", 0, 1), ("both1", 1, 1), ("take2", 0, 1), ("both2", 1, 1), ("taps2", 1, 0)], True)


def late(runs=(("alone1", 0, 0), ("take1", 0, 1), ("alone2", 0, 0), ("take2", 0, 1)), inside=False):
    """Each run is (its name, with the taps, with a Take). `inside`: the Take begins two seconds into the look, and not before it."""
    sys.path.insert(0, "/repo/blood/rigd/check")
    import quiet
    global END
    long = 25.0
    END = CUE + long
    world(30)
    hands = player(48000 * 400 // 512)
    c = json.loads(Path("/t/rig/all.json").read_text())
    c.pop("guitar_ports", None)
    rig = Rig(c | {"guitar_port": "guitar:out", "out_ports": ["listener:in_l", "listener:in_r"], "seq_client": CLIENT, "record_dir": str(SESSION)})
    rig.start()
    time.sleep(6)  # the amps load their presets

    def when(d):
        """The cycles that weren't done in time, in seconds from the look's start. The profiler can list one twice."""
        every = quiet.cycles(d / "profile")
        bad = {max((c["finish"] for c in clients), default=0): clock["nsec"] for clock, clients in every
               if len(clients) != quiet.CLIENTS or any(c["status"] != "finished" or c["finish"] > clock["next_nsec"] for c in clients)}
        return [round((t - every[0][0]["nsec"]) / 1e9, 2) for t in bad.values()]

    def look(name, listen, start=None):
        d = Path("/t") / name
        d.mkdir()
        # two seconds in, so that their wiring is counted too
        mine = []
        if start and listen:
            mine.extend(ears(True, d))
            time.sleep(2)
        elif listen:
            threading.Timer(2, lambda: mine.extend(ears(True, d))).start()
        if start:
            threading.Timer(2, start).start()
        stat = Path(f"/proc/{rig.p.pid}/stat")
        (d / "stat-from").write_text(stat.read_text())
        a = time.time()
        with open(d / "profile", "w") as f:
            subprocess.run(["pw-profiler", "-J", "-n", str(int(20 * RATE / 512))], stdout=f, stderr=subprocess.DEVNULL, timeout=60)
        (d / "stat-to").write_text(stat.read_text())
        spent = ticks([p.pid for p in mine])
        heard = []
        for p in mine:
            os.killpg(p.pid, signal.SIGKILL)
            p.wait()
        if listen:
            heard = [[x["db"] for line in (d / f"tap-{w}").read_text().splitlines() if line.endswith("]") for x in json.loads(line)] for w in ("in", "out")]
        (d / "span").write_text(f"{a} {time.time()}")
        m = quiet.measure(d)
        cycles = sorted((max(c["finish"] for c in clients) - clock["nsec"]) / 1e6 for clock, clients in quiet.cycles(d / "profile") if clients)
        m["slow"] = cycles[int(len(cycles) * 0.99)]
        m["frames"] = {clock["duration"] for clock, _ in quiet.cycles(d / "profile")}
        if listen:
            m["ears"] = spent / (time.time() - a - 2)
            ok(f"{name}: both taps heard their side for 15 s or more, louder than -40 dBFS", len(heard) == 2 and all(len(h) > 300 and float(np.median(h)) > -40 for h in heard),
               str([(len(h), round(float(np.median(h)), 1) if h else None) for h in heard]))
        print(f"      {name}: {m['cycles']} cycles, {m['late']} late, worst client {max(m['worst'].values()):.2f} ms, 99 % of the cycles done in {m['slow']:.2f} of 10.67 ms, rigd takes {m['cpu']:.0f} % of a core, load {os.getloadavg()[0]:.1f}" + (f", late at {when(d)} s" if m["late"] else ""), flush=True)
        return m

    got = {}
    for name, listen, takes_one in runs:
        if not takes_one:
            got[name] = look(name, listen)
            continue
        if inside:
            ones = []
            got[name] = look(name, listen, lambda: ones.append(One()))
            one = ones[0]
        else:
            one = One()
            one.rolls()
            got[name] = look(name, listen)
        still = state().get("recording")
        until(lambda: one.state() == "pending", 15)
        ok("the Take recorded all the while", still is True and one.state() == "pending" and one.why() == "", str(one.lines[-1:]))
        one.say("stop")
        one.p.wait(5)
        whole("and it", takes()[-1], long)
    for k, m in got.items():
        ok(f"{k}: {LATE} late, no client over {WORST} ms", m["cycles"] > 1800 and m["late"] <= LATE and max(m["worst"].values()) <= WORST)
    ok("the cycle stays at 512", all(m["frames"] == {512} for m in got.values()), str([m["frames"] for m in got.values()]))
    slow = lambda kind: max(m["slow"] for k, m in got.items() if k[:-1] == kind)  # noqa: E731
    for kind in dict.fromkeys(k[:-1] for k in got if not k.startswith("alone")):
        more = slow(kind) - slow("alone")
        ok(f"{dict(take='a Take', taps='the taps', both='a Take and the taps')[kind]} add under {MORE} ms to the slowest hundredth", more < MORE, f"{more:+.2f} ms")
    if used := [m["ears"] for m in got.values() if "ears" in m]:
        ok(f"the taps take under {EARS} % of a core", max(used) < EARS, " ".join(f"{x:.1f}" for x in used))
    rig.stop()
    hands.stdin.close()
    hands.kill()


if __name__ == "__main__":
    {"files": files, "lost": lambda: files("lost"), "late": lambda: late(), "taps": taps}[sys.argv[1]]()
    print(f"{checks} checks, {wrong} wrong")
    sys.exit(wrong > 0)
