"""notes.py (experiments D61): the cache, the fingering on B E A D G B E, the ghost and top-line
filters, and GuitarMood's NOTES view on top of them. basic-pitch itself never runs here: its
transcription is a subprocess, stood in for."""

import json
import subprocess
import time

import pytest

from guitarmood.board import qr  # noqa: F401 - puts the rig repo on sys.path

import notes  # noqa: E402
import practice  # noqa: E402
import studio  # noqa: E402


def n(t, m, d=0.2, a=0.6):
    return [t, d, m, a]


def test_a_scale_stays_in_one_position():
    # A minor pentatonic from A2 up two octaves: playable at the 5th fret on every string
    scale = [45, 48, 50, 52, 55, 57, 60, 62, 64, 67, 69, 72]
    f = notes.fingering([n(k * 0.2, m) for k, m in enumerate(scale)])
    assert all(x is not None for x in f)
    frets = [x[1] for x in f if x[1] > 0]  # open strings are free
    assert max(frets) - min(frets) <= 5, f  # one hand position, no shifts up and down the neck
    for (s, fr), m in zip(f, scale):  # and each is the right note on its string
        assert notes.TUNING[len(notes.TUNING) - s] + fr == m


def test_a_chord_takes_distinct_strings_and_low_b_is_reachable():
    chord = [n(0, 40), n(0.005, 47), n(0.01, 52)]  # E5 power chord with the octave
    f = notes.fingering(chord)
    assert len({s for s, _ in f}) == 3
    assert notes.fingering([n(0, 35)]) == [(7, 0)]  # the open low B
    assert notes.fingering([n(0, 30)]) == [None]  # under the seven-string's range


def test_ghosts_drop_quiet_partials_but_not_a_real_chord():
    riff = [n(0, 40, 0.3, 0.8), n(0.01, 52, 0.3, 0.3), n(0.012, 59, 0.2, 0.25)]  # E2 with its 2nd and 3rd harmonics
    assert notes.ghosts(riff) == {1, 2}
    chord = [n(0, 40, 1, 0.6), n(0.01, 47, 1, 0.55), n(0.02, 52, 1, 0.5)]  # strummed evenly
    assert notes.ghosts(chord) == set()


def test_the_top_line_drops_the_part_underneath():
    lead = [n(k * 0.25, m, 0.25) for k, m in enumerate([72, 74, 76, 77, 79, 77, 76, 74])]
    rhythm = [n(k * 0.5, 40, 0.5) for k in range(4)]
    rest = [n(2.6, 41, 0.4)]  # the rhythm part alone while the lead rests
    keep = notes.top_line(lead + rhythm + rest)
    assert sorted(keep) == list(range(len(lead)))


@pytest.fixture
def records(tmp_path, monkeypatch):
    monkeypatch.setattr(studio, "RECORDS", tmp_path)
    d = tmp_path / "stems" / "song"
    d.mkdir(parents=True)
    (d / "guitar.flac").write_bytes(b"x")
    (tmp_path / "song.mp3").write_bytes(b"x")  # a Section's Record must exist
    cache = {"version": notes.VERSION, "song": "song", "stem_lag": 0.025,
             "notes": [n(9.5, 45), n(10.0, 48), n(10.5, 50), n(10.51, 62, 0.2, 0.2), n(30.0, 52)]}
    (d / "notes.json").write_text(json.dumps(cache))
    return tmp_path


def test_section_notes_cuts_the_section_and_fingers_it(records):
    s = {"name": "Riff", "record": str(records / "song.mp3"), "cue": 8.0, "first_note": 10.0, "end": 20.0}
    sn = notes.section_notes(s, lead=0.6)
    assert [x["midi"] for x in sn["notes"]] == [45, 48, 50]  # 62 is 50's ghost; 30 s is past the end
    assert all(x["string"] and x["fret"] >= 0 for x in sn["notes"])
    assert notes.section_notes({**s, "record": "other.mp3"}) is None
    (records / "stems" / "song" / "notes.json").write_text(json.dumps({"version": -1, "notes": []}))
    assert notes.cached("song") is None  # an old cache is made again


# ---------------------------------------------------------------- the NOTES view
@pytest.fixture
def qapp():
    from PySide6.QtCore import QCoreApplication
    return QCoreApplication.instance() or QCoreApplication([])


def wait_for(qapp, cond, timeout=10):
    t = time.monotonic()
    while not cond():
        assert time.monotonic() - t < timeout, "timed out"
        qapp.processEvents()
        time.sleep(0.02)


