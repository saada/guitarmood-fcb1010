"""LEARN's note highway: the gems and the card (highway.py), the bridge's passes (highway_bridge.py),
FakeLive's replay of a judged pass (tests/fixtures/fake_live.py), and the view offscreen (qml_highway.py)."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures"))

from guitarmood import highway as hw  # noqa: E402
from guitarmood.highway_bridge import Highway, required_ids  # noqa: E402

LOG = HERE / "fixtures/live-pass.json"


def n(nid, t, s, f, d=0.1, midi=None):
    return {"id": nid, "t": t, "d": d, "string": s, "fret": f, "tech": "", "midi": midi or 40 + f}


# ---------------------------------------------------------------- the gems
def test_gems_group_chords_mark_repeats_and_ghosts():
    tab = [n("a", 1.0, 7, 0), n("b", 1.01, 6, 2), n("c", 1.02, 5, 2),   # a power chord (within 30 ms)
           n("d", 1.25, 7, 0), n("e", 1.5, 7, 0),                         # the chug: the same fret again, quickly
           n("f", 2.5, 7, 0),                                             # again, but after a rest: a number
           n("g", 3.0, 0, -1)]                                            # out of range: not drawn
    gems = hw.lane_notes(tab, required={"a", "d", "f"})
    assert [g["id"] for g in gems] == ["a", "b", "c", "d", "e", "f"]
    assert [g["ch"] for g in gems] == [0, 0, 0, -1, -1, -1]
    assert [g["rep"] for g in gems] == [False, False, False, True, True, False]  # a chord's note is never a repeat
    assert [g["req"] for g in gems] == [True, False, False, True, False, True]
    assert hw.chords(gems) == [{"t": 1.0, "lo": 5, "hi": 7, "n": 3, "req": True}]
    assert all(g["req"] for g in hw.lane_notes(tab))  # no level: every note asked for


def test_hand_positions_follow_the_neck_and_open_strings_fit_any_box():
    tab = [n("a", 0.0, 6, 5), n("b", 0.2, 6, 7), n("c", 0.4, 5, 8), n("o", 0.5, 7, 0),  # 5-8, an open string in it
           n("d", 1.0, 3, 12), n("e", 1.2, 2, 14), n("f", 1.4, 3, 15)]                  # up the neck: 12-15
    spans = hw.hand_spans(hw.lane_notes(tab))
    assert [(s["lo"], s["hi"]) for s in spans] == [(5, 8), (12, 15)]
    assert spans[0]["t1"] == spans[1]["t0"] == 1.0


def test_grid_numbers_bars_and_leaves_bar_lines_out_of_the_beats():
    g = hw.grid([1.0, 3.0, 5.0], [1.0, 1.5, 2.0, 2.5, 3.0, 3.5], 0.5, 4.0)
    assert g["bars"] == [{"t": 1.0, "n": 1}, {"t": 3.0, "n": 2}]
    assert g["beats"] == [1.5, 2.0, 2.5, 3.5]


# ---------------------------------------------------------------- the card
def judged(verdicts, bars_s=2.0, dt=0.0):
    return [{"id": str(i), "t": 0.1 + i * 0.25, "verdict": v, "dt_ms": None if v == "miss" else dt} for i, v in enumerate(verdicts)]


def test_the_card_counts_streaks_tendency_and_the_bars_that_cost():
    ev = judged(["hit"] * 6 + ["miss", "wrong", "late", "miss"] + ["hit"] * 4, dt=20.0)  # notes 6-9 (1.6-2.35 s) in bar 1
    r = hw.pass_result(ev, [0.0, 1.5, 4.0], speed=80, level=1)
    assert (r["total"], r["right"], r["hit"], r["miss"], r["wrong"], r["late"]) == (14, 11, 10, 2, 1, 1)
    assert r["accuracy"] == round(100 * 11 / 14) and not r["clean"]
    assert r["best_streak"] == 6
    assert r["tendency"] == "late" and r["tendency_ms"] == 20
    assert r["bars"][0]["bar"] == 1 and r["bars"][0]["cost"] == 3.5
    assert r["next"]["kind"] == "drill" and r["next"]["arg"] == "1-1" and r["next"]["label"] == "DRILL BAR 2"
    assert r["new_best"] and r["first_best"] and r["delta"] is None


def test_the_live_score_wins_for_accuracy_when_the_bridge_gives_one():
    r = hw.pass_result(judged(["hit"] * 9 + ["miss"]), [0.0], stats={"accuracy_pct": 88.4, "best_streak": 12})
    assert r["accuracy"] == 88 and r["best_streak"] == 12


@pytest.mark.parametrize("acc,speed,level,top,kind", [
    (97, 85, 1, 3, "level-up"),     # clean enough: more notes first
    (97, 85, 3, 3, "speed-up"),     # every note already: faster
    (92, 85, None, None, "speed-up"),
    (93, 100, 3, 3, "film"),        # clean at full speed with every note
    (50, 85, 2, 3, "level-down"),
    (50, 70, 1, 3, "slower"),
    (75, 85, 1, None, "again"),
])
def test_next_step(acc, speed, level, top, kind):
    assert hw.next_step(acc, speed, level or 1, top, None)["kind"] == kind


def bare_percents(text):
    """The parts of a card text with a % that don't say SPEED: split at its separators (·, :, ,)."""
    import re
    return [p.strip() for p in re.split(r" · |[:,]", text) if "%" in p and "SPEED" not in p.upper()]


