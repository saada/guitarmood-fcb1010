"""The live judge (experiments D108): live_judge's detector and judge on synthetic DI with planted
errors, the event contract (one judgement per note per pass), wait mode, the difficulty levels, and
the `live` bridge end to end against a fake player and capture with the real worker loop."""

import io
import json
import os
import threading
import time
from collections import Counter
from pathlib import Path

import numpy as np
import pytest

from guitarmood.board import qr  # noqa: F401 - the rig repo on sys.path
import live_judge as lj  # noqa: E402
import live_levels  # noqa: E402
import notes  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"
STEPS = (0.25, 0.18, 0.3, 0.125)


def make_tab(n=40, start=1.0, seed=3, strings=(7, 6, 5, 4, 3, 2, 1)):
    rng = np.random.default_rng(seed)
    tab, t = [], start
    for k in range(n):
        s = strings[k % len(strings)]
        f = int(rng.integers(0, 8))
        tab.append({"id": f"n{k}", "t": round(t, 3), "d": 0.2, "midi": notes.midi_at(s, f), "string": s, "fret": f})
        t += STEPS[k % 4]
    return tab, t + 1.0


def played(tab, shift=None, wrong=None, drop=()):
    """What the guitar plays: the tab with notes moved (s), re-pitched (semitones) or left out."""
    out = []
    for x in tab:
        if x["id"] in drop:
            continue
        y = dict(x)
        y["t"] = x["t"] + (shift or {}).get(x["id"], 0.0)
        y["midi"] = x["midi"] + (wrong or {}).get(x["id"], 0)
        out.append(y)
    return out


LAT = -0.010  # the detector marks a Karplus-Strong pluck ~10 ms after it starts (coach's onset convention, D65)


def judged(ev):
    return {e["id"]: e for k, e in ev if k == "noteJudged"}


# ---------------------------------------------------------------- the detector
def test_the_detector_finds_every_synthetic_pluck_with_its_pitch():
    tab, end = make_tab()
    x = notes.synth(tab, 0.0, end)
    ons, when = lj.onsets(x)
    times = np.array([o["i"] / lj.SR for o in ons])
    for n in tab:
        d = np.abs(times - n["t"])
        k = int(np.argmin(d))
        assert d[k] < 0.03, n
        if ons[k]["midi"] is not None:
            assert round(ons[k]["midi"]) % 12 == n["midi"] % 12
    read = sum(1 for n in tab if ons[int(np.argmin(np.abs(times - n["t"])))]["midi"] is not None)
    assert read >= 0.8 * len(tab)
    lag = [(w - o["i"]) / lj.SR for o, w in zip(ons, when)]
    assert max(lag) < 0.085  # decided within the pitch window and one block


def test_the_low_b_reads_as_b():
    tab = [{"id": "b", "t": 0.5, "d": 1.0, "midi": 35, "string": 7, "fret": 0}]
    x = notes.synth(tab, 0.0, 2.0)
    ons, _ = lj.onsets(x)
    assert ons and ons[0]["midi"] is not None and round(ons[0]["midi"]) % 12 == 11


def test_silence_and_noise_floor_give_no_onsets():
    rng = np.random.default_rng(1)
    x = (rng.standard_normal(lj.SR * 3) * 10 ** (-75 / 20)).astype(np.float32)
    assert lj.onsets(x)[0] == []


def test_the_worker_protocol_round_trips_onsets():
    tab, end = make_tab(12)
    x = notes.synth(tab, 0.0, end)
    buf = b"".join(lj.frame_audio(s, x[s:s + 512]) for s in range(0, len(x), 512)) + b"Q"
    out = io.StringIO()
    lj.serve(io.BytesIO(buf), out)
    msgs = [json.loads(line) for line in out.getvalue().splitlines()]
    got = [o for m in msgs if "o" in m for o in m["o"]]
    assert len(got) >= len(tab)
    assert any("p" in m and "cpu" in m for m in msgs)


