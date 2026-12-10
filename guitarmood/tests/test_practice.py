"""Practice, the Shorts bank (practice.py, experiments D54): bank 9's bottom row loops a Section
slowed down, its top row stays the preset's own bank's, and nothing here ever plays aloud."""

import json
import shutil
import subprocess
import threading
import time

import pytest

from guitarmood.board import Board, fcb, qr
from guitarmood.state import RigState

router = qr.fcb_router
practice = router.practice_mod
LAYOUT = {(b, s): [tuple(e) for e in m] for b, s, m in fcb.layout()}


def press(t, bank, sw):
    return t.translate(router.address(bank, sw))


# ---------------------------------------------------------------- the Shorts bank on the pedal
def test_shorts_bank_is_free():
    assert router.SHORTS_BANK == 9
    assert router.SHORTS_BANK not in fcb.BANKS_IN_USE
    assert not any(b == router.SHORTS_BANK for b, _ in LAYOUT)


def test_bottom_row_is_practice():
    t = router.Translator(LAYOUT)
    want = {1: "practice", 2: "slower", 3: "faster", 4: "record", 5: "discard"}
    for sw, action in want.items():
        assert press(t, 9, sw) == ((9, sw), [("shorts", "press", action)])


def test_top_row_is_the_preset_banks():
    t = router.Translator(LAYOUT)
    assert press(t, 9, 8) == ((9, 8), [])  # no preset yet: silent
    press(t, 0, 3)  # Dream Theater: Train of Thought
    for sw in range(6, 11):
        assert press(t, 9, sw)[1] == LAYOUT[(0, sw)], sw
    press(t, 2, 1)  # 80s: Van Halen I, whose SW7 is the chorus
    assert press(t, 9, 7)[1] == LAYOUT[(2, 7)]
    assert LAYOUT[(2, 7)] != LAYOUT[(0, 7)] or LAYOUT[(2, 8)] != LAYOUT[(0, 8)]
    press(t, 0, 8)  # a top-row press elsewhere doesn't move it
    assert press(t, 9, 8)[1] == LAYOUT[(2, 8)]


def test_top_row_follows_a_preset_picked_on_screen():
    t = router.Translator(LAYOUT)
    pc = next(e[2] for e in LAYOUT[(1, 1)] if e[0] == "pc" and e[1] == 0)  # Maiden Heavy
    t.translate(("pc", 0, pc))  # not an address: passes through, and the translator follows it
    assert press(t, 9, 7)[1] == LAYOUT[(1, 7)]


# ---------------------------------------------------------------- the controller (no mpv)
class FakePlayer:
    made = []

    def __init__(self, record, cue, end, speed, gain_db, ao=None, loop=True, paused=False):
        self.args, self.speeds, self.closed = (record, cue, end, speed, gain_db), [speed], False
        self.loop, self.paused, self.ended = loop, paused, False
        FakePlayer.made.append(self)

    def set_speed(self, speed):
        self.speeds.append(speed)

    def play(self):
        self.paused = False

    def alive(self):
        return not (self.closed or self.ended)

    def close(self):
        self.closed = True


class FakeTransport:
    """Qtractor: record() starts, stop() writes the armed tracks' WAVs into the session folder."""

    def __init__(self, session_dir, fail=False):
        self.session_dir, self.fail, self.log = session_dir, fail, []

    def record(self):
        if self.fail:
            raise RuntimeError("Qtractor is not running")
        self.log.append("record")

    def stop(self):
        self.log.append("stop")
        n = sum(1 for _ in self.session_dir.glob("Rig Print-*.wav")) + 1
        for track in ("Rig Print", "DI", "Record Print"):
            (self.session_dir / f"{track}-{n}.wav").write_bytes(b"RIFF....WAVE")


class FakeAngle:
    def __init__(self, name, drop=False):
        self.name, self.drop, self.opened, self.file = name, drop, False, None

    def open(self):
        self.opened = True

    def start(self, take_dir):
        self.file = take_dir / f"{self.name}.ts"
        self.file.write_bytes(b"video")

    def dropped(self):
        return self.drop

    def stop(self):
        return self.file

    def close(self):
        self.opened = False


def drain(p):
    done = threading.Event()
    p._jobs.put((done.set,))
    assert done.wait(10)


@pytest.fixture
def section(tmp_path, monkeypatch):
    record = tmp_path / "song.flac"
    record.write_bytes(b"not audio: measure() is faked")
    path = tmp_path / "shorts" / "section.json"
    path.parent.mkdir()
    path.write_text(json.dumps({"name": "As I Am solo", "record": str(record), "cue": "5:21", "end": 368}))
    monkeypatch.setattr(practice, "measure", lambda *a: (-9.0, -0.3))  # a loud master
    FakePlayer.made = []
    return path


