"""GIG (experiments D110): the points, the multiplier, the stars, the records (per song × level × speed ×
tab source, an AUTO tab's apart), the end screen's words, the pedal's jobs (the router's hook, the foot
strip), and a whole run end to end on a replayed judge (tests/fixtures/fake_live.py) and on agent J's
recorded live-pass.jsonl. Hermetic: no rig, no FCB, no sound, a temp dir for every file."""

import json
import sys
import time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures"))
sys.path.insert(0, str(HERE))

from guitarmood import gig as g  # noqa: E402
from guitarmood.board import Board, qr  # noqa: E402

PRACTICE = qr.fcb_router.practice_mod.SHORTS_BANK


def ev(*verdicts, t0=1.0, step=0.25):
    return [{"id": f"n{i}", "t": round(t0 + i * step, 3), "verdict": v} for i, v in enumerate(verdicts)]


# ---------------------------------------------------------------- points and the multiplier
def test_points_by_verdict_and_the_multiplier_steps():
    t = g.score_events(ev("hit", "early", "late", "wrong", "miss"))
    assert t.score == 100 + 50 + 50 + 0 + 0
    assert t.counts == {"hit": 1, "early": 1, "late": 1, "wrong": 1, "miss": 1}
    assert [g.multiplier(n) for n in (0, 1, 9, 10, 24, 25, 49, 50, 500)] == [1, 1, 1, 2, 2, 3, 3, 4, 4]
    assert g.next_step(0) == (10, 2) and g.next_step(10) == (25, 3) and g.next_step(30) == (50, 4) and g.next_step(50) == (None, None)


def test_the_tenth_right_note_is_the_first_doubled_and_a_miss_starts_again():
    t = g.Tally()
    out = [t.add(e) for e in ev(*["hit"] * 10)]
    assert [o["points"] for o in out] == [100] * 9 + [200]
    assert out[9]["stepped"] and out[9]["milestone"] == 10 and not any(o["stepped"] for o in out[:9])
    assert t.score == 1100 and t.mult == 2
    t.add({"id": "x", "t": 9, "verdict": "miss"})
    assert t.streak == 0 and t.mult == 1 and t.best_streak == 10
    t.add({"id": "y", "t": 9.5, "verdict": "wrong"})  # a wrong note too: the judge's streak resets on it
    assert t.streak == 0
    assert t.add({"id": "z", "t": 10, "verdict": "late"})["points"] == 50


def test_a_whole_clean_run_scores_the_maximum_and_milestones_come_once_each():
    t = g.Tally()
    ms = [r["milestone"] for r in (t.add(e) for e in ev(*["hit"] * 120)) if r["milestone"]]
    assert ms == [10, 25, 50, 100]  # one sound per × step, then every 50: never per note
    assert t.score == g.max_score(120) == 100 * (9 * 1 + 15 * 2 + 25 * 3 + 71 * 4)
    assert t.add({"verdict": "ghost"}) is None and t.judged == 120  # not a verdict: not scored


def test_stars_from_the_accuracy():
    assert [g.stars(a) for a in (100, 95, 94.9, 85, 84, 70, 69, 50, 49, 0)] == [5, 5, 4, 4, 3, 3, 2, 2, 1, 1]
    assert g.stars(0, judged=0) == 0  # nothing judged: no stars
    assert g.star_text(3) == "★★★☆☆"


def test_the_hardest_stretch_is_where_the_slips_are():
    bars = [1.0 + 2.0 * k for k in range(20)]  # bars of 2 s from 1.0
    e = ev(*["hit"] * 8, t0=1.0) + [
        {"id": "a", "t": 21.1, "verdict": "miss"}, {"id": "b", "t": 21.6, "verdict": "wrong"},  # bar 11 (from 1)
        {"id": "c", "t": 23.2, "verdict": "late"}, {"id": "d", "t": 25.0, "verdict": "miss"},   # bars 12, 13
        {"id": "e", "t": 35.0, "verdict": "early"}]                                              # bar 18, alone
    h = g.hardest(e, bars)
    assert (h["first"], h["last"], h["slips"]) == (11, 13, 4) and h["t0"] == 21.0 and h["t1"] == 27.0
    assert g.bars_words(h) == "BARS 11–13"
    assert g.hardest(ev(*["hit"] * 5), bars) is None  # a clean run: nothing to practice
    assert g.hardest(e, []) is None


