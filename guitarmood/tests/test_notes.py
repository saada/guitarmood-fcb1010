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
