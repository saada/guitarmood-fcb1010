"""PROGRESS (progress.py, progress_bridge.py; experiments D72): the pass log read as days, streaks,
trends and personal bests, compared only under one score rule; old-rule passes scored again from their
kept DI; the personal-best moment in Practice; the bridge as QML sees it. All in tmp folders."""

import ast
import json
import threading
import time
from datetime import date
from pathlib import Path

import pytest
from test_practice import make, section  # noqa: F401 - section is a fixture

from guitarmood.board import qr  # noqa: F401 - puts the rig repo on sys.path

import practice  # noqa: E402
import progress  # noqa: E402

REPO = Path(practice.__file__).resolve().parent
KEY = "/r/song.mp3|464.800|516.600"


def line(t, speed=1.0, score=50.0, clean=False, rule=progress.RULE, section="s1", name="Unison", loop=None,
         within=0.7, pitch=0.6, seconds=None, key=KEY):
    e = {"t": t, "section": section, "name": name, "key": key, "speed": speed, "loop": loop, "score": score,
         "clean": clean, "expected": 340, "hit": 300, "extra": 10, "timing": {"within_25ms": within}, "pitch_ok": pitch}
    if rule is not None:
        e["rule"] = rule
    if seconds is not None:
        e["seconds"] = seconds
    return e


def write(path, rows, mode="w"):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open(mode) as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    return path


@pytest.fixture
def log(tmp_path):
    return tmp_path / "shorts" / "practice-log.jsonl"


# ---------------------------------------------------------------- the rule version
def test_progress_compares_under_the_scorers_rule():
    tree = ast.parse((REPO / "coach.py").read_text())
    rule = next(n.value.value for n in tree.body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "RULE")
    assert rule == progress.RULE, "bump progress.RULE with coach.RULE"
    assert '"rule": RULE' in (REPO / "coach.py").read_text(), "every score says its rule"


# ---------------------------------------------------------------- reading
def test_the_log_is_read_incrementally_and_a_half_written_line_waits(log):
    r = progress.JsonLines(write(log, [line("2026-12-01T10:00:00"), line("2026-12-01T10:01:00")]))
    assert len(r.read()) == 2 and r.version == 1
    v, pos = r.version, r._pos
    assert r.read() is r.rows and r.version == v  # unchanged: a stat, nothing read
    with log.open("a") as f:
        f.write(json.dumps(line("2026-12-01T10:02:00")) + "\n" + '{"t": "2026-12-01T10:0')  # a line being written
    assert len(r.read()) == 3 and r._pos > pos
    with log.open("a") as f:
        f.write('3:00", "score": 1}\nnot json\n')
    assert [e["t"] for e in r.read()][-1] == "2026-12-01T10:03:00" and len(r.rows) == 4
    tmp = log.with_suffix(".tmp")  # replaced (a new file): read from the top
    write(tmp, [line("2026-12-02T09:00:00")])
    tmp.replace(log)
    assert [e["t"] for e in r.read()] == ["2026-12-02T09:00:00"]
    log.unlink()
    assert r.read() == []


def test_a_new_pass_converts_only_itself_and_a_rescore_redoes_the_merge(log):
    write(log, [line("2026-12-09T10:00:00", rule=None), line("2026-12-09T10:01:00")])
    a = progress.passes(log)
    assert progress.passes(log) is a
    write(log, [line("2026-12-10T10:00:00", score=70.0)], mode="a")
    b = progress.passes(log)
    assert len(b) == 3 and b[0] is a[0] and b[2]["score"] == 70.0, "the old passes kept, the new one added"
    write(progress.rescore_path(log), [{"t": "2026-12-09T10:00:00", "key": KEY, "for": progress.RULE,
                                       "rule": progress.RULE, "score": 66.0}])
    c = progress.passes(log)
    assert (c[0]["score"], c[0]["rescored"], c[0]["current"]) == (66.0, True, True) and len(c) == 3