@pytest.mark.parametrize("acc,speed,level,top,span", [
    (97, 85, 1, 3, None), (92, 85, None, None, None), (93, 100, 3, 3, None), (75, 85, 1, None, (2, 3, 0.62)),
    (50, 85, 2, 3, None), (50, 70, 1, 3, None), (75, 85, 1, None, None), (55, None, 1, None, None),
])
def test_a_next_step_says_speed_by_its_name(acc, speed, level, top, span):
    """D106 follow-up: the card's one bare % is its accuracy, so a next step's % is always the speed's."""
    st = hw.next_step(acc, speed, level or 1, top, span)
    assert bare_percents(st["label"]) == [] and bare_percents(st["why"]) == [], st


def test_against_the_best():
    r = hw.pass_result(judged(["hit"] * 8 + ["miss"] * 2), [0.0], best={"accuracy": 70})
    assert (r["accuracy"], r["best_before"], r["delta"], r["new_best"], r["first_best"]) == (80, 70, 10, True, False)
    r = hw.pass_result(judged(["hit"] * 6 + ["miss"] * 4), [0.0], best={"accuracy": 70})
    assert r["delta"] == -10 and not r["new_best"]


# ---------------------------------------------------------------- the bridge
class Live:
    """The live contract's surface the bridge uses, by hand (FakeLive is tested on its own below)."""
    def __init__(self):
        from PySide6.QtCore import QObject, Signal

        class L(QObject):
            noteJudged = Signal("QVariantMap")
            runningChanged = Signal()
        self.obj = L()
        self.noteJudged = self.obj.noteJudged
        self.runningChanged = self.obj.runningChanged
        self.running = True
        self.passStats = {}
        self.calls = []

    def setLevel(self, k):
        self.calls.append(("level", k))

    def setWait(self, on):
        self.calls.append(("wait", on))


def section(tab, loop=None):
    return {"id": "sec", "name": "Riff", "from": 0.0, "to": 4.0, "first_note": 0.1, "bars": [0.0, 2.0], "beats": [],
            "loop": loop, "loop_bars": None, "speed": 0.85, "tab": tab, "status": ""}


def bridge(tmp_path, tab, **kw):
    kw.setdefault("max_level", 0)  # no levels unless a test gives them (live_levels is importable here)
    live = Live()
    acts = []
    b = Highway(live=live, act=lambda a, x: acts.append((a, x)), load=lambda: section(tab, kw.pop("loop", None)),
                store=tmp_path / "highway.json", **kw)
    b.refresh()
    return b, live, acts


