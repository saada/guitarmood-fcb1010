"""The doctor for QML (context property `doctor`): doctor.diagnose() on live facts, re-read every second,
and the fixes its buttons run.

Fast facts (every tick, no subprocess): the engine's status, the board's tuner and volume pedal, the
health strip's state and vitals (dropouts, load, quantum, CPU, the silence taps' levels). Slow facts (a
thread, every SLOW_S, or SLOW_OPEN_S while the doctor is open, and at once on CHECK AGAIN): the audio
interface on USB (sysfs), the rig's links (pw-link -l), the guitar input's mixer state (pw-dump), and,
only while the rig is down or failed, the rig's journal.

A fix is one call, run where it may (a subprocess in a thread, the board on the UI thread); its words go
to `said`, and the facts are read again soon after, so the headline moves on by itself. Tests give
Doctor stub fixes and stub slow facts: nothing here ever stops, starts or re-links the owner's rig in a test.

GUITARMOOD_DOCTOR_FACTS=path.json lays simulated facts over the live ones (audit/fixtures.py, the
confusion bench in experiments). GUITARMOOD_DOCTOR_OPEN=1 opens the sheet (snapshots).
"""

import os
import subprocess
import threading
import time
from pathlib import Path

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from . import doctor, drops, onboarding

SLOW_S, SLOW_OPEN_S = 5.0, 2.0
FULL_S = 30.0              # pw-dump (the input's mixer state, ~15 ms of CPU) this often while the doctor is closed
SAID_S = 20.0              # a fix's words stay this long
HEARD_DB_OUT = -50.0       # the sound check: the guitar playing and the rig's output at least this loud


def _sh(*cmd, timeout=5):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)


# ---------------------------------------------------------------- the slow facts (real)
def _qr():
    from .board import qr
    return qr


def journal_unit():
    return "rigd" if _qr().rig_host.RIGD else "qtractor-rig"


def host_fallback(qr, proc="/proc"):
    """"host died" or "host missing" while the Rust rigd runs though the Blood one was chosen, else ""."""
    if qr.rig_host.HOST != "blood":
        return ""
    try:
        program = Path(proc, str((qr.rigd_state() or {}).get("pid")), "cmdline").read_bytes().split(b"\0")[0].decode()
    except OSError:
        return ""
    if program != str(qr.RIGD_BIN):
        return ""
    return "host died" if os.access(qr.BLOOD_RIGD_BIN, os.X_OK) else "host missing"


def gather_slow(rig_running, engine, watched, full=True):
    """The facts that need a subprocess or sysfs. Read only: nothing is linked, muted or started here.
    full: also pw-dump for the guitar input's mixer state (left out of the cheap reads between, D98's idle)."""
    out = {}
    found = drops.usb_audio_devices()
    name = next(iter(found.values()), "") or next(iter((watched or {}).values()), "")
    out["interface"] = {"present": bool(found), "name": name, "known": bool(watched)}
    if engine == "demo":
        return out
    qr = _qr()
    if rig_running:
        from . import silence
        if gone := host_fallback(qr):
            out["fallback"] = [gone]
        out["links"] = doctor.link_state(silence.links(), qr.rig_host.GUITAR_IN, qr.rig_host.RIG_OUT)
        if full:
            out["capture"] = doctor.capture_state(qr.pw_objects(), qr.t3k.AUDIO["audioInputDeviceName"])
    if engine == "error" or (engine == "live" and not rig_running):
        _, text = _sh("journalctl", "--user", "-u", journal_unit(), "-n", "40", "-o", "cat", "--no-pager")
        out["journal"] = doctor.journal_clue(text.splitlines())
    return out


# ---------------------------------------------------------------- the fixes (real)
def relink():
    """The rig's guitar input from the guitar's port (the raw capture channel first, D97), and its output to
    the interface's playback ports: the links rigd makes at start, made again. Nothing is unlinked."""
    qr = _qr()
    rh = qr.rig_host
    have = set()
    from . import silence
    have = set(silence.links())
    made, failed = [], []
    dests = [rh.GUITAR_IN] + (["rigd-bus:di"] if rh.RIGD else [])
    fed = any(b == rh.GUITAR_IN and not a.startswith(silence.PREFIX) for a, b in have)
    if not fed:
        for client, port in qr.guitar_ports():
            src = f"{client}:{port}"
            ok = [d for d in dests if _sh("pw-link", src, d)[0] == 0]
            if ok:
                made.append("guitar → rig")
                break
        else:
            failed.append("the guitar's port isn't there")
    outs = [f"{qr.OUTPUT}:playback_FL", f"{qr.OUTPUT}:playback_FR"]
    for src, dst in zip(rh.RIG_OUT, outs):
        if (src, dst) not in have:
            if _sh("pw-link", src, dst)[0] == 0:
                made.append("rig → headphones")
            else:
                failed.append(f"{dst} isn't there")
    if failed:
        return "Couldn't link everything: " + "; ".join(dict.fromkeys(failed))
    return "Linked: " + ", ".join(dict.fromkeys(made)) if made else "Every link was already there"


