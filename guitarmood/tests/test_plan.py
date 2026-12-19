"""TODAY'S PLAN (plan.py, practice.py, experiments D74): a plan built from the owner's own data, run
step by step without cutting a pass, resumed after a restart the same day, and summed up honestly at
the end. Synthetic logs and notes; fake players; nothing plays aloud."""

import json
import random
import subprocess
import time
from datetime import date, datetime, timedelta

import pytest
from test_coaching import GRID, ClickPlayer, with_first_note
from test_practice import FakePlayer, drain, make, section, wait_for  # noqa: F401 - section is a fixture
from test_weak_spots import _passes, record

from guitarmood.board import qr  # noqa: F401 - puts the rig repo on sys.path

import plan as plans  # noqa: E402
import practice  # noqa: E402
import practice_coach as pc  # noqa: E402
import weak_spots as ws  # noqa: E402

TODAY = date(2026, 12, 10)
SECS = [{"id": "solo", "name": "Solo", "seconds": 47.0}, {"id": "intro", "name": "Intro", "seconds": 30.0},
        {"id": "riff", "name": "Riff", "seconds": 40.0}, {"id": "unison", "name": "Unison", "seconds": 52.0}]


def row(section, t, speed=1.0, score=50.0, clean=False, loop=None, current=True, best=""):
    """A pass as progress.passes() gives it."""
    return {"t": t, "day": t[:10], "section": section, "name": section.title(), "key": f"k|{section}", "speed": speed,
            "loop": tuple(loop) if loop else None, "seconds": 50.0, "score": score if current else 20.0,
            "clean": bool(clean and current), "timing": 0.7, "pitch": 0.6, "rule": 3 if current else None,
            "rescored": False, "best": best, "current": current}


def kinds(p):
    return [s["kind"] for s in p["steps"]]


# ---------------------------------------------------------------- building the plan
def test_the_plan_shares_practices_and_weak_spots_numbers():
    assert (plans.SPEED_MIN, plans.SPEED_MAX, plans.SPEED_STEP, plans.SPEED_START) == \
        (practice.SPEED_MIN, practice.SPEED_MAX, practice.SPEED_STEP, practice.SPEED_START)
    assert plans.MIN_PASSES == ws.MIN_PASSES and plans.BACKOFF == ws.DRILL_BACKOFF


def test_no_section_points_to_get_started():
    p = plans.build(TODAY, [], [])
    assert p["kind"] == "setup" and p["steps"] == [] and "GET STARTED" in p["note"]


def test_a_new_user_starts_slow_then_climbs_then_performs():
    p = plans.build(TODAY, SECS, [], current="riff")
    assert p["kind"] == "new" and p["main"] == "riff" and kinds(p) == ["first", "ladder", "perform"]
    first, ladder, perform = p["steps"]
    assert first["speed"] == ladder["speed"] == 0.5 and not first["trainer"] and ladder["trainer"]
    assert first["minutes"] >= 4 * 40 / 0.5 / 60  # weak spots rank after 4 passes: there's time for them
    assert perform["passes"] == 1 and perform["speed_from"] == "perform" and not perform["take"]
    assert 19.5 <= p["minutes"] <= 21 and "GET STARTED" in p["note"]
    assert plans.build(TODAY, SECS, [])["main"] == "solo"  # no current Section either: the library's first


def typical():
    """Unison is being worked on (yesterday, clean at 85 % at best); the solo was clean at 80 % nine days ago."""
    ps = [row("solo", "2026-12-01T19:00:00", 0.8, 80, clean=True)]
    for k, (sp, clean) in enumerate([(0.8, False), (0.85, True), (0.9, False), (0.9, False)]):
        ps.append(row("unison", f"2026-12-09T20:0{k}:00", sp, 60 + k, clean=clean))
    weak = {"passes": 6, "need": 0, "drill": {"loop": [2, 3], "speed": 0.8, "bars": [2, 3], "clean_at": 0.8, "played_at": 0.8}}
    return ps, weak