def test_an_old_line_gets_its_length_from_its_section_or_bars():
    assert progress.seconds_of({"key": KEY, "speed": 0.8}) == pytest.approx(51.8 / 0.8)
    assert progress.seconds_of({"key": KEY, "speed": 1.0, "seconds": 47.5}) == 47.5
    bars = [{"start": 10.0, "end": 12.0}, {"start": 12.0, "end": 14.0}]
    assert progress.seconds_of({"key": KEY, "speed": 0.5, "loop": [3, 4], "bars": bars}) == pytest.approx(12.0)  # + a bar of run-in
    assert progress.seconds_of({}) == 0.0


# ---------------------------------------------------------------- days and streaks
def test_days_are_local_and_a_session_over_midnight_counts_twice(log):
    write(log, [line("2026-12-08T23:58:00", seconds=60), line("2026-12-09T00:01:00", seconds=120),
                line("2026-12-09T20:00:00", seconds=30), line("2026-12-10T19:00:00", seconds=90)])
    s = progress.summary(progress.passes(log), today=date(2026, 12, 10), days=7)
    mins = {d["day"]: d["minutes"] for d in s["days"]}
    assert mins["2026-12-08"] == 1.0 and mins["2026-12-09"] == 2.5 and mins["2026-12-10"] == 1.5
    assert [d["day"] for d in s["days"]][-1] == "2026-12-10" and len(s["days"]) == 7
    assert (s["streak"], s["longest"], s["today"]) == (3, 3, True)
    assert s["totals"]["days"] == 3 and s["totals"]["passes"] == 4 and s["totals"]["week_minutes"] == 5.0


def test_a_streak_lives_until_a_whole_day_is_missed():
    days = ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04", "2026-12-07", "2026-12-08"]
    assert progress.streaks(days, date(2026, 12, 8)) == (2, 4)
    assert progress.streaks(days, date(2026, 12, 9)) == (2, 4), "not played yet today: yesterday's streak stands"
    assert progress.streaks(days, date(2026, 12, 10)) == (0, 4)
    assert progress.streaks([], date(2026, 12, 10)) == (0, 0)


# ---------------------------------------------------------------- trends and bests
def test_a_day_is_the_median_at_its_most_played_speed(log):
    write(log, [line("2026-12-09T20:00:00", speed=0.8, score=40), line("2026-12-09T20:01:00", speed=0.8, score=50),
                line("2026-12-09T20:02:00", speed=0.8, score=90), line("2026-12-09T20:03:00", speed=1.0, score=20),
                # a tie between speeds goes to the faster one
                line("2026-12-10T20:00:00", speed=0.9, score=60), line("2026-12-10T20:01:00", speed=1.0, score=55),
                # bar loops and old-rule passes stay out of the trend
                line("2026-12-10T20:02:00", speed=1.0, score=99, loop=[1, 2]),
                line("2026-12-10T20:03:00", speed=1.0, score=5, rule=None)])
    (sec,) = progress.summary(progress.passes(log), today=date(2026, 12, 10))["sections"]
    assert [(p["day"], p["speed"], p["score"], p["n"], p["all"]) for p in sec["trend"]] == [
        ("2026-12-09", 0.8, 50, 3, 4), ("2026-12-10", 1.0, 55, 1, 2)]
    assert sec["trend"][0]["timing"] == 70 and sec["trend"][0]["pitch"] == 60
    assert (sec["passes"], sec["old"], sec["loops"]) == (8, 1, 1)
    assert sec["change"] == "", "different speeds on the first and last day: no change claimed"