@pytest.fixture
def section(tmp_path, records, monkeypatch):
    path = tmp_path / "shorts" / "section.json"
    path.parent.mkdir()
    s = {"name": "Riff solo", "record": str(records / "song.mp3"), "cue": 8.0, "first_note": 10.0, "end": 20.0}
    path.write_text(json.dumps(s))
    monkeypatch.setattr(practice, "SECTION", path)
    return path


def test_the_view_shows_the_section_follows_practice_and_switches_part(qapp, section):
    from guitarmood import notes_bridge
    where = [None]
    nv = notes_bridge.Notes(position=lambda: where[0])
    nv.open()
    sec = nv.state["section"]
    assert sec["name"] == "Riff solo" and nv.state["part"] == "top"  # a solo opens on its top line
    assert [x["midi"] for x in sec["notes"]] == [45, 48, 50] and sec["from"] == 9.0
    assert nv.pos == -1.0
    where[0] = 12.5
    wait_for(qapp, lambda: nv.pos == 12.5)
    nv.setPart("all")
    assert nv.state["part"] == "all"
    nv.close()


def test_an_untranscribed_song_is_transcribed_once_then_shown(qapp, section, records, monkeypatch):
    from guitarmood import notes_bridge
    (records / "stems" / "song" / "notes.json").unlink()
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        time.sleep(0.1)
        (records / "stems" / "song" / "notes.json").write_text(json.dumps(
            {"version": notes.VERSION, "song": "song", "notes": [n(11.0, 57)]}))
        return subprocess.CompletedProcess(cmd, 0, "1 notes", "")
    monkeypatch.setattr(notes_bridge.subprocess, "run", run)
    nv = notes_bridge.Notes()
    nv.open()
    assert nv.state["section"]["notes"] is None and nv.state["status"].startswith("Transcribing")
    nv.refresh()  # a second look while it runs doesn't start another
    wait_for(qapp, lambda: nv.state["section"]["notes"])
    assert len(calls) == 1 and calls[0][-2:] == ["transcribe", "song"] and calls[0][:3] == ["nice", "-n", "19"]
    assert [x["midi"] for x in nv.state["section"]["notes"]] == [57] and nv.state["status"] == ""
    nv.close()


def test_no_stem_says_how_to_get_one(qapp, section, records):
    from guitarmood import notes_bridge
    (records / "stems" / "song" / "guitar.flac").unlink()
    (records / "stems" / "song" / "notes.json").unlink()
    nv = notes_bridge.Notes()
    nv.open()
    assert "Backing" in nv.state["status"]
    nv.close()


def test_the_tab_marks_the_notes_missed_and_shades_the_weak_bars(records):
    """Weak spots (D71) on the tab: a tab note within 50 ms of a note the scorer saw missed in half the
    passes is marked, and the worst bars come with their level and rank."""
    from guitarmood import notes_bridge
    s = {"name": "Riff", "record": str(records / "song.mp3"), "cue": 8.0, "first_note": 10.0, "end": 20.0}
    weak = {"passes": 6, "top": [1, 0], "marks": [{"t": 10.03, "bar": 0}, {"t": 12.0, "bar": 1}],
            "bars": [{"bar": 0, "level": 2, "ready": True}, {"bar": 1, "level": 3, "ready": True},
                     {"bar": 2, "level": 0, "ready": False}]}
    v = notes_bridge.section_view(s, {"bars": [10.0, 12.0, 14.0], "weak": weak})
    assert [x["missed"] for x in v["notes"]] == [False, True, False]  # 9.5, 10.0 (30 ms off a mark), 10.5
    assert v["marks"] == [10.03, 12.0] and v["weak_passes"] == 6
    assert v["weak"] == [{"bar": 1, "level": 3, "rank": 1}, {"bar": 0, "level": 2, "rank": 2}]
    assert notes_bridge.section_view(s, {"bars": []})["weak"] == []  # no weak spots yet: nothing marked


# ---------------------------------------------------------------- the owner's corrections (D78)
def test_a_pinned_note_keeps_its_place_and_its_neighbours_fit_around_it():
    run = [n(k * 0.2, m) for k, m in enumerate([57, 59, 60, 62])]  # A B C D
    free = notes.fingering(run)
    assert free[0] == (3, 2)  # the model plays the A on the G string
    got = notes.fingering(run, {0: (4, 7)})  # the owner plays it on the D string at the 7th fret
    assert got[0] == (4, 7) and got != free
    for (s, f), x in zip(got, run):
        assert notes.midi_at(s, f) == x[2]
    assert all(4 <= f <= 10 for _, f in got if f > 0)  # the rest stay by the hand there, not back at the 2nd fret


