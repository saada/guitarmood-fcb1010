"""The guide guitar and HEAR, THEN PLAY in Practice (experiments D79): the record's guitar stem under
the Backing at a level, changed live in mpv's mix, and passes that alternate listening and playing,
only the played ones scored. Nothing plays aloud: fake players, or mpv into --ao=null."""

import json
import subprocess
import time

import pytest
from test_coaching import ClickPlayer, LoudCapture
from test_practice import FakePlayer, drain, make, section, wait_for  # noqa: F401 - section is a fixture

from guitarmood.board import qr  # noqa: F401 - puts the rig repo on sys.path

import practice  # noqa: E402


def test_the_mix_takes_the_click_and_the_guide_as_their_own_inputs():
    assert practice.mix_graph(True, -6.0) == "[aid2]volume=6.0dB[c];[aid1][c]amix=inputs=2:normalize=0[ao]"  # as before
    assert practice.mix_graph(False, -6.0, 0.25) == "[aid2]volume=0.250[g];[aid1][g]amix=inputs=2:normalize=0[ao]"
    assert practice.mix_graph(True, -6.0, 1.5) == ("[aid2]volume=6.0dB[c];[aid3]volume=1.000[g];"
                                                   "[aid1][c][g]amix=inputs=3:normalize=0[ao]")


def test_mpv_plays_the_guide_and_changes_its_level_live(tmp_path):
    record, stem = tmp_path / "backing.wav", tmp_path / "guitar.flac"
    for f, hz in ((record, 440), (stem, 660)):
        subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", f"sine=frequency={hz}:duration=6",
                        "-ar", "48000", str(f)], check=True)
    p = practice.Mpv(record, 1, 5, 1.0, -3.0, ao=(["--ao=null"], {}), guide=(stem, 0.25))
    try:
        for _ in range(100):  # the files are still loading for a moment after the socket answers
            try:
                t0 = p.command("get_property", "time-pos")
                break
            except RuntimeError:
                time.sleep(0.05)
        assert "volume=0.250[g]" in p.command("get_property", "lavfi-complex")
        assert p.set_guide(1.0)
        assert "volume=1.000[g]" in p.command("get_property", "lavfi-complex")
        time.sleep(0.4)
        assert p.command("get_property", "time-pos") > t0  # it kept playing through the change
    finally:
        p.close()
    plain = practice.Mpv(record, 1, 5, 1.0, -3.0, ao=(["--ao=null"], {}))
    try:
        assert plain.set_guide(1.0) is False  # no guide input: nothing to change
    finally:
        plain.close()


class GuidePlayer(ClickPlayer):
    """A looping player that takes a guide and keeps every level it's set to."""

    def __init__(self, *a, guide=None, **kw):
        super().__init__(*a, **kw)
        self.guide, self.levels = guide, []

    def set_guide(self, level):
        if self.guide is None:
            return False
        self.levels.append(level)
        return True


@pytest.fixture
def backing(section, tmp_path, monkeypatch):
    """The Section with a Backing, its song's guitar stem, and the Backing playing."""
    stem = tmp_path / "guitar.flac"
    stem.write_bytes(b"x")
    back = tmp_path / "song.backing.flac"
    back.write_bytes(b"x")
    s = json.loads(section.read_text())
    section.write_text(json.dumps({**s, "cue": 321.0, "first_note": 321.0, "end": 322.0, "backing_record": str(back)}))
    monkeypatch.setattr(practice, "guide_stem", lambda s: stem)
    FakePlayer.made = []  # every fake player lands here
    return {"section": section, "stem": stem, "backing": back}


def test_the_guide_plays_under_the_backing_only_and_changes_live(backing):
    section = backing["section"]
    p = make(section, player=GuidePlayer)
    assert p.press("guide", "50") == "Guide guitar 50 % (it plays under the Backing: hear the Backing to use it)"
    p.press("practice")
    drain(p)
    assert FakePlayer.made[-1].guide is None  # the song has its own guitar: no guide
    p.press("hear", "backing")
    drain(p)
    pl = FakePlayer.made[-1]
    assert pl.args[0] == str(backing["backing"]) and pl.guide == (backing["stem"], 0.5)
    n = len(FakePlayer.made)
    assert p.press("guide", "25") == "Guide guitar 25 %"
    drain(p)
    assert pl.levels == [0.25] and len(FakePlayer.made) == n  # live: no restart
    st = practice.coach_status(section)
    assert st["guide"] == 25 and st["guide_ok"] and st["hear_first"] is False
    assert p.press("guide", "0") == "Guide guitar off"
    assert p.press("guide", "loud").startswith("Guide guitar: 'loud'?")
    p.close()
    q = make(section, player=GuidePlayer)  # off and no HEAR, THEN PLAY: the Backing plays alone, as before
    q.press("practice")
    drain(q)
    assert FakePlayer.made[-1].guide is None
    q.close()


def test_hear_then_play_alternates_the_passes_and_scores_only_the_played_ones(backing):
    section = backing["section"]
    scored, notes = [], []

    def scorer(wav, sec, speed, latency_ms=None, **kw):
        scored.append(time.monotonic())
        return {"score": 80, "clean": False, "expected": 8, "hit": 7, "missed": 1, "extra": 0,
                "timing": {"mean_ms": 3, "abs_ms": 9, "within_25ms": 1.0}, "bars": [], "latency_ms": -20.0,
                "latency_confidence": 0.01}
    p = make(section, player=GuidePlayer, capture=LoudCapture, scorer=scorer, notify=notes.append)
    p.press("hear", "backing")
    p.press("guide", "25")
    assert p.press("hearfirst", "on").startswith("Hear, then play: on")
    p.press("practice")
    drain(p)
    pl = FakePlayer.made[-1]
    assert pl.guide == (backing["stem"], 1.0)  # the first pass is heard: the guide at full
    wait_for(lambda: len(pl.levels) >= 4, timeout=15)  # a 1 s loop at half speed: a wrap every 2 s
    assert pl.levels[:4] == [0.25, 1.0, 0.25, 1.0]
    assert "Your turn: play it" in notes and "Listen: the record's guitar" in notes
    wait_for(lambda: len(scored) >= 1, timeout=10)
    passes = sum(1 for n in notes if n.startswith("Pass ·"))
    assert 1 <= passes <= 2 and len(scored) <= 2  # 4 wraps: 2 played passes at most, the heard ones skipped
    p.press("hearfirst", "off")
    drain(p)
    assert FakePlayer.made[-1].guide == (backing["stem"], 0.25) and practice.coach_status(section)["hear_first"] is False
    p.close()


def test_hear_then_play_says_what_it_needs_without_a_backing(section):
    notes = []
    p = make(section, player=GuidePlayer, notify=notes.append)
    p.press("hearfirst", "on")
    p.press("practice")
    drain(p)
    assert any("needs the Backing" in n for n in notes) and p._turn is None
    p.close()
