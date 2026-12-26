"""The mini-games (experiments D111): NOTE HUNT, POCKET and SHAPE SHIFTER, judged from the guitar's DI by the
live judge's onsets and pitch. Every test is hermetic: scripted onsets, or synthesised audio through the real
worker loop in a thread; no capture, no mpv, no FCB, never the owner's scores (conftest's GUITARMOOD_MINIGAMES)."""

import json
import os
import random
import threading
import time

import numpy as np
import pytest

from guitarmood import minigames as mg
from guitarmood import minigames_bridge as mb
from guitarmood.board import Board, qr

import live_judge as lj  # noqa: E402 - the rig repo, on sys.path through .board

router = qr.fcb_router
SR = lj.SR


# ---------------------------------------------------------------- sound for the detection tests
def tone(midi, dur=0.8, amp=0.25, rng=None):
    """A plucked-string stand-in: six decaying harmonics after a short noise click."""
    rng = rng or np.random.default_rng(1)
    t = np.arange(int(dur * SR)) / SR
    f = 440.0 * 2 ** ((midi - 69) / 12)
    x = sum((0.6 ** (h - 1)) * np.sin(2 * np.pi * f * h * t) * np.exp(-t * (2.5 + h)) for h in range(1, 7))
    x[: int(0.004 * SR)] += rng.normal(0, 0.3, int(0.004 * SR))
    return (amp * x / np.abs(x).max()).astype(np.float32)


def mix(notes, total):
    """notes: [(start s, midi)] rung on into each other."""
    out = np.zeros(int(total * SR), np.float32)
    for at, m in notes:
        y = tone(m, 1.2)
        i = int(at * SR)
        out[i:i + len(y)] += y[: len(out) - i]
    return out + np.random.default_rng(3).normal(0, 1e-4, len(out)).astype(np.float32)


# ---------------------------------------------------------------- names and chords
def test_note_names_and_chord_spelling():
    assert mg.pc_of("Bb") == mg.pc_of("A#") == 10 and mg.pc_of("C") == 0
    assert mg.chord("D")["notes"] == ["D", "F#", "A"]
    assert mg.chord("Bb")["notes"] == ["Bb", "D", "F"]  # spelled by letter, never A# D F
    assert mg.chord("Am")["classes"] == [9, 0, 4]
    seven = mg.open_strings(mg.STANDARD7)
    assert [s["name"] for s in seven] == ["E", "B", "G", "D", "A", "E", "B"]  # string 1 is the highest
    assert seven[-1]["midi"] == 35 and seven[0]["n"] == 1
    assert [mg.multiplier(c) for c in (0, 4, 5, 9, 13, 40)] == [1, 1, 2, 3, 4, 4]  # x2 from the 5th in a row


def test_the_games_names_are_our_own():
    """The brief: no product's names or mode names, only GuitarMood's own words."""
    banned = ("guitarcade", "riff repeater", "score attack", "nonstop", "star power", "rock meter", "master mode",
              "session mode", "dynamic difficulty", "rocksmith", "guitar hero", "rock band", "yousician")
    words = " ".join([g["name"] + " " + g["rule"] + " " + g["short"] for g in mg.GAMES] +
                     [w for pair in mg.JOB_WORDS.values() for w in pair]).lower()
    assert not [b for b in banned if b in words]
    assert mg.IDS == ["hunt", "pocket", "shapes"] and all(60 <= g["seconds"] <= 90 for g in mg.GAMES)


# ---------------------------------------------------------------- NOTE HUNT
def hunt(**kw):
    r = mg.Hunt(rng=random.Random(4), **kw)
    r.begin(100.0)
    return r


def test_hunt_any_octave_scores_and_the_timer_shortens_with_the_streak():
    r = hunt()
    limits = []
    for k in range(5):
        pc = r.target["pc"]
        limits.append(r.target["limit"])
        at = 100.5 + k
        (e,) = r.onset({"midi": 36 + 12 * (k % 3) + pc + 0.3, "pluck_at": at}, at + 0.1)
        assert e["kind"] == "hit" and e["text"] == "Found " + mg.NAMES[pc] and e["latency_ms"] == 100.0
    assert limits == [6.0, 5.65, 5.3, 4.95, 4.6]
    assert r.combo == 5 and r.hits == 5 and r.score > 5 * 100