# ---------------------------------------------------------------- the judge
def test_a_clean_pass_is_all_hits_and_each_note_judged_once():
    tab, end = make_tab()
    ev, j = lj.replay(notes.synth(tab, 0.0, end), tab, 0.5, end, 0.0, 1.0, LAT)
    ids = [e["id"] for k, e in ev if k == "noteJudged"]
    assert sorted(ids) == sorted(x["id"] for x in tab)  # exactly once each
    assert Counter(e["verdict"] for e in judged(ev).values()) == {"hit": len(tab)}
    st = j.stats()
    assert st["accuracy_pct"] == 100.0 and st["streak"] == st["best_streak"] == len(tab)


def test_planted_errors_come_out_as_early_late_wrong_and_miss():
    tab, end = make_tab()
    shift = {"n3": -0.042, "n11": 0.042, "n20": -0.045}
    wrong = {"n6": 2, "n14": 5, "n25": -3}
    drop = {"n9", "n17", "n30"}
    x = notes.synth(played(tab, shift, wrong, drop), 0.0, end)
    ev, j = lj.replay(x, tab, 0.5, end, 0.0, 1.0, LAT)
    v = {k: e["verdict"] for k, e in judged(ev).items()}
    assert len(v) == len(tab)
    assert v["n3"] == "early" and v["n20"] == "early" and v["n11"] == "late"
    assert all(v[k] == "miss" for k in drop)
    assert sum(v[k] == "wrong" for k in wrong) >= 2  # an unread pitch gets the benefit (live_judge doc)
    rest = [k for k in v if k not in shift and k not in wrong and k not in drop]
    assert sum(v[k] == "hit" for k in rest) >= len(rest) - 1
    assert judged(ev)["n3"]["dt_ms"] < -25 and judged(ev)["n11"]["dt_ms"] > 25


def test_a_closer_onset_replaces_an_early_match():
    tab = [{"id": "a", "t": 1.0, "midi": 52, "string": 5, "fret": 7}]
    j = lj.Judge(tab, 0.0, 2.0)
    assert j.onset(0.955, 52, 1.0) == []           # 45 ms early: held
    ev = j.onset(1.004, 52, 1.05)                  # the real note: it takes the match
    kinds = [k for k, _ in ev]
    assert kinds.count("noteJudged") == 1 and "heard" in kinds
    assert judged(ev)["a"]["verdict"] == "hit"
    assert j.finish(2.0) == []


def test_a_held_match_is_judged_when_its_window_closes():
    tab = [{"id": "a", "t": 1.0, "midi": 52, "string": 5, "fret": 7}]
    j = lj.Judge(tab, 0.0, 2.0)
    j.onset(1.04, 52, 1.0)
    assert j.advance(1.05, 1.1) == []
    ev = j.advance(1.07, 1.2)
    assert judged(ev)["a"]["verdict"] == "late"


def test_misses_close_in_order_and_finish_judges_the_rest():
    tab, end = make_tab(10)
    j = lj.Judge(tab, 0.0, end)
    ev = j.advance(tab[4]["t"] + 0.061, 1.0)
    assert [e["id"] for _, e in ev] == [x["id"] for x in tab[:5]]
    ev = j.finish(2.0)
    assert [e["id"] for _, e in ev] == [x["id"] for x in tab[5:]]
    assert j.complete() and j.finish(3.0) == []


def test_a_chord_is_one_attack_and_either_note_is_right():
    tab = [{"id": "r", "t": 1.0, "midi": 40, "string": 6, "fret": 0},
           {"id": "f", "t": 1.01, "midi": 47, "string": 5, "fret": 2}]
    j = lj.Judge(tab, 0.0, 2.0)
    ev = j.onset(1.0, 47.1, 1.0)
    assert sorted(e["id"] for _, e in ev) == ["f", "r"] and {e["verdict"] for _, e in ev} == {"hit"}


def test_the_latency_is_found_from_a_pass():
    tab, end = make_tab(40)
    x = notes.synth(tab, 0.0, end)
    ons, _ = lj.onsets(x)
    true = -0.137
    song = [(o["i"] / lj.SR - true, o["midi"]) for o in ons]  # a pass heard 137 ms late
    lat, fit = lj.estimate_latency(lj.attacks_of(tab), song)
    assert abs(lat - (true + LAT)) < 0.012 and fit > 0.8


