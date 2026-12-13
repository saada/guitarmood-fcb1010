"""Drops and cuts: what went wrong with the sound, when, and the likely cause (the health strip's log).

- drop: a dropout (xrun): pw-top's ERR rose on a node. Heard as a click or a crackle.
- cut:  the audio interface went away: the kernel saw it (or a hub above it) leave USB, or PipeWire
        lost the ALSA device. Heard as silence until it's back.
- usb:  trouble on the audio interface's USB hubs that didn't (yet) cut: a reset, a device on the same
        hub failing to connect.
- graph: the audio graph changed under the rig: its quantum isn't the rig's (an OBS PulseAudio capture
        did that and distorted everything: memory of 2026-11-29), or a node joined just before a drop.

Everything here is passive: journal lines, sysfs, /proc and pw-top's table. No audio node is added.
Each event carries its context (the preset, Qtractor's load, the quantum, the CPU temperature, the
busiest processes, what joined the graph) and a likely cause from it. The log persists in
~/.local/state/guitarmood/drops.jsonl.
"""

import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path

LOG = Path(os.environ.get("GUITARMOOD_DROPS", "~/.local/state/guitarmood/drops.jsonl")).expanduser()
MERGE_S = 20.0      # the same thing again within this long is one event, counted
INCIDENT_S = 6.0    # USB and device trouble this close together is one incident (a hub takes its devices with it)
KEEP = 300          # events kept in view
HOT_C = 90.0        # CPU package temperature worth naming; this laptop throttles at ~100 °C (experiments D48)
BUSY_PCT = 50.0     # a process using this much CPU is worth naming
OURS = {"qtractor", "pipewire", "pipewire-pulse", "wireplumber", "TONE3000", "guitarmood", "python3", "pw-top"}

USB_LINE = re.compile(r"^usb (\d+-[\d.]+): (.*)$")
ENUM_FAIL = re.compile(r"device descriptor read|device not accepting address|unable to enumerate|can't set config|"
                       r"Cannot enable|cannot reset|not running at top speed")
PW_GONE = re.compile(r"spa\.alsa: (hw:[^:\s]+).*(No such device|No such file or directory)")
PW_XRUN = re.compile(r"(xrun|under-?run|over-?run)", re.I)


# ---------------------------------------------------------------- the USB layout
def usb_audio_devices(sys_root=Path("/sys")):
    """USB sound cards that aren't cameras -> {port: name}, e.g. {"3-1.1.4.1.2": "Scarlett 2i2 USB"}.
    A camera's microphone (it has a video interface) isn't the rig."""
    out = {}
    for card in sorted((Path(sys_root) / "class/sound").glob("card*")):
        try:
            iface = (card / "device").resolve()
        except OSError:
            continue
        dev = iface.parent
        if not USB_PORT.match(dev.name):
            continue
        if any((i / "bInterfaceClass").is_file() and (i / "bInterfaceClass").read_text().strip() == "0e"
               for i in dev.glob(dev.name + ":*")):
            continue  # a webcam
        out[dev.name] = _read(dev / "product") or dev.name
    return out


USB_PORT = re.compile(r"^\d+-[\d.]+$")


def hub_names(ports, sys_root=Path("/sys")):
    """Every hub above the watched ports -> its name (from sysfs while it's connected)."""
    out = {}
    for port in ports:
        for up in ancestors(port):
            out[up] = _read(Path(sys_root) / "bus/usb/devices" / up / "product") or "USB hub"
    return out


def ancestors(port):
    """"3-1.1.4.1.2" -> ["3-1.1.4.1", "3-1.1.4", "3-1.1", "3-1"] (nearest first)."""
    bus, path = port.split("-", 1)
    parts = path.split(".")
    return [f"{bus}-{'.'.join(parts[:i])}" for i in range(len(parts) - 1, 0, -1)]


def _read(p):
    try:
        return Path(p).read_text().strip()
    except OSError:
        return ""


