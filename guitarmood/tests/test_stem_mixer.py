"""The stem mixer in Practice (experiments D102): the record's parts under the Backing at their own levels,
kept per Section. The Backing plays at the rest's level and each kept stem adds the difference, one more
mpv input apiece, only when its level is off the Backing's; a level changes live, a new input restarts.
Nothing plays aloud: fake players, or mpv into --ao=null."""

import json
import subprocess
import time

import pytest
from test_guide import GuidePlayer
from test_practice import FakePlayer, drain, make, section  # noqa: F401 - section is a fixture

from guitarmood.board import qr  # noqa: F401 - puts the rig repo on sys.path

import practice  # noqa: E402


class MixPlayer(GuidePlayer):
    """A looping player that takes the mixer's stems and keeps every live mix it's set to."""

    def __init__(self, *a, stems=(), main=1.0, **kw):
        super().__init__(*a, **kw)
        self.stems, self.main, self.mixes = [str(p) for p, _ in stems], main, []

    def set_mix(self, guide, stems, main):
        if [str(p) for p, _ in stems] != self.stems:
            return False
        self.mixes.append((guide, [round(c, 3) for _, c in stems], round(main, 3)))
        return True


@pytest.fixture
def mixable(section, tmp_path, monkeypatch):
    """The Section with a no-guitar Backing (vocals in) and the song's three kept stems."""
    stems = {}
    for part in practice.MIX_STEMS:
        stems[part] = tmp_path / f"{part}.flac"
        stems[part].write_bytes(b"x")
    back = tmp_path / "song.no-guitar.flac"
    back.write_bytes(b"x")
    s = json.loads(section.read_text())
    section.write_text(json.dumps({**s, "cue": 321.0, "first_note": 321.0, "end": 322.0, "backing_record": str(back)}))
    monkeypatch.setattr(practice, "guide_stem", lambda s: stems["guitar"])
    monkeypatch.setattr(practice, "mix_stems", lambda s: dict(stems))
    FakePlayer.made = []
    return {"section": section, "stems": stems, "backing": back}


def test_the_mix_is_the_backing_at_the_rests_level_plus_each_stems_difference():
    with_vocals = {"backing_record": "/r/song.no-guitar.flac"}
    no_vocals = {"backing_record": "/r/song.no-guitar-no-vocals.flac"}
    flat = {"guitar": 0, "drums": 100, "bass": 100, "vocals": 100}
    assert practice.mix_coefs(with_vocals, flat) == (1.0, {"guitar": 0.0, "drums": 0.0, "vocals": 0.0})  # as made
    main, c = practice.mix_coefs(with_vocals, {"guitar": 50, "drums": 0, "bass": 60, "vocals": 100})
    assert main == 0.6 and c["drums"] == pytest.approx(-0.6) and c["vocals"] == pytest.approx(0.4) and c["guitar"] == 0.5
    main, c = practice.mix_coefs(no_vocals, {"guitar": 0, "drums": 100, "bass": 100, "vocals": 30})
    assert main == 1.0 and c["vocals"] == pytest.approx(0.3)  # a Backing without vocals: the stem adds them
    assert practice.mix_graph(False, -3.0, 0.5, 0.6, [-0.6]) == (
        "[aid1]volume=0.600[m];[aid2]volume=0.500[g];[aid3]volume=-0.600[s0];[m][g][s0]amix=inputs=3:normalize=0[ao]")
    assert practice.mix_graph(True, -6.0) == "[aid2]volume=6.0dB[c];[aid1][c]amix=inputs=2:normalize=0[ao]"  # as before