def test_hunt_wrong_note_breaks_the_combo_and_a_timeout_is_a_miss():
    r = hunt()
    pc = r.target["pc"]
    r.onset({"midi": 48 + pc, "pluck_at": 100.4}, 100.5)
    (w,) = r.onset({"midi": 48 + (r.target["pc"] + 1) % 12, "pluck_at": 100.9}, 101.0)
    assert w["kind"] == "wrong" and r.combo == 0 and r.wrong == 1
    assert r.onset({"midi": None, "pluck_at": 101.1}, 101.2) == []  # unread: no verdict
    assert r.onset({"midi": 50, "pluck_at": 99.0}, 101.2) == []      # played before the target showed
    due = r.next_deadline()
    (m,) = r.tick(due)
    assert m["kind"] == "miss" and r.streak == 0 and r.target["limit"] == mg.HUNT_LIMIT
    assert r.tick(r.ends)[-1]["kind"] == "over" and r.over and r.onset({"midi": 50}, r.ends + 1) == []


def test_hunt_on_a_string_wants_the_pitch_on_that_string():
    r = hunt(options={"string": True})
    s, pc = r.target["string"], r.target["pc"]
    low = s["midi"] + (pc - s["midi"]) % 12
    below = low - 12 if low - 12 < s["midi"] else None
    if below is not None:
        (w,) = r.onset({"midi": below, "pluck_at": 100.2}, 100.3)
        assert w["kind"] == "wrong" and "ISN'T ON THE" in w["text"]
    (h,) = r.onset({"midi": low, "pluck_at": 100.4}, 100.5)
    assert h["kind"] == "hit"
    assert mg.best_key("hunt", {"string": True}) == "hunt:string" and mg.best_key("pocket", {"string": True}) == "pocket"


# ---------------------------------------------------------------- POCKET
def test_pocket_beats_ramp_and_count_in():
    beats = mg.beat_plan(75)
    assert [b["count"] for b in beats[:5]] == [True] * 4 + [False]
    assert beats[4]["bpm"] == mg.POCKET_START_BPM and max(b["bpm"] for b in beats) <= mg.POCKET_MAX_BPM
    assert beats[4 + mg.POCKET_EVERY]["bpm"] == mg.POCKET_START_BPM + mg.POCKET_STEP_BPM
    gaps = np.diff([b["t"] for b in beats])
    assert np.allclose(gaps[4], 60 / mg.POCKET_START_BPM) and gaps[-1] < gaps[4]
    x = mg.click_track(beats[:6])
    assert x.dtype == np.float32 and 0.1 < np.abs(x).max() < 0.25  # -14 dBFS blips


def pocket():
    r = mg.Pocket(seconds=30, rng=random.Random(1))
    r.begin(0.0)
    return r


def test_pocket_tight_ok_off_and_miss():
    r = pocket()
    b = [x for x in r.beats if not x["count"]]
    assert r.onset({"t": r.beats[1]["t"], "db": -20, "env": 5}, 1) == []  # the count-in is for listening
    (t,) = r.onset({"t": b[0]["t"] + 0.010, "pluck_at": 1.0, "db": -20, "env": 5}, 1.09)
    (o,) = r.onset({"t": b[1]["t"] - 0.045, "db": -20, "env": 5}, 2)
    assert (t["kind"], t["points"], o["kind"], o["points"]) == ("tight", 300, "ok", 100)
    assert t["text"] == "Tight 10 ms late" and o["text"] == "OK 45 ms early"
    assert r.onset({"t": b[1]["t"] + 0.01, "db": -20, "env": 5}, 2) == []  # the beat's taken: a strum's tail
    mid = (b[2]["t"] + b[3]["t"]) / 2
    assert r.onset({"t": mid, "db": -50, "env": 9}, 3) == []    # under the floor: hiss
    assert r.onset({"t": mid, "db": -20, "env": 0.1}, 3) == []  # a weak onset between beats: a ring
    assert r.onset({"t": b[1]["t"] + 0.2, "db": -26, "env": 3}, 2) == []  # the stroke before ringing on, 6 dB down
    (x,) = r.onset({"t": mid, "db": -20, "env": 3}, 3)
    assert x["kind"] == "off" and r.combo == 0 and r.extra == 1
    out = r.advance(b[3]["t"] + 0.2, 4)
    assert [e["kind"] for e in out] == ["miss", "miss"] and r.misses == 2  # beats 3 and 4: nobody played
    out = r.advance(1e9, 99)
    assert out[-1]["kind"] == "over" and r.result()["tight"] == 1


