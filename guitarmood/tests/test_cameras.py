"""Setting the cameras up (angles.py, GuitarMood's CAMERAS panel, experiments D55): roles and the
vertical frame for the render, saving angles.json, finding USB cameras, a frame from a phone, and a
camera that drops mid-Take beeping in the headphones. No real camera is opened; nothing plays."""

import json
import os
import signal
import subprocess
import time

import pytest
from test_angles import needs_srt
from test_practice import FakeAngle, FakePlayer, drain, make, section, wait_for  # noqa: F401 - section is a fixture

from guitarmood.board import qr  # noqa: F401 - puts the rig repo on sys.path

import angles  # noqa: E402
import practice  # noqa: E402


def test_an_angle_keeps_its_role_and_framing_without_passing_them_to_the_recorder():
    a = angles.make({"name": "neck", "kind": "srt", "port": 9001, "rotate": 90, "crop": "left"})
    assert a.role == "fretboard" and a.spec["rotate"] == 90 and a.port == 9001
    assert angles.role_of({"name": "cam2"}) == "wide" and angles.role_of({"name": "x", "role": "picking"}) == "picking"
    assert angles.role_of({"name": "picking-hand"}) == "picking"


def test_the_vertical_frame_turns_then_crops_to_9_16():
    vf = angles.vertical_filter({"rotate": 270, "crop": "right"}, 270, 480)
    assert vf.startswith("transpose=2,crop=") and ":iw-ow:" in vf and vf.endswith("scale=270:480")
    assert angles.vertical_filter({}).startswith("crop='min(iw,ih*9/16)'")


def test_saving_checks_names_ports_and_turns(tmp_path):
    path = tmp_path / "angles.json"
    ok = angles.save(path, [{"name": "Fretboard", "kind": "srt", "port": "9001", "role": "fretboard", "crop": ""},
                            {"name": "wide", "kind": "v4l2", "device": "/dev/x", "rotate": 90}])
    assert ok[0] == {"name": "fretboard", "kind": "srt", "port": 9001, "role": "fretboard"}
    assert json.loads(path.read_text()) == ok and len(angles.load(path)) == 2
    for bad, why in [([{"name": "a", "kind": "srt", "port": 9001}, {"name": "b", "kind": "srt", "port": 9001}], "taken"),
                     ([{"name": "a b", "kind": "srt", "port": 9001}], "lowercase"),
                     ([{"name": "a", "kind": "srt", "port": 9001}, {"name": "a", "kind": "srt", "port": 9002}], "two Angles"),
                     ([{"name": "a", "kind": "v4l2", "device": "/dev/x", "rotate": 45}], "rotate"),
                     ([{"name": "a", "kind": "ndi"}], "kind")]:
        with pytest.raises(ValueError, match=why):
            angles.save(path, bad)
    assert json.loads(path.read_text()) == ok  # a refused save leaves the file alone


V4L2_LIST = """ioctl: VIDIOC_ENUM_FMT
\tType: Video Capture

\t[0]: 'YUYV' (YUYV 4:2:2)
\t\tSize: Discrete 3840x2160
\t\t\tInterval: Discrete 0.200s (5.000 fps)
\t[1]: 'MJPG' (Motion-JPEG, compressed)
\t\tSize: Discrete 1920x1080
\t\t\tInterval: Discrete 0.033s (30.000 fps)
\t\t\tInterval: Discrete 0.040s (25.000 fps)
\t\tSize: Discrete 1280x720
\t\t\tInterval: Discrete 0.017s (60.000 fps)
"""


def test_usb_cameras_are_found_with_their_mic(tmp_path, monkeypatch):
    by_id = tmp_path / "by-id"
    by_id.mkdir()
    for name in ("usb-046d_Logitech_BRIO_BFDE5894-video-index0", "usb-046d_Logitech_BRIO_BFDE5894-video-index1",
                 "usb-Some_Webcam-video-index0"):
        (by_id / name).write_text("")
    monkeypatch.setattr(angles.subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(
        cmd, 0, V4L2_LIST if "BRIO" in cmd[2] else "", ""))
    monkeypatch.setattr(angles, "_alsa_cards", lambda: [("BRIO", "Logitech BRIO"), ("USB", "Scarlett 2i2 USB")])
    assert angles.devices(by_id) == [{"device": str(by_id / "usb-046d_Logitech_BRIO_BFDE5894-video-index0"),
                                      "label": "Logitech BRIO", "modes": ["1920x1080@30", "1280x720@60"],
                                      "audio": "hw:CARD=BRIO"}]  # a camera with no MJPEG is no use


