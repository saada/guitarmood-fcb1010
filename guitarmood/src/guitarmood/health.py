"""The health strip in GuitarMood's footer: is the rig sounding right, at a glance (AGENTS.md
"Measure, then claim": the same evidence, read live), and its log of drops and cuts (drops.py).

- audio:  one persistent `pw-top -b`: each node's dropouts (ERR, cumulative) and how much of the cycle
          it uses (B/Q). Shown: dropouts in the last minute, and the rig's share of the cycle (rig_host.load).
- usb:    the audio interface and the FCB's MIDI on USB (the kernel's journal): red for ten minutes
          after one dropped off, amber after hub trouble.
- preset: every Program Change the rig sends must show up as a "Loaded preset:" line in TONE3000's
          log within PRESET_WAIT s (only those lines are ever read: the folder holds sign-in tokens).
- rig:    is the rig's host running (rigd or Qtractor) (from /proc, no subprocess).
- disk:   free space where Takes and recordings go.

Levels: "ok", "warn", "bad", or "off" (nothing to watch: the rig isn't running).
Every drop, cut and graph change goes to the drop log with its context and likely cause.
"""

import json
import os
import shutil
import subprocess
import threading
import time
from collections import deque
from pathlib import Path

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from . import drops, silence

LOG = Path(os.environ.get("TONE3000_LOG", "~/.config/TONE3000/TONE3000.log")).expanduser()
RECORDINGS = Path(os.environ.get("GUITARMOOD_RECORDINGS", "~/Music/fcb-rig")).expanduser()
PRESET_WAIT = 2.5           # s from a PC to its "Loaded preset:" line
XRUN_WINDOW = 60.0          # s: dropouts are counted over the last minute
XRUN_WARN, XRUN_BAD = 1, 5  # dropouts in the window
LOAD_WARN, LOAD_BAD = 0.70, 0.90  # the rig's share of the cycle (B/Q; rigd: its critical path)
DISK_WARN_GB, DISK_BAD_GB = 5.0, 1.0
USB_RECENT = 600.0          # s a USB cut keeps the USB dot red
JOIN_WINDOW = 5.0           # s: a node that started running this recently is a suspect for a drop
THROTTLE_WINDOW = 5.0       # s: the CPU throttling this recently is a suspect for a drop
SAMPLE_EVERY = 3.0          # s between CPU samples (for a drop's busiest processes)
HISTORY_S = 86400.0         # on first start, the journals' last day
WORST = {"off": 0, "ok": 1, "warn": 2, "bad": 3}


def rig_quantum():
    try:
        from .board import qr
        return int(qr.QUANTUM)
    except Exception:  # noqa: BLE001 - only a hint for the cause line
        return 0


def parse_pwtop(line):
    """One `pw-top -b` row -> {"status", "name", "err", "bq", "quant", "rate", "follower"}, or None.
    Columns: S ID QUANT RATE WAIT BUSY W/Q B/Q ERR [FORMAT...] NAME; a follower's name comes after "+ "
    ("= " for an async one, which the driver doesn't wait for) and it runs in the cycle of the driver row
    above it."""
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
    return {"status": parts[0], "name": parts[-1], "err": err, "bq": bq, "quant": quant, "rate": rate,
            "follower": parts[-2] in ("+", "="), "async": parts[-2] == "="}


def _host():
    from .board import qr
    return qr.rig_host


ROUND_TRIP_EVERY = 10.0     # s between reads of the guitar -> speakers latency (D97)


def round_trip(quantum):
    """Guitar in -> speakers out now, from PipeWire's reported device latency at the rig's ports and
    the rig's measured in-graph lag (rig_host.round_trip, D97): a dict with "ms", or None."""
    from .board import qr
    try:
        whammy = qr.guitars.exp_a(qr.guitars.active()) == "whammy"
    except Exception:  # noqa: BLE001 - only the Boden's whammy stage's 2 ms
        whammy = False
    return qr.rig_host.round_trip(qr.pw_objects(), quantum, whammy=whammy)


def rig_nodes(nodes):
    """The nodes whose dropouts are heard on the rig: Qtractor, the driver its cycle runs in, and the audio
    devices in that cycle. Another app's stream there (the Omarchy bar's peak meter on the Scarlett, our own
    silence watch) counts its own late cycles in ERR, dozens a second, while the rig plays clean (D80)."""
    prefix = _host().NODE_PREFIX
    qt = [r for k, r in nodes.items() if k.startswith(prefix)]
    drivers = {r.get("driver") for r in qt}
    return {k for k, r in nodes.items() if k.startswith(prefix) or k in drivers
            or (k.startswith("alsa_") and (not drivers or r.get("driver") in drivers))}