def test_pocket_sync_learns_the_players_lean_over_rounds(tmp_path):
    r = pocket()
    for b in [x for x in r.beats if not x["count"]][:12]:
        r.onset({"t": b["t"] + 0.030, "db": -20, "env": 5}, 0)
    assert r.result()["median_ms"] == 30.0 and abs(r.sync_sample() - 0.030) < 1e-9
    st = mg.Store(tmp_path / "s.json")
    for v in (0.030, 0.02, 0.5):
        st.add_sync(v)
    assert st.sync() == 0.030 and max(st.data["sync"]) == mg.SYNC_MAX  # clamped, the median of the last three
    r2 = mg.Pocket(seconds=30, sync=st.sync())
    r2.begin(0)
    b = [x for x in r2.beats if not x["count"]][0]
    (e,) = r2.onset({"t": b["t"] + 0.030, "db": -20, "env": 5}, 0)
    assert e["kind"] == "tight" and e["dt_ms"] == 0.0


# ---------------------------------------------------------------- SHAPE SHIFTER
def test_shapes_in_order_with_rings_and_a_wrong_note():
    r = mg.Shapes(rng=random.Random(2))
    r.begin(10.0)
    s = r.shape
    c = s["classes"]
    (n1,) = r.onset({"midi": 36 + c[0], "pluck_at": 10.5}, 10.6)
    assert n1["kind"] == "note" and n1["text"] == s["notes"][0]
    assert r.onset({"midi": 48 + c[0], "pluck_at": 10.7}, 10.8) == []  # the root again, or ringing on
    wrong = next(p for p in range(12) if p not in c)
    assert r.onset({"midi": 48 + wrong, "pluck_at": 10.85, "read": "new"}, 10.9) == []  # a guess never costs the combo
    (w,) = r.onset({"midi": 48 + wrong, "pluck_at": 10.9, "read": "late"}, 11.0)
    assert w["kind"] == "wrong" and r.combo == 0 and r.got == 1  # the chord's progress stays
    r.onset({"midi": 48 + c[1], "pluck_at": 11.2}, 11.3)
    (done,) = r.onset({"midi": 60 + c[2], "pluck_at": 11.5}, 11.6)
    assert done["kind"] == "shape" and done["text"] == s["name"] and r.completed == 1 and r.shape["name"] != s["name"]
    assert done["points"] == 150 + 85  # 50 a tone, and 100 less 10 a second taken (1.5 s)
    assert r.accuracy() == 50


def test_shapes_levels_grow_with_chords_done():
    r = mg.Shapes(rng=random.Random(5))
    r.begin(0)
    t = 1.0
    for _ in range(3 * mg.SHAPES_PER_LEVEL):
        for p in r.shape["classes"]:
            r.onset({"midi": 48 + p, "pluck_at": t}, t)
            t += 0.3
    assert r.completed == 9 and r.pool_level == 2 and r.view(t)["level"] == 3


