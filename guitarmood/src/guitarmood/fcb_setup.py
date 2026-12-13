"""GuitarMood's FCB1010 setup guide: the one-time flash of the universal address map (rig.py,
README "FCB1010 side"), step by step, instead of `rig.py send` in a shell.

The pedal holds the universal map for good, and every layout change after it is software
(fcb_router.py). So the guide runs once: a banner offers it until setup is done, and it is done
when the guide's press test passes, when the owner says so, or the first time the live router
decodes a universal address from the pedal (a pedal that was set up before GuitarMood had this).

rig.py talks to the pedal (python-rtmidi lives in its uv environment): `ports`, `send --yes`
and `monitor --json`, run here as subprocesses.
"""

import json
import os
import signal
import subprocess
import threading
import time
from pathlib import Path

from PySide6.QtCore import Property, QObject, Signal, Slot

from .board import qr  # noqa: F401 - puts the rig repo on sys.path

ROOT = Path(qr.__file__).resolve().parent
STEPS = ("port", "receive", "send", "save", "calibrate", "test", "done")
TEST_SWITCHES = [(0, sw) for sw in range(1, 11)] + [(1, 1)]  # bank 0's ten, then UP and bank 1's SW1
EXP = {"a": 27, "b": 7}  # CCs on channel 1 (rig.EXP_A_CC / EXP_B_CC)
HEEL, TOE = 3, 124  # a pedal's sweep passes when it reaches both


def state_path():
    return Path(os.environ.get("GUITARMOOD_FCB_SETUP", "~/.config/guitarmood/fcb-setup.json")).expanduser()


def load_done():
    try:
        return json.loads(state_path().read_text())
    except (OSError, ValueError):
        return None


def save_done(how, port=""):
    p = state_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({"done": time.strftime("%Y-%m-%d %H:%M:%S"), "how": how, "port": port}))
    os.replace(tmp, p)


def pick_port(ports):
    """The FCB's interface among rtmidi's port names: not ALSA's loopback, not software ports."""
    skip = ("midi through", "fcb router", "qtractor", "rigd", "tone3000", "rtmidi", "guitarmood")
    hw = [p for p in ports if not any(s in p.lower() for s in skip)]
    usb = [p for p in hw if "usb" in p.lower() or "fcb" in p.lower()]
    return (usb or hw or [""])[0]


def port_arg(name):
    """rig.py matches --port by substring; the client part ("USB Midi") is stable, the numbers aren't."""
    return name.split(":")[0] if ":" in name else name