def test_bests_count_only_passes_under_todays_rule(log):
    write(log, [line("2026-12-08T20:00:00", speed=1.0, score=95, clean=True, rule=None),  # old rule: not a best
                line("2026-12-08T20:01:00", speed=0.9, score=80, clean=True, rule=2),
                line("2026-12-09T20:00:00", speed=0.8, score=60, clean=True),
                line("2026-12-10T20:00:00", speed=0.85, score=70, clean=True),
                line("2026-12-10T20:01:00", speed=0.85, score=72, clean=False),
                line("2026-12-10T20:02:00", speed=0.95, score=50, clean=True, loop=[0, 1])])  # a loop isn't the Section
    (sec,) = progress.summary(progress.passes(log), today=date(2026, 12, 10))["sections"]
    assert sec["best_clean"] == {"speed": 0.85, "pct": "85 %", "day": "2026-12-10", "when": "Dec 10"}
    assert (sec["best_score"]["score"], sec["best_score"]["pct"]) == (72, "85 %")
    assert sec["old"] == 2


def test_a_new_best_is_named_only_against_the_same_rule_and_scope(log):
    write(log, [line("2026-12-09T20:00:00", speed=0.8, score=60, clean=True),
                line("2026-12-09T20:01:00", speed=0.85, score=58),
                line("2026-12-09T20:02:00", speed=1.0, score=99, clean=True, rule=None)])
    before = progress.passes(log)

    def news(**kw):
        e = line("2026-12-10T20:00:00", **kw)
        return progress.best_news(before, e)
    assert news(speed=0.85, score=61, clean=True) == "New best: clean at 85 %"
    assert news(speed=0.8, score=61, clean=True) == "New best at 80 %: 61 (was 60)"
    assert news(speed=0.8, score=59, clean=True) == ""
    assert news(speed=0.85, score=62) == "New best at 85 %: 62 (was 58)"
    assert news(speed=0.9, score=62) == "", "nothing at 90 % before: no best to beat"
    assert news(speed=1.0, score=70, clean=True) == "New best: clean at 100 %", "the old-rule 99 doesn't count"
    assert news(speed=0.85, score=62, rule=None) == "", "a score with no rule claims nothing"
    assert news(speed=0.85, score=99, rule=2) == "", "nothing before under rule 2"
    assert news(speed=0.7, score=30, clean=True, loop=[2, 3]) == "New best: clean at 70 % · bars 3–4"
    assert news(speed=0.85, score=62, section="s2") == ""


# ---------------------------------------------------------------- old-rule passes, scored again
def lib_section(shorts, sid="s1", name="Unison"):
    p = shorts / "sections" / f"{sid}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"name": name, "record": "/r/song.mp3", "cue": 464.8, "first_note": 470.6, "end": 516.6}))


def wav(shorts, stamp, name="unison"):
    p = shorts / "passes" / name / f"{stamp}.wav"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"RIFF")
    return p


def test_old_passes_are_matched_to_their_kept_di_and_scored_again(log):
    shorts = log.parent
    lib_section(shorts)
    write(log, [line("2026-12-10T19:55:32", score=23.1, rule=None),  # its DI is gone (pruned)
                line("2026-12-10T20:01:10", score=22.8, rule=None),
                line("2026-12-10T20:02:32", score=44.7, rule=None, speed=0.9),
                line("2026-12-10T20:03:24", score=50.0)])  # already under today's rule
    for stamp in ("20261210-200108", "20261210-200230", "20261210-200322", "20261210-201500"):
        wav(shorts, stamp)
    todo = progress.pending(log)
    assert [(e["t"], w.name) for e, w in todo] == [("2026-12-10T20:01:10", "20261210-200108.wav"),
                                                   ("2026-12-10T20:02:32", "20261210-200230.wav")]
    calls = []

    def scorer(w, s, speed, hint_ms=None):
        calls.append((w.name, s["cue"], s["first_note"], s["end"], speed, hint_ms))
        return {"rule": progress.RULE, "score": 60.0 + len(calls), "clean": False, "hit": 300, "expected": 340,
                "timing": {"within_25ms": 0.7}, "pitch_ok": 0.7, "latency_ms": -240.0}
    assert progress.rescore(log, scorer) == 2
    assert calls == [("20261210-200108.wav", 464.8, 470.6, 516.6, 1.0, None),
                     ("20261210-200230.wav", 464.8, 470.6, 516.6, 0.9, -240.0)]  # Practice's latency hint (D63)
    ps = progress.passes(log)
    assert [(p["score"], p["current"], p["rescored"]) for p in ps] == [
        (23.1, False, False), (61.0, True, True), (62.0, True, True), (50.0, True, False)]
    assert progress.pending(log) == [] and progress.rescore(log, scorer) == 0 and len(calls) == 2
    assert log.read_text().count("\n") == 4 and '"rule"' not in log.read_text().splitlines()[0], "the log isn't rewritten"


