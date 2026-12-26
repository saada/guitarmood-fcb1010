"""The Short's QC (qc.py, experiments D77) and the SHORT preview's UPLOAD (takes_bridge.py).

Every check runs on synthetic media made here with ffmpeg's lavfi in tmp: a small "rendered Take"
(short.mp4, short.json, preview.wav, the Backing, the rig's WAVs and two Angle files) that passes,
then one planted defect at a time (black frames, a freeze, clipping, too quiet, 30 fps, a desync,
dropped frames, a silence, a cut-short Take, the wrong balance). Nothing plays, nothing renders for
real, and nothing reaches YouTube: the upload is a fake client or a fake youtube.py."""

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pytest

from guitarmood.board import qr  # noqa: F401 - puts the rig repo on sys.path

import practice  # noqa: E402
import qc  # noqa: E402
import render  # noqa: E402
import studio  # noqa: E402
import youtube  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_remote import FakeBridge  # noqa: E402 - the remote's Bridge
from test_youtube import FakeYouTube  # noqa: E402

pytestmark = pytest.mark.xdist_group("qc")  # one worker builds the module's rendered Take once (D98)

SR = 48000
SIZE = (216, 384)
DUR, TAKE_START, SONG_START = 6.0, 1.0, 2.0
CUTS = [(0.0, 3.0, "fretboard"), (3.0, 6.0, "wide")]
OFFSET = {"fretboard": -0.3, "wide": 0.25}  # Take time of each Angle file's time 0
GUITAR_OVER_DB = 1.0
FAST = ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "28", "-pix_fmt", "yuv420p"]