def test_corrections_win_over_the_model_and_survive_a_retranscription(records):
    s = {"name": "Riff", "record": str(records / "song.mp3"), "cue": 8.0, "first_note": 10.0, "end": 20.0}
    c = notes.load_corrections("song")
    assert c == {"v": 1, "edits": {}, "added": [], "verified": []}
    notes.edit(c, notes.note_id(10.0, 48), string=4, fret=0)   # 48 (C3) heard as D3: on the open D string
    notes.edit(c, notes.note_id(9.5, 45), delete=True)          # a ghost the model heard
    notes.edit(c, notes.note_id(10.51, 62), tech="b")           # touching the model's own ghost keeps it
    added = notes.add(c, 11.0, 2, 3)                            # a note it missed: D4 on the B string
    notes.set_verified(c, 10.0)
    notes.save_corrections("song", c)
    sn = notes.section_notes(s, lead=0.6)
    got = [(x["t"], x["midi"], x["string"], x["fret"], x["tech"], x["edited"], x["added"]) for x in sn["notes"]]
    assert got == [(10.0, 50, 4, 0, "", True, False), (10.5, 50, *got[1][2:4], "", False, False),
                   (10.51, 62, *got[2][2:4], "b", True, False), (11.0, 62, 2, 3, "", True, True)]
    assert sn["notes"][3]["id"] == added
    # a re-transcription moves the times a little: the edits find their notes again by pitch
    d = records / "stems" / "song" / "notes.json"
    cache = json.loads(d.read_text())
    cache["notes"] = [[t + 0.012, dd, m, a] for t, dd, m, a in cache["notes"]]
    d.write_text(json.dumps(cache))
    again = notes.section_notes(s, lead=0.6)
    assert [(x["midi"], x["string"], x["fret"]) for x in again["notes"]][0] == (50, 4, 0)
    assert 45 not in [x["midi"] for x in again["notes"]]
    assert notes.is_verified(notes.load_corrections("song"), 10.0)
    # an added note is changed or deleted through its own id
    notes.edit(c, added, fret=5)
    assert c["added"][0]["fret"] == 5
    notes.edit(c, added, delete=True)
    assert c["added"] == []


def test_the_listen_check_synth_is_a_bar_long_and_not_silent():
    import numpy as np
    x = notes.synth([{"t": 10.0, "d": 0.3, "midi": 45}, {"t": 10.5, "d": 0.3, "midi": 52}, {"t": 30, "d": 1, "midi": 60}],
                    10.0, 11.0, sr=8000)
    assert len(x) == 8000 and np.abs(x[:3000]).max() > 0.1 and np.abs(x[4000:6000]).max() > 0.1


def test_the_view_marks_each_note_from_the_last_passes(records):
    from guitarmood import notes_bridge
    s = {"name": "Riff", "record": str(records / "song.mp3"), "cue": 8.0, "first_note": 10.0, "end": 20.0}
    new = {"pass": "20261212-140210", "score": 70.0, "speed": 0.8, "clean": False,
           "t": [10.0, 10.5], "bar": [0, 0], "beat": [1, 3], "midi": [48, 50], "ms": [31.0, None], "ok": [True, None],
           "played": [48, None]}
    old = {**new, "pass": "20261212-140100", "ms": [2.0, 4.0], "ok": [True, True]}
    v = notes_bridge.section_view(s, {"bars": [10.0, 12.0], "loop": [0, 0]}, records=[new, old])
    assert [x["marks"] for x in v["notes"]] == [["", ""], ["late", "hit"], ["missed", "hit"]]  # 9.5 isn't in the loop
    p = v["pass"]
    assert p["when"] == "14:02" and p["counts"]["late"] == 1 and p["counts"]["missed"] == 1
    assert p["bars"] == [{"bar": 0, "share": 1.0, "bad": 2, "notes": 2, "label": "1 missed, 1 late"}]
    assert p["lines"][0] == "Bar 1: you missed 1 of 2 notes, from beat 3. Loop it slower until it's all there."
    assert v["loop_bars"] == [0, 0] and v["verified"] == [False, False] and not v["all_verified"]
    assert notes_bridge.section_view(s, {"bars": []})["pass"] is None