# ---------------------------------------------------------------- records
def result_for(t, song="song-a", level=3, speed=100, source="file", partial=False, before=None):
    return g.end_result(t, None, before, song={"id": song, "title": "Song A"}, level=level, speed=speed, source=source,
                        bars=[0, 2, 4], partial=partial)


def test_records_are_per_song_level_speed_and_tab_source(tmp_path):
    rec = g.Records(tmp_path / "records.json")
    good, bad = g.score_events(ev(*["hit"] * 30)), g.score_events(ev(*["hit", "miss"] * 15))
    new, before = rec.offer(result_for(bad))
    assert new and before is None
    new, before = rec.offer(result_for(good))
    assert new and before["score"] == bad.score
    assert not rec.offer(result_for(bad))[0]  # a lower score isn't a record
    rec.offer(result_for(bad, source="auto"))  # the AUTO guess: its own record, apart from the real tab's
    rec.offer(result_for(bad, speed=90))
    rec.offer(result_for(bad, level=5))
    again = g.Records(tmp_path / "records.json")  # read back from the file
    assert again.get("song-a", 3, 100, "file")["score"] == good.score
    assert again.get("song-a", 3, 100, "auto")["score"] == bad.score
    assert again.get("song-a", 3, 90, "file")["score"] == bad.score and again.get("song-a", 5, 100, "file")
    assert again.get("song-a", 4, 100, "file") is None
    assert set(again.for_song("song-a", 100, "file")) == {3, 5}
    assert g.record_key("s", 2, 80, "auto") == "s|L2|80|auto" and g.record_key("s", 2, 80, "file") == "s|L2|80|file"
    assert len(again.data["runs"]) == 6


def test_a_run_stopped_early_is_never_a_record(tmp_path):
    rec = g.Records(tmp_path / "records.json")
    new, _ = rec.offer(result_for(g.score_events(ev(*["hit"] * 30)), partial=True))
    assert not new and rec.get("song-a", 3, 100, "file") is None


# ---------------------------------------------------------------- the end screen's words
def test_the_end_screen_says_it_all():
    t = g.score_events(ev(*(["hit"] * 12 + ["early", "late", "wrong", "miss"])))
    r = g.end_result(t, {"hit": 12, "early": 1, "late": 1, "wrong": 1, "miss": 1, "accuracy_pct": 87.5, "best_streak": 14},
                     {"score": 900, "stars": 2}, song={"id": "s", "title": "Pull Me Under", "artist": "Dream Theater"},
                     level=3, speed=90, source="file", bars=[1.0, 2.0, 3.0, 4.0, 5.0], notes=16)
    r["newRecord"] = True
    lines = g.end_lines(r)
    assert lines[0] == g.group(t.score) == "1,700"  # 9 × 100, 3 × 200, early and late × 2
    assert lines[1] == "★★★★☆"  # 87.5 %: four stars
    assert "NEW RECORD · WAS 900" in lines
    assert "ACCURACY 88 %" in lines and "BEST STREAK 14" in lines
    assert "HIT 12 · EARLY 1 · LATE 1 · WRONG 1 · MISSED 1" in lines
    assert any(x.startswith("HARDEST STRETCH BAR") for x in lines)
    assert "LEVEL 3 · ON THE BEAT · AT 90 % SPEED · REAL TAB" in lines
    assert not any("AUTO" in x for x in lines)
    auto = g.end_lines({**r, "guessed": True, "source": "auto", "newRecord": False, "firstRecord": True})
    assert "FIRST RECORD AT THIS LEVEL AND SPEED" in auto
    assert auto[-1].startswith("AUTO TAB · GUESSED: JUDGED ON TIMING ONLY")
    assert "STOPPED BEFORE THE END: NOT A RECORD" in g.end_lines({**r, "partial": True})