@pytest.fixture
def fake_phone(udp_port):
    """A Moblin stand-in: keeps calling srt://127.0.0.1:<a free port> with a test picture."""
    p = subprocess.Popen(["bash", "-c", "for i in $(seq 40); do ffmpeg -loglevel quiet -re -f lavfi -i testsrc2=size=1920x1080:rate=30"
                          f" -t 6 -c:v libx264 -preset ultrafast -g 15 -f mpegts 'srt://127.0.0.1:{udp_port}?mode=caller&latency=200000'"
                          " </dev/null; sleep 0.2; done"], start_new_session=True)
    yield udp_port
    os.killpg(p.pid, signal.SIGTERM)
    p.wait()


@needs_srt
def test_a_phone_shows_a_frame_as_the_short_frames_it(tmp_path, fake_phone):
    ok, why = angles.snapshot({"name": "fretboard", "kind": "srt", "port": fake_phone, "rotate": 90}, tmp_path / "f.jpg", timeout=5)
    assert ok, why
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height", "-of", "csv=p=0",
                            str(tmp_path / "f.jpg")], capture_output=True, text=True).stdout.strip()
    assert probe == "270,480"


def test_a_missing_camera_says_so(tmp_path):
    ok, why = angles.snapshot({"name": "x", "kind": "v4l2", "device": str(tmp_path / "nope")}, tmp_path / "x.jpg", timeout=2)
    assert not ok and why == "not plugged in"


# ---------------------------------------------------------------- Practice: the headphone cue, reloading
def test_a_dropped_camera_beeps_in_the_headphones(section):  # noqa: F811
    beeps = []
    p = make(section, notify=lambda n: None, cue=lambda: beeps.append(1), angles=[FakeAngle("picking", drop=True)])
    p.press("record")
    drain(p)
    wait_for(lambda: beeps)
    FakePlayer.made[-1].ended = True
    p.close()
    assert make(section).cue() is None  # a test's Practice never beeps


def test_saved_cameras_are_reloaded(section):  # noqa: F811
    p = make(section, angles=[FakeAngle("wide")])
    (section.parent / "angles.json").write_text(json.dumps([{"name": "fretboard", "kind": "srt", "port": 9931}]))
    assert p.press("angles") == "Cameras: reloading angles.json"
    drain(p)
    assert [a.name for a in p.angles] == ["fretboard"]
    p.close()


# ---------------------------------------------------------------- the CAMERAS panel's backend
@pytest.fixture
def qapp():
    from PySide6.QtCore import QCoreApplication
    return QCoreApplication.instance() or QCoreApplication([])


def test_the_panel_adds_phones_and_usb_cameras_and_saves(tmp_path, monkeypatch, qapp):
    from guitarmood import cameras_bridge
    monkeypatch.setattr(practice, "SECTION", tmp_path / "shorts" / "section.json")
    monkeypatch.setattr(angles, "devices", lambda: [{"device": "/dev/v4l/by-id/brio", "label": "Logitech BRIO",
                                                     "modes": ["1920x1080@30", "1280x720@60"], "audio": "hw:CARD=BRIO"}])
    monkeypatch.setattr(angles, "lan_addresses", lambda: ["10.0.0.5"])
    monkeypatch.setattr(angles, "snapshot", lambda spec, out, timeout: (False, "no picture yet"))
    reloads = []
    cams = cameras_bridge.Cameras(reload_practice=lambda: reloads.append(1), every=0.05)
    cams.open()
    t0 = time.monotonic()
    while not cams.state["devices"] and time.monotonic() - t0 < 5:
        qapp.processEvents()
        time.sleep(0.02)
    cams.addPhone()
    cams.addPhone()
    cams.addUsb("/dev/v4l/by-id/brio")
    st = cams.state
    assert [(a["name"], a["role"], a.get("port")) for a in st["angles"]] == [("fretboard", "fretboard", 9001),
                                                                             ("picking", "picking", 9002), ("wide", "wide", None)]
    assert st["angles"][0]["url"] == "srt://10.0.0.5:9001" and st["devices"] == [] and st["dirty"]
    assert st["angles"][2]["audio"] == "hw:CARD=BRIO" and st["angles"][2]["size"] == "1920x1080"
    cams.turn(2)
    cams.setField(0, "name", "neck")
    assert cams.save() and reloads == [1] and not cams.state["dirty"]
    saved = json.loads((tmp_path / "shorts" / "angles.json").read_text())
    assert [s["name"] for s in saved] == ["neck", "picking", "wide"] and saved[2]["rotate"] == 90
    cams.setField(1, "port", 9001)
    assert not cams.save() and cams.state["message"].startswith("Not saved")
    cams.close()


def test_no_picture_is_said_in_plain_words():
    from guitarmood.cameras_bridge import plain_why
    assert plain_why("not plugged in") == "not plugged in"
    assert plain_why("error opening input files: invalid data found when processing input") == "no picture: reconnect it, then wait a few seconds"
    assert "port" in plain_why("srt://0.0.0.0:9001: address already in use")