def make(section, **kw):
    """A Practice that never touches the rig: fake player, transport and Angles, no pw-link."""
    session = section.parent / "session"
    session.mkdir(exist_ok=True)
    kw.setdefault("player", FakePlayer)
    kw.setdefault("transport", FakeTransport(session))
    kw.setdefault("angles", [])
    return practice.Practice(section, link=lambda: True, **kw)


def test_practice_starts_at_half_speed_and_levels_the_record(section):
    notes = []
    p = make(section, notify=notes.append)
    assert p.press("practice") == "Practice 50 % · As I Am solo"
    drain(p)
    (player,) = FakePlayer.made
    record, cue, end, speed, gain = player.args
    assert (cue, end, speed) == (321.0, 368.0, 0.5)
    assert gain == -7.0  # -16 LUFS from -9; its peak then sits at -7.3 dBFS, under the -1 ceiling
    assert notes == []
    p.close()
    assert player.closed


def test_speed_steps_clamps_and_is_remembered(section):
    p = make(section)
    assert p.press("slower") == "Practice is off: SW1 starts it"
    p.press("practice")
    assert p.press("slower") == "Practice 50 % · the slowest"
    for _ in range(3):
        last = p.press("faster")
    assert last == "Practice 65 % · As I Am solo"
    drain(p)
    assert FakePlayer.made[0].speeds == [0.5, 0.55, 0.6, 0.65]
    assert p.press("practice") == "Practice off"
    drain(p)
    assert FakePlayer.made[0].closed
    assert p.press("practice") == "Practice 65 % · As I Am solo"  # the Section's speed survives
    for _ in range(10):
        last = p.press("faster")
    assert last == "Practice 100 % · full speed"
    p.close()
    q = make(section)  # and a restart of the router
    assert q.press("practice") == "Practice 100 % · As I Am solo"
    q.close()


def test_a_new_section_starts_slow(section):
    p = make(section)
    p.press("practice")
    p.press("faster")
    p.press("practice")
    s = json.loads(section.read_text())
    section.write_text(json.dumps({**s, "cue": 400, "end": 430, "name": "next"}))
    assert p.press("practice") == "Practice 50 % · next"
    p.close()


# ---------------------------------------------------------------- Takes (SW4 / SW5)
def wait_for(cond, timeout=5):
    deadline = time.monotonic() + timeout
    while not cond():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.02)


def take_dirs(section):
    folder = section.parent / "takes" / "as-i-am-solo"
    return sorted(d for d in folder.iterdir() if d.is_dir() and not d.is_symlink()) if folder.is_dir() else []


def test_a_take_runs_to_the_sections_end_then_waits_for_keep(section):
    notes = []
    angles = [FakeAngle("fretboard"), FakeAngle("wide")]
    p = make(section, notify=notes.append, angles=angles)
    p.press("practice")
    drain(p)  # the practice loop is playing
    assert p.press("record") == "Take 1 · recording · As I Am solo"
    drain(p)
    practice_player, take_player = FakePlayer.made
    assert practice_player.closed  # Practice stops for the Take
    assert (take_player.args[3], take_player.loop, take_player.paused) == (1.0, False, False)  # full speed, once
    assert p.transport.log == ["record"] and all(a.opened for a in angles)
    assert "Take 1 is recording" in p.press("faster")
    take_player.ended = True  # the song reached the Section's end
    wait_for(lambda: any("done" in n for n in notes))
    assert notes[-1] == "Take 1 done · SW4 keep · SW5 discard"
    (take,) = take_dirs(section)
    info = json.loads((take / "take.json").read_text())
    assert info["angles"] == {"fretboard": "fretboard.ts", "wide": "wide.ts"}
    assert sorted(info["audio"]) == ["DI-1.wav", "Record Print-1.wav", "Rig Print-1.wav"]
    assert (take / "Rig Print-1.wav").stat().st_nlink == 2  # hard-linked, not copied
    assert info["keeper"] is False
    assert p.press("record") == "Take 1 kept · As I Am solo"
    drain(p)
    assert json.loads((take / "take.json").read_text())["keeper"] is True
    assert (take.parent / "keeper").resolve() == take.resolve()
    p.close()
    assert not any(a.opened for a in angles)


def test_sw4_during_a_take_stops_and_keeps_and_sw5_discards(section):
    p = make(section)
    p.press("record")
    drain(p)
    assert p.press("record") == "Take 1 stopped · kept"
    drain(p)
    (first,) = take_dirs(section)
    assert (first.parent / "keeper").resolve() == first.resolve()
    time.sleep(1.1)  # the Take folders are named by the second
    assert p.press("record") == "Take 2 · recording · As I Am solo"
    drain(p)
    assert p.press("discard") == "Take 2 stopped · discarded"
    drain(p)
    assert take_dirs(section) == [first]
    assert p.press("discard") == "No Take to discard"
    p.close()


