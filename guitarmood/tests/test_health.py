"""The footer's health strip: dropouts and load from pw-top, did each preset load (TONE3000's log),
is the rig up, and disk space for recordings. All with stand-ins: no pw-top, no rig."""

from collections import namedtuple

import pytest

from guitarmood import health

HEADER = "S   ID  QUANT   RATE    WAIT    BUSY   W/Q   B/Q  ERR FORMAT           NAME \n"
ROW = "R   61    256  48000  45.3us  1.2ms  0.01  0.46    3    F32P 2 48000 Qtractor\n"
FOLLOWER = "R   88      0      0  12.1us 10.0us  0.00  0.00    0    F32P 2 48000  + TONE3000\n"


def test_pwtop_rows_parse():
    assert health.parse_pwtop(HEADER) is None
    assert health.parse_pwtop(ROW) == ("Qtractor", 3, 0.46, 256, 48000)
    assert health.parse_pwtop(FOLLOWER)[:2] == ("TONE3000", 0)
    assert health.parse_pwtop("C   29      0      0    ---     ---   ---   ---     0                  Dummy-Driver\n") == (
        "Dummy-Driver", 0, None, 0, 0)


def test_qtractor_running_reads_proc(tmp_path):
    (tmp_path / "123").mkdir()
    (tmp_path / "123" / "comm").write_text("bash\n")
    (tmp_path / "self").mkdir()
    assert not health.qtractor_running(tmp_path)
    (tmp_path / "456").mkdir()
    (tmp_path / "456" / "comm").write_text("qtractor\n")
    assert health.qtractor_running(tmp_path)


def test_the_log_follower_sees_only_new_preset_lines(tmp_path):
    log = tmp_path / "TONE3000.log"
    log.write_text("[Presets] Loaded preset: Old\n[Auth] something private\n")
    f = health.LogFollower(log)
    assert f.new_presets() == []  # what was there before we started isn't news
    with log.open("a") as w:
        w.write("[Auth] token stays unread\n[Presets] Loaded preset: Train of Thought\n[Presets] Loaded preset: Oct")
    assert f.new_presets() == ["Train of Thought"]  # the half-written line waits
    with log.open("a") as w:
        w.write("avarium\n")
    assert f.new_presets() == ["Octavarium"]
    log.write_text("[Presets] Loaded preset: After restart\n")  # TONE3000 restarted: the log starts over
    assert f.new_presets() == ["After restart"]


class FakePwTop:
    made = []

    def __init__(self):
        self.nodes, self.stopped = {}, False
        FakePwTop.made.append(self)

    def start(self):
        pass

    def alive(self):
        return not self.stopped

    def snapshot(self):
        return dict(self.nodes)

    def stop(self):
        self.stopped = True


@pytest.fixture
def rig(tmp_path, monkeypatch):
    """A Health on a stand-in rig: -> (health, world) where world sets the clock, the rig, pw-top, the log."""
    FakePwTop.made = []
    log = tmp_path / "TONE3000.log"
    log.write_text("")
    world = {"t": 100.0, "on": True}
    Disk = namedtuple("Disk", "total used free")
    world["free"] = 50e9
    monkeypatch.setattr(health.shutil, "disk_usage", lambda p: Disk(0, 0, world["free"]))
    h = health.Health(pwtop=FakePwTop, log=log, recordings=tmp_path, running=lambda: world["on"],
                      clock=lambda: world["t"])
    world["log"] = log
    return h, world


def tick(h, world, dt=1.0):
    world["t"] += dt
    h.tick()
    return h.state


def test_dropouts_count_over_the_last_minute(rig):
    h, world = rig
    h.tick()
    pw = FakePwTop.made[-1]
    pw.nodes = {"Qtractor": (7, 0.30, 256, 48000)}  # 7 from before we looked: not ours to count
    s = tick(h, world)
    assert s["audio"]["level"] == "ok" and s["audio"]["xruns"] == 0 and s["audio"]["load"] == 30
    pw.nodes = {"Qtractor": (9, 0.30, 256, 48000)}
    s = tick(h, world)
    assert s["audio"]["xruns"] == 2 and s["audio"]["level"] == "warn" and s["level"] == "warn"
    assert s["warning"].startswith("2 dropouts in the last minute")
    pw.nodes = {"Qtractor": (14, 0.30, 256, 48000)}
    assert tick(h, world)["audio"]["level"] == "bad"  # 7 in a minute
    s = tick(h, world, dt=61)
    assert s["audio"]["xruns"] == 0 and s["audio"]["level"] == "ok" and s["warning"] == ""


def test_load_near_the_deadline_warns_before_dropouts(rig):
    h, world = rig
    h.tick()
    pw = FakePwTop.made[-1]
    pw.nodes = {"Qtractor": (0, 0.75, 256, 48000), "alsa_output.usb": (0, 0.99, 256, 48000)}  # only Qtractor's load
    s = tick(h, world)
    assert s["audio"]["load"] == 75 and s["audio"]["level"] == "warn"
    pw.nodes = {"Qtractor": (0, 0.93, 256, 48000)}
    assert tick(h, world)["audio"]["level"] == "bad"


def test_a_preset_that_never_loads_is_flagged(rig):
    h, world = rig
    h.tick()
    h.preset_sent("Train of Thought")
    assert tick(h, world)["preset"]["level"] == "ok"  # within the wait
    with world["log"].open("a") as w:
        w.write("[Presets] Loaded preset: Train of Thought\n")
    s = tick(h, world)
    assert s["preset"] == {"level": "ok", "name": "Train of Thought", "detail": "Loaded: Train of Thought"}
    h.preset_sent("Train of Thought")  # the one that's on: nothing to wait for
    assert h.expect is None
    h.preset_sent("Octavarium")
    tick(h, world)
    s = tick(h, world, dt=2.0)
    assert s["preset"]["level"] == "warn" and "Octavarium didn't load" in s["warning"]
    with world["log"].open("a") as w:
        w.write("[Presets] Loaded preset: Octavarium\n")
    assert tick(h, world)["preset"]["level"] == "ok"


def test_the_rig_going_down_stops_pwtop_and_quiets_the_strip(rig):
    h, world = rig
    h.tick()
    pw = FakePwTop.made[-1]
    h.preset_sent("Octavarium")
    world["on"] = False
    s = tick(h, world, dt=5)
    assert pw.stopped and h.pwtop is None
    assert s["rig"]["level"] == "off" and s["audio"]["level"] == "off" and s["preset"]["level"] == "off"
    assert s["level"] == "ok" and s["warning"] == ""  # off isn't a problem; the disk is fine
    world["on"] = True
    tick(h, world)
    assert len(FakePwTop.made) == 2  # back up: a fresh pw-top
    h.shutdown()
    assert FakePwTop.made[-1].stopped


def test_low_disk_warns_even_with_the_rig_off(rig):
    h, world = rig
    world["on"] = False
    world["free"] = 3.2e9
    s = tick(h, world)
    assert s["disk"]["level"] == "warn" and s["warning"] == "3.2 GB free for recordings: Takes and recordings may stop"
    world["free"] = 0.4e9
    assert tick(h, world)["disk"]["level"] == "bad"


def test_the_real_pwtop_starts_and_stops():
    """The real thing (read-only PipeWire monitor): it runs and is gone after stop()."""
    import shutil as sh
    if not sh.which("pw-top"):
        pytest.skip("no pw-top")
    p = health.PwTop()
    p.start()
    assert p.alive()
    p.stop()
    assert not p.alive()