def test_rescoring_stops_while_busy_and_notes_what_it_cant_score(log):
    shorts = log.parent
    lib_section(shorts)
    write(log, [line("2026-12-10T20:01:10", rule=None), line("2026-12-10T20:02:32", rule=None, section="gone", name="Gone"),
                line("2026-12-10T20:03:24", rule=None)])
    wav(shorts, "20261210-200108")
    wav(shorts, "20261210-200230", name="gone")
    wav(shorts, "20261210-200322")
    calls = []

    def scorer(w, s, speed, **kw):
        calls.append(w.name)
        return {"rule": progress.RULE, "score": 50.0, "timing": {}, "pitch_ok": 0.2}
    busy = iter([False, True])
    assert progress.rescore(log, scorer, busy=lambda: next(busy)) == 1 and calls == ["20261210-200108.wav"]
    assert len(progress.pending(log)) == 2, "picked up next time"
    assert progress.rescore(log, scorer) == 1
    rows = progress.reader(progress.rescore_path(log)).read()
    assert "no longer in the library" in rows[1]["error"] and progress.pending(log) == []
    assert [p["current"] for p in progress.passes(log)] == [True, False, True]


def test_a_section_marked_again_or_a_loop_without_its_grid_is_not_guessed(log):
    shorts = log.parent
    lib_section(shorts)
    with pytest.raises(progress.RescoreError, match="marked again"):
        progress.section_for(line("t", key="/r/song.mp3|460.000|516.600"), shorts / "section.json")
    with pytest.raises(progress.RescoreError, match="beat grid"):
        progress.section_for(line("t", loop=[0, 1]), shorts / "section.json")
    s = progress.section_for(line("t"), shorts / "section.json")
    assert (s["cue"], s["first_note"], s["end"], s["name"]) == (464.8, 470.6, 516.6, "Unison")


# ---------------------------------------------------------------- Practice: the personal-best moment
def test_practice_logs_the_rule_and_says_a_new_best(section):
    notes = []
    p = make(section, notify=notes.append)
    s = practice.load_section(section)
    now = {"key": practice.section_key(s), "section": s, "a": s["cue"], "first": s["cue"], "b": s["end"], "loop": None}

    def r(score, clean, rule=progress.RULE):
        return {"score": score, "clean": clean, "expected": 10, "hit": 10, "missed": 0, "extra": 0,
                "timing": {"within_25ms": 0.9}, "pitch_ok": 0.8, "bars": [], "rule": rule, "seconds": 47.0}
    p._passed(now, 0.8, r(60, True))
    p._passed(now, 0.8, r(55, True))
    p._passed(now, 0.85, r(58, True))
    p._passed(now, 0.85, r(61, False))
    p._passed(now, 0.9, r(70, True, rule=None))  # a scorer that doesn't say its rule claims nothing
    assert notes == ["Pass · 60 · clean · New best: clean at 80 %", "Pass · 55 · clean",
                     "Pass · 58 · clean · New best: clean at 85 %", "Pass · 61 · not clean · New best at 85 %: 61 (was 58)",
                     "Pass · 70 · clean"]
    logged = [json.loads(x) for x in section.with_name("practice-log.jsonl").read_text().splitlines()]
    assert [e.get("best", "") for e in logged] == ["New best: clean at 80 %", "", "New best: clean at 85 %",
                                                   "New best at 85 %: 61 (was 58)", ""]
    assert (logged[0]["rule"], logged[0]["seconds"]) == (progress.RULE, 47.0) and logged[4]["rule"] is None
    co = practice.coach_status(section)
    assert co["passes"][-2]["best"] == "New best at 85 %: 61 (was 58)"
    assert co["progress"]["best"] == "clean at 85 %" and co["progress"]["streak"] == 1
    p.close()


