"""The song studio's backend (studio.py, experiments D57): songs, the Backing queue that never runs
Demucs while the rig is live, the waveform, and saving Sections into Practice's library.
Nothing plays and nothing runs Demucs: a fake one writes short stems."""

import json
import subprocess
import sys
import textwrap
import threading
import time

import pytest

from guitarmood.board import qr  # noqa: F401 - puts the rig repo on sys.path
import practice  # noqa: E402
import studio  # noqa: E402


def tone(path, seconds=2.0, freq=440, title=None):
    meta = ["-metadata", f"title={title}"] if title else []
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency={freq}:duration={seconds}",
                    "-ar", "44100", "-ac", "2", *meta, str(path)], check=True)
    return path


REAL = {}  # what the fixture stands in for


@pytest.fixture
def home(tmp_path, monkeypatch):
    """RECORDS and the Section library in tmp; no worker is ever spawned."""
    records = tmp_path / "records"
    records.mkdir()
    section = tmp_path / "shorts" / "section.json"
    section.parent.mkdir()
    monkeypatch.setattr(studio, "RECORDS", records)
    monkeypatch.setattr(practice, "SECTION", section)
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setenv("SHORTS_NO_WORKER", "1")
    from guitarmood import studio_bridge

    def no_grid(song_id):  # never librosa in a test (the ones about the grid put in their own)
        raise RuntimeError("no beat grid in tests")
    REAL.setdefault("song_grid", studio_bridge.song_grid)
    monkeypatch.setattr(studio_bridge, "song_grid", no_grid)
    return tmp_path


def fake_stems(record, work, progress, rig_live, poll):
    out = work / "htdemucs_6s" / record.stem
    out.mkdir(parents=True)
    for i, s in enumerate(studio.STEMS):
        tone(out / f"{s}.wav", 1.0, 200 + 100 * i)
    progress(0.5)
    return {s: out / f"{s}.wav" for s in studio.STEMS}


# ---------------------------------------------------------------- songs
def test_adding_a_song_copies_it_under_its_title_and_queues_its_backing(home):
    src = tone(home / "Downloads As I Am.mp3", title="As I Am")
    spawned = []
    s = studio.add_song(src, spawn=lambda: spawned.append(1))
    assert s["id"] == "as-i-am" and s["title"] == "As I Am"
    assert (studio.RECORDS / "as-i-am.mp3").read_bytes() == src.read_bytes()
    assert s["job"]["state"] == "waiting" and s["backings"] == {"guitar": None, "guitar+vocals": None}
    again = studio.add_song(src, spawn=lambda: spawned.append(1))  # the same file: the same song, one job
    assert again["id"] == "as-i-am" and len(studio.jobs()) == 1
    assert [x["id"] for x in studio.songs()] == ["as-i-am"]


def test_a_different_file_with_the_same_title_is_another_song(home):
    studio.add_song(tone(home / "a.flac", 1.0, title="Song"), queue=False)
    b = studio.add_song(tone(home / "b.flac", 2.0, title="Song"), queue=False)
    assert b["id"] == "song-2" and len(studio.songs()) == 2


def test_not_audio_is_refused(home):
    (home / "notes.txt").write_text("hi")
    with pytest.raises(studio.StudioError):
        studio.add_song(home / "notes.txt")


# ---------------------------------------------------------------- the Backing queue
def test_the_worker_waits_for_the_rig_then_makes_both_backings(home):
    studio.add_song(tone(home / "song.flac", 1.0), spawn=lambda: None)
    live = iter([True, True, False])
    notes = []
    said = studio.worker(rig_live=lambda: next(live, False), separate=fake_stems, poll=0.01,
                         notify=lambda *a: notes.append(a))
    assert said == "queue empty (1 done)"
    s = studio.song("song")
    assert s["job"]["state"] == "done"
    for remove in studio.BACKINGS:
        assert studio.meta(s["backings"][remove])["duration"] == pytest.approx(1.0, abs=0.05)
    assert sorted(p.name for p in studio.stems_dir("song").iterdir()) == ["drums.flac", "guitar.flac", "vocals.flac"]
    assert not (studio.queue_dir() / "song.work").exists()  # the work folder (Demucs' WAVs) is gone
    assert notes and notes[0][0] == "Backing ready"


