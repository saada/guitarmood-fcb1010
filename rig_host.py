"""Which program hosts the rig's audio, and its names on the audio and MIDI graphs.

- rigd:     rig-host/, the Rust host (the default since D87). It runs the generated session's
            plugins with each TONE3000 on its own core, using about a third less of each cycle
            than Qtractor (experiments D83-D86). Its MIDI port, recorder and state file stand in
            for Qtractor's, so the FCB router, GuitarMood and practice.py work with either.
- blood:    the same host written in Blood (blood/rigd, experiments D135), off unless chosen. It has rigd's process
            name, unit, ports, MIDI client, state file and ears, so everything that asks for rigd finds it. When a
            run of it dies, the next start is the Rust rigd (rig-host/blood-host.sh).
- qtractor: the generated Qtractor session (qtractor_rig.py), the rig from the move off Wine until
            D87, kept as the fallback.

The choice: RIG_HOST in the environment, else ~/Music/fcb-rig/host (one word, written by
`uv run qtractor_rig.py host qtractor|rigd|blood`), else rigd. It's read once, at import: restart the
rig and GuitarMood after changing it.
"""

import os
from pathlib import Path

HOST_FILE = Path.home() / "Music/fcb-rig/host"
DOWNSHIFT_FILE = HOST_FILE.with_name("downshift")
ROUTER_FILE = HOST_FILE.with_name("router")
ROUTERS = ("python", "blood")
HOSTS = ("rigd", "qtractor", "blood")
DEFAULT = "rigd"


def chosen():
    name = os.environ.get("RIG_HOST") or (HOST_FILE.read_text().strip() if HOST_FILE.is_file() else "") or DEFAULT
    return name if name in HOSTS else DEFAULT


HOST = chosen()
RIGD = HOST in ("rigd", "blood")  # one host in two languages: the same names outside

PROCESS = "rigd" if RIGD else "qtractor"  # /proc/*/comm, pgrep -x
NAME = "rigd" if RIGD else "Qtractor"  # what the board and its messages call it
CLIENT = "rigd" if RIGD else "Qtractor"  # the ALSA sequencer client
MIDI_DEST = (CLIENT, "FCB")  # where the FCB router sends: Qtractor's first MIDI bus, or rigd's port
NODE_PREFIX = "rigd-" if RIGD else "Qtractor"  # its nodes in pw-top
GUITAR_IN = "rigd-front:in" if RIGD else "Qtractor:Guitar/in_1"  # the guitar's way in
RIG_OUT = ("rigd-bus:out_l", "rigd-bus:out_r") if RIGD else ("Qtractor:Rig/out_1", "Qtractor:Rig/out_2")
RECORD_PRINT_IN = ("rigd-bus:print_l", "rigd-bus:print_r") if RIGD else \
    ("Qtractor:Record Print/in_1", "Qtractor:Record Print/in_2")  # practice.py's player, recorded


def router():
    """Which FCB router runs: "blood" (blood_router.py) when FCB_ROUTER or ~/Music/fcb-rig/router says so, else "python".
    A file, because the launcher starts GuitarMood without a shell's environment. Read each time a router starts."""
    word = os.environ.get("FCB_ROUTER") or (ROUTER_FILE.read_text().strip() if ROUTER_FILE.is_file() else "")
    return word if word in ROUTERS else "python"


def ears(state, env=None):
    """rigd's ears (experiments D112): the socket where the running rigd streams the guitar's onsets and
    tuner readings, read in the graph's own cycle, from its state (qtractor_rig.rigd_state()). None
    when Qtractor hosts the rig, the rigd running is a build without them (its state names no
    "ears"), the socket is gone, or RIG_EARS=0 (benches): then GuitarMood's live judge and tuner hear
    the guitar through their own recorder, as before."""
    env = os.environ if env is None else env
    if not RIGD or env.get("RIG_EARS") == "0":
        return None
    path = (state or {}).get("ears")
    return path if path and Path(path).exists() else None


def downshift():
    """Who plays a retune below 0 (D122): "rigd", its own shifter with the attacks on time, when it's the host and
    RIG_DOWNSHIFT or ~/Music/fcb-rig/downshift says so, else "tone3000", as always."""
    word = os.environ.get("RIG_DOWNSHIFT") or (DOWNSHIFT_FILE.read_text().strip() if DOWNSHIFT_FILE.is_file() else "")
    return "rigd" if RIGD and word == "rigd" else "tone3000"


