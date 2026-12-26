"""The Blood router (blood/router) in place of fcb_router.Router, behind one switch: `qtractor_rig.py router blood`.

BloodRouter is a Router whose run() starts the Blood program, hands it what GuitarMood asks (blood/router/README.md, "GuitarMood's
lines"), answers its GIG and practice presses, and tells the board what it sent. It keeps `translator` in step with what the
rig got, so a router that takes over goes on from there: the same preset, effects, volume and mini-games.

A program that ends by itself is started again at once. After CRASHES ends within CRASH_WINDOW seconds, or when it isn't built,
the Python router takes over in the same object until GuitarMood restarts. One router at a time: the next one starts only
after the last process is gone (reaped, so its ALSA client is too), and both refuse to start beside a client of their name.

`qtractor_rig.py router blood` builds it (build() here); after a change to blood/router, run it again.
"""

import collections
import json
import os
import select
import socket
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import fcb_router
import fx as fx_mod

BINARY = Path(os.environ.get("FCB_ROUTER_BINARY") or fcb_router.REPO / "blood/router/app/fcb-router")
COMPILER = Path(os.environ.get("BLOOD") or Path.home() / ".local/opt/blood-0.0.23/blood")
CRASHES, CRASH_WINDOW = 3, 60.0
STOP_WAIT = 1.0  # s for a clean end (the pedal linked back to the rig) before it's killed; GuitarMood waits 2 in all

_ends = []  # when the program ended by itself, over every BloodRouter of this process
_gave_up = False


def build():
    """Builds BINARY and tries it. Raises RuntimeError with what went wrong."""
    env = {"BLOOD_CACHE_MAX_GB": "2", **os.environ}
    for cmd in ([str(COMPILER), "build", "router.app.main", "-o", str(BINARY)], [str(BINARY), "volume"]):
        try:
            out = subprocess.run(cmd, cwd=fcb_router.REPO / "blood", env=env, capture_output=True, text=True, timeout=300)
        except OSError as e:
            raise RuntimeError(f"{cmd[0]}: {e.strerror}") from e
        if out.returncode:
            raise RuntimeError((out.stderr.strip() or out.stdout.strip() or f"{cmd[0]} failed")[-600:])


def message(e):
    """A MIDI tuple in the program's words, or None for anything else."""
    return " ".join(map(str, e)) if e and e[0] in ("pc", "cc") else None


def parse_event(text):
    """One event of an `event` line, as fcb_router's tuple."""
    w = text.split(" ")
    if w[0] == "whammy":
        return ("whammy", w[1] == "1", w[2] == "1", float(w[3]), float(w[4]), int(w[5]))
    if w[0] == "volume":
        return ("volume", int(w[1]), None if w[2] == "-" else float(w[2]))
    if w[0] in ("shorts", "games"):
        return tuple(w)
    return (w[0], *map(int, w[1:]))


def parse_burst(text):
    """`BANK,SW|EVENT;EVENT` -> (address or None, events)."""
    at, _, events = text.partition("|")
    return None if at == "-" else tuple(map(int, at.split(","))), [parse_event(e) for e in events.split(";") if e]


