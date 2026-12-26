"""A pedalboard knob back as shipped (experiments D92): knobs.reset puts back the tone.csv cell as
committed at HEAD, the reset is heard like a turn (turns.py, Engine._set_knob), and every turn and
reset is a HISTORY entry whose undo puts back its cells and plays them."""

import json
import subprocess
from types import SimpleNamespace

import pytest

import old_effects

from guitarmood import engine as engine_mod
from guitarmood import turns
from guitarmood.board import qr, t3k
from guitarmood.history_bridge import History
from guitarmood.turns import kb

import history  # noqa: E402 - the repo's, on the path board.py set up


@pytest.fixture(autouse=True)
def _old_presets(monkeypatch, tmp_path_factory):  # their delay and room inside TONE3000 (before D121's `fx`)
    old_effects.use(monkeypatch, tmp_path_factory)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A checkout of its own: rigs/tone.csv as committed (HEAD), the owner's turns in the working tree."""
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
    return path


def rig(stem):
    return next(r for r in t3k.load_rigs() if t3k.rig_stem(r) == stem)


def changed_lines(a, b):
    a, b = a.splitlines(), b.splitlines()
    return [(x, y) for x, y in zip(a, b) if x != y] + [(None, y) for y in b[len(a):]] + [(x, None) for x in a[len(b):]]


def head_cell_empty(path):
    """A (preset, knob) whose cell HEAD leaves empty: the preset inherits that knob."""
    rows = kb.rows(path.read_text())
    for r in t3k.load_rigs():
        stem = t3k.rig_stem(r)
        for k in ("hicut.freq", "delay.mix", "room.mix"):
            if stem and kb.value(r, k) is not None and kb.column(k) not in rows.get(stem, {}):
                return stem, k
    raise AssertionError("every preset has every knob's cell")


# ------------------------------------------------------------------ the default and the reset
def test_a_reset_puts_back_the_head_cell_and_nothing_else(repo):
    shipped = repo.read_text()
    was = kb.value(rig("12-purple-rain"), "delay.mix")
    kb.turn("12-purple-rain", {"delay.mix": 0.3})
    kb.turn("05-def-leppard-pyromania", {"delay.mix": 0.25})  # another preset's turn stays
    assert kb.off("delay.mix", 0.3, kb.default("12-purple-rain", "delay.mix"))
    kb.reset("12-purple-rain", ["delay.mix"])
    assert kb.value(rig("12-purple-rain"), "delay.mix") == was
    assert kb.read_cell("12-purple-rain", "echo_mix") == kb.rows(shipped)["12-purple-rain"].get("echo_mix")
    diff = changed_lines(shipped, repo.read_text())
    assert len(diff) == 1 and diff[0][1].startswith("05-def-leppard-pyromania,"), diff


def test_every_knob_of_a_preset_resets_byte_for_byte(repo):
    shipped = repo.read_bytes()
    kb.turn("12-purple-rain", {"delay.mix": 0.3, "hicut.freq": 5000, "room.mix": 0.3})
    kb.reset("12-purple-rain")
    assert repo.read_bytes() == shipped


def test_the_default_keeps_tone_csv_voicing_not_the_json(repo):
    """The default is the preset as shipped, tone.csv included (D90 rescaled Purple Rain's delay
    from the JSON's 0.35): never the raw JSON."""
    raw = json.loads((t3k.RIGS / "12-purple-rain.json").read_text())
    json_mix = next(b["mix"] for b in raw["left"] if b.get("role") == "echo")
    d = kb.default("12-purple-rain", "delay.mix")
    assert d == kb.value(rig("12-purple-rain"), "delay.mix") and abs(d - json_mix) > 0.1


@pytest.mark.parametrize("stem,knob", [("22-this-charming-man", "room.mix"), ("21-hysteria-clean", "delay.mix")])
def test_a_verb_db_mix_resets_to_its_head_text(repo, stem, knob):
    """verb_db rescales these mixes after the cell (D30): the turn's cell is solved, and the reset
    writes HEAD's text back as it was, so the knob reads exactly what it shipped at."""
    col, shipped_text = kb.column(knob), kb.read_cell(stem, kb.column(knob))
    was = kb.value(rig(stem), knob)
    assert rig(stem)["_verb_db"]
    kb.turn(stem, {knob: round(was * 1.6, 4)})
    assert kb.off(knob, kb.value(rig(stem), knob), kb.default(stem, knob))
    kb.reset(stem, [knob])
    assert kb.read_cell(stem, col) == shipped_text and kb.value(rig(stem), knob) == was