def test_a_pass_ends_when_every_note_is_judged_and_its_best_is_kept(tmp_path):
    tab = [n(str(i), 0.1 + i * 0.25, 7, i % 3) for i in range(8)]
    b, live, _ = bridge(tmp_path, tab)
    for e in judged(["hit"] * 7 + ["miss"]):
        assert not b.results
        live.noteJudged.emit(e)
    r = b.results
    assert r["pass_no"] == 1 and r["accuracy"] == 88 and r["new_best"] and not r["partial"]
    assert json.loads((tmp_path / "highway.json").read_text())["best"]["sec"]["85|1"]["accuracy"] == 88
    for e in judged(["hit"] * 6 + ["miss"] * 2):  # the next pass, worse: compared, the best stays
        live.noteJudged.emit(e)
    r = b.results
    assert r["pass_no"] == 2 and r["best_before"] == 88 and r["delta"] == -13 and not r["new_best"]


def test_a_loop_that_wraps_early_ends_the_pass_cut_short(tmp_path):
    tab = [n(str(i), 0.1 + i * 0.25, 7, 0) for i in range(8)]
    b, live, _ = bridge(tmp_path, tab)
    for e in judged(["hit"] * 5):
        live.noteJudged.emit(e)
    live.noteJudged.emit(judged(["hit"])[0])  # note 0 again: the loop went back
    assert b.results["pass_no"] == 1 and b.results["partial"] and b.results["total"] == 5
    assert not (tmp_path / "highway.json").exists()  # a pass cut short is never a best