def open_input():
    qr = _qr()
    c = doctor.capture_state(qr.pw_objects(), qr.t3k.AUDIO["audioInputDeviceName"])
    if not c.get("found"):
        return "The guitar input isn't in PipeWire: is the Scarlett plugged in?"
    a = _sh("wpctl", "set-mute", str(c["id"]), "0")[0]
    b = _sh("wpctl", "set-volume", str(c["id"]), "1.0")[0]
    return "The guitar input is open: unmuted, at 100 %" if a == b == 0 else "wpctl couldn't open the guitar input"


def force_quantum(q):
    code, text = _sh("pw-metadata", "-n", "settings", "0", "clock.force-quantum", str(int(q)))
    return code == 0, text


def default_fixes(bridge, doc):
    """id -> {"run": () -> words, "thread": run off the UI thread}."""
    def restart():
        bridge.restart_pull = False  # a doctor's restart never updates the checkout (vibe installs do)
        bridge.restart_to = bridge.where() or (None, None)
        bridge._restartNow.emit()
        return "Restarting: the rig comes back on the sound you were playing"

    def tuner_off():
        if bridge.rig.tuning:
            bridge.toggleTuner()
            return "Tuner off: playing"
        return "The tuner was already off"

    def reconnect_pedal():
        r = bridge.engine.router
        if r is None:
            return "GuitarMood isn't running the pedal's router here (view only): nothing to reconnect"
        r.stop()  # the engine's router loop starts a fresh one within two seconds
        return "Reconnecting the pedal: a fresh router in two seconds"

    def reset_quantum():
        q = doc.facts_now.get("rig_quantum") or _qr().QUANTUM
        ok, text = force_quantum(q)
        doc.raised = None
        return f"The buffer is back at {q}" if ok else f"pw-metadata failed: {text.strip()[-120:]}"

    def raise_buffer():
        cur = doc.facts_now.get("quantum") or doc.facts_now.get("rig_quantum") or _qr().QUANTUM
        q = min(2048, int(cur) * 2)
        ok, text = force_quantum(q)
        if not ok:
            return f"pw-metadata failed: {text.strip()[-120:]}"
        doc.raised = q
        return f"The buffer is at {q} now (about {q / 48:.0f} ms more): put it back once the crackles stop"

    def reload_preset():
        w = bridge.where()
        if not w:
            return "The board doesn't know what's playing: press the switch on the pedal"
        bridge.press(*w)
        return "Sent the preset again"

    return {"restart": {"run": restart, "thread": False}, "relink": {"run": relink, "thread": True},
            "open_input": {"run": open_input, "thread": True}, "tuner_off": {"run": tuner_off, "thread": False},
            "reconnect_pedal": {"run": reconnect_pedal, "thread": True},
            "reset_quantum": {"run": reset_quantum, "thread": True}, "raise_buffer": {"run": raise_buffer, "thread": True},
            "reload_preset": {"run": reload_preset, "thread": False}}


