"""The screen follows the pedal (experiments D99): the bank of the last press is the pedal's mode, the
board turns into LEARN's practice stage in bank 9, and the foot strip shows every switch's job from the
router's own tables (rig.py's layout, practice.py's SWITCHES), so a change there shows by itself."""

from pathlib import Path

import pytest

from guitarmood import state as st_mod
from guitarmood.board import Board, qr
from guitarmood.state import LEARN, PLAY, RigState, clean_run, job_words, learn_view, parse

FIX = Path(__file__).parent / "fixtures"
PRACTICE = qr.fcb_router.practice_mod.SHORTS_BANK


@pytest.fixture(scope="module")
def board():
    return Board()


def feed_lines(st, lines):
    tr = qr.fcb_router.Translator()
    for line in lines:
        if ev := parse(line):
            addr, events = tr.translate(ev)
            if addr is not None:
                st.feed(("addr", *addr))
            for e in events:
                st.feed(e)


def cells(snap):
    return {c["sw"]: c for c in snap["foot"]["cells"]}


def test_the_fixture_pedal_goes_to_bank_9_and_the_screen_follows(board):
    """fcb-live.log's head plays Eruption in bank 6; fcb-learn.log then presses bank 9's SW1 and SW3,
    as the universal map sends them: the screen turns to LEARN, the board stays on the preset's bank."""
    st = RigState(board)
    feed_lines(st, (FIX / "fcb-live.log").read_text().splitlines()[:150])
    assert st.mode == PLAY and st.bank == 6
    feed_lines(st, (FIX / "fcb-learn.log").read_text().splitlines())
    snap = st.snapshot()
    assert st.mode == LEARN and snap["mode"] == "learn" and st.bank == 6
    assert snap["foot"]["bank"] == PRACTICE and snap["foot"]["presetBank"] == 6
    c = cells(snap)
    assert [c[sw]["kind"] for sw in range(1, 6)] == ["job"] * 5
    assert c[3]["last"] and not c[1]["last"]  # SW3 was the last press: its cell flashes
    assert st.last == f"Bank {PRACTICE} SW3: faster"
    # the top row is still the preset's bank's (what the router plays there): the same labels as PLAY
    assert [c[sw]["label"] for sw in range(6, 11)] == [board.switches(6, st.heavy_pc)[sw].label for sw in range(6, 11)]
    st.feed(("addr", 6, 2))  # any preset bank: back to PLAY
    assert st.mode == PLAY and cells(st.snapshot())[2]["kind"] in ("song", "scene")


def test_practice_switch_labels_come_from_the_routers_table(board, monkeypatch):
    """Agent-proof: a new job in practice.py's SWITCHES shows without touching GuitarMood."""
    st = RigState(board)
    st.feed(("addr", PRACTICE, 4))
    assert [c["label"] for c in st.snapshot()["foot"]["cells"][:5]] == ["▶ ■", "− 5 %", "+ 5 %", "DRILL", "NEXT"]  # LEARN (D100)
    monkeypatch.setattr(qr.fcb_router.practice_mod, "SWITCHES", {1: "practice", 2: "slower", 3: "faster", 4: "drill",
                                                                 5: "jump_around"})
    labels = [c["label"] for c in st.snapshot()["foot"]["cells"][:5]]
    assert labels[3] == "DRILL" and labels[4] == "JUMP AROUND"  # an unknown job still shows, as its own name


def test_a_film_bank_once_the_router_has_one(board):
    """FILM is bank 8 since D100 (fcb_router.FILM_BANK, practice.FILM_SWITCHES)."""
    st = RigState(board)
    st.feed(("addr", 8, 1))
    snap = st.snapshot()
    assert snap["mode"] == "film" and [c["label"] for c in snap["foot"]["cells"][:5]] == \
        ["START", "RETAKE", "HEAR LAST", "KEEP", "NEXT"]
    st.practice_ctx = {"film": "armed"}
    assert cells(st.snapshot())[1]["label"] == "● ROLL" and not cells(st.snapshot())[1]["on"]
    st.practice_ctx = {"film": "recording"}
    assert cells(st.snapshot())[1]["label"] == "■ STOP" and cells(st.snapshot())[1]["on"]