def test_the_judges_counts_win_over_the_tally():
    """The judge is the truth: its passEnded counts and accuracy are what the end screen shows."""
    t = g.score_events(ev("hit", "hit", "miss"))
    r = g.end_result(t, {"hit": 2, "early": 0, "late": 0, "wrong": 0, "miss": 2, "accuracy_pct": 50.0}, None)
    assert r["counts"]["miss"] == 2 and r["accuracy"] == 50 and r["stars"] == 2


# ---------------------------------------------------------------- the pedal
def test_gigs_jobs_on_learns_switches_by_phase():
    assert [g.job_of("list", a) for a in ("play", "slower", "faster", "drill-cycle", "next")] == \
        ["start", "easier", "harder", "speed", "next-song"]
    assert [g.job_of("playing", a) for a in ("play", "slower", "faster", "drill-cycle", "next")] == \
        ["pause", "", "", "restart", "quit"]  # the level and speed are fixed while the song plays
    assert g.job_of("paused", "play") == "resume" and g.job_of("done", "drill-cycle") == "practise"
    assert g.job_of("list", "select") == ""
    assert set(g.SW_OF_ACTION) == set(qr.fcb_router.practice_mod.SWITCHES.values())  # LEARN's table, as it is
    assert g.next_speed(100) == 90 and g.next_speed(50) == 100
    assert g.job_words("speed", {"speed": 90, "next_speed": 80})[0] == "SPEED 80 %"
    assert g.job_words("harder", {"level": 5})[1] == "level 5 (the top)"


def test_the_router_asks_gig_first_and_practice_otherwise():
    Router = qr.fcb_router.Router
    r = Router.__new__(Router)
    said = []
    r._shorts = lambda action, arg=None: ("shorts", f"practice {action}")
    r.gig = None
    assert r._pedal("play") == ("shorts", "practice play")  # no GIG: LEARN as before
    r.gig = lambda action: said.append(action) or None
    assert r._pedal("faster") == ("shorts", "practice faster") and said == ["faster"]  # GIG not armed: Practice's
    r.gig = lambda action: f"GIG: {action}"
    assert r._pedal("play") == ("shorts", "GIG: play")


def test_the_foot_strip_shows_gigs_jobs_on_learns_bank():
    st_mod = __import__("guitarmood.state", fromlist=["RigState"])
    st = st_mod.RigState(Board())
    st.feed(("addr", PRACTICE, 1))
    assert st.mode == "learn"
    st.practice_ctx = {**st.practice_ctx, "gig": {"phase": "list", "level": 3, "speed": 100, "next_speed": 90}}
    snap = st.snapshot()
    assert st.mode == "gig" and snap["mode"] == "gig" and snap["modeBanks"]["gig"] == PRACTICE
    cells = snap["foot"]["cells"][:5]
    assert [c["label"] for c in cells] == ["▶ GIG", "EASIER", "HARDER", "SPEED 90 %", "NEXT SONG"]
    assert [c["key"] for c in cells] == ["gig:start", "gig:easier", "gig:harder", "gig:speed", "gig:next-song"]
    st.practice_ctx = {**st.practice_ctx, "gig": {"phase": "playing", "level": 3, "speed": 100, "next_speed": 90}}
    cells = st.snapshot()["foot"]["cells"][:5]
    assert [c["label"] for c in cells] == ["PAUSE", "—", "—", "RESTART", "QUIT"] and cells[0]["on"]
    st.practice_ctx = {**st.practice_ctx, "gig": None}
    assert st.mode == "learn"


# ---------------------------------------------------------------- a whole run, end to end
@pytest.fixture
def qapp():
    from PySide6.QtCore import QCoreApplication
    return QCoreApplication.instance() or QCoreApplication([])


