"""The pedalboard's MIX knobs (experiments D90): tone.csv, the live preset file and rigd's tails."""

import pytest

from guitarmood import gear, mixes
from guitarmood.board import qr, t3k


@pytest.fixture
def sheet(tmp_path, monkeypatch):
    path = tmp_path / "tone.csv"
    path.write_bytes(t3k.TONE_CSV.read_bytes())
    monkeypatch.setattr(t3k, "TONE_CSV", path)
    return path


def rig(stem, path=None):
    return next(r for r in t3k.load_rigs(t3k.tone_sheet(path)) if t3k.rig_stem(r) == stem)


def fake_preset(folder, r):
    """A live preset file shaped like the build's: one ChainBlock per JSON block, in order."""
    kinds = {"nam": "nam", "ir": "ir", "echo": "ir", "insert": "insert"}
    snap = t3k.Node("ChainSnapshot")
    for side, name in mixes.SIDES:
        if r.get(side):
            chain = t3k.Node(name, children=[t3k.Node("ChainBlock").set("type", kinds[b.get("type")])
                                             .set("mix", float(b.get("mix", 1.0))) for b in r[side]])
            snap.children.append(chain)
    node = t3k.Node("T3KPreset").set("id", t3k.preset_id(r["name"])).set("name", r["name"])
    node.children = [snap, t3k.Node("Params")]
    path = folder / f"{t3k.preset_id(r['name'])}.t3kpreset"
    t3k.atomic_write(path, t3k.dump_preset(node))
    return path


def block_mixes(path, side="ChainBlocks"):
    node = t3k.load_t3kb(path.read_bytes())
    chain = next(c for c in node.child("ChainSnapshot").children if c.type == side)
    return [(b.get("type"), b.get("mix")) for b in chain.children]


def test_write_cell_touches_one_cell(sheet):
    before = sheet.read_text().splitlines()
    mixes.write_cell("12-purple-rain", "echo_mix", 0.2, sheet)
    after = sheet.read_text().splitlines()
    changed = [(a, b) for a, b in zip(before, after) if a != b]
    assert len(before) == len(after) and len(changed) == 1 and changed[0][1].startswith("12-purple-rain,")
    assert not t3k.tone_sheet(sheet)["errors"]
    assert mixes.built_mix(rig("12-purple-rain", sheet), "echo") == 0.2


def test_only_delays_and_rooms_get_a_knob():
    lift = {"role": "echo", "type": "echo", "delay_ms": 5, "wet_db": -90, "mix": 1.0}
    assert not mixes.adjustable(lift)  # Dream Theater's LEAD lift is a level, not a delay (D41)
    assert mixes.adjustable({"role": "echo", "type": "echo", "delay_ms": 400, "mix": 0.12})
    assert mixes.adjustable({"role": "echo2", "type": "echo", "delay_ms": 400, "mix": 0.12})
    assert mixes.adjustable({"role": "ambience", "type": "ir", "mix": 0.1})
    assert not mixes.adjustable({"role": "ambience", "type": "echo", "delay_ms": 440})  # no column (Radiohead's)


def test_a_plain_delay_takes_the_knob_as_its_cell(sheet):
    assert mixes.cell_for("12-purple-rain", "echo", 0.2) == 0.2


@pytest.mark.parametrize("stem,role", [("22-this-charming-man", "ambience"), ("21-hysteria-clean", "echo")])
def test_an_always_on_reverb_solves_through_verb_db(sheet, stem, role):
    """verb_db rescales these after the cell (D30): the cell is the one that plays at the knob's mix."""
    r = rig(stem, sheet)
    assert r["_verb_db"]
    want = round(mixes.built_mix(r, role) * 1.5, 4)
    cell = mixes.cell_for(stem, role, want)
    assert abs(cell - want) > 0.005  # not the identity
    mixes.write_cell(stem, mixes.column(role), cell, sheet)
    assert mixes.built_mix(rig(stem, sheet), role) == pytest.approx(want, abs=1e-3)


def test_set_mix_patches_the_live_preset_and_tone_csv(sheet, tmp_path, monkeypatch):
    monkeypatch.setattr(t3k, "PRESETS", tmp_path)
    r = rig("05-def-leppard-pyromania", sheet)  # a dual rig: both lanes' echo
    path = fake_preset(tmp_path, r)
    resolved, moved = mixes.set_mix("05-def-leppard-pyromania", "echo", 0.21)
    assert moved == [] and mixes.built_mix(resolved, "echo") == 0.21
    left = [i for i, b in enumerate(r["left"]) if b.get("role") == "echo"][0]
    right = [i for i, b in enumerate(r["right"]) if b.get("role") == "echo"][0]
    assert block_mixes(path)[left] == ("ir", 0.21)
    assert block_mixes(path, "RightChainBlocks")[right] == ("ir", 0.21)
    others = [m for i, m in enumerate(block_mixes(path)) if i != left]
    assert others == [m for i, m in enumerate(block_mixes(fake_preset(tmp_path / "..", r))) if i != left]


