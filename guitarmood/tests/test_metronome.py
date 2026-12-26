"""The metronome (D116): its sounds, which beats it strikes and when, and the guard that keeps test runs off the
owner's playing. No audio: the player is a fake; the real one is measured by experiments/d116/sync.py."""

import time
from types import SimpleNamespace

import numpy as np
import pytest

from guitarmood.board import qr  # noqa: F401 - the rig repo on sys.path
import metronome
import quiet
from guitarmood import metronome_bridge as mb


def test_every_sound_is_as_loud_as_the_next_and_beat_one_stands_out():
    plain = [metronome._loud(metronome.hit(s), 48000) for s in metronome.SOUNDS]
    one = [metronome._loud(metronome.hit(s, True), 48000) for s in metronome.SOUNDS]
    assert max(plain) - min(plain) < 0.1
    assert all(abs(b - a - 3) < 0.1 for a, b in zip(plain, one))
    assert max(np.abs(metronome.hit(s, a)).max() for s in metronome.SOUNDS for a in (0, 1)) <= metronome.PEAK + 1e-6
    assert all(abs(metronome.hit(s)[0]) < 1e-3 and abs(metronome.hit(s)[-1]) < 1e-3 for s in metronome.SOUNDS)  # no clicks of its own


def test_a_hit_lands_on_each_beat():
    y = metronome.render([0.5, 1.0], [0.5], 1.0)
    assert not y[:24000].any() and y[24000:24400].any() and not y[40000:48000].any() and y[48000:48400].any()


def run(f, positions, beats, loop=None, speed=1.0):
    out = []
    for at, pos in positions:
        jumped, hits = f.poll(at, pos, beats, loop)
        out += hits
    return out


@pytest.mark.parametrize("speed", [0.5, 0.85, 1.0, 1.2])
def test_each_beat_is_asked_for_once_at_its_time(speed):
    beats = [0.5 * k for k in range(1, 12)]
    f = mb.Follower(speed)
    polls = [(10 + 0.025 * i, 0.025 * i * speed + 0.002 * (-1) ** i) for i in range(int(4 / speed / 0.025))]
    hits = run(f, polls, beats)
    assert [b for _, b in hits] == [b for b in beats if b < 4.0 + mb.AHEAD_S * speed][:len(hits)] and len(hits) >= 7
    assert all(abs(t - (10 + b / speed)) < 0.005 for t, b in hits)


def test_a_loops_last_beats_survive_a_player_that_says_it_wrapped_early():
    beats, loop = [0.6, 1.1, 1.6, 2.0], (0.1, 2.1)
    f = mb.Follower(1.0)
    first = [(5 + 0.025 * i, 0.1 + 0.025 * i) for i in range(74)]             # to 1.925
    again = [(5 + 0.025 * i, max(0.1, 0.1 + 0.025 * i - 2.0)) for i in range(74, 130)]  # says 0.1 from there, 0.15 s early
    hits = run(f, first + [p for k, p in enumerate(again) if k == 0 or p[1] != again[k - 1][1]], beats, loop)
    assert [b for _, b in hits] == [0.6, 1.1, 1.6, 2.0, 0.6, 1.1]
    assert abs(hits[3][0] - 6.9) < 0.01 and abs(hits[4][0] - 7.5) < 0.01


class FakePlayer:
    def __init__(self):
        self.said = []

    def sound(self, s):
        self.said.append(("sound", s))

    def hit(self, t, accent, gain):
        self.said.append(("hit", t, accent, gain))

    def clear(self):
        self.said.append(("clear",))

    def close(self):
        self.said.append(("close",))