def synth_view(n=160, bpm=120.0, start=2.0, source="file"):
    """A whole song's view (gig.song_view's shape): n eighth notes from `start`, 4/4 bars, a grid."""
    beat = 60 / bpm
    tab = [{"id": f"n{i}", "t": round(start + i * beat / 2, 4), "d": 0.2, "string": 1 + i % 6, "fret": i % 7,
            "midi": 40 + i % 12, "tech": ""} for i in range(n)]
    end = tab[-1]["t"] + g.TAIL_S
    beats = [round(start + k * beat, 4) for k in range(int((end - start) / beat) + 1)]
    section = {"name": "Synth", "record": "/nonexistent/synth.mp3", "cue": 0.0, "first_note": 0.0, "end": end, "song_id": "synth"}
    return {"id": "gig:synth", "song": "synth", "name": "Synth", "title": "Synth", "artist": "Nobody", "from": 0.0, "to": end,
            "first_note": tab[0]["t"], "bars": beats[::4], "beats": beats, "loop": None, "loop_bars": None, "speed": 1.0,
            "tab": tab, "tuning": None, "source": source, "status": "", "section": section,
            "grid": {"beats": beats, "downbeats": beats[::4]}, "record": section["record"], "backing": "", "seconds": end}


def make_gig(tmp_path, view, **kw):
    from guitarmood.gig_bridge import Gig
    from guitarmood.highway_bridge import Highway
    hwy = Highway(live=None, load=lambda: {}, store=tmp_path / "hw.json")
    card = {"id": view["song"], "title": view["title"], "artist": view["artist"], "tab": view["source"], "seconds": view["to"]}
    sounds = []
    gig = Gig(highway=hwy, store=tmp_path / "gig", view_loader=lambda song, speed: dict(view, speed=speed),
              songs_loader=lambda records, speed: [dict(card)], play_sound=sounds.append, no_rig=True, **kw)
    gig.refresh()
    return gig, hwy, sounds


