"""DONE FOR TODAY, mock takes, practice guards and the tab's legibility (experiments D104). Synthetic logs,
fake rigs, a temp queue; nothing plays aloud and no rig starts."""

import json
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from PySide6.QtCore import QCoreApplication

from guitarmood import session as sess
from test_practice import make, section  # noqa: F401 - section is a fixture
from guitarmood.board import qr  # noqa: F401 - puts the rig repo on sys.path

import plan as plans  # noqa: E402
import practice  # noqa: E402
import progress  # noqa: E402
import render  # noqa: E402
import studio  # noqa: E402

TODAY = date(2026, 12, 10)
SECS = [{"id": "solo", "name": "Solo", "seconds": 47.0}, {"id": "riff", "name": "Riff", "seconds": 40.0}]


def row(section, t, speed=1.0, score=50.0, clean=False, loop=None, seconds=50.0, take=None):
    """A pass as progress.passes() gives it."""
    return {"t": t, "day": t[:10], "section": section, "name": section.title(), "key": f"k|{section}", "speed": speed,
            "loop": tuple(loop) if loop else None, "seconds": seconds, "score": score, "clean": clean, "timing": 0.7,
            "pitch": 0.6, "rule": 3, "rescored": False, "best": "", "current": True, "take": take}


def day(d, hh=20, mm=0):
    return datetime.combine(d, datetime.min.time()).replace(hour=hh, minute=mm).isoformat(timespec="seconds")


# ---------------------------------------------------------------- mock takes
def test_the_plan_s_take_step_is_a_mock_take_under_the_take_rule():
    ps = [row("solo", day(TODAY - timedelta(days=1), 20, i), speed=0.9, score=80, clean=True) for i in range(6)]
    p = plans.build(TODAY, SECS, ps, current="solo")
    perform = [s for s in p["steps"] if s["kind"] == "perform"]
    assert perform and perform[0]["title"] == "MOCK TAKE" and perform[0]["mock"] is True
    assert "take" in perform[0]["why"].lower()
    assert p["guards"] == []  # played yesterday, a steady load: nothing to say


def test_the_camera_gap_compares_takes_with_practice_at_the_same_speed():
    d = TODAY.isoformat()
    ps = [row("solo", f"{d}T20:0{i}:00", speed=0.9, score=s) for i, s in enumerate([80, 82, 84, 86])]
    ps += [row("solo", f"{d}T20:30:00", speed=0.9, score=72, take="mock"),
           row("solo", f"{d}T20:31:00", speed=0.9, score=72, take="mock"),
           row("solo", f"{d}T20:40:00", speed=1.0, score=60, take="film"),  # the day's takes: at their usual speed
           row("solo", "2026-12-11T20:00:00", speed=1.0, score=60, take="film")]  # nothing practiced at 100 %: left out
    g = progress.take_gap(ps)
    assert len(g) == 1 and g[0]["day"] == d and g[0]["speed"] == 0.9
    assert g[0]["take"] == 72 and g[0]["practice"] == 83 and g[0]["gap"] == 11 and g[0]["kinds"] == ["mock"]
    s = progress.section_summary(ps)
    assert s["takes"] == 4 and s["gap"][-1]["gap"] == 11


def test_a_logged_take_is_tagged_and_read_back(tmp_path):
    log = tmp_path / "practice-log.jsonl"
    base = {"key": "k|solo", "section": "solo", "name": "Solo", "speed": 1.0, "seconds": 40.0, "score": 70.0,
            "clean": False, "rule": progress.RULE, "timing": 0.7, "pitch": 0.6}
    log.write_text("".join(json.dumps({**base, "t": f"2026-12-10T20:0{i}:00", **({"take": k} if k else {})}) + "\n"
                           for i, k in enumerate([None, "mock", "film"])))
    assert [p["take"] or None for p in progress.passes(log)] == [None, "mock", "film"]


