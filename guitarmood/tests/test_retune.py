import xml.etree.ElementTree as ET

import pytest

from guitarmood import engine as engine_mod
from guitarmood import retune
from guitarmood.board import qr, t3k


def test_the_buttons_count_from_the_string_counts_own_standard():
    t = retune.guitar_tuning({"strings": 7, "tuning": "B E A D G B E"})
    assert [c["note"] for c in t["choices"]] == ["A", "A#", "B", "C", "C#"]
    assert (t["st"], t["name"]) == (0, "B standard")
    six = retune.guitar_tuning({"strings": 6, "tuning": "D G C F A D"})
    assert [c["note"] for c in six["choices"]] == ["D", "D#", "E", "F", "F#"] and six["st"] == -2


def test_c_standard_on_a_seven_string():
    assert retune.standard(1, 7) == "C F A# D# G# C F"
    t = retune.guitar_tuning({"strings": 7, "tuning": "C F A# D# G# C F"})
    assert (t["st"], t["name"]) == (1, "C standard")
    assert retune.offset("C F Bb Eb Ab C F") == 1  # flats read the same
    assert retune.standard(0, 8) == "F# B E A D G B E" and retune.standard(0, 6) == "E A D G B E"


def test_a_tuning_that_isnt_standard_lights_no_button():
    t = retune.guitar_tuning({"strings": 7, "tuning": "A E A D G B E"})  # drop A
    assert t["st"] is None and t["name"] == "A E A D G B E"
    assert retune.guitar_tuning({})["tuning"] == "B E A D G B E"  # no tuning yet: plain standard


def test_the_shifter_names_say_semitones():
    assert retune.name(0) == "no pitch shift" and retune.name(-1) == "-1 semitone" and retune.name(2) == "+2 semitones"


@pytest.fixture
def sheet(tmp_path):
    path = tmp_path / "tone.csv"
    path.write_bytes(t3k.TONE_CSV.read_bytes())
    return path


def test_write_star_touches_one_cell(sheet):
    before = sheet.read_bytes()
    retune.write_star(-1, sheet)
    assert retune.current(sheet) == -1
    old, new = before.decode().splitlines(), sheet.read_text().splitlines()
    changed = [(a, b) for a, b in zip(old, new) if a != b]
    assert len(old) == len(new) and len(changed) == 1
    assert changed[0][0].startswith("*,") and changed[0][1].endswith(",-1")
    assert not t3k.tone_sheet(sheet)["errors"]
    retune.write_star(0, sheet)
    assert sheet.read_bytes() == before  # back to B: byte for byte what it was


def test_write_star_refuses_out_of_range(sheet):
    with pytest.raises(ValueError):
        retune.write_star(13, sheet)


def test_every_preset_follows_the_star_row(sheet):
    retune.write_star(-1, sheet)
    rigs = t3k.load_rigs(t3k.tone_sheet(sheet))
    assert {retune.expected(r["name"], rigs) for r in rigs} == {(True, -1)}
    retune.write_star(0, sheet)
    rigs = t3k.load_rigs(t3k.tone_sheet(sheet))
    assert {retune.expected(r["name"], rigs) for r in rigs} == {(False, 0)}


def session(loaded):
    """A Qtractor session with TONE3000 instances: {label: (preset, enabled, semitones)}."""
    root = ET.Element("session")
    for label, (preset, on, st) in loaded.items():
        params = [t3k.Node("PARAM").set("id", "pitchEnabled").set("value", float(on)),
                  t3k.Node("PARAM").set("id", "pitchSemitones").set("value", float(st)),
                  t3k.Node("PARAM").set("id", "inputLevel").set("value", 0.5)]
        state = t3k.Node("T3KState").set("activePresetName", preset)
        state.children = [t3k.Node("PARAMETERS", children=params)]
        p = ET.SubElement(root, "plugin")
        ET.SubElement(p, "label").text = label
        cfg = ET.SubElement(ET.SubElement(p, "configs"), "config", key="state")
        cfg.text = qr.qcompress(t3k.dump_t3kb(state))
    lv2 = ET.SubElement(root, "plugin")
    ET.SubElement(lv2, "label").text = "Wah"
    return root