def run_until(qapp, cond, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end and not cond():
        qapp.processEvents()
        time.sleep(0.01)
    return cond()


def test_a_simulated_whole_song_run_scores_every_judgement_and_keeps_the_record(qapp, tmp_path):
    from fake_live import FakeLive, gig_log
    from guitarmood.highway_bridge import required_ids
    view = synth_view()
    gig, hwy, sounds = make_gig(tmp_path, view)
    gig.setLevel(4)
    req = required_ids(hwy.notes_for, view["tab"], 4, view["grid"] | {"downbeats": view["bars"]})
    feed = FakeLive(gig_log(view, req, speed=1.0, weak_bars=(5, 6), seed=3))
    gig.demo(feed)
    assert gig.state["phase"] == "countin" and gig.current_run() is not None
    assert gig.current_run().now["b"] == view["to"] and gig.current_run().fixed_level
    assert hwy.view["level"] == 4 and hwy.view["required"] == len(req)  # the highway asks for the judge's notes
    assert ["setLevel", 4] in feed.calls
    gig._countTimer.stop()
    gig._go()
    gig._stop_watch()
    gig.finishNow()  # the song's end: the replay sends every judgement, then passEnded
    assert run_until(qapp, lambda: gig.state["phase"] == "done", 3)
    r = gig.state["result"]
    expect = g.score_events(feed.events)
    assert r["score"] == expect.score and r["judged"] == len(req) == len(feed.events)
    assert r["counts"] == {v: sum(e["verdict"] == v for e in feed.events) for v in g.VERDICTS}
    assert r["stars"] == g.stars(r["accuracyExact"])
    assert r["firstRecord"] and not r["newRecord"] and r["hardest"]["first"] in range(5, 9)
    assert gig.current_run() is None and hwy.live is None
    rec = json.loads((tmp_path / "gig/records.json").read_text())
    assert rec["records"]["synth|L4|100|file"]["score"] == expect.score
    assert g.SOUND_STREAK in sounds and g.SOUND_RECORD not in sounds  # a first record isn't a beaten one
    # again, better: NEW RECORD, and its sound, once
    feed2 = FakeLive(gig_log(view, req, speed=1.0, weak_bars=(), seed=4, skill=0.99))
    gig.demo(feed2)
    gig._countTimer.stop()
    gig._go()
    gig._stop_watch()
    gig.finishNow()
    assert run_until(qapp, lambda: gig.state["phase"] == "done", 3)
    r2 = gig.state["result"]
    assert r2["score"] > r["score"] and r2["newRecord"] and r2["recordBefore"] == r["score"]
    assert sounds.count(g.SOUND_RECORD) == 1
    assert gig.state["record"]["score"] == r2["score"]


def test_pause_quit_and_restart_keep_no_record(qapp, tmp_path):
    from fake_live import FakeLive, gig_log
    view = synth_view(40)
    gig, hwy, _ = make_gig(tmp_path, view)
    feed = FakeLive(gig_log(view, None))
    gig.demo(feed)
    gig.pause()
    assert gig.state["phase"] == "paused"
    gig.resume()
    assert gig.state["phase"] == "countin" and gig.state["run"]["count"] == g.COUNT_IN
    gig._countTimer.stop()
    gig._go()
    gig.job("gig:pause")
    assert gig.state["phase"] == "paused"
    gig.job("gig:quit")
    assert gig.state["phase"] == "list" and gig.current_run() is None and not gig.state["result"]
    assert not (tmp_path / "gig/records.json").exists() or not json.loads((tmp_path / "gig/records.json").read_text())["records"]
    gig.setLevel(2)
    gig.cycleSpeed()
    assert gig.state["level"] == 2 and gig.state["speed"] == 90
    assert json.loads((tmp_path / "gig/records.json").read_text())["prefs"] == {"level": 2, "speed": 90}


def test_the_level_is_fixed_and_the_speed_follows_the_owner_while_a_song_plays(qapp, tmp_path):
    from fake_live import FakeLive, gig_log
    view = synth_view(40)
    gig, hwy, _ = make_gig(tmp_path, view)
    gig.setLevel(3)
    gig.demo(FakeLive(gig_log(view, None)))
    gig._countTimer.stop()
    gig._go()
    gig.setLevel(5)
    gig.setSpeed(60)
    gig.nextSong()
    assert gig.state["level"] == 3 and gig.state["speed"] == 60 and gig.state["phase"] == "playing"
    assert gig._run.speed == 0.6 and gig._player.speed == 0.6 and hwy.speed == 0.6  # judge, record and lanes together
    hwy.nudgeSpeed(1)  # the lanes' own + (D116)
    assert gig.state["speed"] == 65 and gig._run.speed == 0.65
    gig.setSpeed(500)
    assert gig.state["speed"] == 120
    gig._stop_watch()
    gig.quit()


def test_the_pedal_hook_is_gigs_only_while_it_has_the_pedal(qapp, tmp_path):
    view = synth_view(20)
    gig, _, _ = make_gig(tmp_path, view)
    assert gig.pedal("play") is None and gig.foot_ctx() is None  # not on screen: LEARN's press
    gig.setShown(True)
    assert gig.pedal("faster") == "GIG: HARDER" and gig.foot_ctx()["phase"] == "list"
    assert gig.pedal("select") is None  # not a pedal switch
    assert run_until(qapp, lambda: gig.state["level"] == 4, 2)  # the job runs on the UI thread


def test_agent_js_recorded_live_pass_scores_through_gig():
    """live-pass.jsonl (D109's real judge output on the bench rig) replayed as a GIG's verdicts: the points
    come from its verdicts alone, and the stars from its own accuracy."""
    from fake_live import from_jsonl
    log = from_jsonl(HERE / "fixtures/live-pass.jsonl")
    for p in log["passes"]:
        t = g.score_events(p["events"])
        r = g.end_result(t, p.get("ended"), None, notes=len(p["events"]))
        assert r["score"] == sum(g.POINTS[e["verdict"]] * g.multiplier(s) for e, s in zip(p["events"], _streaks(p["events"])))
        assert r["stars"] == g.stars(r["accuracyExact"]) >= 1


def _streaks(events):
    s, out = 0, []
    for e in events:
        s = s + 1 if e["verdict"] in g.RIGHT else 0
        out.append(s)
    return out


def test_the_sounds_are_ours_short_and_at_the_cue_level():
    import subprocess
    cues = HERE.parents[1] / "sounds/cues"
    for name, most in ((g.SOUND_STREAK, 0.5), (g.SOUND_RECORD, 1.2)):
        path = cues / f"{name}.flac"
        assert path.is_file(), path
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                                   capture_output=True, text=True).stdout)
        assert 0.1 < dur <= most


