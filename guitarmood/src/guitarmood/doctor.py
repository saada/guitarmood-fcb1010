"""The doctor: everything GuitarMood knows about the rig's health, turned into one cause and one fix.

health.py, silence.py and drops.py already watch the sound (dropouts, USB, the preset log, the silence
taps), engine.py and the router say whether the rig and the pedal are up, and the rig's journal says
why rigd stopped. Each of those is a fact on its own, in its own corner of the screen. diagnose()
reads them all at once and answers the owner's real question, "why is there no sound?" or "why
does it crackle?", with at most one headline and one fix in plain words, the way the README's
"When something's off" table did on paper. Its order is the README's no-sound checklist as code:
the rig down, the interface gone, the guitar not patched in, the input muted, the tuner mute, the
volume pedal at the heel, then the rest.

Pure: facts in, a verdict out. doctor_bridge.py gathers the facts (and runs the fixes); the small
readers at the bottom (link_state, capture_state, journal_clue) turn pw-link, pw-dump and journalctl
text into facts, so tests feed them text.

Facts (a dict; anything missing is unknown, never a fault):
  engine, engine_detail   the app's engine: live | demo | starting | stopping | error
  rig_running             the host's process is up (health's rig dot)
  interface               {"present": bool, "name": "Scarlett 2i2 USB", "known": bool (seen this session)}
  usb                     health's usb part {"level", "detail"}
  links                   {"guitar_in": bool, "out": bool}: the guitar into the rig, the rig to the outputs
  capture                 {"found": bool, "muted": bool, "volume": 0..1}: the guitar input in PipeWire's mixer
  tuner                   SW10's mute is on
  volume_db               EXP B's Volume stage (None or under HEEL_DB = at the heel)
  in_db, out_db           the silence taps' levels now (dBFS), in_peak the loudest guitar block of the last 10 s
  silent                  the rig is silent under the playing guitar, block for block (silence.dead_now)
  silences                silences while playing in the last 2 minutes (drop log)
  fcb, fcb_detail, router, router_detail   the pedal's link (engine status)
  xruns, load, quantum, rig_quantum        health's audio part (dropouts in the last minute, % of the cycle)
  temp, throttled, top    the CPU's temperature, whether it throttled lately, the busiest processes [(name, %)]
  preset                  health's preset part {"level", "detail", "name"}
  disk                    health's disk part {"level", "free_gb"}
  fallback                today's part plays where the owner chose the Blood one: "host died", "host missing" (not
                          built), "router stopped", "router missing"
  journal                 the rig's journal, a telltale line (journal_clue) or ""
  asked                   the owner opened the doctor: a silent guitar input is worth naming then
"""

import json
import re

from .drops import BUSY_PCT, HOT_C, OURS
from .silence import IN_DB, OUT_DB

HEEL_DB = -40.0       # EXP B below this is "at the heel" (app.py's silence excuse uses the same line)
SILENT_IN_DB = -60.0  # the guitar input under this for 10 s: nothing is coming in (the gates sit at -60)
QUIET_OUT_DB = OUT_DB  # the rig's output under this while the guitar plays: no sound
LOW_VOLUME = 0.1      # the guitar input's mixer volume under this is as good as muted
XRUN_WARN = 1
LOAD_WARN = 90        # % of the cycle
TEMP_WARN = 95.0      # °C: named on its own (drops.HOT_C, 90, is the clue in a drop's context)
LEVELS = {"ok": 0, "warn": 1, "stop": 2}

# fix id -> the button's words (doctor_bridge.FIXES runs them)
ACTIONS = {
    "restart": "RESTART THE RIG",
    "relink": "RE-LINK THE PORTS",
    "open_input": "OPEN THE GUITAR INPUT",
    "tuner_off": "TURN THE TUNER OFF",
    "reconnect_pedal": "RECONNECT THE PEDAL",
    "reset_quantum": "PUT THE BUFFER BACK",
    "raise_buffer": "RAISE THE BUFFER",
    "reload_preset": "LOAD IT AGAIN",
}

# the causes the doctor can name, in the order it weighs them (a stop beats a warn; then this order)
CAUSES = ["rig_error", "rig_down", "interface", "guitar_link", "out_link", "input_muted", "tuner", "volume",
          "silence", "host_fallback", "router_fallback", "router", "fcb", "graph", "crackles", "load", "preset", "disk", "usb", "hot", "input_silent"]


