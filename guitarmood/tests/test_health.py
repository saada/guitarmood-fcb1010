"""The footer's health strip: dropouts and load from pw-top, did each preset load (TONE3000's log),
is the rig up, disk space, and the drops & cuts it logs. All with stand-ins: no pw-top, no rig, no journal."""

from collections import namedtuple

import pytest

from guitarmood import drops, health

HEADER = "S   ID  QUANT   RATE    WAIT    BUSY   W/Q   B/Q  ERR FORMAT           NAME \n"
DRIVER = "R   57    512  48000  80.1us 30.2us  0.01  0.01    2    S32LE 2 48000 alsa_output.usb-Focusrite\n"
ROW = "R   61    512  48000  45.3us  1.2ms  0.01  0.46    3    F32P 2 48000  + Qtractor\n"


def test_pwtop_rows_parse():
    assert health.parse_pwtop(HEADER) is None
    d = health.parse_pwtop(DRIVER)
    assert (d["name"], d["err"], d["quant"], d["follower"], d["status"]) == ("alsa_output.usb-Focusrite", 2, 512, False, "R")
    q = health.parse_pwtop(ROW)
    assert (q["name"], q["err"], q["bq"], q["follower"]) == ("Qtractor", 3, 0.46, True)
    idle = health.parse_pwtop("C   29      0      0    ---     ---   ---   ---     0                  Dummy-Driver\n")
    assert (idle["name"], idle["bq"], idle["status"]) == ("Dummy-Driver", None, "C")


def test_qtractor_running_reads_proc(tmp_path):
    (tmp_path / "123").mkdir()
    (tmp_path / "123" / "comm").write_text("bash\n")
    (tmp_path / "self").mkdir()
    assert not health.qtractor_running(tmp_path)
    (tmp_path / "456").mkdir()
    (tmp_path / "456" / "comm").write_text("rigd\n")
    assert health.qtractor_running(tmp_path)
    (tmp_path / "456" / "comm").write_text("bash\n")  # it stopped: seen at once (only its pid is read)
    assert not health.qtractor_running(tmp_path)


def test_the_real_proc_is_read_whole_only_every_few_seconds(monkeypatch):
    """D98: with no host running, scanning every process each second cost ~2 % of a core."""
    scans = []
    real = health.os.scandir
    monkeypatch.setattr(health.os, "scandir", lambda p: scans.append(p) or real(p))
    monkeypatch.setattr(health, "_missed", {})
    for _ in range(5):
        assert not health.qtractor_running(name="no-such-host-d98")
    assert len(scans) == 1
    monkeypatch.setattr(health, "_missed", {("/proc", "no-such-host-d98"): -1e9})
    health.qtractor_running(name="no-such-host-d98")
    assert len(scans) == 2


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


def node(err=0, bq=0.3, quant=512, status="R", driver="alsa_output.usb-Focusrite"):
    return {"err": err, "bq": bq, "quant": quant, "rate": 48000, "status": status, "driver": driver}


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


class FakeSampler:
    top = []

    def sample(self, now=None):
        return list(self.top)


@pytest.fixture
def rig(tmp_path, monkeypatch):
    """A Health on a stand-in rig: -> (health, world) where world sets the clock, the rig, the disk, the log."""
    FakePwTop.made, FakeSampler.top = [], []
    log = tmp_path / "TONE3000.log"
    log.write_text("")
    world = {"t": 100.0, "wall": 1_800_000_000.0, "on": True, "free": 50e9, "temp": 70.0, "log": log, "throttle": 40}
    Disk = namedtuple("Disk", "total used free")
    monkeypatch.setattr(health.shutil, "disk_usage", lambda p: Disk(0, 0, world["free"]))
    monkeypatch.setattr(health, "rig_quantum", lambda: 512)
    monkeypatch.setattr(health, "round_trip", lambda q: None)  # D97's pw-dump read: none here
    h = health.Health(pwtop=FakePwTop, log=log, recordings=tmp_path, running=lambda: world["on"],
                      clock=lambda: world["t"], wall=lambda: world["wall"], drop_log=drops.DropLog(tmp_path / "drops.jsonl"),
                      journals=False, temp=lambda: world["temp"], sampler=FakeSampler(),
                      throttle=lambda: world["throttle"])
    return h, world