def test_it_plays_only_while_a_record_does_and_changes_live(monkeypatch):
    beats = [0.1 * k for k in range(1, 100)]
    monkeypatch.setattr(mb, "beats_of", lambda pm, mode: (beats, {0.4}, None))
    t0, pos = time.monotonic(), {"stop": None}
    record = SimpleNamespace(position=lambda: pos["stop"] if pos["stop"] is not None else time.monotonic() - t0, alive=lambda: True)
    pm = SimpleNamespace(player=record, speed=1.0, now={"key": "k", "a": 0.0, "first": 0.0, "b": 10.0})
    made, asked = [], []
    m = mb.Metronome(practice=lambda: pm, act=lambda *a: asked.append(a), state=lambda: {"click": "off", "click_level": 5},
                     player=lambda: made.append(FakePlayer()) or made[-1])
    m.start()
    time.sleep(0.1)
    assert not made and not m.on and m.level == 5  # off: nothing runs
    m.toggle()
    time.sleep(0.6)
    m.setSound("stick")
    time.sleep(0.1)
    pos["stop"] = record.position()  # paused
    time.sleep(0.25)
    n = len(made[0].said)
    assert made[0].said[-1] == ("clear",)
    time.sleep(0.2)
    assert len(made[0].said) == n  # and silent
    hits = [x for x in made[0].said if x[0] == "hit"]
    assert len(hits) >= 4 and [x[2] for x in hits].count(True) == 1
    assert ("sound", "stick") in made[0].said and asked == [("click", "on"), ("click-sound", "stick")]
    m.toggle()
    time.sleep(0.15)
    assert made[0].said[-1] == ("close",) and len(made) == 1
    m.shutdown()


def test_the_lag_table_covers_every_speed():
    assert mb.position_lag(1.0) == pytest.approx(0.0154)
    assert all(0 <= mb.position_lag(s / 100) <= 0.06 for s in range(40, 130, 5))


def test_heavy_work_waits_for_the_rig(monkeypatch):
    monkeypatch.delenv("RIG_BUSY_OK", raising=False)
    up = [True, True, False]
    monkeypatch.setattr(quiet, "live", lambda every=2.0: up.pop(0) if up else False)
    naps = []
    quiet.hold("Tests", nap=naps.append)
    assert len(naps) == 2
    monkeypatch.setattr(quiet, "live", lambda every=2.0: True)
    with pytest.raises(SystemExit, match="the owner may be playing"):
        quiet.refuse("The audit")


def test_captions_are_readable_on_every_theme(tmp_path, monkeypatch):
    """The dim caption colour is lifted just enough to read (D116); one that already reads is the theme's own."""
    from guitarmood import theme
    for dim, bg, fg in (("#565f89", "#1a1b26", "#a9b1d6"), ("#9aa0a6", "#fafafa", "#202124"), ("#444444", "#000000", "#cccccc")):
        f = tmp_path / "colors.toml"
        f.write_text(f'dark_foreground = "{dim}"\nbackground = "{bg}"\nlighter_background = "{bg}"\nforeground = "{fg}"\n')
        monkeypatch.setattr(theme, "COLORS", f)
        got = theme.palette()["dark_foreground"]
        assert theme.contrast(got, bg) >= 4.5 and got != fg
    assert theme.readable("#ffffff", "#000000", ("#000000",)) == "#ffffff"


def test_an_offline_render_is_not_the_owner_playing():
    assert quiet.hosting("12 /x/rigd run /x/config.json") and quiet.hosting("12 rigd -v run c.json") and quiet.hosting("12 qtractor rig.qtr")
    assert not quiet.hosting("12 [rigd] <defunct>") and not quiet.hosting("12 rigd fx bench") and not quiet.hosting("")
    assert not quiet.hosting("12 /x/rigd render cfg i in.wav out.wav") and not quiet.hosting("12 /x/rigd metronome a b")


def test_a_silent_test_copy_is_not_the_owner_playing(monkeypatch):
    """The layout audit refused on 2026-12-26 because of our own `--silent` rigds. A silent copy beside the owner's rig hides nothing."""
    silent = ["12 /x/rigd run /x/config.json --silent", "13 rigd -v run c.json --silent", "14 rigd --silent run c.json"]
    assert not any(quiet.hosting(line) for line in silent)
    assert quiet.hosting("15 /x/rigd run /x/--silent.json"), "a file's name isn't the flag"
    monkeypatch.delenv("RIG_BUSY_OK", raising=False)
    for lines, up in ((silent, False), ([*silent, "16 /x/rigd run /x/config.json"], True), ([silent[0], "17 qtractor rig.qtr"], True)):
        monkeypatch.setattr(quiet.subprocess, "run", lambda *a, lines=lines, **k: type("Out", (), {"stdout": "\n".join(lines)}))
        assert quiet.live(every=0) is up