def short_name(name):
    """'Scarlett 2i2 USB' -> 'The Scarlett 2i2'; '' -> 'The audio interface'."""
    name = re.sub(r"\s+USB$", "", (name or "").strip())
    return f"The {name}" if name else "The audio interface"


def _f(cause, level, headline, fix, action="", why=""):
    return {"cause": cause, "level": level, "headline": headline, "fix": fix, "action": action,
            "actionLabel": ACTIONS.get(action, ""), "why": why}


def _db(x):
    r = round(x)
    return "0 dB" if r == 0 else f"{r:+d} dB"


def _playing(f):
    peak = f.get("in_peak")
    return peak is not None and peak >= IN_DB


# ---------------------------------------------------------------- the rules, one per cause
def _rig(f):
    eng = f.get("engine")
    clue = f.get("journal") or ""
    if eng == "error":
        detail = (f.get("engine_detail") or "").strip().rstrip(".")
        why = clue or detail
        return _f("rig_error", "stop", "The rig didn't start",
                  (f"{why}. " if why else "") + "Try it again: GuitarMood restarts and brings the rig back up.",
                  "restart", why=detail)
    if eng == "live" and f.get("rig_running") is False:
        return _f("rig_down", "stop", "The rig stopped",
                  (f"{clue}. " if clue else "") + "Restart it: GuitarMood comes back on the sound you were playing.",
                  "restart")
    return None


def _interface(f):
    i = f.get("interface") or {}
    if i.get("present") is False:
        who = short_name(i.get("name"))
        level = "warn" if f.get("engine") == "demo" else "stop"  # view only: nothing was going to sound
        if i.get("known"):
            return _f("interface", level, f"{who} is unplugged",
                      "Plug its USB cable back in (or the hub it's on). The rig picks it up again; if it stays silent, restart the rig.")
        return _f("interface", level, "No audio interface found",
                  "Plug in the Scarlett's USB cable. The guitar goes in Input 2, the headphones in its socket.")
    return None


def _links(f):
    if not f.get("rig_running"):
        return None
    ln = f.get("links") or {}
    if ln.get("guitar_in") is False:
        return _f("guitar_link", "stop", "The guitar isn't patched into the rig",
                  "Nothing feeds the rig's guitar input. Re-link it: the Scarlett's Input 2 goes back into the rig.", "relink")
    if ln.get("out") is False:
        return _f("out_link", "stop", "The rig isn't patched to the headphones",
                  "The rig's output reaches nothing. Re-link it to the Scarlett's outputs.", "relink")
    return None


def _capture(f):
    c = f.get("capture") or {}
    if not c.get("found"):
        return None
    if c.get("muted"):
        return _f("input_muted", "stop", "The guitar input is muted",
                  "Linux's mixer has the Scarlett's Input 2 muted, so nothing reaches the rig. Open it again.", "open_input")
    v = c.get("volume")
    if v is not None and v < LOW_VOLUME:
        return _f("input_muted", "stop", "The guitar input is turned down",
                  f"Linux's mixer has the Scarlett's Input 2 at {round(v * 100)} %. Open it back to 100 %.", "open_input")
    return None


def _tuner(f):
    if f.get("tuner"):
        return _f("tuner", "warn", "Tuner mute is on: press SW10",
                  "SW10's tuner mutes the rig while you tune. Press SW10 again (or T) to play.", "tuner_off")
    return None


def _volume(f):
    v = f.get("volume_db", 0.0)
    if "volume_db" in f and (v is None or v < HEEL_DB):
        level = "stop" if _playing(f) and not f.get("tuner") else "warn"  # tuning: SW10's mute says it first
        return _f("volume", level, "EXP B is at the heel: rock it forward",
                  "The volume pedal is down, so the rig is silent. Rock EXP B toward the toe: full toe is the rig's level.")
    return None


