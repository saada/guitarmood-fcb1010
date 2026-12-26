"""The rig's lifetime: start the rig's host, rigd or Qtractor (or join the one already running), run the FCB router
and do the helper's job (per-song echo + harmony key, the SW10 tuner), and shut everything
down cleanly.

GuitarMood replaces the `qtractor-rig-helper` user unit while it runs: one process owns the
FCB router (fcb_router.py: the pedal's addresses -> rig.py's layout -> the host), and the board
reads the router's translated stream, so what's on screen is what the rig got.
"""

import os
import queue
import shlex
import signal
import subprocess
import threading
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from . import retune, turns
from .board import qr, t3k
from .state import parse

# The router's continuous values: EXP A (wah sweep / whammy pedal), EXP B (volume), and the whammy's
# own stream (pitch bend, its status tuple), and the volume's (its 14-bit gain and status, D51).
# Only the newest of each matters to the board.
PEDAL_CCS = {qr.CC_WAH_SWEEP, qr.fcb_router.VOLUME_CC}


def pedal_event(ev):
    return ev[0] in ("pb", "whammy", "volume", "c14") or (ev[0] == "cc" and ev[2] in PEDAL_CCS)


def pedal_key(ev):
    return ev[:2] if ev[0] == "pb" else ev[:1] if ev[0] in ("whammy", "volume") else ev[:3]

router_mod = qr.fcb_router
TONE3000_LOG = Path(os.environ.get("TONE3000_LOG", "~/.config/TONE3000/TONE3000.log")).expanduser()  # as health.LOG

HELPER_UNIT = "qtractor-rig-helper"
DAW_LABELS = {"Wah": "wah", "Octaver": "octaver", "Harmony In": "harmony", "Vibe": "vibe", "Tuner Mute": "tuner"}


def save_session():
    """Ask the running Qtractor to save (SIGUSR1) and parse what it wrote. None if it didn't."""
    before = qr.SESSION.stat().st_mtime if qr.SESSION.exists() else 0
    os.kill(qr.pid(), signal.SIGUSR1)
    for _ in range(40):
        time.sleep(0.25)
        if qr.SESSION.exists() and qr.SESSION.stat().st_mtime != before \
                and qr.SESSION.read_bytes().rstrip().endswith(b"</session>"):
            return ET.parse(qr.SESSION).getroot()
    return None


def running_session():
    """The session the running rig plays: Qtractor saves its own (save_session); rigd started from the
    one `up` built and has nothing to save, so that one. None if Qtractor didn't save."""
    return ET.parse(qr.SESSION).getroot() if qr.rig_host.RIGD else save_session()


def read_daw_toggles():
    """Which DAW plugins are on: rigd's state file, or ask the running Qtractor to save and read it."""
    if qr.rig_host.RIGD:
        state = qr.rigd_state() or {}
        return {DAW_LABELS[k]: bool(v) for k, v in state.get("plugins", {}).items() if k in DAW_LABELS} | \
            {"fx": router_mod.fx_mod.adopted(state.get("fx"))}  # the effects section's preset and scene (D121)
    if (root := save_session()) is None:
        return {}
    out = {}
    for p in root.iter("plugin"):
        if (label := p.findtext("label")) in DAW_LABELS:
            out[DAW_LABELS[label]] = p.findtext("activated") == "1"
    return out


def midi_hex(ev):
    """("pc", ch, program) / ("cc", ch, cc, value) -> aseqsend's hex bytes."""
    if ev[0] == "pc":
        return [f"{0xC0 | ev[1]:02X}", f"{ev[2]:02X}"]
    return [f"{0xB0 | ev[1]:02X}", f"{ev[2]:02X}", f"{ev[3]:02X}"]


def fcb_present():
    out = subprocess.run(["aseqdump", "-l"], capture_output=True, text=True).stdout
    return qr.FCB[0] in out