_found = {}  # (proc, name) -> the pid it was last found at
_missed = {}  # (proc, name) -> when a scan last found nothing
MISS_RESCAN_S = 3.0  # the real /proc, the host not running: scanned again this often, not every second


def _comm(proc, pid):
    try:
        with open(f"{proc}/{pid}/comm", "rb") as f:
            return f.read().strip()
    except OSError:
        return None


def qtractor_running(proc=Path("/proc"), name=None):
    """Is the rig's host (Qtractor, or rigd: rig_host.PROCESS) running? Asked every second: while it runs,
    one file (its pid's comm) answers; only a miss reads every process's, as raw bytes. pathlib over all
    of /proc each second was ~2 % of a core on an idle GuitarMood (D98). With no host running, the real
    /proc is read again every MISS_RESCAN_S: a host that starts shows within 3 s, one that stops at once."""
    name = name or _host().PROCESS
    want, key = name.encode(), (str(proc), name)
    if (pid := _found.get(key)) is not None and _comm(proc, pid) == want:
        return True
    _found.pop(key, None)
    now = time.monotonic()
    if str(proc) == "/proc" and now - _missed.get(key, -1e9) < MISS_RESCAN_S:
        return False
    try:
        entries = os.scandir(proc)
    except OSError:
        return False
    with entries:
        for d in entries:
            if d.name.isdigit() and _comm(proc, d.name) == want:
                _found[key] = d.name
                _missed.pop(key, None)
                return True
    _missed[key] = now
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
    """One persistent `pw-top -b`: each node's latest row, with the driver whose cycle it runs in."""

    def __init__(self, cmd=("pw-top", "-b")):
        super().__init__(daemon=True, name="health-pwtop")
        self.proc = subprocess.Popen(list(cmd), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                                     stdin=subprocess.DEVNULL)
        self.nodes, self.lock = {}, threading.Lock()

    def run(self):
        driver = ""
        for line in self.proc.stdout:
            row = parse_pwtop(line)
            if row:
                if not row["follower"]:
                    driver = row["name"]
                row["driver"] = driver
                with self.lock:
                    self.nodes[row["name"]] = row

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


def when(t, now):
    lt, ln = time.localtime(t), time.localtime(now)
    return time.strftime("%H:%M:%S", lt) if lt[:3] == ln[:3] else time.strftime("%b %-d %H:%M", lt)


def span(s):
    s = max(0, round(s))
    return f"{s} s" if s < 90 else f"{s // 60} min" if s < 5400 else f"{s // 3600} h {s % 3600 // 60} min"


def view(ev, now):
    """A log event as the panel shows it."""
    length = ""
    if ev["kind"] == "cut" and ev.get("back"):
        gone = ev["back"] - ev["t"]
        length = f"back after {span(gone)}" + (" (unplugged?)" if gone > 600 else "")
    elif ev["kind"] == "cut" and now - ev["t"] < 3600:
        length = "not back yet"
    return {"id": ev["id"], "kind": ev["kind"], "when": when(ev["t"], now), "ago": span(now - ev["t"]),
            "title": ev["title"], "count": ev.get("count", 1), "length": length,
            "clues": ev.get("clues") or ([ev["detail"]] if ev.get("detail") else []),
            "parts": ev.get("parts", []), "context": context_line(ev.get("ctx") or {})}


def context_line(ctx):
    bits = []
    if ctx.get("preset"):
        bits.append(ctx["preset"]["name"])
    if ctx.get("load") is not None:
        bits.append(f"{_host().NAME} {ctx['load']} %")
    if ctx.get("quantum"):
        bits.append(f"quantum {ctx['quantum']}")
    if ctx.get("temp") is not None:
        bits.append(f"CPU {ctx['temp']:.0f} °C")
    if ctx.get("top"):
        bits.append("busiest: " + ", ".join(f"{n} {p} %" for n, p in ctx["top"][:3]))
    return " · ".join(bits)