MAIDEN = {"TONE3000 Heavy": "Maiden Heavy", "TONE3000 Clean": "Maiden Clean", "TONE3000 Harmony": "Maiden Harmony"}


def test_instances_reads_the_plugin_state():
    root = session({"TONE3000 Heavy": ("Maiden Heavy", True, -1), "TONE3000 Clean": ("Maiden Clean", False, 0)})
    assert retune.instances(root) == {"TONE3000 Heavy": {"preset": "Maiden Heavy", "on": True, "st": -1},
                                      "TONE3000 Clean": {"preset": "Maiden Clean", "on": False, "st": 0}}


def test_mismatches_name_the_instance_that_missed(sheet):
    retune.write_star(1, sheet)
    rigs = t3k.load_rigs(t3k.tone_sheet(sheet))
    good = retune.instances(session({k: (v, True, 1) for k, v in MAIDEN.items()}))
    assert retune.mismatches(good, rigs) == []
    stale = retune.instances(session({**{k: (v, True, 1) for k, v in MAIDEN.items()},
                                      "TONE3000 Clean": ("Maiden Clean", False, 0)}))
    assert retune.mismatches(stale, rigs) == ["Clean (Maiden Clean) at +0 st, wants +1"]


def test_write_presets_sets_only_the_pitch_params(sheet, tmp_path):
    rigs0 = t3k.load_rigs(t3k.tone_sheet(sheet))
    path = t3k.build_presets(["Maiden Clean"], tmp_path)["Maiden Clean"]

    def read():
        return {q.get("id"): q.get("value") for q in t3k.load_t3kb(path.read_bytes()).child("Params").children}

    before = read()
    retune.write_star(-1, sheet)
    rigs = t3k.load_rigs(t3k.tone_sheet(sheet))
    assert retune.write_presets(tmp_path, rigs) == 1
    after = read()
    assert (after["pitchEnabled"], after["pitchSemitones"]) == (1.0, -1.0)
    assert {k: v for k, v in after.items() if k not in retune.PITCH_PARAMS} == \
        {k: v for k, v in before.items() if k not in retune.PITCH_PARAMS}
    assert retune.write_presets(tmp_path, rigs) == 0  # already there: nothing rewritten
    assert retune.write_presets(tmp_path, rigs0) == 1 and read() == before  # and back to B




def restart_fakes(monkeypatch, sheet, st, after, down=None):
    """A fake rig for Engine._retune: records the order of its steps."""
    retune.write_star(st, sheet)
    rigs = t3k.load_rigs(t3k.tone_sheet(sheet))
    steps, statuses = [], []
    monkeypatch.setattr(retune, "set_tuning", lambda s: steps.append(("set", s)) or 39)
    monkeypatch.setattr(t3k, "load_rigs", lambda sheet=None: rigs)
    monkeypatch.setattr(qr, "down", down or (lambda: steps.append("down")))
    monkeypatch.setattr(engine_mod.Engine, "_bring_up", lambda self: steps.append("up"))
    monkeypatch.setattr(engine_mod, "running_session", lambda: steps.append("save") or session(after))
    eng = engine_mod.Engine(statuses.append, lambda ev: None, lambda daw: None, no_rig=True)
    return eng, steps, statuses