def test_a_song_slowed_on_the_way_scores_at_its_slowest(qapp, tmp_path):
    from fake_live import FakeLive, gig_log
    view = synth_view(40)
    gig, hwy, _ = make_gig(tmp_path, view)
    gig.demo(FakeLive(gig_log(view, None)))
    gig._countTimer.stop()
    gig._go()
    gig.setSpeed(70)
    gig.setSpeed(100)
    gig._stop_watch()
    gig._final()
    assert gig.state["result"]["speed"] == 70 and gig.state["speed"] == 100


def test_the_count_in_is_one_file_at_the_songs_tempo(tmp_path):
    name = g.count_in_file(0.5, tmp_path)
    assert name == "gig-count-wood-0-500" and (tmp_path / f"{name}.flac").is_file()
    assert g.count_in_file(0.5, tmp_path) == name  # made once
    assert abs(g.beat_period(synth_view()) - 0.5) < 1e-6


# ---------------------------------------------------------------- the live judge's two GIG slots (D110)
def test_the_live_judge_holds_through_a_pause_and_finishes_the_song_as_one_pass(qapp, monkeypatch, tmp_path, hearing):
    """live.hold(True): the song clock stays where the paused record is (no window closes on it);
    live.finishPass(): every note still open judged at once, then passEnded as a whole pass. On both paths (D112)."""
    import test_live as tl
    tab, _ = tl.make_tab(10, start=0.6)
    tab = [x for x in tab if x["t"] < 2.6]
    lv, pm, cap = tl.bridge_rig(monkeypatch, tmp_path, tab, 0.0, 0.5, 3.0, rigd=hearing)
    got, ended = [], []
    lv.noteJudged.connect(got.append)
    lv.passEnded.connect(ended.append)
    assert not lv.listening
    lv.start()
    try:
        assert lv.listening
        assert run_until(qapp, lambda: lv.running and 0.2 < pm.player.position() < 0.4, 8)
        assert lv._rigd == (hearing is not None)
        pm.player.command("set_property", "pause", True)
        lv.hold(True)
        t0 = lv.songTime
        time.sleep(0.3)
        qapp.processEvents()
        assert abs(lv.songTime - t0) < 0.02  # held
        pm.player.play()
        lv.hold(False)
        assert run_until(qapp, lambda: lv.songTime > t0 + 0.2, 3)
        assert run_until(qapp, lambda: 1.2 < pm.player.position() < 1.6, 4)
        n_before = len(ended)
        lv.finishPass()
        qapp.processEvents()
    finally:
        lv.stop()
        cap.close()
    assert len(ended) == n_before + 1  # finishPass: exactly one passEnded, now
    last = ended[-1]
    mine = [e for e in got if e["pass"] == last["pass"]]
    assert len(mine) == len({e["id"] for e in mine}) == last["judged"]  # one judgement per note
    ahead = {x["id"] for x in tab if x["t"] >= 1.75}  # not reached when the song ended: missed, all of them
    assert ahead and ahead <= {e["id"] for e in mine if e["verdict"] == "miss"}



