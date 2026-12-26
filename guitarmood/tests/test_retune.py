import xml.etree.ElementTree as ET

import pytest

from guitarmood import engine as engine_mod
from guitarmood import retune
from guitarmood.board import qr, t3k


def test_the_shift_is_named_in_semitones():
    """No note names (D88): the TUNING buttons step semitones from the guitar's own tuning."""
    assert retune.name(0) == "no pitch shift" and retune.name(-1) == "-1 semitone"
    assert retune.name(-4) == "-4 semitones" and retune.name(12) == "+12 semitones"
    assert (retune.LOWEST, retune.HIGHEST) == (-12, 12)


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
    col = old[0].split(",").index("pitch_st")
    a, b = changed[0][0].split(","), changed[0][1].split(",")
    assert a[0] == "*" and b[col] == "-1" and a[:col] + a[col + 1:] == b[:col] + b[col + 1:]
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


def test_the_retune_sysex():
    assert retune.sysex(-4) == ["F0", "7D", "01", "3C", "F7"] and retune.sysex(0)[3] == "40"
    with pytest.raises(ValueError):
        retune.sysex(13)


def live_fakes(monkeypatch, sheet, answer):
    """A fake rigd for Engine._retune: `answer(sent)` is the pitch its state file shows."""
    steps, statuses, sent = [], [], []
    monkeypatch.setattr(retune, "set_tuning", lambda s: steps.append(("set", s)) or 39)
    monkeypatch.setattr(qr, "down", lambda: steps.append("down"))
    monkeypatch.setattr(engine_mod.Engine, "_bring_up", lambda self: steps.append("up"))
    monkeypatch.setattr(qr.rig_host, "RIGD", True)
    monkeypatch.setattr(qr, "rigd_state", lambda: {"pitch": answer(sent)})
    monkeypatch.setattr(engine_mod.subprocess, "run", lambda cmd, check=False: sent.append(cmd) or steps.append("sysex"))
    eng = engine_mod.Engine(statuses.append, lambda ev: None, lambda daw: None, no_rig=True)
    return eng, steps, statuses, sent


def test_rigd_retunes_live_without_a_restart(sheet, monkeypatch):
    """D89: rigd sets TONE3000's shifter parameters live: the retune goes out first, the files
    follow (the next start comes up there too), and nothing goes down or comes up."""
    eng, steps, statuses, sent = live_fakes(monkeypatch, sheet, lambda sent: -4 if sent else 0)
    eng._retune(-4, "128:0")
    assert sent == [["aseqsend", "-p", "128:0", "F0", "7D", "01", "3C", "F7"]]
    assert steps == ["sysex", ("set", -4)], "no down, no up: no restart"
    pitch = [s["pitch"] for s in statuses if "pitch" in s]
    assert (pitch[0]["phase"], pitch[-1]["phase"], pitch[-1]["st"]) == ("applying", "live", -4)
    assert "retunedLive" in statuses[-1] and not any("rigRestarted" in s for s in statuses)


def test_a_retune_rigd_never_takes_says_so(sheet, monkeypatch):
    eng, steps, statuses, _ = live_fakes(monkeypatch, sheet, lambda sent: 0)
    eng._retune_live(-4, "128:0", timeout=0.05)
    last = [s["pitch"] for s in statuses if "pitch" in s][-1]
    assert last["phase"] == "error" and "next start" in last["detail"] and ("set", -4) in steps


def test_an_older_rigd_still_restarts(sheet, monkeypatch):
    """A rigd whose state file has no `pitch` can't retune live: the restart, as before."""
    eng, steps, _, _ = live_fakes(monkeypatch, sheet, lambda sent: 0)
    monkeypatch.setattr(qr, "rigd_state", lambda: {"plugins": {}})
    monkeypatch.setattr(engine_mod, "running_session", lambda: None)
    eng._retune(-1, "128:0")
    assert steps[:3] == [("set", -1), "down", "up"]


def test_a_preset_carries_no_tuning_while_rigd_plays_it(sheet, tmp_path, monkeypatch):
    """D124: a preset's file set TONE3000's shifter on every Program Change, under rigd's own: -4 became -8."""
    monkeypatch.setenv("RIG_DOWNSHIFT", "rigd")
    path = t3k.build_presets(["Maiden Clean"], tmp_path)["Maiden Clean"]
    before = path.read_bytes()
    for st, carried in ((-4, 0), (-12, 0), (2, 2), (0, 0)):  # up is TONE3000's: a file without it would turn it off
        retune.write_star(st, sheet)
        rigs = t3k.load_rigs(t3k.tone_sheet(sheet))
        retune.write_presets(tmp_path, rigs)
        built = t3k.build_presets(["Maiden Clean"], tmp_path / "built")["Maiden Clean"] if t3k.TONE_CSV == sheet else path
        for f in (path, built):
            p = {q.get("id"): q.get("value") for q in t3k.load_t3kb(f.read_bytes()).child("Params").children}
            assert (p["pitchEnabled"], p["pitchSemitones"]) == (float(bool(carried)), float(carried)), (st, f)
        rig = next(r for r in rigs if r["name"] == "Maiden Clean")
        assert (t3k.preset_params(rig).get("pitchSemitones") or 0) == st  # the rig still starts at the whole tuning
    assert path.read_bytes() == before
