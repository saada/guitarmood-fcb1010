"""The practice coach (coach.py, experiments D59): scoring a slowed-down pass against the record's
guitar stem. The matching, latency search and score are pure numpy and tested here directly; one
end-to-end run goes through `uv run coach.py` (librosa isn't in GuitarMood's venv) on short
synthetic signals. Nothing plays aloud."""

import json
import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np
import pytest

from guitarmood.board import qr  # noqa: F401 - puts the rig repo on sys.path
import coach  # noqa: E402


# ---------------------------------------------------------------- matching
def test_perfect_playing_matches_every_note():
    ref = np.arange(20) * 0.115
    pairs = coach.match(ref, ref + 0.004)
    assert pairs == [(i, i) for i in range(20)]


def test_a_missed_note_and_an_extra_one():
    ref = np.array([0.0, 0.115, 0.230, 0.345, 0.460])
    play = np.array([0.002, 0.118, 0.300, 0.347, 0.465])  # 0.230 missed; 0.300 is 70 ms off: extra
    pairs = coach.match(ref, play)
    assert pairs == [(0, 0), (1, 1), (3, 3), (4, 4)]


def test_matching_is_one_to_one_and_prefers_the_closer_note():
    ref = np.array([1.0])
    pairs = coach.match(ref, np.array([0.97, 1.01]))
    assert pairs == [(0, 1)]


def test_a_late_run_still_matches_in_order():
    """Every note 50 ms late on 16ths 115 ms apart: each matches its own note, not the next one."""
    ref = np.arange(16) * 0.115
    pairs = coach.match(ref, ref + 0.050)
    assert pairs == [(i, i) for i in range(16)]


def test_nothing_played_or_nothing_expected():
    assert coach.match([], [1.0]) == []
    assert coach.match([1.0], []) == []


# ---------------------------------------------------------------- latency
def _train(times, t, width=0.004, weights=None):
    env = np.zeros_like(t)
    for k, x in enumerate(times):
        env += (1 if weights is None else weights[k]) * np.exp(-0.5 * ((t - x) / width) ** 2)
    return env


def test_latency_is_found_from_the_envelopes():
    rng = np.random.default_rng(1)
    notes = np.sort(rng.uniform(5, 25, 120))
    t = np.arange(0, 30, 0.005)
    ref = _train(notes, t)
    speed, cue, lat = 0.6, 4.0, 0.137
    di_t = np.arange(0, (30 - cue) / speed, 0.005)
    di = _train((notes - cue - lat) / speed, di_t, width=0.004 / speed)
    got, conf = coach.estimate_latency(t, ref, cue + di_t * speed, di, 5.0, 25.0)
    assert got == pytest.approx(lat, abs=0.003)
    assert conf > 0.2


def test_a_strictly_periodic_riff_has_no_latency_confidence():
    notes = np.arange(5, 25, 0.115)
    t = np.arange(0, 30, 0.005)
    ref = _train(notes, t)
    _, conf = coach.estimate_latency(t, ref, t, _train(notes + 0.02, t), 5.0, 25.0)
    assert conf < 0.05


def test_a_repeating_riff_offers_the_aliases_as_candidates():
    """D63: in a riff that repeats every 0.115 s, lags a note apart line up the onsets about as well;
    every one of them is a candidate (the scorer picks by pitch), the true one among them."""
    notes = np.arange(5, 25, 0.115)
    t = np.arange(0, 30, 0.005)
    lat = -0.24
    cands = coach.latency_candidates(t, _train(notes, t), t, _train(notes - lat, t), 5.0, 25.0)
    lags = [L for L, _ in cands]
    assert len(lags) == coach.CANDIDATES and min(abs(L - lat) for L in lags) < 0.003
    assert all(abs(a - b) >= coach.CANDIDATE_GAP for i, a in enumerate(lags) for b in lags[i + 1:])
    assert cands[0][1] == pytest.approx(1.0)


# ---------------------------------------------------------------- the score
def _pass(jitter, miss=0.0, extra=0, seed=0, n=200):
    rng = np.random.default_rng(seed)
    ref = np.arange(n) * 0.115
    keep = rng.random(n) >= miss
    play = np.sort(np.concatenate([(ref + rng.normal(0, jitter, n))[keep],
                                   rng.uniform(0, ref[-1], extra)]))
    return ref, play


def _score(ref, play, pitch_ok=None, **kw):
    pairs = coach.match(ref, play)
    return coach.summarize(ref, play, pairs, pitch_ok if pitch_ok is None else pitch_ok[: len(pairs)], **kw)