# ---------------------------------------------------------------- wait mode
def test_wait_mode_waits_for_the_right_note_and_never_misses():
    tab = [{"id": "a", "t": 1.0, "midi": 52, "string": 5, "fret": 7},
           {"id": "b", "t": 1.5, "midi": 55, "string": 4, "fret": 5}]
    j = lj.Judge(tab, 0.0, 2.0, wait=True)
    assert j.advance(5.0, 1.0) == []  # the player is paused: no window closes
    j.waiting = j.next_attack()
    assert j.waiting == 0
    ev = j.onset(1.3, 50, 2.0)       # a wrong note while waiting: heard, the note isn't used up
    assert [k for k, _ in ev] == ["heard"]
    ev = j.onset(1.6, 52, 3.0)       # the right one, whenever: a hit, and the wait ends
    assert judged(ev)["a"]["verdict"] == "hit" and j.waiting is None
    assert j.next_attack() == 1


# ---------------------------------------------------------------- levels
def grid_for(tab_end, bpm=120.0, start=1.0):
    beat = 60 / bpm
    beats = [start + k * beat for k in range(int((tab_end - start) / beat) + 2)]
    return {"beats": beats, "downbeats": beats[::4]}


def test_levels_grow_to_every_note_and_never_split_a_chord():
    tab, end = make_tab(60)
    tab.append({"id": "c2", "t": tab[10]["t"] + 0.01, "midi": tab[10]["midi"] + 7, "string": 1, "fret": 3})
    g = grid_for(end)
    sets = [{x["id"] for x in live_levels.notes_for(tab, lv, g)} for lv in range(1, live_levels.LEVELS + 1)]
    assert all(a <= b for a, b in zip(sets, sets[1:]))
    assert sets[-1] == {x["id"] for x in tab}
    assert len(sets[0]) < len(tab) / 2
    assert "n0" in sets[0]  # the phrase's first note
    for s in sets:
        assert ("n10" in s) == ("c2" in s)
    assert live_levels.counts(tab, g) == [len(s) for s in sets]


def test_level_one_keeps_downbeats_and_level_two_the_bar_extremes():
    beats = [1.0 + 0.5 * k for k in range(17)]
    g = {"beats": beats, "downbeats": beats[::4]}
    tab = [{"id": f"x{k}", "t": 1.0 + 0.25 * k, "midi": 50 + (k % 5), "string": 4, "fret": k % 5} for k in range(32)]
    tab[13]["midi"] = 70  # the bar's peak, off the beat
    l1 = {x["id"] for x in live_levels.notes_for(tab, 1, g)}
    l2 = {x["id"] for x in live_levels.notes_for(tab, 2, g)}
    assert {"x0", "x8", "x16", "x24"} <= l1
    assert "x13" not in l1 and "x13" in l2
    assert "x4" in l2  # beat 3 of bar 1


def test_levels_work_without_a_grid():
    tab, _ = make_tab(30)
    for lv in range(1, live_levels.LEVELS + 1):
        assert live_levels.notes_for(tab, lv)
    assert len(live_levels.notes_for(tab, live_levels.LEVELS)) == len(tab)


def test_the_adaptive_level_steps_up_and_down():
    assert live_levels.next_level(2, [92, 95]) == 3
    assert live_levels.next_level(2, [92, 80]) == 2
    assert live_levels.next_level(2, [50, 40]) == 1
    assert live_levels.next_level(5, [99, 99]) == 5 and live_levels.next_level(1, [0, 0]) == 1


# ---------------------------------------------------------------- the clocks
def test_the_sample_clock_takes_the_earliest_arrival_line():
    c = lj.SampleClock()
    for k in range(1, 50):
        jitter = 0.004 * ((k * 7) % 5)
        c.add(100.0 + k * 512 / lj.SR + 0.02 + jitter, k * 512)
    assert abs(c.time_of(48000) - (100.0 + 1.0 + 0.02)) < 1e-6


