# /// script
# requires-python = ">=3.10"
# ///
"""Angles: the cameras of a Take (the Shorts plan, ~/Projects/shorts docs/adr/0001, experiments D55).

Each Angle is saved without re-encoding (ffmpeg -c copy), so the laptop does no video encoding
beside the rig:
- an iPhone runs Moblin and streams HEVC/H.264 over SRT to this laptop's port. A relay
  (ffmpeg, SRT listener -> local UDP) runs from the Shorts bank's first press, so the phone can
  connect before any Take; it writes nothing to disk. A Take's recorder reads the local UDP
  copy, so recording starts at once, with no reconnect. The first frames up to the next keyframe
  are lost, which the Cue Point's run-in absorbs.
- the BRIO (a USB webcam on a USB 2.0 hub: 1920x1080 MJPEG at 30 fps at most) is read straight
  from V4L2, with its own microphone from ALSA (never a PulseAudio stream: a 1200-frame Pulse
  capture beside the rig distorted the interface on 2026-11-29). The mic is there for sync only.

The Angles come from ~/Music/fcb-rig/shorts/angles.json (beside the Section), e.g.
  [{"name": "fretboard", "kind": "srt", "port": 9001},
   {"name": "picking",   "kind": "srt", "port": 9002},
   {"name": "wide",      "kind": "v4l2", "device": "/dev/v4l/by-id/usb-046d_Logitech_BRIO_...-video-index0",
    "size": "1920x1080", "fps": 30, "audio": "hw:CARD=BRIO"}]
No file: no Angles (a Take is audio only, and says so).

An Angle has dropped when its recorder has exited, or its file hasn't grown for DROP_AFTER s.
"""

import json
import signal
import subprocess
import threading
import time
from pathlib import Path

DROP_AFTER = 1.5  # s without the file growing
UDP_BASE = 19000  # relay for SRT port p: udp://127.0.0.1:(UDP_BASE + p % 1000)


def load(path):
    try:
        specs = json.loads(Path(path).read_text())
    except FileNotFoundError:
        return []
    return [make(s) for s in specs]


def make(spec):
    kinds = {"srt": SrtAngle, "v4l2": V4l2Angle}
    if spec.get("kind") not in kinds:
        raise ValueError(f"angle {spec.get('name')!r}: kind must be one of {sorted(kinds)}")
    return kinds[spec["kind"]](**{k: v for k, v in spec.items() if k != "kind"})


def _ffmpeg(args, log=None):
    return subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *args],
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=log if log is not None else subprocess.DEVNULL, start_new_session=True)


def _stop(proc, timeout=3):
    """SIGINT lets ffmpeg close the file properly; kill only if it hangs."""
    if proc is None or proc.poll() is not None:
        return
    proc.send_signal(signal.SIGINT)
    try:
        proc.wait(timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(2)


class Angle:
    suffix = ".ts"

    def __init__(self, name):
        self.name = name
        self.proc = self.file = None
        self._size, self._grew = -1, 0.0

    # ---- a Take
    def start(self, take_dir):
        self.file = Path(take_dir) / f"{self.name}{self.suffix}"
        self._size, self._grew = -1, time.monotonic()
        self.proc = _ffmpeg(self.record_args(self.file))

    def stop(self):
        _stop(self.proc)
        self.proc = None
        return self.file if self.file and self.file.exists() and self.file.stat().st_size > 0 else None

    def dropped(self, now=None):
        """While recording: has it stopped (exited, or its file stopped growing)?"""
        if self.proc is None:
            return False
        if self.proc.poll() is not None:
            return True
        now = time.monotonic() if now is None else now
        size = self.file.stat().st_size if self.file.exists() else 0
        if size != self._size:
            self._size, self._grew = size, now
        return now - self._grew > DROP_AFTER

    # ---- always on (the relay); nothing to do for a local device
    def open(self):
        pass

    def close(self):
        self.stop()


class SrtAngle(Angle):
    """An iPhone running Moblin: SRT caller to this laptop's `port`."""

    def __init__(self, name, port, latency_ms=200):
        super().__init__(name)
        self.port, self.latency_ms = int(port), int(latency_ms)
        self.udp = UDP_BASE + self.port % 1000
        self.relay = None
        self._closing = threading.Event()

    def relay_args(self):
        return ["-i", f"srt://0.0.0.0:{self.port}?mode=listener&latency={self.latency_ms * 1000}",
                "-c", "copy", "-f", "mpegts", f"udp://127.0.0.1:{self.udp}?pkt_size=1316"]

    def record_args(self, file):
        return ["-i", f"udp://127.0.0.1:{self.udp}?timeout=5000000&overrun_nonfatal=1&fifo_size=1000000",
                "-map", "0", "-c", "copy", "-f", "mpegts", str(file)]

    def open(self):
        """Keep the listener up: when the phone disconnects ffmpeg exits, so start it again."""
        def supervise():
            while not self._closing.is_set():
                self.relay = _ffmpeg(self.relay_args())
                while self.relay.poll() is None and not self._closing.wait(0.5):
                    pass
                if not self._closing.is_set():
                    self._closing.wait(1)
        threading.Thread(target=supervise, daemon=True, name=f"relay-{self.name}").start()

    def close(self):
        self._closing.set()
        super().close()
        _stop(self.relay)


class V4l2Angle(Angle):
    """A USB webcam: MJPEG copied as it comes, with its microphone (ALSA) for sync."""

    suffix = ".mkv"

    def __init__(self, name, device, size="1920x1080", fps=30, audio=None):
        super().__init__(name)
        self.device, self.size, self.fps, self.audio = device, size, int(fps), audio

    def record_args(self, file):
        video = ["-f", "v4l2", "-input_format", "mjpeg", "-video_size", self.size, "-framerate", str(self.fps),
                 "-thread_queue_size", "512", "-i", self.device]
        audio = (["-f", "alsa", "-thread_queue_size", "512", "-i", self.audio] if self.audio else [])
        codecs = ["-map", "0:v"] + (["-map", "1:a", "-c:a", "flac"] if self.audio else []) + ["-c:v", "copy"]
        return video + audio + codecs + [str(file)]
