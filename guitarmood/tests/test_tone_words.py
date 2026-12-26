"""TONE words (experiments D102): a vocab.csv word on the playing preset writes the cells
`tone3000.py tune` writes, is kept in HISTORY ("tone" with cells) and undone there, is heard by a
rebuild of the live preset and its own Program Change, and A/B plays the sound from before this
sitting's words without touching tone.csv. Every test runs on a git checkout of its own (tone.csv as
committed = shipped) and a temp live-preset folder: never the owner's tone.csv or ~/.config/TONE3000."""

import json
import subprocess
import time

import pytest
from PySide6.QtCore import QCoreApplication

from guitarmood import tone_bridge as tb
from guitarmood.board import t3k
from guitarmood.history_bridge import History
from guitarmood.turns import kb

import history  # noqa: E402 - the repo's

STEM = "27-eruption"
_made = []


@pytest.fixture(autouse=True)
def _stop_bridges():
    yield
    while _made:
        _made.pop().shutdown()


@pytest.fixture
def qapp():
    return QCoreApplication.instance() or QCoreApplication([])


@pytest.fixture
def repo(tmp_path, monkeypatch):
    top = tmp_path / "checkout"
    (top / "rigs").mkdir(parents=True)
    path = top / "rigs" / "tone.csv"
    path.write_bytes(t3k.TONE_CSV.read_bytes())

    def git(*a):
        subprocess.run(["git", "-C", str(top), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                        "-c", "commit.gpgsign=false", *a], check=True, capture_output=True)
    git("init", "-q")
    git("add", "rigs/tone.csv")
    git("commit", "-qm", "shipped")
    monkeypatch.setattr(t3k, "TONE_CSV", path)
    presets = tmp_path / "Presets"
    presets.mkdir()
    monkeypatch.setattr(t3k, "PRESETS", presets)
    monkeypatch.setattr(t3k, "BUILD_CACHE", tmp_path / "builds")
    return path


def rig_of(stem):
    return next(r for r in t3k.load_rigs() if t3k.rig_stem(r) == stem)


def live_files(stem):
    """Build the preset (and its followers) into the temp live folder, as `build` would have."""
    return t3k.build_presets(t3k.affected(stem), t3k.PRESETS)


class FakeRig:
    """The rig's port and TONE3000's log: a Program Change makes the log say "Loaded preset:"."""

    def __init__(self, tmp_path):
        self.sent = []
        self.log = tmp_path / "TONE3000.log"
        self.log.write_text("start\n")

    def send(self, port, events):
        self.sent.append(list(events))
        if any(e[0] == "pc" for e in events):
            with open(self.log, "a") as fh:
                fh.write("Loaded preset: x\n")


def bridge(tmp_path, repo, monkeypatch, live=True, stem=STEM, **kw):
    r = rig_of(stem)
    fake = FakeRig(tmp_path)
    playing = {"stem": stem, "name": r["name"], "pc": r["pc"], "channel": 0, "toggles": [22]}
    b = tb.ToneBridge(playing=lambda: playing, live=lambda: (live, "" if live else "Display only"),
                      port=lambda: "rig:FCB", **kw)
    b.log_path = fake.log
    monkeypatch.setattr(b, "_send", fake.send)
    _made.append(b)
    return b, fake, playing


def settle(qapp, b, until, timeout=20):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        qapp.processEvents()
        if until():
            return True
        time.sleep(0.01)
    raise AssertionError(f"timed out: {b.state}")


# ------------------------------------------------------------------ the same cells as the CLI
@pytest.mark.parametrize("word", ["less fizz", "brighter", "more gain", "tighter"])
def test_a_word_writes_what_tone3000_tune_writes(repo, word):
    core = tb.ToneCore()
    shipped = repo.read_text()
    core.write(core.plan(STEM, word))
    mine = kb.rows(repo.read_text())
    repo.write_text(shipped)
    t3k.tune(STEM, word)
    assert kb.rows(repo.read_text()) == mine


