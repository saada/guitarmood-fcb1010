# /// script
# requires-python = ">=3.10"
# ///
"""Practice: the FCB's Shorts bank loops this week's Section of a song in the headphones, slowed
down with its pitch unchanged, and records nothing (the Shorts plan in ~/Projects/shorts, experiments D54).

How the owner uses it: pick any preset in any bank, then go to bank 9 (SHORTS_BANK). Only the
bottom row changes; the preset stays loaded, SW6-10 keep the top row of the bank that preset came
from (fcb_router.Translator), and both expression pedals keep their jobs.

  SW1  Practice on/off: loop the Section from its Cue Point to its end, at the Speed it was left at
       (a new Section starts at 50 %)
  SW2  Speed -5 %   SW3  Speed +5 %   (50-100 %)
  SW4  Record a Take / SW5 discard: not built yet (Takes are the next step of the Shorts plan)

The Section is a small JSON file, ~/Music/fcb-rig/shorts/section.json (SHORTS_SECTION overrides):
{"name": "As I Am solo", "record": "/abs/path/song.flac", "cue": 321.0, "end": 368.0}
`cue` is where every pass starts (a couple of bars before the part, so there's a run-in) and `end`
where it loops back. The Shorts pipeline writes it; by hand: `uv run practice.py section FILE CUE END`.

The player is mpv on the JACK graph, beside Qtractor and at its quantum, wired to the interface
Qtractor plays through: it never passes through the rig. Rubber Band does the time-stretch (D54:
a 440 Hz tone stays 440.0 Hz at 50 %). The Record is levelled to LEVEL_LUFS over the Section, so a
loud master sits under the rig's -14/-15 LUFS presets, never above a -1 dBFS peak.

  uv run practice.py section FILE CUE END [NAME]   set the Section (CUE/END: seconds or m:ss)
  uv run practice.py show                          print the Section and its Speed
"""

import json
import os
import queue
import re
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

SHORTS_BANK = 9
SWITCHES = {1: "practice", 2: "slower", 3: "faster", 4: "record", 5: "discard"}
SECTION = Path(os.environ.get("SHORTS_SECTION", "~/Music/fcb-rig/shorts/section.json")).expanduser()
SPEED_MIN, SPEED_MAX, SPEED_STEP, SPEED_START = 0.50, 1.00, 0.05, 0.50
LEVEL_LUFS = -16.0  # the Record in the headphones: 1-2 LU under the rig's levelled presets (D22)
PEAK_CEILING_DB = -1.0


class SectionError(Exception):
    pass


def seconds(text):
    """'321.5', '5:21' or '5:21.5' -> seconds."""
    parts = str(text).split(":")
    if len(parts) > 2 or not all(re.fullmatch(r"\d+(\.\d+)?", p) for p in parts):
        raise SectionError(f"not a time: {text!r} (use seconds or m:ss)")
    return float(parts[0]) * 60 + float(parts[1]) if len(parts) == 2 else float(parts[0])


def load_section(path=None):
    path = Path(path or SECTION)
    try:
        s = json.loads(path.read_text())
    except FileNotFoundError:
        raise SectionError(f"no Section yet ({path})") from None
    except (OSError, ValueError) as e:
        raise SectionError(f"can't read {path}: {e}") from None
    try:
        out = {"name": str(s.get("name") or Path(s["record"]).stem), "record": str(s["record"]),
               "cue": seconds(s["cue"]), "end": seconds(s["end"])}
    except KeyError as e:
        raise SectionError(f"{path} has no {e.args[0]!r}") from None
    if not Path(out["record"]).is_file():
        raise SectionError(f"the Record isn't there: {out['record']}")
    if not 0 <= out["cue"] < out["end"]:
        raise SectionError(f"the cue ({out['cue']} s) must come before the end ({out['end']} s)")
    return out


def section_key(s):
    return f"{s['record']}|{s['cue']:.3f}|{s['end']:.3f}"


def clamp_speed(x):
    return round(min(SPEED_MAX, max(SPEED_MIN, x)), 2)


def pct(speed):
    return f"{round(speed * 100)} %"


