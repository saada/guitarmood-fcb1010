"""The High Cut every pedalboard ends with (experiments D91): tone.csv hicut_hz, its CCs after each
Program Change, the session's three LSP stages, and the knob an agent turns (knobs.py)."""

import csv
import xml.etree.ElementTree as ET

import pytest

from guitarmood import state
from guitarmood.board import Board, fcb, qr, t3k
from guitarmood.turns import kb


@pytest.fixture
def sheet(tmp_path, monkeypatch):
    path = tmp_path / "tone.csv"
    path.write_bytes(t3k.TONE_CSV.read_bytes())
    monkeypatch.setattr(t3k, "TONE_CSV", path)
    return path


def test_every_preset_has_a_cutoff_by_its_kind():
    """House 7 kHz (the fizz cut that costs no presence, D91), @clean 10 kHz, @acoustic 16 kHz; a cutoff on the preset's own row is the owner's."""
    rigs = t3k.load_rigs()
    with open(t3k.TONE_CSV) as f:
        own = {row["preset"]: float(row["hicut_hz"]) for row in csv.DictReader(f) if row["preset"][:1].isdigit() and row["hicut_hz"]}
    sheet = t3k.tone_sheet()
    for r in rigs:
        hz = r["daw"]["hicut_hz"]
        tags = sheet["tags"].get(t3k.rig_stem(r) or "", [])
        want = own.get(t3k.rig_stem(r)) or (16000 if "acoustic" in tags else 10000 if "clean" in tags else 7000)
        if r.get("_file", "").endswith(".json"):
            assert hz == want, r["name"]
    harmony = [r for r in rigs if not t3k.rig_stem(r)]
    assert harmony and all(h["daw"]["hicut_hz"] == 7000 for h in harmony)  # the partner plays its heavy's


def test_the_column_reads_back_through_tone_settings():
    r = next(r for r in t3k.load_rigs() if r["pc"] == 0)
    assert t3k.tone_settings(r)["hicut_hz"] == 7000


def test_a_cc_lands_within_half_a_step_of_the_cutoff():
    step = (qr.HICUT_RANGE[1] - qr.HICUT_RANGE[0]) / 127
    for hz in (2000, 6000, 7000, 10000, 16000, 20000):
        assert abs(qr.hicut_hz(qr.hicut_cc(hz)) - hz) <= step / 2 + 0.1
    assert qr.hicut_cc(0) == 0 and qr.hicut_cc(99999) == 127


def test_each_instance_gets_its_own_cc():
    s = {0: 7000.0, 1: 10000.0}
    assert qr.hicut_ccs(0, 0, s) == [(qr.CC_HICUT, 37), (qr.CC_HARMONY_HICUT, 37)]  # the harmony plays the heavy's
    assert qr.hicut_ccs(1, 1, s) == [(qr.CC_CLEAN_HICUT, 53)]
    assert qr.hicut_ccs(2, 0, s) == [] and qr.hicut_ccs(0, 99, s) == []


def test_the_high_cut_ccs_are_free():
    """One observer per CC in Qtractor: nothing else on MIDI ch 1 may use them, and none is a MIDI
    (N)RPN selector or data entry, which a host may decode instead of passing on."""
    mine = {qr.CC_HICUT, qr.CC_CLEAN_HICUT, qr.CC_HARMONY_HICUT}
    taken = {v for k, v in vars(qr).items() if k.startswith("CC_") and isinstance(v, int) and v not in mine}
    taken |= {qr.CC_HARMONY_SCALE + n for n in range(3)} | {cc for _, cc in qr.HEAVY_MIDI_MAP + qr.TONE3000_MIDI_MAP}
    taken |= {t3k.SCENE_DRIVE_CC, t3k.SCENE_SELECT_CC, fcb.VOLUME_CC, fcb.VOLUME_CC + 32}
    taken |= set(range(qr.guitars.CC_GAIN, qr.guitars.CC_GAIN + 7)) | {qr.guitars.CC_GATE}
    taken |= {qr.whammy_mod.CC_ARMED, qr.whammy_mod.CC_ACTIVE} if hasattr(qr, "whammy_mod") else set()
    assert len(mine) == 3 and not mine & taken
    assert not mine & {6, 38, 96, 97, 98, 99, 100, 101} and all(cc < 120 for cc in mine)


def test_every_program_change_is_followed_by_its_high_cut():
    hz = qr.hicut_settings()
    for bank, sw, msgs in fcb.layout():
        for i, m in enumerate(msgs):
            if m[0] != "pc" or m[1] not in (0, 1):
                continue
            want = [("cc", 0, cc, v) for cc, v in qr.hicut_ccs(m[1], m[2], hz)]
            assert all(w in msgs[i + 1:] for w in want), (bank, sw, m)


def test_the_session_ends_every_instance_with_a_high_cut():
    root = ET.fromstring(qr.session_xml(tails={}).split("\n", 2)[2])
    for track, label, cc in (("Heavy", "High Cut", qr.CC_HICUT), ("Clean", "Clean High Cut", qr.CC_CLEAN_HICUT),
                             ("Harmony", "Harmony High Cut", qr.CC_HARMONY_HICUT)):
        t = next(t for t in root.iter("track") if t.get("name") == track)
        plugins = t.find("plugins").findall("plugin")
        last = plugins[-1]
        assert last.findtext("label") == label and last.findtext("filename") == qr.HICUT_URI, track
        params = {int(p.get("index")): float(p.text) for p in last.find("params")}
        assert params[22] == qr.HICUT_SLOPE and params[21] == 2  # Butterworth low-pass, 24 dB/oct
        ctl = [(int(c.findtext("param")), int(c.get("index")), c.findtext("hook")) for c in last.iter("controller")]
        assert ctl == [(cc, qr.HICUT_PORT, "1")]


def test_the_board_ends_with_the_high_cut():
    rig = state.RigState(Board())
    chain = rig.chain()
    assert chain[-1]["role"] == "hicut" and chain[-1]["gear"]["knobs"][0]["live"]["knob"] == "hicut.freq"


def test_an_agent_turns_the_same_knob(sheet, capsys):
    """knobs.py: what Vibe runs, the same column and solve as the pedalboard's knob."""
    assert kb.main(["Maiden Heavy", "hicut.freq=6500", "reverb.db=-15"]) == 0
    r = next(r for r in t3k.load_rigs() if r["pc"] == 0)
    assert kb.value(r, "hicut.freq") == 6500 and kb.value(r, "reverb.db") == -15
    assert "7000 -> 6500" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        kb.main(["Maiden Heavy", "delay.mix=0.2"])  # its delay is rigd's: delay.db
