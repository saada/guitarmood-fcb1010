"""rig_host: the rig's host and its names, and what GuitarMood reads from a running rigd."""

import json

from guitarmood import engine, health
from guitarmood.board import qr

rig_host = qr.rig_host


def test_tests_run_on_the_default_host():
    assert rig_host.HOST == rig_host.DEFAULT == "rigd" and rig_host.MIDI_DEST == ("rigd", "FCB")
    assert rig_host.GUITAR_IN == "rigd-front:in" and rig_host.RECORD_PRINT_IN == ("rigd-bus:print_l", "rigd-bus:print_r")


def test_the_choice_comes_from_the_environment_then_the_file(tmp_path, monkeypatch):
    monkeypatch.setattr(rig_host, "HOST_FILE", tmp_path / "host")
    monkeypatch.delenv("RIG_HOST")
    assert rig_host.chosen() == "rigd"
    (tmp_path / "host").write_text("qtractor\n")
    assert rig_host.chosen() == "qtractor"
    monkeypatch.setenv("RIG_HOST", "rigd")
    assert rig_host.chosen() == "rigd"
    monkeypatch.setenv("RIG_HOST", "carla")  # not a host: the default
    assert rig_host.chosen() == "rigd"


def rows(**bq):
    return {k.replace("_", "-"): {"bq": v} for k, v in bq.items()}


def test_qtractors_load_is_its_node(monkeypatch):
    monkeypatch.setattr(rig_host, "RIGD", False)
    monkeypatch.setattr(rig_host, "NODE_PREFIX", "Qtractor")
    assert rig_host.load({"Qtractor": {"bq": 0.47}, "alsa_output": {"bq": 0.01}}) == 0.47
    assert rig_host.load({"alsa_output": {"bq": 0.01}}) is None


def test_rigds_load_is_its_critical_path():
    load = rig_host.load(rows(rigd_front=0.01, rigd_heavy=0.16, rigd_clean=0.27, rigd_harmony=0.10, rigd_bus=0.01))
    assert round(load, 2) == 0.29  # front + the slowest instance + bus: the instances run in parallel


def test_joining_rigd_reads_its_state_file(tmp_path, monkeypatch):
    state = tmp_path / "state.json"
    state.write_text(json.dumps({"pid": 1, "plugins": {"Wah": True, "Octaver": False, "Tuner Mute": True,
                                                        "Harmony In": False, "Guitar Gate": True}}))
    monkeypatch.setattr(qr, "RIGD_STATE", state)
    assert engine.read_daw_toggles() == {"wah": True, "octaver": False, "tuner": True, "harmony": False, "fx": []}
    state.write_text(json.dumps({"pid": 1, "plugins": {}, "fx": {"preset": 36, "lead": True, "params": {"delay.on": True}}}))
    assert engine.read_daw_toggles()["fx"] == [("pc", 0, 36), ("cc", 11, 110, 127), ("cc", 11, 40, 127), ("cc", 11, 20, 0)]


def test_running_looks_for_the_hosts_process(tmp_path):
    (tmp_path / "42").mkdir()
    (tmp_path / "42" / "comm").write_text("rigd\n")
    assert health.qtractor_running(tmp_path)  # the default host's process
    assert not health.qtractor_running(tmp_path, name="qtractor")


def test_rigds_ears_are_used_only_when_rigd_offers_them(tmp_path, monkeypatch):
    """D112: the live judge and the tuner hear through rigd's ears when the running rigd names a socket that
    is there; Qtractor, an older rigd, a stale state file or RIG_EARS=0 keep the Python path."""
    sock = tmp_path / "ears.sock"
    state = {"pid": 1, "ears": str(sock)}
    assert rig_host.ears(state, env={}) is None  # the socket isn't there (a rigd that stopped)
    sock.write_text("")
    assert rig_host.ears(state, env={}) == str(sock)
    assert rig_host.ears(state, env={"RIG_EARS": "0"}) is None
    assert rig_host.ears({"pid": 1}, env={}) is None  # a rigd built before D112
    assert rig_host.ears(None, env={}) is None
    monkeypatch.setattr(rig_host, "RIGD", False)
    assert rig_host.ears(state, env={}) is None  # Qtractor hosts the rig