def test_a_word_changes_only_its_own_cells(repo):
    core = tb.ToneCore()
    shipped = repo.read_text()
    plan = core.plan(STEM, "less fizz")
    core.write(plan)
    a, b = shipped.splitlines(), repo.read_text().splitlines()
    changed = [(x, y) for x, y in zip(a, b) if x != y] + [(None, y) for y in b[len(a):]]
    assert len(changed) == 1 and (changed[0][1] or "").startswith(STEM + ","), changed
    assert set(plan["cells"]) == {"hicut_hz", "eq_8k", "eq_3k5"}
    assert {d["col"] for d in plan["diff"]} == {"hicut_hz", "eq_8k", "eq_3k5"}


def test_every_word_says_what_it_does_or_why_not(repo):
    words = tb.ToneCore().words(STEM)
    assert [w["word"] for w in words] == list(t3k.read_vocab()[0])
    assert all(w["does"] for w in words)
    for w in words:
        assert w["ok"] or w["reason"], w
        assert not w["ok"] or w["diff"], w


def test_a_word_a_preset_cant_take_is_disabled_with_the_reason(repo):
    stem = next(t3k.rig_stem(r) for r in t3k.load_rigs() if t3k.rig_stem(r)
                and t3k.tone_settings(r).get("verb_db") is None)
    w = {x["word"]: x for x in tb.ToneCore().words(stem)}
    assert not w["drier"]["ok"] and "reverb" in w["drier"]["reason"]


# ------------------------------------------------------------------ TONE's faders (D119)
def test_the_faders_are_the_settings_the_words_move(repo):
    core = tb.ToneCore()
    shape = {s["col"]: s for s in core.shape(STEM)}
    assert set(shape) <= set(tb.fader_columns())
    for w in core.words(STEM):
        assert set(w["to"]) <= set(shape), w["word"]  # a word never points at a fader that isn't there
        assert bool(w["to"]) == w["ok"], w["word"]  # and one that can be said always moves one
    assert all(0 <= s["at"] <= 1 and s["at"] == s["shipped"] == s["a"] for s in shape.values())  # untouched: as shipped


def test_a_said_word_leaves_the_faders_where_it_pointed(repo):
    core = tb.ToneCore()
    before = {s["col"]: s["at"] for s in core.shape(STEM)}
    plan = core.plan(STEM, "fatter")
    to = next(w["to"] for w in core.words(STEM) if w["word"] == "fatter")
    core.write(plan)
    after = {s["col"]: s for s in core.shape(STEM)}
    assert to and {c: after[c]["at"] for c in to} == to
    assert {c for c in after if after[c]["at"] != before[c]} == set(to)
    assert all(after[c]["shipped"] == before[c] for c in after)


def test_a_fader_runs_by_ear():
    assert tb.fader("eq_250", 0.0) == 0.5
    assert tb.fader("eq_250", 99) == 1 and tb.fader("eq_250", None) is None
    lo, hi = t3k.TONE_COLUMNS["hicut_hz"][2:4]
    assert tb.fader("hicut_hz", (lo * hi) ** 0.5) == 0.5  # an octave is the same travel anywhere