def _silence(f):
    """The guitar comes in and nothing goes out, with none of the causes above (the tuner's mute and the
    volume pedal are the owner's own silences: their rules name them)."""
    v = f.get("volume_db", 0.0)
    if f.get("tuner") or ("volume_db" in f and (v is None or v < HEEL_DB)):
        return None
    now = bool(f.get("silent"))
    n = f.get("silences") or 0
    if not now and not n:
        return None
    p = f.get("preset") or {}
    if p.get("level") == "warn":
        return _f("silence", "stop", "No sound: the preset didn't load",
                  (p.get("detail") or "TONE3000 logged nothing") + ". Load it again; if it stays silent, restart the rig.",
                  "reload_preset")
    what = "The guitar comes in but nothing comes out" if now else \
        f"The rig went silent {n} time{'s' if n != 1 else ''} while you played"
    return _f("silence", "stop" if now else "warn", what,
              "Not the tuner, not the volume pedal, and every port is linked: a plugin or the rig stuck. Restart the rig.",
              "restart")


def _host_fallback(f):
    """The Blood host was chosen and the Rust one plays (rig-host/blood-host.sh). It sounds, so it's no stop."""
    for word, head in (("host died", "The Blood host died: today's plays"), ("host missing", "The Blood host isn't built: today's plays")):
        if word in (f.get("fallback") or ()):
            return _f("host_fallback", "warn", head,
                      "Play on: it's the rig you know. To try the Blood one again, close GuitarMood and run, in its folder: "
                      "uv run qtractor_rig.py host blood. To stay with today's: host rigd.")
    return None


def _router_fallback(f):
    """The Blood router was chosen and the Python one plays (blood_router.py)."""
    if "router stopped" in (f.get("fallback") or ()):
        return _f("router_fallback", "warn", "The Blood router stopped three times: today's plays",
                  "The pedal works as before. To try the Blood one again, close GuitarMood and open it. "
                  "To stay with today's, run in its folder: uv run qtractor_rig.py router python.")
    if "router missing" in (f.get("fallback") or ()):
        return _f("router_fallback", "warn", "The Blood router isn't built: today's plays",
                  "The pedal works as before. To build the Blood one, close GuitarMood and run, in its folder: uv run qtractor_rig.py router blood.")
    return None


def shows_banner(v):
    """Over whatever page is up: what stops the sound, and a part that isn't the one the owner chose."""
    return v["level"] == "stop" or v["cause"].endswith("_fallback")


def _pedal(f):
    if f.get("engine") not in ("live", "demo"):
        return None
    if f.get("router") is False:
        d = (f.get("router_detail") or "").strip()
        return _f("router", "warn", "The pedal isn't reaching the rig",
                  "The FCB router stopped" + (f" ({d})" if d else "") + ". Reconnect it: the pedal works again in two seconds.",
                  "reconnect_pedal")
    if f.get("fcb") is False:
        return _f("fcb", "warn", "The FCB1010 is unplugged",
                  "Plug in its USB MIDI cable. The keys and the screen still play the rig meanwhile.")
    return None


def _graph(f):
    q, rq = f.get("quantum") or 0, f.get("rig_quantum") or 0
    if q and rq and q != rq:
        n = f.get("xruns") or 0
        lead = f"Crackles: {n} drop{'s' if n != 1 else ''} in the last minute" if n else "The audio buffer changed"
        return _f("graph", "warn", lead,
                  f"Another app set it to {q} samples; the rig runs at {rq}. Put it back.", "reset_quantum")
    return None


def _crackles(f):
    n = f.get("xruns") or 0
    if n < XRUN_WARN:
        return None
    head = f"Crackles: {n} drop{'s' if n != 1 else ''} in the last minute"
    busy = [(name, pct) for name, pct in (f.get("top") or []) if pct >= BUSY_PCT and name not in OURS]
    t = f.get("temp")
    if busy:
        name, pct = busy[0]
        return _f("crackles", "warn", head, f"{name} is using {pct} % CPU: close it (or its busiest tab).")
    if f.get("throttled") or (t is not None and t >= HOT_C):
        return _f("crackles", "warn", head,
                  f"The laptop is at {t:.0f} °C and slowing down: plug it in, give it air, close what you don't need."
                  if t is not None else "The CPU slowed down for heat: plug it in, give it air.")
    load = f.get("load")
    if load is not None and load >= LOAD_WARN:
        return _f("crackles", "warn", head, f"The rig uses {load} % of each cycle. Raise the buffer: a little more latency, no crackles.",
                  "raise_buffer")
    return _f("crackles", "warn", head, "No one cause stands out. Raise the buffer: a little more latency, no crackles.",
              "raise_buffer")


