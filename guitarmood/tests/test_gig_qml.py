"""GIG's page, its results and the mini-games on screen (D119): qml_gig.py plays them offscreen in its own process."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent


def play(*args):
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "GUITARMOOD_NO_RIG": "1"}
    p = subprocess.run([sys.executable, str(HERE / "qml_gig.py"), *args], env=env, capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr[-2000:]
    got = json.loads(p.stdout.strip().splitlines()[-1])
    assert got["errors"] == []
    return got


@pytest.fixture(scope="module")
def gig():
    return play("gig")


@pytest.fixture(scope="module")
def still():
    return play("gig", "--still")


def test_the_chosen_song_is_the_stage_and_every_control_does_its_job(gig):
    assert gig["rows"] == 3 and gig["best"] == "No score yet" and gig["game_row"]
    assert gig["clicked"] == ["song-b", "Second"]
    assert gig["level"] == 4
    assert gig["left"] == "synth"  # ← : the song before


def test_the_count_in_shows_the_beat(gig):
    assert gig["count"] == [True, "4"]


def test_the_multiplier_grows_with_a_burst_and_breaks_with_a_word(gig):
    assert gig["at9"][:2] == ["×1", 0]
    assert gig["at10"] == ["×2", 1, "10 in a row"]
    assert gig["miss"] == ["×1", 1, "10 in a row, then a slip"]
    assert gig["shout_gone"] == ""
    assert gig["hud_clear_of_lanes"]
    assert gig["score_drawn"] == "1,100"  # the rolling number lands on the run's own score


def test_pause_holds_and_resume_counts_in(gig):
    assert gig["paused"] and gig["resumed"] == "countin"


def test_a_pedal_press_shows_the_whole_result_at_once(gig):
    assert gig["end0"] == [True, 0]
    assert gig["pressed"] == [False, gig["stars"], gig["accessible"]]
    assert gig["first"] == ["First record", 0]  # nothing beaten: no fireworks


def test_a_restart_is_not_a_slip(gig):
    assert gig["restart_breaks"] == 0


def test_the_results_play_out_and_celebrate_a_new_record_once(gig):
    assert gig["mid"] == [True, 0, 0]
    r = gig["result"]
    assert r["newRecord"]
    assert gig["settled"] == [False, r["stars"], 1, "New record!", r["scoreText"]]


def test_the_buttons_work_while_the_results_play(gig):
    assert gig["early"] and gig["early_phase"] == "list"


def test_fx_off_shows_everything_at_once(still):
    assert still["end0"] == [False, still["stars"]]
    assert still["mid"] == still["settled"][:3] == [False, still["result"]["stars"], 0]
    assert still["settled"][3:] == ["New record!", still["result"]["scoreText"]]
    assert still["at10"][0] == "×2" and still["score_drawn"] == "1,100"


def test_the_page_survives_having_no_width_yet():
    got = play("small")
    assert got["width"] > 500 and got["title"] > 100


@pytest.mark.parametrize("args", [(), ("--still",)])
def test_a_mini_games_end_tells_the_new_best_and_a_press_skips_to_it(args):
    got = play("games", *args)
    assert got["small_names"] == [["Note Hunt", False], ["Pocket", False], ["Shape Shifter", False]]
    assert got["new"] and got["target"]
    assert got["end0"] is bool(args)
    assert got["pressed"] == [True, True, 0 if args else 1]
