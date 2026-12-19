"""Coaching in Practice (practice_coach.py, experiments D60): bar loops, the click, each pass heard
and scored, and the speed trainer. Nothing plays aloud: fake players, or mpv into a file."""

import json
import shutil
import subprocess
import threading
import time

import numpy as np
import pytest
from test_practice import FakePlayer, drain, make, section, wait_for  # noqa: F401 - section is a fixture

from guitarmood.board import qr  # noqa: F401 - puts the rig repo on sys.path

import practice  # noqa: E402
import practice_coach as pc  # noqa: E402

# the fixture's Section: cue 321 (5:21), end 368; the first note two bars in
BEATS = [round(321.0 + 0.5 * k, 3) for k in range(int((368 - 321) / 0.5))]
GRID = {"beats": BEATS, "downbeats": BEATS[::4], "steady": True, "spread": 0.01, "snapped": 0.9,
        "source": "drums", "stem_lag": 0.02506}


def runner(grid=GRID, calls=None):
    def run(cmd, **kw):
        if calls is not None:
            calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, json.dumps(grid) + "\n", "")
    return run


class ClickPlayer(FakePlayer):
    """A player that takes a click track and says where it is (a loop of real time at its speed)."""

    def __init__(self, record, cue, end, speed, gain_db, ao=None, loop=True, paused=False, click=None):
        super().__init__(record, cue, end, speed, gain_db, ao=ao, loop=loop, paused=paused)
        self.click, self.t0 = click, time.monotonic()

    def set_speed(self, speed):
        super().set_speed(speed)

    def position(self):
        a, b = self.args[1], self.args[2]
        speed = self.speeds[-1]
        return a + ((time.monotonic() - self.t0) * speed) % (b - a)


class LoudCapture:
    made = []

    def __init__(self):
        self.closed = False
        LoudCapture.made.append(self)

    def between(self, t0, t1):
        return (0.1 * np.random.default_rng(0).standard_normal(int((t1 - t0) * pc.SR))).astype(np.float32)

    def alive(self):
        return not self.closed

    def close(self):
        self.closed = True


def with_first_note(section, first=322.0, end=368):
    s = json.loads(section.read_text())
    section.write_text(json.dumps({**s, "first_note": first, "end": end}))


# ---------------------------------------------------------------- bars and loops
def test_bar_zero_holds_the_first_note_and_a_loop_starts_a_bar_early():
    s = {"cue": 321.0, "first_note": 322.0, "end": 368.0}
    bs = pc.bars(GRID, s)
    assert bs[0] == 321.0 and bs[1] == 323.0  # the first note (322) is in the bar from 321
    assert pc.loop_range(GRID, s, [0, 1]) == (321.0, 321.0, 325.0)  # bar 0: from the cue
    assert pc.loop_range(GRID, s, [3, 4]) == (325.0, 327.0, 331.0)  # one bar of lead-in
    last = len(bs) - 1
    assert pc.loop_range(GRID, s, [last, last])[2] == 368.0  # the last bar ends at the Section's end
    with pytest.raises(ValueError, match="this Section has"):
        pc.loop_range(GRID, s, [last, last + 1])


# ---------------------------------------------------------------- click and loop in Practice
def test_the_grid_is_found_once_then_the_loop_restarts_with_its_click(section):
    with_first_note(section)
    calls, notes = [], []
    p = make(section, player=ClickPlayer, grid_runner=runner(calls=calls), notify=notes.append)
    assert p.press("click", "on") == "Click on"
    p.press("practice")
    wait_for(lambda: len(ClickPlayer.made) >= 2)  # without, then with the click
    drain(p)
    first, second = ClickPlayer.made[:2]
    assert first.click is None and first.closed
    assert second.click is not None and second.click.suffix == ".flac" and second.click.is_file()
    assert calls[0][-4:-2] == ["grid", "song"] and "studio_analysis.py" in calls[0][-5]
    assert any("Finding the beat" in n for n in notes)
    p.press("practice")
    p.press("practice")  # the grid is kept: no second analysis
    drain(p)
    assert len(calls) == 1 and ClickPlayer.made[-1].click is not None
    p.close()