def test_a_failed_backing_does_not_stop_the_queue(home):
    for name in ("a", "b"):
        studio.add_song(tone(home / f"{name}.flac", 1.0), spawn=lambda: None)
        time.sleep(0.01)  # queued in order

    def separate(record, *a):
        if record.stem == "a":
            raise RuntimeError("out of memory")
        return fake_stems(record, *a)

    studio.worker(rig_live=lambda: False, separate=separate, poll=0.01, notify=lambda *a: None)
    assert studio.job("a")["state"] == "failed" and "out of memory" in studio.job("a")["error"]
    assert studio.job("b")["state"] == "done"
    assert studio.queue_backing("a", spawn=lambda: None)["state"] == "waiting"  # queue it again


def test_one_worker_at_a_time(home):
    studio.queue_dir().mkdir(parents=True)
    with studio._lock_path().open("a") as fh:
        import fcntl
        fcntl.flock(fh, fcntl.LOCK_EX)
        assert studio.worker_alive()
        assert studio.worker(rig_live=lambda: False, separate=fake_stems) == "another worker is running"
    assert not studio.worker_alive()


FAKE_DEMUCS = textwrap.dedent("""
    import subprocess, sys, time
    from pathlib import Path
    out = Path(sys.argv[sys.argv.index("-o") + 1]) / "htdemucs_6s" / Path(sys.argv[-1]).stem
    out.mkdir(parents=True)
    for i in range(1, 21):
        print(f" {i * 5}%|###| {i * 0.5:.2f}/10.0 [00:01<00:01]", end="\\r", flush=True)
        time.sleep(0.05)
    for s in ("drums", "bass", "other", "vocals", "guitar", "piano"):
        subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=duration=1", "-ac", "2", str(out / f"{s}.wav")], check=True)
""")


def test_demucs_is_paused_while_the_rig_is_live(home, monkeypatch, tmp_path):
    script = tmp_path / "fake_demucs.py"
    script.write_text(FAKE_DEMUCS)
    monkeypatch.setattr(studio, "DEMUCS", [sys.executable, str(script)])
    record = tone(studio.RECORDS / "song.flac", 1.0)
    work = tmp_path / "work"
    work.mkdir()
    seen, t0 = [], time.monotonic()

    def rig_live():  # the owner plays from 0.3 s to 0.9 s
        return 0.3 < time.monotonic() - t0 < 0.9

    stems = studio.demucs(record, work, lambda p, note="": seen.append((round(time.monotonic() - t0, 2), p, note)),
                          rig_live=rig_live, poll=0.05)
    assert all(p.is_file() for p in stems.values())
    paused = [x for x in seen if x[2]]
    assert paused and all(0.25 <= t < 1.1 for t, _, _ in paused)
    frozen = [p for _, p, _ in paused[1:]]
    assert len(set(frozen)) <= 1, "Demucs kept going while the rig was live"
    assert max(p for _, p, _ in seen) == pytest.approx(0.99, abs=0.06)


def test_cancelling_a_running_backing_moves_on(home):
    studio.add_song(tone(home / "song.flac", 1.0), spawn=lambda: None)

    def separate(record, work, progress, *a):
        studio.cancel_backing("song")
        progress(0.2)  # the job is gone: the worker drops it
        raise AssertionError("not reached")

    assert studio.worker(rig_live=lambda: False, separate=separate, poll=0.01) == "queue empty (0 done)"
    assert studio.job("song") is None and not studio.song("song")["backings"]["guitar"]


# ---------------------------------------------------------------- the waveform
def test_peaks_are_the_waveform_at_20_per_second_and_cached(home):
    record = tone(studio.RECORDS / "song.flac", 3.0)
    p = studio.peaks(record)
    assert p["rate"] == 20 and p["duration"] == pytest.approx(3.0, abs=0.01)
    assert len(p["peaks"]) == 60 and max(p["peaks"]) == 255 and min(p["peaks"][2:-2]) > 200  # a steady sine
    assert list((home / "cache" / "guitarmood" / "peaks").iterdir())
    assert studio.peaks(record) == p


