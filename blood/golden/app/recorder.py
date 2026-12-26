"""A stand-in for the guitar's recorder: every pitch in turn, a plucked string each 0.35 s, as float32 at 48 kHz and at its own pace.

    recorder.py LOG       (LOG gets "on" and "off")
"""

import signal
import sys
import time

import numpy as np


def note(tell):
    with open(sys.argv[1], "a") as f:
        f.write(tell + "\n")


def end(*_):
    note("off")
    sys.exit(0)


signal.signal(signal.SIGTERM, end)
note("on")
rng = np.random.default_rng(3)
began, n, k, hold = time.monotonic(), 0, 0, np.zeros(0, "<f4")
while True:
    if len(hold) < 128:
        line = rng.uniform(-0.3, 0.3, int(round(48000 / (440 * 2 ** ((48 + k % 12 - 69) / 12)))))
        out = np.empty(16800)
        for i in range(0, len(out), len(line)):
            m = min(len(line), len(out) - i)
            out[i:i + m] = line[:m]
            line = 0.4985 * (line + np.roll(line, -1))
        out[-480:] *= np.linspace(1, 0, 480)
        hold, k = np.concatenate([hold, out.astype("<f4")]), k + 1
    try:
        sys.stdout.buffer.write(hold[:128].tobytes())
        sys.stdout.buffer.flush()
    except OSError:
        end()
    hold, n = hold[128:], n + 128
    time.sleep(max(0.0, began + n / 48000 - time.monotonic()))