def _load(f):
    load = f.get("load")
    if load is not None and load >= LOAD_WARN and not f.get("xruns"):
        return _f("load", "warn", "The rig is near its limit",
                  f"It uses {load} % of each cycle: one busy moment and it crackles. Raise the buffer.", "raise_buffer")
    return None


def _preset(f):
    p = f.get("preset") or {}
    if p.get("level") == "warn":
        return _f("preset", "warn", "The last preset didn't load", (p.get("detail") or "") + ". Load it again.", "reload_preset")
    return None


def _disk(f):
    d = f.get("disk") or {}
    if d.get("level") in ("warn", "bad"):
        gb = d.get("free_gb")
        return _f("disk", "warn", f"Only {gb:g} GB free" if gb is not None else "The disk is nearly full",
                  "Takes and recordings stop when it fills. Delete old Takes or recordings.")
    return None


def _usb(f):
    u = f.get("usb") or {}
    if u.get("level") in ("warn", "bad") and (f.get("interface") or {}).get("present") is not False:
        return _f("usb", "warn", "USB trouble near the Scarlett",
                  (u.get("detail") or "") + ". A loose cable or an underpowered hub: plug it straight into the laptop.")
    return None


def _hot(f):
    t = f.get("temp")
    if t is not None and t >= TEMP_WARN and not f.get("xruns"):
        return _f("hot", "warn", f"The laptop is at {t:.0f} °C",
                  "It slows down to cool off, and the rig crackles when it does. Plug it in and give it air.")
    return None


def _input_silent(f):
    """Asked "why no sound?" with the rig up and the guitar input flat: the cable, the knob or the gain."""
    if not f.get("asked") or not f.get("rig_running"):
        return None
    peak = f.get("in_peak")
    if peak is not None and peak < SILENT_IN_DB:
        return _f("input_silent", "warn", "No sound: the guitar input is silent",
                  "Nothing comes in from the guitar. Check the cable, the guitar's volume knob, and the Scarlett's "
                  "Input 2: INST on, the gain knob past 12 o'clock.")
    return None


RULES = [_rig, _interface, _links, _capture, _tuner, _volume, _silence, _host_fallback, _router_fallback, _pedal, _graph, _crackles, _load, _preset,
         _disk, _usb, _hot, _input_silent]


# ---------------------------------------------------------------- what was checked
def _check(name, level, words):
    return {"name": name, "level": level, "words": words}