def ff(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", *map(str, args)], check=True, capture_output=True)


def wav(path, x, codec="pcm_f32le"):
    return render.write_wav(path, np.asarray(x, np.float32), SR, codec)


def notes(seconds, every=0.5, stop=None, seed=1):
    """A DI: a note every `every` s (harmonics, slow decay), silent from `stop` s on."""
    t = np.arange(int(seconds * SR)) / SR
    x = np.zeros_like(t)
    freqs = [110.0, 146.8, 164.8, 196.0]
    for k, at in enumerate(np.arange(0.05, stop if stop is not None else seconds, every)):
        i = int(at * SR)
        tt = t[: len(t) - i]
        f = freqs[k % 4]
        x[i:] += sum(np.sin(2 * np.pi * f * h * tt) / h for h in (1, 2, 3)) * np.exp(-tt / 0.15) * 0.3
    return x.astype(np.float32)


def video(path, seconds, rate=60, vf="", size=SIZE, extra=()):
    """A moving picture (a test pattern drifting about a pixel a frame, with a little noise)."""
    chain = "scroll=h=0.005:v=0.003,noise=alls=4:allf=t" + (("," + vf) if vf else "")
    ff("-f", "lavfi", "-i", f"testsrc2=s={size[0]}x{size[1]}:r={rate}:d={seconds:.3f}", "-vf", chain, *extra, *FAST, path)
    return path


def mux(path, video_file, audio_file, acodec=("-c:a", "aac", "-b:a", "320k")):
    ff("-i", video_file, "-i", audio_file, "-map", "0:v", "-map", "1:a", "-c:v", "copy", *acodec, "-shortest",
       "-movflags", "+faststart", path)
    return path


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    """A rendered Take that passes every check (but its length: 6 s, under 25 s, warns)."""
    root = tmp_path_factory.mktemp("qc")
    records = root / "records"
    (records / "backing").mkdir(parents=True)
    d = root / "shorts" / "takes" / "synth" / "20261211-120000"
    d.mkdir(parents=True)
    take_len = TAKE_START + DUR + 0.6
    di = notes(take_len, stop=TAKE_START + DUR - 0.4)
    rig = np.tanh(4 * di) * 0.3
    wav(d / "rig-DI-1.wav", di)
    wav(d / "rig-Rig_Print-1.wav", np.stack([rig, rig], 1))
    rng = np.random.default_rng(7)
    song_len = SONG_START + DUR + 1.0
    bk = rng.uniform(-1, 1, (int(song_len * SR), 2)).astype(np.float32)
    bk = (np.cumsum(bk, axis=0) - np.cumsum(np.vstack([np.zeros((8, 2)), bk[:-8]]), axis=0)) / 8 * 0.3  # a softer noise
    wav(records / "backing" / "song.no-guitar.flac", bk, "flac")
    # the master: the Backing + the Rig Print GUITAR_OVER_DB over it, at -14 LUFS
    i0 = int(TAKE_START * SR)
    n = int(DUR * SR)
    b, g = bk[int(SONG_START * SR):][:n], np.stack([rig, rig], 1)[i0: i0 + n]
    lb, _ = render.loudness(b)
    lg, _ = render.loudness(g)
    mix = b + g * render.db(lb + GUITAR_OVER_DB - lg)
    li, _ = render.loudness(mix)
    mix = mix * render.db(render.TARGET_LUFS - li)
    assert np.max(np.abs(mix)) < render.db(-1.5)
    wav(d / "preview.wav", mix, "pcm_s24le")
    # the Angles: files that start OFFSET s into the Take, with a "room mic" of the strings
    room = np.concatenate([[0], np.diff(di)]) * 4 + 0.05 * rig
    for name, off in OFFSET.items():
        secs = take_len - off + 0.3
        a = np.zeros(int(secs * SR), np.float32)
        j = int(round(-off * SR))  # file sample of Take time 0
        src = room[max(0, -j):]
        a[max(0, j): max(0, j) + len(src)] = src[: len(a) - max(0, j)]
        a += rng.normal(0, 0.003, len(a)).astype(np.float32)
        wav(root / f"{name}.wav", np.stack([a, a], 1))
        video(root / f"{name}.v.mkv", secs)
        mux(d / f"{name}.mkv", root / f"{name}.v.mkv", root / f"{name}.wav", ("-c:a", "flac"))
    # the Short: two shots, its sound the master
    video(root / "short.v.mp4", DUR)
    mux(d / "short.mp4", root / "short.v.mp4", d / "preview.wav")
    section = {"name": "Synth riff", "record": str(records / "song.flac"), "cue": SONG_START - TAKE_START,
               "first_note": SONG_START, "end": SONG_START + DUR, "id": "song-synth-riff"}
    (d / "take.json").write_text(json.dumps({"take": 1, "section": section, "recorded": "2026-12-11 12:00:00",
                                             "audio": ["rig-DI-1.wav", "rig-Rig_Print-1.wav"],
                                             "angles": {n: f"{n}.mkv" for n in OFFSET}, "dropped": [], "keeper": True}))
    refs = {"rig": render.decode(d / "rig-Rig_Print-1.wav", 0, None, 1, render.SYNC_SR)[:, 0]}
    angles = {}
    for name in OFFSET:
        s = render.sync_angle(d / f"{name}.mkv", refs, take_len)
        assert abs(s["offset"] - OFFSET[name]) < 0.002
        angles[name] = {"role": name, "used": True, **s, "method": "audio", "start": -1.0, "end": DUR + 1}
    report = {"take": str(d), "short": str(d / "short.mp4"), "report": str(d / "short.json"), "rendered": "2026-12-11 12:05:00", "duration": DUR,
              "frames": int(DUR * 60), "size": list(SIZE), "fps": 60,
              "timeline": {"take_start": TAKE_START, "duration": DUR, "song_start": SONG_START, "song_id": "song"},
              "cuts": [{"start": a, "end": b, "angle": n, "role": n} for a, b, n in CUTS], "angles": angles,
              "audio": {"backing": str(records / "backing" / "song.no-guitar.flac"), "guitar_vs_backing_db": GUITAR_OVER_DB,
                        "ratio_source": "guitar stem"}, "warnings": []}
    (d / "short.json").write_text(json.dumps(report))
    return {"root": root, "take": d, "records": records}


@pytest.fixture
def take(base, tmp_path, monkeypatch):
    """A copy of the passing Take, to plant one defect in."""
    monkeypatch.setattr(render, "SIZE", SIZE)
    monkeypatch.setattr(studio, "RECORDS", base["records"])
    shorts = tmp_path / "shorts"
    d = shorts / "takes" / "synth" / base["take"].name
    shutil.copytree(base["take"], d)
    (shorts / "section.json").write_text((d / "take.json").read_text())
    monkeypatch.setattr(practice, "SECTION", shorts / "section.json")
    return d


def run(d):
    return qc.check(d, rig_live=lambda: False, poll=0.05)


def by_id(q):
    return {c["id"]: c for c in q["checks"]}


def report(d, change):
    r = json.loads((d / "short.json").read_text())
    change(r)
    (d / "short.json").write_text(json.dumps(r))


def new_short(d, root, vf="", rate=60, audio=None, af=None):
    """short.mp4 made again with a defect in its picture or its sound."""
    v = video(root / "defect.v.mp4", DUR, rate, vf)
    src = d / "preview.wav"
    if af:
        ff("-i", src, "-af", af, "-c:a", "pcm_f32le", root / "defect.wav")
        src = root / "defect.wav"
    if audio is not None:
        wav(root / "defect.wav", audio)
        src = root / "defect.wav"
    (d / "short.mp4").unlink()
    mux(d / "short.mp4", v, src)


# ---------------------------------------------------------------- the verdict
def test_a_clean_short_passes_and_qc_json_has_the_pipeline_keys(take):
    q = run(take)
    saved = json.loads((take / "qc.json").read_text())
    assert saved["ok"] is True and saved["problems"] == [] and saved["rule"] == qc.RULE
    for c in saved["checks"]:
        assert {"id", "label", "level", "value", "limit", "detail"} <= set(c) and c["level"] in ("ok", "warn", "fail")
    c = by_id(q)
    assert c["duration"]["level"] == "warn"  # 6 s: Shorts do best at 25-55 s
    assert [(k, c[k]["level"], c[k]["detail"]) for k in ("format", "loudness", "true_peak", "clipping", "silence", "edges", "balance",
                                               "sync:fretboard", "sync:wide", "frozen:fretboard", "frozen:wide",
                                               "black:fretboard", "black:wide", "dropped:fretboard", "dropped:wide")
            if c[k]["level"] != "ok"] == []
    assert abs(c["balance"]["value"] - GUITAR_OVER_DB) < BAL_TOL
    assert len(q["shots"]) == 2 and all((take / s["frame"]).is_file() for s in q["shots"])
    assert q["cost"]["wall_s"] > 0 and qc.load(take)["stale"] is False


BAL_TOL = 0.6


def test_a_new_render_makes_the_verdict_stale(take):
    run(take)
    report(take, lambda r: r.update(rendered="2026-12-11 13:00:00"))
    assert qc.load(take)["stale"] is True


def test_black_frames_fail_on_the_angle_on_screen(take, tmp_path):
    new_short(take, tmp_path, vf="drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill:enable='between(t,4.0,4.5)'")
    q = run(take)
    c = by_id(q)["black:wide"]
    assert c["level"] == "fail" and "Wide camera goes black" in q["problems"]
    assert abs(c["at"] - 4.0) < 0.05 and abs(c["value"] - 0.5) < 0.05
    assert c["fix_kind"] == "render_without" and c["angle"] == "wide" and "0:04" in c["detail"]
    assert by_id(q)["frozen:wide"]["level"] == "ok"  # a black stretch isn't also a freeze
    assert by_id(q)["black:fretboard"]["level"] == "ok"


def test_a_frozen_picture_fails_with_where_and_how_long(take, tmp_path):
    new_short(take, tmp_path, vf="split[a][b];[a][b]freezeframes=first=30:last=150:replace=30")  # 0.5-2.5 s
    q = run(take)
    c = by_id(q)["frozen:fretboard"]
    assert c["level"] == "fail" and "Fretboard camera froze" in q["problems"]
    # the test's tiny ultrafast encode touches up a still picture over its first frames; render's crf 18 doesn't (D77)
    assert 1.7 < c["value"] <= 2.05 and 0.45 < c["at"] < 0.8
    assert "at 0:00" in c["detail"]
    assert by_id(q)["frozen:wide"]["level"] == "ok"


def test_a_30_fps_camera_doubled_to_60_is_not_a_freeze(take, tmp_path):
    new_short(take, tmp_path, vf="fps=30,fps=60")  # every other frame repeated, as render does for the BRIO
    q = run(take)
    assert by_id(q)["frozen:fretboard"]["level"] == "ok" and by_id(q)["frozen:wide"]["level"] == "ok"


def test_the_wrong_frame_rate_fails_the_format(take, tmp_path):
    new_short(take, tmp_path, rate=30)
    q = run(take)
    assert "Wrong picture format" in q["problems"] and "30.00 fps, not 60" in by_id(q)["format"]["detail"]


def test_too_quiet_fails_and_a_hot_short_clips(take, tmp_path):
    new_short(take, tmp_path, af="volume=-6dB")
    q = run(take)
    c = by_id(q)["loudness"]
    assert c["level"] == "fail" and c["label"] == "Sound too quiet" and abs(c["value"] - (render.TARGET_LUFS - 6)) < 0.5
    new_short(take, tmp_path, af="volume=10dB")
    q = run(take)
    assert {"Sound too loud", "Peaks clip", "The sound clips"} <= set(q["problems"])


def test_an_input_that_clipped_fails(take):
    di = render.decode(take / "rig-DI-1.wav", 0, None, 1)[:, 0]
    wav(take / "rig-DI-1.wav", np.clip(di * 6, -1.0, 1.0))
    q = run(take)
    c = by_id(q)["clipping"]
    assert c["level"] == "fail" and c["label"] == "The guitar input clipped" and c["value"] >= qc.DI_CLIP_FAIL
    assert c["fix_kind"] == "refilm" and "gain" in c["fix"]


def test_a_desynced_angle_fails_and_a_clock_placed_one_too(take):
    report(take, lambda r: r["angles"]["fretboard"].update(offset=r["angles"]["fretboard"]["offset"] + 0.05))
    q = run(take)
    c = by_id(q)["sync:fretboard"]
    assert c["level"] == "fail" and c["label"] == "Fretboard camera drifts out of sync" and abs(abs(c["value"]) - 50) < 3
    report(take, lambda r: r["angles"]["wide"].update(method="clock", confidence=3.1))
    q = run(take)
    assert by_id(q)["sync:wide"]["level"] == "fail" and "Wide camera may be out of sync" in q["problems"]


def test_a_weakly_synced_angle_warns(take):
    report(take, lambda r: r["angles"]["wide"].update(confidence=12.0))
    assert by_id(run(take))["sync:wide"]["level"] == "warn"


def test_frames_the_camera_never_sent_fail(take, tmp_path):
    # the Wide file loses 0.3 s of frames, Take time 5.0-5.3 (Short time 4.0-4.3, while it's on screen)
    a, b = 5.0 - OFFSET["wide"], 5.3 - OFFSET["wide"]
    secs = render.probe(take / "wide.mkv")["duration"]
    video(tmp_path / "w.v.mkv", secs, vf=f"select='not(between(t,{a},{b}))'", extra=("-fps_mode", "passthrough"))
    ff("-i", take / "wide.mkv", "-vn", "-c:a", "copy", tmp_path / "w.flac")
    (take / "wide.mkv").unlink()
    mux(take / "wide.mkv", tmp_path / "w.v.mkv", tmp_path / "w.flac", ("-c:a", "copy"))
    q = run(take)
    c = by_id(q)["dropped:wide"]
    assert c["level"] == "fail" and abs(c["value"] - 0.3) < 0.03 and abs(c["at"] - 4.0) < 0.05
    assert by_id(q)["dropped:fretboard"]["level"] == "ok"


def test_a_silence_in_the_sound_and_a_dropout_in_the_rig_fail(take, tmp_path):
    m = render.decode(take / "preview.wav", 0, None, 2).copy()
    m[int(2.0 * SR): int(2.5 * SR)] = 0
    new_short(take, tmp_path, audio=m)
    c = by_id(run(take))["silence"]
    assert c["level"] == "fail" and c["label"] == "The sound drops out" and abs(c["at"] - 2.0) < 0.05  # AAC smears the edge
    new_short(take, tmp_path)  # the sound back, then a 10 ms hole in the Rig Print (an xrun)
    rig = render.decode(take / "rig-Rig_Print-1.wav", 0, None, 2).copy()
    i = int((TAKE_START + 1.07) * SR)
    rig[i: i + int(0.01 * SR)] = 0
    wav(take / "rig-Rig_Print-1.wav", rig)
    c = by_id(run(take))["silence"]
    assert c["level"] == "fail" and c["label"] == "A cut in the Rig Print" and c["fix_kind"] == "refilm"


def test_a_take_that_stopped_early_fails_the_length(take):
    sec = json.loads((take / "take.json").read_text())
    sec["section"]["end"] += 2.0
    (take / "take.json").write_text(json.dumps(sec))
    c = by_id(run(take))["duration"]
    assert c["level"] == "fail" and c["label"] == "The Short ends early" and c["fix_kind"] == "refilm"


def test_the_guitar_too_loud_against_what_the_render_meant(take):
    report(take, lambda r: r["audio"].update(guitar_vs_backing_db=GUITAR_OVER_DB - 5))
    c = by_id(run(take))["balance"]
    assert c["level"] == "fail" and c["label"] == "Guitar too loud against the song"


def test_a_last_note_cut_off_warns(take):
    di = notes(TAKE_START + DUR + 0.6, every=0.2)  # playing straight through the end
    wav(take / "rig-DI-1.wav", di)
    c = by_id(run(take))["edges"]
    assert c["level"] == "warn" and c["fix_kind"] == "studio"


def test_the_pure_checks_pick_their_levels():
    assert qc.check_loudness(-14.3)["level"] == "ok" and qc.check_loudness(-15.5)["level"] == "warn"
    assert qc.check_true_peak(-1.1)["level"] == "ok" and qc.check_true_peak(-0.5)["level"] == "warn"
    assert qc.check_true_peak(0.3)["level"] == "fail"
    assert qc.check_duration(61.0, 61.0)["label"] == "Too long for a Short"
    assert qc.check_frozen("wide", [(3.0, 0.7)], 5.0, 1)["level"] == "warn"
    assert qc.check_frozen("wide", [(3.0, 0.7)], 0.0, 1)["detail"] == "not shown in the Short"
    assert qc.check_frozen("wide", [(3.0, 1.2)], 5.0, 0)["fix_kind"] == "refilm"  # no other camera to cut to
    v = qc.verdict([qc.item("a", "A", "ok"), qc.item("b", "B", "fail"), qc.item("c", "C", "warn")])
    assert v["ok"] is False and v["problems"] == ["B"] and [c["id"] for c in v["checks"]] == ["b", "c", "a"]
    assert qc.summary(v) == "1 problem: B" and qc.summary(None) == "not checked"


# ---------------------------------------------------------------- right after the render
def test_qc_runs_right_after_a_render_in_the_same_job(take, monkeypatch):
    """A fake render (the Short is already there); the real QC follows it, and the job's result carries the verdict."""
    rep = json.loads((take / "short.json").read_text())
    calls = []
    monkeypatch.setattr(render, "_preview", lambda d: (str(take / "preview.wav"), dict(rep["timeline"]), rep["audio"], []))

    def fake_render(d, info, master, tl, audio_rep, warnings, work, progress, rig_live, poll, *rest):
        calls.append(d)
        progress(0.97, "checking the Short")
        return {**rep, "warnings": []}
    monkeypatch.setattr(render, "_render", fake_render)
    seen = []
    out = render.render(take, progress=lambda f, note="": seen.append((round(f, 2), note)), rig_live=lambda: False, poll=0.01)
    assert calls and out["qc"] == {"ok": True, "problems": []}
    assert json.loads((take / "qc.json").read_text())["ok"] is True
    assert any(n.startswith("checking") or "picture" in n for _, n in seen) and seen[-1] == (1.0, "")
    # the job's result (studio's worker) carries it to the notification
    monkeypatch.setattr(studio, "_progress", lambda *a, **k: None)
    made = studio._render_job({"id": "render--synth--x", "take": str(take)}, rig_live=lambda: False, poll=0.01)
    assert made["qc"] == {"ok": True, "problems": []}


def test_a_qc_that_crashes_never_fails_the_render(take, monkeypatch):
    rep = json.loads((take / "short.json").read_text())
    monkeypatch.setattr(render, "_preview", lambda d: (str(take / "preview.wav"), dict(rep["timeline"]), rep["audio"], []))
    monkeypatch.setattr(render, "_render", lambda *a: {**rep, "warnings": []})

    def boom(*a, **k):
        raise RuntimeError("ffmpeg vanished")
    monkeypatch.setattr(qc, "check", boom)
    out = render.render(take, rig_live=lambda: False, poll=0.01)
    assert out["qc"]["ok"] is False and out["short"]
    q = json.loads((take / "qc.json").read_text())
    assert q["ok"] is False and q["problems"] == ["The Short couldn't be checked"]


def test_qc_waits_while_the_rig_is_live(take):
    live = iter([True, True, False])
    notes_ = []
    q = qc.check(take, progress=lambda f, note="": notes_.append(note), rig_live=lambda: next(live, False), poll=0.01)
    assert notes_[:2] == ["paused: the rig is live"] * 2 and "ok" in q


# ---------------------------------------------------------------- the SHORT preview and UPLOAD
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


def tagged_record(take):
    """The Section's Record, with the tags the title is filled from."""
    info = json.loads((take / "take.json").read_text())
    record = take.parent / "as-i-am.flac"  # not the song render cut the Backing from: its timeline stays put
    ff("-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", "1", "-metadata", "artist=Dream Theater - Topic",
       "-metadata", "title=As I Am", record)
    info["section"].update(name="As I Am solo", record=str(record))
    (take / "take.json").write_text(json.dumps(info))


def bridge(monkeypatch, signed_in=True):
    from guitarmood import takes_bridge
    real_run = subprocess.run

    def fake_run(cmd, **kw):
        if "youtube.py" in " ".join(map(str, cmd)) and "status" in cmd:
            return subprocess.CompletedProcess(cmd, 0, "Signed in: Saada Guitar\n" if signed_in else "Not signed in\n", "")
        return real_run(cmd, **kw)
    monkeypatch.setattr(takes_bridge.subprocess, "run", fake_run)
    started = []
    real_popen = subprocess.Popen
    monkeypatch.setattr(youtube, "_media", lambda path, mimetype, resumable=True: ("media", Path(path).name, mimetype))

    class Publish:  # youtube.py publish, faked: it "uploads" by calling the real publish() with a fake client
        def __new__(cls, cmd, **kw):
            if "youtube.py" not in " ".join(map(str, cmd)):  # every other process (ffprobe ...) is real
                return real_popen(cmd, **kw)
            return super().__new__(cls)

        def __init__(self, cmd, **kw):
            import io
            started.append(cmd)
            self.cmd = cmd
            yt = FakeYouTube()
            self.client = yt
            rec = youtube.publish(cmd[-1], youtube=yt, send=lambda *a: None, sleep=lambda s: None)
            self.stdout = io.StringIO(f"upload 100 %\nUploaded (private): {rec['title']}\n")
            self.stderr = io.StringIO("")
            self.returncode = 0

        def wait(self):
            return 0
    monkeypatch.setattr(takes_bridge.subprocess, "Popen", Publish)
    return takes_bridge.Takes(), started


def test_open_short_shows_the_verdict_and_the_filled_in_words(qapp, take, monkeypatch):
    tagged_record(take)
    run(take)
    tk, _ = bridge(monkeypatch)
    opened = []
    tk.openRequested.connect(lambda: opened.append(1))
    tk.openShort(str(take))
    s = tk.state["short"]
    assert opened == [1] and s["dir"] == str(take) and s["short"]
    assert s["qc"]["ok"] and s["qc"]["checks"] and s["qc"]["passed"] >= 15
    assert s["meta"]["title"] == "Dream Theater – As I Am (Solo)" and "#guitar" in s["meta"]["description"]
    assert "Dream Theater" in s["meta"]["tags"] and s["meta_error"] == "" and not s["edited"]
    assert [x["angle"] for x in s["shots"]] == ["fretboard", "wide"] and s["shots"][0]["frame"].startswith("file://")
    from guitarmood.takes_bridge import describe
    assert describe(render.takes()[0])["qc"]["state"] in ("ok", "warn")
    tk.openShort(str(take / "nope"))
    assert tk.state["message"].startswith("Not a Take")
    tk.closeShort()
    assert tk.state["short"] == {}


def test_edits_are_kept_and_are_what_uploads(qapp, take, monkeypatch):
    tagged_record(take)
    run(take)
    tk, started = bridge(monkeypatch)
    tk.open("")
    wait_for(qapp, lambda: tk.state["youtube"] is not None)
    tk.openShort(str(take))
    tk.setMeta("title", "As I Am <solo>")  # YouTube refuses < >: kept as typed, said, and nothing uploads
    assert tk.state["short"]["meta"]["title"] == "As I Am <solo>" and "not allowed" in tk.state["short"]["meta_error"]
    tk.upload(str(take), True)
    assert started == [] and tk.state["message"].startswith("Fix the title")
    tk.setMeta("title", "As I Am, the solo, one take")
    tk.setMeta("tags", "guitar, Dream Theater, jp70")
    assert json.loads((take / "upload.json").read_text())["title"] == "As I Am, the solo, one take"
    assert tk.state["short"]["edited"] and tk.state["short"]["meta"]["tags"] == "guitar, Dream Theater, jp70"
    tk.upload(str(take), False)  # it passed QC: no question
    wait_for(qapp, lambda: tk.state["message"].startswith("Uploaded"))
    yt = json.loads((take / "youtube.json").read_text())
    assert started and yt["privacy"] == "private" and yt["title"] == "As I Am, the solo, one take"
    assert tk.state["short"]["youtube"]["url"] == yt["url"]
    tk.resetMeta()
    assert not (take / "upload.json").exists()
    tk.close()


def test_the_fake_upload_is_always_private(take, monkeypatch):
    tagged_record(take)
    monkeypatch.setattr(youtube, "_media", lambda path, mimetype, resumable=True: ("media", Path(path).name, mimetype))
    yt = FakeYouTube()
    rec = youtube.publish(take, youtube=yt, send=lambda *a: None, sleep=lambda s: None)
    body = next(kw for name, kw in yt.calls if name == "videos.insert")["body"]
    assert body["status"]["privacyStatus"] == "private" and rec["privacy"] == "private"
    assert not any(kw.get("body", {}).get("status", {}).get("privacyStatus") == "public" for _, kw in yt.calls)


def test_upload_asks_first_on_a_fail_and_only_anyway_uploads(qapp, take, monkeypatch, tmp_path):
    tagged_record(take)
    new_short(take, tmp_path, rate=30)
    run(take)
    tk, started = bridge(monkeypatch)
    tk.open("")
    wait_for(qapp, lambda: tk.state["youtube"] is not None)
    tk.openShort(str(take))
    tk.upload(str(take), False)
    assert started == [] and tk.state["upload_confirm"] == str(take)
    assert tk.state["message"].startswith("Upload anyway? The check found 1 problem: Wrong picture format")
    tk.cancelUpload()
    assert tk.state["upload_confirm"] == "" and started == []
    tk.upload(str(take), True)
    wait_for(qapp, lambda: tk.state["message"].startswith("Uploaded"))
    assert len(started) == 1 and "publish" in started[0]
    tk.upload(str(take), True)  # once is enough
    assert len(started) == 1 and tk.state["message"].startswith("Already uploaded")
    tk.close()


def test_an_unchecked_short_asks_too(qapp, take, monkeypatch):
    tagged_record(take)
    tk, started = bridge(monkeypatch)
    tk.open("")
    wait_for(qapp, lambda: tk.state["youtube"] is not None)
    tk.upload(str(take), False)
    assert started == [] and "it wasn't checked" in tk.state["message"]
    tk.close()


def test_render_without_an_angle_is_a_render_setting(qapp, take, monkeypatch):
    from guitarmood import takes_bridge
    queued = []
    monkeypatch.setattr(takes_bridge.render, "queue_render", lambda d, spawn=None: queued.append(d))
    tk, _ = bridge(monkeypatch)
    tk.renderWithout(str(take), "wide", True)
    assert json.loads((take / "take.json").read_text())["skip"] == ["wide"] and queued == [str(take)]
    tk.renderWithout(str(take), "fretboard", True)  # the last camera stays
    assert json.loads((take / "take.json").read_text())["skip"] == ["wide"] and "no other camera" in tk.state["message"]
    tk.renderWithout(str(take), "wide", False)
    assert json.loads((take / "take.json").read_text())["skip"] == []


def test_the_phone_gets_the_verdict_and_asks_before_uploading_a_fail(qapp, take, monkeypatch, tmp_path):
    from guitarmood import remote as remote_mod
    tagged_record(take)
    new_short(take, tmp_path, rate=30)
    run(take)
    tk, started = bridge(monkeypatch)
    tk.open("")
    wait_for(qapp, lambda: tk.state["youtube"] is not None)

    rm = remote_mod.Remote(FakeBridge(), tk)
    rm._refresh_takes()
    row = rm._takes[0]
    assert row["short"] and row["qc"]["state"] == "fail" and "Wrong picture format" in row["qc"]["line"]
    r = rm.act("take_upload", row["id"])
    assert r["ok"] is False and "anyway" in r["error"] and started == []
    r = rm.act("take_upload_anyway", row["id"])
    assert r["ok"] is True
    wait_for(qapp, lambda: (take / "youtube.json").is_file())
    assert len(started) == 1
    tk.close()


# ---------------------------------------------------------------- the hook (D101)
def test_the_hook_checks_pick_their_levels_and_carry_a_one_tap_fix():
    assert qc.check_hook_sound(0.02)["level"] == "ok"
    w = qc.check_hook_sound(0.3)
    assert w["level"] == "warn" and w["fix_kind"] == "render_with" and w["set"] == {"cut": "hook", "hook_rank": 0}
    f = qc.check_hook_sound(0.8, "hook", rank=1)
    assert f["level"] == "fail" and f["set"] == {"cut": "hook", "hook_rank": 2} and f["button"] == "TRY ANOTHER HOOK"
    assert qc.check_hook_sound(None)["level"] == "fail"
    assert qc.check_hook_guitar(0.1, 0.0, True)["level"] == "ok"
    assert qc.check_hook_guitar(2.5, 0.0, True)["level"] == "fail"
    late = qc.check_hook_guitar(0.1, 4.0, True)
    assert late["level"] == "warn" and late["button"] == "RENDER HOOK-FIRST" and "wide shot" in late["detail"]
    assert qc.check_hook_guitar(0.1, None, False)["level"] == "ok"  # only a wide camera: nothing closer to show
    assert qc.check_loop_seam(None, None, "plain")["level"] == "ok"
    seam = lambda x: {"seam_db": x, "downbeats_db": 1.0, "excess_db": x - 1.0}  # noqa: E731
    assert qc.check_loop_seam(seam(2.0), 5.0, "hook", 0, 3.0)["level"] == "ok"
    assert qc.check_loop_seam(seam(5.0), 5.0, "hook", 0, 3.0)["level"] == "warn"
    bump = qc.check_loop_seam(seam(-9.0), 5.0, "hook", 0, 3.0)
    assert bump["level"] == "fail" and bump["set"] == {"cut": "hook", "hook_rank": 1}
    assert qc.check_loop_seam(seam(1.0), 80.0, "hook", 0, 3.0)["level"] == "fail"  # the beat jumps 80 ms
    assert qc.check_loop_seam(seam(1.0), 80.0, "hook", 0, 1.0)["level"] == "ok"  # ... unless the beat couldn't be read
    assert qc.check_tab(None)["level"] == "ok" and qc.check_tab({"bars": 8, "verified": 8, "events": 40})["level"] == "ok"
    t = qc.check_tab({"bars": 8, "verified": 5})
    assert t["level"] == "warn" and t["set"] == {"tab": "off"} and "3 of its 8 bars" in t["detail"]


def test_a_count_in_is_clicks_in_silence_before_the_guitar_not_a_drum_intro():
    sr = SR
    x = np.zeros(int(4 * sr), np.float32)
    tt = np.arange(int(0.03 * sr)) / sr
    click = (0.5 * np.sin(2 * np.pi * 2500 * tt) * np.exp(-tt / 0.006)).astype(np.float32)
    for k in range(4):
        x[int((0.1 + k * 0.5) * sr): int((0.1 + k * 0.5) * sr) + len(click)] += click
    x[int(2 * sr):] += notes(2.0, every=0.125)  # the guitar (and the band) from 2 s
    on = render.onsets(x)
    clicks = qc.count_in_clicks(on, 2.0, x)
    assert len(clicks) == 4 and clicks[0] < 0.15
    c = qc.check_count_in(clicks)
    assert c["level"] == "fail" and c["fix_kind"] == "render_with"
    band = x + 0.2 * np.random.default_rng(2).normal(0, 1, len(x)).astype(np.float32)  # a drum intro: never quiet between hits
    assert qc.count_in_clicks(render.onsets(band), 2.0, band) == []
    assert qc.count_in_clicks([0.1, 0.37, 1.4], 2.0) == []  # uneven: not a count
    assert qc.check_count_in([])["level"] == "ok"


def test_the_beat_jump_across_the_loop_seam_is_measured_from_the_sound():
    sr, beat = SR, 0.5
    tt = np.arange(int(0.05 * sr)) / sr
    hit = (np.sin(2 * np.pi * 120 * tt) * np.exp(-tt / 0.01)).astype(np.float32)

    def clicks(seconds, phase):
        x = np.zeros(int(seconds * sr), np.float32)
        for t in np.arange(phase, seconds, beat):
            x[int(t * sr): int(t * sr) + len(hit)] += hit[: max(0, len(x) - int(t * sr))]
        return x
    steady = clicks(10.0, 0.0)  # 10 s = 20 beats: its end runs into its start on the beat
    ms, conf = qc.seam_beat_jump_ms(steady, sr, beat)
    assert ms <= 10 and conf > 1.5
    shifted = np.concatenate([clicks(6.0, 0.0), clicks(4.0, 0.08)])  # the loop's last 4 s run 80 ms late
    ms, conf = qc.seam_beat_jump_ms(shifted, sr, beat)
    assert 60 <= ms <= 100


def test_a_short_that_starts_silent_fails_the_hook_and_offers_the_hook_cut(take, tmp_path):
    new_short(take, tmp_path, af="volume=enable='lt(t,0.8)':volume=0")
    q = run(take)
    c = by_id(q)
    assert c["hook_sound"]["level"] == "fail" and c["hook_sound"]["button"] == "RENDER HOOK-FIRST"
    assert c["hook_guitar"]["level"] == "ok" and c["count_in"]["level"] == "ok" and c["loop_seam"]["level"] == "ok"


def test_render_with_sets_the_option_and_the_short_view_shows_the_cut(qapp, take, monkeypatch):
    from guitarmood import takes_bridge
    queued = []
    monkeypatch.setattr(takes_bridge.render, "queue_render", lambda d, spawn=None: queued.append(d))
    new_short(take, take.parent, af="volume=enable='lt(t,0.8)':volume=0")
    run(take)
    tk, _ = bridge(monkeypatch)
    tk.openShort(str(take))
    v = tk.state["short"]
    fix = next(c for c in v["qc"]["checks"] if c["id"] == "hook_sound")
    assert fix["fix_kind"] == "render_with" and json.loads(fix["set"]) == {"cut": "hook", "hook_rank": 0}
    assert v["options"] == {"cut": "hook", "tab": True, "cuts": False, "hook_rank": 0} and v["cut"]["kind"] == "plain"
    tk.renderWith(str(take), fix["set"])
    assert json.loads((take / "take.json").read_text())["short"] == {"cut": "hook", "hook_rank": 0} and queued == [str(take)]
    tk.renderWith(str(take), json.dumps({"tab": "off", "cuts": True}))
    assert json.loads((take / "take.json").read_text())["short"] == {"cut": "hook", "hook_rank": 0, "tab": "off", "cuts": True}
    assert "without the tab" in tk.state["message"] and len(queued) == 2
    assert tk.state["short"]["options"]["tab"] is False and tk.state["short"]["options"]["cuts"] is True
    tk.renderWith(str(take), "[1]")
    assert "not a setting" in tk.state["message"] and len(queued) == 2
    tk.close()
