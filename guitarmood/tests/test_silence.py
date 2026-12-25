"""The silence watch (D64): the guitar playing and the rig's output gone. All with stand-in taps: no pw-record."""

from collections import namedtuple

import pytest

from guitarmood import drops, health, silence

from test_health import FakePwTop, FakeSampler

STEP = 0.05
BLOCK = pytest.approx  # the two taps aren't sample-aligned: an edge can land a block (50 ms) in


def levels(t0, t1, db):
    n = int(round((t1 - t0) / STEP))
    return [(round(t0 + i * STEP, 3), db) for i in range(n)]


def test_a_cut_while_playing_is_found_and_only_that():
    lin = levels(0, 10, -24)
    lout = levels(0, 4, -17) + levels(4, 5.2, -120) + levels(5.2, 10, -17)
    (s, e), = silence.find_silences(lin, lout, 0, 10)
    assert (s, e) == (BLOCK(4.0, abs=0.06), BLOCK(5.2, abs=0.06))
    # shorter than CUT_S: not a cut
    short = levels(0, 4, -17) + levels(4, 4.3, -120) + levels(4.3, 10, -17)
    assert silence.find_silences(lin, short, 0, 10) == []
    # nothing played: the rig being quiet is no news
    assert silence.find_silences(levels(0, 10, -60), lout, 0, 10) == []
    # no blocks from the sound at all (its node stopped) is silence too
    gap = levels(0, 4, -17) + levels(6, 10, -17)
    (s, e), = silence.find_silences(lin, gap, 0, 10)
    assert (s, e) == (BLOCK(4.25, abs=0.06), BLOCK(5.8, abs=0.06))


class FakeTap:
    def __init__(self):
        self.levels = []

    def take(self, before):
        k = next((i for i, (t, _) in enumerate(self.levels) if t >= before), len(self.levels))
        out, self.levels = self.levels[:k], self.levels[k:]
        return out


def watch(excused=lambda: False):
    got = []
    w = silence.Watch(got.append, excused, clock=lambda: 0.0, wall=lambda: 1000.0)
    w.tin, w.tout = FakeTap(), FakeTap()
    return w, got


def test_a_silence_across_two_looks_is_one_event_with_its_whole_length():
    w, got = watch()
    w.tin.levels = levels(0, 20, -24)
    w.tout.levels = levels(0, 5, -17) + levels(5, 6.5, -120) + levels(6.5, 20, -17)
    w.check(5.6)   # 0.3 s into the silence: too soon to say
    assert got == []
    w.check(10.0)
    assert len(got) == 1 and got[0]["kind"] == "silence" and got[0]["length_s"] == BLOCK(1.5, abs=0.11)
    assert "s while you played" in got[0]["title"]
    w.check(19.0)
    assert len(got) == 1


def test_a_silence_the_owner_made_is_not_logged():
    w, got = watch(excused=lambda: True)  # the tuner's mute, or the volume pedal at the heel
    w.tin.levels = levels(0, 10, -24)
    w.tout.levels = levels(0, 3, -17) + levels(3, 6, -120) + levels(6, 10, -17)
    w.check(9.0)
    assert got == []


class FakeWatch:
    made = []

    def __init__(self, on_silence, excused):
        self.on_silence, self.excused, self.running = on_silence, excused, False
        FakeWatch.made.append(self)

    def start(self):
        self.running = True

    def stop(self):
        self.running = False


def test_health_runs_the_watch_with_the_rig_and_logs_what_it_hears(tmp_path, monkeypatch):
    FakeWatch.made, FakePwTop.made = [], []
    world = {"t": 100.0, "wall": 1_800_000_000.0, "on": True}
    Disk = namedtuple("Disk", "total used free")
    monkeypatch.setattr(health.shutil, "disk_usage", lambda p: Disk(0, 0, 50e9))
    monkeypatch.setattr(health, "rig_quantum", lambda: 512)
    monkeypatch.setattr(health, "round_trip", lambda q: None)  # D97's pw-dump read: none here
    log = tmp_path / "TONE3000.log"
    log.write_text("")
    h = health.Health(pwtop=FakePwTop, log=log, recordings=tmp_path, running=lambda: world["on"],
                      clock=lambda: world["t"], wall=lambda: world["wall"], drop_log=drops.DropLog(tmp_path / "d.jsonl"),
                      journals=False, temp=lambda: 60.0, sampler=FakeSampler(), watch=FakeWatch)
    h.excused = lambda: "tuner on"
    h.tick()
    w = FakeWatch.made[-1]
    assert w.running and w.excused() == "tuner on"
    w.on_silence({"kind": "silence", "key": "silence", "t": world["wall"] - 1, "length_s": 1.2,
                  "title": "The rig went silent for 1.2 s while you played"})
    h.preset_sent("Maiden Heavy")
    world["t"] += 1
    world["wall"] += 1
    h.tick()
    ev = h.events[0]
    assert ev["kind"] == "silence" and any("Maiden Heavy" in c for c in ev["clues"])
    world["on"] = False
    h.tick()
    assert not w.running and h.watch is None


def test_the_watch_is_off_in_tests_and_by_its_switch(monkeypatch):
    assert not silence.enabled()  # conftest: never a real tap
    monkeypatch.setenv("GUITARMOOD_SILENCE", "1")
    assert silence.enabled()


def test_stopping_between_passes_is_not_a_dead_rig():
    """D114: the banner took the loudest guitar of the last 10 s against the sound right now, so every stop
    (the guitar rings off, the gate closes) read as "the guitar comes in but nothing comes out"."""
    lin = levels(0, 6, -18) + levels(6, 12, -75)
    lout = levels(0, 6.2, -20) + levels(6.2, 12, -120)
    assert not any(silence.dead_now(lin, lout, now / 10) for now in range(5, 121))


def test_a_dead_rig_shows_within_a_second_even_when_picked_with_gaps():
    lin = [(t, -18 if int(t / 0.2) % 2 else -60) for t, _ in levels(0, 12, 0)]
    lout = levels(0, 5, -20) + levels(5, 12, -120)
    assert not silence.dead_now(lin, lout, 5.0)
    assert silence.dead_now(lin, lout, 7.0) and silence.dead_now(lin, [], 7.0)  # quiet, or no blocks at all
    back = [(t, d) for t, d in lout if t < 9] + levels(9, 12, -20)
    assert not silence.dead_now(lin, back, 10.0), "the sound came back: the banner goes"


def test_what_was_played_under_the_tuners_mute_is_not_a_dead_rig():
    lin, lout = levels(0, 8, -18) + levels(8, 12, -75), levels(0, 12, -120)
    assert silence.dead_now(lin, lout, 9.0)
    assert not silence.dead_now(lin, lout, 9.0, excused_at=[k / 2 for k in range(0, 18)])