def measure(record, cue, end):
    """-> (integrated LUFS, true peak dBFS) of the Section (ffmpeg's ebur128)."""
    out = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-ss", str(cue), "-to", str(end), "-i", str(record),
                          "-af", "ebur128=peak=true:framelog=quiet", "-f", "null", "-"],
                         capture_output=True, text=True, timeout=120).stderr
    i = re.findall(r"I:\s+(-?[\d.]+|-inf) LUFS", out)
    p = re.findall(r"Peak:\s+(-?[\d.]+|-inf) dBFS", out)
    if not i or not p or "inf" in (i[-1] + p[-1]):
        raise SectionError("couldn't measure the Record's loudness (silent, or not audio?)")
    return float(i[-1]), float(p[-1])


def gain_for(lufs, peak):
    """dB that brings the Section to LEVEL_LUFS without its true peak passing PEAK_CEILING_DB."""
    return round(min(LEVEL_LUFS - lufs, PEAK_CEILING_DB - peak), 1)


def jack_ao():
    """mpv's output: the JACK graph at the rig's quantum, into the interface the rig plays through."""
    import qtractor_rig
    return (["--ao=jack", "--jack-name=Practice", f"--jack-port={re.escape(qtractor_rig.OUTPUT)}", "--jack-autostart=no"],
            {"PIPEWIRE_QUANTUM": f"{qtractor_rig.QUANTUM}/48000"})