class FcbSetup(QObject):
    changed = Signal()
    _ports = Signal(object, str)   # ports, error
    _sent = Signal(str)            # error ("" = sent)
    _heard = Signal(object)        # one message from rig.py monitor --json

    def __init__(self, live_router=lambda: False, parent=None):
        """live_router: () -> True when GuitarMood's own router reads the pedal live (not a replay)."""
        super().__init__(parent)
        self.live_router = live_router
        done = load_done()
        self._state = {"done": bool(done), "step": "port", "ports": [], "port": "", "busy": "", "message": "",
                       "pressed": [], "exp": {"a": [], "b": []}, "foreign": "", "passed": False}
        self._monitor = None
        self._ports.connect(self._got_ports)
        self._sent.connect(self._got_sent)
        self._heard.connect(self._got_message)

    @Property("QVariantMap", notify=changed)
    def state(self):
        return self._state

    def _set(self, **kw):
        self._state = {**self._state, **kw}
        self.changed.emit()

    # ---------------------------------------------------------------- the guide
    @Slot()
    def open(self):
        self._set(step="port", message="", busy="")
        self.scanPorts()
        if os.environ.get("GUITARMOOD_FCB_STEP") in STEPS:  # snapshots: show one step
            self._set(step=os.environ["GUITARMOOD_FCB_STEP"])

    @Slot()
    def close(self):
        self._stop_monitor()

    @Slot(str)
    def goto(self, step):
        if step not in STEPS:
            return
        if step != "test":
            self._stop_monitor()
        self._set(step=step, message="", busy="")
        if step == "test":
            self._start_test()
        if step == "done":
            save_done("guide", self._state["port"])
            self._set(done=True)

    @Slot()
    def scanPorts(self):
        self._set(busy="Looking for the pedal…")

        def run():
            try:
                out = subprocess.run(["uv", "run", "--quiet", str(ROOT / "rig.py"), "ports"], capture_output=True,
                                     text=True, timeout=120)
                ports = json.loads(out.stdout)["out"] if out.returncode == 0 else []
                err = "" if out.returncode == 0 else (out.stderr.strip().splitlines() or ["rig.py ports failed"])[-1]
            except (OSError, ValueError, KeyError, subprocess.TimeoutExpired) as e:
                ports, err = [], str(e)
            self._ports.emit(ports, err)
        threading.Thread(target=run, daemon=True, name="fcb-ports").start()

    def _got_ports(self, ports, err):
        ports = [p for p in ports if "midi through" not in p.lower()]  # ALSA's loopback, never a pedal
        port = self._state["port"] if self._state["port"] in ports else pick_port(ports)
        msg = err or ("" if port else "No MIDI interface found. Plug the FCB1010's MIDI OUT and MIDI IN into your "
                                       "USB MIDI interface, plug it in, then LOOK AGAIN.")
        self._set(ports=ports, port=port, busy="", message=msg)

    @Slot(str)
    def setPort(self, name):
        self._set(port=name)

    @Slot()
    def send(self):
        """The universal address map to the pedal, which must be waiting in SYSEX RCV."""
        port = self._state["port"]
        if not port or self._state["busy"]:
            return
        self._set(busy="Sending…", message="")

        def run():
            try:
                out = subprocess.run(["uv", "run", "--quiet", str(ROOT / "rig.py"), "send", "--port", port_arg(port), "--yes"],
                                     capture_output=True, text=True, timeout=120)
                err = "" if out.returncode == 0 else (out.stderr.strip().splitlines() or ["rig.py send failed"])[-1]
            except (OSError, subprocess.TimeoutExpired) as e:
                err = str(e)
            self._sent.emit(err)
        threading.Thread(target=run, daemon=True, name="fcb-send").start()

    def _got_sent(self, err):
        if err:
            self._set(busy="", message=f"Couldn't send: {err}")
            return
        self._set(busy="", step="save", message="")

    @Slot()
    def noFlash(self):
        """Switch 7's light never flashed: nothing arrived."""
        self._set(step="receive", busy="", message="Nothing reached the pedal. Check the cable runs from the interface's MIDI OUT to "
                  "the FCB1010's MIDI IN, and that the right port is picked (BACK), then put it in receive mode again.")

    # ---------------------------------------------------------------- the press test
    def _start_test(self):
        self._set(pressed=[], exp={"a": [], "b": []}, foreign="", passed=False)
        port = self._state["port"]
        if not port:
            self._set(message="Pick the pedal's MIDI port first")
            return
        try:
            self._monitor = subprocess.Popen(["uv", "run", "--quiet", str(ROOT / "rig.py"), "monitor", "--port", port_arg(port),
                                              "--json"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                                             stdin=subprocess.DEVNULL, start_new_session=True)
        except OSError as e:
            self._set(message=f"Couldn't listen to the pedal: {e}")
            return
        proc = self._monitor

        def read():
            for line in proc.stdout:
                try:
                    self._heard.emit(json.loads(line))
                except ValueError:
                    continue
        threading.Thread(target=read, daemon=True, name="fcb-monitor").start()

    def _stop_monitor(self):
        p, self._monitor = self._monitor, None
        if p is not None and p.poll() is None:
            os.killpg(p.pid, signal.SIGTERM)
            try:
                p.wait(3)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)

    def _got_message(self, m):
        st = self._state
        if "sw" in m:
            key = f"{m['bank']}-{m['sw']}"
            if key not in st["pressed"]:
                self._set(pressed=st["pressed"] + [key], foreign="")
        elif m.get("kind") == "cc" and m.get("ch") == 1 and m.get("num") in EXP.values():
            name = next(k for k, v in EXP.items() if v == m["num"])
            lo_hi = list(st["exp"][name]) or [m["val"], m["val"]]
            lo_hi = [min(lo_hi[0], m["val"]), max(lo_hi[1], m["val"])]
            self._set(exp={**st["exp"], name: lo_hi})
        elif m.get("kind") in ("pc", "cc"):
            what = (f"Program Change {m['num']}" if m["kind"] == "pc" else f"CC {m['num']} = {m.get('val')}") + f" on channel {m['ch']}"
            self._set(foreign=f"The pedal sent {what}: that isn't GuitarMood's layout, so the upload didn't take. "
                              "Go back to step 2 and send it again (and hold DOWN to save it).")
        self._check_passed()

    def _check_passed(self):
        st = self._state
        switches = all(f"{b}-{s}" in st["pressed"] for b, s in TEST_SWITCHES)
        pedals = all(len(v) == 2 and v[0] <= HEEL and v[1] >= TOE for v in st["exp"].values())
        if switches and pedals and not st["passed"]:
            self._set(passed=True)

    # ---------------------------------------------------------------- outside the guide
    @Slot()
    def markDone(self):
        """"My pedal is already set up"."""
        save_done("owner", self._state["port"])
        self._set(done=True)

    def pressed_live(self):
        """GuitarMood's router decoded a universal address from the pedal: it is set up."""
        if not self._state["done"] and self.live_router():
            save_done("pressed")
            self._set(done=True)

    def shutdown(self):
        self._stop_monitor()