# ---------------------------------------------------------------- journal lines -> events
def classify_kernel(msg, watched, hubs):
    """A kernel line -> an event (kind, title, detail, key) or None. watched: {port: name}; hubs: {port: name}."""
    m = USB_LINE.match(msg.strip())
    if not m:
        return None
    port, rest = m.groups()
    if port in watched:
        name = watched[port]
        if rest.startswith("USB disconnect"):
            return {"kind": "cut", "title": f"{name} dropped off USB", "detail": f"port {port}",
                    "key": f"gone:{port}", "rank": 50, "ports": [port]}
        if "reset" in rest:
            return {"kind": "usb", "title": f"{name} was reset on USB", "detail": rest, "key": f"reset:{port}",
                    "rank": 30, "ports": [port]}
        if rest.startswith("new ") and "USB device" in rest:
            return {"kind": "back", "title": f"{name} is back on USB", "detail": f"port {port}", "key": f"back:{port}",
                    "rank": 0, "ports": [port]}
        if ENUM_FAIL.search(rest):
            return {"kind": "usb", "title": f"{name} is failing to connect", "detail": rest, "key": f"enum:{port}",
                    "rank": 35, "ports": [port]}
        return None
    below = [n for p, n in watched.items() if port in ancestors(p)]
    if port in hubs and below:
        who = " and ".join(sorted(set(below)))
        ports = [p for p in watched if port in ancestors(p)]
        if rest.startswith("USB disconnect"):  # the higher the hub, the likelier it's the root of the cascade
            return {"kind": "cut", "title": f"{who} dropped off USB with their hub",
                    "detail": f"{hubs[port]} at {port} disconnected", "key": f"hub:{port}",
                    "rank": 100 - port.count("."), "ports": ports}
        if "reset" in rest:
            return {"kind": "usb", "title": f"The USB hub above {who} was reset",
                    "detail": f"{hubs[port]} at {port}: {rest}", "key": f"hubreset:{port}", "rank": 31, "ports": ports}
        return None
    parent = port.rsplit(".", 1)[0] if "." in port.split("-", 1)[1] else None
    if parent and parent in hubs and ENUM_FAIL.search(rest):
        mates = sorted({n for p, n in watched.items() if parent in ancestors(p)})
        return {"kind": "usb", "title": f"A device on {' and '.join(mates)}'s hub keeps failing to connect",
                "detail": f"port {port}: {rest} (a bad cable or device there can upset the whole hub)",
                "key": f"mate:{port}", "rank": 10, "ports": []}
    return None


def classify_pipewire(msg):
    m = PW_GONE.search(msg)
    if m:
        return {"kind": "cut", "title": f"PipeWire lost the audio device ({m.group(1)})", "detail": msg.strip()[:160],
                "key": f"pwgone:{m.group(1)}", "rank": 40, "ports": []}
    if "spa.alsa" in msg and PW_XRUN.search(msg):
        return {"kind": "drop", "title": "PipeWire reported an ALSA xrun", "detail": msg.strip()[:160], "key": "pwxrun"}
    return None


def journal_entry(line):
    """One `journalctl -o json` line -> (epoch seconds, message) or None."""
    try:
        d = json.loads(line)
    except ValueError:
        return None
    msg = d.get("MESSAGE")
    if isinstance(msg, list):  # non-UTF-8 messages come as byte arrays
        msg = bytes(msg).decode("utf-8", "replace")
    if not isinstance(msg, str):
        return None
    try:
        t = int(d.get("__REALTIME_TIMESTAMP", 0)) / 1e6
    except (TypeError, ValueError):
        t = time.time()
    return t, msg


class Journal(threading.Thread):
    """`journalctl -f -o json` for the kernel and for PipeWire; classified events go to sink(event)."""

    def __init__(self, cmd, classify, sink):
        super().__init__(daemon=True, name="drops-journal")
        self.cmd, self.classify, self.sink = cmd, classify, sink
        self.proc = None

    def run(self):
        try:
            self.proc = subprocess.Popen(self.cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                         stdin=subprocess.DEVNULL, text=True)
        except OSError:
            return
        for line in self.proc.stdout:
            if (e := journal_entry(line)) and (ev := self.classify(e[1])):
                self.sink({**ev, "t": e[0]})

    def stop(self):
        p = self.proc
        if p is not None and p.poll() is None:
            p.terminate()
            try:
                p.wait(2)
            except subprocess.TimeoutExpired:
                p.kill()


def kernel_cmd(since=None):  # _TRANSPORT=kernel, not -k: -k is this boot only
    return ["journalctl", "_TRANSPORT=kernel", "-o", "json", "--no-pager"] + (["--since", f"@{int(since)}"] if since else ["-f", "-n", "0"])


def pipewire_cmd(since=None):
    return (["journalctl", "--user", "-u", "pipewire", "-u", "wireplumber", "-o", "json", "--no-pager"]
            + (["--since", f"@{int(since)}"] if since else ["-f", "-n", "0"]))


