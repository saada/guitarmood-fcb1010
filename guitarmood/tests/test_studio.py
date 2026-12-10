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
