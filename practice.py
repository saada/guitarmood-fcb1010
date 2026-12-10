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
  SW4  Record a Take: the song from the Cue Point at full speed into the headphones, the rig's
       Rig Print + DI + Record Print (qtractor_rig) and every Angle (angles.py), until the
       Section's end. Then SW4 keeps it, SW5 discards it; during the Take, SW4 = stop + keep,
       SW5 = stop + discard. Takes live in ~/Music/fcb-rig/shorts/takes/<section>/<time>/ with a
       take.json; `keeper` points at the Section's last kept one (experiments D55).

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
import shutil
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


def link_record_print(timeout=3.0):
    """Wire the player's JACK ports into Qtractor's "Record Print" bus (qtractor_rig.RECORD_PRINT),
    so a Take records the song sample-aligned with the Rig Print and DI. Qtractor only makes its
    bus connections at session load, before the player exists. -> True once both are linked."""
    import qtractor_rig
    want = [(f"{c}:{p}", f"Qtractor:{qtractor_rig.RECORD_PRINT}/in_{i + 1}")
            for i, (c, p) in enumerate(qtractor_rig.PRACTICE_PORTS)]
    deadline = time.monotonic() + timeout
    while True:
        done = [subprocess.run(["pw-link", src, dst], capture_output=True, text=True) for src, dst in want]
        if all(r.returncode == 0 or "File exists" in r.stderr for r in done):
            return True
        if time.monotonic() > deadline:
            return False
        time.sleep(0.1)