def test_a_perfect_pass_scores_100_and_is_clean():
    ref, play = _pass(0.0)
    r = _score(ref, play)
    assert r["score"] == 100 and r["clean"]
    assert (r["expected"], r["played"], r["hit"], r["missed"], r["extra"]) == (200, 200, 200, 0, 0)
    assert r["timing"]["within_25ms"] == 1


def test_the_score_falls_with_jitter_and_with_errors():
    by_jitter = [_score(*_pass(j))["score"] for j in (0.0, 0.010, 0.030, 0.060)]
    assert by_jitter == sorted(by_jitter, reverse=True) and by_jitter[0] > by_jitter[-1] + 30
    clean, sloppy = _score(*_pass(0.010)), _score(*_pass(0.010, miss=0.10, extra=10))
    assert sloppy["score"] < clean["score"] - 8
    assert clean["clean"] and not sloppy["clean"]
    assert sloppy["missed"] == pytest.approx(20, abs=6) and sloppy["extra"] == pytest.approx(10, abs=4)


def test_wrong_pitches_cost_points_and_the_clean_pass():
    ref, play = _pass(0.005)
    ok = np.ones(200, bool)
    wrong = ok.copy()
    wrong[::5] = False  # 20 % wrong notes
    a, b = _score(ref, play, ok), _score(ref, play, wrong)
    assert b["pitch_ok"] == pytest.approx(0.8)
    assert b["score"] < a["score"] - 10 and a["clean"]
    # pitch doesn't gate "clean" until a real pass shows what right notes read on the owner's DI
    # (D59: 0.63-0.82 with none wrong); wrong notes cost the score instead
    assert coach.CLEAN["pitch_ok"] == 0.0 and b["clean"]


def test_bars_follow_the_downbeats_and_mark_the_weak_one():
    ref = np.arange(32) * 0.125 + 10.0  # 8ths at 120 bpm: 8 per 1 s bar
    play = ref.copy()
    play[8:16] = np.nan  # bar 2 not played at all
    play = play[np.isfinite(play)]
    downbeats = np.arange(0, 60, 1.0)
    r = _score(ref, play, first_note=10.0, end=14.0, downbeats=downbeats)
    assert [b["bar"] for b in r["bars"]] == [11, 12, 13, 14]
    assert [b["hit"] for b in r["bars"]] == [1, 0, 1, 1]
    assert [b["weak"] for b in r["bars"]] == [False, True, False, False]
    assert r["bars"][0]["start"] == 10.0 and r["bars"][-1]["end"] == 14.0


def test_without_a_grid_bars_are_two_seconds():
    ref = np.arange(40) * 0.125 + 3.0
    r = _score(ref, ref + 0.03, first_note=3.0, end=8.0)
    assert [(b["bar"], b["start"]) for b in r["bars"]] == [(1, 3.0), (2, 5.0), (3, 7.0)]
    assert all(b["mean_ms"] == pytest.approx(30) for b in r["bars"])


def test_pitch_class_reading():
    spec = np.zeros(coach.N_BINS)
    root = 40 - coach.FMIN_MIDI  # E2
    for h, a in ((1, 1.0), (2, 0.8), (3, 0.6), (4, 0.4), (5, 0.3)):
        spec[root + int(round(12 * np.log2(h)))] += a
    assert coach.harmonic_pitch(spec) == 40
    c = coach.chroma_of(spec)
    assert c.argmax() == 40 % 12 and c[(40 + 7) % 12] > 0.2  # the root, with its fifth (3rd harmonic)


# ---------------------------------------------------------------- end to end, through uv
SR = 48000


def _pluck(f0, n, rng):
    t = np.arange(n) / SR
    y = sum(h ** -1.2 * np.sin(2 * np.pi * f0 * h * t) * np.exp(-t * 3 * (1 + 0.2 * h)) for h in range(1, 12))
    y[: int(0.003 * SR)] += 0.4 * rng.standard_normal(int(0.003 * SR))
    tail = min(n, int(0.03 * SR))
    y[n - tail:] *= 0.5 + 0.5 * np.cos(np.linspace(0, np.pi, tail))
    return y / np.abs(y).max()


def _render(times, midis, length, rng, distort=False):
    y = np.zeros(int(length * SR))
    for k, (t, m) in enumerate(zip(times, midis)):
        nxt = times[k + 1] if k + 1 < len(times) else t + 0.5
        n = int((nxt - t + 0.03) * SR)
        i = int(t * SR)
        p = _pluck(440 * 2 ** ((m - 69) / 12), n, rng)[: len(y) - i]
        y[i: i + len(p)] += p
    if distort:
        y = np.tanh(5 * y)
    y += 1e-4 * rng.standard_normal(len(y))
    return 0.5 * y / np.abs(y).max()