# ---------------------------------------------------------------- Sections
def test_a_section_gets_a_two_bar_run_in_and_joins_the_library(home):
    tone(studio.RECORDS / "song.flac", 60.0)
    a = studio.save_section("song", "the  riff", 10.0, 30.0, bpm=120)
    assert a["id"] == "song-the-riff" and a["cue"] == 6.0  # two bars at 120 = 4 s
    assert a["backing_record"].endswith("backing/song.no-guitar.flac") and a["backing"] == {"remove": ["guitar"]}
    b = studio.save_section("song", "unison", 40.0, 55.0, remove="guitar+vocals")
    assert b["cue"] == 36.0 and b["backing_record"].endswith("song.no-guitar-no-vocals.flac")
    assert [s["id"] for s in studio.sections_of("song")] == ["song-the-riff", "song-unison"]
    assert [s["order"] for s in practice.library()] == [1, 2]
    again = studio.save_section("song", "unison", 41.0, 56.0, section_id="song-unison", cue=39.5)
    assert again["id"] == "song-unison" and again["order"] == 2 and again["cue"] == 39.5
    assert studio.section_remove(again) == "guitar"
    assert len(practice.library()) == 2
    studio.delete_section("song-the-riff")
    assert [s["id"] for s in practice.library()] == ["song-unison"]


@pytest.mark.parametrize("args, why", [
    (("", 10, 20), "name"), (("x", 20, 10), "before the end"), (("x", 10, 90), "past the song's end"),
])
def test_a_bad_section_is_refused(home, args, why):
    tone(studio.RECORDS / "song.flac", 60.0)
    with pytest.raises(studio.StudioError, match=why):
        studio.save_section("song", *args)


def test_the_shell_lists_songs(home, capsys):
    tone(studio.RECORDS / "song.flac", 1.0, title="My Song")
    assert studio.main(["studio.py", "songs"]) == 0
    assert "My Song (0:01.0) · no Backing" in capsys.readouterr().out


# ---------------------------------------------------------------- "Ask Claude" (suggest.py)
FAKE_CLAUDE = """#!/usr/bin/env python3
import json, os, sys, time
def emit(ev): print(json.dumps(ev), flush=True)
system = sys.argv[sys.argv.index("--append-system-prompt") + 1]
open("prompt.txt", "w").write(system)
emit({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash",
      "input": {"command": "nice -n 19 uv run studio_analysis.py overview song"}}]}})
time.sleep(0.2)
r = os.environ.get("FAKE_RESULT")
if r:
    open("result.json", "w").write(r)
emit({"type": "result", "subtype": "success", "is_error": False, "duration_ms": 900, "result": os.environ.get("FAKE_FINAL", "done")})
"""


@pytest.fixture
def ask(home, tmp_path, monkeypatch):
    import os

    from guitarmood import suggest
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "claude").write_text(FAKE_CLAUDE)
    (bin_dir / "claude").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
    monkeypatch.setattr(suggest, "ROOT", tmp_path / "suggest")
    tone(studio.RECORDS / "song.flac", 60.0, title="Song")
    return suggest


def wait(suggest, job_id, timeout=10):
    for _ in range(int(timeout / 0.05)):
        st = suggest.status(job_id)
        if st["state"] != "running":
            return st
        time.sleep(0.05)
    raise AssertionError("still running")


def test_asking_claude_proposes_markers_without_saving(ask, monkeypatch):
    studio.save_section("song", "intro", 4.0, 12.0)
    monkeypatch.setenv("FAKE_RESULT", json.dumps({"name": "Song unison", "first_note": "20.5", "end": 41.2, "bpm": 129,
                                                  "remove": "guitar+vocals", "confidence": "high", "why": "Keys and guitar."}))
    job = ask.start("song", "  the unison ")
    st = wait(ask, job["id"])
    assert st["state"] == "done" and st["part"] == "the unison"
    assert st["result"] == {"name": "Song unison", "first_note": 20.5, "end": 41.2, "bpm": 129.0, "remove": "guitar+vocals",
                            "confidence": "high", "why": "Keys and guitar.", "sources": []}
    prompt = (ask.ROOT / job["id"] / "prompt.txt").read_text()
    assert '"the unison"' in prompt and "intro: first note 0:04.0, end 0:12.0" in prompt
    assert ask.log(job["id"])[0]["text"].startswith("$ nice -n 19 uv run studio_analysis.py")
    assert ask.latest("song")["id"] == job["id"]
    assert [s["id"] for s in studio.sections_of("song")] == ["song-intro"]  # nothing saved


