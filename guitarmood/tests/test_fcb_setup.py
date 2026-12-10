"""The FCB1010 setup guide (fcb_setup.py): finding the pedal, sending the universal map, the press
test, and knowing it's done. Nothing is ever sent to a real pedal: rig.py's send is stood in for,
and the one end-to-end check listens to a virtual ALSA port posing as the FCB."""

import io
import json
import subprocess
import time

import pytest

from guitarmood import fcb_setup


@pytest.fixture
def qapp():
    from PySide6.QtCore import QCoreApplication
    return QCoreApplication.instance() or QCoreApplication([])


def wait_for(qapp, cond, timeout=10):
    t = time.monotonic()
    while not cond():
        assert time.monotonic() - t < timeout, "timed out"
        qapp.processEvents()
        time.sleep(0.02)


PORTS = ["Midi Through:Midi Through Port-0 14:0", "USB Midi:USB Midi MIDI 1 24:0"]


def fake_run(sent, fail=""):
    def run(cmd, **kw):
        if cmd[-1] == "ports":
            return subprocess.CompletedProcess(cmd, 0, json.dumps({"in": PORTS, "out": PORTS}), "")
        if "send" in cmd:
            sent.append(cmd)
            return subprocess.CompletedProcess(cmd, 1 if fail else 0, "" if fail else '{"sent": 2352}', fail)
        raise AssertionError(cmd)
    return run


def test_the_pedal_port_is_found_and_the_loopback_is_not_offered(qapp, monkeypatch):
    monkeypatch.setattr(fcb_setup.subprocess, "run", fake_run([]))
    fs = fcb_setup.FcbSetup()
    assert not fs.state["done"]
    fs.open()
    wait_for(qapp, lambda: fs.state["ports"])
    assert fs.state["ports"] == [PORTS[1]] and fs.state["port"] == PORTS[1]
    assert fcb_setup.port_arg(PORTS[1]) == "USB Midi"


def test_send_goes_to_the_picked_port_then_asks_to_save(qapp, monkeypatch):
    sent = []
    monkeypatch.setattr(fcb_setup.subprocess, "run", fake_run(sent))
    fs = fcb_setup.FcbSetup()
    fs.open()
    wait_for(qapp, lambda: fs.state["port"])
    fs.goto("receive")
    fs.send()
    wait_for(qapp, lambda: fs.state["step"] == "save")
    assert sent[0][-4:] == ["send", "--port", "USB Midi", "--yes"]
    fs.noFlash()
    assert fs.state["step"] == "receive" and "MIDI OUT" in fs.state["message"]


def test_a_failed_send_stays_on_receive_and_says_why(qapp, monkeypatch):
    monkeypatch.setattr(fcb_setup.subprocess, "run", fake_run([], fail="No MIDI output ports"))
    fs = fcb_setup.FcbSetup()
    fs.open()
    wait_for(qapp, lambda: fs.state["port"])
    fs.goto("receive")
    fs.send()
    wait_for(qapp, lambda: fs.state["message"])
    assert fs.state["step"] == "receive" and "No MIDI output ports" in fs.state["message"]


class Monitor:
    """rig.py monitor --json, replaying lines."""
    def __init__(self, lines):
        self.lines = lines

    def __call__(self, cmd, **kw):
        self.cmd = cmd
        self.stdout = io.StringIO("".join(json.dumps(x) + "\n" for x in self.lines))
        self.pid = 0
        return self

    def poll(self):
        return 0


def test_the_press_test_passes_on_every_switch_both_banks_and_both_pedals(qapp, monkeypatch):
    lines = [{"kind": "pc", "ch": 16, "num": sw - 1, "bank": 0, "sw": sw} for sw in range(1, 6)]
    lines += [{"kind": "cc", "ch": 16, "num": 101 + sw - 5, "val": 0, "bank": 0, "sw": sw} for sw in range(6, 11)]
    lines += [{"kind": "pc", "ch": 16, "num": 10, "bank": 1, "sw": 1}]
    lines += [{"kind": "cc", "ch": 1, "num": cc, "val": v} for cc in (27, 7) for v in (60, 0, 127)]
    mon = Monitor(lines)
    monkeypatch.setattr(fcb_setup.subprocess, "Popen", mon)
    fs = fcb_setup.FcbSetup()
    fs._set(port=PORTS[1])
    fs.goto("test")
    wait_for(qapp, lambda: fs.state["passed"])
    assert mon.cmd[-4:] == ["monitor", "--port", "USB Midi", "--json"]
    assert set(fs.state["pressed"]) == {f"0-{s}" for s in range(1, 11)} | {"1-1"}
    assert fs.state["exp"] == {"a": [0, 127], "b": [0, 127]} and fs.state["foreign"] == ""
    fs.goto("done")
    assert fs.state["done"] and fcb_setup.load_done()["how"] == "guide"


def test_a_press_off_the_universal_map_says_the_upload_did_not_take(qapp, monkeypatch):
    monkeypatch.setattr(fcb_setup.subprocess, "Popen", Monitor([{"kind": "pc", "ch": 1, "num": 5}]))
    fs = fcb_setup.FcbSetup()
    fs._set(port=PORTS[1])
    fs.goto("test")
    wait_for(qapp, lambda: fs.state["foreign"])
    assert "Program Change 5 on channel 1" in fs.state["foreign"] and not fs.state["passed"]


def test_done_by_hand_or_by_a_live_press_and_remembered(qapp):
    fs = fcb_setup.FcbSetup(live_router=lambda: False)
    fs.pressed_live()  # a replay or display-only: proves nothing
    assert not fs.state["done"] and fcb_setup.load_done() is None
    live = fcb_setup.FcbSetup(live_router=lambda: True)
    live.pressed_live()
    assert live.state["done"] and fcb_setup.load_done()["how"] == "pressed"
    assert fcb_setup.FcbSetup().state["done"]  # the next start knows
    fcb_setup.state_path().unlink()
    fs.markDone()
    assert fcb_setup.load_done()["how"] == "owner"


def test_rig_py_monitor_json_reads_a_pedal_end_to_end(qapp):
    """The real `rig.py monitor --json` on a virtual port posing as the FCB1010 (no hardware)."""
    alsa = pytest.importorskip("alsa_midi")
    try:
        client = alsa.SequencerClient("FakeFCB1010")
    except Exception as e:  # noqa: BLE001 - no ALSA sequencer here
        pytest.skip(f"no ALSA sequencer: {e}")
    port = client.create_port("out", caps=alsa.READ_PORT, type=alsa.PortType.MIDI_GENERIC | alsa.PortType.APPLICATION)
    fs = fcb_setup.FcbSetup()
    fs._set(port="FakeFCB1010:out")
    fs.goto("test")
    try:
        t = time.monotonic()
        while "0-3" not in fs.state["pressed"]:  # the monitor takes a few seconds to start: press until heard
            assert time.monotonic() - t < 90, "rig.py monitor heard nothing"
            client.event_output(alsa.ProgramChangeEvent(channel=15, value=2), port=port)
            client.event_output(alsa.ControlChangeEvent(channel=0, param=27, value=0), port=port)
            client.drain_output()
            for _ in range(10):
                qapp.processEvents()
                time.sleep(0.03)
        wait_for(qapp, lambda: fs.state["exp"]["a"] == [0, 0])
    finally:
        fs.close()
        client.close()
    assert fs._monitor is None