class Engine:
    def __init__(self, on_status, on_event, on_adopt, no_rig=False, source=None):
        self.on_status, self.on_event, self.on_adopt = on_status, on_event, on_adopt
        self._pedal_lock = threading.Lock()
        self._pedal_latest = {}  # coalesced pedal-only events, newest per key (take_pedals)
        self.on_pedals = None  # called (any thread) when the first held value arrives: the board takes them (D98)
        self.no_rig = no_rig
        self.source = shlex.split(source) if source else ["aseqdump", "-p", qr.FCB[0]]
        self.port = None
        self.fcb = None  # the aseqdump process (display-only and replay modes)
        self.router = None  # the in-process FCB router (when GuitarMood owns the rig)
        self.gig = None  # GIG's pedal hook (gig_bridge.Gig.pedal, D110): each router made gets it
        self.played = []  # what the rig got without the router (an adopted rig's state), for the router
        self.preset_bank = None  # the bank of the preset picked on screen / found at start, for the router
        self.games = None  # the mini-games' {sw: job} while their page is up (D111), for the router
        self.translator = None
        self._watching = False
        self.stopping = threading.Event()
        self.actions = queue.Queue()
        self._preview = {}  # knob -> the newest preview's MIDI (D97): sent once, newest wins
        self._preview_lock = threading.Lock()
        self.tuner_proc = None
        self.tuning = False
        # SW10 shows GuitarMood's own tuner; GUITARMOOD_FRETWISE=1 brings back the bar panel.
        self.in_app_tuner = not os.environ.get("GUITARMOOD_FRETWISE")
        self.settings = qr.song_settings()
        self.down = False  # stop() finished: the rig is closed and GuitarMood still runs ("done for today", D104)
        self._acting = False

    def status(self, engine, detail="", **extra):
        self.on_status({"engine": engine, "detail": detail, **extra})

    # ---------------------------------------------------------------- start
    def start(self):
        threading.Thread(target=self._start, daemon=True, name="rig-start").start()
        if not self._acting:
            self._acting = True
            threading.Thread(target=self._act_loop, daemon=True, name="rig-actions").start()

    def restart(self):
        """Back after "done for today" (D104): the rig starts again the way GuitarMood's own start does
        (the presets installed, the session built, the router run), then says rigRestarted, so the
        board starts from a fresh state. -> False if the rig wasn't stopped."""
        if not self.down:
            return False
        self.down = False
        self.stopping.clear()
        self.router, self.fcb, self.translator = None, None, None
        self.tuning, self.tuner_proc = False, None
        self._announce = True
        if self.no_rig and self.source[0] != "aseqdump":  # a replayed log is not replayed again
            self.status("demo", "Display only: the rig is not started")
            self.on_status({"rigRestarted": time.monotonic()})
            return True
        threading.Thread(target=self._start, daemon=True, name="rig-start").start()
        return True

    def _start(self):
        if self.no_rig:
            self.status("demo", "Display only: the rig is not started")
        else:
            try:
                self._bring_up()
            except SystemExit as e:
                return self.status("error", str(e) or "the rig did not start")
            except Exception as e:  # noqa: BLE001 - surface anything on screen, never die silently
                return self.status("error", f"{type(e).__name__}: {e}")
            self.set_guitar(qr.guitars.active())  # a joined session may predate the last guitar pick
            if getattr(self, "_announce", False):  # back after "done for today": a fresh board (D104)
                self._announce = False
                self.on_status({"rigRestarted": time.monotonic()})
            if self.source[0] == "aseqdump":  # GuitarMood owns the rig: it runs the router
                return self._router_loop()
        self._midi_loop()

    def _bring_up(self):
        if qr.pid():
            subprocess.run(["systemctl", "--user", "stop", HELPER_UNIT], capture_output=True)
            self.status("starting", "Joining the running rig…")
            daw = read_daw_toggles()
            self.tuning = daw.get("tuner", False)
            self.played = daw.get("fx") or []  # the router starts from there
            self.on_adopt(daw)
            self.port = qr.qtractor_port()
            return self.status("live", "Joined the running rig")
        self.build_presets()
        self.status("starting", f"Building the session and starting {qr.rig_host.NAME}…")
        qr.up(helper=False)
        for _ in range(40):
            self.port = qr.qtractor_port()
            if self.port:
                break
            time.sleep(0.25)
        first = next((pc for pc in sorted(self.settings)), None)
        if first is not None and self.port:
            qr.send_song(self.port, first, self.settings)  # the session starts on the first scene bank
        if first is not None:
            self.played = [("pc", 0, first)]
        self.status("live", f"{qr.rig_host.NAME} up · quantum {qr.QUANTUM}")

    def build_presets(self):
        """A fresh start installs the presets rigs/ + tone.csv describe (tone3000.build), so a
        merged change (a new preset, a moved PC) is live on the next launch without a manual
        build. The rig is down here by definition, and builds are cached (D34: ~2 s warm).
        A failed build is a warning: the rig starts on the presets already installed.
        GUITARMOOD_NO_BUILD=1 skips it."""
        if os.environ.get("GUITARMOOD_NO_BUILD"):
            return
        self.status("starting", "Installing the presets from rigs/…")
        try:
            qr.t3k.build()
        except SystemExit as e:
            self.on_status({"warning": f"presets not rebuilt ({e}): starting on the installed ones"})
        except Exception as e:  # noqa: BLE001 - never block the rig on a build
            self.on_status({"warning": f"presets not rebuilt ({type(e).__name__}: {e}): starting on the installed ones"})

    # ---------------------------------------------------------------- FCB
    def _routed(self, addr, events):
        """One press, translated: its address first (the bank, exactly), then what the rig got.
        A burst of pedal values only (EXP A/B, the whammy's glide: pitch bend, WET/DRY, status) is
        not sent on: only its newest values are kept, and the board takes them at its own rate
        (take_pedals). The whammy glides at 250 Hz and each step was a queued call into the UI
        thread, 3-4 per step, for readouts drawn 30 times a second (experiments D47)."""
        if addr is None and events and all(map(pedal_event, events)):
            with self._pedal_lock:
                first = not self._pedal_latest
                for ev in events:
                    key = pedal_key(ev)
                    self._pedal_latest.pop(key, None)  # re-insert: the dict keeps arrival order
                    self._pedal_latest[key] = ev
            if first and (wake := getattr(self, "on_pedals", None)):  # the board's flush, once per batch (D98)
                wake()
            return
        for ev in self.take_pedals():  # anything else: the held pedal values first, in order
            self.on_event(ev)
        if addr is not None:
            self.on_event(("addr", *addr))
        for ev in events:
            self.on_event(ev)

    def take_pedals(self):
        """The newest pedal values since the last call, in arrival order (UI thread)."""
        with self._pedal_lock:
            out, self._pedal_latest = list(self._pedal_latest.values()), {}
        return out

    def _router_loop(self):
        """Own the FCB router in-process (the helper unit is stopped). If it can't start, say
        so loudly and keep retrying: without it the pedal does not reach the rig."""
        while not self.stopping.is_set():
            self.router = router_mod.router_class()(on_events=self._routed, on_status=self.on_status)
            self.router.gig = self.gig
            if self.preset_bank is not None:  # the start-up preset was found before the router existed
                self.router.inject(("preset_bank", self.preset_bank))
            if self.played:
                self.router.inject(("played", self.played))
            if self.games is not None:  # the mini-games' page was up before the router existed (D111)
                self.router.inject(("games", self.games))
            try:
                self.router.run()
            except Exception as e:  # noqa: BLE001 - surface it, never die silently
                self.on_status({"router": False, "routerDetail": f"{type(e).__name__}: {e}"})
            if self.stopping.wait(2):
                return

    def _watch_router(self):
        while not self.stopping.is_set():
            running = router_mod.router_running()
            self.on_status({"router": running, "routerDetail": "" if running else
                            "no FCB router is running: start the rig (qtractor_rig.py up)"})
            self.stopping.wait(3)

    def _midi_loop(self):
        """Display-only or replay: read the FCB (or a log) and decode its addresses the way the
        router does. Live, also watch that some router owns the pedal, and say so if none does."""
        warned = False
        while not self.stopping.is_set():
            live = self.source[0] == "aseqdump"
            if self.translator is None:
                try:
                    self.translator = router_mod.Translator()
                except Exception as e:  # noqa: BLE001 - a broken layout: show the raw stream
                    self.on_status({"warning": f"layout: {e}"})
                    self.translator = router_mod.Translator(table={})
                self.translator.games = self.games  # the mini-games' page, if it's up (D111)
            if live and not self._watching:
                self._watching = True
                threading.Thread(target=self._watch_router, daemon=True, name="router-watch").start()
            if live and not fcb_present():  # aseqdump buffers its banner, so ask the port list
                if not warned:
                    self.on_status({"fcb": False, "fcbDetail": "plug in the FCB1010's USB MIDI cable"})
                    warned = True
                self.stopping.wait(2)
                continue
            try:
                self.fcb = subprocess.Popen(self.source, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            except OSError as e:
                self.on_status({"fcb": False, "fcbDetail": str(e)})
                return
            self.on_status({"fcb": True, "fcbDetail": ""})
            warned = False
            for line in self.fcb.stdout:
                if ev := parse(line):
                    self._routed(*self.translator.translate(ev))
            self.fcb.wait()
            if self.stopping.is_set():
                return
            if not live:  # a replayed log: done
                return self.on_status({"fcb": True, "fcbDetail": "replay finished"})
            err = (self.fcb.stderr.read() or "").strip().splitlines()
            self.on_status({"fcb": False, "fcbDetail": err[-1] if err else "the FCB1010 went away"})
            warned = True
            self.stopping.wait(2)

    def set_games(self, table):
        """The mini-games' page came up ({sw: job}) or went (None): LEARN's bottom row plays them (D111). Live: the
        router's table changes, nothing is flashed. Display only, the decoder here does the same."""
        self.games = dict(table) if table else None
        if self.router:
            self.router.inject(("games", self.games))
        if self.translator is not None:
            self.translator.games = self.games

    # ---------------------------------------------------------------- helper
    def act(self, action):
        self.actions.put(action)

    def send(self, events):
        """A switch pressed on screen: the same messages, into the same Qtractor port as the FCB.
        In whammy mode SW6 arms the whammy, which the router owns: it goes there instead (D39)."""
        arm = ("cc", 0, router_mod.whammy_mod.WAH_TOGGLE_CC, 127)
        if self.router and self.router.translator.whammy.mode and arm in events:
            events = [e for e in events if e != arm]
            self.router.inject(("arm",))
        if events:
            if self.router:
                self.router.inject(("played", list(events)))
            self.actions.put(("send", events))

    def _act_loop(self):
        while True:
            kind, arg = self.actions.get()
            if kind == "preview":
                events = self._take_preview(arg)
                if events and not self.no_rig and (port := qr.qtractor_port() or self.port):
                    try:  # one aseqsend for the whole burst: ~18 ms, so a turn's previews never queue up
                        subprocess.run(["aseqsend", "-p", port, *[b for ev in events for b in midi_hex(ev)]], check=True)
                    except Exception as e:  # noqa: BLE001
                        self.on_status({"warning": f"knob preview: {e}"})
                continue
            if self.no_rig:
                if kind == "retune":  # display only: never touch tone.csv or the presets
                    self.pitch_status(retune.current(), "error", "display only: the tuning wasn't changed")
                if kind == "knob":
                    self.knob_status(arg, "error", "display only: nothing was changed")
                continue
            port = qr.qtractor_port() or self.port
            if not port or (kind in ("retune", "knob") and not qr.pid()):
                if kind == "retune":
                    self.pitch_status(retune.current(), "error", "the rig isn't running: the tuning wasn't changed")
                if kind == "knob":
                    self.knob_status(arg, "error", "the rig isn't running: nothing was changed")
                continue
            try:
                if kind == "send":
                    for ev in arg:
                        subprocess.run(["aseqsend", "-p", port, *midi_hex(ev)], check=True)
                elif kind == "song" and arg in self.settings:
                    qr.send_song(port, arg, self.settings)
                elif kind == "tuner":
                    self.tuning = arg
                    if self.in_app_tuner:  # GuitarMood's own tuner (tuner.py): only mute the rig here
                        subprocess.run(["aseqsend", "-p", port, *midi_hex(("cc", 0, qr.CC_TUNER_MUTE, 127 if arg else 0))],
                                       check=True)
                    else:
                        self.tuner_proc = qr.set_tuning(arg, port, self.tuner_proc)
                elif kind == "retune":
                    self._retune(arg, port)
                elif kind == "knob":
                    if self._newest_turn(arg):
                        self._set_knob(arg, port)
                elif kind == "guitar":  # Guitar Gate + Guitar Match to this guitar, live (guitars.input_ccs)
                    for cc, value in qr.guitars.input_ccs(arg):
                        subprocess.run(["aseqsend", "-p", port, *midi_hex(("cc", 0, cc, value))], check=True)
            except Exception as e:  # noqa: BLE001
                if kind == "retune":
                    self.pitch_status(retune.current(), "error", f"{type(e).__name__}: {e}")
                elif kind == "knob":
                    self.knob_status(arg, "error", f"{type(e).__name__}: {e}")
                else:
                    self.on_status({"warning": f"{kind}: {e}"})

    def set_guitar(self, guitar):
        """Move the Guitar Gate and Guitar Match stages to `guitar`'s gate threshold and match (a
        profile dict). The next rig start builds the session with them anyway (qtractor_rig). Its EXP A job (wah or
        whammy, D39) goes to the router, which owns EXP A."""
        self.actions.put(("guitar", guitar))
        if self.router:
            self.router.inject(("exp_a", qr.guitars.exp_a(guitar)))

    # ---------------------------------------------------------------- guitar tuning
    def pitch_status(self, st, phase, detail=""):
        self.on_status({"pitch": {"st": st, "name": retune.name(st), "phase": phase, "detail": detail,
                                  "lowest": retune.LOWEST, "highest": retune.HIGHEST, "instant": qr.rig_host.RIGD}})

    def retune(self, st):
        """The tuning buttons: shift the whole rig `st` semitones from the guitar's own tuning."""
        self.actions.put(("retune", st))

    def _retune(self, st, port=None):
        """TONE3000's pitch shifter is global (input stage): no Program Change touches it, so
        reloading presets can't retune a running rig (D33). rigd hosts TONE3000 itself and sets
        the shifter's parameters live (D89): send it the retune, wait for its state file to say
        so, then write tone.csv + the presets so the next start comes up there too. Qtractor
        can't: each instance takes the shifter when it starts, from the preset the session starts
        on (qtractor_rig.tone3000_state), so write the files, restart the rig the way closing and
        reopening GuitarMood does, then check every instance in the saved session. The FCB router
        reconnects by itself."""
        if port and qr.rig_host.RIGD and "pitch" in (qr.rigd_state() or {}):
            return self._retune_live(st, port)
        name = retune.name(st)
        self.pitch_status(st, "applying", f"retuning to {name}: restarting the rig…")
        retune.set_tuning(st)
        self.status("starting", f"Retuning to {name}: restarting the rig…")
        if self.tuning:
            qr.tuner_off(self.tuner_proc)
            self.tuning, self.tuner_proc = False, None
        try:
            qr.down()
            self._bring_up()
        except SystemExit as e:  # qtractor_rig reports with sys.exit: keep the action loop alive
            self.status("error", str(e) or "the rig did not restart")
            raise RuntimeError(str(e) or "the rig did not restart") from None
        root = running_session()
        if root is None:
            self.pitch_status(st, "saved", "restarted, but Qtractor didn't save its session to confirm")
        elif bad := retune.mismatches(retune.instances(root)):
            self.pitch_status(st, "error", "not live on " + "; ".join(bad))
        else:
            self.pitch_status(st, "live")
        self.on_status({"rigRestarted": time.monotonic()})

    def _retune_live(self, st, port, timeout=2.0):
        """rigd: the shifter moves within a cycle or two, no restart (D89). The sound changes
        first; the files follow, so a press is heard as soon as rigd has it."""
        self.pitch_status(st, "applying", f"retuning to {retune.name(st)}…")
        subprocess.run(["aseqsend", "-p", port, *retune.sysex(st)], check=True)
        end = time.monotonic() + timeout
        while (got := (qr.rigd_state() or {}).get("pitch")) != st and time.monotonic() < end:
            time.sleep(0.02)
        retune.set_tuning(st)
        if got == st:
            self.pitch_status(st, "live")
        else:
            self.pitch_status(st, "error", f"rigd didn't take it (at {got:+d} st): it applies at the next start"
                              if isinstance(got, int) else "rigd didn't answer: it applies at the next start")
        self.on_status({"retunedLive": time.monotonic()})

    # ---------------------------------------------------------------- knobs (D90, D91, D92)
    def set_knob(self, stem, knob, value, pc, channel, toggles, name="", fx=None):
        """A knob turned on the pedalboard (turns.py): the playing preset's setting, live.
        toggles: the CCs of the TONE3000 switches flipped since the preset loaded (pressed again
        after a reload, which resets them). name: the preset's, for HISTORY. fx: which of its effects
        play (fx.Pedal.on), None if unknown."""
        self._turn_seq = getattr(self, "_turn_seq", {})
        self._turn_seq[knob] = self._turn_seq.get(knob, 0) + 1
        self.actions.put(("knob", {"stem": stem, "knob": knob, "knobs": [knob], "value": value, "pc": pc,
                                   "channel": channel, "toggles": list(toggles), "fx": fx, "seq": self._turn_seq[knob],
                                   "mode": "turn", "name": name}))

    def reset_knobs(self, stem, knobs, pc, channel, toggles, name="", fx=None):
        """Knobs back as shipped (turns.reset_knobs, D92), heard like a turn. Turns of them still
        queued are dropped: the reset comes after them."""
        self._turn_seq = getattr(self, "_turn_seq", {})
        for k in knobs:
            self._turn_seq[k] = self._turn_seq.get(k, 0) + 1
        self.actions.put(("knob", {"stem": stem, "knob": knobs[0], "knobs": list(knobs), "value": None, "pc": pc,
                                   "channel": channel, "toggles": list(toggles), "fx": fx, "mode": "reset", "name": name}))

    def apply_knobs(self, stem, knobs, pc, channel, toggles, fx=None):
        """Knobs whose tone.csv cells an undo put back: the live preset patched and, if it's the one
        playing (pc not None), heard. Nothing is written to tone.csv or HISTORY."""
        self.actions.put(("knob", {"stem": stem, "knob": knobs[0], "knobs": list(knobs), "value": None, "pc": pc,
                                   "channel": channel, "toggles": list(toggles), "fx": fx, "mode": "apply"}))

    def preview_knob(self, knob, events):
        """A knob still turning (D97): its MIDI, heard now, nothing written. Only the newest of a
        knob's previews is sent; the turn's set_knob, queued at the release, comes after it."""
        with self._preview_lock:
            pending = knob in self._preview
            self._preview[knob] = list(events)
        if not pending:
            self.actions.put(("preview", knob))

    def _take_preview(self, knob):
        with self._preview_lock:
            return self._preview.pop(knob, None)

    def _newest_turn(self, arg):
        """Only the last of several queued turns of one knob is applied (a reload each would stack up)."""
        if arg.get("mode", "turn") != "turn":
            return True  # a reset or an undo always lands, in order
        return arg["seq"] == getattr(self, "_turn_seq", {}).get(arg["knob"], arg["seq"])

    def knob_status(self, arg, phase, detail="", **extra):
        self.on_status({"knob": {"knob": arg["knob"], "knobs": arg.get("knobs", [arg["knob"]]), "pc": arg["pc"],
                                 "value": arg["value"], "mode": arg.get("mode", "turn"), "phase": phase,
                                 "detail": detail, **extra}})

    def _write_knobs(self, arg):
        """tone.csv + the live preset for one queued turn, reset or undo -> (rig, {knob: moved}). A
        turn or reset is kept in HISTORY first (turns.record, before tone.csv is written)."""
        stem, names, mode = arg["stem"], arg.get("knobs") or [arg["knob"]], arg.get("mode", "turn")
        if mode == "apply":
            return turns.apply_knobs(stem, names)
        rig0 = next((r for r in t3k.load_rigs() if t3k.rig_stem(r) == stem), None)
        was = {k: turns.kb.value(rig0, k) for k in names} if rig0 else {}
        where = arg.get("name") or stem
        if mode == "reset":
            to = turns.kb.defaults(stem, names)
            moves = [f"{turns.LABEL.get(k, k)} {turns.say(k, was.get(k))} → {turns.say(k, to.get(k))}" for k in names
                     if turns.kb.off(k, was.get(k), to.get(k))]
            if not moves:  # already as shipped: nothing to write, nothing to undo
                rig = rig0
                return rig, {k: [] for k in names}
            entry = turns.record(stem, names, f"{where}: reset " + ", ".join(moves), pc=arg["pc"])
            rig, moved = turns.reset_knobs(stem, names)
        else:
            k = names[0]
            entry = turns.record(stem, names, f"{where}: {turns.LABEL.get(k, k)} {turns.say(k, was.get(k))} → "
                                 f"{turns.say(k, turns.kb.clamp(k, arg['value']))}", pc=arg["pc"])
            rig, m = turns.set_knob(stem, k, arg["value"])
            moved = {k: m}
        if entry:
            self.on_status({"knobHistory": entry})
        return rig, moved

    def _set_knob(self, arg, port, wait=2.5):
        """tone.csv + the live preset (turns.py), then make it heard. A DAW knob: its CC. A block
        inside TONE3000: reload the preset (its Program Change re-reads the file, D90) and press the
        flipped switches again once TONE3000 has logged the load. A block moved to the DAW: rigd's
        tail mix CC; under Qtractor it waits for the next start. pc None (an undo of a preset that
        isn't playing): the files only, heard when it next loads."""
        names = arg.get("knobs") or [arg["knob"]]
        for k in names:
            self._take_preview(k)  # a preview still queued is older than this: drop it
        reload = any(turns.how(k) == "reload" for k in names)
        self.knob_status(arg, "applying", "reloading the preset…" if reload and arg["pc"] is not None else "")
        rig, moved = self._write_knobs(arg)
        self.on_status({"knobRig": rig})
        if arg["pc"] is None:
            return self.knob_status(arg, "saved", "it plays when the preset next loads")
        send = lambda ev: subprocess.run(["aseqsend", "-p", port, *midi_hex(ev)], check=True)  # noqa: E731
        notes = []
        for k in names:
            if turns.how(k) == "cc":
                state = arg.get("fx") if qr.rig_host.RIGD else None
                if turns.is_fx(k) and not state:
                    notes.append("the effects play in rigd: it applies when rigd next starts")
                if msgs := turns.cc_messages(rig, k, arg["channel"], state):  # one burst
                    subprocess.run(["aseqsend", "-p", port, *[b for ev in msgs for b in midi_hex(ev)]], check=True)
        inside = [k for k in names if turns.how(k) == "reload" and len(moved.get(k, [])) < len(turns.kb.targets(rig, k))]
        if inside:  # a block plays inside TONE3000: one reload for all of them
            log = TONE3000_LOG
            mark = log.stat().st_size if log.exists() else 0
            send(("pc", arg["channel"], arg["pc"]))
            end, loaded = time.monotonic() + wait, False
            while time.monotonic() < end and not loaded:
                time.sleep(0.03)
                if log.exists():
                    with open(log, "rb") as fh:
                        fh.seek(mark)
                        loaded = b"Loaded preset:" in fh.read()
            for cc in arg["toggles"]:
                send(("cc", 0, cc, 127))
            if arg.get("fx") and qr.rig_host.RIGD:  # the reload put the effects back to the rhythm scene
                for ev in router_mod.fx_mod.restore_messages(arg["fx"]):
                    send(ev)
            if not loaded:
                notes.append(f"TONE3000 logged no reload in {wait:g} s")
        for k in names:
            if not moved.get(k):
                continue
            msgs = turns.tail_messages(rig, k, arg["channel"]) if qr.rig_host.RIGD else []
            for ev in msgs:
                send(ev)
            if not msgs:
                notes.append("its reverb runs in the DAW: it applies at the next start")
        # saved = tone.csv and the preset have it, but the sound isn't confirmed (it may need the next start)
        self.knob_status(arg, "saved" if notes else "live", "; ".join(dict.fromkeys(notes)))

    # ---------------------------------------------------------------- stop
    def stop(self):
        """Blocking: close the tuner, stop reading the FCB, save and quit Qtractor. Again after
        "done for today" (the window closed with the rig already down): nothing more to do."""
        if self.down:
            return
        self.stopping.set()
        if self.fcb and self.fcb.poll() is None:
            self.fcb.terminate()
        if self.router:
            self.router.stop()  # closes its ALSA client within 0.25 s
            self.router.closed.wait(2)
        if self.no_rig:
            self.down = True
            return
        self.status("stopping", f"Saving the session and closing {qr.rig_host.NAME}…" if not qr.rig_host.RIGD
                    else "Stopping rigd…")
        if self.tuning:
            qr.tuner_off(self.tuner_proc)
        subprocess.run(["systemctl", "--user", "stop", HELPER_UNIT], capture_output=True)
        try:
            qr.down()
        except SystemExit as e:
            self.status("error", str(e))
            if p := qr.pid():  # never leave a half-closed rig behind
                os.kill(p, signal.SIGKILL)
        self.down = True