def test_the_song_clock_follows_wraps_pauses_and_speed():
    c = lj.SongClock(speed=0.5)
    for k in range(20):
        c.poll(10.0 + 0.025 * k, 100.0 + 0.0125 * k + (0.002 if k % 3 else 0))
    assert abs(c.position(10.5) - 100.25) < 0.003
    assert c.poll(10.6, 90.0)  # a wrap
    c.poll(10.625, 90.0125)
    assert abs(c.position(10.7) - 90.05) < 0.003
    c.pause(90.06, 10.72)
    assert c.position(11.5) == 90.06
    c.resume(12.0)
    c.poll(12.025, 90.07)
    assert abs(c.position(12.225) - 90.17) < 0.003


# ---------------------------------------------------------------- the bridge, end to end
@pytest.fixture
def qapp():
    from PySide6.QtCore import QCoreApplication
    return QCoreApplication.instance() or QCoreApplication([])


class FakePlayer:
    """mpv's position on the real clock, looping [a, b) at speed; pause/play as mpv's IPC."""

    def __init__(self, a, b, speed=1.0):
        self.a, self.b, self.speed = a, b, speed
        self.t0 = time.monotonic()
        self.paused_at = None
        self.held = 0.0
        self.lock = threading.Lock()

    def _pos(self, now):
        with self.lock:
            run = (self.paused_at if self.paused_at is not None else now) - self.t0 - self.held
        return self.a + (run * self.speed) % (self.b - self.a)

    def position(self):
        return self._pos(time.monotonic())

    def command(self, *cmd):
        if cmd[:3] == ("set_property", "pause", True):
            with self.lock:
                self.paused_at = time.monotonic()

    def play(self):
        with self.lock:
            if self.paused_at is not None:
                self.held += time.monotonic() - self.paused_at
                self.paused_at = None

    def alive(self):
        return True


class FakeCapture:
    """The guitar: plays `audio(song_t)` blocks in real time as the player moves (512 a block)."""

    def __init__(self, player, signal):
        self.player, self.signal = player, signal
        self.samples = 0
        self.fns = []
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        nxt = time.monotonic()
        while not self.stop.is_set():
            pos = self.player.position()
            x = self.signal(pos, 512)
            self.samples += 512
            for fn in list(self.fns):
                fn(time.monotonic(), x, self.samples)
            nxt += 512 / lj.SR
            time.sleep(max(0.0, nxt - time.monotonic()))

    def listen(self, fn):
        self.fns.append(fn)

    def unlisten(self, fn):
        if fn in self.fns:
            self.fns.remove(fn)

    def alive(self):
        return True

    def close(self):
        self.stop.set()


class FakePractice:
    def __init__(self, player, capture, a, first, b):
        self.player, self.capture = player, capture
        self.now = {"key": "rec|0|4", "section": {"name": "Riff", "record": "rec.mp3", "cue": a, "end": b},
                    "a": a, "first": first, "b": b, "loop": None}
        self.speed = 1.0
        self.passes = None
        self.said = []

    def notify(self, text):
        self.said.append(text)


class ThreadWorker:
    """live_judge.serve on pipes in a thread: the real worker loop, in-process."""

    def __init__(self):
        r1, w1 = os.pipe()
        r2, w2 = os.pipe()
        self.stdin = os.fdopen(w1, "wb", buffering=0)
        self._in = os.fdopen(r1, "rb")
        self._out = os.fdopen(w2, "w", buffering=1)
        self.stdout = os.fdopen(r2, "r")
        self.t = threading.Thread(target=self._run, daemon=True)
        self.t.start()

    def _run(self):
        lj.serve(self._in, self._out)
        self._out.close()

    def wait(self, timeout=None):
        self.t.join(timeout)

    def terminate(self):
        pass


