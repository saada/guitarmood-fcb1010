"""drops.py: the USB layout from sysfs, journal lines -> events, a hub cascade -> one incident with its
length, the log on disk, and the clues behind a drop. The kernel lines are this rig's own from Dec 9."""

import json
import os

from guitarmood import drops, health

WATCHED = {"3-1.1.4.1.2": "Scarlett 2i2 USB", "3-1.1.4.4": "USB Midi"}
HUBS = {"3-1.1.4.1": "USB2.0 Hub", "3-1.1.4": "USB2.0 Hub", "3-1.1": "USB2.1 Hub", "3-1": "USB2.1 Hub"}
T0 = 1_796_830_788.0  # 2026-12-09 10:39:48 EST

DEC9 = [  # (seconds after T0, journal, message): the 10:39:48 cascade and the reconnect
    (0.00, "k", "usb 3-1.1.4: USB disconnect, device number 8"),
    (0.01, "k", "usb 3-1.1.4.1: USB disconnect, device number 9"),
    (0.02, "k", "usb 3-1.1.4.1.2: USB disconnect, device number 11"),
    (0.03, "p", "spa.alsa: hw:USBp: snd_pcm_status error: No such device"),
    (0.04, "p", "spa.alsa: hw:USBp: close failed: No such device"),
    (0.90, "k", "usb 3-1.1.4.4: USB disconnect, device number 12"),
    (3.10, "k", "usb 3-1.1.4.1.2: new high-speed USB device number 20 using xhci_hcd"),
    (3.20, "k", "usb 3-1.1.4.4: new full-speed USB device number 21 using xhci_hcd"),
    (4.00, "k", "usb 3-1.1.4.1.3: device descriptor read/64, error -32"),
    (5.00, "k", "usb 3-1.1.4.1.3: device not accepting address 23, error -71"),
    (6.00, "k", "usb 3-1.1.4.1.3: device not accepting address 24, error -71"),
]


def classify(j, msg):
    return drops.classify_kernel(msg, WATCHED, HUBS) if j == "k" else drops.classify_pipewire(msg)


def test_the_usb_layout_comes_from_sysfs_and_skips_cameras(tmp_path):
    devs = tmp_path / "devices/pci0000:00/0000:00:14.0/usb3/3-1/3-1.1"
    for port, product, video in (("3-1.1.4/3-1.1.4.1/3-1.1.4.1.2", "Scarlett 2i2 USB", False), ("3-1.1.1", "Logitech BRIO", True)):
        d = devs / port
        name = d.name
        (d / f"{name}:1.0").mkdir(parents=True)
        (d / "product").write_text(product + "\n")
        (d / f"{name}:1.0" / "bInterfaceClass").write_text("01\n")
        if video:
            (d / f"{name}:1.1").mkdir()
            (d / f"{name}:1.1" / "bInterfaceClass").write_text("0e\n")
    sound = tmp_path / "class/sound"
    sound.mkdir(parents=True)
    os.symlink(devs / "3-1.1.4/3-1.1.4.1/3-1.1.4.1.2/3-1.1.4.1.2:1.0", sound / "card1")
    os.symlink(devs / "3-1.1.1/3-1.1.1:1.0", sound / "card0")
    for c in ("card0", "card1"):  # sysfs: cardN/device -> the interface
        target = os.readlink(sound / c)
        os.unlink(sound / c)
        (sound / c).mkdir()
        os.symlink(target, sound / c / "device")
    assert drops.usb_audio_devices(tmp_path) == {"3-1.1.4.1.2": "Scarlett 2i2 USB"}
    assert drops.ancestors("3-1.1.4.1.2") == ["3-1.1.4.1", "3-1.1.4", "3-1.1", "3-1"]


def test_lines_classify(tmp_path):
    assert classify("k", "usb 3-1.1.4.1.2: USB disconnect, device number 11")["title"] == "Scarlett 2i2 USB dropped off USB"
    hub = classify("k", "usb 3-1.1.4: USB disconnect, device number 8")
    assert hub["title"] == "Scarlett 2i2 USB and USB Midi dropped off USB with their hub" and hub["kind"] == "cut"
    assert classify("k", "usb 3-1.1.4.1.3: device descriptor read/64, error -32")["key"] == "mate:3-1.1.4.1.3"
    assert classify("k", "usb 3-1.1.1: reset high-speed USB device number 30 using xhci_hcd") is None  # the camera
    assert classify("k", "usb 2-3: USB disconnect, device number 4") is None  # elsewhere
    assert classify("p", "spa.alsa: hw:USBp: close failed: No such device")["kind"] == "cut"
    assert classify("p", "mod.rt: RTKit error") is None