def checks(f):
    """Every check, in words: 'what I checked'. level: ok | warn | bad | off (not measured)."""
    out = []
    eng, run = f.get("engine"), f.get("rig_running")
    if eng == "demo":
        out.append(_check("The rig", "off", "view only: GuitarMood didn't start the rig"))
    elif eng == "error":
        out.append(_check("The rig", "bad", "didn't start" + (f": {f['engine_detail']}" if f.get("engine_detail") else "")))
    elif eng in ("starting", "stopping"):
        out.append(_check("The rig", "warn", eng))
    elif run is not None:
        out.append(_check("The rig", "ok" if run else "bad", "running" if run else "not running"))
    i = f.get("interface") or {}
    if "present" in i:
        out.append(_check("Audio interface", "ok" if i["present"] else "bad",
                          (i.get("name") or "found") + " on USB" if i["present"] else "not on USB"))
    ln = f.get("links") or {}
    for key, name, ok, bad in (("guitar_in", "Guitar into the rig", "linked", "nothing linked"),
                               ("out", "Rig to the headphones", "linked", "nothing linked")):
        if key in ln and ln[key] is not None:
            out.append(_check(name, "ok" if ln[key] else "bad", ok if ln[key] else bad))
    c = f.get("capture") or {}
    if c.get("found"):
        v = c.get("volume")
        bad = c.get("muted") or (v is not None and v < LOW_VOLUME)
        out.append(_check("Input in the mixer", "bad" if bad else "ok",
                          "muted" if c.get("muted") else f"{round(v * 100)} %" if v is not None else "open"))
    elif "capture" in f:
        out.append(_check("Input in the mixer", "warn", "not found in PipeWire"))
    if f.get("in_peak") is not None:
        p = f["in_peak"]
        out.append(_check("Guitar signal", "ok" if p >= SILENT_IN_DB else "warn",
                          f"{p:.0f} dBFS at its loudest in 10 s" if p >= SILENT_IN_DB else "silent for 10 s"))
    else:
        out.append(_check("Guitar signal", "off", "not measured: the rig is off" if not run else "not measured"))
    if f.get("out_db") is not None:
        o = f["out_db"]
        out.append(_check("Rig output", "bad" if f.get("silent") else "ok", f"{o:.0f} dBFS now"))
    if "tuner" in f:
        out.append(_check("Tuner mute (SW10)", "warn" if f["tuner"] else "ok", "on: the rig is muted" if f["tuner"] else "off"))
    if "volume_db" in f:
        v = f["volume_db"]
        heel = v is None or v < HEEL_DB
        out.append(_check("Volume pedal (EXP B)", "warn" if heel else "ok", "at the heel: silent" if heel else _db(v)))
    if f.get("silences"):
        out.append(_check("Silences while playing", "warn", f"{f['silences']} in the last 2 minutes"))
    if f.get("router") is not None or f.get("fcb") is not None:
        bad = f.get("router") is False or f.get("fcb") is False
        out.append(_check("The pedal", "bad" if bad else "ok",
                          "the FCB router is down" if f.get("router") is False else
                          "the FCB1010 isn't connected" if f.get("fcb") is False else "connected and routed"))
    if f.get("xruns") is not None:
        n = f["xruns"]
        out.append(_check("Dropouts", "warn" if n >= XRUN_WARN else "ok", f"{n} in the last minute"))
    if f.get("load") is not None:
        out.append(_check("The rig's load", "warn" if f["load"] >= LOAD_WARN else "ok", f"{f['load']} % of each cycle"))
    if f.get("quantum"):
        q, rq = f["quantum"], f.get("rig_quantum") or 0
        out.append(_check("Audio buffer", "warn" if rq and q != rq else "ok",
                          f"{q} samples" + (f", the rig's is {rq}" if rq and q != rq else ", as the rig wants")))
    t = f.get("temp")
    if t is not None:
        busy = [(n, p) for n, p in (f.get("top") or []) if n not in OURS][:1]
        out.append(_check("CPU", "warn" if t >= HOT_C or f.get("throttled") else "ok",
                          f"{t:.0f} °C" + (", throttled" if f.get("throttled") else "")
                          + (f", {busy[0][0]} is using {busy[0][1]} %" if busy else "")))
    p = f.get("preset") or {}
    if p.get("level") in ("ok", "warn"):
        out.append(_check("Preset", p["level"], p.get("detail") or ("loaded" if p["level"] == "ok" else "didn't load")))
    d = f.get("disk") or {}
    if d.get("free_gb") is not None:
        out.append(_check("Disk", "ok" if d.get("level") == "ok" else "warn", f"{d['free_gb']:g} GB free"))
    u = f.get("usb") or {}
    if u.get("level") in ("warn", "bad"):
        out.append(_check("USB", "warn" if u["level"] == "warn" else "bad", u.get("detail") or "trouble"))
    if "journal" in f:
        out.append(_check("The rig's journal", "warn" if f["journal"] else "ok", f["journal"] or "no errors"))
    return out


def chain(f):
    """The signal chain, guitar to headphones, and where the sound stops: [{stage, level, words}]."""
    playing = _playing(f)
    stages = []
    peak = f.get("in_peak")
    stages.append({"stage": "GUITAR", "words": "—" if peak is None else f"{peak:.0f} dB" if peak >= SILENT_IN_DB else "silent",
                   "level": "off" if peak is None else "ok" if peak >= SILENT_IN_DB else "warn"})
    c = f.get("capture") or {}
    ln = f.get("links") or {}
    into = "bad" if (c.get("muted") or ln.get("guitar_in") is False) else "ok" if c.get("found") or ln.get("guitar_in") else "off"
    stages.append({"stage": "INPUT", "words": "muted" if c.get("muted") else "not linked" if ln.get("guitar_in") is False else
                   "open" if into == "ok" else "—", "level": into})
    run = f.get("rig_running")
    stages.append({"stage": "RIG", "words": "running" if run else "stopped" if run is False else "—",
                   "level": "ok" if run else "bad" if run is False and f.get("engine") != "demo" else "off"})
    if "tuner" in f:
        stages.append({"stage": "TUNER", "words": "MUTE" if f["tuner"] else "off", "level": "bad" if f["tuner"] else "ok"})
    if "volume_db" in f:
        v = f["volume_db"]
        heel = v is None or v < HEEL_DB
        stages.append({"stage": "VOLUME", "words": "heel" if heel else _db(v), "level": "bad" if heel else "ok"})
    o = f.get("out_db")
    stages.append({"stage": "OUT", "words": "—" if o is None else f"{o:.0f} dB" if o >= QUIET_OUT_DB else "silent",
                   "level": "off" if o is None else "ok" if o >= QUIET_OUT_DB else "bad" if f.get("silent") else "off"})
    return stages