def test_levels_ghost_notes_score_only_the_asked_and_reach_the_live_bridge(tmp_path):
    tab = [n(str(i), 0.1 + i * 0.25, 7, 0) for i in range(8)]
    asked = lambda t, level: [x for x in t if int(x["id"]) % (4 // level) == 0]  # noqa: E731 - level 1: every 4th, 2: every 2nd
    b, live, acts = bridge(tmp_path, tab, notes_for=asked, max_level=2)
    assert b.level == 2 and b.view["required"] == 4 and b.view["maxLevel"] == 2  # a new Section: every note (the top)
    b.setLevel(1)
    assert b.view["required"] == 2 and b.view["ghosts"] == 6
    b.setLevel(5)  # clamped to the top
    assert b.level == 2 and ("level", 2) in live.calls and b.view["required"] == 4
    for e in judged(["miss", "hit"] * 4)[:7]:  # the asked (even ids) all missed, the ghosts hit; the last asked ends it
        live.noteJudged.emit(e)
    assert b.results["total"] == 4 and b.results["accuracy"] == 0 and b.results["ghosts"] == 3
    assert b.results["next"]["kind"] == "level-down"
    b.nextStep("level-down", "1")
    assert b.level == 1 and b.results["dismissed"]
    b.setWait(True)
    assert b.wait and ("wait", True) in live.calls


def test_next_steps_run_practice_actions(tmp_path):
    b, _, acts = bridge(tmp_path, [n("0", 0.1, 7, 0)])
    b.nextStep("speed-up", "")
    b.nextStep("drill", "4-5")
    b.nextStep("slower", "")
    b.nextStep("again", "")
    assert acts == [("faster", ""), ("loop", "4-5"), ("slower", "")]


def test_required_ids_takes_notes_or_ids():
    tab = [n("a", 0, 7, 0), n("b", 1, 7, 0)]
    assert required_ids(lambda t, k: [t[0]], tab, 1) == {"a"}
    assert required_ids(lambda t, k: ["b"], tab, 1) == {"b"}
    assert required_ids(None, tab, 1) is None


# ---------------------------------------------------------------- FakeLive
def test_fake_live_replays_the_judged_pass_at_real_speed():
    import fake_live
    from PySide6.QtCore import QCoreApplication
    QCoreApplication.instance() or QCoreApplication([])
    log = json.loads(LOG.read_text())
    clock = [100.0]
    live = fake_live.FakeLive(log, clock=lambda: clock[0])
    got = []
    live.noteJudged.connect(lambda e: got.append(dict(e)))
    live.start()
    assert live.running and live.songTime == log["from"]
    clock[0] += 2.0  # two wall seconds at 85 %: 1.7 s of song; only notes whose judgement is due by then
    live._tick()
    assert abs(live.songTime - (log["from"] + 1.7)) < 1e-6
    lat = log["latency_ms"] / 1000
    assert got and all(e["t"] + lat <= live.songTime + 1e-9 for e in got)
    assert all(e["t"] + lat > live.songTime for e in log["events"] if e["id"] not in {g["id"] for g in got} and e["verdict"] != "miss")
    clock[0] += 1000
    live._tick()  # past the end: every note judged once, the player stops
    assert not live.running and len(got) == len(log["events"]) == len({e["id"] for e in got})
    s = live.passStats
    right = sum(e["verdict"] in ("hit", "early", "late") for e in got)
    assert s["accuracy_pct"] == round(100 * right / len(got), 1) and s["best_streak"] >= s["streak"]


def test_make_log_is_seeded_and_leans_where_asked():
    import fake_live
    tab = [n(str(i), 1 + i * 0.125, 7, i % 5) for i in range(200)]
    a = fake_live.make_log(tab, seed=3, late_ms=20, bars=[0.0, 13.5], weak_bars=(1,))
    assert a == fake_live.make_log(tab, seed=3, late_ms=20, bars=[0.0, 13.5], weak_bars=(1,))
    r = hw.pass_result(a["events"], [0.0, 13.5])
    assert r["tendency"] == "late"
    assert r["bars"][0]["bar"] == 1  # the weak bar costs the most
    assert len(a["heard"]) == r["wrong"] > 0  # every wrong note was heard as something else


# ---------------------------------------------------------------- the view, offscreen
def test_the_view_flashes_says_and_shows_the_card():
    """HighwayView.qml on the real bridge and FakeLive (tests/qml_highway.py events): a seek judges the
    notes before it; a wrong note with a heard pitch says what was played and wanted; a late one says
    how late, with its arrow; the pass's end opens the card, whose next step runs a Practice action."""
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", OMP_NUM_THREADS="1")
    out = subprocess.run([sys.executable, str(HERE / "qml_highway.py"), "events"], env=env, capture_output=True, text=True, timeout=90)
    assert out.returncode == 0, out.stderr
    res = json.loads(out.stdout.strip().splitlines()[-1])
    assert res["errors"] == [], res["errors"]
    steps = {s["step"]: s for s in res["steps"]}
    assert steps["seek"]["streak"] not in ("", "0") or steps["seek"]["callout"]
    assert steps["seek"]["accuracy"].endswith("%") and steps["seek"]["accuracy"] != "— %"
    assert steps["wrong"]["callout"].startswith("PLAYED ") and "WANTED" in steps["wrong"]["callout"]
    assert steps["late"]["callout"] == "LATE 31 ms ▸"
    assert not steps["late"]["card"] and steps["finish"]["card"]
    r = steps["finish"]["results"]
    assert r["pass_no"] == 1 and r["total"] > 100 and 0 < r["accuracy"] < 100
    nxt = r["next"]["kind"]
    assert not steps["next"]["card"]
    expect = {"speed-up": [["faster", ""]], "slower": [["slower", ""]], "drill": [["loop", r["next"]["arg"]]]}
    assert steps["next"]["calls"] == expect.get(nxt, []), (nxt, steps["next"]["calls"])
    assert "Unable to assign" not in out.stderr and "TypeError" not in out.stderr, out.stderr


def test_reduced_motion_from_the_env_or_the_store(tmp_path, monkeypatch):
    monkeypatch.delenv("GUITARMOOD_REDUCED_MOTION", raising=False)
    b, _, _ = bridge(tmp_path, [n("0", 0.1, 7, 0)])
    assert not b.reducedMotion
    b.setReducedMotion(True)
    assert b.reducedMotion and json.loads((tmp_path / "highway.json").read_text())["reduced_motion"]
    monkeypatch.setenv("GUITARMOOD_REDUCED_MOTION", "0")
    assert not b.reducedMotion


def test_the_audit_hook_replays_a_pass_for_the_current_tab(tmp_path, monkeypatch):
    """app.py's GUITARMOOD_FAKE_LIVE (fake_live.attach_from_env): `live` is the FakeLive, the highway
    listens to it, stand-in levels at level 2, and AT=finish ends the pass: the card's results."""
    import fake_live
    from PySide6.QtCore import QCoreApplication, QObject

    app = QCoreApplication.instance() or QCoreApplication([])
    tab = [n(str(i), 0.1 + i * 0.25, 7, i % 3) for i in range(12)]
    b = Highway(load=lambda: section(tab), store=tmp_path / "highway.json", notes_for=None, max_level=0)

    class Ctx:
        def __init__(self):
            self.props = {}

        def setContextProperty(self, k, v):
            self.props[k] = v
    ctx = Ctx()
    feed = fake_live.attach_from_env(ctx, b, {"GUITARMOOD_FAKE_LIVE": "auto", "GUITARMOOD_FAKE_LIVE_AT": "finish",
                                              "GUITARMOOD_FAKE_LEVELS": "1", "GUITARMOOD_FAKE_LIVE_MS": "0"})
    assert ctx.props["live"] is feed and b.live is feed and b.level == 2 and b.view["ghosts"] == 6
    for _ in range(20):
        app.processEvents()
    assert b.results["pass_no"] == 1 and b.results["total"] == 6
    assert fake_live.attach_from_env(ctx, b, {}) is None
    assert isinstance(feed, QObject)


def test_tunings_six_or_seven_strings_from_the_tab():
    t = hw.tuning(None)  # the JP70's B standard, by default only
    assert t["n"] == 7 and t["names"] == ["e", "B", "G", "D", "A", "E", "B"] and t["midi"][0] == 64 and t["label"] == "B E A D G B E"
    c = hw.tuning([36, 43, 48, 53, 57, 62])  # six-string C standard, low to high
    assert c["n"] == 6 and c["names"] == ["D", "A", "F", "C", "G", "C"] and c["midi"] == [62, 57, 53, 48, 43, 36]
    assert c["label"] == "C G C F A D"
    d = hw.tuning("D A D G B E")  # names only: no pitches, so a heard note is named, not fretted
    assert d["names"] == ["E", "B", "G", "D", "A", "D"] and d["midi"] == [None] * 6
    assert hw.tuning({"midi": [40, 45, 50, 55, 59, 64]})["names"][0] == "e"
    eb = hw.tuning(["Eb", "Ab", "Db", "Gb", "Bb", "Eb"])  # NOTES' spelling: flats for Eb, Ab, Bb; C#, F# sharp
    assert eb["names"] == ["eb", "Bb", "F#", "C#", "Ab", "Eb"] and eb["label"] == "Eb Ab C# F# Bb Eb"
    assert hw.tuning("D# G# C# F# A# D#")["names"] == eb["names"]  # a name given the other way is spelled NOTES' way


def test_the_highway_and_notes_name_a_c_standard_tabs_strings_alike(tmp_path):
    """D106 follow-up: a real tab in C standard (D107) read "c G D# A# F C" on the highway and "c G Eb Bb F C"
    in NOTES. Both now spell it NOTES' way, from the bridge's view to the chip and a heard note's name."""
    from guitarmood.board import qr  # noqa: F401 - puts the rig repo on sys.path
    import tabs
    c_std = [60, 55, 51, 46, 41, 36]  # string 1 first, as NOTES keeps it: C F Bb Eb G C, low to high
    assert tabs.tuning_name(c_std) == "C standard"
    b = Highway(load=lambda: {**section([n("a", 0.1, 6, 3)]), "tuning": c_std[::-1], "source": "file"},
                store=tmp_path / "h.json", notes_for=None, max_level=0)
    b.refresh()
    assert b.view["names"] == tabs.labels(c_std) == ["c", "G", "Eb", "Bb", "F", "C"]
    assert b.view["tuning"] == "C F Bb Eb G C"
    assert list(hw.NAMES) == list(tabs.NAMES)  # every pitch class, the same spelling
    qml = (Path(hw.__file__).parent / "qml/HighwayView.qml").read_text()
    assert 'function noteName(m) { return ' + json.dumps(list(tabs.NAMES)).replace('","', '", "') in qml


def test_the_bridge_draws_the_songs_own_strings_and_says_an_auto_tab_is_guessed(tmp_path):
    tab = [n("a", 0.1, 6, 3), n("b", 0.3, 7, 0)]  # a string 7 on a six-string tuning isn't drawn
    b = Highway(load=lambda: {**section(tab), "tuning": [36, 43, 48, 53, 57, 62], "source": "file"},
                store=tmp_path / "h.json", notes_for=None, max_level=0)
    b.refresh()
    v = b.view
    assert v["strings"] == 6 and v["names"][-1] == "C" and [g["id"] for g in v["notes"]] == ["a"]
    assert v["source"] == "file" and not v["guessed"]
    b.load = lambda: {**section(tab), "source": "auto"}
    b.refresh()
    assert b.view["strings"] == 7 and b.view["guessed"]


@pytest.mark.parametrize("level", [1, 2, 3])
def test_the_level_chip_counts_the_notes_asked_for_and_the_faint_ones(level, tmp_path):
    """The chip says how many notes this level asks for, of the Section's: required + ghosted = every note,
    and only the ones the level leaves out are ghosted (FakeLive's stand-in levels: every 4th, every other, all)."""
    import fake_live
    log = HERE / "fixtures/live-pass.json"
    tab = json.loads(log.read_text())["tab"]
    want = len(fake_live.every_other(tab, level))
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", OMP_NUM_THREADS="1")
    out = subprocess.run([sys.executable, str(HERE / "qml_highway.py"), "snap", str(tmp_path / "s.png"), "1280x800", "9.3",
                          "--log", str(log), "--level", str(level)], env=env, capture_output=True, text=True, timeout=90)
    assert out.returncode == 0, out.stderr
    res = json.loads(out.stdout.strip().splitlines()[-1])
    assert res["required"] == want and res["ghosts"] == res["notes"] - want and res["notes"] == len(tab)
    assert res["levelChip"] == f"Level {level}: {want} of {len(tab)} notes"
    assert level < 3 or res["ghosts"] == 0


def test_no_bar_grid_means_no_drill_step():
    """Before the Section's beats are analysed (J's recording has none), every note is in "bar 1":
    the card names no costly bar and doesn't offer to drill the whole pass."""
    events = [{"id": str(i), "t": 0.1 + i * 0.2, "verdict": "miss" if i % 4 == 0 else "hit", "dt_ms": 3.0} for i in range(20)]
    r = hw.pass_result(events, [], speed=100, level=5, max_level=5)
    assert r["bars"] == [] and r["next"]["kind"] != "drill"


def test_js_recorded_judge_output_replays_through_the_bridge(tmp_path):
    """Agent J's live-pass.jsonl ({at, kind, data} a line, live_bridge's recording) through fake_live.from_jsonl:
    two passes, each with J's own passEnded; the highway's cards carry J's accuracy (right / judged)."""
    import fake_live
    from PySide6.QtCore import QCoreApplication
    src = HERE / "fixtures/live-pass.jsonl"
    if not src.exists():
        pytest.skip("J's recording lands with PR #127")
    QCoreApplication.instance() or QCoreApplication([])
    log = fake_live.from_jsonl(src)
    assert len(log["passes"]) == 2 and all(p.get("ended") for p in log["passes"])
    assert all(e["due"] >= log["from"] for p in log["passes"] for e in p["events"])
    feed = fake_live.FakeLive(log)
    tab = log["tab"]
    b = Highway(load=lambda: {**section(tab), "loop": log["loop"]}, store=tmp_path / "h.json", notes_for=None, max_level=0)
    b.refresh()
    b.set_live(feed)
    cards = []
    b.resultsChanged.connect(lambda: cards.append(dict(b.results)))
    feed.finish()
    assert len(cards) == 1 and cards[0]["accuracy"] == round(log["passes"][0]["ended"]["accuracy_pct"])
    assert cards[0]["total"] == log["passes"][0]["ended"]["judged"] and not cards[0]["partial"]


def test_the_highway_follows_the_live_judges_level_and_its_pass_end(tmp_path):
    """J's live: its own level moves (the adaptive step) -> the highway redraws at it; passEnded, not a
    guess, ends the pass, its stats the card's (accuracy = right / judged, partial as J says)."""
    from PySide6.QtCore import Property, QCoreApplication, QObject, Signal
    QCoreApplication.instance() or QCoreApplication([])

    class Live(QObject):
        noteJudged = Signal("QVariantMap")
        passEnded = Signal("QVariantMap")
        changed = Signal()
        runningChanged = Signal()

        def __init__(self):
            super().__init__()
            self._level = 3
            self.calls = []

        @Property(int, notify=changed)
        def level(self):
            return self._level

        def setLevel(self, n):
            self.calls.append(("level", n))

        def setWait(self, on):
            self.calls.append(("wait", on))

    tab = [n(str(i), 0.1 + i * 0.25, 7, 0) for i in range(8)]
    asked = lambda t, level: [x for x in t if int(x["id"]) % (2 ** (3 - level)) == 0]  # noqa: E731
    live = Live()
    b = Highway(live=live, load=lambda: section(tab), store=tmp_path / "h.json", notes_for=asked, max_level=3)
    b.refresh()
    assert b.level == 3 and b.view["required"] == 8  # a new Section starts at the judge's level
    live._level = 1
    live.changed.emit()
    assert b.level == 1 and b.view["required"] == 2
    for e in judged(["hit", "miss"])[:2]:
        live.noteJudged.emit({**e, "id": str(int(e["id"]) * 4), "pass": 1})
    assert not b.results  # every note asked for is judged, but J says when the pass ends
    live.passEnded.emit({"accuracy_pct": 50.0, "best_streak": 1, "pass": 1, "partial": False, "level": 1})
    assert b.results["accuracy"] == 50 and b.results["total"] == 2 and not b.results["partial"]


def test_the_card_has_one_bare_percent_and_the_top_row_agrees(tmp_path):
    """D106 follow-up: the results card read "PASS 1 · 85 % · LEVEL 2" beside a big "84 %", two scores
    at a glance. Now every % on the card but the big accuracy sits next to SPEED, the best and its
    difference are in the accuracy's own points, and the heads-up row's accuracy is the card's."""
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", OMP_NUM_THREADS="1")
    out = subprocess.run([sys.executable, str(HERE / "qml_highway.py"), "snap", str(tmp_path / "s.png"), "1920x1080", "finish",
                          "--log", str(LOG), "--level", "2", "--best", "80"], env=env, capture_output=True, text=True, timeout=90)
    assert out.returncode == 0, out.stderr
    res = json.loads(out.stdout.strip().splitlines()[-1])
    assert res["errors"] == [] and res["card"], res["errors"]
    texts = res["cardTexts"]
    big = [t for name, t in texts if name == "resultsAccuracy"]
    assert big == [f"{res['results']['accuracy']} %"] and res["top"] == big[0]
    rest = [t for name, t in texts if name not in ("resultsAccuracy", "resultsAccuracyTiny")]
    assert [t for t in rest if bare_percents(t)] == []
    named = dict(texts)
    assert named["resultsAt"] == f"{res['results']['speed']} % speed, level 2"
    assert named["resultsBest"].endswith("your best of 80")  # the fact was on the card, in points
    assert not any("score" in t.lower() and "%" in t for t in rest)
    assert not any(" · " in t for t in rest)  # laid out, not joined (D119)


def test_a_record_gets_its_moment_and_the_number_ends_on_the_truth(tmp_path):
    r = run_view("snap", tmp_path / "s.png", "1440x900", "finish", "--best", "60")
    named = dict(r["cardTexts"])
    assert named["resultsTitle"] == "New best" and named["resultsAccuracy"] == f"{r['results']['accuracy']} %"
    assert named["resultsBest"] == f"{r['results']['delta']} better than your best of 60"


def test_the_zoom_is_kept_and_the_lanes_speed_buttons_are_practices(tmp_path):
    b, _, calls = bridge(tmp_path, [n("0", 0.1, 7, 0)])
    assert b.bars == 0  # unset: the view picks
    b.setBars(4)
    assert b.bars == 4 and json.loads((tmp_path / "highway.json").read_text())["bars"] == 4
    b.nudgeSpeed(-1)
    b.nudgeSpeed(1)
    assert [c[0] for c in calls][-2:] == ["slower", "faster"]


# ---------------------------------------------------------------- the game's feel (D119)
def run_view(*args):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", OMP_NUM_THREADS="1")
    out = subprocess.run([sys.executable, str(HERE / "qml_highway.py"), *map(str, args)], env=env, capture_output=True, text=True, timeout=90)
    assert out.returncode == 0, out.stderr
    res = json.loads(out.stdout.strip().splitlines()[-1])
    assert res["errors"] == [] and "TypeError" not in out.stderr and "ReferenceError" not in out.stderr, (res["errors"], out.stderr)
    return res


def test_a_chord_is_named_only_when_its_notes_say_so():
    midi = [64, 59, 55, 50, 45, 40, 35]
    assert [hw.chord_name(x) for x in ([40, 47, 52], [45, 52], [40, 47, 52, 55], [48, 52, 55], [40, 44], [40], [None, 47])] \
        == ["E5", "A5", "Em", "C", "", "", ""]
    tab = [n("a", 1.0, 7, 5), n("b", 1.0, 6, 7),   # E5
           n("c", 2.0, 7, 5), n("d", 2.0, 6, 7),   # E5 again: not announced twice
           n("e", 3.0, 7, 7), n("f", 3.0, 6, 9),   # F#5
           n("g", 9.0, 7, 7), n("h", 9.0, 6, 9)]   # after a rest: said again
    gems = hw.lane_notes(tab)
    got = hw.named(hw.chords(gems), gems, midi, [1.0, 9.02])
    assert [(c["name"], c["fresh"], c["onBar"]) for c in got] == [("E5", True, True), ("E5", False, False), ("F#5", True, False), ("F#5", True, True)]
    assert [c["clear"] for c in got[:3]] == [2.0, 1.0, 6.0]  # the time its name has before the next one


def test_a_clean_run_lights_the_stage_and_answers_at_the_line(tmp_path):
    """At real speed, every note right: the line pulses on the beat, held notes burn down, 50 in a row is the third
    light, and the hand's move is counted in beats. Nothing here judges: the verdicts are FakeLive's."""
    r = run_view("film", tmp_path, "1280x800", 4, 3.5, "--skill", 1, "--fps", 12)
    assert r["beat"] > 0.1 and r["burn"] >= 1 and r["streak"] >= 50 and r["tier"] == 3 and r["pips"] >= 1


def test_the_metronome_says_why_it_is_silent_and_its_sound_is_there_on_a_narrow_window(tmp_path):
    why = "No steady beat here to click on"
    r = run_view("snap", tmp_path / "a.png", "760x900", 5, "--met", why)
    assert r["metError"] == why and "metronomeSound" not in r["tools"] and "toolsMore" in r["tools"]
    r = run_view("snap", tmp_path / "b.png", "760x900", 5, "--met", "--more", "--level", 2)
    assert r["metError"] == "" and {"levelStep", "waitButton", "metronomeSound", "metronomeLevel", "toolsMore"} == set(r["tools"])
    assert r["toolsInside"]
