"""The Short's render engine (render.py, experiments D58): a kept Take -> short.mp4 + short.json +
thumb.jpg, and the "render" kind of studio's queue. Everything is synthetic
(experiments/d58/synth_take.py): nothing plays, no camera opens, nothing touches the owner's files."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from guitarmood.board import qr  # noqa: F401 - puts the rig repo on sys.path
import practice  # noqa: E402
import render  # noqa: E402
import studio  # noqa: E402

REPO = Path(render.__file__).resolve().parent
sys.path.insert(0, str(REPO / "experiments" / "d58"))
import synth_take  # noqa: E402

pytestmark = pytest.mark.xdist_group("render")  # one worker builds the module's rendered Take once (D98)

FRAME = 1 / 60
SMALL = (216, 384)
FAST_X264 = ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "30", "-pix_fmt", "yuv420p"]


def _point(mp, truth, tmp):
    mp.setattr(studio, "RECORDS", Path(truth["records"]))
    mp.setattr(practice, "SECTION", Path(truth["shorts"]) / "section.json")
    mp.setenv("XDG_CACHE_HOME", str(tmp / "cache"))
    mp.setenv("SHORTS_NO_WORKER", "1")
    mp.setattr(render, "SIZE", SMALL)
    mp.setattr(render, "X264", FAST_X264)


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    """One synthetic Take (16 s Short: chords, fast 16ths, picked 8ths, chords), rendered once."""
    home = tmp_path_factory.mktemp("render")
    truth = synth_take.make(home)
    with pytest.MonkeyPatch.context() as mp:
        _point(mp, truth, home)
        report = render.render(truth["take"], rig_live=lambda: False, poll=0.02)
    return truth, report, home


@pytest.fixture
def rig(made, monkeypatch):
    truth, report, home = made
    _point(monkeypatch, truth, home)
    return truth, report


def ffprobe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def frames_rgb(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf", "scale=4:4", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, 4, 4, 3).mean(axis=(1, 2))


def copy_take(truth, name, change):
    """Another Take of the same Section: the synthetic one copied, its take.json changed."""
    src = Path(truth["take"])
    dst = src.with_name(name)
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("short.*", "thumb.jpg", "preview.*"))
    info = json.loads((dst / "take.json").read_text())
    change(info, dst)
    (dst / "take.json").write_text(json.dumps(info))
    return dst


# ---------------------------------------------------------------- the edit (pure)
def P(a, b, density, steady=1.0):
    return {"start": a, "end": b, "density": density, "steady": steady}


ANGLES = [{"name": "fretboard", "role": "fretboard", "start": -1, "end": 99},
          {"name": "picking", "role": "picking", "start": -1, "end": 99},
          {"name": "wide", "role": "wide", "start": -1, "end": 99}]


def test_phrases_cut_on_downbeats_every_three_to_six_seconds():
    bars = np.arange(-4, 40, 2.0)  # 120 bpm: a bar is 2 s -> two-bar phrases
    assert render.phrases(bars, 0.0, 16.0) == [(0.0, 4.0), (4.0, 8.0), (8.0, 12.0), (12.0, 16.0)]
    assert render.phrases(bars, 0.0, 17.0)[-1] == (12.0, 17.0)  # a short tail joins the last phrase
    quick = np.arange(0, 40, 0.5)  # 480 "bpm": 8 bars = 4 s
    assert all(3 <= b - a <= 6 for a, b in render.phrases(quick, 0.0, 30.0))
    assert render.phrases([], 0.0, 9.0) == [(0.0, 4.5), (4.5, 9.0)]  # no grid: even phrases


def test_the_cut_list_picks_the_angle_each_phrase_wants():
    ph = [P(0, 4, 0.5), P(4, 8, 8.0), P(8, 12, 4.0), P(12, 16, 3.5, steady=0.2), P(16, 20, 0.5), P(20, 24, 1.0)]
    assert render.cut_list(ph, ANGLES) == [(0, 4, "wide"), (4, 8, "fretboard"), (8, 12, "picking"),
                                           (12, 16, "fretboard"), (16, 24, "wide")]


def test_the_cut_list_never_uses_a_missing_angle_and_one_angle_means_no_cuts():
    ph = [P(0, 4, 0.5), P(4, 8, 8.0), P(8, 12, 4.0), P(12, 16, 0.5)]
    two = [a for a in ANGLES if a["name"] != "fretboard"]  # dropped: left out by the caller
    cuts = render.cut_list(ph, two)
    assert "fretboard" not in {c[2] for c in cuts} and cuts[1] == (4, 12, "picking")
    late = [{**ANGLES[2], "start": 9.0}, ANGLES[1]]  # the Wide camera only from 9 s
    assert render.cut_list(ph, late)[0] == (0, 12, "picking")
    assert render.cut_list(ph, [ANGLES[0]]) == [(0, 16, "fretboard")]
    assert render.cut_list(ph, []) == []


def test_a_long_shot_cuts_to_the_next_best_angle():
    ph = [P(0, 4, 0.5)] + [P(a, a + 4, 9.0) for a in range(4, 24, 4)] + [P(24, 28, 0.5)]
    cuts = render.cut_list(ph, ANGLES)
    assert all(b - a <= render.MAX_SHOT_S for a, b, _ in cuts)
    assert [c[2] for c in cuts[1:4]] == ["fretboard", "picking", "fretboard"]


def test_the_bar_grid_puts_bar_one_on_the_first_note(monkeypatch):
    import studio_analysis
    beats = np.arange(0, 60, 0.5)  # 120 bpm
    monkeypatch.setattr(studio_analysis, "features", lambda sid: {"beats": beats, "downbeats": beats[1::4]})
    s = {"record": "/x/song.flac", "cue": 10.0, "first_note": 14.0}
    grid, source = render.bar_grid(s, 14.0, 16.0)
    assert source.startswith("studio_analysis, bar 1") and 0.0 in grid and 4.0 in grid
    off = {**s, "first_note": 14.25}  # not on a beat: the analysis' own downbeats stand
    grid, source = render.bar_grid(off, 14.25, 16.0)
    assert source == "studio_analysis" and 0.25 in grid
    monkeypatch.setattr(studio_analysis, "features", lambda sid: 1 / 0)
    grid, source = render.bar_grid({**s, "bpm": 120}, 14.0, 16.0)
    assert source == "bpm" and list(grid[2:5]) == [0.0, 2.0, 4.0]


def test_xcorr_finds_a_delay_both_ways():
    rng = np.random.default_rng(1)
    ref = rng.normal(size=16000 * 4)
    for lag in (0.37, -0.21):
        n = int(round(lag * 16000))
        sig = np.roll(ref, n) + 0.3 * rng.normal(size=len(ref))
        got, conf = render.xcorr(sig, ref, 16000, 2.0)
        assert got == pytest.approx(lag, abs=1e-4) and conf > 20


# ---------------------------------------------------------------- Takes
def test_the_rig_wavs_are_matched_by_track_name(tmp_path):
    for n in ("rig-Rig_Print-2.wav", "rig-DI-2.wav", "Record Print-1.wav", "rig-Backing-1.wav"):
        (tmp_path / n).write_bytes(b"x")
    a = render.audio_files(tmp_path)
    assert {k: Path(v).name for k, v in a.items()} == {"rig": "rig-Rig_Print-2.wav", "di": "rig-DI-2.wav",
                                                        "record": "Record Print-1.wav"}
    assert render.audio_files(tmp_path, ["DI-1.wav"]) == {"rig": None, "di": None, "record": None}  # not there


def test_takes_lists_keep_and_delete(rig):
    truth, _ = rig
    first = Path(truth["take"])
    second = copy_take(truth, "29991231-235959", lambda info, d: info.update(take=2, recorded="2999-12-31 23:59:59", keeper=False))
    ts = render.takes()
    assert [t["dir"] for t in ts] == [str(second), str(first)]  # newest first
    t = ts[1]
    assert t["section"] == "song-synth-riff" and t["is_current_keeper"] and t["keeper"]
    assert t["short"] and t["thumb"] and t["report"]["duration"] == 16.0
    assert t["seconds"] == pytest.approx(truth["take_seconds"], abs=0.01)
    assert Path(t["audio"]["rig"]).name == "rig-Rig_Print-1.wav" and set(t["angles"]) == {"fretboard", "picking", "wide"}
    assert render.takes("synth-riff") == render.takes("song-synth-riff") and render.takes("other") == []
    render.keep(second)
    assert (second.parent / "keeper").resolve() == second.resolve()
    assert [t["is_current_keeper"] for t in render.takes()] == [True, False]
    render.delete(second)  # the keeper goes: `keeper` falls back to the newest other kept Take
    assert not second.exists() and (first.parent / "keeper").resolve() == first.resolve()
    with pytest.raises(render.RenderError):
        render.delete(first.parent)


def test_queueing_a_render_is_a_render_job_of_studios_queue(rig):
    truth, _ = rig
    spawned = []
    j = render.queue_render(truth["take"], spawn=lambda: spawned.append(1))
    assert j["kind"] == "render" and j["id"] == "render--synth-riff--" + Path(truth["take"]).name
    assert j["state"] == "waiting" and j["take"] == truth["take"]
    assert render.queue_render(truth["take"])["queued"] == j["queued"]  # still waiting: the same job
    studio._write_job(j["id"], state="done")
    assert render.queue_render(truth["take"])["state"] == "waiting"  # done: queued again, replacing it
    assert render.takes()[0]["job"]["id"] == j["id"]
    (studio.queue_dir() / "old-song.json").write_text(json.dumps({"id": "old-song", "state": "done"}))
    assert studio.job("old-song")["kind"] == "backing"  # job files from before kinds
    studio.cancel_backing(j["id"])
    studio.cancel_backing("old-song")


# ---------------------------------------------------------------- the render (synthetic Take)
def test_every_angle_is_synced_by_its_audio_within_a_frame(rig):
    truth, report = rig
    assert report["timeline"]["record_offset"] == pytest.approx(truth["lat"], abs=1 / 48000)
    for name, off in truth["offsets"].items():
        a = report["angles"][name]
        assert a["method"] == "audio" and a["confidence"] > render.SYNC_MIN_CONF
        # the synthetic offset counts from the first video frame; the report's from the file's start
        assert a["offset"] + a["video_start"] == pytest.approx(off, abs=FRAME / 2)


def test_the_edit_follows_the_playing(rig):
    _, report = rig
    assert [(c["start"], c["end"], c["angle"]) for c in report["cuts"]] == [
        (0.0, 4.0, "wide"), (4.0, 8.0, "fretboard"), (8.0, 12.0, "picking"), (12.0, 16.0, "wide")]
    assert report["bar_grid"] in ("bpm", "studio_analysis")


def test_the_short_is_mastered_and_the_right_shape(rig):
    truth, report = rig
    short = Path(report["short"])
    assert short == Path(truth["take"]) / "short.mp4" and (short.parent / "thumb.jpg").is_file()
    p = ffprobe(short)
    v = next(s for s in p["streams"] if s["codec_type"] == "video")
    a = next(s for s in p["streams"] if s["codec_type"] == "audio")
    assert (v["codec_name"], v["width"], v["height"], v["avg_frame_rate"], v["pix_fmt"]) == ("h264", *SMALL, "60/1", "yuv420p")
    assert (a["codec_name"], a["sample_rate"], a["channels"]) == ("aac", "48000", 2)
    assert float(v["duration"]) == pytest.approx(truth["short_s"], abs=FRAME)
    assert int(v["nb_frames"]) == round(truth["short_s"] * 60)
    au = report["audio"]
    assert au["integrated_lufs"] == pytest.approx(-14, abs=0.5) and au["true_peak_dbtp"] <= -1.0
    assert report["loudness"]["integrated_lufs"] == pytest.approx(-14, abs=0.5)
    assert au["guitar_vs_backing_db"] == pytest.approx(au["record_guitar_vs_backing_db"] + 3)
    assert au["ratio_source"] == "guitar stem" and au["dry_blend_db"] == -18.0
    assert 0 <= au["mono_sum_drop_db"] < 3 and 0 < au["low_end_share"] < 1
    assert not (Path(truth["take"]) / ".render").exists()
    assert json.loads((short.parent / "short.json").read_text())["cuts"] == report["cuts"]


def test_each_shot_shows_its_angle_in_sync(rig):
    """Every Angle flashes white for one frame at Short times 0.5, 1.5, ...: each flash must land
    on that frame (a 60 fps phone) or within the BRIO's own 30 fps frame after it."""
    truth, report = rig
    fr = frames_rgb(report["short"])
    bright = set(np.flatnonzero(fr.min(axis=1) > 200).tolist())
    colour = {"fretboard": 0, "picking": 2, "wide": 1}
    for c in report["cuts"]:
        mid = int((c["start"] + c["end"]) / 2 * 60) + 10
        assert int(np.argmax(fr[mid])) == colour[c["angle"]]
        for k in range(int(c["start"]), int(c["end"])):
            want = round((k + 0.5) * 60)
            late = 3 if c["angle"] == "wide" else 1
            assert bright & set(range(want - 1, want + late + 1)), f"no flash near frame {want} ({c['angle']})"


