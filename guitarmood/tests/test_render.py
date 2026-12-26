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
    mp.setattr(render, "ENCODER", "x264")
    mp.setattr(render, "DEFAULT_OPTIONS", {**render.DEFAULT_OPTIONS, "cut": "plain"})  # D58's edit; the hook cut has its own tests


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


# ---------------------------------------------------------------- the hook, the loop, the tab, the GPU (D101)
def test_the_hook_cut_is_the_default_and_options_come_from_take_json():
    import importlib.util
    spec = importlib.util.spec_from_file_location("render_fresh", REPO / "render.py")
    fresh = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fresh)
    assert fresh.DEFAULT_OPTIONS == {"cut": "hook", "tab": "auto", "hook_rank": 0}
    assert render.options({})["cut"] == render.DEFAULT_OPTIONS["cut"]
    assert render.options({"short": {"cut": "plain", "tab": "off"}}) == {**render.DEFAULT_OPTIONS, "cut": "plain", "tab": "off"}
    assert render.options({"short": {"cut": "sideways"}})["cut"] == render.DEFAULT_OPTIONS["cut"]


def test_hook_windows_are_whole_beats_on_beat_one_or_three():
    bars = np.arange(-4, 40, 2.0)  # 120 bpm: a beat is 0.5 s -> 3 beats = 1.5 s
    w = render.hook_windows(bars, 0.0, 16.0)
    assert w[0] == (0.0, 1.5) and w[1] == (1.0, 2.5)
    assert all(b - a == pytest.approx(1.5) and (a % 1.0) == 0 for a, b in w)
    slow = np.arange(0, 60, 4.0)  # 60 bpm: a beat is 1 s -> 1 or 2 beats; 2 s is as near 1.5 as 1 s: the shorter
    assert {round(b - a, 3) for a, b in render.hook_windows(slow, 0, 30)} == {1.0}
    assert render.hook_windows([], 0.0, 3.0)[:2] == [(0.0, 1.5), (0.25, 1.75)]  # no grid


def test_a_section_without_beats_gives_hooks_that_short_json_can_hold():
    hooks = render.rate_hooks(render.hook_windows([], 0.0, 30.0), [3.1, 3.4, 9.0], None)
    assert hooks and json.loads(json.dumps(hooks)) == hooks


def test_the_best_hook_is_the_densest_clean_one_past_the_first_two_seconds():
    w = render.hook_windows(np.arange(0, 20, 2.0), 0.0, 16.0)
    eighths = np.arange(0, 16, 0.25)
    run = np.arange(8, 9.5, 1 / 16)          # a fast run at 8-9.5 s, played clean
    sloppy = np.arange(4, 5.5, 1 / 16)       # as fast at 4-5.5 s, but half its notes missed
    expected = np.sort(np.concatenate([eighths, run, sloppy]))
    played = np.sort(np.concatenate([eighths, run, sloppy[::2]])) + 0.01  # the Take runs 10 ms late
    opening = np.arange(0, 1.5, 1 / 32)      # the densest of all, but it's the Short's own start
    h = render.rate_hooks(w, np.concatenate([played, opening]), expected)
    assert (h[0]["start"], h[0]["end"]) == (8.0, 9.5) and h[0]["missed"] == 0 and h[0]["share"] == 1.0
    assert all(not (r["start"] < 9.5 and 8.0 < r["end"]) for r in h[1:4])  # the next ones don't overlap it
    assert h[-1]["early"] and h[-1]["start"] < 2.0
    clipped = {(r["start"], r["end"]): r for r in render.rate_hooks(w, played, expected, clips=[8.5])}
    assert clipped[(8.0, 9.5)]["clipped"] and clipped[(8.0, 9.5)]["score"] == pytest.approx(h[0]["score"] / 2)  # a clip halves it