def test_a_typical_plan_warms_up_drills_climbs_performs_and_reviews():
    ps, weak = typical()
    p = plans.build(TODAY, SECS, ps, current="unison", weak=weak)
    assert p["kind"] == "plan" and p["main"] == "unison" and p["note"] == ""
    assert kinds(p) == ["warmup", "weak", "ladder", "perform", "review"]
    warm, drill, ladder, perform, review = p["steps"]
    assert (warm["section"], warm["speed"], warm["trainer"]) == ("solo", 0.7, False)  # clean at 80 % before: 10 % under
    assert (drill["section"], drill["loop"], drill["speed"], drill["trainer"], drill["drill"]) == ("unison", [2, 3], 0.8, True, True)
    assert "bars 3–4" in drill["what"] and "clean before" in drill["why"]
    assert (ladder["section"], ladder["loop"], ladder["speed"], ladder["trainer"]) == ("unison", None, 0.85, True)
    assert (perform["speed"], perform["take"], perform["passes"], perform["trainer"]) == (0.85, False, 1, False)
    assert "full speed only" in perform["why"]
    assert review["optional"] and review["section"] == "intro" and review["speed"] == 0.5  # never played; the solo warmed up
    assert 19.5 <= p["minutes"] <= 21.5 and [s["i"] for s in p["steps"]] == [0, 1, 2, 3, 4]
    json.dumps(p)  # saved as it is


def test_a_review_goes_to_what_was_played_longest_ago():
    ps, weak = typical()
    ps = [row("riff", "2026-11-20T19:00:00", 0.7, 55), row("intro", "2026-12-05T19:00:00", 0.6, 50)] + ps
    p = plans.build(TODAY, SECS, sorted(ps, key=lambda x: x["t"]), current="unison", weak=weak)
    review = p["steps"][-1]
    assert review["section"] == "riff" and "20 days ago" in review["why"]
    assert review["speed"] == 0.6  # never clean: 10 % under the slowest it was played at
    # played two days ago isn't due yet
    p = plans.build(TODAY, SECS, [row("riff", "2026-12-08T19:00:00", 0.7)] + typical()[0], current="unison", weak=weak)
    assert p["steps"][-1]["section"] == "intro"


def test_lots_of_data_gives_the_same_plan_every_time():
    rng = random.Random(74)
    t0 = datetime(2026, 11, 10, 18, 0)
    ps = []
    for k in range(400):
        sec = rng.choice(["solo", "intro", "riff", "unison", "unison"])
        sp = rng.choice([0.6, 0.7, 0.8, 0.9, 1.0])
        t = (t0 + timedelta(minutes=97 * k)).strftime("%Y-%m-%dT%H:%M:%S")
        ps.append(row(sec, t, sp, rng.uniform(30, 95), clean=rng.random() < 0.3, loop=[1, 2] if rng.random() < 0.2 else None))
    ps = [p for p in ps if p["t"] < "2026-12-10"]
    a = plans.build(TODAY, SECS, ps, current="solo")
    b = plans.build(TODAY, SECS, list(ps), current="solo")
    shuffled = list(ps)
    rng.shuffle(shuffled)
    c = plans.build(TODAY, SECS, shuffled, current="solo")
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True) == json.dumps(c, sort_keys=True)
    assert a["main"] == ps[-1]["section"]  # the Section practised last
    st = plans.stats(ps)
    assert a["steps"][2]["speed"] == st[a["main"]]["best_clean"]  # the ladder starts at its best clean speed
    assert a["steps"][0]["section"] != a["main"]  # a warm-up on something else already clean


