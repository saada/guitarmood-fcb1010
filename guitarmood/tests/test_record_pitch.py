"""The pitch shift is one setting for the whole rig, and only the owner's own pitch controls move it (D124, D138). A Section or a
song with a saved pitch says what the record is at; starting it leaves the rig and tone.csv alone. A scratch sheet throughout."""

import shutil

import pytest
from test_gig import make_gig, synth_view
from test_pedal_modes import LAYOUT, lib
from test_practice import drain, make, section  # noqa: F401 - section is a fixture

from guitarmood import retune
from guitarmood.board import qr, t3k

import practice  # noqa: E402

router = qr.fcb_router
TOT = {"bank": 0, "switch": 3, "pc": 36, "name": "Train of Thought"}


@pytest.fixture
def qapp():
    from PySide6.QtGui import QGuiApplication
    return QGuiApplication.instance() or QGuiApplication([])


@pytest.fixture
def sheet(tmp_path, monkeypatch):
    path = tmp_path / "tone.csv"
    shutil.copy(t3k.TONE_CSV, path)
    retune.write_star(-4, path)
    monkeypatch.setattr(t3k, "TONE_CSV", path)
    return path


@pytest.fixture
def bridge(qapp, monkeypatch, sheet):
    """The app's bridge on a rig that takes a retune live, at -4. A retune would write the scratch sheet."""
    monkeypatch.setenv("GUITARMOOD_NO_RIG", "1")
    from guitarmood import app
    b = app.Bridge()
    b.retuned = []
    monkeypatch.setattr(b.engine, "retune", lambda st: b.retuned.append(st) or retune.write_star(st, sheet))
    b._statusv["pitch"] = {**b._statusv["pitch"], "st": -4, "phase": "live", "instant": True}
    yield b
    b._vibeTimer.stop()
    b._themer.stop()
    b._flusher.stop()


class Out:
    def event_output(self, ev, port=None):
        pass

    def drain_output(self):
        pass


def python_router(bridge, sent):
    def events(addr, evs):
        sent.append((addr, evs))
        for e in evs:
            bridge._on_event(e)
    r = router.Router(on_events=events, watch=False, table=LAYOUT)
    r.client, r._alsa_event = Out(), lambda e: e
    return r


@pytest.mark.parametrize("how", ["practice", "film"])
@pytest.mark.parametrize("saved,words", [(-1, "The record is 1 semitone down: set it with the pitch buttons"),
                                         (0, "The record needs no pitch shift: turn it off with the pitch buttons"), (-4, "")])
def test_starting_a_section_leaves_the_rigs_pitch_alone(section, sheet, bridge, how, saved, words):
    lib(section, sound=TOT, pitch_st=saved)
    before, sent = sheet.read_bytes(), []
    r = python_router(bridge, sent)
    p = make(section, on_sound=r._sound)
    if how == "practice":
        p.press("practice")
    else:
        p._apply_sound(practice.load_section(p.section_path))  # what FilmSession asks for before the first Take
    drain(p)
    p.close()
    assert bridge.retuned == [] and sheet.read_bytes() == before
    assert sent[0][0] == (0, 3) and ("pc", 0, 36) in sent[0][1], "its preset still goes out"
    assert bridge._shortsv["text"] == words if words else "pitch buttons" not in bridge._shortsv["text"]


def test_the_blood_routers_word_moves_nothing_either(sheet, bridge):
    import blood_router
    before = sheet.read_bytes()
    r = blood_router.BloodRouter(on_events=lambda addr, evs: [bridge._on_event(e) for e in evs], table=LAYOUT, watch=False)
    r._heard("pitch -1 As I Am solo")
    assert bridge.retuned == [] and sheet.read_bytes() == before
    assert bridge._shortsv["text"] == "The record is 1 semitone down: set it with the pitch buttons"


def test_a_missing_preset_is_still_said_beside_the_note(sheet, bridge):
    python_router(bridge, [])._sound({"bank": 9, "switch": 1, "pc": 999, "name": "Gone"}, 2, "Riff")
    assert bridge._shortsv["text"] == ("Riff: its sound (Gone) isn't on the board now. "
                                       "The record is 2 semitones up: set it with the pitch buttons")


def test_a_gig_song_loads_its_preset_and_only_says_its_pitch(qapp, tmp_path, monkeypatch, sheet, bridge):
    from guitarmood import gig_bridge
    before, asked = sheet.read_bytes(), []

    def sound(snd, pitch, name):  # as app.make_gig hands it to the router
        asked.append((snd, name))
        r._sound(snd, pitch, name)
    r = python_router(bridge, [])
    monkeypatch.setattr(gig_bridge, "MpvPlayer", lambda rec, end, speed, gain: gig_bridge.ClockPlayer(end, speed))
    monkeypatch.setattr(gig_bridge.g, "song_sound", lambda song: {"sound": TOT, "pitch_st": -1})
    gig, _, _ = make_gig(tmp_path, synth_view(), sound=sound, shift=lambda: -4)
    gig.no_rig, gig._phase, gig._t_press = False, "loading", gig.clock()
    gig._begin(synth_view())
    assert asked == [(TOT, "Synth")]
    assert bridge.retuned == [] and sheet.read_bytes() == before
    assert "The record is 1 semitone down: set it with the pitch buttons" in gig.state["status"]
    gig.shutdown()


def test_the_owners_pitch_buttons_still_move_the_rig(sheet, bridge):
    bridge.setTuning(-1)
    assert bridge.retuned == [-1] and retune.current(sheet) == -1
