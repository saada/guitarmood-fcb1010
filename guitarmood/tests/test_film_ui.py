"""FILM IT, TAKES, SHORT, STUDIO, PIPELINE, CAMERAS and DROPS as they look and answer (D119): qml_film.py runs the
real QML over stand-in bridges, offscreen, in a process of its own. No rig, camera, recording or upload."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent


@pytest.fixture(scope="module")
def seen(tmp_path_factory):
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "GUITARMOOD_NO_RIG": "1", "TMPDIR": str(tmp_path_factory.mktemp("film"))}
    out = subprocess.run([sys.executable, str(HERE / "qml_film.py"), "events"], capture_output=True, text=True, timeout=180, env=env)
    assert out.returncode == 0, out.stderr[-3000:]
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_the_screens_load_without_qml_errors(seen):
    assert seen["errors"] == []


def test_every_view_has_at_most_one_filled_button_and_no_dotted_strings(seen):
    assert {k: v for k, v in seen["primaries"].items() if len(v) > 1} == {}
    assert {k: v for k, v in seen["dotted"].items() if v} == {}
    assert seen["primaries"]["film-ready"] == ["Start filming"] and seen["primaries"]["film-recording"] == ["Stop filming"]
    assert seen["primaries"]["film-kept"] == ["Open Takes"]


def test_the_lamps_light_one_by_one_once_and_all_at_once_with_motion_off(seen):
    assert seen["lit_off"] == 9
    assert seen["lit_early"] < 9 and seen["lit_late"] == 9 and seen["lit_tick"] == 9  # a new state doesn't start them over


def test_film_it_starts_only_when_ready_and_stops_and_hands_off(seen):
    assert seen["start_when_broken"] == []
    assert seen["film_calls"] == [["start"], ["stop"], ["handoff"]]


def test_the_section_is_named_once(seen):
    assert seen["section_named"] == 1


def test_the_keeper_wins_visibly(seen):
    assert seen["kept"] == {"word": "Take 2 wins", "scores": ["74", "91", "82"], "selected": [False, True, False]}
    assert seen["score_after_motion"] == "91"  # the count-up ends on the score itself


def test_nothing_repaints_while_a_take_records_or_takes_rests(seen):
    assert seen["cards_live_on"] == [True, True, True]
    assert seen["rec_idle_frames"] <= 2 and seen["takes_idle_frames"] <= 2


def test_a_takes_rare_actions_are_a_press_away_and_delete_asks_first(seen):
    assert seen["before_more"] == [] and seen["keeper_step"] == "Check and upload"
    assert seen["delete_first"][-1] == ["remove", "/x/take-4"]
    assert seen["delete_asks"] == ["Delete for good", "Press Delete again to delete this Take for good (its Short too)"]
    assert seen["delete_second"] == [["remove", "/x/take-4"]]
    assert ["cancelConfirm"] in seen["delete_back"]


def test_an_upload_is_private_and_a_short_with_problems_asks_again(seen):
    assert "Nothing leaves this laptop until you press Upload. It always goes up private." in seen["short_texts"]
    assert seen["confirm_buttons"] == ["Cancel", "Upload anyway (private)"]
    assert seen["upload_calls"] == [["upload", "/x/take-3", False], ["cancelUpload"], ["upload", "/x/take-3", True]]


def test_empty_screens_say_what_to_do_next(seen):
    for scene, words in (("pipeline-none", "Add a song and this page takes it step by step to a public Short."), ("studio-none", "Add a song"), ("cameras-none", "Add a phone"),
                         ("drops-none", "No drops or cuts")):
        assert words in seen[scene], scene


def test_pipelines_buttons_are_sentences_and_a_waiting_song_has_none(seen):
    assert "Render the Short" in seen["pipeline"] and "Practice solo at 80 %" in seen["pipeline"]
    assert "Backing queued" not in seen["pipeline"] and "Dream Theater" in seen["pipeline"]


def test_an_unreadable_song_is_a_plain_sentence(seen):
    assert "This song's sound can't be read." in seen["studio-broken"] and "Reading the waveform…" not in seen["studio-broken"]