def test_a_section_never_played_clean_climbs_from_below_its_slowest():
    ps = [row("unison", f"2026-12-09T20:0{k}:00", sp, 50 + k) for k, sp in enumerate([0.85, 0.95, 1.0, 1.0])]
    p = plans.build(TODAY, SECS, ps, current="unison", weak={"passes": 4, "need": 0, "drill": None})
    warm, find, ladder, perform, review = p["steps"]
    assert (warm["section"], warm["speed"]) == ("unison", 0.75) and "best score" in warm["why"]
    assert find["kind"] == "find" and find["speed"] == 0.85 and not find["trainer"]
    assert ladder["speed"] == 0.75 and "Never clean" in ladder["why"]
    assert "where the ladder ends" in perform["what"]
    # PERFORM is decided when it starts: today's clean speed, else where the ladder left the Section
    assert plans.resolve_speed(perform, None, 0.8) == (0.8, False)
    assert plans.resolve_speed(perform, None, 1.0) == (1.0, True)  # full speed: a Take
    assert plans.resolve_speed(perform, 0.9, 0.8) == (0.9, False)
    assert plans.resolve_speed(ladder, 0.9) == (0.9, False) and plans.resolve_speed(ladder, None) == (0.75, False)
    assert plans.resolve_speed(warm, 0.95) == (0.75, False)  # a warm-up stays where it was planned


def test_until_weak_spots_rank_the_plan_plays_whole_passes_and_says_why():
    ps = [row("unison", "2026-12-09T20:00:00", 0.9, current=False), row("unison", "2026-12-09T20:01:00", 0.85, current=False)]
    p = plans.build(TODAY, SECS, ps, current="unison", weak={"passes": 2, "need": 2, "drill": None})
    assert kinds(p)[:2] == ["warmup", "find"]
    find = p["steps"][1]
    assert find["loop"] is None and "(2 so far)" in find["why"] and find["title"] == "FIND WEAK SPOTS"
    assert "older rule" in p["note"]  # old-rule passes are played, not clean or best (D72)
    assert p["steps"][0]["speed"] == 0.75  # 10 % under the slowest played, scores unknown


# ---------------------------------------------------------------- running it (pure)
def small_plan():
    s = {"id": "riff", "name": "Riff", "seconds": 30.0}
    steps = [plans._step("warmup", s, 0.7, "w", minutes=1.0), plans._step("perform", s, 0.8, "p", passes=1, minutes=0.5),
             plans._step("perform", s, 1.0, "t", passes=1, take=True, minutes=0.5)]
    return plans._done({"v": plans.VERSION, "day": TODAY.isoformat(), "kind": "plan", "main": "riff", "main_name": "Riff",
                        "steps": steps, "note": ""})


def test_time_counts_only_while_playing_and_a_step_is_due_only_at_its_end():
    t0 = datetime(2026, 12, 10, 21, 0).timestamp()
    run = plans.new_run(small_plan(), t0, trainer_before=True)
    assert plans.left(run, t0 + 100) == 60.0  # not playing yet: no time counted
    assert plans.count(run, True, t0) and not plans.count(run, True, t0 + 1)
    assert plans.elapsed(run, t0 + 30) == 30.0 and not plans.due(run, t0 + 30)
    plans.count(run, False, t0 + 40)  # paused (SW1) for 100 s
    plans.count(run, True, t0 + 140)
    assert plans.elapsed(run, t0 + 150) == 50.0 and plans.left(run, t0 + 150) == 10.0
    assert plans.due(run, t0 + 161)
    nxt = plans.advance(run, t0 + 161, "time")
    assert nxt["kind"] == "perform" and run["since"] == t0 + 161 and run["wraps"] == 0  # still playing
    assert not plans.due(run, t0 + 400)  # one pass, however long: only its pass ends it
    run["wraps"] = 1
    assert plans.due(run, t0 + 170)
    plans.advance(run, t0 + 170, "passes")
    assert not plans.due(run, t0 + 9999)  # a Take: only kept or discarded ends it
    assert plans.step_states(run) == ["done", "done", "now"]
    assert plans.advance(run, t0 + 200, "take") is None and run["state"] == "done" and plans.current(run) is None
    assert [e["how"] for e in run["log"]] == ["time", "passes", "take"] and run["ended"] == plans.iso(t0 + 200)