# ---------------------------------------------------------------- the bridge
@pytest.fixture
def qapp():
    from PySide6.QtCore import QCoreApplication
    return QCoreApplication.instance() or QCoreApplication([])


class FakePractice:
    def __init__(self):
        self.on, self.take = False, None
        self._scoring = threading.Lock()

    def recording(self):
        return bool(self.take)


class FakeRouter:
    def __init__(self):
        self.practice = FakePractice()


def test_the_bridge_reads_only_when_the_log_moves_and_qml_sees_it(qapp, log):
    from PySide6.QtQml import QQmlComponent, QQmlEngine

    from guitarmood.progress_bridge import Progress
    today = date.today().isoformat()
    write(log, [line(f"{today}T10:00:00", seconds=120, clean=True, speed=0.9)])
    pg = Progress(log_path=log)
    seen = []
    pg.changed.connect(lambda: seen.append(pg.data["totals"]["passes"]))
    assert pg.data["streak"] == 1 and pg.data["sections"][0]["best_clean"]["pct"] == "90 %"
    pg.refresh()
    assert seen == [], "nothing moved: no redraw"
    write(log, [line(f"{today}T10:05:00", seconds=60)], mode="a")
    pg.refresh()
    assert seen == [2] and pg.data["days"][-1]["minutes"] == 3.0
    engine = QQmlEngine()
    engine.rootContext().setContextProperty("progressView", pg)
    comp = QQmlComponent(engine)
    comp.setData(b"""import QtQml
QtObject {
    property int streak: progressView.data.streak
    property string best: progressView.data.sections[0].best_clean.pct
    property real minutes: progressView.data.days[progressView.data.days.length - 1].minutes
    property int trendDays: progressView.data.sections[0].trend.length
}""", "inline.qml")
    obj = comp.create()
    assert obj is not None, comp.errorString()
    assert (obj.property("streak"), obj.property("best"), obj.property("minutes"), obj.property("trendDays")) == (1, "90 %", 3.0, 1)
    pg.shutdown()


def test_the_bridge_rescores_only_with_a_rig_and_practice_idle(qapp, log):
    from PySide6.QtCore import QCoreApplication

    from guitarmood.progress_bridge import Progress
    shorts = log.parent
    lib_section(shorts)
    write(log, [line("2026-12-10T20:01:10", rule=None)])
    wav(shorts, "20261210-200108")
    calls = []

    def scorer(w, s, speed, **kw):
        calls.append(w.name)
        return {"rule": progress.RULE, "score": 64.0, "timing": {"within_25ms": 0.7}, "pitch_ok": 0.7}
    router = None
    pg = Progress(log_path=log, router=lambda: router, scorer=scorer)
    assert pg.data["waiting"] == 1 and pg.data["totals"]["old"] == 1
    pg.rescore()
    assert pg._worker is None, "no rig of ours (an offscreen render, GUITARMOOD_NO_RIG): never"
    router = FakeRouter()
    router.practice.on = True
    pg.rescore()
    assert pg._worker is None, "Practice is looping: wait"
    router.practice.on, router.practice.take = False, {"state": "recording"}
    assert pg.busy()
    router.practice.take = None
    with router.practice._scoring:
        assert pg.busy(), "Practice is scoring a pass"
    pg.rescore()
    assert pg.data["rescoring"].startswith("Scoring 1 older pass again")
    deadline = time.monotonic() + 5
    while pg.data.get("rescoring") and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.01)
    assert calls == ["20261210-200108.wav"] and pg.data["rescoring"] == ""
    assert pg.data["totals"]["rescored"] == 1 and pg.data["waiting"] == 0
    assert pg.data["sections"][0]["best_score"]["score"] == 64.0
    pg.shutdown()