class BloodRouter(fcb_router.Router):
    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        self._inject = collections.deque()  # popped here as in the base: from the left
        self.proc = None
        self._wake_r, self._wake_w = socket.socketpair()
        self._wake_w.setblocking(False)
        self._names = {}  # a Section's name -> its sound, for the words when it isn't on the board

    # ---- from other threads
    def _wake(self):
        try:
            self._wake_w.send(b"!")
        except OSError:  # full: it wakes anyway
            pass

    def inject(self, item):
        super().inject(item)
        self._wake()

    def stop(self):
        super().stop()
        self._wake()

    # ---- the run
    def run(self):
        """Blocking, as Router.run."""
        global _gave_up
        plain = isinstance(self.source_name, str) and self.restore_direct  # the program's only way
        if not _gave_up and plain and not BINARY.is_file():
            _gave_up = True
            print(f"the Blood router isn't built ({BINARY}): the Python router plays", flush=True)
            self.on_status({"routerWarning": "the Blood router isn't built: the Python router plays"})
        if _gave_up or not plain:
            return self._run_python()
        fd, path = tempfile.mkstemp(prefix="fcb-layout-", suffix=".json")
        os.close(fd)
        self._layout_path = Path(path)
        if self.watch:  # the base's loader: _play passes each new layout on
            self.watch = False  # and the Python router, if it takes over, finds it running
            threading.Thread(target=self._watch_loop, daemon=True, name="router-reload").start()
        try:
            while not self.stopping.is_set():
                self._play()
                if self.stopping.is_set():
                    break
                now = time.monotonic()
                _ends[:] = [t for t in _ends if now - t < CRASH_WINDOW] + [now]
                print(f"the Blood router ended by itself ({self.proc.returncode}), {len(_ends)} of {CRASHES}", flush=True)
                if len(_ends) >= CRASHES:
                    _gave_up = True
                    self.on_status({"routerWarning": f"the Blood router stopped {CRASHES} times: the Python router plays"})
                    return self._run_python()
        finally:
            self._end_process()
            self._layout_path.unlink(missing_ok=True)
            self._layout_path = None
            if not self.closed.is_set():
                if self.practice is not None:  # never leave the practice player looping
                    self.practice.close()
                self.closed.set()
                self.on_status({"router": False, "routerDetail": "stopped"})

    def _run_python(self):
        """The Python router, in this object: `translator` is where the program left it."""
        if self.stopping.is_set():
            return
        self._inject = list(self._inject)
        v = self.translator.volume  # goes on from the stage's value, to where the pedal stands
        db, goal = fcb_router.volume14_db(v.value), v.target_db(v.raw)
        v.cur = v.goal = fcb_router.VOLUME_SILENCE_DB if db is None else db
        now = time.monotonic()
        v.ramp = (now, now + fcb_router.VOLUME_GLIDE_MAX, v.goal, goal) if abs(v.cur - goal) > 0.05 else None
        super().run()

    _layout_path = None

    # ---- the program
    def _write_layout(self):
        """The layout this process loaded, as `rig.py layout` prints it, swapped in whole."""
        t = self.translator
        data = {"layout": [[b, s, ev] for (b, s), ev in t.table.items()],
                "song_toggles": [[pc, s, ev] for (pc, s), ev in getattr(t.table, "songs", {}).items()],
                "fx": getattr(t.table, "fx", {}), "whammy": t.ranges, "exp_a": "whammy" if t.whammy.mode else "wah"}
        new = self._layout_path.with_suffix(".new")
        new.write_text(json.dumps(data))
        new.replace(self._layout_path)

    def _state_lines(self):
        """Where the rig stands, for a program that starts now."""
        t = self.translator
        out = []
        played = []
        if t.clean_pc is not None:
            played.append(("pc", 1, t.clean_pc))
        if t.heavy_pc is not None:
            played += [("pc", 0, t.heavy_pc)]
            played += fx_mod.restore_messages(t.fx.on)
        if t.heavy_pc is not None or t.clean_pc is not None:
            played.append(("cc", 0, fcb_router.SCENE_SELECT_CC, 127 if t.clean_selected else 0))
            out.append("played " + ";".join(map(message, played)))
        if t.preset_bank is not None:
            out.append(f"preset_bank {t.preset_bank}")
        if t.games:
            out.append(self._games_line(t.games))
        out.append(f"volume {t.volume.raw} {t.volume.value}")
        if t.whammy.mode and not t.whammy.armed:
            out.append("arm")
        return out

    @staticmethod
    def _games_line(games):
        return "games " + (" ".join(f"{sw}={job}" for sw, job in games.items()) if games else "off")

    def _tell(self, lines):
        """Lines to the program. One that just died is found at its stdout's end."""
        try:
            self.proc.stdin.write("".join(f"{x}\n" for x in lines).encode())
        except (OSError, ValueError):  # ValueError: closed
            pass

    def _play(self):
        """One life of the program: returns once it's gone."""
        self._write_layout()
        self._table_sent = self.translator.table
        self.proc = subprocess.Popen(
            [str(BINARY), "--hooks", "--layout", str(self._layout_path), "--own", self.name, "--pedal", self.source_name,
             "--rig", self.dest_name[0], "--rig-port", self.dest_name[1]], stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)
        os.set_blocking(self.proc.stdin.fileno(), False)  # a stuck program can't stick this thread
        self._tell(self._state_lines())
        out, buf = self.proc.stdout.fileno(), b""
        try:
            while not self.stopping.is_set():
                ready = select.select([out, self._wake_r], [], [], 0.5)[0]
                if self._wake_r in ready:
                    self._wake_r.recv(4096)
                while self._inject and not self.stopping.is_set():
                    self._ask(self._inject.popleft())
                if self.translator.table is not self._table_sent:  # reloaded (Router._watch_loop)
                    self._table_sent = self.translator.table
                    self._write_layout()
                if out in ready:
                    data = os.read(out, 65536)
                    if not data:
                        return
                    *lines, buf = (buf + data).split(b"\n")
                    for line in lines:
                        self._heard(line.decode(errors="replace"))
        finally:
            self._end_process()

    def _end_process(self):
        """The program is gone when this returns, and its ALSA client with it."""
        p = self.proc
        if p is None or p.returncode is not None:
            return
        try:
            p.stdin.close()  # its end stops it: it links the pedal back to the rig and leaves
        except OSError:
            pass
        try:
            p.wait(STOP_WAIT)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
        p.stdout.close()

    def _ask(self, item):
        """Router._housekeeping's jobs, as lines."""
        t, kind = self.translator, item[0]
        if kind == "arm" and t.whammy.mode:
            self._tell(["arm"])
        elif kind == "exp_a":
            self._tell([f"exp_a {'whammy' if item[1] == 'whammy' else 'wah'}"])
        elif kind == "preset_bank":
            t.preset_bank = item[1]
            if item[1] is not None:
                self._tell([f"preset_bank {item[1]}"])
        elif kind == "played":
            events = [e for e in item[1] if message(e)]
            self._follow(events)
            if events:
                self._tell(["played " + ";".join(map(message, events))])
        elif kind == "games":
            t.games = item[1]
            self._tell([self._games_line(item[1])])
        elif kind == "shorts":
            self.on_events(None, [self._shorts(*item[1:])])
        elif kind == "sound":
            self._ask_sound(*item[1:])

    def _ask_sound(self, sound, pitch=None, name=""):
        name = " ".join(str(name).split())
        self._names[name] = sound or {}
        at = [(sound or {}).get(k) for k in ("pc", "bank", "switch")]
        if None in at[1:]:
            at[1:] = None, None
        words = ["-" if x is None else str(x) for x in [*at, None if pitch is None else int(pitch)]]
        self._tell([" ".join(["sound", *words, name])])

    def _follow(self, events):
        """What the rig got, into `translator`: where the next router starts from."""
        t = self.translator
        t.fx.follow([e for e in events if e[0] in ("pc", "cc")])
        for e in events:
            if e[:2] == ("pc", 0):
                t.heavy_pc = e[2]
            elif e[:2] == ("pc", 1):
                t.clean_pc = e[2]
            elif e[:3] == ("cc", 0, fcb_router.SCENE_SELECT_CC):
                t.clean_selected = e[3] > 63
            elif e[0] == "c14":
                t.volume.value = e[3]
            elif e[0] == "volume":
                t.volume.raw = e[1]
            elif e[0] == "whammy":
                t.whammy.mode, t.whammy.armed = e[1], e[2]

    def _heard(self, line):
        what, _, rest = line.partition(" ")
        if what == "event":
            addr, events = parse_burst(rest)
            if addr and addr[1] <= 5 and addr[0] not in fcb_router.PRACTICE_BANKS and any(e[0] == "pc" for e in events):
                self.translator.preset_bank = addr[0]
            self._follow(events)
            self.on_events(addr, [self._pedal(e[2]) if e[0] == "shorts" else e for e in events])
        elif what == "missing":
            sound = self._names.get(rest, {})
            self.on_events(None, [("shorts", f"{rest}: its sound ({sound.get('name') or sound.get('pc')}) isn't on the board now")])
        elif what == "pitch":
            st, _, name = rest.partition(" ")
            self.on_events(None, [("sound", int(st), name)])
        elif what == "status":
            self._status(*rest.partition(" ")[::2])

    def _status(self, what, rest):
        if what == "ready":
            self.on_status({"router": True, "routerDetail": f"{rest} switches mapped"})
            self.ready.set()
        elif what == "links":
            fcb, rig = (x == "1" for x in rest.split())
            self.on_status({"fcb": fcb, "fcbDetail": "" if fcb else "plug in the FCB1010's USB MIDI cable", "routerQtractor": rig})
        elif what == "warning":
            print(f"Blood router: {rest}", flush=True)