def _wav(path, y):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(y, -1, 1) * 32767).astype("<i2").tobytes())


@pytest.mark.skipif(not shutil.which("uv"), reason="needs uv")
def test_coach_scores_a_synthetic_pass_end_to_end(tmp_path):
    rng = np.random.default_rng(7)
    times, t = [], 3.0
    while t < 15.0:  # an irregular line: 16ths, 8ths and rests at 130 bpm
        times.append(t)
        t += rng.choice([0.115, 0.115, 0.231, 0.346])
    times = np.array(times)
    midis = rng.integers(45, 70, len(times))
    _wav(tmp_path / "stem.wav", _render(times, midis, 17.0, rng, distort=True))
    cue, speed, lat = 1.0, 0.75, 0.120
    drop = np.zeros(len(times), bool)
    drop[5::12] = True  # 1 note in 12 missed
    di_times = (times[~drop] - cue - lat) / speed
    _wav(tmp_path / "di.wav", _render(di_times, midis[~drop], (15.5 - cue) / speed, rng))
    sec = tmp_path / "section.json"
    sec.write_text(json.dumps({"name": "test", "record": str(tmp_path / "song.wav"), "cue": cue, "first_note": 3.0, "end": 15.0}))
    def run(*extra):
        p = subprocess.run(["uv", "run", "--quiet", str(Path(coach.__file__)), "score", str(tmp_path / "di.wav"), str(sec),
                            str(speed), "--stem", str(tmp_path / "stem.wav"), *extra],
                           capture_output=True, text=True, timeout=120)
        assert p.returncode == 0, p.stderr
        return json.loads(p.stdout)

    r = run()
    assert r["stem_lag_ms"] == 0  # a .wav Record: no encoder delay
    assert r["latency_ms"] == pytest.approx(lat * 1000, abs=10)
    # a stem that ran 25 ms late (D60) is read 25 ms earlier: the same pass, the latency 25 ms less
    lagged = run("--stem-lag-ms", "25")
    assert lagged["latency_ms"] == pytest.approx(r["latency_ms"] - 25, abs=3)
    assert lagged["hit"] == pytest.approx(r["hit"], abs=1)
    assert r["expected"] == pytest.approx(len(times), abs=2)
    assert r["missed"] == pytest.approx(int(drop.sum()), abs=2)
    assert r["extra"] <= 2
    assert r["timing"]["abs_ms"] < 15
    assert r["pitch_ok"] > 0.85
    assert r["bar_grid"] == "2s" and r["bars"]
    for key in ("score", "clean", "latency_ms", "latency_confidence", "expected", "played", "hit", "missed", "extra",
                "timing", "pitch_ok", "bars", "speed", "seconds"):
        assert key in r
    # the warm scorer Practice uses (D98): the same answer as `coach.py score --notes`, pass after pass
    import practice_coach as pc
    w = pc.ScoreWorker(cmd=["uv", "run", "--quiet", str(Path(coach.__file__).with_name("coach_worker.py"))])
    try:
        want = run("--notes")
        sec_d = json.loads(sec.read_text())
        for _ in range(2):
            assert w.score(tmp_path / "di.wav", sec_d, speed, stem=str(tmp_path / "stem.wav")) == want
        assert w.score(tmp_path / "di.wav", sec_d, speed, stem=str(tmp_path / "stem.wav"), stem_lag_ms=25)["latency_ms"] \
            == lagged["latency_ms"]
        with pytest.raises(RuntimeError, match="coach: "):
            w.score(tmp_path / "di.wav", sec_d, speed, stem=str(tmp_path / "missing.wav"))
        assert w.alive(), "a pass it can't score leaves it running"
    finally:
        w.close()


def test_an_mp3_records_stems_run_late_by_the_encoder_delay(tmp_path, monkeypatch):
    """D60: Demucs keeps the mp3's 1105-sample encoder delay, so its stems run 25.06 ms late.
    Without studio.stem_lag (the measured lag per song), coach falls back on the file type."""
    import studio
    monkeypatch.delattr(studio, "stem_lag", raising=False)
    assert coach.default_stem_lag({"record": str(tmp_path / "no-such-song.mp3")}) == pytest.approx(0.02506)
    assert coach.default_stem_lag({"record": str(tmp_path / "no-such-song.flac")}) == 0.0
    monkeypatch.setattr(studio, "stem_lag", lambda song_id: 0.0251, raising=False)
    assert coach.default_stem_lag({"record": str(tmp_path / "no-such-song.mp3")}) == 0.0251