def test_the_hook_plan_skips_a_count_in_bar_and_ends_on_a_downbeat_under_59_5_s():
    bars = np.arange(-4, 80, 2.0)
    p = render.hook_plan({"start": 8.0, "end": 9.5}, bars, 16.0, first_guitar=2.1)
    assert p["segments"] == [{"out": 0.0, "src": 8.0, "len": 1.5}, {"out": 1.5, "src": 2.0, "len": 14.0}]
    assert p["duration"] == 15.5 and p["end"] == 16.0
    long = render.hook_plan({"start": 8.0, "end": 9.5}, bars, 59.0)  # 1.5 + 59 > 59.5: back to the downbeat at 58
    assert p["start"] == 2.0 and long["end"] == 58.0 and long["duration"] == 59.5
    odd = render.hook_plan({"start": 8.0, "end": 9.5}, bars, 17.3)  # the Section ends mid-bar: the downbeat before
    assert odd["end"] == 16.0
    on_beat = render.hook_plan({"start": 8.0, "end": 9.5}, bars, 16.0, first_guitar=2.0)  # in on the downbeat: from it
    assert on_beat["start"] == 2.0
    pickup = render.hook_plan({"start": 8.0, "end": 9.5}, bars, 16.0, first_guitar=3.52)  # a pickup on beat 4: from its beat
    assert pickup["start"] == 3.5 and pickup["end"] == 16.0


def test_the_splice_crossfades_its_joins_and_loops_without_a_click():
    sr = 48000
    t = np.arange(int(20 * sr)) / sr - 0.05
    tone = (0.5 * np.sin(2 * np.pi * 100 * t)).astype(np.float32)  # 100 Hz: every 10 ms the same, so any cut on a frame is in phase
    mix = np.stack([tone, tone], 1)
    segs = [{"out": 0.0, "src": 8.0, "len": 1.5}, {"out": 1.5, "src": 2.0, "len": 14.0}]
    y = render.splice(mix, segs, 0.05)
    assert len(y) == int(15.5 * sr)
    looped = np.concatenate([y[-480:, 0], y[:480, 0]])
    assert np.max(np.abs(np.diff(looped))) < 0.01  # no step where it starts again (a step would be up to 1.0)
    noise = np.random.default_rng(1).normal(0, 0.1, (int(20 * sr), 2)).astype(np.float32)
    z = render.splice(noise, segs, 0.05)
    j = int(1.5 * sr)
    assert np.allclose(z[j + 1200: j + 2400], noise[round(2.05 * sr) + 1200: round(2.05 * sr) + 2400])  # after the fade: the Section
    jump = render.loop_jump(z, [3.5, 5.5, 7.5, 9.5], 0.5)
    assert abs(jump["excess_db"]) < 1.0


def test_the_tab_strip_sits_in_youtubes_safe_area_and_scrolls_through_the_now_line():
    lay = render.tab_layout((1080, 1920))
    assert lay["x0"] >= render.SAFE["left"] and lay["x1"] <= 1080 - render.SAFE["right"]
    assert lay["y0"] >= render.SAFE["top"] and lay["y1"] <= 1920 - render.SAFE["bottom"]
    assert lay["x_left"] < lay["x_now"] < lay["x_right"] and lay["font"] >= 70  # legible on a phone: 70+ px of 1080 (D104)
    notes = [{"t": 1.0 + 0.5 * i, "string": 1 + i % 7, "fret": i, "tech": "b" if i == 3 else ""} for i in range(20)]
    segs = [{"out": 0.0, "src": 6.0, "len": 1.5}, {"out": 1.5, "src": 0.0, "len": 10.0}]
    text, rep = render.tab_ass(notes, segs, 11.5, "Pull Me Under · Dream Theater", "Solo", (1080, 1920), loop=True)
    frets = [x for x in text.splitlines() if ",Fret," in x]
    assert rep["events"] == len(frets) > 20  # the hook's three notes twice, once more scrolling in before the loop
    assert "Pull Me Under · Dream Theater" in text and "\\t(0,11500,\\clip" in text  # the caption and the progress bar
    first = next(x for x in frets if x.endswith("}10"))  # the note at Section 6.0 s, the hook's first: played at 0
    assert first.split(",")[1] == "0:00:00.00" and "\\t(0,60" in first
    assert any(x.endswith("}3b") for x in frets)