def test_next_skips_and_stop_ends_a_run():
    t0 = datetime(2026, 12, 10, 21, 0).timestamp()
    run = plans.new_run(small_plan(), t0)
    plans.count(run, True, t0)
    plans.advance(run, t0 + 5, "next")
    assert plans.step_states(run) == ["skipped", "now", "next"]
    plans.finish(run, t0 + 20)
    assert run["state"] == "stopped" and plans.step_states(run) == ["skipped", "stopped", "skipped"]
    assert run["acc"] == [5.0, 15.0, 0.0]


def test_a_saved_run_keeps_the_time_counted_up_to_its_last_save():
    t0 = datetime(2026, 12, 10, 21, 0).timestamp()
    run = plans.new_run(small_plan(), t0)
    plans.count(run, True, t0)
    run["saved_at"] = t0 + 25
    back = plans.resumed(json.loads(json.dumps(run)), t0 + 3600)  # GuitarMood back an hour later
    assert back["since"] is None and back["acc"][0] == 25.0 and plans.left(back, t0 + 7200) == 35.0


# ---------------------------------------------------------------- the summary
def test_the_summary_says_what_moved_and_what_one_session_cannot_show():
    t0 = datetime(2026, 12, 10, 21, 0).timestamp()
    run = plans.new_run(small_plan(), t0)
    run["plan"]["main"], run["acc"] = "unison", [600.0, 300.0, 60.0]
    run.update(state="done", ended="2026-12-10T21:20:00")
    before = [row("unison", "2026-12-09T20:00:00", 0.8, 70, clean=True), row("unison", "2026-12-09T20:01:00", 0.85, 60)]
    during = [row("unison", "2026-12-10T21:05:00", 0.85, 75, clean=True, best="New best: clean at 85 %"),
              row("unison", "2026-12-10T21:06:00", 0.85, 74), row("unison", "2026-12-10T21:19:00", 0.8, loop=[2, 3])]
    after = [row("unison", "2026-12-10T21:30:00", 0.95, 90, clean=True)]  # played after the plan: not its
    weak = {"bars": [2, 3], "before": {"miss": 0.41, "passes": 8}, "today": {"miss": 0.22, "passes": 6}}
    rc = plans.recap(run, before + during + after, weak)
    assert (rc["minutes"], rc["passes"], rc["best_before"], rc["best_now"]) == (16.0, 3, 0.8, 0.85)
    text = "\n".join(rc["lines"])
    assert "16 min played · 3 passes scored" in text and "80 % → 85 %" in text
    assert "41 % of notes missed before today, 22 % today over 6 passes (down)" in text
    assert "timing and pitch are rough" in text and "One session is one point" in text
    assert rc["bests"] == ["New best: clean at 85 %"]
    # too few passes over the drilled bars today to compare; nothing clean ever
    rc = plans.recap(run, [row("unison", "2026-12-10T21:05:00", 0.85, 61)],
                     {"bars": [2, 2], "before": {"miss": 0.4, "passes": 8}, "today": {"miss": 0.1, "passes": 2}})
    text = "\n".join(rc["lines"])
    assert "Bar 3: 2 passes over them today, too few to compare" in text
    assert "no clean pass yet; top score today 61 at 85 %" in text


# ---------------------------------------------------------------- Practice runs it
def library(section, sections):
    """Sections in the library (each {"id": (cue, end)}), the song as their Record; the first made current."""
    d = section.with_name("sections")
    d.mkdir(exist_ok=True)
    song = json.loads(section.read_text())["record"]
    for k, (sid, (cue, end)) in enumerate(sections.items()):
        (d / f"{sid}.json").write_text(json.dumps({"name": sid.title(), "record": song, "cue": cue, "end": end, "order": k + 1}))
    practice.select(next(iter(sections)), section)
    return song


def log(section, sid, cue, end, speed, t, clean=False, score=50.0):
    song = json.loads(section.read_text())["record"]
    line = {"t": t, "section": sid, "name": sid.title(), "key": f"{song}|{cue:.3f}|{end:.3f}", "speed": speed, "loop": None,
            "score": score, "clean": clean, "expected": 8, "hit": 8, "timing": {"within_25ms": 0.9}, "pitch_ok": 0.8,
            "rule": 3, "seconds": 10.0}
    with section.with_name("practice-log.jsonl").open("a") as f:
        f.write(json.dumps(line) + "\n")


