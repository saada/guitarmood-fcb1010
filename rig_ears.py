"""GuitarMood's end of rigd's ears (experiments D112): the live judge's onsets and the tuner's readings,
computed inside rigd from the samples its guitar input already has (rig-host/src/ears.rs), instead of
in a recorder process of GuitarMood's own and a Python worker.

rig_host.ears() decides: with Qtractor, a rigd without ears, or RIG_EARS=0, `path()` is None and the
judge and the tuner keep their Python path (practice_coach.Capture + live_judge.py serve, tuner.py's
pw-record), unchanged.

  path()                        the running rigd's ears socket, or None
  JudgeWorker(path, speed)      live_judge.py serve's stand-in for live_bridge: Popen's stdin, stdout,
                                poll, wait, terminate; its lines carry "c" = [sample index, monotonic s
                                it reached rigd], the sample clock the bridge otherwise gets from its capture
  tuner(path), readings(sock)   (hz or 0, level dBFS) per tuner hop, as tuner.Estimator.feed gives them;
                                close(sock) stops it
"""

import json
import socket
import struct

import rig_host


def path():
    """The running rigd's ears socket, or None (rig_host.ears decides)."""
    try:
        import qtractor_rig as qr
        return rig_host.ears(qr.rigd_state())
    except Exception:  # noqa: BLE001 - no rig, no ears: the Python path
        return None


def connect(sock_path, first, timeout=2.0):
    """A listener on the ears: `first` is its one line ("judge 1.0", "tuner"). Raises OSError."""
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect(str(sock_path))
        s.sendall(first.encode() if first.endswith("\n") else (first + "\n").encode())
    except OSError:
        s.close()
        raise
    s.settimeout(None)
    return s


def _close(s):
    try:
        s.shutdown(socket.SHUT_RDWR)  # wakes a reader blocked on it
    except OSError:
        pass
    s.close()


class _Control:
    """The worker's stdin: live_judge's control frames (frame_speed, b"Q") as the ears' text lines."""

    def __init__(self, sock):
        self.sock = sock

    def write(self, data):
        data = bytes(data)
        while data:
            kind = data[:1]
            if kind == b"S":
                (speed,) = struct.unpack("<d", data[1:9])
                self.sock.sendall(f"speed {speed!r}\n".encode())
                data = data[9:]
            elif kind == b"Q":
                self.sock.sendall(b"quit\n")
                data = data[1:]
            else:
                raise ValueError("rigd's ears take no audio: they hear the guitar in the graph")
        return len(data)

    def flush(self):
        pass

    def close(self):
        pass


class JudgeWorker:
    """rigd's ears as the live judge's worker. The bridge drives it as it drives live_judge.py serve."""

    kind = "rigd"

    def __init__(self, sock_path, speed=1.0):
        self.sock = connect(sock_path, f"judge {float(speed)!r}")
        self.stdin = _Control(self.sock)
        self.stdout = self.sock.makefile("r", encoding="utf-8", newline="\n")
        self._open = True
        try:
            import qtractor_rig as qr
            self.pid = (qr.rigd_state() or {}).get("pid")
        except Exception:  # noqa: BLE001 - only benches read it
            self.pid = None

    def poll(self):
        return None if self._open else 0

    def wait(self, timeout=None):
        self.terminate()
        return 0

    def terminate(self):
        if self._open:
            self._open = False
            _close(self.sock)


def tuner(sock_path):
    """A tuner listener on the ears (a socket; close() it to stop). Raises OSError."""
    return connect(sock_path, "tuner")


def readings(sock):
    """(hz or 0, level dBFS) per hop of 1024 samples from a tuner listener, until rigd or close() ends it."""
    f = sock.makefile("r", encoding="utf-8", newline="\n")
    try:
        for line in f:
            try:
                m = json.loads(line)
            except ValueError:
                continue
            yield float(m.get("hz") or 0.0), float(m.get("db", -200.0))
    except (OSError, ValueError):  # closed under us: the tuner stopped
        return


def close(sock):
    _close(sock)
