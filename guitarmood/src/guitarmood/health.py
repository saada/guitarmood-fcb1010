"""The health strip in GuitarMood's footer: is the rig sounding right, at a glance (AGENTS.md
"Measure, then claim": the same evidence, read live).

- audio:  one persistent `pw-top -b`: each node's dropouts (ERR, cumulative) and how much of the cycle
          it uses (B/Q). Shown: dropouts in the last minute, and Qtractor's share of the cycle.
- preset: every Program Change the rig sends must show up as a "Loaded preset:" line in TONE3000's
          log within PRESET_WAIT s (only those lines are ever read: the folder holds sign-in tokens).
- rig:    is Qtractor running (from /proc, no subprocess).
- disk:   free space where Takes and recordings go.

Levels: "ok", "warn", "bad", or "off" (nothing to watch: the rig isn't running).
"""

import os
import shutil
import subprocess
import threading
import time
from collections import deque
from pathlib import Path

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

LOG = Path(os.environ.get("TONE3000_LOG", "~/.config/TONE3000/TONE3000.log")).expanduser()
RECORDINGS = Path(os.environ.get("GUITARMOOD_RECORDINGS", "~/Music/fcb-rig")).expanduser()
PRESET_WAIT = 2.5           # s from a PC to its "Loaded preset:" line
XRUN_WINDOW = 60.0          # s: dropouts are counted over the last minute
XRUN_WARN, XRUN_BAD = 1, 5  # dropouts in the window
LOAD_WARN, LOAD_BAD = 0.70, 0.90  # Qtractor's share of the cycle (B/Q)
DISK_WARN_GB, DISK_BAD_GB = 5.0, 1.0
WORST = {"off": 0, "ok": 1, "warn": 2, "bad": 3}


def parse_pwtop(line):
    """One `pw-top -b` row -> (name, err, bq or None, quantum, rate), or None for headers and others.
    Columns: S ID QUANT RATE WAIT BUSY W/Q B/Q ERR [FORMAT...] NAME; a follower's name is after "+ "."""
    parts = line.split()
    if len(parts) < 10 or not parts[1].isdigit():
        return None
    try:
        err = int(parts[8])
    except ValueError:
        return None
    try:
        bq = float(parts[7])
    except ValueError:
        bq = None
    try:
        quant, rate = int(parts[2]), int(parts[3])
    except ValueError:
        quant = rate = 0
    return parts[-1], err, bq, quant, rate


def qtractor_running(proc=Path("/proc")):
    for d in proc.iterdir() if proc.is_dir() else []:
        if d.name.isdigit():
            try:
                if (d / "comm").read_text().strip() == "qtractor":
                    return True
            except OSError:
                continue
    return False


class LogFollower:
    """New "Loaded preset:" lines of a growing log (from where it ends when we start)."""

    def __init__(self, path):
        self.path = Path(path)
        try:
            self.pos = self.path.stat().st_size
        except OSError:
            self.pos = 0

    def new_presets(self):
        try:
            size = self.path.stat().st_size
        except OSError:
            return []
        if size < self.pos:  # rotated or truncated: from the top
            self.pos = 0
        if size == self.pos:
            return []
        with self.path.open("rb") as f:
            f.seek(self.pos)
            chunk = f.read(size - self.pos)
        last_nl = chunk.rfind(b"\n")
        if last_nl < 0:
            return []  # a line still being written
        self.pos += last_nl + 1
        out = []
        for raw in chunk[:last_nl].split(b"\n"):
            line = raw.decode("utf-8", "replace")
            if "Loaded preset:" in line:
                out.append(line.split("Loaded preset:", 1)[1].strip())
        return out