def yesterday():
    """A pass the day before the real today: the plan has no days off to ease back in from (D104)."""
    return (date.today() - timedelta(days=1)).isoformat() + "T20:00:00"


def custom(monkeypatch, steps):
    """practice.today_plan, replaced by these steps (on the library's Sections)."""
    p = plans._done({"v": plans.VERSION, "day": date.today().isoformat(), "kind": "plan", "main": steps[0]["section"],
                     "main_name": steps[0]["name"], "steps": steps, "note": ""})
    monkeypatch.setattr(practice, "today_plan", lambda *a, **k: json.loads(json.dumps(p)))
    return p


def test_starting_the_plan_sets_its_first_step_up(section):
    library(section, {"solo": (321, 368), "riff": (26, 66)})
    assert practice.plan_status(section)["plan"]["kind"] == "new"
    log(section, "riff", 26, 66, 0.9, yesterday(), clean=True)
    st = practice.plan_status(section)  # built again: the log moved
    assert st["state"] == "ready" and st["plan"]["main"] == "riff" and st["states"][0] == "next"
    p = make(section, player=ClickPlayer)
    p.press("trainer", "on")
    text = p.press("plan", "start")
    assert text.startswith("Plan 1/") and "WARM-UP" in text and "Riff" in text and "80 %" in text
    drain(p)
    assert p.on and practice.current_id(section_path=section) == "riff"
    assert ClickPlayer.made[-1].args[1:4] == (26.0, 66.0, 0.8)
    assert not practice.coach_status(section)["trainer"]  # the warm-up's: off
    st = practice.plan_status(section, practice=p)
    assert st["state"] == "running" and st["step"] == 0 and st["states"][0] == "now" and st["counting"]
    assert json.loads(practice.plan_path(section).read_text())["state"] == "running"
    assert p.press("plan", "stop").startswith("Plan stopped")
    assert practice.coach_status(section)["trainer"]  # the trainer as it was before the plan
    st = practice.plan_status(section, practice=p)
    assert st["state"] == "stopped" and st["recap"]["lines"]
    p.close()


def test_a_step_moves_on_only_as_a_pass_ends_and_sw5_moves_on_at_once(section, monkeypatch):
    library(section, {"short": (321.0, 322.0)})  # 1 s: a pass every 2 s at half speed
    s = {"id": "short", "name": "Short", "seconds": 1.0}
    custom(monkeypatch, [plans._step("warmup", s, 0.5, "w", minutes=0.05),  # 3 s: up halfway through the second pass
                         plans._step("ladder", s, 0.5, "l", trainer=True, minutes=5.0),
                         plans._step("review", s, 0.5, "r", minutes=5.0)])
    seen, real = [], plans.advance

    def watch(run, now, how):
        player = ClickPlayer.made[-1]
        seen.append((how, run["wraps"], player.position() - 321.0, plans.elapsed(run, now)))
        return real(run, now, how)
    monkeypatch.setattr(plans, "advance", watch)
    p = make(section, player=ClickPlayer)
    p.press("plan", "start")
    wait_for(lambda: p.plan_run["step"] == 1, timeout=15)
    how, wraps, into_pass, played = seen[0]
    assert how == "time" and wraps >= 2 and played >= 3.0
    assert into_pass < 0.3, f"moved on {into_pass:.2f} s into a pass, not as one ended"
    drain(p)
    assert p.on and practice.coach_status(section)["trainer"]  # the ladder's
    assert p.press("discard").startswith("Plan 3/3 · REVIEW")  # SW5 with no Take: NEXT STEP, now
    assert seen[-1][0] == "next"
    assert p.press("next").startswith("Today's plan done")
    drain(p)
    assert not p.on and practice.plan_status(section, practice=p)["state"] == "done"
    assert p.press("discard").startswith("Section")  # no plan running: SW5 is the next Section again
    p.close()