def tick(h, world, dt=1.0):
    world["t"] += dt
    world["wall"] += dt
    h.tick()
    return h.state


def test_dropouts_count_over_the_last_minute(rig):
    h, world = rig
    h.tick()
    pw = FakePwTop.made[-1]
    pw.nodes = {"rigd-heavy": node(7)}  # 7 from before we looked: not ours to count
    s = tick(h, world)
    assert s["audio"]["level"] == "ok" and s["audio"]["xruns"] == 0 and s["audio"]["load"] == 30
    pw.nodes = {"rigd-heavy": node(9), "alsa_output.usb-Focusrite": node(1, 0.01)}
    s = tick(h, world)
    assert s["audio"]["xruns"] == 2 and s["audio"]["level"] == "warn" and s["level"] == "warn"
    assert s["warning"].startswith("2 dropouts in the last minute")
    pw.nodes = {"rigd-heavy": node(14), "alsa_output.usb-Focusrite": node(6, 0.01)}  # one xrun, seen by both: 5, not 10
    s = tick(h, world)
    assert s["audio"]["xruns"] == 7 and s["audio"]["level"] == "bad"
    s = tick(h, world, dt=61)
    assert s["audio"]["xruns"] == 0 and s["audio"]["level"] == "ok" and s["warning"] == ""


def test_load_near_the_deadline_warns_before_dropouts(rig):
    h, world = rig
    h.tick()
    pw = FakePwTop.made[-1]
    pw.nodes = {"rigd-heavy": node(0, 0.75), "alsa_output.usb": node(0, 0.99, driver="alsa_output.usb")}  # rigd's only
    s = tick(h, world)
    assert s["audio"]["load"] == 75 and s["audio"]["level"] == "warn"
    pw.nodes = {"rigd-heavy": node(0, 0.93)}
    assert tick(h, world)["audio"]["level"] == "bad"


def test_each_drop_is_logged_with_its_context_and_likely_cause(rig):
    h, world = rig
    h.tick()
    pw = FakePwTop.made[-1]
    pw.nodes = {"rigd-heavy": node(0, 0.4), "alsa_output.usb-Focusrite": node(0, 0.01, driver="")}
    tick(h, world)
    h.preset_sent("Train of Thought")
    FakeSampler.top = [("obs", 84), ("qtractor", 22)]
    world["temp"] = 93.0
    world["throttle"] += 12  # the kernel counted the CPU throttling for heat
    pw.nodes["OBS Studio"] = node(0, 0.05)  # starts running in the rig's cycle...
    tick(h, world)
    pw.nodes["rigd-heavy"] = node(3, 0.4)  # ...and a second later, three dropouts
    tick(h, world, dt=3.1)  # (a CPU sample is due)
    ev = h.log.events[0]
    assert ev["kind"] == "drop" and ev["count"] == 3 and ev["title"] == "3 dropouts on rigd-heavy"
    assert ev["clues"][0].startswith("OBS Studio joined the audio graph")
    assert "a preset was loading" not in " ".join(ev["clues"])  # 4 s after the PC: not the preset
    assert "the CPU throttled for heat (93 °C)" in ev["clues"] and "obs at 84 % CPU" in ev["clues"]
    row = h.events[0]
    assert row["kind"] == "drop" and "Train of Thought" in row["context"] and "busiest: obs 84 %" in row["context"]
    assert (drops.LOG != h.log.path) and h.log.path.read_text().count('"kind": "drop"') == 1  # persisted


def test_another_apps_late_stream_in_the_rigs_cycle_isnt_a_dropout(rig):
    """D80: the Omarchy bar's peak meter listens to the Scarlett, runs async in the rig's cycle and counts
    dozens of late cycles a second in its own ERR, while rigd and the Scarlett play clean."""
    h, world = rig
    h.tick()
    pw = FakePwTop.made[-1]
    drv = "alsa_input.hw_USB_0"
    pw.nodes = {drv: node(1, driver=drv), "rigd-heavy": node(0, driver=drv), "quickshell": node(600, driver=drv),
                "guitarmood-silence-in": node(3, driver=drv)}
    tick(h, world)
    pw.nodes = {drv: node(1, driver=drv), "rigd-heavy": node(0, driver=drv), "quickshell": node(650, driver=drv),
                "guitarmood-silence-in": node(9, driver=drv)}
    s = tick(h, world)
    assert s["audio"]["xruns"] == 0 and s["audio"]["level"] == "ok" and h.log.events == []
    pw.nodes[drv] = node(2, driver=drv)  # the device itself missed one: that is heard
    tick(h, world)
    assert h.log.events[0]["title"] == f"1 dropout on {drv}"


