"""The effects section's presets (the repo's fx.py, experiments D121): what a preset's `fx` means, the CCs
that play it, and the pedalboard's knobs over it."""

import json

import pytest

from guitarmood import turns
from guitarmood.board import Board, fx, qr, t3k
from guitarmood.state import RigState
from guitarmood.turns import kb


@pytest.fixture
def sheet(tmp_path, monkeypatch):
    path = tmp_path / "tone.csv"
    path.write_bytes(t3k.TONE_CSV.read_bytes())
    monkeypatch.setattr(t3k, "TONE_CSV", path)
    return path


def rig(stem):
    return next(r for r in t3k.load_rigs() if t3k.rig_stem(r) == stem)


def test_every_preset_plays_its_effects_in_rigd_and_nowhere_else():
    for r in t3k.load_rigs():
        if r.get("scene") == "harmony":  # the generated partner: the heavy preset's effects are its own
            continue
        assert fx.validate(r["fx"]) == [] and not t3k.validate(r), r["name"]
        assert "chorus" not in r, r["name"]
        rhythm, lead = fx.scenes(r["fx"])
        assert lead["level.db"] > 0 and not (lead["double.on"] and lead["double.mode"] == "wide"), r["name"]
        params = r.get("params", {})
        assert not params.get("spreadEnabled") and not params.get("alignWobbleEnabled"), r["name"]
        # align may line two different captures up (under 0.75 ms, D121); 1.4 ms of it was the comb
        assert not params.get("alignEnabled") or abs(params["alignOffset"] - 0.5) <= 0.0151 and r.get("right"), r["name"]


def test_the_numbers_come_from_rigds_own_table():
    p = fx.params()
    assert {p[k]["cc"] for k in ("mod.on", "delay.on")} == {20, 40} and p["delay.db"]["kind"] == "lin"
    assert fx.switch_messages("lead", True) == [("cc", 11, 110, 127)]
    fine, coarse = fx.messages("delay.db", p["delay.db"]["max"])
    assert fine == ("cc", 11, 119, 127) and coarse[3] == 127


def test_validate_names_the_mistake():
    errs = fx.validate({"delay": {"tiem": 1, "type": "tpae"}, "verb": {}, "lead": {"level": {"db": 99}}})
    assert len(errs) == 4 and any("delay.tiem" in e for e in errs) and any("fx.lead.level.db" in e for e in errs)


def test_an_effect_knob_writes_its_cell_and_nothing_else(sheet):
    before = sheet.read_text().splitlines()
    r = kb.turn("34-images-and-words", {"delay.db": -12})
    assert r["fx"]["delay"]["db"] == -12 and kb.value(r, "lead.delay") == -6  # the lead keeps its own
    changed = [(a, b) for a, b in zip(before, sheet.read_text().splitlines()) if a != b]
    assert len(changed) == 1 and changed[0][1].startswith("34-images-and-words,")
    r = kb.turn("34-images-and-words", {"delay.time": 210})
    assert r["fx"]["delay"]["time"] == [210, 280.0]  # the right side keeps its ratio (420 / 560)
    assert kb.value(rig("02-maiden-acoustic"), "double.db") is None
    with pytest.raises(ValueError):
        kb.turn("02-maiden-acoustic", {"double.db": -6})


def test_wetter_and_drier_move_the_reverb(sheet):
    was = kb.value(rig("36-train-of-thought"), "reverb.db")
    kb.write_cell("36-train-of-thought", "verb_db", -3)
    assert kb.value(rig("36-train-of-thought"), "reverb.db") == was - 3