class Mpv:
    """One player: loops the Section (Practice) or plays it once from the cue to the end (a Take).
    `ao`: (mpv args, extra env); tests pass a silent one."""

    def __init__(self, record, cue, end, speed, gain_db, ao=None, sock=None, loop=True, paused=False):
        args, env = ao if ao is not None else jack_ao()
        runtime = Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp")
        self.sock = Path(sock or runtime / f"fcb-practice-{os.getpid()}.sock")
        self.sock.unlink(missing_ok=True)
        self.proc = subprocess.Popen(
            ["mpv", "--no-config", "--no-video", "--no-terminal", "--idle=no", f"--input-ipc-server={self.sock}",
             f"--start={cue}", *([f"--ab-loop-a={cue}", f"--ab-loop-b={end}", "--ab-loop-count=inf"] if loop else [f"--end={end}"]),
             f"--speed={speed}", f"--af=rubberband,lavfi=[volume={gain_db}dB]", *(["--pause"] if paused else []),
             *args, str(record)],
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

    def play(self):
        self.command("set_property", "pause", False)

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


class QtractorTransport:
    """The rig's recorder: Qtractor's armed tracks (Rig Print, DI, Record Print) via MMC."""

    def record(self):
        self._mmc("record", "play")

    def stop(self):
        self._mmc("stop", "record-exit")

    @property
    def session_dir(self):
        import qtractor_rig
        return qtractor_rig.SESSION_DIR

    @staticmethod
    def _mmc(*commands):
        import qtractor_rig
        try:
            qtractor_rig.mmc(*commands)
        except SystemExit as e:  # its CLI exits when Qtractor isn't running
            raise RuntimeError(str(e)) from None


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "section"


class Practice:
    """The Shorts bank's bottom row: Practice (SW1-3) and Takes (SW4 record/keep, SW5 discard).
    press() decides and answers at once (it runs on the router's thread); measuring the Record,
    starting mpv, the transport and the Angles happen on a worker thread, in order.
    `notify(text)` reports what happens later: a Take ending, an Angle dropping, an error."""

    def __init__(self, section=None, notify=None, player=Mpv, ao=None, transport=None, angles=None, link=None):
        self.section_path = Path(section or SECTION)
        self.state_path = self.section_path.with_name("practice-state.json")
        self.takes_dir = self.section_path.with_name("takes")
        self.notify = notify or (lambda text: None)
        self.player_cls, self.ao = player, ao
        self.transport = transport or QtractorTransport()
        self.link = link or (link_record_print if ao is None else (lambda: True))
        self.player = self.section = self.take = None
        self.on = False
        self.speed = SPEED_START
        self._lock = threading.Lock()
        self._take_lock = threading.Lock()
        self._jobs = queue.Queue()
        self._worker = threading.Thread(target=self._work, daemon=True, name="practice")
        self._worker.start()
        self.angles = []
        self._jobs.put((self._open_angles, angles))

    # ---- the switches (router thread: no waiting here)
    def press(self, action):
        if action == "record":
            return self._record_press()
        if action == "discard":
            return self._discard_press()
        if self.take and self.take["state"] in ("recording", "stopping"):
            return f"Take {self.take['n']} is recording: SW4 stops and keeps it, SW5 stops and discards it"
        if action == "practice":
            return self._toggle()
        return self._nudge(-SPEED_STEP if action == "slower" else SPEED_STEP)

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

    def _record_press(self):
        with self._take_lock:
            t = self.take
            if t and t["state"] == "recording":
                t["state"] = "stopping"
                self._jobs.put((self._finish, t, "keep"))
                return f"Take {t['n']} stopped · kept"
            if t and t["state"] == "pending":
                self.take = None
                self._jobs.put((self._settle, t, "keep"))
                return f"Take {t['n']} kept · {t['section']['name']}"
            if t:
                return f"Take {t['n']} is still closing"
            try:
                s = load_section(self.section_path)
            except SectionError as e:
                return f"Take: {e}"
            if self.on:
                self.on = False
                self._jobs.put((self._stop,))
            folder = self.takes_dir / slug(s["name"])
            n = 1 + (sum(1 for d in folder.iterdir() if d.is_dir() and not d.is_symlink()) if folder.is_dir() else 0)
            t = {"n": n, "section": s, "dir": folder / time.strftime("%Y%m%d-%H%M%S"), "state": "recording",
                 "angles": [], "dropped": []}
            self.take = t
            self._jobs.put((self._record, t))
            return f"Take {n} · recording · {s['name']}"

    def _discard_press(self):
        with self._take_lock:
            t = self.take
            if t and t["state"] == "recording":
                t["state"] = "stopping"
                self._jobs.put((self._finish, t, "discard"))
                return f"Take {t['n']} stopped · discarded"
            if t and t["state"] == "pending":
                self.take = None
                self._jobs.put((self._settle, t, "discard"))
                return f"Take {t['n']} discarded"
            return "No Take to discard"

    def close(self):
        self.on = False
        with self._take_lock:
            t = self.take
            if t and t["state"] == "recording":  # shutting down mid-Take: keep the files, undecided
                t["state"] = "stopping"
                self._jobs.put((self._finish, t, None))
        self._jobs.put((self._stop,))
        self._jobs.put((self._close_angles,))
        self._jobs.put(None)
        self._worker.join(15)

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

    def _open_angles(self, given):
        import angles as angles_mod
        try:
            self.angles = list(given) if given is not None else angles_mod.load(self.section_path.with_name("angles.json"))
        except (OSError, ValueError) as e:
            self.angles = []
            self.notify(f"Angles: {e} (Takes record audio only)")
        for a in self.angles:
            a.open()

    def _close_angles(self):
        for a in self.angles:
            a.close()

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
        self.link()
        if not self.on:
            self._stop()

    def _set_speed(self, speed):
        if self.player is not None and self.player.alive():
            self.player.set_speed(speed)

    def _stop(self):
        if self.player is not None:
            self.player.close()
            self.player = None

    # ---- a Take (worker thread)
    def _record(self, t):
        """Cameras first (they lose frames until a keyframe), the song paused and wired into the
        Record Print, then the rig's transport and the song together."""
        s = t["section"]
        self._stop()
        if t["state"] != "recording":  # stopped again before it started
            self._abandon(t)
            return
        try:
            gain = self._gain(s)
            t["dir"].mkdir(parents=True, exist_ok=True)
            for a in self.angles:
                try:
                    a.start(t["dir"])
                    t["angles"].append(a)
                except OSError as e:
                    t["dropped"].append(a.name)
                    self.notify(f"Take {t['n']}: the {a.name} Angle didn't start ({e})")
            self.player = self.player_cls(s["record"], s["cue"], s["end"], 1.0, gain, ao=self.ao, loop=False, paused=True)
            if not self.link():
                self.notify(f"Take {t['n']}: the song isn't reaching the Record Print (is the rig up?)")
            t["since"] = time.time()
            self.transport.record()
            self.player.play()
        except Exception:
            self._abandon(t)
            raise
        threading.Thread(target=self._watch, args=(t, self.player), daemon=True, name="take-watch").start()

    def _abandon(self, t):
        self._stop()
        for a in t["angles"]:
            a.stop()
        shutil.rmtree(t["dir"], ignore_errors=True)
        with self._take_lock:
            if self.take is t:
                self.take = None

    def _watch(self, t, player):
        """The song reaching the Section's end ends the Take; an Angle that stops is said at once."""
        while t["state"] == "recording":
            for a in t["angles"]:
                if a.name not in t["dropped"] and a.dropped():
                    t["dropped"].append(a.name)
                    self.notify(f"Take {t['n']}: the {a.name} Angle dropped (SW5 discards; the Short can do without it)")
            if not player.alive():
                with self._take_lock:
                    if t["state"] == "recording":
                        t["state"] = "stopping"
                        self._jobs.put((self._finish, t, None))
                return
            time.sleep(0.1)

    def _finish(self, t, then):
        """Stop everything, gather the Take's files and describe them in take.json; then keep or
        discard it, or (the Section ran out) wait for SW4/SW5."""
        if "since" not in t:  # never started (it failed, and _record cleaned up)
            return
        self._stop()
        files = {a.name: a.stop() for a in t["angles"]}
        try:
            self.transport.stop()
        except Exception as e:  # noqa: BLE001 - the cameras and song are still worth keeping
            self.notify(f"Take {t['n']}: {e}")
        audio = self._collect(t)
        missing = sorted({k for k, v in files.items() if v is None} | set(t["dropped"]))
        info = {"take": t["n"], "section": t["section"],
                "recorded": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t["since"])),
                "audio": [f.name for f in audio], "angles": {k: (v.name if v else None) for k, v in files.items()},
                "dropped": missing, "keeper": False}
        (t["dir"] / "take.json").write_text(json.dumps(info, indent=1) + "\n")
        if then:
            with self._take_lock:
                if self.take is t:
                    self.take = None
            self._settle(t, then)
            return
        t["state"] = "pending"
        note = f" · {', '.join(missing)} dropped" if missing else ""
        self.notify(f"Take {t['n']} done{note} · SW4 keep · SW5 discard")

    def _collect(self, t, wait=3.0):
        """The rig's new WAVs (Rig Print, DI, Record Print), hard-linked into the Take: the session
        keeps its own names, the Take costs no extra disk. Waits for Qtractor to finish writing."""
        session = Path(self.transport.session_dir)
        deadline, last, new = time.monotonic() + wait, None, []
        while True:
            new = sorted(f for f in session.glob("*.wav") if f.stat().st_mtime >= t["since"] - 1)
            sizes = [f.stat().st_size for f in new]
            if (new and sizes == last) or time.monotonic() > deadline:
                break
            last = sizes
            time.sleep(0.3)
        out = []
        for f in new:
            dst = t["dir"] / f.name
            try:
                os.link(f, dst)
            except OSError:
                shutil.copy2(f, dst)
            out.append(dst)
        return out

    def _settle(self, t, verdict):
        if verdict == "discard":
            shutil.rmtree(t["dir"], ignore_errors=True)
            return
        info_path = t["dir"] / "take.json"
        info = json.loads(info_path.read_text())
        info["keeper"] = True
        info_path.write_text(json.dumps(info, indent=1) + "\n")
        link = t["dir"].parent / "keeper"
        tmp = t["dir"].parent / ".keeper.tmp"
        tmp.unlink(missing_ok=True)
        tmp.symlink_to(t["dir"].name)
        tmp.replace(link)  # the last Keeper of the Section wins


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