def test_a_whole_song_on_the_real_live_judge_scores_every_note_on_both_paths(qapp, monkeypatch, tmp_path, hearing):
    """GIG end to end on the real live_bridge.Live (not a replay): the count-in held by hold(True), the song played
    by a ClockPlayer with a synthesised guitar heard through the capture and worker, or through rigd's ears (D112),
    the end found by the watcher, finishPass, and the result. Every note the highway asks for is judged once, in one
    whole pass, and the guitar's notes are hits."""
    import numpy as np
    import live_judge as lj
    import notes
    import test_live as tl
    from guitarmood import live_bridge
    from guitarmood.gig_bridge import ClockPlayer
    view = synth_view(16, start=1.0)
    end = float(view["section"]["end"])
    x = notes.synth(view["tab"], 0.0, end + 1)
    players, lag = [], 0.012

    def factory(v, speed):
        players.append(ClockPlayer(end, speed))
        return players[-1]

    def signal(pos, n):
        out = np.zeros(n, np.float32)
        if not players or players[-1]._t0 is None:  # paused at 0 through the count-in: silence
            return out
        i = int(round((pos - lag) * lj.SR))
        a0, z0 = max(0, i), min(len(x), i + n)
        if z0 > a0:
            out[a0 - i:z0 - i] = x[a0:z0]
        return out

    class Pos:  # the capture follows whichever player the run made
        def position(self):
            return players[-1].position() or 0.0 if players else 0.0
    cap = tl.FakeCapture(Pos(), signal)
    monkeypatch.setattr(live_bridge.notes, "section_notes", lambda s, lead=0.0, part="all": {"notes": view["tab"]})
    monkeypatch.setattr(live_bridge.pc, "Capture", lambda *a, **k: cap)  # GigRun has no capture: the bridge opens one
    gig_box = []
    lv = live_bridge.Live(practice=lambda: gig_box[0].current_run() if gig_box else None, round_trip=lambda: 35.0,
                          spawn=tl.ThreadWorker, state_path=tmp_path / "live-state.json",
                          ears=(lambda: hearing.path) if hearing else None)
    lv._saved["latency_s_per_speed"] = -lag + 512 / lj.SR + 0.010
    if hearing is not None:
        cap.listen(hearing.tap)
        lv._saved["latency_s_per_speed"] -= live_bridge.capture_s() - live_bridge.capture_s(rigd=True)
    gig, hwy, _ = make_gig(tmp_path, view, live=lv, player_factory=factory)
    gig_box.append(gig)
    gig.setLevel(4)
    got, ended, rigd_seen = [], [], []
    lv.noteJudged.connect(got.append)
    lv.passEnded.connect(ended.append)
    lv.start()  # no_rig: GIG leaves live mode to its owner
    try:
        gig.start()
        assert run_until(qapp, lambda: gig.state["phase"] == "countin", 5)
        assert run_until(qapp, lambda: lv.running, 5)  # the judge is on the run, held at 0 through the count-in
        rigd_seen.append(lv._rigd)
        gig._countTimer.stop()
        gig._go()
        assert run_until(qapp, lambda: gig.state["phase"] == "done", end + 10)
    finally:
        lv.stop()
        cap.close()
    assert rigd_seen == [hearing is not None]
    r = gig.state["result"]
    whole = [p for p in ended if not p["partial"]]
    assert len(whole) == 1 and len(ended) == 1  # the song is one pass, ended by finishPass
    mine = [e for e in got if e["pass"] == whole[0]["pass"]]
    assert len(mine) == len({e["id"] for e in mine}) == whole[0]["judged"] == r["judged"] > 0
    assert r["counts"]["hit"] >= 0.8 * r["judged"], r["counts"]
    assert r["score"] > 0 and r["firstRecord"]


def test_the_song_list_shows_the_mini_games_and_opens_their_one_page():
    """D110 × D111: GIG's song list carries the mini-games as their own cards (MiniGameCard, games.state.games); a card
    opens the one mini-games page on that game (Main.qml), so there is one place a game starts from."""
    qml = Path(__file__).resolve().parents[1] / "src/guitarmood/qml"
    view = (qml / "GigView.qml").read_text()
    assert "MiniGameCard" in view and "games.state.games" in view and "mgRep.count" in view
    main = (qml / "Main.qml").read_text()
    assert 'function onMinigamePicked(id) { if (typeof games !== "undefined" && games) games.pick(id); win.open("games") }' in main
    assert "win.gamesRound" in main and '(win.mode === "gig" && win.page === "")' in main  # GIG's strip is compact too


# ---------------------------------------------------------------- D115: the frets fit the rig's pitch shift; a real tab from GIG
def test_the_frets_fit_the_rigs_pitch_shift():
    import notes
    import tabs
    c_std, e_std = (60, 55, 51, 46, 41, 36), tabs.STANDARD
    plan = tabs.as_recorded(c_std)
    assert plan["shift"] == -4
    assert notes.fitting_mode(plan, -4) == "recorded" and notes.fitting_mode(plan, 0) == "mine"
    assert notes.fitting_mode(plan, -2) is None and notes.fitting_mode(plan, None) is None
    assert notes.fitting_mode(tabs.as_recorded(e_std), 0) == "mine" and notes.fitting_mode(tabs.as_recorded(e_std), -4) is None