# ------------------------------------------------------------------ heard, kept, undone
def test_a_word_is_kept_in_history_heard_by_a_reload_and_undone(qapp, tmp_path, repo, monkeypatch):
    live_files(STEM)
    shipped = repo.read_bytes()
    replays = []
    hist = History(after_tone=lambda m: replays.append(m))
    b, fake, playing = bridge(tmp_path, repo, monkeypatch, hist=hist)
    b.setShown(True)
    settle(qapp, b, lambda: b.state["words"])
    before = (t3k.PRESETS / f"{t3k.preset_id(playing['name'])}.t3kpreset").read_bytes()
    b.say("less fizz")
    settle(qapp, b, lambda: not b.state["busy"] and b.state["last"].get("how"))
    assert b.state["error"] == ""
    assert b.state["last"]["how"] == "reload"
    # tone.csv has the word; the live file is what `build` makes of it now
    assert repo.read_bytes() != shipped
    live = (t3k.PRESETS / f"{t3k.preset_id(playing['name'])}.t3kpreset").read_bytes()
    assert live != before and live == t3k.dump_preset(t3k.build_preset(rig_of(STEM)))
    # one burst: its Program Change and the High Cut's DAW CCs; after "Loaded preset:" the flipped switch again
    assert fake.sent[0][0] == ("pc", 0, playing["pc"]) and len(fake.sent[0]) > 1
    assert all(e[0] == "cc" and e[2] != 22 for e in fake.sent[0][1:])
    assert fake.sent[1] == [("cc", 0, 22, 127)]
    m = history.entries()[0]
    assert m["kind"] == "tone" and m["stem"] == STEM and m["word"] == "less fizz"
    assert {c["col"] for c in m["cells"]} == {"hicut_hz", "eq_8k", "eq_3k5"}
    assert "High Cut" in m["title"]
    assert b.state["changes"][0]["word"] == "less fizz" and b.state["canUndo"]
    ms = b.state["last"]["ms"]
    assert ms["written"] <= ms["built"] <= ms["file"] <= ms["sent"] <= ms["loaded"]
    # undo: HISTORY puts the cells back, the view replays them
    b.undoLast()
    assert repo.read_bytes() == shipped
    assert replays and replays[0]["stem"] == STEM
    assert history.last_undoable()["is_undo"] is False if history.last_undoable() else True
    b.shutdown()


def test_ctrl_z_reaches_a_tone_word_but_never_a_vibe_install(repo):
    history.record_install("Installed vibe: x", 12, "abc")
    assert history.last_undoable() is None
    core = tb.ToneCore()
    plan = core.plan(STEM, "brighter")
    eid = history.record("tone", "x", [], cells=[{"path": str(repo), "row": STEM, "col": c, "text": plan["old"][c]}
                                                  for c in plan["cells"]], stem=STEM, word="brighter")
    shipped = repo.read_bytes()
    core.write(plan)
    assert history.last_undoable()["id"] == eid
    history.undo_files(eid)
    assert repo.read_bytes() == shipped
    assert history.last_redoable()["undoes"] == eid


def test_display_only_changes_nothing(qapp, tmp_path, repo, monkeypatch):
    shipped = repo.read_bytes()
    b, fake, _ = bridge(tmp_path, repo, monkeypatch, live=False)
    b.say("brighter")
    qapp.processEvents()
    assert "Display only" in b.state["error"]
    time.sleep(0.2)
    assert repo.read_bytes() == shipped and fake.sent == [] and history.entries() == []
    b.shutdown()


# ------------------------------------------------------------------ A/B and reset
def test_a_b_plays_the_sound_before_without_touching_tone_csv(qapp, tmp_path, repo, monkeypatch):
    live_files(STEM)
    b, fake, playing = bridge(tmp_path, repo, monkeypatch)
    path = t3k.PRESETS / f"{t3k.preset_id(playing['name'])}.t3kpreset"
    shipped_file = path.read_bytes()
    b.setShown(True)
    assert not b.state["ab"]["ok"]  # nothing to compare yet
    b.say("more gain")
    settle(qapp, b, lambda: not b.state["busy"] and b.state["last"].get("how"))
    after_csv, after_file = repo.read_bytes(), path.read_bytes()
    assert b.state["ab"]["ok"] and b.state["ab"]["on"] == "b"
    n = len(fake.sent)
    b.ab("a")
    settle(qapp, b, lambda: b.state["last"].get("word") == "A · before")
    assert path.read_bytes() == shipped_file  # A is the build from before the word
    assert repo.read_bytes() == after_csv  # tone.csv holds B the whole time
    assert tb.ab_marker().exists()
    assert fake.sent[n][0] == ("pc", 0, playing["pc"])  # its reload (with the DAW CCs in the same burst)
    b.ab("b")
    settle(qapp, b, lambda: b.state["last"].get("word") == "B · now")
    assert path.read_bytes() == after_file and not tb.ab_marker().exists()
    b.shutdown()