def test_perform_at_full_speed_records_a_take_and_waits_for_the_owner(section, monkeypatch):
    library(section, {"riff": (26, 66)})
    log(section, "riff", 26, 66, 1.0, "2026-12-09T20:00:00", clean=True)  # clean at full speed: PERFORM is a Take
    s = {"id": "riff", "name": "Riff", "seconds": 40.0}
    custom(monkeypatch, [plans._step("perform", s, 1.0, "p", passes=1, take=True, speed_from="perform", minutes=1.0)])
    p = make(section)
    text = p.press("plan", "start")
    assert "Take 1 · recording" in text and p.take["state"] == "recording"
    drain(p)
    FakePlayer.made[-1].ended = True  # the Section ran out
    wait_for(lambda: p.take is not None and p.take["state"] == "pending")
    time.sleep(1.2)
    assert p.plan_run["step"] == 0 and p.plan_run["state"] == "running"  # never kept for the owner
    assert p.press("next") == "Take 1 waits: in FILM (bank 8) SW4 keeps it, SW2 records it again"
    folder = section.with_name("takes") / "riff"
    assert not (folder / "keeper").exists()
    assert p.press("record") == "Take 1 kept · Riff"  # SW4
    wait_for(lambda: p.plan_run["state"] == "done")
    assert (folder / "keeper").is_symlink()
    assert p.plan_run["log"][0]["how"] == "take"
    p.close()


def test_a_plan_resumes_after_a_restart_the_same_day(section, monkeypatch):
    library(section, {"short": (321.0, 322.0)})
    s = {"id": "short", "name": "Short", "seconds": 1.0}
    custom(monkeypatch, [plans._step("warmup", s, 0.5, "w", minutes=5.0), plans._step("ladder", s, 0.6, "l", minutes=5.0)])
    p = make(section, player=ClickPlayer)
    p.press("plan", "start")
    time.sleep(1.5)
    p.close()  # GuitarMood closes mid-step
    saved = json.loads(practice.plan_path(section).read_text())
    assert saved["state"] == "running" and saved["since"] is None and saved["acc"][0] >= 0.5
    st = practice.plan_status(section)  # no Practice yet (it's made on the first press)
    assert st["state"] == "paused" and st["step"] == 0 and 0 < st["left_s"] < 300
    q = make(section, player=ClickPlayer)
    assert q.plan_run is not None and not q.plan_live()
    assert practice.plan_status(section, practice=q)["state"] == "paused"
    n = len(ClickPlayer.made)
    assert q.press("practice").startswith("Plan 1/2 · WARM-UP")  # SW1 picks it up
    drain(q)
    assert q.plan_live() and q.on and len(ClickPlayer.made) > n
    assert q.plan_run["acc"][0] == pytest.approx(saved["acc"][0], abs=0.01)  # its time so far is kept
    q.close()
    # another day's run is not resumed: today gets a new plan
    saved = json.loads(practice.plan_path(section).read_text())
    practice.plan_path(section).write_text(json.dumps({**saved, "day": (date.today() - timedelta(days=1)).isoformat()}))
    assert practice.load_run(section) is None and practice.plan_status(section)["state"] == "ready"
    r = make(section)
    assert r.plan_run is None and r.press("discard").startswith("Section")
    r.close()


def test_the_weak_spot_step_is_d71s_drill_exactly(section):
    with_first_note(section)
    pc.fetch_grid(practice.load_section(section), section.with_name("grids"), run=lambda cmd, **kw: subprocess.CompletedProcess(
        cmd, 0, json.dumps(GRID) + "\n", ""))
    s = json.loads(section.read_text())
    d = section.with_name("sections")
    d.mkdir()
    (d / "solo.json").write_text(json.dumps({**s, "order": 1}))
    practice.select("solo", section)
    _passes(section, [record(miss_bars=(3,), name="x", speed=1.0)] * 4)
    log(section, "solo", 321.0, 368.0, 1.0, yesterday(), score=60.0)
    st = practice.plan_status(section)
    weak = st["plan"]["steps"][1]
    assert (weak["kind"], weak["loop"], weak["speed"], weak["trainer"]) == ("weak", [3, 3], 0.9, True)
    p = make(section, player=ClickPlayer)
    p.press("plan", "start")
    text = p.press("discard")  # SW5: on to the weak spots
    assert text == "Plan 2/4 · WEAK SPOTS · Drill: bar 4 at 90 % (not clean yet at 100 %) · trainer on"  # one Section: no review
    drain(p)
    assert p.plan_run["drilled"] == [3, 3] and ClickPlayer.made[-1].args[1:4] == (325.0, 329.0, 0.9)
    p.close()