def test_tab_for_reads_notes_and_counts_the_bars_checked_by_ear(rig, tmp_path, monkeypatch):
    import notes
    truth, report = rig
    info = json.loads((Path(truth["take"]) / "take.json").read_text())
    s0 = report["timeline"]["song_start"]
    song = notes.song_of(info["section"])
    notes.cache_path(song).write_text(json.dumps({"version": notes.VERSION, "notes": [[s0 + 0.5 * i, 0.3, 52 + i % 5, 0.5]
                                                                                    for i in range(30)]}))
    notes.save_corrections(song, {"edits": {}, "added": [], "verified": [round(s0, 2), round(s0 + 2, 2)]})
    try:
        tl = report["timeline"]
        t = render.tab_for(info, tl, np.arange(0, 16, 2.0), {"tab": "auto"}, [])
        assert len(t["notes"]) == 30 and t["notes"][0]["t"] == pytest.approx(0.0, abs=1e-3)
        assert (t["bars"], t["verified"]) == (8, 2) and t["caption"]
        assert render.tab_for(info, tl, [], {"tab": "off"}, []) is None
    finally:
        notes.cache_path(song).unlink()
        notes.corrections_path(song).unlink()
    w = []
    assert render.tab_for(info, report["timeline"], [], {"tab": "on"}, w) is None and "transcribed" in w[0]


@pytest.fixture(scope="module")
def hooked(made, tmp_path_factory):
    """The synthetic Take rendered again hook-first, with a tab (a made-up transcription) and the three test cuts."""
    import notes
    truth, plain_report, home = made
    with pytest.MonkeyPatch.context() as mp:
        _point(mp, truth, home)
        mp.setattr(render, "DEFAULT_OPTIONS", {**render.DEFAULT_OPTIONS, "cut": "hook"})
        d = copy_take(truth, "20010101-000000", lambda info, d: info.update(short={"tab": "auto"}))
        s0 = plain_report["timeline"]["song_start"]
        song = notes.song_of(json.loads((d / "take.json").read_text())["section"])
        notes.cache_path(song).write_text(json.dumps({"version": notes.VERSION, "notes": [[s0 + 0.25 * i, 0.2, 50 + i % 7, 0.5]
                                                                                        for i in range(64)]}))
        try:
            report = render.render(d, rig_live=lambda: False, poll=0.02, cuts=True)
        finally:
            notes.cache_path(song).unlink()
    return truth, report, d


def test_the_hook_cut_opens_on_the_fast_bars_close_up_then_plays_the_section_and_loops(hooked):
    truth, r, d = hooked
    assert r["cut"]["kind"] == "hook" and r["options"]["cut"] == "hook"
    h = r["cut"]["hook"]
    assert 4.0 <= h["start"] and h["end"] <= 8.0 and h["end"] - h["start"] == pytest.approx(1.5)  # the 16ths (bars 3-4)
    assert r["cuts"][0] == {"start": 0.0, "end": 1.5, "angle": "fretboard", "role": "fretboard", "src": h["start"]}
    assert r["cuts"][1]["start"] == 1.5 and r["cuts"][1]["src"] == 0.0 and r["cuts"][1]["angle"] == "wide"
    assert r["duration"] == pytest.approx(17.5)
    v = next(s for s in ffprobe(r["short"])["streams"] if s["codec_type"] == "video")
    assert int(v["nb_frames"]) == round(17.5 * 60)
    assert r["loudness"]["integrated_lufs"] == pytest.approx(-14, abs=0.5)
    assert abs(r["cut"]["master"]["loop_jump"]["excess_db"]) < 3.0
    q = json.loads((d / "qc.json").read_text())
    c = {x["id"]: x for x in q["checks"]}
    assert c["hook_sound"]["level"] == c["hook_guitar"]["level"] == c["count_in"]["level"] == "ok"
    assert c["loop_seam"]["level"] == "ok" and c["duration"]["level"] in ("ok", "warn")
    assert c["sync:fretboard"]["level"] == "ok"  # the hook's shot is checked where it plays in the Take
    assert r["thumbnail"]["time"] == pytest.approx(0.75, abs=0.02)  # the thumbnail is the hook's middle