def test_practice_scores_the_plan_s_mock_take_once_and_logs_it_as_a_take(section):
    notes = []
    p = make(section, notify=notes.append)
    sec = practice.load_section(section)
    now = {"key": practice.section_key(sec), "section": sec, "a": sec["cue"], "first": sec["cue"], "b": sec["end"],
           "loop": None}
    seen = []
    p.scorer = object()
    p._score = lambda now, t0, t1, speed, take=None: (seen.append(take), p._scoring.release())
    p._mock = now["key"]  # _plan_setup on a MOCK TAKE step
    p._pass_heard(now, 0.0, 40.0, 1.0)
    p._pass_heard(now, 40.0, 80.0, 1.0)
    for _ in range(100):
        if len(seen) == 2:
            break
        time.sleep(0.01)
    assert seen == ["mock", None] and p._mock is None  # one attempt, then practice as usual
    r = {"score": 72, "clean": False, "expected": 10, "hit": 9, "missed": 1, "extra": 0, "timing": {"within_25ms": 0.8},
         "pitch_ok": 0.8, "bars": [], "rule": progress.RULE, "seconds": 40.0}
    p._passed(now, 1.0, r, take="mock")
    logged = json.loads(section.with_name("practice-log.jsonl").read_text().splitlines()[-1])
    assert logged["take"] == "mock" and "Mock take · 72" in notes[-1]
    assert 'take="film"' in (Path(plans.__file__).parent / "filming.py").read_text()  # FILM IT's Takes, the same way
    p.close()


# ---------------------------------------------------------------- practice guards
def test_three_days_off_brings_a_skippable_ease_in_first():
    ps = [row("solo", day(TODAY - timedelta(days=4), 20, i), speed=0.9, score=80, clean=True) for i in range(6)]
    assert plans.days_off(ps, TODAY) == 4
    p = plans.build(TODAY, SECS, ps, current="solo")
    assert p["steps"][0]["kind"] == "easein" and p["steps"][0]["optional"]
    assert p["steps"][0]["speed"] < p["steps"][1]["speed"]
    assert [g["kind"] for g in p["guards"]] == ["rest"]
    # two days off: no ease-in; played today already: none either
    ps2 = [dict(r, t=day(TODAY - timedelta(days=2), 20, i), day=(TODAY - timedelta(days=2)).isoformat())
           for i, r in enumerate(ps)]
    assert "easein" not in [s["kind"] for s in plans.build(TODAY, SECS, ps2, current="solo")["steps"]]
    assert plans.days_off(ps + [row("solo", day(TODAY, 9))], TODAY) == 0


def test_a_jump_in_practice_minutes_warns_gently():
    ps = []
    for back in range(28, 7, -1):  # three steady weeks: 20 min every other day
        if back % 2 == 0:
            ps.append(row("solo", day(TODAY - timedelta(days=back)), seconds=20 * 60))
    for back in range(6, 0, -1):  # then a week of an hour a day
        ps.append(row("solo", day(TODAY - timedelta(days=back)), seconds=60 * 60))
    ps.append(row("solo", day(TODAY), seconds=60 * 60))
    g = plans.load_guard(ps, TODAY)
    assert g["warn"] and g["week"]["warn"] and g["week"]["ratio"] >= plans.LOAD_RATIO
    lines = plans.guard_lines(ps, TODAY)
    kinds = [x["kind"] for x in lines]
    assert "load" in kinds and all(x["tone"] in ("warn", "info") for x in lines)
    # steady practice: no warning
    calm = [row("solo", day(TODAY - timedelta(days=b)), seconds=20 * 60) for b in range(28, -1, -1)]
    assert not plans.load_guard(calm, TODAY)["warn"] and plans.guard_lines(calm, TODAY) == []
    # a long day against short usual days
    long_day = calm[:-1] + [row("solo", day(TODAY), seconds=70 * 60)]
    assert [x["kind"] for x in plans.guard_lines(long_day, TODAY)] == ["day"]


def test_too_little_history_never_warns():
    ps = [row("solo", day(TODAY - timedelta(days=2)), seconds=10 * 60), row("solo", day(TODAY), seconds=120 * 60)]
    g = plans.load_guard(ps, TODAY)
    assert g == {"week": None, "day": None, "warn": False}


# ---------------------------------------------------------------- the gesture and the recap
def test_three_tuner_taps_within_two_seconds_and_no_fewer():
    g = sess.Gesture()
    assert not g.tap(0.0) and not g.tap(1.0) and g.tap(1.9)
    assert not g.tap(10.0) and not g.tap(11.0) and not g.tap(12.5)  # 2.5 s from the first: the window moved on
    assert g.tap(13.0)


def test_a_burst_faster_than_a_foot_never_arms():
    """The FCB fixture log replayed by `cat` (AGENTS.md's offscreen snapshot) lands every tuner toggle in
    microseconds: that must not put DONE FOR TODAY over the board."""
    g = sess.Gesture()
    assert not any(g.tap(5.0 + i * 1e-5) for i in range(12))
    assert not g.tap(5.05) and not g.tap(5.3) and g.tap(5.6)  # real taps after it still count


