"""The pedalboard's live knobs (turns.py over the repo's knobs.py): a delay's or room's MIX (experiments
D90) through tone.csv, the live preset file and rigd's tails, and the High Cut's FREQ (D91) through its CC."""

from types import SimpleNamespace

import pytest

import old_effects

from guitarmood import gear, turns
from guitarmood.turns import kb
from guitarmood.board import qr, t3k


@pytest.fixture(autouse=True)
def _old_presets(monkeypatch, tmp_path_factory):  # their delay and room inside TONE3000 (before D121's `fx`)
    old_effects.use(monkeypatch, tmp_path_factory)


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
    for side, name in turns.SIDES:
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
    kb.write_cell("12-purple-rain", "echo_mix", 0.2, sheet)
    after = sheet.read_text().splitlines()
    changed = [(a, b) for a, b in zip(before, after) if a != b]
    assert len(before) == len(after) and len(changed) == 1 and changed[0][1].startswith("12-purple-rain,")
    assert not t3k.tone_sheet(sheet)["errors"]
    assert kb.value(rig("12-purple-rain", sheet), "delay.mix") == 0.2


def test_only_delays_and_rooms_get_a_knob():
    lift = {"role": "echo", "type": "echo", "delay_ms": 5, "wet_db": -90, "mix": 1.0}
    assert not kb.adjustable(lift)  # Dream Theater's LEAD lift is a level, not a delay (D41)
    assert kb.adjustable({"role": "echo", "type": "echo", "delay_ms": 400, "mix": 0.12})
    assert kb.adjustable({"role": "echo2", "type": "echo", "delay_ms": 400, "mix": 0.12})
    assert kb.adjustable({"role": "ambience", "type": "ir", "mix": 0.1})
    assert not kb.adjustable({"role": "ambience", "type": "echo", "delay_ms": 440})  # no column (Radiohead's)


def test_a_plain_delay_takes_the_knob_as_its_cell(sheet):
    assert kb.cell_for("12-purple-rain", "delay.mix", 0.2) == 0.2


@pytest.mark.parametrize("stem,knob", [("22-this-charming-man", "room.mix"), ("21-hysteria-clean", "delay.mix")])
def test_an_always_on_reverb_solves_through_verb_db(sheet, stem, knob):
    """verb_db rescales these after the cell (D30): the cell is the one that plays at the knob's mix."""
    r = rig(stem, sheet)
    assert r["_verb_db"]
    want = round(kb.value(r, knob) * 1.5, 4)
    cell = kb.cell_for(stem, knob, want)
    assert abs(cell - want) > 0.005  # not the identity
    kb.write_cell(stem, kb.column(knob), cell, sheet)
    assert kb.value(rig(stem, sheet), knob) == pytest.approx(want, abs=1e-3)


def test_a_mix_turn_patches_the_live_preset_and_tone_csv(sheet, tmp_path, monkeypatch):
    monkeypatch.setattr(t3k, "PRESETS", tmp_path)
    r = rig("05-def-leppard-pyromania", sheet)  # a dual rig: both lanes' echo
    path = fake_preset(tmp_path, r)
    resolved, moved = turns.set_knob("05-def-leppard-pyromania", "delay.mix", 0.21)
    assert moved == [] and kb.value(resolved, "delay.mix") == 0.21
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
    resolved, moved = turns.set_knob("22-this-charming-man", "room.mix", 0.1)
    assert moved == [("left", amb)]
    label = r["left"][amb]["label"]
    tails = {0: {"convolvers": [{"labels": ["Other room"]}, {"labels": [label]}], "pcs": {str(r["pc"]): [1]}}}
    assert turns.tail_messages(resolved, "room.mix", 0, tails) == [("cc", qr.TAIL_CHANNELS[0], qr.TAIL_MIX_CC + 1, 13)]
    assert turns.tail_messages(resolved, "room.mix", 2, tails) == []  # no tails on that instance


