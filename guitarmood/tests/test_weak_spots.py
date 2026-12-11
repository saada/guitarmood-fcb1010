"""Weak spots (weak_spots.py, experiments D71): each pass's notes kept beside it, folded across passes
into the bars the owner keeps missing, and DRILL WEAK SPOTS looping them at a speed they come out
clean at. Fake players and scorers, synthetic passes; nothing plays aloud."""

import csv
import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
from test_coaching import GRID, ClickPlayer, LoudCapture, with_first_note
from test_coach import SR, _render, _wav
from test_practice import drain, make, section, wait_for  # noqa: F401 - section is a fixture

from guitarmood.board import qr  # noqa: F401 - puts the rig repo on sys.path

import coach  # noqa: E402
import practice  # noqa: E402
import practice_coach as pc  # noqa: E402
import weak_spots as ws  # noqa: E402

# the fixture Section's bars (GRID: a beat every 0.5 s from 321, a bar every 2 s; the first note at 322)
S = {"name": "As I Am solo", "cue": 321.0, "first_note": 322.0, "end": 368.0}
STARTS = pc.bars(GRID, S)  # 321, 323, 325, ...


def record(miss_bars=(), late_bars=(), wrong_bars=(), speed=1.0, pitch_ok=0.7, miss_every=1, name="p"):
    """A pass's notes file: 4 notes a bar (on the beats) over the fixture's bars 0-5; notes in
    miss_bars missed (every miss_every-th), late_bars 30 ms late, wrong_bars on the wrong pitch."""
    r = {"v": ws.NOTES_VERSION, "pass": name, "speed": speed, "pitch_ok": pitch_ok, "t": [], "bar": [], "beat": [],
         "midi": [], "ms": [], "ok": []}
    for b in range(6):
        for k in range(4):
            t = round(STARTS[b] + 0.5 * k, 3)
            r["t"].append(t)
            r["bar"].append(b)
            r["beat"].append(k + 1.0)
            r["midi"].append(52)
            missed = b in miss_bars and k % miss_every == 0
            r["ms"].append(None if missed else (30.0 if b in late_bars else 4.0))
            r["ok"].append(None if missed else b not in wrong_bars)
    return r


# ---------------------------------------------------------------- one pass's notes
@pytest.mark.skipif(not shutil.which("uv"), reason="needs uv")
def test_a_scored_pass_keeps_every_expected_note(tmp_path):
    """coach.py --notes on a synthetic pass with known misses, late notes and wrong pitches: each
    expected note comes back hit or missed, its timing and its pitch verdict, on the Section's bars."""
    rng = np.random.default_rng(11)
    times = np.round(np.arange(3.0, 13.0, 0.25), 3)  # 8ths at 120 bpm, 40 notes
    midis = np.array([45, 52, 57, 52] * 10)
    _wav(tmp_path / "stem.wav", _render(times, midis, 15.0, rng, distort=True))
    drop = np.zeros(len(times), bool)
    drop[[6, 7, 20]] = True  # three notes missed
    late = np.zeros(len(times))
    late[[12, 30]] = 0.030  # two notes 30 ms late (song time)
    played = midis.copy()
    played[[25, 33]] += 5  # two on the wrong pitch class (a fourth up)
    cue, speed, lat = 1.0, 0.8, 0.100
    keep = ~drop
    di_t = (times[keep] + late[keep] - cue - lat) / speed
    _wav(tmp_path / "di.wav", _render(di_t, played[keep], (13.5 - cue) / speed, rng))
    sec = {"name": "test", "record": str(tmp_path / "song.wav"), "cue": cue, "first_note": 3.0, "end": 13.0}
    (tmp_path / "section.json").write_text(json.dumps(sec))
    p = subprocess.run(["uv", "run", "--quiet", str(Path(coach.__file__)), "score", str(tmp_path / "di.wav"),
                        str(tmp_path / "section.json"), str(speed), "--stem", str(tmp_path / "stem.wav"), "--notes"],
                       capture_output=True, text=True, timeout=180)
    assert p.returncode == 0, p.stderr
    r = json.loads(p.stdout)
    grid = {"beats": [round(3.0 + 0.5 * k, 3) for k in range(22)], "downbeats": [round(3.0 + 2.0 * k, 3) for k in range(6)]}
    rec = ws.pass_notes(r, grid, sec, {"pass": "x"})
    assert len(rec["t"]) == pytest.approx(len(times), abs=1)
    near = lambda t: int(np.argmin(np.abs(np.array(rec["t"]) - t)))  # noqa: E731
    missed = {k for k, t in enumerate(times) if rec["ms"][near(t)] is None}
    assert {6, 7, 20} <= missed and len(missed) <= 4
    for k in (12, 30):  # 30 ms late against the pass's own centre
        assert rec["ms"][near(times[k])] == pytest.approx(30, abs=10)
    others = [abs(rec["ms"][near(t)]) for k, t in enumerate(times) if rec["ms"][near(t)] is not None and k not in (12, 30)]
    assert np.median(others) < 6
    assert rec["ok"][near(times[25])] is False and rec["ok"][near(times[33])] is False
    assert sum(o is False for o in rec["ok"]) <= 4
    assert rec["bar"][near(times[0])] == 0 and rec["bar"][near(times[-1])] == 4  # 3-5 s is bar 0
    assert rec["beat"][near(3.75)] == pytest.approx(2.5, abs=0.05)
    assert rec["speed"] == speed and "pitch_ok" in rec