class _Studio:
    @staticmethod
    def song(i):
        return {"title": {"s1": "Pull Me Under"}[i]}


def test_jobs_view_shows_active_and_recently_finished_jobs():
    jobs = [{"id": "s1", "kind": "backing", "state": "running", "progress": 0.5},
            {"id": "render--x--1", "kind": "render", "name": "Solo · 1", "state": "done", "finished": 200.0},
            {"id": "render--y--1", "kind": "render", "name": "Old", "state": "done", "finished": 50.0},
            {"id": "gone", "kind": "backing", "state": "failed", "finished": 150.0, "error": "no stems"}]
    v = sess.jobs_view(jobs, 100.0, _Studio)
    assert [j["name"] for j in v["jobs"]] == ["Backing: Pull Me Under", "Short: Solo", "Backing: gone"]
    assert v["active"] == 1 and v["progress"] == pytest.approx((0.5 + 1 + 1) / 3, abs=1e-3)
    assert sess.jobs_view([], 0, _Studio) == {"jobs": [], "active": 0, "progress": 1.0}


def test_the_recap_counts_today_and_lists_shorts_to_upload(tmp_path):
    log = tmp_path / "practice-log.jsonl"
    d = date.today()
    y = d - timedelta(days=1)
    base = {"key": "k|solo", "section": "solo", "name": "Solo", "seconds": 60.0, "rule": progress.RULE,
            "timing": 0.7, "pitch": 0.6}
    lines = [{**base, "t": f"{y}T20:00:00", "speed": 0.8, "score": 85.0, "clean": True}]
    lines += [{**base, "t": f"{d}T09:0{i}:00", "speed": sp, "score": sc, "clean": cl}
              for i, (sp, sc, cl) in enumerate([(0.85, 80.0, True), (0.9, 86.0, True), (0.9, 70.0, False)])]
    lines.append({**base, "t": f"{d}T09:30:00", "speed": 0.9, "score": 75.0, "clean": False, "take": "mock"})
    log.write_text("".join(json.dumps(x) + "\n" for x in lines))
    keep = tmp_path / "solo-take"
    keep.mkdir()
    up = tmp_path / "up-take"
    up.mkdir()
    (up / "youtube.json").write_text("{}")
    takes = [{"dir": str(keep), "name": "Solo", "take": 2, "keeper": True, "short": "short.mp4", "recorded": f"{d}T09:40"},
             {"dir": str(up), "name": "Up", "take": 1, "keeper": True, "short": "short.mp4", "recorded": f"{d}T09:41"},
             {"dir": str(tmp_path / "x"), "name": "Unrendered", "take": 1, "keeper": True, "short": ""}]
    r = sess.recap(log, d, takes, {"main_name": "Solo", "minutes": 20, "steps": [
        {"title": "WARM-UP", "what": "", "optional": False}]}, None)
    assert r["passes"] == 4 and r["clean"] == 2 and r["minutes"] == 4.0 and r["takes"] == 1
    assert r["gains"][0]["from"] == "80 %" and r["gains"][0]["to"] == "90 %"
    assert r["gap"] and r["gap"][0]["gap"] > 0  # the mock take scored under the practice at 90 %
    assert [x["name"] for x in r["ready"]] == ["Solo"] and r["ready"][0]["asks"]  # not checked: UPLOAD asks first
    assert r["kept"] == 2 and r["tomorrow"]["main"] == "Solo"
    assert r["head"].startswith("4 min played · 4 passes · 2 clean")


# ---------------------------------------------------------------- the bridge's phases
@pytest.fixture
def qapp():
    return QCoreApplication.instance() or QCoreApplication([])