def preset_shift(st):
    """The shift a preset file carries on a rig tuned st (D124). TUNING is the rig's, never a preset's, but loading a
    preset sets TONE3000's shifter to what its file says, and a file that says nothing sets 0. So a file says exactly
    what TONE3000 is playing already: nothing when rigd plays the downshift (shift.rs split), all of it otherwise."""
    return 0 if downshift() == "rigd" and -12 <= st < 0 else st


def load(rows):
    """The rig's share of the cycle from pw-top rows {node: {"bq": ...}}: Qtractor runs everything in
    one node; rigd's cycle is its front, then its slowest instance (they run in parallel), then its bus."""
    bq = {k: r["bq"] for k, r in rows.items() if k.startswith(NODE_PREFIX) and r.get("bq") is not None}
    if not bq:
        return None
    if not RIGD:
        return max(bq.values())
    edges = bq.get("rigd-front", 0) + bq.get("rigd-bus", 0)
    return edges + max((v for k, v in bq.items() if k not in ("rigd-front", "rigd-bus")), default=0)


# The rig's own lag between its guitar input and its output, measured with click bursts in one recorder
# (perf baseline, D97): the front's gate + Guitar Match, the Whammy's splice shifter at rest (when the
# guitar's EXP A is a whammy), and the bus limiter's lookahead. TONE3000's ~160-sample first output
# isn't counted: it mixes plugin latency with the amp and cab's own onset.
FRONT_SAMPLES, WHAMMY_SAMPLES, LIMITER_SAMPLES = 14, 96, 64
CONVERTERS_MS = 1.0  # the interface's converters and USB: assumed, not measured (no loopback cable)


def _port_latency(objects, port, direction):
    """PipeWire's reported latency on `port` ("node:port", JACK/pw-link style) for `direction`
    ("Output" = from the capture side, "Input" = to the playback side), in samples at `rate` and
    quantum q: a function (q, rate) -> samples, or None if the port isn't there."""
    node, _, name = port.partition(":")
    ids = {o["id"] for o in objects if o.get("type") == "PipeWire:Interface:Node"
           and ((o.get("info") or {}).get("props") or {}).get("node.name") == node}
    for o in objects:
        p = (o.get("info") or {}).get("props") or {}
        if o.get("type") == "PipeWire:Interface:Port" and p.get("node.id") in ids and p.get("port.name") == name:
            lat = [x for x in ((o.get("info") or {}).get("params") or {}).get("Latency", []) if x.get("direction") == direction]
            if not lat:
                return lambda q, rate: 0.0
            x = lat[0]
            return lambda q, rate: x.get("maxQuantum", 0) * q + x.get("maxRate", 0) + x.get("maxNs", 0) * rate / 1e9
    return None


def round_trip(objects, quantum, rate=48000, whammy=False):
    """Guitar in -> speakers out with no loopback cable (D97): PipeWire's reported capture latency at
    the rig's guitar input, plus the rig's measured in-graph lag, plus PipeWire's reported playback
    latency at its output, plus CONVERTERS_MS assumed. -> {"ms", "capture_ms", "dsp_ms", "playback_ms",
    "converters_ms", "quantum"} or None when the rig's ports aren't on the graph. A guitar that
    reaches the rig through the UCM split shows its extra quantum in the capture side."""
    cap, play = _port_latency(objects, GUITAR_IN, "Output"), _port_latency(objects, RIG_OUT[0], "Input")
    if cap is None or play is None or not quantum:
        return None
    ms = lambda samples: round(samples * 1000 / rate, 1)  # noqa: E731
    dsp = FRONT_SAMPLES + (WHAMMY_SAMPLES if whammy else 0) + LIMITER_SAMPLES
    parts = {"capture_ms": ms(cap(quantum, rate)), "dsp_ms": ms(dsp), "playback_ms": ms(play(quantum, rate)),
             "converters_ms": CONVERTERS_MS}
    return {"ms": round(sum(parts.values()), 1), **parts, "quantum": quantum}