def test_no_head_cell_means_no_cell(repo):
    """A knob HEAD leaves to the `*` / @tag rows: its default is what it inherits, and a reset
    empties the cell again (a row the turn added is taken out)."""
    shipped = repo.read_bytes()
    stem, knob = head_cell_empty(repo)
    inherited = kb.value(rig(stem), knob)
    assert kb.default(stem, knob) == inherited
    lo, hi = t3k.TONE_COLUMNS[kb.column(knob)][2:4]
    kb.turn(stem, {knob: lo + (hi - lo) * 0.37})
    assert kb.read_cell(stem, kb.column(knob)) is not None
    kb.reset(stem, [knob])
    assert kb.read_cell(stem, kb.column(knob)) is None and repo.read_bytes() == shipped


def test_a_row_the_turn_added_is_taken_out_again(repo):
    lines = repo.read_text().splitlines(keepends=True)
    repo.write_text("".join(line for line in lines if not line.startswith("12-purple-rain,")))
    subprocess.run(["git", "-C", str(repo.parent.parent), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                    "-c", "commit.gpgsign=false", "commit", "-qam", "no row"], check=True, capture_output=True)
    shipped = repo.read_bytes()
    kb.turn("12-purple-rain", {"delay.mix": 0.3})
    assert repo.read_text().splitlines()[-1].startswith("12-purple-rain,")
    kb.reset("12-purple-rain", ["delay.mix"])
    assert repo.read_bytes() == shipped


def test_without_a_checkout_there_is_nothing_to_reset_to(tmp_path, monkeypatch):
    path = tmp_path / "tone.csv"
    path.write_bytes(t3k.TONE_CSV.read_bytes())
    monkeypatch.setattr(t3k, "TONE_CSV", path)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))  # never the repo around a tmp dir
    kb.turn("12-purple-rain", {"delay.mix": 0.3})
    before = path.read_bytes()
    with pytest.raises(kb.NoHead):
        kb.reset("12-purple-rain")
    assert path.read_bytes() == before
    assert turns.defaults("12-purple-rain", ttl=0) == {}  # the board shows no marker, offers no reset


def test_the_board_gets_each_live_knobs_default(repo):
    kb.turn("12-purple-rain", {"delay.mix": 0.3})
    d = turns.defaults("12-purple-rain", ttl=0)
    assert set(d) == {"delay.mix", "room.mix", "hicut.freq"}  # the live knobs only (D90, D91)
    assert d["delay.mix"] == kb.default("12-purple-rain", "delay.mix") != 0.3
    gear = {"knobs": [{"name": "Mix", "live": turns.spec("delay.mix", 0.3)}, {"name": "Time"}]}
    turns.mark_defaults(gear, "12-purple-rain")
    assert gear["knobs"][0]["live"]["def"] == d["delay.mix"] and "live" not in gear["knobs"][1]


# ------------------------------------------------------------------ the CLI
def test_the_cli_marks_and_resets(repo, capsys):
    assert kb.main(["12-purple-rain", "delay.mix=0.3", "hicut.freq=5000"]) == 0
    capsys.readouterr()
    kb.main(["12-purple-rain"])
    out = capsys.readouterr().out
    assert "delay.mix       0.3  * shipped" in out and "hicut.freq      5000  * shipped 10000" in out
    assert "room.mix" in out and "room.mix        0.1531  *" not in out
    kb.main(["12-purple-rain", "--reset", "hicut.freq"])
    out = capsys.readouterr().out
    assert "hicut.freq      5000 -> 10000" in out and kb.value(rig("12-purple-rain"), "delay.mix") == 0.3
    kb.main(["Purple Rain", "--reset"])
    out = capsys.readouterr().out
    assert "delay.mix       0.3 -> " in out and "hicut.freq      10000 (already as shipped)" in out
    with pytest.raises(SystemExit):
        kb.main(["Maiden Heavy", "--reset", "delay.mix"])  # Maiden Heavy's delay is the DELAY pedal: delay2.mix