def test_a_finished_take_can_be_discarded(section):
    notes = []
    p = make(section, notify=notes.append)
    p.press("record")
    drain(p)
    FakePlayer.made[-1].ended = True
    wait_for(lambda: any("done" in n for n in notes))
    assert p.press("discard") == "Take 1 discarded"
    drain(p)
    assert take_dirs(section) == []
    p.close()


def test_a_dropped_angle_is_said_at_once_and_noted(section):
    notes = []
    p = make(section, notify=notes.append, angles=[FakeAngle("picking", drop=True), FakeAngle("wide")])
    p.press("record")
    drain(p)
    wait_for(lambda: any("dropped" in n for n in notes))
    assert notes[0] == "Take 1: the picking Angle dropped (SW5 discards; the Short can do without it)"
    FakePlayer.made[-1].ended = True
    wait_for(lambda: any("done" in n for n in notes))
    assert notes[-1] == "Take 1 done · picking dropped · SW4 keep · SW5 discard"
    assert json.loads((take_dirs(section)[0] / "take.json").read_text())["dropped"] == ["picking"]
    p.close()


def test_no_rig_no_take(section):
    notes = []
    p = make(section, notify=notes.append, transport=FakeTransport(section.parent, fail=True))
    p.press("record")
    drain(p)
    assert notes == ["Practice: Qtractor is not running"]
    assert p.take is None and take_dirs(section) == []
    assert FakePlayer.made[-1].closed
    assert p.press("discard") == "No Take to discard"
    p.close()


def test_section_problems_say_what_is_wrong(tmp_path):
    p = practice.Practice(tmp_path / "section.json", player=FakePlayer, link=lambda: True)
    assert p.press("practice").startswith("Practice: no Section yet")
    (tmp_path / "section.json").write_text(json.dumps({"record": str(tmp_path / "gone.flac"), "cue": 1, "end": 2}))
    assert "the Record isn't there" in p.press("practice")
    assert not p.on
    p.close()


def test_times_and_gain():
    assert practice.seconds("5:21.5") == 321.5
    assert practice.seconds(42) == 42.0
    with pytest.raises(practice.SectionError):
        practice.seconds("five")
    assert practice.gain_for(-22.0, -9.0) == 6.0   # a quiet clean intro comes up to -16
    assert practice.gain_for(-20.0, -2.0) == 1.0   # ...unless its peak would pass -1 dBFS


# ---------------------------------------------------------------- the real player, silent
needs_mpv = pytest.mark.skipif(not (shutil.which("mpv") and shutil.which("ffmpeg")), reason="needs mpv and ffmpeg")


@needs_mpv
def test_mpv_loops_the_section_at_speed_silently(tmp_path):
    record = tmp_path / "tone.wav"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=6",
                    "-ar", "48000", "-ac", "2", str(record)], check=True)
    path = tmp_path / "section.json"
    path.write_text(json.dumps({"name": "tone", "record": str(record), "cue": 1, "end": 3}))
    notes = []
    p = practice.Practice(path, notify=notes.append, ao=(["--ao=null"], {}))
    p.press("practice")
    drain(p)
    assert notes == []
    player = p.player
    assert player.alive() and player.command("get_property", "speed") == 0.5
    p.press("faster")
    drain(p)
    assert player.command("get_property", "speed") == 0.55
    for _ in range(100):  # the file is still loading for a moment after the socket answers
        try:
            player.command("get_property", "time-pos")
            break
        except RuntimeError:
            time.sleep(0.05)
    positions = []
    for _ in range(12):  # 2 s of the Record take 3.6 s at 55 %: it must wrap back to the cue
        positions.append(player.command("get_property", "time-pos"))
        time.sleep(0.4)
    assert all(0.95 <= x <= 3.05 for x in positions), positions
    assert any(b < a for a, b in zip(positions, positions[1:])), positions  # it looped
    gains = json.loads(path.with_name("practice-state.json").read_text())["gains"]
    lufs, peak = practice.measure(record, 1, 3)  # ffmpeg's sine is -18 dBFS: it comes up, under the ceiling
    assert list(gains.values()) == [practice.gain_for(lufs, peak)]
    assert peak + gains[next(iter(gains))] <= practice.PEAK_CEILING_DB
    p.press("practice")
    drain(p)
    assert not player.alive() and not player.sock.exists()
    p.close()


# ---------------------------------------------------------------- GuitarMood shows it
def test_the_board_shows_practice():
    st = RigState(Board())
    bank = st.bank
    st.feed(("addr", 9, 1))
    assert st.bank == bank  # the board stays on the preset's bank
    st.feed(("shorts", "Practice 50 % · As I Am solo"))
    assert st.last == "Practice 50 % · As I Am solo"
    st.feed(("shorts", "press", "faster"))  # display-only: the router (elsewhere) does it
    assert st.last == "Shorts: faster (the router does it)"