def test_a_moved_reverb_is_reported_and_set_through_rigd(sheet, tmp_path, monkeypatch):
    monkeypatch.setattr(t3k, "PRESETS", tmp_path)
    r = rig("22-this-charming-man", sheet)
    amb = [i for i, b in enumerate(r["left"]) if b.get("role") == "ambience"][0]
    moved_rig = dict(r, left=[dict(b, type="insert") if i == amb else b for i, b in enumerate(r["left"])])
    fake_preset(tmp_path, moved_rig)  # the build left an empty insert there: the DAW plays it
    resolved, moved = mixes.set_mix("22-this-charming-man", "ambience", 0.1)
    assert moved == [("left", amb)]
    label = r["left"][amb]["label"]
    tails = {0: {"convolvers": [{"labels": ["Other room"]}, {"labels": [label]}], "pcs": {str(r["pc"]): [1]}}}
    assert mixes.tail_messages(resolved, "ambience", 0, tails) == [("cc", qr.TAIL_CHANNELS[0], qr.TAIL_MIX_CC + 1, 13)]
    assert mixes.tail_messages(resolved, "ambience", 2, tails) == []  # no tails on that instance


def test_set_mix_puts_tone_csv_back_on_a_failure(sheet, tmp_path, monkeypatch):
    monkeypatch.setattr(t3k, "PRESETS", tmp_path)  # no preset file there: patching fails
    before = sheet.read_bytes()
    with pytest.raises(FileNotFoundError):
        mixes.set_mix("12-purple-rain", "echo", 0.2)
    assert sheet.read_bytes() == before


def test_the_pedal_says_which_knob_turns():
    delay = gear.describe({"role": "echo", "_block": {"role": "echo", "type": "echo", "delay_ms": 300, "feedback": 0.3, "mix": 0.12}})
    assert [k.get("mix") for k in delay["knobs"]] == [None, None, "echo"]
    room = gear.describe({"role": "ambience", "_block": {"role": "ambience", "type": "ir", "mix": 0.1, "trim_seconds": 1.5}})
    assert room["knobs"][0]["mix"] == "ambience" and room["knobs"][0]["mixValue"] == 0.1


def test_the_engine_reloads_then_presses_the_flipped_switches_again(sheet, tmp_path, monkeypatch):
    """A Program Change resets every block to the preset (D8): the toggles go after its load."""
    from guitarmood import engine as engine_mod
    log = tmp_path / "TONE3000.log"
    log.write_text("old\n")
    monkeypatch.setattr(engine_mod, "TONE3000_LOG", log)
    r = rig("12-purple-rain", sheet)
    monkeypatch.setattr(mixes, "set_mix", lambda stem, role, mix: (r, []))
    sent = []

    def run(cmd, check=False):
        sent.append(cmd[3:])
        if cmd[3].startswith("C"):  # TONE3000 logs the reload
            with open(log, "a") as fh:
                fh.write("Loaded preset: Purple Rain\n")
    monkeypatch.setattr(engine_mod.subprocess, "run", run)
    statuses = []
    eng = engine_mod.Engine(statuses.append, lambda e: None, lambda d: None, no_rig=True)
    eng._set_mix({"stem": "12-purple-rain", "role": "echo", "mix": 0.2, "pc": r["pc"], "channel": 0,
                  "toggles": [24, 26], "seq": 1}, "rigd:FCB")
    assert sent == [["C0", f"{r['pc']:02X}"], ["B0", "18", "7F"], ["B0", "1A", "7F"]]
    assert statuses[-1]["mix"]["phase"] == "live" and any("mixRig" in s for s in statuses)


def test_turning_the_qml_knob_sends_one_mix_once_it_settles():
    """Pedalboard.qml: a click on the pedal's body still stomps; three wheel notches on its MIX knob
    = one setMix, 3 % up, once the turn settles (not one preset reload per notch)."""
    import json
    import os
    import subprocess
    import sys
    from pathlib import Path
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    out = subprocess.run([sys.executable, str(Path(__file__).with_name("qml_mix_knob.py"))], env=env,
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout.strip().splitlines()[-1]) == [["press", 8], ["echo", 0.15]]
