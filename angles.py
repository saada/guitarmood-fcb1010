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
No file: no Angles (a Take is audio only, and says so). Optional, for the render: "role"
(fretboard / picking / wide; else guessed from the name), "rotate" (0/90/180/270, clockwise: a camera
on its side) and "crop" (where the 9:16 window sits: center, left, right, top, bottom). GuitarMood's
CAMERAS panel writes this file (save()), finds the USB cameras (devices()) and shows a frame of each
(snapshot()).

An Angle has dropped when its recorder has exited, or its file hasn't grown for DROP_AFTER s.
"""

import inspect
import json
import os
import re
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
    """An Angle from its angles.json entry. Keys the recorder doesn't use (role, crop, rotate: the
    render's) stay on `.spec` and are never passed to it."""
    kinds = {"srt": SrtAngle, "v4l2": V4l2Angle}
    if spec.get("kind") not in kinds:
        raise ValueError(f"angle {spec.get('name')!r}: kind must be one of {sorted(kinds)}")
    cls = kinds[spec["kind"]]
    takes = set(inspect.signature(cls.__init__).parameters) - {"self"}
    a = cls(**{k: v for k, v in spec.items() if k in takes})
    a.spec, a.role = dict(spec), role_of(spec)
    return a


ROLES = ("fretboard", "picking", "wide")  # what the render cuts to: fast runs, picked riffs, big moments
CROPS = ("center", "left", "right", "top", "bottom")


def role_of(spec):
    """An Angle's job in the edit: its "role", else guessed from its name, else wide."""
    if spec.get("role") in ROLES:
        return spec["role"]
    name = str(spec.get("name", "")).lower()
    return "fretboard" if "fret" in name or "neck" in name else "picking" if "pick" in name else "wide"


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
        def supervise():  # it owns the relay: whenever close() comes, the relay it started is stopped
            while not self._closing.is_set():
                relay = self.relay = _ffmpeg(self.relay_args())
                while relay.poll() is None and not self._closing.wait(0.5):
                    pass
                if self._closing.is_set():
                    _stop(relay)
                    return
                self._closing.wait(1)
        self._supervisor = threading.Thread(target=supervise, daemon=True, name=f"relay-{self.name}")
        self._supervisor.start()

    def close(self):
        self._closing.set()
        super().close()
        if getattr(self, "_supervisor", None) is not None:
            self._supervisor.join(6)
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


# ---------------------------------------------------------------- setting the cameras up (GuitarMood's CAMERAS panel)
def vertical_filter(spec, width=1080, height=1920):
    """ffmpeg -vf for an Angle's picture as the Short shows it: its "rotate" (0/90/180/270, clockwise),
    then a 9:16 crop anchored at its "crop" (center/left/right/top/bottom), then scaled."""
    rot = {90: ["transpose=1"], 180: ["transpose=1", "transpose=1"], 270: ["transpose=2"]}.get(int(spec.get("rotate") or 0), [])
    anchor = spec.get("crop") if spec.get("crop") in CROPS else "center"
    x = {"left": "0", "right": "iw-ow"}.get(anchor, "(iw-ow)/2")
    y = {"top": "0", "bottom": "ih-oh"}.get(anchor, "(ih-oh)/2")
    crop = f"crop='min(iw,ih*9/16)':'min(ih,iw*16/9)':{x}:{y}"
    return ",".join(rot + [crop, f"scale={width}:{height}"])


def _v4l2_sizes(device):
    """-> [(w, h, max fps)] of the device's MJPEG modes, largest first."""
    out = subprocess.run(["v4l2-ctl", "-d", device, "--list-formats-ext"], capture_output=True, text=True, timeout=5).stdout
    modes, fmt, size = {}, None, None
    for line in out.splitlines():
        m = re.search(r"\[\d+\]: '(\w+)'", line)
        if m:
            fmt, size = m.group(1), None
            continue
        if fmt != "MJPG":
            continue
        m = re.search(r"Size: Discrete (\d+)x(\d+)", line)
        if m:
            size = (int(m.group(1)), int(m.group(2)))
            continue
        m = re.search(r"\(([\d.]+) fps\)", line)
        if m and size:
            modes[size] = max(modes.get(size, 0), float(m.group(1)))
    return sorted(((w, h, round(f)) for (w, h), f in modes.items()), key=lambda m: (m[0] * m[1], m[2]), reverse=True)


def _alsa_cards():
    try:
        text = Path("/proc/asound/cards").read_text()
    except OSError:
        return []
    return re.findall(r"^\s*\d+ \[(\S+)\s*\]: .*? - (.*)$", text, re.M)


def _words(text):
    return {w.lower() for w in re.findall(r"[A-Za-z]{3,}", text)} - {"inc", "usb", "camera", "integrated", "audio"}