def test_correcting_in_the_view_is_saved_kept_in_history_and_undone(qapp, section, records, tmp_path, monkeypatch):
    from guitarmood import notes_bridge
    import history
    monkeypatch.setenv("GUITARMOOD_HISTORY", str(tmp_path / "history"))
    said = []
    nv = notes_bridge.Notes(act=lambda action, arg: said.append((action, arg)))
    nv.open()
    nv.setPart("all")
    first = nv.state["section"]["notes"][0]  # 45 (A2) at 9.5 s
    nv.movePitch(first["id"], 2)  # up a whole step, on its own string
    x = nv.state["section"]["notes"][0]
    assert x["midi"] == 47 and x["string"] == first["string"] and x["fret"] == first["fret"] + 2 and x["edited"]
    nv.moveString(x["id"], -1)  # B2 can't go on the D string (under its open note): nothing
    assert nv.state["section"]["notes"][0]["string"] == x["string"]
    nv.moveString(x["id"], 1)  # the same B2 on the next string down: the low E's 7th fret
    y = nv.state["section"]["notes"][0]
    assert (y["midi"], y["string"], y["fret"]) == (47, first["string"] + 1, 7)
    nv.setTech(y["id"], "h")
    assert nv.state["section"]["notes"][0]["tech"] == "h"
    assert [m["kind"] for m in history.entries()] == ["tab"] * 3
    history.undo_files(history.last_undoable()["id"])  # Ctrl+Z: the technique goes
    nv.refresh()
    assert nv.state["section"]["notes"][0]["tech"] == "" and nv.state["section"]["notes"][0]["string"] == y["string"]
    nid = nv.addNote(13.0, 1, 5)
    assert nid and any(n["id"] == nid and n["midi"] == 69 for n in nv.state["section"]["notes"])
    nv.deleteNote(nid)
    assert all(n["id"] != nid for n in nv.state["section"]["notes"])
    nv.close()


def test_tapping_a_bar_loops_it_and_again_widens_it(qapp, section, monkeypatch):
    from guitarmood import notes_bridge
    coach = {"bars": [10.0, 12.0, 14.0, 16.0], "loop": None}
    monkeypatch.setattr(practice, "coach_status", lambda: coach)
    said = []
    nv = notes_bridge.Notes(act=lambda action, arg: said.append((action, arg)))
    nv.open()
    nv.tapBar(2)
    assert said[-1] == ("loop", "2-2")
    coach["loop"] = [2, 2]
    nv.refresh()
    nv.tapBar(2)  # in the loop already: a bar each side
    assert said[-1] == ("loop", "1-3")
    coach["loop"] = [1, 3]
    nv.refresh()
    nv.tapBar(3)
    assert said[-1] == ("loop", "0-3")  # clamped to the Section
    nv.tapBar(9)  # no such bar: nothing
    nv.loopAll()
    assert said[-1] == ("loop", "") and len(said) == 4
    nv.close()


def test_the_tab_picks_the_nearest_note_and_its_bar_controls_still_work():
    """NotesPanel.qml (tests/qml_notes.py, D96): a note has no MouseArea of its own; the lane picks the
    nearest note on the string under the pointer, within half a touch target. Its glyph picks it, a click
    10 px off it still does, a second click drops it, between two close notes the nearer wins, far from
    any the selection goes; a double-click adds a note on an empty string but not on a note; a typed fret
    lands on the picked note; a bar's number, ♪ and ✓ loop, listen and verify that bar."""
    import os
    import sys
    from pathlib import Path
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    out = subprocess.run([sys.executable, str(Path(__file__).with_name("qml_notes.py"))], env=env,
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    steps = {s["step"]: s for s in json.loads(out.stdout.strip().splitlines()[-1])}
    assert [steps[f"step{k}"]["selected"] for k in range(1, 6)] == ["a", "c", "", "b", ""]
    assert steps["step6"]["calls"] == [["addNote", 2.6, 5, 0]]
    assert steps["step7"] == {"step": "step7", "selected": "d", "calls": []}
    assert steps["step8"]["calls"] == [["setNote", "d", 6, 7]]
    assert steps["step9"]["calls"] == [["tapBar", 0], ["listen", 0], ["toggleVerified", 0]]
    assert "Unable to assign" not in out.stderr and "TypeError" not in out.stderr, out.stderr
