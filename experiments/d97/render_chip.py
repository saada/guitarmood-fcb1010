"""D97: the footer's latency chip (D99) showing the round trip, offscreen, with no rig.

  cd guitarmood && GUITARMOOD_NO_RIG=1 GUITARMOOD_SILENCE=0 QT_QPA_PLATFORM=offscreen \
    GUITARMOOD_MIDI_SOURCE="cat tests/fixtures/fcb-live.log" GUITARMOOD_SNAPSHOT=/tmp/gm-latency.png,1280x800 \
    GUITARMOOD_SNAPSHOT_MS=3500 uv run python ../experiments/d97/render_chip.py

Health is told the rig runs (no journals, no silence taps), and its round trip is rig_host.round_trip on
the ports as D97 measured them live at quantum 512 with the raw guitar port: capture 1 Q + Q/2 at
rigd-front:in, playback 1 Q + Q/2 at rigd-bus:out_l (JP70: no whammy stage). Expected: LATENCY 35 ms, orange.
"""
from guitarmood import app, health
from guitarmood.board import qr

Q = 512


def ports(q):
    rh = qr.rig_host
    lat = lambda d, n: {"direction": d, "minQuantum": n, "maxQuantum": n, "minRate": q // 2 if n else 0,  # noqa: E731
                        "maxRate": q // 2 if n else 0, "minNs": 0, "maxNs": 0}
    gn, gp = rh.GUITAR_IN.split(":", 1)
    on, op = rh.RIG_OUT[0].split(":", 1)
    return [{"id": 1, "type": "PipeWire:Interface:Node", "info": {"props": {"node.name": gn}}},
            {"id": 2, "type": "PipeWire:Interface:Node", "info": {"props": {"node.name": on}}},
            {"id": 10, "type": "PipeWire:Interface:Port",
             "info": {"props": {"node.id": 1, "port.name": gp}, "params": {"Latency": [lat("Input", 0), lat("Output", 1)]}}},
            {"id": 11, "type": "PipeWire:Interface:Port",
             "info": {"props": {"node.id": 2, "port.name": op}, "params": {"Latency": [lat("Output", 0), lat("Input", 1)]}}}]


health.round_trip = lambda q: qr.rig_host.round_trip(ports(Q), Q)
health.rig_quantum = lambda: Q


class LiveHealth(health.Health):
    def __init__(self, *a, **k):
        super().__init__(*a, running=lambda: True, journals=False, **k)


app.Health = LiveHealth
print("round trip:", health.round_trip(Q))
app.main()