class Health(QObject):
    changed = Signal()
    eventsChanged = Signal()

    def __init__(self, pwtop=PwTop, log=LOG, recordings=RECORDINGS, running=qtractor_running, clock=time.monotonic,
                 wall=time.time, drop_log=None, journals=True, temp=drops.cpu_temp, sampler=None, parent=None,
                 watch=None, throttle=drops.throttle_count):
        super().__init__(parent)
        # the silence watch (D64), while the rig runs: watch(on_silence, excused) -> a thread with stop()
        self._watch_cls = watch if watch is not None else (silence.Watch if silence.enabled() else None)
        self.watch = None
        self.excused = lambda: False  # the app says when a silence is the owner's (the tuner, the volume pedal)
        self._pwtop_cls, self._running, self._clock, self._wall = pwtop, running, clock, wall
        self._temp, self._sampler = temp, sampler if sampler is not None else drops.CpuSampler()
        self._throttle, self.throttle_last, self.throttled_at = throttle, None, None
        self.recordings = Path(recordings)
        self.follower = LogFollower(log)
        self.log = drop_log if drop_log is not None else drops.DropLog()
        self.journals_on, self.journals = journals, []
        self.incoming = deque()       # events from the journal threads, drained on the UI thread
        self.pwtop = None
        self.base_err = {}            # node -> ERR when first seen (pw-top's counts are since the node started)
        self.running_nodes = None     # names pw-top showed running last tick (None: not looked yet)
        self.joins = deque()          # (time, node) that started running
        self.quantum = 0
        self.xruns = deque()          # (time, count) of dropouts seen
        self.expect = None            # (time a PC was sent, its preset name or "")
        self.last_loaded, self.preset_at = "", None
        self.top, self.sampled = [], None
        self.watched, self.hubs = {}, {}
        self.rig_quantum = rig_quantum()
        self._events_dirty = True
        self._state = {"audio": {"level": "off"}, "preset": {"level": "off"}, "rig": {"level": "off"},
                       "usb": {"level": "ok"}, "disk": {"level": "ok"}, "warning": "", "level": "off"}
        self._fixed = None            # GUITARMOOD_HEALTH_STATE's state (start()): the audit's hermetic renders
        self._timer = QTimer(self, interval=1000, timeout=self.tick)
        self.round_trip, self._rt_at, self._rt_busy = None, None, False  # D97: read off the UI thread

    @Property("QVariantMap", notify=changed)
    def state(self):
        return self._state

    @Property("QVariantList", notify=eventsChanged)
    def events(self):
        now = self._wall()
        return [view(e, now) for e in self.log.events[:100]]

    def start(self):
        if fixed := os.environ.get("GUITARMOOD_HEALTH_STATE"):  # tests / the layout audit (D105): a fixed state
            self._fixed = json.loads(Path(fixed).read_text())  # and vitals; no pw-top, journal, USB or /proc reads
            self._state = {**self._state, **{k: v for k, v in self._fixed.items() if k != "vitals"}}
            self.changed.emit()
            return
        if self.journals_on:
            self._watch_usb()
            since = max(self.log.last_t() or 0, self._wall() - HISTORY_S)
            threading.Thread(target=self._history, args=(since,), daemon=True, name="drops-history").start()
            for cmd, classify in ((drops.kernel_cmd(), self._classify_kernel), (drops.pipewire_cmd(), drops.classify_pipewire)):
                j = drops.Journal(cmd, classify, self.incoming.append)
                j.start()
                self.journals.append(j)
        self._timer.start()
        self.tick()

    def _watch_usb(self):
        found = drops.usb_audio_devices()
        if found:  # keep the last layout while the devices are unplugged
            self.watched, self.hubs = found, drops.hub_names(found)

    def _classify_kernel(self, msg):
        return drops.classify_kernel(msg, self.watched, self.hubs)

    def _history(self, since):
        for ev in drops.history(since, self._classify_kernel, drops.classify_pipewire):
            self.incoming.append(ev)

    @Slot()
    def shutdown(self):
        self._timer.stop()
        self._silence_watch(False)
        for j in self.journals:
            j.stop()
        self.journals = []
        if self.pwtop is not None:
            self.pwtop.stop()
            self.pwtop = None

    @Slot()
    def clearEvents(self):
        self.log.clear()
        self._events_dirty = True
        self.tick()

    def vitals(self):
        """What the doctor (doctor_bridge.py) reads beyond `state`: the CPU, the graph, the silence taps' levels,
        the silences of the last two minutes and the interface's USB layout as last seen. Cheap: no subprocess."""
        if self._fixed is not None:  # GUITARMOOD_HEALTH_STATE: nothing live
            return {"temp": None, "top": [], "throttled": False, "quantum": 0, "rig_quantum": self.rig_quantum,
                    "silences": 0, "watched": {}, **self._fixed.get("vitals", {})}
        now, wall = self._clock(), self._wall()
        throttled = self.throttled_at is not None and now - self.throttled_at <= XRUN_WINDOW
        levels = {}
        if self.watch is not None and hasattr(self.watch, "levels"):
            try:
                levels = self.watch.levels()
            except Exception:  # noqa: BLE001 - a meter, never a broken doctor
                levels = {}
        silences = sum(e.get("count", 1) for e in self.log.events[:30]
                       if e["kind"] == "silence" and wall - e.get("last", e["t"]) <= 120)
        return {"temp": self._temp(), "top": list(self.top), "throttled": throttled, "quantum": self.quantum,
                "rig_quantum": self.rig_quantum, "silences": silences, "watched": dict(self.watched), **levels}

    def preset_sent(self, name=""):
        """The rig was sent a Program Change (a preset, by name if known): watch for it loading. The preset
        that's already on isn't watched: a repeat PC needn't log anything."""
        if name:
            self.preset_at = (self._clock(), name)
        if name and name == self.last_loaded:
            return
        self.expect = (self._clock(), name)

    # ---------------------------------------------------------------- the checks
    def _context(self, now, nodes=(), load=None):
        known = self.throttle_last is not None
        throttled = (self.throttled_at is not None and now - self.throttled_at <= THROTTLE_WINDOW) if known else None
        ctx = {"load": load, "quantum": self.quantum or None, "temp": self._temp(), "top": self.top,
               "throttled": throttled,
               "nodes": list(nodes),
               "joined": [(n, round(now - t, 1)) for t, n in self.joins if now - t <= JOIN_WINDOW]}
        if self.preset_at:
            ctx["preset"] = {"name": self.preset_at[1], "ago": round(now - self.preset_at[0], 1)}
        return ctx

    def _record(self, ev, ctx):
        clues = drops.likely_cause(ev, ctx, self.rig_quantum)
        ctx = {k: v for k, v in ctx.items() if v not in (None, [], {})}
        self.log.add({**ev, "t": ev.get("t") or self._wall(), "ctx": ctx, "clues": clues})
        self._events_dirty = True

    def _silence_watch(self, on):
        if on and self.watch is None and self._watch_cls is not None:
            self.watch = self._watch_cls(self.incoming.append, lambda: self.excused())
            self.watch.start()
        elif not on and self.watch is not None:
            self.watch.stop()
            self.watch = None

    def _audio(self, now, on):
        self._silence_watch(on)
        if not on:
            if self.pwtop is not None:  # the rig went down: stop watching until it's back
                self.pwtop.stop()
                self.pwtop, self.base_err, self.running_nodes, self.quantum = None, {}, None, 0
            return {"level": "off"}
        if self.pwtop is None or not self.pwtop.alive():
            try:
                self.pwtop = self._pwtop_cls()
                self.pwtop.start()
            except OSError:
                self.pwtop = None
                return {"level": "off", "detail": "pw-top isn't installed"}
        nodes = self.pwtop.snapshot()
        if self.sampled is None or now - self.sampled >= SAMPLE_EVERY:
            self.top, self.sampled = self._sampler.sample(now), now
        self._sample_throttle(now)
        # dropouts: the biggest rise on the rig's nodes (a driver and its followers count the same xrun)
        rises, ours = {}, rig_nodes(nodes)
        for name, row in nodes.items():
            base = self.base_err.setdefault(name, row["err"])
            if row["err"] > base and name in ours:
                rises[name] = row["err"] - base
            self.base_err[name] = row["err"]  # also after a restart (lower)
        new = max(rises.values(), default=0)
        # the graph: who started running, and the quantum Qtractor's cycle runs at
        running = {n for n, r in nodes.items() if r["status"] == "R"}
        if self.running_nodes is not None:
            for n in sorted(running - self.running_nodes):
                self.joins.append((now, n))
        if nodes:  # pw-top's first table can be late: what's running then is the baseline, not joins
            self.running_nodes = running
        while self.joins and now - self.joins[0][0] > JOIN_WINDOW:
            self.joins.popleft()
        host = _host()
        qt = [r for k, r in nodes.items() if k.startswith(host.NODE_PREFIX)]
        load = host.load(nodes)  # Qtractor's node, or rigd's critical path (front + slowest instance + bus)
        drv = nodes.get(qt[0]["driver"]) if qt else None
        quant = (drv or {}).get("quant") or next((r["quant"] for r in qt if r["quant"]), 0)
        rate = (drv or {}).get("rate") or next((r["rate"] for r in qt if r["rate"]), 0)
        load_pct = round(load * 100) if load is not None else None
        if quant and self.rig_quantum and quant != self.quantum and quant != self.rig_quantum:
            self.quantum = quant
            self._record({"kind": "graph", "key": "quantum", "title": f"The audio graph's quantum changed to {quant}",
                          "detail": f"the rig runs at {self.rig_quantum}"}, self._context(now, load=load_pct))
        self.quantum = quant or self.quantum
        if new:
            self.xruns.append((now, new))
            self._record({"kind": "drop", "key": "xrun", "count": new,
                          "title": f"{new} dropout{'s' if new != 1 else ''}" + (f" on {', '.join(sorted(rises)[:2])}" if rises else "")},
                         self._context(now, sorted(rises, key=lambda n: -rises[n]), load_pct))
        while self.xruns and now - self.xruns[0][0] > XRUN_WINDOW:
            self.xruns.popleft()
        recent = sum(n for _, n in self.xruns)
        level = "bad" if recent >= XRUN_BAD or (load or 0) >= LOAD_BAD else \
                "warn" if recent >= XRUN_WARN or (load or 0) >= LOAD_WARN else "ok"
        detail = (f"{recent} dropout{'s' if recent != 1 else ''} in the last minute"
                  + (f", {host.NAME} at {load_pct} % of each {quant}-frame cycle" if load is not None and quant else ""))
        self._read_round_trip(now, quant or self.rig_quantum)
        return {"level": level, "xruns": recent, "load": load_pct, "quantum": quant, "rate": rate, "detail": detail,
                "roundTrip": self.round_trip}

    def _read_round_trip(self, now, quantum):
        """Guitar in -> speakers out (round_trip), every ROUND_TRIP_EVERY s in a thread: pw-dump takes ~40 ms."""
        if self._rt_busy or (self._rt_at is not None and now - self._rt_at < ROUND_TRIP_EVERY):
            return
        self._rt_busy, self._rt_at = True, now

        def read():
            try:
                self.round_trip = round_trip(quantum)
            except Exception:  # noqa: BLE001 - a hint on the strip, never a broken tick
                self.round_trip = None
            self._rt_busy = False
        threading.Thread(target=read, daemon=True, name="round-trip").start()

    def _sample_throttle(self, now):
        n = self._throttle()
        if n is not None and self.throttle_last is not None and n > self.throttle_last:
            self.throttled_at = now
        self.throttle_last = n

    def _usb(self):
        now = self._wall()
        for ev in self.log.events[:20]:
            if ev["kind"] not in ("cut", "usb") or now - ev.get("last", ev["t"]) > USB_RECENT:
                continue
            ago = span(now - ev["t"])
            if ev["kind"] == "cut":
                back = f", back after {span(ev['back'] - ev['t'])}" if ev.get("back") else ""
                return {"level": "bad", "detail": f"{ev['title']} {ago} ago{back}"}
            return {"level": "warn", "detail": f"{ev['title']} ({ago} ago)"}
        return {"level": "ok", "detail": " and ".join(sorted(set(self.watched.values()))) + " on USB" if self.watched else ""}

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
        while self.incoming:  # the journals' events, with the context of now (a live cut) or none (history)
            ev = self.incoming.popleft()
            live = self._wall() - ev["t"] < 10
            if ev["kind"] in ("cut", "back") and live:
                self._watch_usb()
            if ev["kind"] == "back":
                if self.log.add(ev) is not None:
                    self._events_dirty = True
                continue
            self._record(ev, self._context(now) if live and on else {})
        rig = {"level": "ok" if on else "off", "detail": "" if on else "the rig isn't running"}
        audio, preset, disk = self._audio(now, on), self._preset(now, on), self._disk()
        usb = self._usb()
        parts = {"audio": audio, "usb": usb, "preset": preset, "disk": disk}
        worst = max(parts.values(), key=lambda p: WORST[p["level"]])
        warning = worst.get("detail", "") if WORST[worst["level"]] >= WORST["warn"] else ""
        today = sum(1 for e in self.log.events if self._wall() - e["t"] < 86400 and e["kind"] != "graph")
        state = {**parts, "rig": rig, "warning": warning, "level": worst["level"], "logged": today,
                 "latency_ms": (audio.get("roundTrip") or {}).get("ms")}  # guitar -> speakers (D97), the footer's chip
        if self._events_dirty:
            self._events_dirty = False
            self.eventsChanged.emit()
        if state != self._state:
            self._state = state
            self.changed.emit()