def test_learns_own_jobs_follow_the_run():
    """D100's LEARN jobs: SW1 starts today's plan first, SW4 names what its next press does, SW5 is the
    plan's next step while it runs."""
    assert job_words("play", {"plan": "ready"}) == ("▶ TODAY", "today's plan")
    assert job_words("play", {"plan": "running"})[0] == "PAUSE" and job_words("play", {"playing": True})[0] == "■ STOP"
    assert job_words("play", {"plan": "done"})[0] == "▶ ■"
    assert [job_words("drill-cycle", {"drill": m})[0] for m in ("whole", "drill", "chain")] == ["DRILL", "CHAIN", "WHOLE"]
    assert job_words("next", {"plan": "running"})[0] == "NEXT STEP" and job_words("next")[0] == "NEXT"


def test_a_sound_picked_on_screen_is_play(board):
    st = RigState(board)
    st.feed(("addr", PRACTICE, 1))
    assert st.mode == LEARN
    st.went_to(3)
    assert st.mode == PLAY


def test_job_words_follow_the_run():
    assert job_words("practice", {"plan": "running"}) == ("PAUSE", "today's plan")
    assert job_words("practice", {"plan": "paused"})[0] == "RESUME"
    assert job_words("practice", {"playing": True})[0] == "■ STOP"
    assert job_words("discard", {"plan": "running"})[0] == "NEXT STEP"
    assert job_words("discard", {"take": True})[0] == "DISCARD" and job_words("record", {"take": True})[0] == "KEEP"


def test_clean_in_a_row_counts_like_the_trainer():
    p = lambda clean, speed=0.85, loop=None: {"clean": clean, "speed": speed, "loop": loop}
    assert clean_run([], 3) == 0
    assert clean_run([p(True), p(False), p(True), p(True)], 3) == 2
    assert clean_run([p(True, 0.8), p(True), p(True)], 3) == 2  # a new speed starts a new run
    assert clean_run([p(True, loop=[2, 3]), p(True)], 3) == 1  # so does a new loop
    run4 = [p(True)] * 4
    assert clean_run(run4, 3) == 3 and clean_run(run4, 3, trainer=True) == 1  # the trainer starts again after 3


def test_learn_view_has_the_two_metre_numbers():
    shorts = {"name": "Eruption tapping", "hear": "backing", "text": "Pass · 92",
              "coach": {"speed": 0.85, "loop": [4, 5], "bars": [0, 2, 4, 6, 8, 10, 12], "clean_run": 3, "trainer": True,
                        "passes": [{"score": 88.4, "clean": False, "speed": 0.85, "loop": [4, 5]},
                                   {"score": 92.2, "clean": True, "speed": 0.85, "loop": [4, 5], "best": "New best"}],
                        "weak": {"bars": [{"bar": 5, "miss": 0.31, "ready": True}, {"bar": 1, "miss": 0.02, "ready": True}]}},
              "plan": {"state": "running", "step": 1, "plan": {"steps": [{"title": "Warm-up"}, {"title": "Weak spots"}]},
                       "ends_at": 1000.0, "counting": True}}
    v = learn_view(shorts)
    assert (v["speed"], v["score"], v["clean"], v["scoreSpeed"]) == (85, 92, True, 85)
    assert (v["cleanRun"], v["cleanNeed"], v["where"], v["bars"]) == (1, 3, "bars 5–6", 7)
    assert v["heat"] == [-1, 0.02, -1, -1, -1, 0.31, -1]
    assert (v["plan"], v["step"], v["stepNo"], v["steps"]) == ("running", "Weak spots", 2, 2)
    assert v["said"] == "Pass · 92" and v["best"] == "New best"
    empty = learn_view({})
    assert empty["speed"] is None and empty["score"] is None and empty["where"] == "whole Section" and empty["heat"] == []


def test_the_screen_strings_say_it_plainly():
    """D99's plain-words pass: no "st", no DISPLAY ONLY, no SHORTS for practice, the pitch shifter out of the header."""
    qml = Path(st_mod.__file__).parent / "qml"
    main = (qml / "Main.qml").read_text()
    assert '"DISPLAY ONLY"' not in main and "TuningPicker" not in main and '" st"' not in main
    assert 'word: "Learn"' in (qml / "ModeBar.qml").read_text() and 'title: "Pitch shift"' in main  # LEARN: a mode (D105)
    assert not (qml / "TuningPicker.qml").exists()
    assert 'title: "Practice options"' in (qml / "ShortsPanel.qml").read_text()