def test_a_hub_cascade_is_one_incident_with_its_length(tmp_path):
    log = drops.DropLog(tmp_path / "drops.jsonl")
    for dt, j, msg in DEC9:
        if ev := classify(j, msg):
            log.add({**ev, "t": T0 + dt})
    assert len(log.events) == 1
    inc = log.events[0]
    assert inc["kind"] == "cut" and inc["title"] == "Scarlett 2i2 USB and USB Midi dropped off USB with their hub"
    assert inc["detail"] == "USB2.0 Hub at 3-1.1.4 disconnected"  # the topmost hub that dropped
    assert round(inc["back"] - inc["t"], 2) == 3.1
    assert "PipeWire lost the audio device (hw:USBp)" in inc["parts"] and "USB Midi dropped off USB" in inc["parts"]
    assert inc["parts"].count("A device on Scarlett 2i2 USB's hub keeps failing to connect (3-1.1.4.1.3)") == 1
    row = health.view(inc, T0 + 3600)
    assert row["length"] == "back after 3 s" and row["kind"] == "cut"
    # the file holds it, and a restart reads it back the same
    again = drops.DropLog(tmp_path / "drops.jsonl")
    assert again.events == log.events and again.last_t() == T0 + 6.0


def test_history_skips_what_the_log_already_has():
    lines = [json.dumps({"MESSAGE": msg, "__REALTIME_TIMESTAMP": str(int((T0 + dt) * 1e6))}) for dt, _, msg in DEC9]

    class Run:
        stdout = "\n".join(lines)
    got = drops.history(T0 + 3.0, lambda m: drops.classify_kernel(m, WATCHED, HUBS), lambda m: None,
                        run=lambda *a, **k: Run())
    assert [round(e["t"] - T0, 1) for e in got] == [3.1, 3.2, 4.0, 5.0, 6.0]
    assert drops.journal_entry(json.dumps({"MESSAGE": list(b"usb 3-1: hi"), "__REALTIME_TIMESTAMP": "1000000"})) == (1.0, "usb 3-1: hi")


def test_repeats_merge_and_clear_keeps_the_old_log(tmp_path):
    log = drops.DropLog(tmp_path / "drops.jsonl")
    for i in range(3):
        log.add({"kind": "drop", "key": "xrun", "count": 2, "title": "2 dropouts", "t": T0 + i * 5})
    log.add({"kind": "drop", "key": "xrun", "count": 1, "title": "1 dropout", "t": T0 + 100})
    assert [e["count"] for e in log.events] == [1, 6]
    log.clear()
    assert log.events == [] and (tmp_path / "drops.old.jsonl").exists() and not (tmp_path / "drops.jsonl").exists()


def test_clues_name_the_likeliest_cause_first():
    ev = {"kind": "drop"}
    assert drops.likely_cause(ev, {"quantum": 1200, "load": 75}, 512)[0].startswith("the audio graph runs at quantum 1200")
    clues = drops.likely_cause(ev, {"preset": {"name": "Octavarium", "ago": 0.6}, "load": 40, "temp": 71,
                                    "top": [("qtractor", 60), ("chromium", 55)]}, 512)
    assert clues == ["a preset was loading (Octavarium, 0.6 s before)", "chromium at 55 % CPU"]  # qtractor is ours
    assert drops.likely_cause(ev, {"nodes": ["Qtractor"]}, 512) == ["no clear cause: dropouts on Qtractor"]


def test_heat_is_named_a_cause_only_when_the_cpu_throttled(tmp_path):
    ev = {"kind": "drop"}
    assert drops.likely_cause(ev, {"temp": 95, "throttled": True}, 512) == ["the CPU throttled for heat (95 °C)"]
    assert drops.likely_cause(ev, {"temp": 95, "throttled": False}, 512) == ["no clear cause"]
    assert drops.likely_cause(ev, {"temp": 95}, 512) == ["the CPU was hot (95 °C) and may have throttled"]  # no counter
    cpu = tmp_path / "devices/system/cpu"
    assert drops.throttle_count(tmp_path) is None
    for c, pkg, core in (("cpu0", "6496", "4652"), ("cpu1", "6496", "0")):
        (cpu / c / "thermal_throttle").mkdir(parents=True)
        (cpu / c / "thermal_throttle/package_throttle_count").write_text(pkg + "\n")
        (cpu / c / "thermal_throttle/core_throttle_count").write_text(core + "\n")
    assert drops.throttle_count(tmp_path) == 6496 * 2 + 4652


def test_spans_read_like_people_talk():
    assert [health.span(s) for s in (2.4, 95, 24900)] == ["2 s", "1 min", "6 h 55 min"]