def test_a_turn_is_kept_in_the_scenes_it_belongs_to_and_ends_on_what_plays():
    f = rig("34-images-and-words")["fx"]
    playing = {"lead": False, "delay": True, "mod": False}  # the rhythm, SW9 stomped on
    got = fx.set_messages(f, "reverb.db", playing)
    assert [m[2:] for m in got if m[2] in (110, 118)] == [(110, 127), (118, 127), (110, 0), (118, 127), (110, 0)]
    stored = got.index(("cc", 11, 118, 127), got.index(("cc", 11, 110, 0)))
    assert ("cc", 11, 40, 0) in got[got.index(("cc", 11, 110, 0)):stored]  # the stomp isn't stored
    assert got[-3:] == fx.restore_messages(playing) and got[-2] == ("cc", 11, 40, 127)
    only = fx.set_messages(f, "delay.db", playing)  # the lead has its own delay level
    assert ("cc", 11, 110, 127) not in only
    assert fx.preview_messages(f, "lead.delay.db", -3, playing) == []
    assert fx.preview_messages(f, "delay.db", -3, playing) == fx.messages("delay.db", -3)


def test_the_engine_sends_an_effect_turn_as_one_burst(sheet, monkeypatch):
    from guitarmood import engine as engine_mod
    sent, statuses = [], []
    monkeypatch.setattr(engine_mod.subprocess, "run", lambda cmd, check=False: sent.append(cmd[3:]))
    eng = engine_mod.Engine(statuses.append, lambda e: None, lambda d: None, no_rig=True)
    arg = {"stem": "36-train-of-thought", "knob": "reverb.db", "value": -15, "pc": 36, "channel": 0, "toggles": [], "seq": 1}
    eng._set_knob(dict(arg, fx={"lead": True, "delay": True, "mod": False}), "rigd:FCB")
    assert len(sent) == 1 and sent[0][-9:] == ["BB", "6E", "7F", "BB", "28", "7F", "BB", "14", "00"]
    assert statuses[-1]["knob"]["phase"] == "live"
    eng._set_knob(dict(arg, value=-16, fx=None), "rigd:FCB")  # the board doesn't know what plays: kept, not sent
    assert len(sent) == 1 and statuses[-1]["knob"]["phase"] == "saved"


def test_a_joined_rig_says_which_scene_plays():
    board = Board()
    st = RigState(board)
    st.adopt({})
    assert st.fx_state() is None
    section = {"preset": 36, "lead": True, "params": {"delay.on": True, "mod.on": False}}
    st.adopt({"fx": fx.adopted(section)})
    assert st.fx_state() == {"lead": True, "delay": True, "mod": False}
    assert st.fx.press("lead")[-1] == ("cc", 11, 110, 0)


def test_a_bank_rolled_back_keeps_its_switches():
    """A preset without `fx` (its bank's D121 commit reverted) plays the old toggles inside TONE3000."""
    import old_effects
    import json as j
    old = [j.loads(p.read_text()) for p in old_effects.FOLDER.glob("*.json")]
    p = fx.Pedal(fx.pedal_presets(old))
    p.follow([("pc", 0, 0)])  # Maiden Heavy: slot 5 the lift, slot 6 the delay
    assert p.resolve([("fx", "lead")]) == [("cc", 0, 26, 127)] and p.on["lead"]
    assert p.resolve([("fx", "delay")]) == [("cc", 0, 30, 127)]
    assert p.resolve([("fx", "lead")]) == [("cc", 0, 26, 127)] and not p.on["lead"]
    p.follow([("pc", 0, 5)])  # Pyromania: SW8 its boost, SW9 its delay
    assert [p.press(w)[0][2] for w in ("lead", "delay", "mod")] == [22, 24, 31]


def test_the_builder_counts_blocks_as_tone3000_does():
    """D121: TONE3000's "Block N" skips inserts, so a middle slot with nothing in it must be a real block."""
    r = json.loads(json.dumps(rig("24-sweet-child")))
    root, _ = t3k.build_preset_and_tails(r)
    kinds = [b.get("type") for b in root.child("ChainSnapshot").child("ChainBlocks").children]
    real = [i for i, k in enumerate(kinds) if k != "insert"]
    assert real == list(range(len(real)))


def test_a_song_change_can_switch_off_every_daw_effect():
    """rigd gets an absolute binding for each (rig-host/export.py), beside the switch that flips it."""
    src = (t3k.RIGS.parent / "rig-host/export.py").read_text()
    assert "EFFECT_STATE" in src and set(qr.EFFECT_STATE) == {"wah", "octaver", "vibe", "harmony"}
    assert turns.how("delay.db") == "cc"