def test_a_part_plays_only_once_its_level_is_off_the_backing_and_then_changes_live(mixable):
    section = mixable["section"]
    p = make(section, player=MixPlayer)
    p.press("hear", "backing")
    p.press("practice")
    drain(p)
    pl = FakePlayer.made[-1]
    assert pl.stems == [] and pl.main == 1.0  # as the Backing was made: no added input, no added compute
    assert p.press("mix", "drums=40") == "Mix: Drums 40 %"
    drain(p)
    pl = FakePlayer.made[-1]
    assert pl.stems == [str(mixable["stems"]["drums"])] and pl.main == 1.0  # the drums' input: one restart
    n = len(FakePlayer.made)
    assert p.press("mix", "drums=0") == "Mix: Drums 0 %"
    drain(p)
    assert len(FakePlayer.made) == n and pl.mixes[-1] == (None, [-1.0], 1.0)  # live, the same input
    assert p.press("mix", "bass=50") == "Mix: Bass & keys 50 %"
    drain(p)
    assert len(FakePlayer.made) == n + 1  # the vocals now need their input (100 % over a 50 % Backing)
    last = FakePlayer.made[-1]
    assert last.main == 0.5 and last.stems == [str(mixable["stems"]["drums"]), str(mixable["stems"]["vocals"])]
    p.close()


def test_the_mix_is_kept_per_section_and_reset_puts_the_backing_back(mixable):
    section = mixable["section"]
    p = make(section, player=MixPlayer)
    p.press("hear", "backing")
    p.press("mix", "vocals=0")
    p.press("mix", "guitar=25")
    st = practice.coach_status(section)
    assert st["mix"]["ok"] and st["mix"]["on"] and st["mix"]["custom"]
    assert {x["part"]: x["level"] for x in st["mix"]["parts"]} == {"guitar": 25, "drums": 100, "bass": 100, "vocals": 0}
    assert st["guide"] == 25  # the guitar fader is the guide's level, for this Section
    state = json.loads((section.parent / "practice-state.json").read_text())
    assert list(state["mixes"]) == [practice.section_key(json.loads(section.read_text()))]
    other = {**json.loads(section.read_text()), "cue": 10.0, "end": 12.0}
    assert practice.mix_levels(state, other)["vocals"] == 100  # another Section: as its Backing was made
    assert p.press("mix", "reset") == "Mix: the Backing as it was made"
    assert not practice.coach_status(section)["mix"]["custom"]
    assert p.press("mix", "cowbell=100").startswith("Mix: 'cowbell'?")
    assert p.press("mix", "drums=loud").startswith("Mix: 'drums=loud'?")
    p.close()


def test_the_mixer_says_what_it_needs(section, monkeypatch):
    monkeypatch.setattr(practice, "mix_stems", lambda s: {})
    p = make(section)
    assert p.press("mix", "drums=50") == "Mix: the mixer needs the song's Backing and stems (STUDIO makes them)"
    st = practice.coach_status(section)["mix"]
    assert not st["ok"] and "STUDIO" in st["why"]
    p.close()


def test_mpv_mixes_the_stems_and_changes_a_level_live(tmp_path):
    files = {}
    for name, hz in (("backing", 440), ("drums", 220), ("vocals", 880)):
        files[name] = tmp_path / f"{name}.wav"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", f"sine=frequency={hz}:duration=6",
                        "-ar", "48000", str(files[name])], check=True)
    stems = [(files["drums"], -0.5), (files["vocals"], 0.25)]
    p = practice.Mpv(files["backing"], 1, 5, 1.0, -3.0, ao=(["--ao=null"], {}), stems=stems, main=0.5)
    try:
        for _ in range(100):
            try:
                t0 = p.command("get_property", "time-pos")
                break
            except RuntimeError:
                time.sleep(0.05)
        graph = p.command("get_property", "lavfi-complex")
        assert "[aid1]volume=0.500[m]" in graph and "volume=-0.500[s0]" in graph and "amix=inputs=3" in graph
        assert p.set_mix(None, [(files["drums"], -0.25), (files["vocals"], 0.0)], 0.75)
        assert "volume=-0.250[s0]" in p.command("get_property", "lavfi-complex")
        assert p.set_mix(None, [(files["drums"], 0.0)], 1.0) is False  # a different input: the caller restarts
        time.sleep(0.4)
        assert p.command("get_property", "time-pos") > t0
    finally:
        p.close()
