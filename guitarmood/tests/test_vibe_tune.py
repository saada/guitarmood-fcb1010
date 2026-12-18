"""VIBE's tune kind (tone by words): the agent is told which preset is playing and how to tune it,
can't touch the live rig, and leaves before/after renders that GuitarMood plays level-matched."""

import os
import subprocess

import pytest

from guitarmood import app, vibe
from guitarmood.board import Board, t3k
from guitarmood.state import RigState


@pytest.fixture
def started(tmp_path, monkeypatch):
    """vibe.start with git and claude stood in for: -> the Popen calls it made."""
    monkeypatch.setattr(vibe, "ROOT", tmp_path / "jobs")
    monkeypatch.setattr(vibe, "_git", lambda *a, cwd=None, check=True: subprocess.CompletedProcess(a, 0, "", ""))
    monkeypatch.setattr(vibe, "main_repo", lambda: tmp_path / "repo")
    monkeypatch.setattr(vibe.shutil, "which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr(vibe, "jobs", lambda: [])
    calls = []

    class Proc:
        pid = 999999

    def popen(cmd, **kw):
        calls.append((cmd, kw))
        return Proc()
    monkeypatch.setattr(vibe.subprocess, "Popen", popen)
    return calls


def test_a_tune_knows_the_preset_and_how_to_tune_it(started):
    current = '"Train of Thought" (rigs/36-train-of-thought.json, its tone.csv row "36-train-of-thought", PC 36, bank 0 SW3; the heavy channel)'
    job = vibe.start("the lead is too fizzy", "tune", current=current)
    cmd, kw = started[0]
    system = cmd[cmd.index("--append-system-prompt") + 1]
    assert cmd[cmd.index("-p") + 1] == 'Tune the preset I\'m playing ("Train of Thought"): the lead is too fizzy'
    assert current in system and "tone3000.py tune" in system and "rigs/vocab.csv" in system
    assert "knobs.py" in system and "hicut.freq" in system  # the same knobs the owner turns
    assert f"--wav {vibe.ROOT / job['id'] / 'ab'}/before" in system and "+-0.3 LU" in system
    assert job["kind"] == "tune" and job["current"] == current
    assert kw["env"]["TONE3000_NO_LIVE"] == "1"  # every job: tone3000.py refuses build and --apply
    with pytest.raises(ValueError, match="preset"):
        vibe.start("warmer", "tune")


def test_a_pedal_job_works_on_the_playing_preset_in_its_fixed_slot(started):
    """+ PEDAL on the board: a TONE3000 capture into the playing preset's slot, level kept, A/B renders."""
    current = '"Satan 50 Modern" (rigs/14-satan-50-modern.json, PC 14, bank 5 SW2; the heavy channel)'
    job = vibe.start("a Klon-style boost on SW8 for the solos", "pedal", current=current)
    cmd, kw = started[0]
    system = cmd[cmd.index("--append-system-prompt") + 1]
    assert cmd[cmd.index("-p") + 1] == 'Add a pedal to the preset I\'m playing ("Satan 50 Modern"): a Klon-style boost on SW8 for the solos'
    assert current in system and "tone3000.py cached" in system and "Fixed slots" in system
    assert "never move, add or reorder other slots" in system and "knobs.py" in system
    assert f"--wav {vibe.ROOT / job['id'] / 'ab'}/after" in system
    assert job["kind"] == "pedal" and kw["env"]["TONE3000_NO_LIVE"] == "1"
    started.clear()
    with pytest.raises(ValueError, match="preset"):
        vibe.start("a fuzz", "pedal")
    assert started == []  # refused before any worktree or agent


def test_a_new_song_from_an_empty_switch_is_told_where_it_goes(started):
    job = vibe.start("Comfortably Numb, the PULSE solo", "song", where=(4, 5))
    cmd = started[0][0]
    assert cmd[cmd.index("-p") + 1].endswith("Put it on bank 4's SW5, which is empty.")
    assert job["where"] == [4, 5]
    vibe.start("Pink Floyd bank", "bank", where=(4, 5))  # a bank picks its own number
    assert "Put it on" not in started[1][0][started[1][0].index("-p") + 1]


def test_every_vibe_job_runs_with_the_live_rig_fenced_off(started):
    vibe.start("Comfortably Numb, the PULSE solo", "song")
    assert started[0][1]["env"]["TONE3000_NO_LIVE"] == "1"


def test_tone3000_refuses_live_writes_under_the_fence(monkeypatch):
    monkeypatch.setenv("TONE3000_NO_LIVE", "1")
    with pytest.raises(SystemExit, match="refused"):
        t3k.refuse_live("build")
    with pytest.raises(SystemExit, match="refused"):
        t3k.cli_tune(["*", "warmer", "--apply"])  # refused before tone.csv is read or written
    monkeypatch.delenv("TONE3000_NO_LIVE")
    t3k.refuse_live("build")  # without the fence: no-op
    src = open(t3k.__file__).read()
    assert 'if cmd in ("build", "configure"):\n        refuse_live(cmd)' in src


def test_ab_files_take_a_wav_or_rigsims_folder(tmp_path):
    before = tmp_path / "before"
    before.mkdir()
    (before / "Train of Thought-1a2b3c4d.wav").write_bytes(b"RIFF")
    after = tmp_path / "after.wav"
    after.write_bytes(b"RIFF")
    assert vibe.ab_files({"ab": {"before": str(before), "after": str(after)}}) == {
        "before": str(before / "Train of Thought-1a2b3c4d.wav"), "after": str(after)}
    (before / "another.wav").write_bytes(b"RIFF")  # two renders: which one is ambiguous
    assert vibe.ab_files({"ab": {"before": str(before), "after": str(tmp_path / "gone.wav")}}) == {}
    assert vibe.ab_files(None) == {}


def test_the_ab_plays_both_at_practice_level():
    assert app.practice_level_db(-14.2) == -1.8 and app.practice_level_db(-13.9) == -2.1
    assert app.practice_level_db(None) == -2.0


def test_the_tune_is_told_which_preset_is_playing():
    st = RigState(Board())
    name, desc = app.current_preset(st)
    r = st.board.rigs[st.heavy_pc]
    assert name == r["name"] and f'"{r["name"]}"' in desc
    assert os.path.basename(r["_file"]) in desc and f"PC {st.heavy_pc}" in desc and "heavy channel" in desc


def test_switching_a_to_b_lands_where_the_other_was(tmp_path):
    """A real mpv (no sound: --ao=null): the seek waits for the file to load, then the loop goes on."""
    import time
    from guitarmood.board import qr
    pm = qr.fcb_router.practice_mod
    wav = tmp_path / "after.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=f=330:d=2", str(wav)], check=True)
    p = pm.Mpv(str(wav), 0.0, 2.0, 1.0, -2.0, ao=(["--ao=null"], {}), loop=True)
    try:
        assert app.ab_seek(p, 1.2)
        time.sleep(0.15)
        assert 1.15 <= p.position() <= 1.6
    finally:
        p.close()
    assert not p.alive()