def test_a_real_tab_keeps_the_records_shapes_at_any_tuning(monkeypatch):
    """As I Am at TUNING 0 came up fingered on B E A D G B E (D124): only a guessed tab bends to the rig's shift."""
    from guitarmood import gig
    notes, practice, studio, tabs = gig._repo()
    asked = []
    monkeypatch.setattr(tabs, "song_tuning", lambda song, tab=None: {"strings": [60, 55, 51, 46, 41, 36], "name": "C standard"})
    monkeypatch.setattr(notes, "section_notes", lambda section, **k: asked.append(section.get("tab_mode")))
    monkeypatch.setattr(gig, "song_sound", lambda song: {})
    monkeypatch.setattr(studio, "record_path", lambda song: Path("/nowhere/no-such-song.mp3"))
    for real, want in ((None, ["mine", "recorded"]), ({"bars": []}, [None, None])):
        asked.clear()
        monkeypatch.setattr(tabs, "load", lambda song, t=real: t)
        for st in (0, -4):
            gig.song_view("no-such-song", shift=st)
        assert asked == want


def test_gig_reads_the_shift_when_a_song_starts(qapp, tmp_path, monkeypatch):
    from guitarmood import gig_bridge
    from guitarmood.gig_bridge import Gig
    seen, st = [], [0]
    monkeypatch.setattr(gig_bridge.g, "song_view", lambda song, speed, shift=None: seen.append(shift) or {"tab": []})
    gig = Gig(store=tmp_path / "gig", songs_loader=lambda r, s: [], no_rig=True, shift=lambda: st[0])
    gig.view_loader("x", 1.0)
    st[0] = -4
    gig.view_loader("x", 1.0)
    assert seen == [0, -4]


def test_a_real_tab_goes_in_from_gig_and_asks_which_track(qapp, tmp_path, monkeypatch):
    import history
    monkeypatch.setattr(history, "record", lambda *a, **k: None)
    calls = []

    def tool(*args):
        calls.append(args)
        if args[0] == "tracks":
            return {"title": "Riff", "pick": 1, "tracks": [{"index": 0, "name": "Bass", "notes": 9, "tuning_name": "C standard"},
                                                           {"index": 1, "name": "Guitar", "notes": 40, "tuning_name": "C standard"},
                                                           {"index": 2, "name": "Empty", "notes": 0, "tuning_name": "E standard"}]}
        return {"track_name": "Guitar", "track": 1, "tuning": "C standard", "played": 16}
    gig, _, _ = make_gig(tmp_path, synth_view(source="auto"), tab_tool=tool)
    gig.importTab(str(tmp_path / "song.pdf"))
    assert not calls and "isn't a Guitar Pro" in gig.state["status"]
    gig.importTab("file:///tmp/My%20Riff.gp5")
    assert run_until(qapp, lambda: gig.state["picker"], 5)
    assert [t["name"] for t in gig.state["picker"]["tracks"]] == ["Bass", "Guitar"] and gig.state["picker"]["pick"] == 1
    gig.chooseTrack(1)
    assert run_until(qapp, lambda: "Real tab in" in gig.state["status"], 5)
    assert calls == [("tracks", "/tmp/My Riff.gp5"), ("import", "synth", "/tmp/My Riff.gp5", "--track", "1")]
    assert not gig.state["picker"] and not gig.state["tabBusy"]


def test_a_songs_picture_is_its_own_or_its_artists_album_never_another_bands(monkeypatch, tmp_path):
    from guitarmood import covers
    art = tmp_path / "own.jpg"
    monkeypatch.setattr(covers, "song_cover", lambda rec: art if rec == "own.flac" else None)
    monkeypatch.setattr(covers, "albums", lambda: {"lead": {"artist": "The Band"}})
    monkeypatch.setattr(covers, "uri_for", lambda preset: f"file:///{preset}.jpg")
    assert g._cover("own.flac", None) == art.as_uri()
    assert g._cover("x.flac", {"preset": "lead", "artist": "the band"}) == "file:///lead.jpg"
    assert g._cover("x.flac", {"preset": "lead", "artist": "Somebody Else"}) == ""  # a poster is drawn instead
    assert g._cover("x.flac", None) == ""