def bridge_rig(monkeypatch, tmp_path, tab, a, first, b, synth_tab=None, rigd=None):
    """rigd: a RigdEars (conftest) the guitar plays into: the bridge hears through rigd's ears (D112),
    else through the capture and the in-process worker."""
    from guitarmood import live_bridge
    x = notes.synth(synth_tab or tab, 0.0, b + 1)
    player = FakePlayer(a, b)
    lag = 0.012  # the guitar reaches the capture a little after the pluck

    def signal(pos, n):
        if player.paused_at is not None:
            return np.zeros(n, np.float32)
        i = int(round((pos - lag) * lj.SR))
        out = np.zeros(n, np.float32)
        a0, z0 = max(0, i), min(len(x), i + n)
        if z0 > a0:
            out[a0 - i:z0 - i] = x[a0:z0]
        return out
    cap = FakeCapture(player, signal)
    pm = FakePractice(player, cap, a, first, b)
    monkeypatch.setattr(live_bridge.notes, "section_notes", lambda s, lead=0.0, part="all": {"notes": tab})
    lv = live_bridge.Live(practice=lambda: pm, round_trip=lambda: 35.0, spawn=ThreadWorker,
                          state_path=tmp_path / "live-state.json", ears=(lambda: rigd.path) if rigd else None)
    # this rig's latency, as calibration would find it: the fake capture's lag and block, and the detector's bias
    lv._saved["latency_s_per_speed"] = -lag + 512 / lj.SR + 0.010
    if rigd is not None:
        cap.listen(rigd.tap)  # here rigd gets each block when the capture does, not a quantum before it
        lv._saved["latency_s_per_speed"] -= live_bridge.capture_s() - live_bridge.capture_s(rigd=True)
    return lv, pm, cap


@pytest.fixture(params=["capture", "rigd"])
def hearing(request):
    """Each bridge test on both paths: the capture and worker, and rigd's ears (the real Rust detector)."""
    return request.getfixturevalue("rigd_ears") if request.param == "rigd" else None