# ------------------------------------------------------------------ heard live, kept in HISTORY
def fake_rig(monkeypatch, tmp_path):
    """Engine._set_knob against a fake rig: aseqsend calls are kept, a Program Change makes the fake
    TONE3000 log its load, and the live presets are fake files (test_turns.fake_preset)."""
    from test_turns import fake_preset
    monkeypatch.setattr(t3k, "PRESETS", tmp_path)
    log = tmp_path / "TONE3000.log"
    log.write_text("")
    monkeypatch.setattr(engine_mod, "TONE3000_LOG", log)
    sent, statuses = [], []

    real = subprocess.run

    def run(cmd, check=False, **kw):
        if cmd[0] != "aseqsend":  # git, for the shipped cells
            return real(cmd, check=check, **kw)
        sent.append(cmd[3:])
        if cmd[3].startswith("C"):  # a Program Change: TONE3000 reloads
            with open(log, "a") as fh:
                fh.write("Loaded preset: x\n")
    monkeypatch.setattr(engine_mod.subprocess, "run", run)
    monkeypatch.setattr(qr.rig_host, "RIGD", True)
    for stem in ("12-purple-rain", "05-def-leppard-pyromania"):
        fake_preset(tmp_path, rig(stem))
    eng = engine_mod.Engine(statuses.append, lambda ev: None, lambda daw: None, no_rig=True)
    return eng, sent, statuses


def knob_arg(mode, knobs, value=None, pc=12):
    return {"stem": "12-purple-rain", "knob": knobs[0], "knobs": knobs, "value": value, "pc": pc, "channel": 0,
            "toggles": [24], "seq": 1, "mode": mode, "name": "Purple Rain"}


def test_a_reset_is_heard_like_a_turn_and_kept(repo, tmp_path, monkeypatch):
    eng, sent, statuses = fake_rig(monkeypatch, tmp_path)
    shipped = repo.read_bytes()
    eng._set_knob(knob_arg("turn", ["delay.mix"], 0.3), "128:0")
    eng._set_knob(knob_arg("turn", ["hicut.freq"], 5000), "128:0")
    sent.clear()
    eng._set_knob(knob_arg("reset", ["delay.mix", "hicut.freq"]), "128:0")
    assert repo.read_bytes() == shipped
    assert ["C0", "0C"] in sent and ["B0", "18", "7F"] in sent, "one reload, then the flipped switch again"
    assert sent.count(["C0", "0C"]) == 1
    assert any(m[0] == "B0" and m[1] == f"{qr.CC_HICUT:02X}" for m in sent), "the High Cut's CC"
    knob = [s["knob"] for s in statuses if "knob" in s]
    assert knob[-1]["phase"] == "live" and knob[-1]["mode"] == "reset" and knob[-1]["knobs"] == ["delay.mix", "hicut.freq"]
    assert kb.value(next(s["knobRig"] for s in reversed(statuses) if "knobRig" in s), "delay.mix") == kb.default("12-purple-rain", "delay.mix")
    titles = [m["title"] for m in history.entries()]
    assert titles[0].startswith("Purple Rain: reset Delay MIX 30% → ") and "High Cut FREQ 5 kHz → 10 kHz" in titles[0]
    assert titles[1] == "Purple Rain: High Cut FREQ 10 kHz → 5 kHz" and titles[2].startswith("Purple Rain: Delay MIX ")
    assert all(m["kind"] == "knob" for m in history.entries())
    sent.clear()
    eng._set_knob(knob_arg("reset", ["delay.mix"]), "128:0")  # already as shipped: nothing written, nothing kept
    assert len(history.entries()) == 3 and repo.read_bytes() == shipped