def test_a_dropped_or_silent_angle(rig):
    truth, _ = rig

    def change(info, d):
        info["dropped"] = ["fretboard"]
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(d / "picking.ts"), "-map", "0:v", "-c", "copy",
                        "-f", "mpegts", str(d / "picking-mute.ts")], check=True)
        info["angles"]["picking"] = "picking-mute.ts"
    d = copy_take(truth, "20000101-000000", change)
    r = render.render(d, rig_live=lambda: False, poll=0.02)
    assert "fretboard" not in {c["angle"] for c in r["cuts"]}
    assert r["angles"]["fretboard"] == {"role": "fretboard", "used": False, "reason": "dropped during the Take"}
    assert r["angles"]["picking"]["method"] == "clock"
    assert any("picking" in w and "clock" in w for w in r["warnings"])
    shutil.rmtree(d)


def test_the_preview_is_the_mastered_mix_and_is_cached(rig):
    truth, _ = rig
    p = render.mix_preview(truth["take"])
    assert p == Path(truth["take"]) / "preview.wav"
    i, tp = render.loudness(path=p)
    assert i == pytest.approx(-14, abs=0.5) and tp <= -1.0
    assert render.wav_seconds(p) == pytest.approx(truth["short_s"], abs=0.01)
    mtime = p.stat().st_mtime_ns
    assert render.mix_preview(truth["take"]) == p and p.stat().st_mtime_ns == mtime


