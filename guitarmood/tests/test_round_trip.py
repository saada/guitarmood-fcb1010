"""Guitar in -> speakers out without a loopback cable (D97): PipeWire's reported device latency at the
rig's ports, plus the rig's measured in-graph lag, plus the converters (assumed)."""

import threading
import time

import pytest

from guitarmood import health
from guitarmood.board import qr

rig_host = qr.rig_host


def port_obj(id_, node_id, name, latencies):
    return {"id": id_, "type": "PipeWire:Interface:Port", "info": {
        "props": {"node.id": node_id, "port.name": name},
        "params": {"Latency": [{"direction": d, "minQuantum": q, "maxQuantum": q, "minRate": r, "maxRate": r,
                                "minNs": 0, "maxNs": 0} for d, q, r in latencies]}}}


def graph(capture_quanta, q):
    """The rig's ports as pw-dump shows them live: its guitar input `capture_quanta` quanta + the ALSA
    headroom (half a quantum) from the device (1 through the raw port, 2 through the split), its output
    1.5 quanta from the speakers."""
    gnode, gport = rig_host.GUITAR_IN.split(":", 1)
    onode, oport = rig_host.RIG_OUT[0].split(":", 1)
    objs = [{"id": 1, "type": "PipeWire:Interface:Node", "info": {"props": {"node.name": gnode}}}]
    if onode != gnode:
        objs.append({"id": 2, "type": "PipeWire:Interface:Node", "info": {"props": {"node.name": onode}}})
    return objs + [port_obj(10, 1, gport, [("Input", 0, 0), ("Output", capture_quanta, q // 2)]),
                   port_obj(11, 2 if onode != gnode else 1, oport, [("Output", 0, 0), ("Input", 1, q // 2)])]


def test_the_raw_port_at_256_is_about_19_ms():
    rt = rig_host.round_trip(graph(1, 256), 256)
    assert rt["capture_ms"] == rt["playback_ms"] == 8.0  # 1.5 quanta each way (PipeWire's model)
    assert rt["dsp_ms"] == 1.6 and rt["converters_ms"] == 1.0
    assert rt["ms"] == pytest.approx(18.6, abs=0.15) and rt["quantum"] == 256  # the perf baseline's estimate


def test_the_split_shows_its_extra_quantum_and_the_whammy_its_2_ms():
    raw, split = rig_host.round_trip(graph(1, 512), 512), rig_host.round_trip(graph(2, 512), 512)
    assert split["capture_ms"] - raw["capture_ms"] == pytest.approx(10.7, abs=0.1)
    assert rig_host.round_trip(graph(1, 512), 512, whammy=True)["dsp_ms"] - raw["dsp_ms"] == 2.0
    assert split["ms"] == pytest.approx(45.3, abs=0.15)  # the baseline's ~45 ms (JP70, split, 512)


def test_no_rig_on_the_graph_means_no_number():
    assert rig_host.round_trip([], 512) is None
    assert rig_host.round_trip(graph(1, 512), 0) is None


def test_the_health_strip_carries_it(tmp_path, monkeypatch):
    """Health's audio part gets "roundTrip", read in a thread at most every 10 s (pw-dump is ~40 ms)."""
    calls = []
    done = threading.Event()

    def fake(q):
        calls.append(q)
        done.set()
        return {"ms": 24.0, "quantum": q}
    monkeypatch.setattr(health, "round_trip", fake)
    h = health.Health.__new__(health.Health)
    h.round_trip, h._rt_at, h._rt_busy = None, None, False
    h._read_round_trip(100.0, 256)
    assert done.wait(2)
    for _ in range(100):
        if not h._rt_busy:
            break
        time.sleep(0.01)
    assert h.round_trip == {"ms": 24.0, "quantum": 256}
    h._read_round_trip(105.0, 256)  # within 10 s: not again
    h._read_round_trip(111.0, 256)
    time.sleep(0.1)
    assert calls == [256, 256]