def devices(by_id=Path("/dev/v4l/by-id")):
    """USB cameras that give MJPEG:
    [{"device", "label", "modes": ["1920x1080@30", ...], "audio": "hw:CARD=X" or None}]."""
    out = []
    for dev in sorted(Path(by_id).glob("*-video-index0")) if Path(by_id).is_dir() else []:
        try:
            modes = _v4l2_sizes(str(dev))
        except (OSError, subprocess.SubprocessError):
            continue
        if not modes:
            continue
        label = re.sub(r"^usb-([0-9a-f]{4}_)?|-video-index0$", "", dev.name)
        label = re.sub(r"_[0-9A-F]{6,}$|_\d+(\.\d+)+$", "", label).replace("_", " ").replace(" Inc ", " ").strip()
        audio = next((f"hw:CARD={card}" for card, long in _alsa_cards() if _words(label) & _words(card + " " + long)), None)
        out.append({"device": str(dev), "label": label, "modes": [f"{w}x{h}@{f}" for w, h, f in modes], "audio": audio})
    return out


def lan_addresses():
    """This laptop's IPv4 addresses on the network (what a phone's Moblin streams to)."""
    try:
        out = subprocess.run(["ip", "-4", "-o", "addr", "show", "scope", "global"], capture_output=True, text=True, timeout=3).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return re.findall(r"inet (\d+\.\d+\.\d+\.\d+)/", out)


def srt_url(port, host=None):
    host = host or (lan_addresses() or ["<this laptop's IP>"])[0]
    return f"srt://{host}:{int(port)}"


def snapshot(spec, out, timeout=5.0):
    """One frame of an Angle, framed as the Short shows it, into a JPEG (270x480). A phone is read
    from its relay when Practice has one up, else listened for directly. -> (True, "") or (False, why)."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(f".{out.stem}.part.jpg")
    vf = vertical_filter(spec, 270, 480)
    if spec.get("kind") == "v4l2":
        sources = [["-f", "v4l2", "-input_format", "mjpeg", "-video_size", spec.get("size", "1920x1080"), "-i", spec["device"]]]
    elif spec.get("kind") == "srt":
        port = int(spec["port"])
        sources = [["-i", f"udp://127.0.0.1:{UDP_BASE + port % 1000}?timeout={int(timeout * 400_000)}"],
                   ["-i", f"srt://0.0.0.0:{port}?mode=listener&latency=200000&listen_timeout={int(timeout * 1_000_000)}"]]
    else:
        return False, f"kind must be srt or v4l2, not {spec.get('kind')!r}"
    why = "no picture"
    for src in sources:
        try:
            r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *src, "-frames:v", "1",
                                "-vf", vf, "-q:v", "5", str(tmp)], capture_output=True, text=True, timeout=timeout + 2)
        except subprocess.TimeoutExpired:
            why = "no picture yet: is the phone streaming?" if spec.get("kind") == "srt" else "the camera didn't answer"
            continue
        if r.returncode == 0 and tmp.exists() and tmp.stat().st_size:
            tmp.replace(out)
            return True, ""
        err = (r.stderr.strip().splitlines() or ["no picture"])[-1].lower()
        why = ("busy (recording a Take?)" if "busy" in err else
               "no picture yet: is the phone streaming?" if "timed out" in err or "timeout" in err else
               "not plugged in" if "no such file" in err else err[-160:])
    tmp.unlink(missing_ok=True)
    return False, why


def save(path, specs):
    """Check every Angle (each must make(); names and ports unique) and write angles.json atomically.
    -> the Angles as written."""
    names, ports, clean = set(), set(), []
    for spec in specs:
        spec = {k: v for k, v in dict(spec).items() if v not in (None, "")}
        name = str(spec.get("name", "")).strip().lower()
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name):
            raise ValueError(f"an Angle's name is lowercase letters, digits and dashes, not {spec.get('name')!r}")
        if name in names:
            raise ValueError(f"two Angles are called {name!r}")
        spec["name"] = name
        if spec.get("kind") == "srt":
            spec["port"] = int(spec.get("port") or 0)
            if spec["port"] in ports or not 1024 < spec["port"] < 65536:
                raise ValueError(f"Angle {name!r}: port {spec['port']} is taken or out of range (1025-65535)")
            ports.add(spec["port"])
        if "rotate" in spec and int(spec["rotate"]) not in (0, 90, 180, 270):
            raise ValueError(f"Angle {name!r}: rotate is 0, 90, 180 or 270")
        make(spec)
        names.add(name)
        clean.append(spec)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(clean, indent=1) + "\n")
    os.replace(tmp, path)
    return clean