def test_the_worker_renders_once_the_rig_closes(rig):
    truth, _ = rig
    d = copy_take(truth, "20000202-000000", lambda info, d: None)
    j = render.queue_render(d)
    live = iter([True, True])
    notes, seen = [], []
    real = studio._progress

    def spy(sid, f, note=""):
        seen.append((f, note))
        return real(sid, f, note)
    studio_progress, studio._progress = studio._progress, spy
    try:
        said = studio.worker(rig_live=lambda: next(live, False), poll=0.01, notify=lambda *a: notes.append(a))
    finally:
        studio._progress = studio_progress
    assert said == "queue empty (1 done)"
    done = studio.job(j["id"])
    assert done["state"] == "done" and done["made"]["short"] == str(d / "short.mp4") and (d / "short.mp4").is_file()
    assert notes[0][0] == "Short ready"
    assert any(n == "encoding" for _, n in seen)
    shutil.rmtree(d)
    studio.cancel_backing(j["id"])


# ---------------------------------------------------------------- full size, and refusals
def test_a_full_size_short_with_one_angle(tmp_path, monkeypatch):
    truth = synth_take.make(tmp_path, short_s=2.0, angles=("wide",), size=(1080, 1920))
    _point(monkeypatch, truth, tmp_path)
    monkeypatch.setattr(render, "SIZE", (1080, 1920))
    r = render.render(truth["take"], rig_live=lambda: False, poll=0.02)
    assert [c["angle"] for c in r["cuts"]] == ["wide"]
    v = next(s for s in ffprobe(r["short"])["streams"] if s["codec_type"] == "video")
    assert (v["codec_name"], v["width"], v["height"], v["avg_frame_rate"]) == ("h264", 1080, 1920, "60/1")
    assert int(v["nb_frames"]) == 120
    assert any("aim for" in w for w in r["warnings"])  # 2 s: shorter than a Short should be


def test_a_section_over_59_5_s_is_refused(tmp_path, monkeypatch):
    shorts = tmp_path / "shorts"
    take = shorts / "takes" / "long" / "20260101-000000"
    take.mkdir(parents=True)
    monkeypatch.setattr(practice, "SECTION", shorts / "section.json")
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", "66",
                    str(take / "rig-Rig_Print-1.wav")], check=True)
    (take / "take.json").write_text(json.dumps({"take": 1, "section": {"name": "long", "record": "/nowhere.flac", "cue": 0,
                                                "first_note": 2.0, "end": 64.0}, "audio": ["rig-Rig_Print-1.wav"],
                                                "angles": {}, "dropped": [], "keeper": True}))
    with pytest.raises(render.RenderError, match="over 59.5"):
        render.mix_preview(take)