def diagnose(f):
    """-> {level: ok|warn|stop, cause, headline, fix, action, actionLabel, findings[], checks[], chain[]}.
    At most one headline: the first stop, else the first warn, in CAUSES order."""
    found = [x for rule in RULES if (x := rule(f))]
    found.sort(key=lambda x: (-LEVELS[x["level"]], CAUSES.index(x["cause"])))
    top = found[0] if found else None
    if top is None:
        eng = f.get("engine")
        head = {"demo": "View only: the rig is off", "starting": "Starting the rig…", "stopping": "Stopping the rig…",
                None: "Checking…"}.get(eng, "All good: the rig is sounding")
        out = {"level": "ok", "cause": "", "headline": head, "fix": "", "action": "", "actionLabel": "", "why": ""}
    else:
        out = dict(top)
    out["findings"] = found
    out["checks"] = checks(f)
    out["chain"] = chain(f)
    return out


# ---------------------------------------------------------------- readers: tool output -> facts
def link_state(pairs, guitar_in, rig_out, ignore=("guitarmood-silence",)):
    """pw-link -l pairs [(out, in)] -> {"guitar_in": bool, "out": bool}: something (not our own taps)
    feeds the rig's guitar input, and the rig's output ports reach something (not our taps)."""
    mine = lambda p: p.startswith(ignore)  # noqa: E731
    fed = any(b == guitar_in and not mine(a) for a, b in pairs)
    outs = set(rig_out)
    heard = any(a in outs and not mine(b) for a, b in pairs)
    return {"guitar_in": fed, "out": heard}


def capture_state(objects, description):
    """pw-dump objects -> the guitar input's node in PipeWire's mixer: {"found", "id", "muted", "volume"}.
    volume is the loudest channel, linear 0..1 as PipeWire stores it (wpctl shows the cube root)."""
    for o in objects:
        info = o.get("info") or {}
        p = info.get("props") or {}
        if o.get("type") == "PipeWire:Interface:Node" and p.get("node.description") == description \
                and p.get("media.class") == "Audio/Source":
            props = ((info.get("params") or {}).get("Props") or [{}])
            muted, vol = None, None
            for pr in props:
                if "mute" in pr:
                    muted = bool(pr["mute"])
                vols = pr.get("channelVolumes") or ([pr["volume"]] if "volume" in pr else None)
                if vols:
                    vol = max(float(v) for v in vols)
            return {"found": True, "id": o.get("id"), "muted": bool(muted), "volume": vol}
    return {"found": False}


TELLTALES = [  # rigd's and Qtractor's journal lines worth repeating, and how to say them
    (re.compile(r"no guitar port linked"), "rigd found no guitar port to link"),
    (re.compile(r"can't link (\S+) -> (\S+)"), "rigd couldn't link {0} to {1}"),
    (re.compile(r"panicked at"), "rigd crashed"),
    (re.compile(r"(?i)did not come up"), "the rig didn't come up in time"),
    (re.compile(r"(?i)main process exited, code=(\w+), status=(\S+)"), "the rig exited ({1})"),
    (re.compile(r"(?i)failed to (?:load|instantiate) (.+)"), "a plugin failed to load: {0}"),
]


def journal_clue(lines):
    """The newest telltale in the rig's journal (journalctl -o cat lines), in words, or ''."""
    for line in reversed(list(lines)):
        for pat, words in TELLTALES:
            if m := pat.search(line):
                return words.format(*[g.strip()[:60] for g in m.groups()])
    return ""


def load_overrides(path):
    """GUITARMOOD_DOCTOR_FACTS: facts from a JSON file laid over the live ones (the audit's fixtures and the
    confusion bench simulate a fault this way; nothing on the machine is touched)."""
    try:
        data = json.loads(open(path).read())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}