def test_a_hot_cpu_that_didnt_throttle_isnt_named_a_cause(rig):
    h, world = rig
    h.tick()
    pw = FakePwTop.made[-1]
    pw.nodes = {"rigd-heavy": node(0)}
    tick(h, world)
    world["temp"] = 91.0  # hot, but the kernel's throttle counter stays put
    pw.nodes = {"rigd-heavy": node(2)}
    tick(h, world)
    assert h.log.events[0]["clues"] == ["no clear cause: dropouts on rigd-heavy"]


def test_pwtop_marks_async_followers():
    row = health.parse_pwtop("R  141      0      0 206.9us  80.7us  0.02  0.01  636    F32LE 1 48000  = quickshell\n")
    assert (row["name"], row["err"], row["follower"], row["async"]) == ("quickshell", 636, True, True)


def test_a_quantum_that_isnt_the_rigs_is_logged(rig):
    h, world = rig
    h.tick()
    pw = FakePwTop.made[-1]
    pw.nodes = {"rigd-heavy": node(0), "alsa_output.usb-Focusrite": node(0, 0.01, driver="")}
    tick(h, world)
    assert not h.log.events
    pw.nodes["alsa_output.usb-Focusrite"] = node(0, 0.01, quant=1200, driver="")  # what OBS's Pulse capture did
    tick(h, world)
    ev = h.log.events[0]
    assert ev["kind"] == "graph" and ev["title"] == "The audio buffer changed to 1200 samples"
    tick(h, world)
    assert len(h.log.events) == 1  # once per change
    pw.nodes["rigd-heavy"] = node(2)
    tick(h, world)
    assert "buffer is 1200 samples, not the rig's 512" in h.log.events[0]["clues"][0]


def test_a_live_usb_cut_turns_the_usb_dot_red_for_ten_minutes(rig, monkeypatch):
    h, world = rig
    monkeypatch.setattr(drops, "usb_audio_devices", lambda sys_root=None: {"3-1.4.2": "Scarlett 2i2 USB"})
    h.watched = {"3-1.4.2": "Scarlett 2i2 USB"}
    h.hubs = {"3-1.4": "USB2.0 Hub", "3-1": "USB2.1 Hub"}
    h.tick()
    for msg in ("usb 3-1.4: USB disconnect, device number 8", "usb 3-1.4.2: USB disconnect, device number 11"):
        h.incoming.append({**h._classify_kernel(msg), "t": world["wall"]})
    s = tick(h, world)
    assert s["usb"]["level"] == "bad" and s["level"] == "bad"
    assert s["warning"].startswith("Scarlett 2i2 USB dropped off USB with their hub")
    assert len(h.log.events) == 1 and h.events[0]["length"] == "not back yet"
    h.incoming.append({**h._classify_kernel("usb 3-1.4.2: new high-speed USB device number 12 using xhci_hcd"),
                       "t": world["wall"] + 0.5})
    s = tick(h, world, dt=3)
    assert h.events[0]["length"] == "back after 2 s" and "back after 2 s" in s["usb"]["detail"]  # 1.5 s
    assert tick(h, world, dt=601)["usb"]["level"] == "ok"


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


def test_the_round_trip_is_latency_ms_for_the_footer(rig, monkeypatch):
    """D97: guitar -> speakers (rig_host.round_trip, read in a thread) lands in state.audio.roundTrip and
    state.latency_ms, which the footer's latency chip reads (D99). None while the rig is off."""
    import time
    h, world = rig
    monkeypatch.setattr(health, "round_trip", lambda q: {"ms": 34.6, "quantum": q})
    h.tick()
    FakePwTop.made[-1].nodes = {"rigd-heavy": node()}
    for _ in range(100):
        if h.round_trip:
            break
        time.sleep(0.01)
    s = tick(h, world)
    assert s["latency_ms"] == 34.6 and s["audio"]["roundTrip"]["quantum"] == 512
    world["on"] = False
    assert tick(h, world)["latency_ms"] is None