@pytest.mark.parametrize("bad", ["", "not json", json.dumps({"first_note": 30, "end": 20}), json.dumps({"end": 5})])
def test_a_job_without_a_usable_proposal_failed(ask, monkeypatch, bad):
    monkeypatch.setenv("FAKE_RESULT", bad)
    st = wait(ask, ask.start("song", "solo")["id"])
    assert st["state"] == "failed" and st["result"] is None and st["error"]


def test_a_part_needs_a_name(ask):
    with pytest.raises(ValueError):
        ask.start("song", "  ")


def test_a_proposal_it_could_not_write_is_read_from_its_last_message(ask, monkeypatch):
    monkeypatch.setenv("FAKE_FINAL", 'The write was blocked. It would have held:\n\n```json\n{"name": "Song solo", '
                                     '"first_note": 488.3, "end": 516.6, "remove": "guitar"}\n```\n\nListen first.')
    st = wait(ask, ask.start("song", "solo")["id"])
    assert st["state"] == "done" and (st["result"]["first_note"], st["result"]["end"]) == (488.3, 516.6)


# ---------------------------------------------------------------- the STUDIO view's backend (studio_bridge.py)
@pytest.fixture
def qapp():
    from PySide6.QtCore import QCoreApplication
    return QCoreApplication.instance() or QCoreApplication([])


def spin(app, until, timeout=10):
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        app.processEvents()
        if until():
            return
        time.sleep(0.02)
    raise AssertionError("timed out")


def test_the_studio_previews_saves_and_never_plays_over_practice(home, qapp, monkeypatch, tmp_path):
    from guitarmood import studio_bridge, suggest
    monkeypatch.setattr(suggest, "ROOT", tmp_path / "suggest")
    monkeypatch.setenv("GUITARMOOD_STUDIO_AO", "null")  # mpv plays in real time, to nowhere
    tone(studio.RECORDS / "song.flac", 20.0, title="Song")
    stopped, saved = [], []
    st = studio_bridge.Studio(stop_practice=lambda: stopped.append(1), after_save=lambda: saved.append(1))
    st.open()
    assert [s["id"] for s in st.songs] == ["song"] and st.song["id"] == "song" and st.song["backing"] == "none"
    spin(qapp, lambda: st.wave["peaks"])
    assert len(st.wave["peaks"]) == 400 and st.wave["guitar"] == []
    st.playRange(5.0, 8.0)
    assert stopped == [1] and st.play["playing"]
    spin(qapp, lambda: st.play["pos"] > 5.3)
    st.toggle()  # pause
    assert not st.play["playing"] and st._player is None
    sid = st.saveSection({"name": "riff", "first_note": 6.0, "end": 12.0, "remove": "guitar+vocals", "bpm": 120})
    assert sid == "song-riff" and saved == [1]
    assert st.song["sections"] == [{"id": "song-riff", "name": "riff", "cue": 2.0, "first_note": 6.0, "end": 12.0,
                                    "remove": "guitar+vocals", "bpm": 120.0,
                                    "sound": {}, "hasPitch": False, "pitch_st": 0}]  # "Song" by nobody: no preset (D100)
    assert st.saveSection({"name": " ", "first_note": 1, "end": 2}) == "" and "name" in st.message
    st.setSource("guitar")
    st.playFrom(1.0)
    assert "No Backing yet" in st.message and st.play["playing"]
    st.close()
    assert not st.play["playing"] and st._player is None


# ---------------------------------------------------------------- snapping markers onto the beat (D68)
def grid_of(times, steady=None):
    steady = steady if steady is not None else [True] * len(times)
    return [[t, s] for t, s in zip(times, steady)]


BEATS = grid_of([10.0, 10.5, 11.0, 11.5, 12.0, 12.5], [True, True, False, True, True, True])