# ---------------------------------------------------------------- what GuitarMood shows
@pytest.fixture
def qapp():
    from PySide6.QtCore import QCoreApplication
    return QCoreApplication.instance() or QCoreApplication([])


def test_shorts_carries_the_plan_and_qml_reads_it(qapp, section, monkeypatch):
    """The Bridge's SHORTS map gains "plan" (the live run, through the router's Practice), and the
    bindings PlanCard.qml and the SHORTS chip use read it."""
    from types import SimpleNamespace

    from PySide6.QtCore import Property, QObject, Signal
    from PySide6.QtQml import QQmlComponent, QQmlEngine

    from guitarmood import app
    library(section, {"riff": (26, 66)})
    log(section, "riff", 26, 66, 0.9, yesterday(), clean=True)
    monkeypatch.setattr(practice, "SECTION", section)
    p = make(section, player=ClickPlayer)
    bridge = SimpleNamespace(_shortsv={}, shortsChanged=SimpleNamespace(emit=lambda: None),
                             engine=SimpleNamespace(router=SimpleNamespace(practice=p)))
    app.Bridge._refresh_shorts(bridge, "")
    assert bridge._shortsv["plan"]["state"] == "ready"
    p.press("plan", "start")
    app.Bridge._refresh_shorts(bridge, "")
    plan = bridge._shortsv["plan"]
    assert plan["state"] == "running" and plan["counting"] and plan["ends_at"] > time.time()
    p.close()

    class Rig(QObject):
        shortsChanged = Signal()

        @Property("QVariantMap", notify=shortsChanged)
        def shorts(self):
            return bridge._shortsv

    rig = Rig()
    engine = QQmlEngine()
    engine.rootContext().setContextProperty("rig", rig)
    comp = QQmlComponent(engine)
    comp.setData(b"""import QtQml
QtObject {
    readonly property var st: rig.shorts.plan
    property string state: st.state
    property string first: st.plan.steps[0].title
    property string mark: st.states[0]
    property int step: st.step
    property real left: st.left_s
    property bool hasRecap: !!st.recap
}""", "inline.qml")
    obj = comp.create()
    assert obj is not None, comp.errorString()
    assert (obj.property("state"), obj.property("first"), obj.property("mark"), obj.property("step")) == ("running", "WARM-UP", "now", 0)
    assert 0 < obj.property("left") <= 180 and not obj.property("hasRecap")


def test_the_phone_gets_the_plan_in_brief():
    from guitarmood import remote
    t0 = datetime(2026, 12, 10, 21, 0).timestamp()
    run = plans.new_run(small_plan(), t0)
    st = {"state": "running", "plan": run["plan"], "step": 0, "states": plans.step_states(run), "left_s": 42,
          "ends_at": t0 + 42, "counting": True, "up": False, "played": 0.3, "recap": None}
    b = remote.plan_brief(st)
    assert (b["state"], b["step"], b["left_s"], b["ends_at"], b["counting"], b["main"]) == ("running", 0, 42, t0 + 42, True, "Riff")
    assert [s["state"] for s in b["steps"]] == ["now", "next", "todo"] and b["steps"][2]["take"]
    assert set(b["steps"][0]) == {"title", "what", "why", "minutes", "optional", "take", "state"}  # no paths, no ids
    assert remote.plan_brief(None)["steps"] == [] and remote.plan_brief(None)["recap"] is None