def test_retune_restarts_the_rig_and_checks_it(sheet, monkeypatch):
    """D33: no Program Change moves the global pitch shifter, so a retune writes the presets,
    restarts the rig (which starts every instance at the new pitch) and reads it back."""
    eng, steps, statuses = restart_fakes(monkeypatch, sheet, -1, {k: (v, True, -1) for k, v in MAIDEN.items()})
    eng._retune(-1)
    assert steps == [("set", -1), "down", "up", "save"]
    pitch = [s["pitch"] for s in statuses if "pitch" in s]
    assert pitch[0]["phase"] == "applying" and (pitch[-1]["phase"], pitch[-1]["name"]) == ("live", "-1 semitone")
    assert any(s.get("engine") == "starting" for s in statuses), "the overlay says the rig is restarting"
    assert "rigRestarted" in statuses[-1]


def test_retune_says_so_when_an_instance_missed(sheet, monkeypatch):
    eng, _, statuses = restart_fakes(monkeypatch, sheet, -1, {k: (v, False, 0) for k, v in MAIDEN.items()})
    eng._retune(-1)
    last = [s["pitch"] for s in statuses if "pitch" in s][-1]
    assert last["phase"] == "error" and "Heavy (Maiden Heavy) at +0 st, wants -1" in last["detail"]


def test_a_failed_restart_is_an_error_not_a_dead_thread(sheet, monkeypatch):
    def down():
        raise SystemExit("Qtractor still running (a dialog may be open)")

    eng, steps, statuses = restart_fakes(monkeypatch, sheet, 1, {}, down=down)
    with pytest.raises(RuntimeError, match="dialog"):  # _act_loop turns it into the footer's error
        eng._retune(1)
    assert "up" not in steps
    assert statuses[-1] == {"engine": "error", "detail": "Qtractor still running (a dialog may be open)"}


def test_a_fresh_start_installs_the_presets_first(monkeypatch):
    """A merged rigs/ change goes live on the next launch: build the presets, then the session."""
    steps = []
    monkeypatch.delenv("GUITARMOOD_NO_BUILD", raising=False)
    monkeypatch.setattr(qr, "pid", lambda: None)
    monkeypatch.setattr(t3k, "build", lambda: steps.append("presets"))
    monkeypatch.setattr(qr, "up", lambda helper=True: steps.append("up"))
    monkeypatch.setattr(qr, "qtractor_port", lambda: None)
    monkeypatch.setattr(engine_mod.time, "sleep", lambda s: None)
    statuses = []
    eng = engine_mod.Engine(statuses.append, lambda ev: None, lambda daw: None, no_rig=True)
    eng._bring_up()
    assert steps == ["presets", "up"]
    monkeypatch.setattr(t3k, "build", lambda: (_ for _ in ()).throw(SystemExit("TONE3000 is running — quit it first.")))
    steps.clear()
    eng._bring_up()
    assert steps == ["up"] and any("presets not rebuilt" in s.get("warning", "") for s in statuses)


def test_a_tuning_button_saves_the_guitars_tuning_and_moves_no_sound(monkeypatch):
    """The owner tuned the strings to C: the button says so in the profile, the tuner restarts
    on the new targets, and the rig is neither shifted nor restarted."""
    from guitarmood import app as app_mod
    calls = []
    fake = type("Fake", (), {})()
    fake.closing, fake.tuner = False, object()
    fake._tuner = lambda on: calls.append(("tuner", on))
    fake._refresh_guitars = lambda: calls.append("refresh")
    fake._on_status = lambda patch: calls.append(patch)
    fake.engine = type("E", (), {"retune": lambda self, st: calls.append(("retune", st))})()
    guitars = app_mod.calibrate.guitars
    guitars.save({"id": "boden", "name": "Boden", "strings": 7, "tuning": "B E A D G B E", "match": guitars.flat_match()})
    guitars.set_active("boden")
    app_mod.Bridge.setTuning(fake, 1)
    assert guitars.active()["tuning"] == "C F A# D# G# C F"
    assert retune.guitar_tuning(guitars.active())["name"] == "C standard"
    assert calls == [("tuner", False), ("tuner", True), "refresh"]  # no ("retune", …): nothing restarts
    calls.clear()
    app_mod.Bridge.setTuning(fake, 1)  # already there: nothing at all
    assert calls == []