def history(since, classify_k, classify_p, run=subprocess.run):
    """Events the journals hold since an epoch time (what happened while GuitarMood wasn't watching)."""
    out = []
    for cmd, classify in ((kernel_cmd(since), classify_k), (pipewire_cmd(since), classify_p)):
        try:
            text = run(cmd, capture_output=True, text=True, timeout=15).stdout
        except (OSError, subprocess.TimeoutExpired):
            continue
        for line in text.splitlines():  # --since is whole seconds: what the log already has is skipped here
            if (e := journal_entry(line)) and e[0] > since and (ev := classify(e[1])):
                out.append({**ev, "t": e[0]})
    return sorted(out, key=lambda e: e["t"])


# ---------------------------------------------------------------- context
def cpu_temp(sys_root=Path("/sys")):
    """The CPU package's temperature (°C), or the hottest zone, or None."""
    temps = {}
    for z in (Path(sys_root) / "class/thermal").glob("thermal_zone*"):
        try:
            temps[_read(z / "type")] = int(_read(z / "temp")) / 1000
        except ValueError:
            continue
    if "x86_pkg_temp" in temps:
        return round(temps["x86_pkg_temp"], 1)
    return round(max(temps.values()), 1) if temps else None


def throttle_count(sys_root=Path("/sys")):
    """How many times the CPU has throttled for heat since boot (the kernel's package and core counters,
    summed over the CPUs), or None where the kernel doesn't count it (not Intel, a VM)."""
    total, seen = 0, False
    for f in (Path(sys_root) / "devices/system/cpu").glob("cpu[0-9]*/thermal_throttle/*_throttle_count"):
        try:
            total += int(f.read_text())
            seen = True
        except (OSError, ValueError):
            continue
    return total if seen else None


class CpuSampler:
    """Per-process CPU % from /proc between two calls (cheap: one read of each stat)."""

    def __init__(self, proc=Path("/proc")):
        self.proc, self.last, self.at = Path(proc), {}, None
        self.hz = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100

    def sample(self, now=None):
        now = time.monotonic() if now is None else now
        cur = {}
        for d in self.proc.iterdir():
            if not d.name.isdigit():
                continue
            try:
                raw = (d / "stat").read_text()
            except OSError:
                continue
            r = raw.rfind(")")
            name = raw[raw.find("(") + 1:r]
            f = raw[r + 2:].split()
            try:
                cur[d.name] = (name, int(f[11]) + int(f[12]))
            except (IndexError, ValueError):
                continue
        top = []
        if self.at is not None and now > self.at:
            span = (now - self.at) * self.hz
            for pid, (name, ticks) in cur.items():
                if pid in self.last and self.last[pid][0] == name:
                    pct = 100.0 * (ticks - self.last[pid][1]) / span
                    if pct >= 1:
                        top.append((name, round(pct)))
        self.last, self.at = cur, now
        return sorted(top, key=lambda x: -x[1])[:5]


def likely_cause(ev, ctx, rig_quantum):
    """The clues behind an event, most likely first."""
    clues = []
    if ev["kind"] in ("cut", "usb"):
        return [ev.get("detail", "")] if ev.get("detail") else []
    q = ctx.get("quantum")
    if q and rig_quantum and q != rig_quantum:
        clues.append(f"the audio graph runs at quantum {q}, not the rig's {rig_quantum}: something changed it "
                     "(an OBS PulseAudio capture did that once)")
    for name, ago in ctx.get("joined", []):
        clues.append(f"{name} joined the audio graph {ago:.1f} s before")
    if (p := ctx.get("preset")) and p.get("ago") is not None and p["ago"] <= 2.0:
        clues.append(f"a preset was loading ({p['name']}, {p['ago']:.1f} s before)")
    if (load := ctx.get("load")) is not None and load >= 70:
        clues.append(f"Qtractor was near its deadline ({load} % of each cycle)")
    t = ctx.get("temp")
    if ctx.get("throttled"):  # the kernel counted it: a fact, not a guess from the temperature
        clues.append("the CPU throttled for heat" + (f" ({t:.0f} °C)" if t is not None else ""))
    elif ctx.get("throttled") is None and t is not None and t >= HOT_C:  # no counter to ask
        clues.append(f"the CPU was hot ({t:.0f} °C) and may have throttled")
    busy = [(n, p) for n, p in ctx.get("top", []) if p >= BUSY_PCT and n not in OURS]
    if busy:
        clues.append(", ".join(f"{n} at {p} % CPU" for n, p in busy[:2]))
    if not clues and ev["kind"] == "drop":
        nodes = ctx.get("nodes") or []
        clues.append("no clear cause" + (f": dropouts on {', '.join(nodes[:3])}" if nodes else ""))
    if not clues and ev["kind"] == "silence":
        clues.append("no clear cause: the guitar came in, the rig's output didn't (a plugin, a bypass, a level?)")
    return clues