def test_notes_files_are_kept_beside_the_pass_and_pruned(tmp_path):
    folder = tmp_path / "passes" / "x"
    for k in range(5):
        ws.save(folder / f"2026010{k}-000000.wav", record(name=f"2026010{k}-000000"))
    assert len(list(folder.glob("*.notes.json"))) == 5
    loaded = ws.load(folder)
    assert [r["pass"] for r in loaded] == [f"2026010{k}-000000" for k in (4, 3, 2, 1, 0)]  # newest first
    size = (folder / "20260100-000000.notes.json").stat().st_size
    assert size < 4000  # small: history can build up


# ---------------------------------------------------------------- many passes
def test_bars_are_ranked_by_the_notes_missed_in_them():
    recs = [record(miss_bars=(2,), late_bars=(4,), wrong_bars=(5,), name=f"p{k}") for k in range(5)]
    recs[0] = record(miss_bars=(2, 1), name="p0")  # the newest pass also misses bar 1
    agg = ws.aggregate(recs, STARTS, S["end"])
    bars = {b["bar"]: b for b in agg["bars"]}
    assert bars[2]["miss"] == 1.0 and bars[0]["miss"] == 0.0
    assert 0 < bars[1]["miss"] < 0.5  # one pass in five, the newest weighted most
    assert bars[4]["abs_ms"] > bars[0]["abs_ms"] and bars[5]["wrong"] > 0.5
    assert [b["bar"] for b in ws.ranked(agg)] == [2, 1]  # timing and pitch don't rank (D71)
    assert all(b["ready"] and b["passes"] == 5 for b in agg["bars"])


def test_weak_spots_wait_for_enough_passes_and_skip_misaligned_ones():
    recs = [record(miss_bars=(3,), name=f"p{k}") for k in range(ws.MIN_PASSES - 1)]
    recs.append(record(miss_bars=(0, 1, 2), pitch_ok=0.18, name="off"))  # aligned a note off (D63)
    agg = ws.aggregate(recs, STARTS, S["end"])
    assert agg["passes"] == ws.MIN_PASSES - 1 and agg["skipped"][0][0] == "off"
    assert ws.ranked(agg) == []  # not ready
    agg = ws.aggregate(recs + [record(miss_bars=(3,), name="more")], STARTS, S["end"])
    assert [b["bar"] for b in ws.ranked(agg)] == [3]


def test_a_drilled_loop_does_not_push_the_other_bars_out():
    full = [record(miss_bars=(4,), name=f"full{k}") for k in range(5)]
    drilled = []
    for k in range(30):  # bar 4 looped 30 times since
        r = record(name=f"loop{k}")
        keep = [i for i, b in enumerate(r["bar"]) if b == 4]
        drilled.append({**r, **{c: [r[c][i] for i in keep] for c in ("t", "bar", "beat", "midi", "ms", "ok")}})
    agg = ws.aggregate(drilled + full, STARTS, S["end"])
    bars = {b["bar"]: b for b in agg["bars"]}
    assert bars[0]["ready"] and bars[0]["passes"] == 5
    assert bars[4]["miss"] == 0.0 and bars[4]["passes"] == ws.RECENT  # its own newest passes only