@pytest.mark.parametrize("t, want", [
    (10.2, 10.0),    # within half a beat (0.25 s) of a steady beat: onto it
    (10.3, 10.5),    # the nearest beat wins
    (10.25, 10.0),   # exactly half a beat: still snaps (a tie goes to the earlier beat)
    (11.1, 11.1),    # the nearest beat isn't steady: left where it was, never pulled onto the next one
    (9.0, 9.0),      # before the grid: too far from any beat
    (14.0, 14.0),    # after it
    (12.5, 12.5),    # already on a beat
])
def test_a_marker_snaps_onto_a_near_steady_beat_or_stays(t, want):
    import studio_analysis as sa
    assert sa.snap_to_beat(t, BEATS) == pytest.approx(want)


def test_snapping_never_moves_a_marker_further_than_max_s():
    import studio_analysis as sa
    slow = grid_of([10.0, 11.2, 12.4])  # 50 bpm: half a beat is 0.6 s, the cap is 0.3 s
    assert sa.snap_to_beat(10.29, slow) == 10.0 and sa.snap_to_beat(10.31, slow) == 10.31
    assert sa.snap_to_beat(10.31, slow, max_s=1.0) == 10.0
    assert sa.snap_to_beat(5.0, []) == 5.0


def test_what_sits_under_a_marker():
    import studio_analysis as sa
    g = {"beats": BEATS, "bars": [10.0]}
    assert [sa.grid_place(t, g) for t in (10.0, 10.502, 11.0, 11.2)] == ["bar", "beat", "", ""]
    assert sa.grid_place(10.0, {}) == ""


def test_bar_one_follows_the_kick_and_a_dropped_beat_makes_one_short_bar():
    import numpy as np

    import studio_analysis as sa
    bar = [4.0, 0.5, 1.0, 0.5]
    starts, clear = sa.bar_starts(np.tile(bar, 12))  # bar 1 on beats 0, 4, 8, …
    assert starts == list(range(0, 48, 4)) and all(clear)
    dropped = np.concatenate([np.tile(bar, 6), bar[:3], np.tile(bar, 6)])
    starts, _ = sa.bar_starts(dropped)  # the tracker missed a beat in bar 7: that bar is 3 beats, the rest 4
    assert starts[:7] == list(range(0, 28, 4)) and starts[7] == 27 and np.diff(starts[7:]).tolist() == [4] * 5
    _, clear = sa.bar_starts(np.ones(32))  # no kick to go by: no bar 1 is trusted
    assert not any(clear)


def test_the_song_grid_is_read_from_its_cache_without_running_librosa(home, monkeypatch):
    from guitarmood import studio_bridge
    import studio_analysis as sa
    tone(studio.RECORDS / "song.flac", 5.0, title="Song")
    monkeypatch.setattr(studio_bridge.subprocess, "run", lambda *a, **k: pytest.fail("ran studio_analysis"))
    assert sa.cached_song_grid("song") is None
    key = sa.song_grid_cache("song")
    key.parent.mkdir(parents=True, exist_ok=True)
    key.write_text(json.dumps({"beats": [[1.0, True]], "bars": [], "beat": 0.5}))
    assert REAL["song_grid"]("song")["beats"] == [[1.0, True]]


def test_an_uncached_song_grid_runs_as_quiet_background_work(home, monkeypatch):
    from guitarmood import studio_bridge
    tone(studio.RECORDS / "song.flac", 5.0, title="Song")
    seen = {}

    def run(cmd, **kw):
        seen.update(cmd=cmd, env=kw["env"])
        return subprocess.CompletedProcess(cmd, 0, stdout='noise\n{"beats": [[2.0, true]], "bars": []}\n', stderr="")
    monkeypatch.setattr(studio_bridge.subprocess, "run", run)
    assert REAL["song_grid"]("song")["beats"] == [[2.0, True]]
    assert seen["cmd"][seen["cmd"].index("nice"):][:3] == ["nice", "-n", "19"] and seen["cmd"][-2:] == ["song-grid", "song"]
    assert seen["env"]["OMP_NUM_THREADS"] == "1"  # one thread, D66
    monkeypatch.setattr(studio_bridge.subprocess, "run",
                        lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, stdout="", stderr="x\nlibrosa broke\n"))
    with pytest.raises(RuntimeError, match="librosa broke"):
        REAL["song_grid"]("song")