class Mpv:
    """One looping player. `ao`: (mpv args, extra env); tests pass a silent one."""

    def __init__(self, record, cue, end, speed, gain_db, ao=None, sock=None):
        args, env = ao if ao is not None else jack_ao()
        runtime = Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp")
        self.sock = Path(sock or runtime / f"fcb-practice-{os.getpid()}.sock")
        self.sock.unlink(missing_ok=True)
        self.proc = subprocess.Popen(
            ["mpv", "--no-config", "--no-video", "--no-terminal", "--idle=no", f"--input-ipc-server={self.sock}",
             f"--start={cue}", f"--ab-loop-a={cue}", f"--ab-loop-b={end}", "--ab-loop-count=inf",
             f"--speed={speed}", f"--af=rubberband,lavfi=[volume={gain_db}dB]", *args, str(record)],
            env={**os.environ, **env}, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        self._conn = None
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and self.proc.poll() is None:
            try:
                s = socket.socket(socket.AF_UNIX)
                s.connect(str(self.sock))
                self._conn = s.makefile("rwb")
                return
            except OSError:
                time.sleep(0.02)
        err = self.proc.stderr.read().decode(errors="replace").strip().splitlines() if self.proc.poll() is not None else []
        self.close()
        raise RuntimeError(f"mpv didn't start{': ' + err[-1] if err else ''}")

    def command(self, *cmd):
        self._conn.write((json.dumps({"command": list(cmd)}) + "\n").encode())
        self._conn.flush()
        while True:
            line = self._conn.readline()
            if not line:
                raise RuntimeError("mpv went away")
            reply = json.loads(line)
            if "event" not in reply:
                if reply.get("error") != "success":
                    raise RuntimeError(f"mpv: {reply.get('error')}")
                return reply.get("data")

    def set_speed(self, speed):
        self.command("set_property", "speed", speed)

    def alive(self):
        return self.proc.poll() is None

    def close(self):
        try:
            if self._conn and self.alive():
                self.command("quit")
        except (OSError, RuntimeError, ValueError):
            pass
        try:
            self.proc.wait(2)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait(2)
        self.sock.unlink(missing_ok=True)


class Practice:
    """The Shorts bank's bottom row. press() decides and answers at once (it runs on the router's
    thread); measuring the Record, starting mpv and talking to it happen on a worker thread, in order.
    `notify(text)` reports what the worker found (a missing Record, mpv failing)."""

    def __init__(self, section=None, notify=None, player=Mpv, ao=None):
        self.section_path = Path(section or SECTION)
        self.state_path = self.section_path.with_name("practice-state.json")
        self.notify = notify or (lambda text: None)
        self.player_cls, self.ao = player, ao
        self.player = self.section = None
        self.on = False
        self.speed = SPEED_START
        self._lock = threading.Lock()
        self._jobs = queue.Queue()
        self._worker = threading.Thread(target=self._work, daemon=True, name="practice")
        self._worker.start()

    # ---- the switches (router thread: no waiting here)
    def press(self, action):
        if action == "practice":
            return self._toggle()
        if action in ("slower", "faster"):
            return self._nudge(-SPEED_STEP if action == "slower" else SPEED_STEP)
        return "Takes aren't built yet: SW4 and SW5 do nothing for now"

    def _toggle(self):
        if self.on:
            self.on = False
            self._jobs.put((self._stop,))
            return "Practice off"
        try:
            self.section = load_section(self.section_path)
        except SectionError as e:
            return f"Practice: {e}"
        self.speed = self._saved().get(section_key(self.section), SPEED_START)
        self.on = True
        self._jobs.put((self._start, dict(self.section), self.speed))
        return f"Practice {pct(self.speed)} · {self.section['name']}"

    def _nudge(self, step):
        if not self.on:
            return "Practice is off: SW1 starts it"
        new = clamp_speed(self.speed + step)
        if new == self.speed:
            return f"Practice {pct(new)} · {'full speed' if step > 0 else 'the slowest'}"
        self.speed = new
        self._jobs.put((self._set_speed, new))
        self._remember("speeds", section_key(self.section), new)
        return f"Practice {pct(new)} · {self.section['name']}"

    def close(self):
        self.on = False
        self._jobs.put((self._stop,))
        self._jobs.put(None)
        self._worker.join(5)

    # ---- per-Section memory: {"speeds": {key: speed}, "gains": {key: dB}} (both threads write it)
    def _state(self):
        try:
            return json.loads(self.state_path.read_text())
        except (OSError, ValueError):
            return {}

    def _saved(self):
        return self._state().get("speeds", {})

    def _remember(self, kind, key, value):
        with self._lock:
            state = self._state()
            state.setdefault(kind, {})[key] = value
            try:
                self.state_path.parent.mkdir(parents=True, exist_ok=True)
                tmp = self.state_path.with_suffix(".tmp")
                tmp.write_text(json.dumps(state, indent=1))
                tmp.replace(self.state_path)
            except OSError as e:
                self.notify(f"Practice: couldn't save the {kind[:-1]} ({e})")

    # ---- the worker
    def _work(self):
        while (job := self._jobs.get()) is not None:
            try:
                job[0](*job[1:])
            except Exception as e:  # noqa: BLE001 - report it, keep the worker alive
                self.on = self.on and self.player is not None
                self.notify(f"Practice: {e}")

    def _gain(self, s):
        key = section_key(s)
        gain = self._state().get("gains", {}).get(key)
        if gain is None:
            gain = gain_for(*measure(s["record"], s["cue"], s["end"]))
            self._remember("gains", key, gain)
        return gain

    def _start(self, s, speed):
        self._stop()
        if not self.on:  # switched off again while this was queued
            return
        gain = self._gain(s)
        self.player = self.player_cls(s["record"], s["cue"], s["end"], speed, gain, ao=self.ao)
        if not self.on:
            self._stop()

    def _set_speed(self, speed):
        if self.player is not None and self.player.alive():
            self.player.set_speed(speed)

    def _stop(self):
        if self.player is not None:
            self.player.close()
            self.player = None


def main():
    args = sys.argv[1:]
    if args[:1] == ["section"] and len(args) in (4, 5):
        record = Path(args[1]).expanduser().resolve()
        s = {"name": args[4] if len(args) == 5 else record.stem, "record": str(record),
             "cue": seconds(args[2]), "end": seconds(args[3])}
        SECTION.parent.mkdir(parents=True, exist_ok=True)
        SECTION.write_text(json.dumps(s, indent=1) + "\n")
        load_section()  # validate what was written
        print(f"Section: {s['name']}, {s['cue']:.1f}-{s['end']:.1f} s of {record.name} -> {SECTION}")
    elif args[:1] == ["show"]:
        s = load_section()
        p = Practice(player=None)
        speed = p._saved().get(section_key(s), SPEED_START)
        p.close()
        print(f"{s['name']}: {s['cue']:.1f}-{s['end']:.1f} s of {s['record']} · Speed {pct(speed)}")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    try:
        main()
    except SectionError as e:
        sys.exit(f"practice: {e}")