# ---------------------------------------------------------------- scores
def test_store_keeps_bests_per_variant_and_the_last_rounds(tmp_path):
    st = mg.Store(tmp_path / "m.json")
    assert st.record("hunt", {"score": 900}, 1) == (True, 0)
    assert st.record("hunt", {"score": 400}, 2) == (False, 900)
    assert st.record("hunt:string", {"score": 100}, 3) == (True, 0)
    assert st.record("pocket", {"score": 0}, 4) == (False, 0)  # nothing played is never a best
    again = mg.Store(tmp_path / "m.json")
    assert (again.best("hunt"), again.best("hunt:string"), again.best("shapes")) == (900, 100, 0)
    assert len(again.data["rounds"]) == 4
    assert str(mg.store_path()) == os.environ["GUITARMOOD_MINIGAMES"]  # conftest: never the owner's


# ---------------------------------------------------------------- the ear: pitch reads
def getter(x):
    return lambda a, b: x[max(0, a):max(0, b)] if b > max(0, a) else None


def test_new_pitch_hears_the_new_note_over_the_one_still_ringing():
    """SHAPE SHIFTER's third look: an arpeggio's notes ring into each other, where YIN on the mix finds no
    period; the partials new at the onset still name the new note."""
    x = mix([(0.2, 45), (0.6, 49)], 1.6)  # A2, then C#3 over it
    i = int(0.6 * SR)
    assert int(round(mb.new_pitch(getter(x), i))) % 12 == 1
    m, how = mb.read_pitch(getter(x), int(0.2 * SR), db=-20)
    assert int(round(m)) % 12 == 9 and how in ("late", "new")