def test_undo_puts_back_the_cells_and_plays_them(repo, tmp_path, monkeypatch):
    """Undo a turn, then a reset: only the entry's cells come back (another preset's turn in
    between stays), and GuitarMood plays them (after_knob -> Engine.apply_knobs: no new entry)."""
    eng, sent, statuses = fake_rig(monkeypatch, tmp_path)
    eng._set_knob(knob_arg("turn", ["delay.mix"], 0.3), "128:0")
    turned = repo.read_bytes()
    kb.turn("05-def-leppard-pyromania", {"delay.mix": 0.25})  # an agent's turn elsewhere, after
    played = []
    hist = History(after_knob=lambda m: (played.append(m["knobs"]),
                                         eng._set_knob(dict(knob_arg("apply", m["knobs"]), toggles=[]), "128:0")))
    sent.clear()
    hist.undo(history.last_undoable()["id"])
    assert kb.value(rig("12-purple-rain"), "delay.mix") == kb.default("12-purple-rain", "delay.mix")
    assert kb.value(rig("05-def-leppard-pyromania"), "delay.mix") == 0.25
    assert played == [["delay.mix"]] and ["C0", "0C"] in sent, "the undone turn is heard"
    assert hist.message.startswith("Undone: Purple Rain: Delay MIX")
    hist.redoLast()
    assert kb.value(rig("12-purple-rain"), "delay.mix") == 0.3
    eng._set_knob(knob_arg("reset", ["delay.mix"]), "128:0")
    hist.undoLast()  # the reset, undone: the turned value is back
    assert kb.value(rig("12-purple-rain"), "delay.mix") == 0.3
    assert kb.read_cell("12-purple-rain", "echo_mix") == kb.rows(turned.decode())["12-purple-rain"]["echo_mix"]
    assert [m["kind"] for m in history.entries()] == ["knob"] * len(history.entries())
    assert hist.entries[0]["label"] == "KNOB"


def test_an_undo_of_another_preset_only_patches_its_file(repo, tmp_path, monkeypatch):
    eng, sent, statuses = fake_rig(monkeypatch, tmp_path)
    eng._set_knob(knob_arg("turn", ["delay.mix"], 0.3), "128:0")
    history.undo_files(history.last_undoable()["id"])
    sent.clear()
    eng._set_knob(knob_arg("apply", ["delay.mix"], pc=None), "128:0")
    assert sent == [], "no Program Change: that preset isn't playing"
    assert [s["knob"] for s in statuses if "knob" in s][-1]["phase"] == "saved"


def test_the_bridge_resets_the_playing_preset(monkeypatch):
    """app.Bridge.resetKnobs: the playing preset's live knobs only, shown at once, then the engine."""
    from guitarmood import app as app_mod
    calls = []
    r = rig("12-purple-rain")
    monkeypatch.setattr(turns, "defaults", lambda stem, ttl=2.0: {"delay.mix": 0.11, "hicut.freq": 9000.0})

    class Eng:
        def reset_knobs(self, *a, fx=None):
            calls.append(a)

    class Fake:
        closing = False
        engine = Eng()
        rig = SimpleNamespace(fx_state=lambda: None)
        _playing = lambda self: (r, "12-purple-rain", 12, 0, [24])  # noqa: E731
        _show_knob = app_mod.Bridge._show_knob
    app_mod.Bridge.resetKnobs(Fake(), ["delay.mix", "delay.time", "nope"])
    assert calls == [("12-purple-rain", ["delay.mix"], 12, 0, [24], "Purple Rain")]
    assert kb.value(r, "delay.mix") == 0.11 and kb.value(r, "hicut.freq") != 9000.0, "only the knob asked for"


def test_the_qml_knobs_reset():
    """Pedalboard.qml (tests/qml_knob.py): the marker on the knobs off their default, double-click
    resets one (one already as shipped only says so), the pedal's menu resets the preset's, and
    Backspace over a knob resets it."""
    import os
    import sys
    from pathlib import Path
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    out = subprocess.run([sys.executable, str(Path(__file__).with_name("qml_knob.py"))], env=env,
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    calls = [c for c in json.loads(out.stdout.strip().splitlines()[-1]) if c[0] in ("marked", "reset", "said", "menu")]
    assert calls == [["marked", ["delay.mix", "hicut.freq"]],
                     ["reset", ["delay.mix"]], ["said", "Reset Delay MIX 15% → 10%"],
                     ["said", "MIX: already as shipped"],
                     ["menu", True], ["reset", ["delay.mix", "hicut.freq"]],
                     ["said", "Reset Delay MIX 12% → 10%, High Cut FREQ 7k → 6k"], ["menu", False],
                     ["reset", ["hicut.freq"]], ["said", "Reset High Cut FREQ 7k → 6k"]]