class PwTop(threading.Thread):
    """One persistent `pw-top -b`: each node's latest ERR and B/Q."""

    def __init__(self, cmd=("pw-top", "-b")):
        super().__init__(daemon=True, name="health-pwtop")
        self.proc = subprocess.Popen(list(cmd), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                                     stdin=subprocess.DEVNULL)
        self.nodes, self.lock = {}, threading.Lock()

    def run(self):
        for line in self.proc.stdout:
            row = parse_pwtop(line)
            if row:
                name, err, bq, quant, rate = row
                with self.lock:
                    self.nodes[name] = (err, bq, quant, rate)

    def snapshot(self):
        with self.lock:
            return dict(self.nodes)

    def alive(self):
        return self.proc.poll() is None

    def stop(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(2)
            except subprocess.TimeoutExpired:
                self.proc.kill()


class Health(QObject):
    changed = Signal()

    def __init__(self, pwtop=PwTop, log=LOG, recordings=RECORDINGS, running=qtractor_running, clock=time.monotonic,
                 parent=None):
        super().__init__(parent)
        self._pwtop_cls, self._running, self._clock = pwtop, running, clock
        self.recordings = Path(recordings)
        self.follower = LogFollower(log)
        self.pwtop = None
        self.base_err = {}            # node -> ERR when first seen (pw-top's counts are since the node started)
        self.xruns = deque()          # (time, count) of dropouts seen
        self.expect = None            # (time a PC was sent, its preset name or "")
        self.last_loaded = ""
        self._state = {"audio": {"level": "off"}, "preset": {"level": "off"}, "rig": {"level": "off"},
                       "disk": {"level": "ok"}, "warning": "", "level": "off"}
        self._timer = QTimer(self, interval=1000, timeout=self.tick)

    @Property("QVariantMap", notify=changed)
    def state(self):
        return self._state

    def start(self):
        self._timer.start()
        self.tick()

    @Slot()
    def shutdown(self):
        self._timer.stop()
        if self.pwtop is not None:
            self.pwtop.stop()
            self.pwtop = None

    def preset_sent(self, name=""):
        """The rig was sent a Program Change (a preset, by name if known): watch for it loading. The preset
        that's already on isn't watched: a repeat PC needn't log anything."""
        if name and name == self.last_loaded:
            return
        self.expect = (self._clock(), name)

    # ---------------------------------------------------------------- the checks
    def _audio(self, now, on):
        if not on:
            if self.pwtop is not None:  # the rig went down: stop watching until it's back
                self.pwtop.stop()
                self.pwtop, self.base_err = None, {}
            return {"level": "off"}
        if self.pwtop is None or not self.pwtop.alive():
            try:
                self.pwtop = self._pwtop_cls()
                self.pwtop.start()
            except OSError:
                self.pwtop = None
                return {"level": "off", "detail": "pw-top isn't installed"}
        nodes = self.pwtop.snapshot()
        new = 0
        for name, (err, *_rest) in nodes.items():
            base = self.base_err.setdefault(name, err)
            if err > base:
                new += err - base
                self.base_err[name] = err
            elif err < base:  # the node restarted
                self.base_err[name] = err
        if new:
            self.xruns.append((now, new))
        while self.xruns and now - self.xruns[0][0] > XRUN_WINDOW:
            self.xruns.popleft()
        recent = sum(n for _, n in self.xruns)
        qt = [v for k, v in nodes.items() if k.startswith("Qtractor") and v[1] is not None]
        load = max((v[1] for v in qt), default=None)
        quant = next((v[2] for v in qt if v[2]), 0)
        rate = next((v[3] for v in qt if v[3]), 0)
        level = "bad" if recent >= XRUN_BAD or (load or 0) >= LOAD_BAD else \
                "warn" if recent >= XRUN_WARN or (load or 0) >= LOAD_WARN else "ok"
        detail = (f"{recent} dropout{'s' if recent != 1 else ''} in the last minute"
                  + (f", Qtractor at {round(load * 100)} % of each {quant}-frame cycle" if load is not None and quant else ""))
        return {"level": level, "xruns": recent, "load": round(load * 100) if load is not None else None,
                "quantum": quant, "rate": rate, "detail": detail}

    def _preset(self, now, on):
        loaded = self.follower.new_presets()
        if loaded:
            self.last_loaded = loaded[-1]
            self.expect = None
        if not on:
            self.expect = None
            return {"level": "off", "name": self.last_loaded}
        if self.expect and now - self.expect[0] > PRESET_WAIT:
            name = self.expect[1]
            return {"level": "warn", "name": self.last_loaded,
                    "detail": f"{name or 'The last preset'} didn't load: TONE3000 logged nothing in {PRESET_WAIT:g} s"}
        if self.expect:  # still within the wait: keep the last word
            return {**self._state["preset"], "level": self._state["preset"].get("level", "ok")}
        return {"level": "ok", "name": self.last_loaded, "detail": f"Loaded: {self.last_loaded}" if self.last_loaded else ""}

    def _disk(self):
        try:
            p = self.recordings if self.recordings.exists() else Path.home()
            free = shutil.disk_usage(p).free / 1e9
        except OSError:
            return {"level": "ok"}
        level = "bad" if free < DISK_BAD_GB else "warn" if free < DISK_WARN_GB else "ok"
        return {"level": level, "free_gb": round(free, 1),
                "detail": f"{free:.1f} GB free for recordings" + (": Takes and recordings may stop" if level != "ok" else "")}

    @Slot()
    def tick(self):
        now = self._clock()
        on = self._running()
        rig = {"level": "ok" if on else "off", "detail": "" if on else "the rig isn't running"}
        audio, preset, disk = self._audio(now, on), self._preset(now, on), self._disk()
        parts = {"audio": audio, "preset": preset, "disk": disk}
        worst = max(parts.values(), key=lambda p: WORST[p["level"]])
        warning = worst.get("detail", "") if WORST[worst["level"]] >= WORST["warn"] else ""
        state = {**parts, "rig": rig, "warning": warning, "level": worst["level"]}
        if state != self._state:
            self._state = state
            self.changed.emit()