def test_missed_notes_are_marked_for_the_tab(tmp_path):
    folder = tmp_path / "p"
    for k in range(4):
        ws.save(folder / f"2026010{k}-000000.wav", record(miss_bars=(2,), miss_every=2, name=f"2026010{k}-000000"))
    st = ws.status(folder, STARTS, S["end"], GRID["beats"])
    assert st["top"] == [2] and st["need"] == 0
    assert [m["t"] for m in st["marks"]] == [STARTS[2], STARTS[2] + 1.0]  # beats 1 and 3 of bar 3
    assert st["marks"][0]["beat"] == 1.0
    assert {b["bar"]: b["level"] for b in st["bars"]}[2] == 3 and {b["bar"]: b["level"] for b in st["bars"]}[0] == 0


# ---------------------------------------------------------------- the drill
def test_the_drill_loops_the_worst_bar_and_a_weak_neighbour_at_a_clean_speed():
    recs = [record(miss_bars=(3,), name="a", speed=0.9)] * 2 + [record(miss_bars=(3, 4), miss_every=2, name="b", speed=0.9)] * 2
    agg = ws.aggregate(recs, STARTS, S["end"])
    d = ws.drill(recs, agg, STARTS, S["end"])
    assert d["loop"] == [3, 4] and d["bars"] == [3, 4]
    assert d["clean_at"] is None and d["played_at"] == 0.9 and d["speed"] == 0.8  # never clean: 10 % under
    # clean there once at 0.7 (and played slower since): the fastest clean speed
    recs2 = [record(name="c", speed=0.7)] + [record(miss_bars=(3,), name="s", speed=0.6)] + recs
    d = ws.drill(recs2, ws.aggregate(recs2, STARTS, S["end"]), STARTS, S["end"])
    assert d["clean_at"] == 0.7 and d["speed"] == 0.7


def test_the_drill_never_goes_under_the_slowest_speed():
    recs = [record(miss_bars=(1,), name=f"p{k}", speed=0.55) for k in range(4)]
    d = ws.drill(recs, ws.aggregate(recs, STARTS, S["end"]), STARTS, S["end"], clamp=practice.clamp_speed)
    assert d["loop"] == [1, 1] and d["speed"] == 0.5


def _passes(section, recs):
    folder = section.with_name("passes") / practice.slug(practice.load_section(section)["name"])
    for k, r in enumerate(recs):
        ws.save(folder / f"2026010{k}-000000.wav", {**r, "pass": f"2026010{k}-000000"})
    return folder


def test_drill_weak_spots_hands_practice_the_loop_speed_and_trainer(section):
    with_first_note(section)
    pc.fetch_grid(practice.load_section(section), section.with_name("grids"), run=lambda cmd, **kw: subprocess.CompletedProcess(
        cmd, 0, json.dumps(GRID) + "\n", ""))
    p = make(section, player=ClickPlayer)
    assert "need 4 scored passes" in p.press("drill")
    _passes(section, [record(miss_bars=(3,), name="x", speed=1.0)] * 4)
    st = practice.coach_status(section)
    assert st["weak"]["top"] == [3] and st["weak"]["drill"]["loop"] == [3, 3]
    text = p.press("drill")
    assert text == "Drill: bar 4 at 90 % (not clean yet at 100 %) · trainer on"
    drain(p)
    assert p.on and ClickPlayer.made[-1].args[1:4] == (325.0, 329.0, 0.9)  # one bar of run-in, then bar 4
    st = practice.coach_status(section)
    assert st["loop"] == [3, 3] and st["trainer"] and st["speed"] == 0.9
    # pressed again while playing: the same loop restarts, nothing else changes
    p.press("drill")
    drain(p)
    assert p.on and ClickPlayer.made[-1].args[1:4] == (325.0, 329.0, 0.9)
    p.close()