def test_markers_move_freely_until_the_grid_is_in_then_snap(home, qapp, monkeypatch, tmp_path):
    from guitarmood import studio_bridge, suggest
    monkeypatch.setattr(suggest, "ROOT", tmp_path / "suggest")
    tone(studio.RECORDS / "a.flac", 20.0, title="A")
    tone(studio.RECORDS / "b.flac", 20.0, title="B")
    release, asked = threading.Event(), []

    def fake_grid(song_id):
        asked.append(song_id)
        release.wait(10)
        if song_id == "b":
            raise RuntimeError("librosa fell over")
        return {"beats": grid_of([4.0, 4.5, 5.0, 5.5, 6.0]), "bars": [4.0], "beat": 0.5, "steady_share": 1.0}
    monkeypatch.setattr(studio_bridge, "song_grid", fake_grid)
    st = studio_bridge.Studio()
    st.selectSong("a")
    assert st.grid["state"] == "loading" and st.snap(4.2) == pytest.approx(4.2) and st.place(4.0) == ""
    release.set()
    spin(qapp, lambda: st.grid["state"] == "ready")
    assert st.grid["id"] == "a" and st.grid["bars"] == [4.0]
    assert st.snap(4.2) == 4.0 and st.snap(8.0) == pytest.approx(8.0)
    assert (st.place(4.0), st.place(4.5), st.place(4.2)) == ("bar", "beat", "")
    st.selectSong("b")  # a grid that can't be made: said so, and nothing snaps
    spin(qapp, lambda: st.grid["state"] == "failed")
    assert "librosa" in st.grid["error"] and st.snap(4.2) == pytest.approx(4.2)
    assert asked == ["a", "b"]


def test_a_grid_that_lands_after_the_song_changed_is_dropped(home, qapp, monkeypatch, tmp_path):
    from guitarmood import studio_bridge, suggest
    monkeypatch.setattr(suggest, "ROOT", tmp_path / "suggest")
    tone(studio.RECORDS / "a.flac", 20.0, title="A")
    tone(studio.RECORDS / "b.flac", 20.0, title="B")
    gates = {"a": threading.Event(), "b": threading.Event()}

    def fake_grid(song_id):
        gates[song_id].wait(10)
        return {"beats": grid_of([1.0 if song_id == "a" else 2.0]), "bars": [], "beat": 0.5}
    monkeypatch.setattr(studio_bridge, "song_grid", fake_grid)
    st = studio_bridge.Studio()
    st.selectSong("a")
    st.selectSong("b")
    gates["a"].set()
    spin(qapp, lambda: "a" not in st._grids_running)
    assert st.grid == {"id": "b", "state": "loading"}
    gates["b"].set()
    spin(qapp, lambda: st.grid["state"] == "ready")
    assert st.grid["beats"] == [[2.0, True]]


@pytest.mark.parametrize("guitar_only", [True, False])
def test_a_waveform_that_cannot_be_read_is_said_in_a_sentence(home, qapp, monkeypatch, guitar_only):
    """D119: the panel used to show ffmpeg's command line, and to keep on "reading the waveform"."""
    import os
    from guitarmood import studio_bridge
    tone(studio.RECORDS / "song.flac", 2.0, title="Song")

    def peaks(record, guitar=None, **kw):
        if guitar == os.devnull and guitar_only:
            return {"duration": 2.0, "rate": 20, "peaks": [9, 9], "guitar": []}
        raise RuntimeError("Command '['ffmpeg', '-i', 'guitar.flac']' returned non-zero exit status 1")
    monkeypatch.setattr(studio_bridge.studio, "peaks", peaks)
    monkeypatch.setattr(studio_bridge.practice, "measure", lambda *a: (-14.0, -1.0))
    st = studio_bridge.Studio()
    st.open()
    spin(qapp, lambda: st.wave.get("peaks") or st.wave.get("error"))
    st.close()
    if guitar_only:
        assert st.wave["peaks"] == [9, 9] and st.message == studio_bridge.NO_GUITAR_WAVE
    else:
        assert st.wave["error"] == studio_bridge.NO_WAVE
    assert "ffmpeg" not in st.message + st.wave.get("error", "")