def test_a_loop_plays_its_bars_and_survives_a_restart(section):
    with_first_note(section)
    pc.fetch_grid(practice.load_section(section), section.with_name("grids"), run=runner())
    p = make(section, player=ClickPlayer)
    assert p.press("loop", "3-4") == "Loop: bars 4–5"
    p.press("practice")
    drain(p)
    assert ClickPlayer.made[-1].args[1:3] == (325.0, 331.0)
    assert ClickPlayer.made[-1].click is None  # the click is off by default
    p.close()
    q = make(section, player=ClickPlayer)
    q.press("practice")
    drain(q)
    assert ClickPlayer.made[-1].args[1:3] == (325.0, 331.0)
    assert q.press("loop", "") == "Loop: all of As I Am solo"
    drain(q)
    assert ClickPlayer.made[-1].args[1:3] == (321.0, 368.0)
    assert q.press("loop", "x") == "Loop: 'x'? (bars as 3-4)"
    q.close()
    st = practice.coach_status(section)
    assert st["grid"] and st["steady"] and st["bars"][:2] == [321.0, 323.0] and st["loop"] is None


def test_no_steady_beat_means_no_click(section):
    with_first_note(section)
    pc.fetch_grid(practice.load_section(section), section.with_name("grids"), run=runner({**GRID, "steady": False}))
    notes = []
    p = make(section, player=ClickPlayer, notify=notes.append)
    p.press("click", "count-in")
    p.press("practice")
    drain(p)
    assert ClickPlayer.made[-1].click is None
    assert notes == ["No steady beat in this Section, so no click: its run-in counts you in"]
    p.close()