def spin(qapp, until, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        qapp.processEvents()
        if until():
            return True
        time.sleep(0.01)
    return False


def test_done_stops_the_rig_finishes_the_queue_and_shows_the_recap(qapp, tmp_path, monkeypatch):
    from guitarmood import session_bridge as sb
    jobs = tmp_path / "jobs.json"
    jobs.write_text(json.dumps([{"id": "render--a--1", "kind": "render", "name": "Solo · 1", "state": "running",
                                 "progress": 0.3}]))
    monkeypatch.setenv("GUITARMOOD_SESSION_JOBS", str(jobs))
    monkeypatch.setattr(sb, "POLL_MS", 50)
    monkeypatch.setattr(sb.studio, "wake", lambda: None)
    calls = []
    s = sb.Session(stop_rig=lambda: calls.append("stop"), start_rig=lambda press: calls.append(("start", press)),
                   before_stop=lambda: calls.append("before"), engine_status=lambda: {"engine": "live"}, no_rig=True,
                   log_path=tmp_path / "practice-log.jsonl")
    s.refreshRecap = lambda: s._recapped.emit({"head": "No scored pass today"})
    s.done("button")
    assert s.state["phase"] == "stopping" and calls[0] == "before"
    assert spin(qapp, lambda: s.state["phase"] == "finishing")
    assert calls == ["before", "stop"] and s.state["active"] == 1 and s.state["finished_s"] is None
    jobs.write_text(json.dumps([{"id": "render--a--1", "kind": "render", "name": "Solo · 1", "state": "done",
                                 "progress": 1.0, "finished": time.time()}]))
    assert spin(qapp, lambda: s.state["phase"] == "recap")
    assert s.state["finished_s"] is not None and s.state["recap"]["head"] == "No scored pass today"
    s.done("button")  # done again from the recap: nothing new
    assert s.state["phase"] == "recap"
    s.playAgain()
    assert s.state["phase"] == "starting" and calls[-1] == ("start", None)
    s.engine_changed()
    assert s.state["phase"] == "idle"
    s.shutdown()


def test_the_pedal_gesture_arms_a_countdown_that_any_press_cancels(qapp, monkeypatch):
    from guitarmood import session_bridge as sb
    s = sb.Session(stop_rig=lambda: None, start_rig=lambda press: None, no_rig=True)
    assert not s.tuner_tapped(0.0) and s.state["phase"] == "idle"
    s.tuner_tapped(0.5)
    s.tuner_tapped(1.0)
    assert s.state["phase"] == "arming" and s.state["countdown"] == sess.ARM_S
    s.pressed()
    assert s.state["phase"] == "idle"
    s.shutdown()


# ---------------------------------------------------------------- the worker wakes, the engine comes back
def test_nap_returns_early_on_wake(tmp_path, monkeypatch):
    monkeypatch.setattr(studio, "queue_dir", lambda: tmp_path)
    t0 = time.monotonic()
    assert studio.nap(0.3, step=0.05) is False and time.monotonic() - t0 >= 0.29
    import threading
    threading.Timer(0.1, studio.wake).start()
    t0 = time.monotonic()
    assert studio.nap(5.0, step=0.05) is True and time.monotonic() - t0 < 1.0


def test_the_engine_stops_once_and_comes_back(tmp_path):
    from guitarmood.engine import Engine
    seen = []
    e = Engine(seen.append, lambda ev: None, lambda *a: None, no_rig=True, source="cat /dev/null")
    assert e.restart() is False  # not stopped: nothing to bring back
    e.stop()
    assert e.down
    e.stop()  # the window closing after "done for today": nothing more
    assert e.restart() is True and not e.down
    assert seen[-2]["engine"] == "demo" and "rigRestarted" in seen[-1]


# ---------------------------------------------------------------- the tab: fewer strings, bigger digits
def test_the_tab_draws_only_the_strings_a_riff_uses():
    assert render.tab_strings([{"string": 5}, {"string": 6}]) == [4, 5, 6, 7]
    assert render.tab_strings([{"string": 1}]) == [1, 2, 3, 4]
    assert render.tab_strings([{"string": 1}, {"string": 7}]) == list(range(1, 8))
    assert render.tab_strings([]) == list(range(1, 8))
    lay4 = render.tab_layout(strings=[4, 5, 6, 7])
    lay7 = render.tab_layout()
    assert len(lay4["rows"]) == 4 and len(lay7["rows"]) == 7
    assert lay4["font"] >= 90 and lay4["y0"] > lay7["y0"]  # same digits, a shorter strip
    sx0, sy0, sx1, sy1 = 48, 288, 1080 - 192, 1920 - 480
    for lay in (lay4, lay7):
        assert sx0 <= lay["x0"] and lay["x1"] <= sx1 and sy0 <= lay["y0"] and lay["y1"] <= sy1


def test_the_tab_scrolls_about_a_bar_and_a_quarter():
    lay = render.tab_layout(strings=[4, 5, 6, 7])
    notes = [{"t": i * 0.5, "string": 5 + i % 2, "fret": 7} for i in range(16)]
    pps = render.tab_speed(notes, lay, bar_s=2.0)
    shown = (lay["x1"] - lay["x_now"]) / pps
    assert render.TAB_PPS[0] <= pps <= render.TAB_PPS[1]
    assert shown == pytest.approx(render.TAB_BARS * 2.0 * (lay["x1"] - lay["x_now"]) / (lay["x1"] - lay["x0"]), rel=0.6)