def test_a_mix_turn_puts_tone_csv_back_on_a_failure(sheet, tmp_path, monkeypatch):
    monkeypatch.setattr(t3k, "PRESETS", tmp_path)  # no preset file there: patching fails
    before = sheet.read_bytes()
    with pytest.raises(FileNotFoundError):
        turns.set_knob("12-purple-rain", "delay.mix", 0.2)
    assert sheet.read_bytes() == before


def test_the_pedal_says_which_knob_turns():
    delay = gear.describe({"role": "echo", "_block": {"role": "echo", "type": "echo", "delay_ms": 300, "feedback": 0.3, "mix": 0.12}})
    assert [k.get("live", {}).get("knob") for k in delay["knobs"]] == [None, None, "delay.mix"]
    pedal2 = gear.describe({"role": "echo2", "_block": {"role": "echo2", "type": "echo", "delay_ms": 300, "feedback": 0.3, "mix": 0.12}})
    assert pedal2["knobs"][2]["live"]["knob"] == "delay2.mix"
    room = gear.describe({"role": "ambience", "_block": {"role": "ambience", "type": "ir", "mix": 0.1, "trim_seconds": 1.5}})
    assert room["knobs"][0]["live"] == {"knob": "room.mix", "v": 0.1, "lo": 0, "hi": 1, "step": 0.01, "dial": 25, "unit": "%",
                                        "how": "reload"}
    hicut = gear.describe({"role": "hicut", "_block": {}}, daw_settings={"hz": 7000.0})
    assert hicut["model"] == "High Cut" and hicut["knobs"][0]["live"]["knob"] == "hicut.freq"
    assert hicut["knobs"][0]["value"] == pytest.approx(10 * 5000 / 18000)


def test_the_engine_reloads_then_presses_the_flipped_switches_again(sheet, tmp_path, monkeypatch):
    """A Program Change resets every block to the preset (D8): the toggles go after its load."""
    from guitarmood import engine as engine_mod
    log = tmp_path / "TONE3000.log"
    log.write_text("old\n")
    monkeypatch.setattr(engine_mod, "TONE3000_LOG", log)
    r = rig("12-purple-rain", sheet)
    monkeypatch.setattr(turns, "set_knob", lambda stem, knob, v: (r, []))
    sent = []

    def run(cmd, check=False):
        sent.append(cmd[3:])
        if cmd[3].startswith("C"):  # TONE3000 logs the reload
            with open(log, "a") as fh:
                fh.write("Loaded preset: Purple Rain\n")
    monkeypatch.setattr(engine_mod.subprocess, "run", run)
    statuses = []
    eng = engine_mod.Engine(statuses.append, lambda e: None, lambda d: None, no_rig=True)
    eng._set_knob({"stem": "12-purple-rain", "knob": "delay.mix", "value": 0.2, "pc": r["pc"], "channel": 0,
                   "toggles": [24, 26], "seq": 1}, "rigd:FCB")
    assert sent == [["C0", f"{r['pc']:02X}"], ["B0", "18", "7F"], ["B0", "1A", "7F"]]
    assert statuses[-1]["knob"]["phase"] == "live" and any("knobRig" in s for s in statuses)


def test_the_high_cut_turns_by_its_cc_with_no_reload(sheet, tmp_path, monkeypatch):
    """The High Cut is a DAW stage (D91): tone.csv's hicut_hz cell, then its CC; TONE3000 untouched."""
    from guitarmood import engine as engine_mod
    monkeypatch.setattr(t3k, "PRESETS", tmp_path)  # no preset file: a reload would fail
    sent = []
    monkeypatch.setattr(engine_mod.subprocess, "run", lambda cmd, check=False: sent.append(cmd[3:]))
    statuses = []
    eng = engine_mod.Engine(statuses.append, lambda e: None, lambda d: None, no_rig=True)
    r = rig("00-maiden-heavy", sheet)
    eng._set_knob({"stem": "00-maiden-heavy", "knob": "hicut.freq", "value": 6000, "pc": r["pc"], "channel": 0,
                   "toggles": [24], "seq": 1}, "rigd:FCB")
    v = f"{qr.hicut_cc(6000):02X}"
    assert sent == [["B0", f"{qr.CC_HICUT:02X}", v, "B0", f"{qr.CC_HARMONY_HICUT:02X}", v]]  # the harmony follows
    assert statuses[-1]["knob"]["phase"] == "live"
    assert kb.value(rig("00-maiden-heavy", sheet), "hicut.freq") == 6000
    clean = rig("01-maiden-clean", sheet)
    assert turns.cc_messages(clean, "hicut.freq", 1) == [("cc", 0, qr.CC_CLEAN_HICUT, qr.hicut_cc(kb.value(clean, "hicut.freq")))]