# ---------------------------------------------------------------- the bridge
class Doctor(QObject):
    changed = Signal()
    _slowDone = Signal(object)
    _fixDone = Signal(str, str)

    def __init__(self, health=None, bridge=None, fixes=None, slow=None, overrides=None, interval=1000,
                 clock=time.monotonic, heard=onboarding.set_heard, parent=None):
        """health: health.Health (or a stand-in with .state and .vitals()); bridge: app.Bridge (.status, .rig);
        fixes: {id: {"run", "thread"}} (None = the real ones, which need a bridge); slow: (rig_running,
        engine, watched) -> facts (None = gather_slow); overrides: facts laid over the live ones."""
        super().__init__(parent)
        self.health, self.bridge, self._clock, self._heard = health, bridge, clock, heard
        self.fixes = fixes if fixes is not None else (default_fixes(bridge, self) if bridge is not None else {})
        # GUITARMOOD_HEALTH_STATE (the layout audit, D105): hermetic, so no subprocess or sysfs facts either
        self._slow_fn = slow if slow is not None else (lambda *a, **k: {}) if os.environ.get("GUITARMOOD_HEALTH_STATE") else gather_slow
        env = os.environ.get("GUITARMOOD_DOCTOR_FACTS")
        self.overrides = dict(overrides or {}) if overrides is not None else (doctor.load_overrides(env) if env else {})
        self.raised = None          # the buffer this doctor raised (a fact: the graph rule words it as ours)
        self.facts_now, self._slowv = {}, {}
        self._slow_at, self._slow_busy, self._slow_again = None, False, False
        self._full_at = None
        self._open = bool(os.environ.get("GUITARMOOD_DOCTOR_OPEN"))
        self._hidden = ""           # the cause whose banner the owner hid (until the cause changes)
        self._busy, self._said, self._said_at = "", "", None
        self._cause_at, self._heard_done = None, False
        self._v = doctor.diagnose({})
        self._slowDone.connect(self._got_slow)
        self._fixDone.connect(self._got_fix)
        self._timer = QTimer(self, interval=interval, timeout=self.refresh)
        if interval:
            self._timer.start()
        self.refresh()

    # ---------------------------------------------------------------- facts
    def facts(self):
        f = {}
        b = self.bridge
        if b is not None:
            st = b.status or {}
            f.update(engine=st.get("engine"), engine_detail=st.get("detail", ""))
            for k, key in (("fcb", "fcb"), ("router", "router")):
                if st.get(k) is not None:
                    f[key] = st[k]
            f["fcb_detail"], f["router_detail"] = st.get("fcbDetail", ""), st.get("routerDetail", "")
            rig = b.rig
            f["tuner"] = bool(rig.tuning)
            f["volume_db"] = rig.volume_db
        h = self.health
        if h is not None:
            s = h.state or {}
            f["rig_running"] = (s.get("rig") or {}).get("level") not in (None, "off")
            a = s.get("audio") or {}
            if a.get("level") not in (None, "off"):
                f.update(xruns=a.get("xruns", 0), load=a.get("load"))
            f.update(preset=s.get("preset") or {}, disk=s.get("disk") or {}, usb=s.get("usb") or {})
            try:
                v = h.vitals()
            except Exception:  # noqa: BLE001 - a stand-in health without vitals
                v = {}
            for k in ("temp", "top", "throttled", "quantum", "rig_quantum", "silences", "in_db", "in_peak", "out_db", "silent"):
                if v.get(k) is not None:
                    f[k] = v[k]
            self._watched = v.get("watched") or {}
        f.update(self._slowv)
        if b is not None and (warning := (b.status or {}).get("routerWarning")):
            f["fallback"] = [*f.get("fallback", ()), "router missing" if "isn't built" in warning else "router stopped"]
        if self.raised:
            f["raised"] = self.raised
        f["asked"] = self._open
        f.update(self.overrides)
        return f

    def _want_slow(self, now):
        every = SLOW_OPEN_S if self._open else SLOW_S
        if self._slow_busy and self._slow_at is None:
            self._slow_again = True  # asked while a read is out: read again when it's back
        return not self._slow_busy and (self._slow_at is None or now - self._slow_at >= every)

    def _read_slow(self, now):
        full = self._open or self._slow_again or self._full_at is None or now - self._full_at >= FULL_S
        self._slow_busy, self._slow_at, self._slow_again = True, now, False
        f = self.facts_now
        if full:
            self._full_at = now
        args = (bool(f.get("rig_running")), f.get("engine"), getattr(self, "_watched", {}), full)

        def run():
            try:
                out = self._slow_fn(*args)
            except Exception as e:  # noqa: BLE001 - a broken reader is one missing fact, never a broken doctor
                out = {"slow_error": f"{type(e).__name__}: {e}"}
            self._slowDone.emit(out)
        threading.Thread(target=run, daemon=True, name="doctor-slow").start()

    def _got_slow(self, out):
        self._slow_busy = False
        keep = {k: self._slowv[k] for k in ("capture",) if k in self._slowv and out and k not in out and out.get("links")}
        self._slowv = {**(out or {}), **keep}  # a cheap read keeps the last full read's mixer state
        if self._slow_again:
            self._slow_at = None
        self.refresh(slow=self._slow_again)

    @Slot()
    def refresh(self, slow=True):
        now = self._clock()
        f = self.facts()
        self.facts_now = f
        if slow and self._want_slow(now):
            self._read_slow(now)
        v = doctor.diagnose(f)
        if self.raised and f.get("quantum") == self.raised:  # the doctor's own raise: say so, don't call it a stranger's
            for x in v["findings"]:
                if x["cause"] == "graph":
                    x.update(headline=f"The buffer is raised to {self.raised}",
                             fix=f"You raised it for the crackles. Put it back to {f.get('rig_quantum')} once they stop "
                                 f"(it adds about {self.raised / 48 - (f.get('rig_quantum') or 0) / 48:.0f} ms).")
            if v.get("cause") == "graph":
                v.update({k: v["findings"][0][k] for k in ("headline", "fix")})
        if v["cause"] != self._v.get("cause"):
            self._cause_at = now if v["cause"] else None
            if self._hidden and self._hidden != v["cause"]:
                self._hidden = ""
        if self._said and self._said_at is not None and now - self._said_at > SAID_S:
            self._said = ""
        self._sound_check(f)
        if v != self._v:
            self._v = v
            self.changed.emit()

    def _sound_check(self, f):
        """SETUP's sound check ticks itself: the guitar playing and the rig's sound coming out, once."""
        if self._heard_done or f.get("engine") != "live" or self.overrides:  # simulated facts never tick it
            return
        peak, out = f.get("in_peak"), f.get("out_db")
        if peak is not None and out is not None and peak >= doctor.IN_DB and out >= HEARD_DB_OUT:
            self._heard_done = True
            try:
                self._heard(round(peak, 1))
            except OSError:
                pass

    # ---------------------------------------------------------------- QML
    @Property(str, notify=changed)
    def level(self):
        return self._v["level"]

    @Property(str, notify=changed)
    def cause(self):
        return self._v["cause"]

    @Property(str, notify=changed)
    def headline(self):
        return self._v["headline"]

    @Property(str, notify=changed)
    def fix(self):
        return self._v["fix"]

    @Property(str, notify=changed)
    def action(self):
        a = self._v["action"]
        return a if a in self.fixes else ""

    @Property(str, notify=changed)
    def actionLabel(self):
        return self._v["actionLabel"] if self._v["action"] in self.fixes else ""

    @Property(bool, notify=changed)
    def banner(self):
        """A stage banner on whatever page is up (doctor.shows_banner), until the owner hides it."""
        return doctor.shows_banner(self._v) and self._v["cause"] != self._hidden

    @Property("QVariantList", notify=changed)
    def findings(self):
        return [{**x, "action": x["action"] if x["action"] in self.fixes else "",
                 "actionLabel": x["actionLabel"] if x["action"] in self.fixes else ""} for x in self._v["findings"]]

    @Property("QVariantList", notify=changed)
    def checks(self):
        return self._v["checks"]

    @Property("QVariantList", notify=changed)
    def chain(self):
        return self._v["chain"]

    @Property(str, notify=changed)
    def busy(self):
        return self._busy

    @Property(str, notify=changed)
    def said(self):
        return self._said

    @Property(bool, notify=changed)
    def open(self):
        return self._open

    @Property(int, notify=changed)
    def since(self):
        """Seconds the current cause has been named (0: none)."""
        return int(self._clock() - self._cause_at) if self._cause_at is not None else 0

    @Slot(bool)
    def setOpen(self, on):
        if bool(on) != self._open:
            self._open = bool(on)
            if on:
                self._slow_at = None  # read everything now: the owner is asking
            self.refresh()
            self.changed.emit()

    @Slot()
    def hideBanner(self):
        self._hidden = self._v["cause"]
        self.changed.emit()

    @Slot()
    def recheck(self):
        self._slow_at = self._full_at = None
        self._said = ""
        self.refresh()
        self.changed.emit()

    @Slot(str)
    def runFix(self, fix_id):
        """Run one fix (the headline's, or any finding's): its words go to `said`, and the facts are read again."""
        fx = self.fixes.get(fix_id)
        if fx is None or self._busy:
            return
        self._busy, self._said = fix_id, ""
        self.changed.emit()
        if fx.get("thread"):
            def run():
                try:
                    words = fx["run"]()
                except Exception as e:  # noqa: BLE001 - said on screen, never a broken doctor
                    words = f"That didn't work: {type(e).__name__}: {e}"
                self._fixDone.emit(fix_id, str(words or ""))
            threading.Thread(target=run, daemon=True, name=f"doctor-fix-{fix_id}").start()
        else:
            try:
                words = fx["run"]()
            except Exception as e:  # noqa: BLE001
                words = f"That didn't work: {type(e).__name__}: {e}"
            self._got_fix(fix_id, str(words or ""))

    def _got_fix(self, fix_id, words):
        self._busy, self._said, self._said_at = "", words, self._clock()
        self._slow_at = self._full_at = None  # look again, everything: did it work?
        self.changed.emit()
        QTimer.singleShot(1500, self.recheck_quiet)

    @Slot()
    def recheck_quiet(self):
        self._slow_at = self._full_at = None
        self.refresh()