def test_the_click_track_sits_on_the_beats_and_moves_onto_a_backing(tmp_path):
    g = {**GRID, "first_note": 322.0}
    f = practice.click_track(g, 321.0, 330.0, tmp_path / "c.wav", "count-in", sr=44100)
    import wave
    with wave.open(str(f)) as w:
        assert w.getframerate() == 44100
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
    hits = np.flatnonzero(np.abs(x) > 3000)
    starts = hits[np.insert(np.diff(hits) > 4410, 0, True)] / 44100
    assert np.allclose(starts, [321.0, 321.5], atol=0.002)  # count-in: only the beats before the first note
    f = practice.click_track(g, 321.0, 330.0, tmp_path / "d.wav", "on", sr=44100, shift=0.02506)
    with wave.open(str(f)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
    hits = np.flatnonzero(np.abs(x) > 3000)
    starts = hits[np.insert(np.diff(hits) > 4410, 0, True)] / 44100
    assert len(starts) == 19 and abs(starts[0] - 321.02506) < 0.002  # 321 to 330 s, every beat


# ---------------------------------------------------------------- passes, scores, the trainer
def test_passes_are_scored_logged_and_the_trainer_speeds_up(section, monkeypatch):
    # a 1 s Section (two 0.5 s bars), so a pass goes round every 2 s at half speed
    s = json.loads(section.read_text())
    section.write_text(json.dumps({**s, "cue": 321.0, "first_note": 321.0, "end": 322.0}))
    scored, notes = [], []

    def scorer(wav, sec, speed, latency_ms=None):
        scored.append((wav, sec, speed, latency_ms))
        return {"score": 91, "clean": True, "expected": 8, "hit": 8, "missed": 0, "extra": 0,
                "timing": {"mean_ms": 3, "abs_ms": 9, "within_25ms": 1.0}, "bars": [],
                "latency_ms": [-21.0, -27.0, -24.0][len(scored) % 3] if latency_ms is None else latency_ms,
                "latency_confidence": 0.4}
    LoudCapture.made = []
    p = make(section, player=ClickPlayer, capture=LoudCapture, scorer=scorer, notify=notes.append)
    assert p.press("trainer", "on").startswith("Speed trainer on")
    p.press("practice")
    wait_for(lambda: len(scored) >= 3, timeout=15)
    wait_for(lambda: any("→" in n for n in notes), timeout=5)
    assert "Pass · 91 · clean · 1/3 at 50 %" in notes
    assert "Pass · 3 clean in a row · 50 % → 55 %" in notes
    drain(p)
    assert ClickPlayer.made[-1].speeds[-1] == 0.55
    wav, sec, speed, lat = scored[0]
    assert wav.suffix == ".wav" and (sec["cue"], sec["end"], speed, lat) == (321.0, 322.0, 0.5, None)
    # three confident passes within 15 ms: the rig's latency is learned and given to the next scores
    assert "Latency learned: -24 ms (every score uses it from now on)" in notes
    wait_for(lambda: len(scored) >= 4, timeout=10)
    assert scored[3][3] == -24.0 and practice.coach_status(section)["latency_ms"] == -24.0
    assert p.press("latency", "") == "Latency: learning it again from the next passes"
    assert practice.coach_status(section)["latency_ms"] is None
    log = [json.loads(line) for line in section.with_name("practice-log.jsonl").read_text().splitlines()]
    assert log[0]["score"] == 91 and log[0]["speed"] == 0.5 and log[0]["name"] == "As I Am solo"
    assert practice.coach_status(section)["passes"][0]["score"] == 91
    p.press("practice")
    drain(p)
    assert LoudCapture.made[-1].closed  # Practice off: nothing listens
    p.close()


def test_a_pass_listened_to_is_not_scored(section):
    s = json.loads(section.read_text())
    section.write_text(json.dumps({**s, "cue": 321.0, "end": 322.0}))

    class Quiet(LoudCapture):
        def between(self, t0, t1):
            return np.zeros(int((t1 - t0) * pc.SR), dtype=np.float32)
    scored = []
    p = make(section, player=ClickPlayer, capture=Quiet, scorer=lambda *a, **k: scored.append(a) or {})
    p.press("practice")
    time.sleep(5)
    assert scored == []
    p.close()


def test_passes_see_each_wrap_and_drop_one_the_speed_changed_in():
    class Looping:
        def __init__(self):
            self.t0, self.speed = time.monotonic(), 1.0

        def position(self):
            return 10.0 + ((time.monotonic() - self.t0) * self.speed) % 0.6
    got = []
    w = pc.Passes(Looping(), 10.0, 1.0, lambda t0, t1, sp: got.append((t0, t1, sp)), poll=0.02)
    time.sleep(1.5)
    w.close()
    assert len(got) == 2 and all(abs((t1 - t0) - 0.6) < 0.06 for t0, t1, _ in got)
    got.clear()
    w = pc.Passes(Looping(), 10.0, 1.0, lambda t0, t1, sp: got.append((t0, t1, sp)), poll=0.02)
    time.sleep(0.3)
    w.speed_changed(1.0)  # mid-pass: that pass doesn't count
    time.sleep(0.6)
    w.close()
    assert got == []


def test_the_capture_cuts_out_a_pass(tmp_path):
    # 2 s of a ramp written in real time, as pw-record would: paced by the clock, so a loaded machine
    # delays a chunk but never stretches the stream (pw-record keeps the graph's clock too)
    gen = tmp_path / "gen.py"
    gen.write_text("import sys,time,numpy as np\nx=np.arange(96000,dtype=np.float32)/96000\nt0=time.monotonic()\n"
                   "for k,i in enumerate(range(0,96000,4800)):\n sys.stdout.buffer.write(x[i:i+4800].tobytes()); sys.stdout.flush()\n"
                   " time.sleep(max(0,t0+(k+1)*0.1-time.monotonic()))\n"
                   "time.sleep(5)\n")
    import sys
    c = pc.Capture([sys.executable, str(gen)])
    deadline = time.monotonic() + 30
    while not c._chunks and time.monotonic() < deadline:  # Python's start: seconds on a busy machine
        time.sleep(0.005)
    t_start = c._chunks[0][0] - 0.1  # its first chunk, 0.1 s of ramp, arrived just now
    while sum(len(x) for _, x in list(c._chunks)) < 96000 and time.monotonic() < deadline:  # all of it heard
        time.sleep(0.02)
    x = c.between(t_start + 0.5, t_start + 1.0)
    c.close()
    assert abs(len(x) - 24000) < 50
    assert 0.2 < x[0] < 0.32 and x[-1] - x[0] == pytest.approx(0.25, abs=0.01)


# ---------------------------------------------------------------- the real player: the click is in the mix
@pytest.mark.skipif(not shutil.which("mpv"), reason="needs mpv")
def test_mpv_mixes_the_click_into_the_loop(tmp_path):
    song = tmp_path / "song.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", "6", str(song)], check=True)
    g = {"beats": [1.0, 1.5, 2.0, 2.5, 3.0, 3.5], "downbeats": [1.0, 3.0], "first_note": 1.0}
    click = practice.click_track(g, 1.0, 4.0, tmp_path / "click.flac", "on", sr=44100)
    out = tmp_path / "out.wav"
    # once through (--ao=pcm has no clock: a loop into it would race and grow the file)
    p = practice.Mpv(song, 1.0, 4.0, 1.0, -6.0, ao=(["--ao=pcm", f"--ao-pcm-file={out}"], {}), click=click,
                     sock=tmp_path / "mpv.sock", loop=False)
    try:
        p.proc.wait(20)
    finally:
        p.close()
    sr = 44100
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(out), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    m = np.abs(np.frombuffer(raw, dtype=np.float32))
    hits = np.flatnonzero(m > 0.1)
    starts = hits[np.insert(np.diff(hits) > sr * 0.1, 0, True)] / sr
    assert len(starts) >= 2 and np.allclose(np.diff(starts[:2]), 0.5, atol=0.005)
    assert 0.3 < m.max() < 0.4  # the click at its own level: the song's gain undone