# ---------------------------------------------------------------- the log
class DropLog:
    """Events newest first, merged when they repeat, kept in a JSON-lines file (a merge re-writes the line's
    id; loading keeps each id's last line)."""

    def __init__(self, path=None):  # None: GUITARMOOD_DROPS as it is now (tests set it after import)
        self.path = Path(path) if path else Path(os.environ.get("GUITARMOOD_DROPS", str(LOG))).expanduser()
        self.events = []  # newest first
        self.lock = threading.Lock()
        self._load()

    def _load(self):
        try:
            lines = self.path.read_text().splitlines()
        except OSError:
            return
        by_id = {}
        for line in lines:
            try:
                ev = json.loads(line)
                by_id[ev["id"]] = ev
            except (ValueError, KeyError, TypeError):
                continue
        self.events = sorted(by_id.values(), key=lambda e: -e["t"])[:KEEP]
        if len(lines) > 4 * KEEP:  # compact
            self._rewrite()

    def _rewrite(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text("".join(json.dumps(e) + "\n" for e in reversed(self.events)))
            tmp.replace(self.path)
        except OSError:
            pass

    def _write(self, ev):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a") as f:
                f.write(json.dumps(ev) + "\n")
        except OSError:
            pass

    def last_t(self):
        """The newest journal line the log already holds (an incident's last part)."""
        return max((e.get("last", e["t"]) for e in self.events), default=None)

    def add(self, ev):
        """-> the event as stored, or None if it only closed nothing.
        - "back" (a device reconnected) closes the newest open cut it was part of: that cut gets its length.
        - USB/device trouble within INCIDENT_S of an incident joins it; the highest rank (the topmost hub
          that dropped) is its headline, the rest are its parts.
        - the same key again within MERGE_S adds to the count."""
        with self.lock:
            if ev["kind"] == "back":
                for old in self.events[:50]:
                    if old["kind"] == "cut" and not old.get("back") and ev["t"] >= old["t"] \
                            and set(ev.get("ports", [])) & set(old.get("ports", [])):
                        old["back"] = ev["t"]
                        self._write(old)
                        return old
                return None
            if ev["kind"] in ("cut", "usb"):
                for old in self.events[:10]:
                    if old["kind"] in ("cut", "usb") and 0 <= ev["t"] - old.get("last", old["t"]) <= INCIDENT_S:
                        if abs(ev["t"] - old["t"]) < 1e-3 and ev.get("key") == old.get("key"):
                            return old  # the same journal line seen twice (history and the live follower)
                        part = ev["title"] + (f" ({ev['key'][5:]})" if ev["key"].startswith("mate") else "")  # its port
                        if ev.get("key") == old.get("key") or part in old.get("parts", []):
                            old["count"] = old.get("count", 1) + 1
                        elif ev.get("rank", 0) > old.get("rank", 0):
                            old.setdefault("parts", []).insert(0, old["title"])
                            old.update(title=ev["title"], detail=ev.get("detail", ""), key=ev["key"], rank=ev["rank"])
                        elif ev["title"] != old["title"]:
                            old.setdefault("parts", []).append(part)
                        if ev["kind"] == "cut":
                            old["kind"] = "cut"
                        old["ports"] = sorted(set(old.get("ports", [])) | set(ev.get("ports", [])))
                        old["last"] = ev["t"]
                        self._write(old)
                        return old
            for old in self.events[:20]:
                if old.get("key") == ev.get("key") and 0 <= ev["t"] - old.get("last", old["t"]) <= MERGE_S:
                    old["count"] = old.get("count", 1) + ev.get("count", 1)
                    old["last"] = ev["t"]
                    if ev.get("clues") and not old.get("clues"):
                        old["clues"] = ev["clues"]
                    self._write(old)
                    return old
                if old.get("key") == ev.get("key") and abs(ev["t"] - old["t"]) < 1e-3:
                    return old  # the same journal line seen twice (history and the live follower)
            ev = {"id": f"{ev['t']:.3f}-{ev.get('key', ev['kind'])}", "count": 1, "last": ev["t"], **ev}
            self.events.insert(0, ev)
            del self.events[KEEP:]
            self._write(ev)
            return ev

    def clear(self):
        with self.lock:
            self.events = []
            try:
                if self.path.exists():
                    self.path.replace(self.path.with_suffix(".old.jsonl"))
            except OSError:
                pass
