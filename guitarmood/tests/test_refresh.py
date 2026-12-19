"""The board's refresh is event-driven (experiments D98): nothing polls while nothing changes, a
press redraws at once, and the pedals' stream still reaches the board at most ~30 times a second
(D47). The Bridge runs for real here (no rig, no window): its timers and signals, not a fake."""

import threading
import time

import pytest

from guitarmood.board import qr


@pytest.fixture
def qapp():
    from PySide6.QtCore import QCoreApplication
    return QCoreApplication.instance() or QCoreApplication([])


def spin(qapp, seconds, until=lambda: False):
    end = time.monotonic() + seconds
    while time.monotonic() < end and not until():
        qapp.processEvents()
        time.sleep(0.001)


@pytest.fixture
def bridge(qapp, monkeypatch):
    monkeypatch.setenv("GUITARMOOD_NO_RIG", "1")
    from guitarmood import app
    b = app.Bridge()
    yield b
    b._vibeTimer.stop()
    b._themer.stop()
    b._flusher.stop()


def test_a_change_that_changes_nothing_redraws_nothing(qapp, bridge):
    seen = []
    spin(qapp, 0.1)
    bridge.stateChanged.connect(lambda: seen.append(1))
    bridge._dirty = True  # e.g. the guitars list re-read, the board's own state the same
    spin(qapp, 0.2)
    assert seen == []


def test_an_idle_board_never_wakes(qapp, bridge):
    seen = []
    bridge.stateChanged.connect(lambda: seen.append("state"))
    bridge.pedalsChanged.connect(lambda: seen.append("pedals"))
    spin(qapp, 0.3)
    seen.clear()
    spin(qapp, 0.4)
    assert seen == [] and not bridge._flusher.isActive(), "no 33 ms tick: nothing armed while nothing changed"


def test_a_press_redraws_at_once(qapp, bridge):
    seen = []
    bridge.stateChanged.connect(lambda: seen.append(time.monotonic()))
    spin(qapp, 0.1)  # the start's own redraw
    seen.clear()
    from guitarmood import app
    t = time.monotonic()
    bridge._event.emit(("pc", 0, 3))  # what the engine's thread emits (here, on the UI thread: a direct call)
    assert bridge._flusher.isActive() and bridge._flusher.interval() <= app.LAND_MS, "armed to flush at once"
    spin(qapp, 1.0, until=lambda: seen)
    assert seen and seen[0] - t < 0.2
    assert not bridge._flusher.isActive()


def test_a_change_from_another_thread_is_drawn(qapp, bridge):
    """The covers fetch sets _dirty from its own thread: the flush is armed on the UI thread."""
    seen = []
    bridge.stateChanged.connect(lambda: seen.append(1))
    spin(qapp, 0.1)
    seen.clear()
    def change():  # what the covers fetch does: something the board shows, then _dirty
        bridge.rig.presses += 1
        bridge._dirty = True
    th = threading.Thread(target=change)
    th.start()
    th.join()
    spin(qapp, 1.0, until=lambda: seen)
    assert seen


def test_the_pedals_stream_is_drawn_at_most_30_times_a_second(qapp, bridge):
    flushes = []
    bridge.pedalsChanged.connect(lambda: flushes.append(time.monotonic()))
    spin(qapp, 0.1)
    flushes.clear()
    stop = threading.Event()

    def glide():  # EXP A swept at ~500 Hz from the router's thread (D47: the whammy glides at 250 Hz)
        v = 0
        while not stop.is_set():
            bridge.engine._routed(None, [("cc", 0, qr.CC_WAH_SWEEP, v % 128)])
            v += 1
            time.sleep(0.002)
    th = threading.Thread(target=glide)
    th.start()
    spin(qapp, 0.6)
    stop.set()
    th.join()
    spin(qapp, 0.1)
    assert len(flushes) >= 8, "the readout moves while the pedal does"
    gaps = [b - a for a, b in zip(flushes, flushes[1:])]
    assert len(flushes) <= 0.7 * 30 + 2 and min(gaps) > 0.025, gaps
    assert bridge.engine.take_pedals() == [], "the last value was drawn"
    flushes.clear()
    spin(qapp, 0.2)
    assert flushes == [] and not bridge._flusher.isActive(), "the pedal stopped: the board sleeps again"


def test_sigterm_still_closes_an_idle_window(tmp_path):
    """No tick wakes Python any more, so a signal wakes the event loop itself (set_wakeup_fd)."""
    import os
    import signal
    import subprocess
    import sys
    from pathlib import Path
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", GUITARMOOD_NO_RIG="1", GUITARMOOD_NO_COVERS="1",
               GUITARMOOD_MIDI_SOURCE="cat " + str(Path(__file__).with_name("fixtures") / "fcb-live.log"))
    p = subprocess.Popen([sys.executable, "-c", "from guitarmood.app import main; main()"], env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    try:
        time.sleep(4)  # up, the replay over, idle
        assert p.poll() is None, p.stderr.read()
        t = time.monotonic()
        p.send_signal(signal.SIGTERM)
        p.wait(10)
        assert time.monotonic() - t < 1.5
    finally:
        if p.poll() is None:
            p.kill()
            p.wait()
