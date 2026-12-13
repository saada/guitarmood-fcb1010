"""Which program hosts the rig's audio, and its names on the audio and MIDI graphs.

- rigd:     rig-host/, the Rust host (the default since D87). It runs the generated session's
            plugins with each TONE3000 on its own core, using about a third less of each cycle
            than Qtractor (experiments D83-D86). Its MIDI port, recorder and state file stand in
            for Qtractor's, so the FCB router, GuitarMood and practice.py work with either.
- qtractor: the generated Qtractor session (qtractor_rig.py), the rig from the move off Wine until
            D87, kept as the fallback.

The choice: RIG_HOST in the environment, else ~/Music/fcb-rig/host (one word, written by
`uv run qtractor_rig.py host qtractor|rigd`), else rigd. It's read once, at import: restart the
rig and GuitarMood after changing it.
"""

import os
from pathlib import Path

HOST_FILE = Path.home() / "Music/fcb-rig/host"
HOSTS = ("rigd", "qtractor")
DEFAULT = "rigd"


def chosen():
    name = os.environ.get("RIG_HOST") or (HOST_FILE.read_text().strip() if HOST_FILE.is_file() else "") or DEFAULT
    return name if name in HOSTS else DEFAULT


HOST = chosen()
RIGD = HOST == "rigd"

PROCESS = "rigd" if RIGD else "qtractor"  # /proc/*/comm, pgrep -x
NAME = "rigd" if RIGD else "Qtractor"  # what the board and its messages call it
CLIENT = "rigd" if RIGD else "Qtractor"  # the ALSA sequencer client
MIDI_DEST = (CLIENT, "FCB")  # where the FCB router sends: Qtractor's first MIDI bus, or rigd's port
NODE_PREFIX = "rigd-" if RIGD else "Qtractor"  # its nodes in pw-top
GUITAR_IN = "rigd-front:in" if RIGD else "Qtractor:Guitar/in_1"  # the guitar's way in
RIG_OUT = ("rigd-bus:out_l", "rigd-bus:out_r") if RIGD else ("Qtractor:Rig/out_1", "Qtractor:Rig/out_2")
RECORD_PRINT_IN = ("rigd-bus:print_l", "rigd-bus:print_r") if RIGD else \
    ("Qtractor:Record Print/in_1", "Qtractor:Record Print/in_2")  # practice.py's player, recorded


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