def _starts(path):
    import wave
    with wave.open(str(path)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
    hits = np.flatnonzero(np.abs(x) > 3000)
    return x, hits[np.insert(np.diff(hits) > 4410, 0, True)] / 44100


def test_the_count_in_counts_the_part_you_play_not_the_run_in(tmp_path):
    """D63: In the Name of God's unison part 2 runs in on the part before, ~138 bpm, while the part
    played is 126. The count-in is four beats at the played part's tempo, landing on the first note."""
    run_in = [319.0 + 0.6 * i for i in range(5)]  # 100 bpm, ends 321.4
    played = [322.0 + 0.5 * i for i in range(12)]  # 120 bpm from the first note
    g = {"beats": run_in + played, "downbeats": played[::4], "first_note": 322.01}
    counts, anchor = practice.count_in(g, 319.0, 322.01)
    assert anchor == 322.0 and counts == [320.0, 320.5, 321.0, 321.5]
    x, starts = _starts(practice.click_track(g, 319.0, 328.0, tmp_path / "c.wav", "count-in", sr=44100))
    assert np.allclose(starts, counts, atol=0.002)

    def crossings(t):
        seg = x[int(round(t * 44100)):][:1000]
        return np.count_nonzero(np.diff(np.sign(seg)) != 0)
    assert crossings(320.0) > crossings(320.5) * 1.2  # "one" is the high click (1760 Hz, then 1320)
    x, starts = _starts(practice.click_track(g, 319.0, 328.0, tmp_path / "d.wav", "on", sr=44100))
    assert np.allclose(starts, counts + played, atol=0.002)  # no run-in tracker beats at all
    assert practice.count_in(g, 321.2, 322.01)[0] == [321.5]  # a short run-in: the counts that fit


def test_a_count_in_on_the_real_unison_grid_keeps_its_tempo():
    """The cached grid for the unison's part 2 (its beats after the first note are within 24 ms of the
    drums, D63): the count-in is 4 beats at ~126 bpm ending on the first beat."""
    played = [516.6198, 517.0965, 517.5689, 518.0508, 518.5332, 519.0103, 519.4858, 519.9613, 520.4379]
    g = {"beats": [510.88, 511.31, 511.74, 512.18] + played, "first_note": 516.6}
    counts, anchor = practice.count_in(g, 510.8, 516.6)
    period = np.diff(counts + [anchor])
    assert len(counts) == 4 and np.allclose(period, period[0], atol=1e-3) and abs(60 / period[0] - 125.9) < 0.5


def test_well_aligned_passes_feed_the_latency_hint(section):
    """D63: a pass with pitch_ok >= 0.5 found the real latency; its value joins the hint that the next
    scores try too. Badly aligned passes (pitch_ok 0.15) don't."""
    seen = []

    def scorer(wav, s, speed, latency_ms=None, hint_ms=None):
        seen.append(hint_ms)
        return {"score": 40.0, "clean": False, "hit": 9, "expected": 10, "extra": 1, "timing": {"within_25ms": 0.8},
                "pitch_ok": [0.66, 0.15, 0.7][len(seen) - 1] if len(seen) <= 3 else 0.6,
                "latency_ms": [-250.0, 231.0, -240.0][len(seen) - 1] if len(seen) <= 3 else -245.0}
    p = make(section, scorer=scorer)
    for _ in range(4):
        p._learn_hint(p.scorer(None, {}, 1.0, hint_ms=(lambda h: sorted(h)[len(h) // 2] if h else None)(
            p._state().get("latency_hints") or [])))
    assert seen == [None, -250.0, -250.0, -240.0]
    assert p._state()["latency_hints"] == [-250.0, -240.0, -245.0]
    p.press("latency", "")
    assert "latency_hints" not in p._state()


def test_a_pass_waits_while_a_take_records_then_is_scored(section):
    """D66: a Take alone runs while it records. The pass's audio is saved at once (the capture keeps only
    a rolling window), its score waits until the Take is done."""
    scored = []

    def scorer(wav, sec, speed, latency_ms=None, hint_ms=None):
        scored.append(wav)
        return {"score": 50, "clean": False, "expected": 8, "hit": 7, "missed": 1, "extra": 0,
                "timing": {"mean_ms": 3, "abs_ms": 9, "within_25ms": 0.8}, "bars": [], "latency_ms": -24.0,
                "latency_confidence": 0.01, "pitch_ok": 0.2}
    p = make(section, scorer=scorer)
    p.capture = LoudCapture()
    p.take = {"n": 1, "state": "recording"}
    s = json.loads(section.read_text())
    now = {"section": {**s, "cue": 321.0, "end": 322.0}, "a": 321.0, "first": 321.0, "b": 322.0}
    assert p._scoring.acquire(blocking=False)
    t = threading.Thread(target=p._score, args=(now, 0.0, 1.0, 0.5), daemon=True)
    t.start()
    wait_for(lambda: any(p.passes_dir.rglob("*.wav")), timeout=5)
    time.sleep(1.2)
    assert scored == []  # saved, not scored: the Take is still recording
    p.take["state"] = "stopping"
    time.sleep(1.0)
    assert scored == []
    p.take = None
    wait_for(lambda: len(scored) == 1, timeout=5)
    t.join(5)
    assert p._scoring.acquire(blocking=False)  # released for the next pass
    p.close()


def test_background_analysis_runs_on_one_thread_at_idle_priority(monkeypatch, tmp_path):
    """D66: the scorer and the grid run as quiet background work: one math thread, nice 19, and the
    idle scheduling class where chrt exists."""
    seen = []

    def run(cmd, **kw):
        seen.append((cmd, kw.get("env") or {}))
        out = json.dumps(GRID) + "\n" if "grid" in cmd else json.dumps({"score": 1})
        return subprocess.CompletedProcess(cmd, 0, out, "")
    monkeypatch.setattr(pc.subprocess, "run", run)
    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/" + name)
    pc.oneshot_scorer(tmp_path / "x.wav", {"cue": 1.0, "end": 2.0}, 1.0)
    pc.fetch_grid({"record": "/x/song.flac", "cue": 1.0, "end": 2.0}, tmp_path, run=run)
    started = []  # the warm scorer (D98): the same quiet command, started on the first pass

    class Popen:
        def __init__(self, cmd, **kw):
            started.append((cmd, kw.get("env") or {}))
            raise OSError("not here")
    monkeypatch.setattr(pc.subprocess, "Popen", Popen)
    with pytest.raises(OSError):
        pc.ScoreWorker().score(tmp_path / "x.wav", {"cue": 1.0, "end": 2.0}, 1.0)
    assert started and started[0][0][-1].endswith("coach_worker.py")
    seen += started
    assert len(seen) == 3
    for cmd, env in seen:
        assert cmd[:6] == ["chrt", "-i", "0", "nice", "-n", "19"]
        assert all(env.get(k) == "1" for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMBA_NUM_THREADS"))
    monkeypatch.setattr("shutil.which", lambda name: None)
    assert pc.quiet(["x"]) == ["nice", "-n", "19", "x"]  # no chrt: nice alone


# ---------------------------------------------------------------- the warm scorer (D98)
FAKE_WORKER = """
import json, os, sys
for line in sys.stdin:
    r = json.loads(line)
    if r["speed"] == 0:
        os._exit(3)  # dies mid-pass
    if r["speed"] < 0:
        print(json.dumps({"ok": False, "error": "coach: no guitar stem"}), flush=True)
        continue
    print(json.dumps({"ok": True, "result": {"score": r["speed"], "pid": os.getpid(), "detail": r["detail"],
                                              "stem": r.get("stem")}}), flush=True)
"""


def fake_worker(**kw):
    import sys
    return pc.ScoreWorker(cmd=[sys.executable, "-c", FAKE_WORKER], **kw)


def test_the_warm_scorer_scores_pass_after_pass_in_one_process(tmp_path):
    w = fake_worker()
    try:
        assert not w.alive(), "nothing starts before the first pass (D66: no work nobody asked for)"
        a = w.score(tmp_path / "1.wav", {"cue": 1.0}, 0.75)
        b = w.score(tmp_path / "2.wav", {"cue": 1.0}, 1.0, stem="/x/stem.wav")
        assert (a["score"], b["score"]) == (0.75, 1.0) and a["detail"], "with each note's result, as --notes"
        assert a["pid"] == b["pid"] == w.proc.pid and b["stem"] == "/x/stem.wav"
        with pytest.raises(RuntimeError, match="no guitar stem"):  # coach.py's own error, and the worker lives on
            w.score(tmp_path / "3.wav", {"cue": 1.0}, -1.0)
        assert w.score(tmp_path / "4.wav", {"cue": 1.0}, 0.5)["pid"] == a["pid"]
    finally:
        w.close()
    assert not w.alive()


def test_a_dead_warm_scorer_is_started_again(tmp_path):
    w = fake_worker()
    try:
        pid = w.score(tmp_path / "1.wav", {}, 1.0)["pid"]
        w.proc.kill()
        w.proc.wait(5)
        assert w.score(tmp_path / "2.wav", {}, 1.0)["pid"] != pid, "killed between passes: a fresh one"
        with pytest.raises(RuntimeError):  # dies on the pass itself, twice: said, not hung
            w.score(tmp_path / "3.wav", {}, 0)
        assert not w.alive()
        assert w.score(tmp_path / "4.wav", {}, 1.0)["score"] == 1.0
    finally:
        w.close()


def test_an_idle_warm_scorer_closes_itself(tmp_path):
    w = fake_worker(idle_s=0.2)
    try:
        w.score(tmp_path / "1.wav", {}, 1.0)
        proc = w.proc
        deadline = time.monotonic() + 5
        while w.alive() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert not w.alive(), "its memory back after a quiet spell"
        assert proc.wait(5) is not None
    finally:
        w.close()


def test_default_scorer_uses_the_warm_worker_unless_asked(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(pc, "worker", lambda: type("W", (), {"score": lambda self, *a, **k: calls.append("warm") or {}})())
    monkeypatch.setattr(pc, "oneshot_scorer", lambda *a, **k: calls.append("oneshot") or {})
    pc.default_scorer(tmp_path / "x.wav", {}, 1.0)
    monkeypatch.setenv("PRACTICE_SCORER", "oneshot")
    pc.default_scorer(tmp_path / "x.wav", {}, 1.0)
    assert calls == ["warm", "oneshot"]