def test_a_scored_pass_leaves_its_notes_and_the_log_points_at_them(section):
    with_first_note(section)
    pc.fetch_grid(practice.load_section(section), section.with_name("grids"), run=lambda cmd, **kw: subprocess.CompletedProcess(
        cmd, 0, json.dumps(GRID) + "\n", ""))
    seen = []

    def scorer(wav, s, speed, latency_ms=None, hint_ms=None):
        seen.append(s)
        notes = [{"t": 321.5, "midi": 52, "ms": None, "ok": None}, {"t": 322.0, "midi": 52, "ms": 12.0, "ok": True},
                 {"t": 322.5, "midi": 55, "ms": -8.0, "ok": False}]
        return {"score": 50.0, "clean": False, "expected": 3, "hit": 2, "missed": 1, "extra": 0, "pitch_ok": 0.6,
                "timing": {"within_25ms": 1.0}, "latency_ms": -200.0, "latency_confidence": 0.1, "bars": [],
                "notes": notes, "extras": [323.2]}

    p = make(section, player=ClickPlayer, capture=LoudCapture, scorer=scorer)
    p.press("loop", "0-0")  # 2 s: a pass every 4 s at half speed
    p.press("practice")
    wait_for(lambda: section.with_name("practice-log.jsonl").is_file(), timeout=15)
    p.close()
    entry = json.loads(section.with_name("practice-log.jsonl").read_text().splitlines()[0])
    assert "notes" not in entry and "extras" not in entry  # the log stays one small line a pass
    folder = section.with_name("passes") / "as-i-am-solo"
    assert (folder / f"{entry['pass']}.wav").is_file()
    rec = json.loads((folder / f"{entry['pass']}.notes.json").read_text())
    assert rec["t"] == [321.5, 322.0, 322.5] and rec["ms"] == [None, 12.0, -8.0] and rec["ok"] == [None, True, False]
    assert rec["bar"] == [0, 0, 0] and rec["beat"] == [2.0, 3.0, 4.0] and rec["loop"] == [0, 0]
    assert seen[0]["cue"] == 321.0 and seen[0]["end"] == 323.0
    assert "extras" not in rec


# ---------------------------------------------------------------- the experiment's code path (D71)
def _repeat():
    path = Path(practice.__file__).parent / "experiments" / "d71" / "repeat.py"
    spec = importlib.util.spec_from_file_location("d71_repeat", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_repeatability_analysis_on_a_tiny_fixture(tmp_path):
    """Eight passes that always miss bar 2 and sometimes bar 4, by chance elsewhere: the halves agree
    on bar 2, rho is high, and the worst bar of 3 passes is in the other 3's worst three."""
    rng = np.random.default_rng(3)
    rows = []
    for k in range(8):
        r = record(miss_bars=(2,) + ((4,) if k % 4 in (1, 2) else ()), miss_every=2 if k % 3 else 1, name=f"p{k}")
        r["ms"] = [m if m is None or rng.random() > 0.05 else None for m in r["ms"]]
        for i, t in enumerate(r["t"]):
            rows.append({"section": "itnog-unison-1", "pass": f"2026010{k}-000000", "t": t, "bar": r["bar"][i],
                         "beat": r["beat"][i], "midi": 52, "hit": int(r["ms"][i] is not None), "ms": r["ms"][i],
                         "ok": "" if r["ok"][i] is None else int(r["ok"][i])})
    src = tmp_path / "notes.csv"
    with open(src, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    rep = _repeat()
    recs, control = rep.read(src)
    assert len(recs) == 8 and control is None
    summary, bars, need, flags, reg = rep.analyse(recs, draws=40)
    miss = next(s for s in summary if s["level"] == "bar" and s["metric"] == "miss")
    assert miss["odd_even_rho"] > 0.5 and miss["odd_even_top3_shared"] >= 2
    n3 = next(x for x in need if x["metric"] == "miss" and x["n"] == 3)
    assert n3["disjoint_top1_in_other_top3"] > 0.9
    assert max(bars, key=lambda b: b["miss"])["bar"] == 3  # bar index 2, counted from 1
    assert rep.spearman([1, 2, 3, 4], [10, 20, 30, 40]) == pytest.approx(1.0)
    assert rep.spearman([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1.0)