def run_until(qapp, cond, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end and not cond():
        qapp.processEvents()
        time.sleep(0.01)
    return cond()


def test_the_bridge_judges_every_note_once_per_pass_and_ends_the_pass(qapp, monkeypatch, tmp_path, hearing):
    tab, _ = make_tab(10, start=0.6)
    tab = [x for x in tab if x["t"] < 2.6]
    lv, pm, cap = bridge_rig(monkeypatch, tmp_path, tab, 0.0, 0.5, 3.0, rigd=hearing)
    got, ended, heard = [], [], []
    lv.noteJudged.connect(got.append)
    lv.passEnded.connect(ended.append)
    lv.heard.connect(heard.append)
    lv.start()
    try:
        assert run_until(qapp, lambda: len([p for p in ended if not p["partial"]]) >= 1, 12)
        assert lv.running and lv.songTime >= 0
        assert lv._rigd == (hearing is not None)
    finally:
        lv.stop()
        cap.close()
    full = [p for p in ended if not p["partial"]][0]
    mine = [e for e in got if e["pass"] == full["pass"]]
    assert sorted(e["id"] for e in mine) == sorted(x["id"] for x in tab)  # exactly once each
    assert full["judged"] == len(tab)
    assert sum(e["verdict"] in ("hit", "early", "late") for e in mine) >= len(tab) - 2
    assert 0 < lv.latencyMs < 250
    assert not lv.running


def test_the_pass_after_a_wrap_is_judged_from_its_own_start(qapp, monkeypatch, tmp_path, hearing):
    """D109: a heartbeat whose decided sample predates the wrap belongs to the pass before it. Advancing
    the new pass with that (old stretch's) position missed all of its notes at once."""
    tab, _ = make_tab(10, start=0.6)
    tab = [x for x in tab if x["t"] < 2.6]
    lv, pm, cap = bridge_rig(monkeypatch, tmp_path, tab, 0.0, 0.5, 3.0, rigd=hearing)
    got, ended = [], []
    lv.noteJudged.connect(got.append)
    lv.passEnded.connect(ended.append)
    lv.start()
    try:
        assert run_until(qapp, lambda: len([p for p in ended if not p["partial"]]) >= 2, 20)
    finally:
        lv.stop()
        cap.close()
    for full in [p for p in ended if not p["partial"]][:2]:
        mine = [e for e in got if e["pass"] == full["pass"]]
        assert sorted(e["id"] for e in mine) == sorted(x["id"] for x in tab)
        assert sum(e["verdict"] in ("hit", "early", "late") for e in mine) >= len(tab) - 2, full


def test_live_mode_restarted_mid_loop_starts_a_partial_pass(qapp, monkeypatch, tmp_path, hearing):
    """D109: the last position seen before a stop isn't a wrap after a restart. Taking it for one made
    the first pass whole, and every note before the restart a miss."""
    tab, _ = make_tab(10, start=0.6)
    tab = [x for x in tab if x["t"] < 2.6]
    lv, pm, cap = bridge_rig(monkeypatch, tmp_path, tab, 0.0, 0.5, 3.0, rigd=hearing)
    ended = []
    lv.passEnded.connect(ended.append)
    try:
        assert run_until(qapp, lambda: 2.2 < pm.player.position() < 2.6, 6)
        lv.start()
        assert run_until(qapp, lambda: lv.running, 3)
        assert run_until(qapp, lambda: 2.7 < pm.player.position(), 3)
        lv.stop()
        n0 = len(ended)
        assert run_until(qapp, lambda: 1.2 < pm.player.position() < 1.6, 6)  # wrapped while off, past `first`
        lv.start()
        assert run_until(qapp, lambda: len(ended) > n0, 6)
    finally:
        lv.stop()
        cap.close()
    first = ended[n0]
    assert first["partial"], first
    assert first["miss"] <= 2, first


def test_wait_mode_pauses_the_player_on_a_note_not_played(qapp, monkeypatch, tmp_path, hearing):
    tab, _ = make_tab(8, start=0.6)
    tab = [x for x in tab if x["t"] < 2.6]
    silent = [dict(x, t=x["t"] + (100 if x["id"] == "n3" else 0)) for x in tab]  # n3 is never played
    lv, pm, cap = bridge_rig(monkeypatch, tmp_path, tab, 0.0, 0.5, 3.0, synth_tab=silent, rigd=hearing)
    got = []
    lv.noteJudged.connect(got.append)
    lv.setWait(True)
    lv.start()
    try:
        assert run_until(qapp, lambda: pm.player.paused_at is not None and any(e["id"] == "n2" for e in got), 12)
        time.sleep(0.4)
        qapp.processEvents()
        assert pm.player.paused_at is not None  # still waiting on n3
        assert not any(e["id"] == "n3" for e in got)
    finally:
        lv.stop()
        cap.close()
    assert pm.player.paused_at is None  # stopping live mode lets the player go
    assert json.loads((tmp_path / "live-state.json").read_text())["wait"] is True


def test_the_replay_fixture_keeps_the_contract():
    """tests/fixtures/live-pass.jsonl (for the highway's FakeLive): a start line, then events in time
    order, each tab note judged exactly once per pass."""
    lines = [json.loads(x) for x in (FIXTURES / "live-pass.jsonl").read_text().splitlines()]
    assert lines[0]["kind"] == "start"
    ids = {n["id"] for n in lines[0]["data"]["notes"] if n["required"]}
    ats = [x["at"] for x in lines]
    assert ats == sorted(ats)
    for p in {x["data"]["pass"] for x in lines if x["kind"] == "noteJudged"}:
        j = [x["data"] for x in lines if x["kind"] == "noteJudged" and x["data"]["pass"] == p]
        assert sorted(e["id"] for e in j) == sorted(ids)
        for e in j:
            assert e["verdict"] in lj.VERDICTS and 1 <= e["string"] <= 7
    assert any(x["kind"] == "passEnded" for x in lines)
    assert any(x["kind"] == "songTime" for x in lines)
    verdicts = {x["data"]["verdict"] for x in lines if x["kind"] == "noteJudged"}
    assert verdicts == set(lj.VERDICTS)


def test_a_note_plucked_before_the_pause_does_not_end_the_wait():
    tab = [{"id": "a", "t": 1.0, "midi": 52, "string": 5, "fret": 7}]
    j = lj.Judge(tab, 0.0, 2.0, wait=True)
    j.waiting, j.wait_from = 0, 10.0
    assert [k for k, _ in j.onset(1.2, None, 10.1, pluck=9.9)] == ["heard"]  # in flight when it paused
    assert judged(j.onset(1.2, None, 10.3, pluck=10.2))["a"]["verdict"] == "hit"


def test_a_level_change_mid_pass_ends_it_as_partial_with_every_note_judged(qapp, monkeypatch, tmp_path):
    tab, _ = make_tab(10, start=0.6)
    tab = [x for x in tab if x["t"] < 2.6]
    lv, pm, cap = bridge_rig(monkeypatch, tmp_path, tab, 0.0, 0.5, 3.0)
    got, ended = [], []
    lv.noteJudged.connect(got.append)
    lv.passEnded.connect(ended.append)
    lv.start()
    try:
        assert run_until(qapp, lambda: any(e["id"] == "n2" for e in got), 8)
        first = got[0]["pass"]
        lv.setLevel(1)
        assert run_until(qapp, lambda: any(p["pass"] == first for p in ended), 4)
    finally:
        lv.stop()
        cap.close()
    p = next(p for p in ended if p["pass"] == first)
    assert p["partial"] and p["level"] == live_levels.LEVELS
    mine = sorted(e["id"] for e in got if e["pass"] == first)
    assert len(mine) == len(set(mine)) == p["judged"]
    assert lv.level == 1 and json.loads((tmp_path / "live-state.json").read_text())["levels"] == {"rec|0|4": 1}


# ---------------------------------------------------------------- tunings, pitch shift and auto tabs
def test_the_di_is_judged_against_the_tab_less_the_sections_pitch_shift():
    tab = [{"id": "a", "t": 1.0, "midi": 52, "string": 5, "fret": 7}]
    j = lj.Judge(tab, 0.0, 2.0, shift=2)  # the rig shifts the guitar up 2: the DI plays 50 for the record's 52
    assert judged(j.onset(1.0, 50.1, 1.0))["a"]["verdict"] == "hit"
    j = lj.Judge(tab, 0.0, 2.0, shift=2)
    assert judged(j.onset(1.0, 52.0, 1.0))["a"]["verdict"] == "wrong"


def test_an_auto_tab_is_judged_on_onsets_only():
    tab = [{"id": "a", "t": 1.0, "midi": 52, "string": 5, "fret": 7}]
    j = lj.Judge(tab, 0.0, 2.0, pitch="off")
    e = judged(j.onset(1.0, 47.0, 1.0))["a"]
    assert e["verdict"] == "hit" and e["pitch_judged"] is False and e["played_midi"] == 47
    assert j.stats()["pitch"] == "off"


def test_a_note_is_judged_against_its_di_pitch_whatever_the_shift():
    # a C-standard tab played as recorded with no pitch shift set: the record sounds C (48), the owner's
    # retuned string sounds it too; another as recorded on B standard sounds 4 lower (di 44)
    tab = [{"id": "a", "t": 1.0, "midi": 48, "di": 44, "string": 5, "fret": 3}]
    j = lj.Judge(tab, 0.0, 2.0, shift=0)
    assert judged(j.onset(1.0, 44.0, 1.0))["a"]["verdict"] == "hit"
    j = lj.Judge(tab, 0.0, 2.0, shift=0)
    assert judged(j.onset(1.0, 48.0, 1.0))["a"]["verdict"] == "wrong"


def test_judging_reads_the_tabs_source_the_sections_shift_and_the_retune(monkeypatch):
    from guitarmood import live_bridge
    sec = {"name": "Unison", "record": "x.mp3", "cue": 0, "end": 1, "pitch_st": -1}
    sn = {"notes": [], "source": "file", "mode": "recorded",
          "tuning": {"strings": [60, 55, 51, 46, 41, 36], "name": "C standard"},
          "plan": {"offset": 0, "shift": -4, "retune": [[7, 35, 36]], "unused": []}}
    assert live_bridge.judging(sec, sn) == (-1, "tab", [36, 40, 45, 50, 55, 59, 64])
    assert live_bridge.judging(sec, {**sn, "mode": "mine"})[2] is None
    assert live_bridge.judging(sec, {"notes": []})[1] == "off"  # no source: today's AUTO guesses
    assert live_bridge.judging({**sec, "pitch_st": None}, {"source": "auto"}) == (0, "off", None)


def test_a_heard_note_guesses_its_string_on_the_tabs_tuning():
    c_std = (36, 41, 46, 51, 55, 60)
    assert lj.string_guess(36, c_std) == 6  # the low C string of a six-string
    assert lj.string_guess(35) == 7          # the low B of the seven-string (the default)
    j = lj.Judge([], 0.0, 1.0, tuning=c_std)
    (_, h), = j.onset(0.5, 41.0, 1.0)
    assert h["string_guess"] == 5


# ---------------------------------------------------------------- rigd's ears (D112)
def live_bridge_mod():
    from guitarmood import live_bridge
    return live_bridge


def test_without_rigds_ears_the_bridge_hears_through_the_capture(qapp, monkeypatch, tmp_path):
    """A rigd that stopped (its socket gone) or none at all: the capture and the worker, as before."""
    tab, _ = make_tab(6, start=0.6)
    tab = [x for x in tab if x["t"] < 2.6]
    lv, pm, cap = bridge_rig(monkeypatch, tmp_path, tab, 0.0, 0.5, 3.0)
    lv._ears = lambda: str(tmp_path / "gone.sock")
    lv.start()
    try:
        assert run_until(qapp, lambda: lv.running, 3)
        assert not lv._rigd and lv._capture is cap and isinstance(lv._worker, ThreadWorker)
    finally:
        lv.stop()
        cap.close()


def test_a_latency_learned_on_one_path_holds_on_the_other(tmp_path):
    """rigd stamps a cycle as it reaches the graph, a quantum before Practice's capture hands it over: the
    latency kept is the capture's, and rigd's is that plus the quantum, so the same pluck lands at the same
    song time on both."""
    lb = live_bridge_mod()
    lv = lb.Live(state_path=tmp_path / "live-state.json", spawn=ThreadWorker)
    lv._saved["latency_s_per_speed"] = -0.030
    assert lv._initial_latency(1.0) == pytest.approx(-0.030)
    lv._hear_through(True)
    q = lb.capture_s() - lb.capture_s(rigd=True)
    assert q == pytest.approx(512 / lj.SR)
    assert lv._initial_latency(0.5) == pytest.approx((-0.030 + q) * 0.5)
    lv._lat, lv._speed = lv._initial_latency(1.0), 1.0
    lv._hear_through(False)
    assert lv._lat == pytest.approx(-0.030)
    assert lb.default_latency(1.0, 35.0, rigd=True) - lb.default_latency(1.0, 35.0) == pytest.approx(q)


def test_rigds_ears_hear_what_the_python_detector_hears(rigd_ears):
    """The same DI through rigd's ears (the real Rust detector, on its socket) and through live_judge's
    detector: the same onsets, sample for sample, and the same pitch."""
    import rig_ears
    tab, end = make_tab(16)
    x = notes.synth(tab, 0.0, end)
    want, _ = lj.onsets(x)
    w = rig_ears.JudgeWorker(rigd_ears.path)
    lines = []
    reader = threading.Thread(target=lambda: lines.extend(w.stdout), daemon=True)
    reader.start()
    time.sleep(0.2)  # the ears thread takes the listener: from then on the tap writes
    rigd_ears.play(x)
    time.sleep(0.3)
    w.stdin.write(b"Q")
    reader.join(5)
    w.terminate()
    msgs = [json.loads(line) for line in lines]
    got = [o for m in msgs if "o" in m for o in m["o"]]
    base = msgs[0]["c"][0] - 1024  # the stream index rigd gave the first sample heard (a heartbeat every 2 blocks)
    assert [(o["i"] - base, o["midi"]) for o in got] == [(o["i"], o["midi"]) for o in want]
    assert all("p" in m and "c" in m for m in msgs)