def test_each_hook_shot_shows_its_angle_in_sync(hooked):
    """Flashes come every Section second + 0.5: in the hook they land at Short (src - h0) + 0.5 + k."""
    truth, r, _ = hooked
    fr = frames_rgb(r["short"])
    bright = set(np.flatnonzero(fr.min(axis=1) > 200).tolist())
    for c in r["cuts"]:
        for k in range(int(np.ceil(c["src"] - 0.5)), int(np.floor(c["src"] + c["end"] - c["start"] - 0.5)) + 1):
            want = round((c["start"] + (k + 0.5 - c["src"])) * 60)
            if not c["start"] * 60 + 2 <= want <= c["end"] * 60 - 4:
                continue
            late = 3 if c["angle"] == "wide" else 1
            assert bright & set(range(want - 1, want + late + 1)), f"no flash near frame {want} ({c['angle']})"


def test_the_tab_is_burnt_in_and_the_three_test_cuts_are_made(hooked):
    truth, r, d = hooked
    assert r["tab"]["events"] > 30 and r["tab"]["verified"] == 0
    q = {x["id"]: x for x in json.loads((d / "qc.json").read_text())["checks"]}
    assert q["tab"]["level"] == "warn" and q["tab"]["fix_kind"] == "render_with" and q["tab"]["set"] == {"tab": "off"}
    lay = r["tab"]["layout"]  # the strip as drawn: only the strings the notes use (D104)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", "3", "-i", r["short"], "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    img = np.frombuffer(raw, np.uint8).reshape(SMALL[1], SMALL[0], 3).astype(float)
    strip = img[int(lay["y0"]) + 2: int(lay["y1"]) - 2, int(lay["x0"]) + 2: int(lay["x1"]) - 2]
    above = img[int(lay["y0"]) - 40: int(lay["y0"]) - 20, int(lay["x0"]) + 2: int(lay["x1"]) - 2]
    assert strip.mean() < 0.6 * above.mean()  # the dark strip is there
    tc = r["test_cuts"]
    assert [c["name"] for c in tc["cuts"]] == ["straight", "hook", "tab"] and len(tc["titles"]) == 3
    assert tc["cuts"][2]["encoder"] == "same as short.mp4"  # hook + tab is the Short itself: linked, not encoded again
    durs = {c["name"]: round(float(ffprobe(c["file"])["format"]["duration"]), 1) for c in tc["cuts"]}
    assert durs == {"straight": 16.0, "hook": 17.5, "tab": 17.5}
    assert all(Path(c["thumb"]).is_file() for c in tc["cuts"])
    assert json.loads((d / "cuts" / "cuts.json").read_text())["titles"] == tc["titles"]


def test_vaapi_falls_back_to_x264_when_the_gpu_encode_fails(rig, monkeypatch):
    truth, _ = rig
    d = copy_take(truth, "20030303-000000", lambda info, d: info.update(short={"cut": "plain", "tab": "off"}))
    monkeypatch.setattr(render, "ENCODER", "vaapi")
    monkeypatch.setattr(render, "VAAPI_DEVICE", "/dev/dri/no-such-device")
    r = render.render(d, rig_live=lambda: False, poll=0.02)
    assert r["encoder"]["kind"] == "x264"
    assert next(s for s in ffprobe(r["short"])["streams"] if s["codec_type"] == "video")["codec_name"] == "h264"
    shutil.rmtree(d)


@pytest.mark.skipif(not render.vaapi_ok("h264"), reason="no VAAPI H.264 encoder on this machine")
def test_the_gpu_encode_makes_the_same_short(rig, monkeypatch):
    truth, _ = rig
    d = copy_take(truth, "20040404-000000", lambda info, d: info.update(short={"cut": "plain", "tab": "off"}))
    monkeypatch.setattr(render, "ENCODER", "auto")
    r = render.render(d, rig_live=lambda: False, poll=0.02)
    assert r["encoder"] == {"kind": "vaapi", "codec": "h264"}
    v = next(s for s in ffprobe(r["short"])["streams"] if s["codec_type"] == "video")
    assert (v["codec_name"], v["width"], v["height"], v["avg_frame_rate"]) == ("h264", *SMALL, "60/1")
    assert int(v["nb_frames"]) == round(truth["short_s"] * 60)
    assert json.loads((d / "qc.json").read_text())["ok"] is True
    shutil.rmtree(d)