def test_only_live_knobs_turn_on_the_board():
    assert turns.how("delay.mix") == "reload" and turns.how("hicut.freq") == "cc"
    assert turns.how("nope") is None
    with pytest.raises(ValueError):  # a preset without `fx` has none of its knobs
        turns.set_knob("12-purple-rain", "delay.time", 400)


def test_turning_the_qml_knob_sends_one_turn_once_it_settles():
    """Pedalboard.qml: a click on the pedal's body still stomps; three wheel notches on its MIX knob
    = one setKnob, 3 % up, once the turn settles (not one preset reload per notch). The same on the
    High Cut's FREQ: three notches = 600 Hz. Then + PEDAL at the board's open end asks VIBE."""
    import json
    import os
    import subprocess
    import sys
    from pathlib import Path
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    out = subprocess.run([sys.executable, str(Path(__file__).with_name("qml_knob.py"))], env=env,
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout.strip().splitlines()[-1])[:4] == [["press", 8], ["delay.mix", 0.15], ["hicut.freq", 7600.0], ["vibe", "pedal"]]


# ---------------------------------------------------------------- D97: heard while it turns

def test_a_turning_high_cut_is_previewed_by_its_cc_with_nothing_written(sheet):
    before = sheet.read_bytes()
    r = rig("00-maiden-heavy", sheet)
    v = qr.hicut_cc(9000)
    assert turns.preview_messages(r, "hicut.freq", 9000, 0) == [("cc", 0, qr.CC_HICUT, v), ("cc", 0, qr.CC_HARMONY_HICUT, v)]
    assert turns.preview_messages(r, "hicut.freq", 99999, 0) == turns.preview_messages(r, "hicut.freq", 20000, 0)  # clamped
    assert sheet.read_bytes() == before


def test_a_moved_reverb_previews_its_tail_mix_on_rigd_only(sheet):
    r = rig("22-this-charming-man", sheet)
    amb = [b for b in r["left"] if b.get("role") == "ambience"][0]
    tails = {0: {"convolvers": [{"labels": ["Other room"]}, {"labels": [amb["label"]]}], "pcs": {str(r["pc"]): [0, 1]}}}
    assert turns.preview_messages(r, "room.mix", 0.2, 0, rigd=True, tails=tails) == \
        [("cc", qr.TAIL_CHANNELS[0], qr.TAIL_MIX_CC + 1, 25)]
    assert turns.preview_messages(r, "room.mix", 0.2, 0, rigd=False, tails=tails) == []  # Qtractor: at the release


def test_a_block_inside_tone3000_has_no_preview(sheet):
    """Every value of it is a preset reload: heard once, at the release. A lone tail of the preset
    that isn't this block's (tail_messages' fallback) is never borrowed for a preview."""
    r = rig("12-purple-rain", sheet)
    tails = {0: {"convolvers": [{"labels": ["Some other reverb"]}], "pcs": {str(r["pc"]): [0]}}}
    assert turns.preview_messages(r, "delay.mix", 0.3, 0, rigd=True, tails=tails) == []
    assert turns.preview_messages(r, "delay.time", 400, 0, rigd=True, tails=tails) == []
    assert turns.preview_messages(None, "hicut.freq", 9000, 0) == []


