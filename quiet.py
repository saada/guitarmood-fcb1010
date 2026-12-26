"""Heavy work and the owner's playing never share the machine (experiments D116).

Two test runs on 2026-12-25, at idle class and nice 19 on six cores, put 1,800 dropouts into the owner's practice:
the priority keeps a job off the audio threads' turn, not off the CPU's heat, clock speed and cache. So a heavy job
asks here first: it doesn't start while the rig runs, and it waits if the rig comes up under it.

  refuse(what)          exit, saying why, when the rig is live
  hold(what)            block while the rig is live (looked at every 2 s at most)

RIG_BUSY_OK=1 is for the owner, or for a bench that measures the rig under load on purpose.
"""

import os
import subprocess
import sys
import time

_seen = [0.0, False]


def live(every=2.0):
    """The rig runs (either host)? Asked of the system at most every `every` s."""
    if os.environ.get("RIG_BUSY_OK") == "1":
        return False
    now = time.monotonic()
    if now - _seen[0] >= every or not _seen[0]:
        try:
            out = subprocess.run(["pgrep", "-ax", "qtractor|rigd"], capture_output=True, text=True).stdout
            _seen[1] = any(hosting(line) for line in out.splitlines())
        except OSError:  # no pgrep: not the owner's laptop
            _seen[1] = False
        _seen[0] = now
    return _seen[1]


def hosting(line):
    """A `pgrep -a` line is a host the owner plays through: Qtractor, or `rigd run`. Not an offline render, bench or
    metronome, nor a rigd that has already ended ("[rigd]"), nor a test copy: `rigd run ... --silent` never reaches the
    outputs, so nobody is playing through it."""
    words = line.split()[1:]
    if not words:
        return False
    return words[0].rsplit("/", 1)[-1] == "qtractor" or ("run" in words[1:3] and "--silent" not in words)


def why(what):
    return f"{what}: the rig is running, so the owner may be playing, and this would put dropouts in it (D116). Run it once the rig is down."


def refuse(what):
    if live():
        sys.exit(why(what))


def hold(what, nap=time.sleep):
    """Wait for the rig to go down. -> the seconds waited."""
    t0 = time.monotonic()
    said = False
    while live():
        if not said:
            print(f"{what}: paused while the rig runs", file=sys.stderr, flush=True)
            said = True
        nap(2.0)
    return time.monotonic() - t0
