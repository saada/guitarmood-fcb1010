"""PLAY's board, TONE, the tuner and the guitars as the owner sees and touches them (D119): each screen's real QML offscreen
on a fake rig, in a process of its own (qml_stage.py)."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_name("qml_stage.py")


def run(scenario):
    p = subprocess.run([sys.executable, str(SCRIPT), scenario], capture_output=True, text=True, timeout=90)
    assert p.returncode == 0, p.stderr[-2000:]
    out = json.loads(p.stdout.strip().splitlines()[-1])
    assert out["warned"] == []  # no QML warning, a layout loop included
    return out


@pytest.fixture(scope="module")
def board():
    return run("board")


@pytest.fixture(scope="module")
def tuner():
    return run("tuner")


@pytest.fixture(scope="module")
def tone():
    return run("tone")


@pytest.fixture(scope="module")
def guitars():
    return run("guitars")


def test_the_cable_runs_through_what_is_on_and_under_what_is_off(board):
    for role, s in board["start"].items():
        assert s["through"] == s["on"] and s["glow"] == s["on"] and s["reached"], role
    assert not board["start"]["boost"]["on"]


def test_a_footswitch_presses_the_pedals_own_switch_and_the_pedal_lights(board):
    assert board["pressed"] == [["pressSwitch", 8]]
    assert board["same tick"]["through"]  # the state is true at once, only its light eases
    assert board["on"]["glow"] == 1
    assert board["kept"]  # the same pedal, not a new one: that's what lets it animate


def test_the_signal_stops_at_the_tuner_while_it_mutes(board):
    assert {r for r, s in board["tuning"].items() if s["reached"]} == {"guitar", "tuner"}


def test_another_sound_puts_its_own_gear_on_the_board(board):
    assert list(board["clean"]) == ["guitar", "gate", "amp", "cab", "chorus"]
    assert all(s["reached"] and s["glow"] == 1 for s in board["clean"].values())


def test_the_board_draws_whatever_blocks_the_model_lists_in_their_order(board):
    assert [r for r, _, _ in board["any list"]] == ["guitar", "amp", "double", "modulation", "delay", "reverb", "something-else"]
    assert all(drawn and through == (role != "modulation") for role, through, drawn in board["any list"])
    assert board["left to right"]


def test_with_motion_off_a_pedal_is_lit_at_once(board):
    assert board["no motion"]["glow"] == 1


def test_the_tuner_needle_is_the_reading_itself(tuner):
    """D112 took the needle to 77 ms: it's at each reading as it lands, with nothing easing it there."""
    flat, near, zero, sharp = [x for _, x in tuner["at"]]
    assert flat < near < zero < sharp and zero == pytest.approx(0.5, abs=0.002)
    for cents, x in tuner["at"]:  # a straight scale, 50 cents each way
        assert (x - 0.5) * 100 == pytest.approx(cents, abs=1.5)
    assert tuner["later"] == sharp


def test_the_tuner_says_what_to_do(tuner):
    assert tuner["words"] == {"flat": "Tune up", "sharp": "Tune down", "close": "Hold it", "held": "In tune",
                              "silent": "Play a string", "all": "All in tune"}


def test_a_word_moves_the_faders_before_the_rig_answers(tone):
    assert tone["start"] == [0.5, False, False]
    assert tone["aimed"] == [0.5, False, True]  # under the pointer: shown, not done
    assert tone["tapped"] == 0.5625
    assert tone["landed"] == [0.5625, True]
    assert tone["kept"]


def test_before_puts_the_faders_back_and_a_hold_lets_go_to_now(tone):
    assert tone["before"] == 0.5
    assert tone["calls"] == [["say", "fatter"], ["ab", "a"], ["ab", "b"], ["ab", "a"], ["ab", "b"]]  # a tap, a tap, a hold


def test_another_sound_leaves_the_words_and_faders_standing(tone):
    assert tone["next sound"] == [True, True]


def test_a_word_that_cant_be_said_is_not_said(tone):
    assert tone["at its limit"] == [] and tone["rig off"] == []


def test_picking_a_guitar_selects_it_but_never_while_it_listens(guitars):
    assert guitars["picked"] == [["selectGuitar", "strat"]]
    assert guitars["while listening"] == []


def test_the_match_goes_play_measure_keep(guitars):
    assert guitars["steps"] == {"resting": [-1, True, False], "listening": [0, False, False],
                                "analysing": [1, True, False], "done": [2, True, True]}
