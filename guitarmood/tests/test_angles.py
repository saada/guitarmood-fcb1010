"""The Angles of a Take (angles.py, experiments D55): copied, never re-encoded; an iPhone's SRT
stream relayed so a Take records at once; a dropped stream noticed within DROP_AFTER."""

import json
import shutil
import subprocess
import time

import pytest

from guitarmood.board import qr

import angles  # noqa: E402 - the repo root is on sys.path once qtractor_rig (qr) is imported

practice = qr.fcb_router.practice_mod


def test_angles_json_makes_each_kind(tmp_path):
    path = tmp_path / "angles.json"
    assert angles.load(path) == []  # no file: a Take is audio only
    path.write_text(json.dumps([
        {"name": "fretboard", "kind": "srt", "port": 9001},
        {"name": "wide", "kind": "v4l2", "device": "/dev/v4l/by-id/brio", "audio": "hw:CARD=BRIO"}]))
    fret, wide = angles.load(path)
    assert (fret.name, fret.port, fret.udp) == ("fretboard", 9001, 19001)
    args = wide.record_args(tmp_path / "wide.mkv")
    assert args[args.index("-input_format") + 1] == "mjpeg" and "-c:v" in args and args[args.index("-c:v") + 1] == "copy"
    assert args[args.index("-f", args.index("-i")) + 1] == "alsa"  # the mic straight from ALSA, never Pulse
    path.write_text(json.dumps([{"name": "x", "kind": "ndi"}]))
    with pytest.raises(ValueError):
        angles.load(path)


needs_srt = pytest.mark.skipif(not shutil.which("ffmpeg") or "srt" not in subprocess.run(
    ["ffmpeg", "-hide_banner", "-protocols"], capture_output=True, text=True).stdout, reason="needs ffmpeg with SRT")


@needs_srt
def test_a_phone_stream_is_relayed_recorded_and_its_drop_noticed(tmp_path, udp_port):
    a = angles.SrtAngle("fretboard", udp_port)
    a.open()
    time.sleep(0.5)
    phone = subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-re", "-f", "lavfi",
                              "-i", "testsrc2=size=1080x1920:rate=30", "-c:v", "libx264", "-preset", "ultrafast",
                              "-g", "30", "-f", "mpegts", f"srt://127.0.0.1:{udp_port}?mode=caller&latency=200000"],
                             stdin=subprocess.DEVNULL)
    try:
        time.sleep(2)
        a.start(tmp_path)
        for _ in range(6):
            time.sleep(0.4)
            assert not a.dropped()
        phone.terminate()
        phone.wait()
        t = time.monotonic()
        while not a.dropped():
            assert time.monotonic() - t < 4
            time.sleep(0.1)
        f = a.stop()
        probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,width,height",
                                "-of", "csv=p=0", str(f)], capture_output=True, text=True).stdout.split()
        assert probe == ["h264,1080,1920"]  # the phone's own stream, untouched
    finally:
        phone.kill()
        a.close()
    assert a.relay.poll() is not None


needs_mpv = pytest.mark.skipif(not shutil.which("mpv"), reason="needs mpv")


@needs_mpv
def test_a_take_plays_the_section_once_from_paused(tmp_path):
    record = tmp_path / "tone.wav"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=4",
                    "-ar", "48000", "-ac", "2", str(record)], check=True)
    m = practice.Mpv(record, 1, 2, 1.0, 0.0, ao=(["--ao=null"], {}), sock=tmp_path / "m.sock", loop=False, paused=True)
    try:
        for _ in range(100):
            try:
                pos = m.command("get_property", "time-pos")
                break
            except RuntimeError:
                time.sleep(0.05)
        assert m.command("get_property", "pause") is True
        time.sleep(0.5)
        assert m.command("get_property", "time-pos") == pytest.approx(pos, abs=0.05)  # held at the cue
        m.play()
        t = time.monotonic()
        while m.alive():  # 1 s of song, then it ends on its own
            assert time.monotonic() - t < 5
            time.sleep(0.05)
        assert 0.8 < time.monotonic() - t < 3
    finally:
        m.close()