def test_only_the_newest_preview_is_sent_and_before_the_turn_it_ends(sheet, tmp_path, monkeypatch):
    from guitarmood import engine as engine_mod
    monkeypatch.setattr(t3k, "PRESETS", tmp_path)
    sent = []
    monkeypatch.setattr(engine_mod.subprocess, "run", lambda cmd, check=False, **k: sent.append(cmd[3:]))
    monkeypatch.setattr(engine_mod.qr, "qtractor_port", lambda: "rigd:FCB")
    monkeypatch.setattr(engine_mod.qr, "pid", lambda: 1)
    eng = engine_mod.Engine(lambda s: None, lambda e: None, lambda d: None)
    r = rig("00-maiden-heavy", sheet)
    for hz in (7000, 8000, 9000):
        eng.preview_knob("hicut.freq", turns.preview_messages(r, "hicut.freq", hz, 0))
    eng.set_knob("00-maiden-heavy", "hicut.freq", 9200, r["pc"], 0, [], "Maiden")
    assert eng.actions.qsize() == 2  # one preview (the newest), then the turn
    import threading
    threading.Thread(target=eng._act_loop, daemon=True).start()
    import time
    for _ in range(200):
        if len(sent) >= 2:
            break
        time.sleep(0.01)
    v9, v92 = f"{qr.hicut_cc(9000):02X}", f"{qr.hicut_cc(9200):02X}"
    assert sent[0] == ["B0", f"{qr.CC_HICUT:02X}", v9, "B0", f"{qr.CC_HARMONY_HICUT:02X}", v9]  # one aseqsend, both CCs
    assert sent[1] == ["B0", f"{qr.CC_HICUT:02X}", v92, "B0", f"{qr.CC_HARMONY_HICUT:02X}", v92]
    assert kb.value(rig("00-maiden-heavy", sheet), "hicut.freq") == 9200  # only the release is kept


def test_a_dragged_knob_is_heard_while_it_turns_and_kept_at_the_release():
    """Pedalboard.qml (tests/qml_knob_live.py): a 0.5 s drag on the High Cut previews every ~30 ms
    (no faster) and is kept once, at the release, with no settle; a wheel flick on a MIX that reloads
    is kept 100 ms after its last notch."""
    import json
    import os
    import subprocess
    import sys
    from pathlib import Path
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    out = subprocess.run([sys.executable, str(Path(__file__).with_name("qml_knob_live.py"))], env=env,
                         capture_output=True, text=True, timeout=180)
    assert out.returncode == 0, out.stderr
    got = json.loads(out.stdout.strip().splitlines()[-1])
    hc = [p for p in got["previews"] if p[1] == "hicut.freq"]
    gaps = [b[0] - a[0] for a, b in zip(hc, hc[1:])]
    assert len(hc) >= 8 and min(gaps) >= 25, gaps  # throttled to ~30 ms
    assert hc[-1][2] == 9400.0  # the last value of the drag was heard
    (t_set, knob, v), (t_mix, mix, mv) = got["calls"]
    assert (knob, v) == ("hicut.freq", 9400.0)
    assert got["release_ms"] <= t_set <= got["release_end_ms"]  # kept by the release itself, no settle
    assert (mix, mv) == ("delay.mix", 0.14) and 90 <= t_mix - got["wheel_ms"]  # settled, not at the notch
    assert t_mix < got["settle_350_ms"]  # ...on the MIX's shorter (reload) settle, before a 350 ms one


def test_the_bridge_previews_the_playing_preset_and_shows_nothing_new(sheet):
    from guitarmood import app as app_mod
    calls = []
    r = rig("00-maiden-heavy", sheet)

    class Eng:
        def preview_knob(self, *a):
            calls.append(a)

    class Fake:
        closing = False
        engine = Eng()
        rig = SimpleNamespace(fx_state=lambda: None)
        _playing = lambda self: (r, "00-maiden-heavy", r["pc"], 0, [])  # noqa: E731
    app_mod.Bridge.previewKnob(Fake(), "hicut.freq", 9000.0)
    app_mod.Bridge.previewKnob(Fake(), "delay.time", 400.0)  # not a live knob: nothing
    v = qr.hicut_cc(9000)
    assert calls == [("hicut.freq", [("cc", 0, qr.CC_HICUT, v), ("cc", 0, qr.CC_HARMONY_HICUT, v)])]
    assert kb.value(r, "hicut.freq") != 9000.0  # the board's copy waits for the release (setKnob)