def test_read_pitch_leaves_a_quiet_onset_unread():
    x = np.random.default_rng(0).normal(0, 0.004, SR).astype(np.float32)  # hiss, -48 dBFS
    assert mb.read_pitch(getter(x), SR // 2, db=-48, loud=-20) == (None, None)
    assert mb.read_pitch(getter(x), SR // 2, db=-48, new=False) == (None, None)


def test_the_ring_rule_drops_a_decaying_strings_own_onsets():
    a = {"midi": 52.1, "db": -20}
    assert mb.ringing(a, {"midi": 64.0, "db": -26})          # the same class, quieter: still ringing
    assert not mb.ringing(a, {"midi": 52.0, "db": -15})      # picked again: louder
    assert not mb.ringing(a, {"midi": 53.0, "db": -30})      # another note
    assert not mb.ringing(None, a) and not mb.ringing(a, {"midi": None, "db": -30})


class ThreadWorker:
    """live_judge.serve on pipes in a thread: the real worker loop, in-process (as test_live)."""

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


class FakeCapture:
    """practice_coach.Capture's public face (listen, unlisten, alive, close): plays x in 512-sample blocks."""

    def __init__(self, x, t0):
        self.x, self.t0, self.fns, self.closed = x, t0, [], False

    def alive(self):
        return True

    def listen(self, fn):
        self.fns.append(fn)

    def unlisten(self, fn):
        self.fns.remove(fn)

    def close(self):
        self.closed = True

    def play(self):
        for s in range(0, len(self.x), 512):
            end = min(len(self.x), s + 512)
            for fn in list(self.fns):
                fn(self.t0 + end / SR, self.x[s:end], end)
            time.sleep(0.0005)


@pytest.mark.parametrize("pitch", ["yin", "new", False])
def test_the_ear_hears_synth_notes_through_the_real_worker(pitch):
    plan = [(0.3, 40), (1.3, 47), (2.3, 55), (3.3, 62)]
    x = mix(plan, 4.6)
    cap = FakeCapture(x, t0=1000.0)
    got = []
    ear = mb.Ear(got.append, pitch=pitch, capture=lambda: cap, spawn=ThreadWorker)
    ear.start()
    cap.play()
    deadline = time.monotonic() + 10
    while len(got) < len(plan) and time.monotonic() < deadline:
        time.sleep(0.02)
    time.sleep(0.3)  # anything late
    ear.stop()
    assert cap.closed and not ear.running and ear.dropped == 0
    if not pitch:  # POCKET hears a ringing string's own weak onsets too; it lets them be between beats (env)
        extra = [e for e in got if min(abs(e["arrival"] - 1000.0 - at) for at, _ in plan) > 0.05]
        for e in extra:  # each is under the floor, weak, or quieter than the stroke before it: POCKET lets it be
            before = max((g for g in got if g["arrival"] < e["arrival"]), key=lambda g: g["arrival"])
            assert e["db"] < mg.POCKET_MIN_DB or e["env"] < mg.POCKET_OFF_ENV or \
                (e["arrival"] - before["arrival"] < mg.POCKET_RING_S and e["db"] <= before["db"] - mg.POCKET_RING_DB), e
        got = [e for e in got if e not in extra]
    assert len(got) == len(plan), got
    for ev, (at, m) in zip(got, plan):
        assert abs(ev["arrival"] - (1000.0 + at)) < 0.03
        assert ev["pluck_at"] < ev["arrival"]
        if pitch:
            assert int(round(ev["midi"])) % 12 == m % 12
        else:
            assert ev["read"] in (None, "onset")


# ---------------------------------------------------------------- the pedal
def test_the_router_hands_learns_bottom_row_to_the_games_while_their_page_is_up():
    t = router.Translator()
    bank = router.SHORTS_BANK
    assert t.translate(router.address(bank, 1))[1] == [("shorts", "press", "play")]
    t.games = dict(mg.SWITCHES)
    for sw, job in mg.SWITCHES.items():
        assert t.translate(router.address(bank, sw)) == ((bank, sw), [("games", "press", job)])
    assert t.translate(router.address(router.FILM_BANK, 1))[1] == [("shorts", "press", "film-go")]  # FILM stays
    t.games = None
    assert t.translate(router.address(bank, 1))[1] == [("shorts", "press", "play")]


def test_the_foot_strip_shows_the_games_jobs():
    from guitarmood.state import RigState
    st = RigState(Board())
    st.feed(("addr", router.SHORTS_BANK, 4))
    st.games_jobs = dict(mg.SWITCHES)
    st.games_words = {j: mg.JOB_WORDS[j] for j in mg.SWITCHES.values()}
    cells = {c["sw"]: c for c in st.snapshot()["foot"]["cells"]}
    assert [cells[s]["label"] for s in range(1, 6)] == ["START", "PREV GAME", "NEXT GAME", "STOP", "QUIT"]
    st.games_jobs = None
    cells = {c["sw"]: c for c in st.snapshot()["foot"]["cells"]}
    assert cells[1]["key"] == "play"


# ---------------------------------------------------------------- the bridge (Qt, no rig)
class FakeEar:
    made = []

    def __init__(self, on_note, pitch):
        self.on_note, self.pitch, self.started, self.stopped = on_note, pitch, False, False
        FakeEar.made.append(self)

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True


class FakeMet:
    def __init__(self, wav, seconds):
        self.wav, self.seconds, self.pos, self.stopped = wav, seconds, None, False

    def start(self):
        assert self.wav.is_file()

    def position(self, at=None):
        return self.pos

    def stop(self):
        self.stopped = True


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def games(qapp, tmp_path):
    clock = {"now": 500.0}
    pedal, cues = [], []
    FakeEar.made = []
    mets = []

    def met(wav, seconds):
        mets.append(FakeMet(wav, seconds))
        return mets[-1]
    g = mb.Games(store=mg.Store(tmp_path / "m.json"), ear=FakeEar, metronome=met, cues=cues.append,
                 on_pedal=lambda table, words: pedal.append((table, words)), monotonic=lambda: clock["now"],
                 rng=random.Random(9))
    g.clock, g.pedal, g.cues, g.mets = clock, pedal, cues, mets
    yield g
    g.shutdown()


def test_a_hunt_round_from_start_to_new_best(games):
    g = games
    g.setShown(True)
    assert g.pedal[-1][0] == mg.SWITCHES and g.pedal[-1][1]["game-go"][0] == "START"
    g.pick("hunt")
    assert g.state["phase"] == "card"
    g.press("game-go")
    ear = FakeEar.made[-1]
    assert ear.started and ear.pitch == "yin" and g.state["phase"] == "count" and g.cues == ["game-count"]
    assert g.pedal[-1][1]["game-go"][0] == "—"  # playing: SW1 has no job
    for _ in range(mg.COUNTDOWN_S):
        g._count_tick()
    assert g.state["phase"] == "round" and g.cues[-1] == "game-go"
    heard = []
    g.verdict.connect(heard.append)
    for k in range(4):
        g.clock["now"] += 1.0
        pc = g._round.target["pc"]
        g._note({"midi": 48 + pc, "pluck_at": g.clock["now"] - 0.09, "arrival": g.clock["now"] - 0.05})
    assert [e["kind"] for e in heard] == ["hit"] * 4 and g.state["round"]["combo"] == 4
    g.press("game-stop")
    end = g.state["end"]
    assert g.state["phase"] == "end" and ear.stopped and end["newBest"] and end["best"] == end["score"] > 0
    assert end["latency_ms"] == 90 and g.cues[-1] == "new-best" and g.store.best("hunt") == end["score"]
    assert g.pedal[-1][1]["game-go"][0] == "AGAIN"
    g.press("game-go")  # AGAIN
    assert g.state["phase"] == "count"
    g.press("game-stop")  # a countdown stopped keeps nothing
    assert g.state["phase"] == "card" and len(g.store.data["rounds"]) == 1


def test_pocket_round_through_the_bridge(games):
    """An onset's beat time is the click's position when it arrived, less the round trip and coach's onset bias."""
    g = games
    g.setShown(True)
    g.pick("pocket")
    g.go()
    met = g.mets[-1]
    assert g.state["phase"] == "round" and FakeEar.made[-1].pitch is False and met.wav.is_file()
    r = g._round
    b = [x for x in r.beats if not x["count"]][0]
    met.pos = b["t"] - g._lat + mb.live_bridge.ONSET_BIAS
    g._note({"arrival": 1.0, "pluck_at": 0.9, "db": -20, "env": 5, "midi": None})
    assert r.events[-1]["kind"] == "tight" and r.events[-1]["dt_ms"] == 0.0
    met.pos = None  # before the click plays: nothing to judge against
    g._note({"arrival": 2.0, "pluck_at": 1.9, "db": -20, "env": 5, "midi": None})
    assert len(r.events) == 1
    g.press("game-quit")
    assert g.state["phase"] == "end" and met.stopped and not met.wav.exists()


def test_cues_honour_practice_cues_off(games):
    import practice
    practice.SECTION.parent.mkdir(parents=True, exist_ok=True)
    practice.SECTION.with_name("practice-state.json").write_text(json.dumps({"cues": False}))
    games.pick("hunt")
    games.go()
    assert games.cues == []


def test_demo_states_are_pinned_and_never_touch_the_store(games):
    g = games
    for spec in ("pick", "card:pocket", "count:shapes", "round:hunt-string", "round:pocket", "end:shapes"):
        g.demo(spec)
        assert g.state["pinned"]
    assert g.state["phase"] == "end" and g.state["end"]["lines"][0].endswith("wrong notes")
    g.press("game-next")
    g.go()
    assert g.state["phase"] == "end" and g.store.data["rounds"] == [] and not FakeEar.made
    assert g.store.option("hunt_string") is None


def test_a_round_steps_the_foot_strip_down_and_the_cards_fill_their_cells():
    """D111 follow-up: during a countdown or a round the foot strip is its compact row (the target is read from 2 m),
    and the picker's cards give their face by their own cell's height."""
    from pathlib import Path
    qml = Path(mb.__file__).with_name("qml")
    main = (qml / "Main.qml").read_text()
    assert "readonly property bool footCompact: win.highwayWide || win.gamesRound" in main
    assert 'games.state.phase === "round" || games.state.phase === "count"' in main
    view = (qml / "MiniGamesView.qml").read_text()
    assert "compact: pickGrid.cellH < Ui.dp(170)" in view and 'objectName: "gameTarget"' in view