def test_a_crash_while_a_plays_is_put_right_at_the_next_start(qapp, tmp_path, repo, monkeypatch):
    live_files(STEM)
    b, fake, playing = bridge(tmp_path, repo, monkeypatch)
    path = t3k.PRESETS / f"{t3k.preset_id(playing['name'])}.t3kpreset"
    b.say("darker")
    settle(qapp, b, lambda: not b.state["busy"] and b.state["last"].get("how"))
    b.ab("a")
    settle(qapp, b, lambda: b.state["last"].get("word") == "A · before")
    b_file = t3k.dump_preset(t3k.build_preset(rig_of(STEM)))
    assert path.read_bytes() != b_file
    b._queue(None)  # dies without putting B back
    b._worker.join(10)
    _made.remove(b)
    b2, _, _ = bridge(tmp_path, repo, monkeypatch)
    b2.recover()
    assert path.read_bytes() == b_file and not tb.ab_marker().exists()
    b2.shutdown()


def test_reset_puts_every_word_back_as_shipped_in_one_undoable_step(qapp, tmp_path, repo, monkeypatch):
    live_files(STEM)
    shipped = repo.read_bytes()
    b, fake, _ = bridge(tmp_path, repo, monkeypatch, hist=History())
    for w in ("brighter", "less fizz", "more gain"):
        b.say(w)
        settle(qapp, b, lambda: not b.state["busy"] and b.state["last"].get("word") == w)
    assert repo.read_bytes() != shipped
    b.reset()
    settle(qapp, b, lambda: not b.state["busy"] and b.state["last"].get("word") == "reset")
    assert repo.read_bytes() == shipped
    assert history.entries()[0]["word"] == "reset"
    n = len(history.entries())
    b.reset()  # already as shipped: nothing kept
    settle(qapp, b, lambda: not b.state["busy"] and b.state["last"].get("say") == "Already as shipped")
    assert len(history.entries()) == n
    b.shutdown()


def test_ab_marker_lives_beside_history_so_tests_never_touch_the_owners(tmp_path):
    assert tb.ab_marker().parent == history.root().parent
    assert "guitarmood-config" in str(tb.ab_marker())


def test_says_changes_in_plain_words():
    d = tb.diff({"hicut_hz": 7000, "eq_8k": -1.5, "in_db": 0}, {"hicut_hz": 6000, "eq_8k": -3.0, "in_db": 0})
    assert [x["text"] for x in d] == ["High Cut 7 kHz → 6 kHz", "8 kHz shelf -1.5 dB → -3 dB"]
    assert tb.does([("eq_3k5", 1.0), ("eq_8k", 1.5)]) == "3.5k +1 · 8k +1.5"
    assert json.dumps(tb.does([("hicut_hz", -1000)])) == '"hi-cut -1k"'


def test_a_tap_goes_ahead_of_the_word_lists_waiting(qapp, tmp_path, repo, monkeypatch):
    b, fake, playing = bridge(tmp_path, repo, monkeypatch)
    b.shutdown()  # no worker: the queue stays as it's set up
    b._jobs[:] = [("words", STEM), ("words", "other"), ("words", STEM)]
    b._queue(("word", playing, "less fizz", time.monotonic()))
    b._queue(("words", STEM))
    order = [j[0] + ":" + str(j[1] if j[0] == "words" else j[2]) for j in b._jobs]
    b._jobs.clear()
    assert order == ["word:less fizz", "words:other", "words:27-eruption"]  # first, and one list per preset
    stops = iter([False, False, True])
    assert tb.ToneCore().words(STEM, stop=lambda: next(stops, True)) is None  # a list gives way mid-way
