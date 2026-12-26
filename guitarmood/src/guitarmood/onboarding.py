"""SETUP: one ordered checklist from a new laptop to a first scored pass and a kept Take (experiments
D70; one list since the doctor and setup rethink, audit #13).

Three groups, in order: TO PLAY (real-time audio, the audio interface, the pedal, the guitar, a sound
check), TO LEARN (a song, its Backing, a Section, a scored pass) and TO FILM (cameras, a kept Take,
YouTube, the phone), then TONE3000. Each step is ticked from what is on the machine, never from a flag
the owner sets: the session's real-time limit, the USB sound cards in sysfs, the FCB setup state, the
active guitar's profile, the songs and Backings in RECORDS, the Section library, Practice's pass log,
the Takes, angles.json, YouTube's saved token and TONE3000's sign-in file (only whether it holds a token:
its values are never read out). The sound check ticks when the doctor hears the guitar go in and the
rig's sound come out (doctor_bridge.py writes it here).

The flags file (onboarding.json, beside the FCB setup state) keeps only what the owner chose: the footer
chip hidden, the steps skipped, whether SETUP was seen (the first run lands there), and the sound check.

steps() only lists folders, stats files and reads a few small JSON files (the pass log is read
again only when it changes), so the panel can call it every few seconds.
"""

import json
import os
import resource
import time
from dataclasses import dataclass, field
from pathlib import Path

from .board import qr  # noqa: F401 - puts the rig repo on sys.path

import guitars  # noqa: E402

AUDIO = {".mp3", ".flac", ".wav", ".m4a", ".ogg", ".opus", ".aac", ".aiff"}  # studio.AUDIO


@dataclass
class Paths:
    fcb: Path             # fcb_setup.state_path(): the pedal's one-time setup
    guitars: Path         # guitars.user_dir(): saved profiles and `active`
    records: Path         # studio.RECORDS: the songs, backing/, stems/
    section: Path         # practice.SECTION: sections/, practice-log.jsonl, takes/ and backing-queue/ beside it
    remote_cache: Path    # remote.cache_dir(): the phone's copies of Takes
    shipped: Path = field(default=guitars.SHIPPED)
    angles: Path = None   # angles.json (the cameras); None: beside the Section
    youtube: Path = None  # youtube.config_dir(): its saved token; None: GUITARMOOD_YOUTUBE
    t3k: Path = None      # TONE3000's sign-in file; None: TONE3000_AUTH

    def __post_init__(self):
        if self.angles is None:
            self.angles = self.section.with_name("angles.json")
        if self.youtube is None:
            self.youtube = Path(os.environ.get("GUITARMOOD_YOUTUBE", "~/.config/guitarmood/youtube")).expanduser()
        if self.t3k is None:
            self.t3k = Path(os.environ.get("TONE3000_AUTH") or "~/.config/guitarmood/tone3000.json").expanduser()

    @classmethod
    def default(cls):
        import practice
        import studio
        from . import fcb_setup, remote
        return cls(fcb=fcb_setup.state_path(), guitars=guitars.user_dir(), records=studio.RECORDS,
                   section=practice.SECTION, remote_cache=remote.cache_dir())


def dismiss_path(paths=None):
    """The chip's one flag, next to the FCB setup state."""
    if env := os.environ.get("GUITARMOOD_ONBOARDING"):
        return Path(env).expanduser()
    fcb = paths.fcb if paths else Path(os.environ.get("GUITARMOOD_FCB_SETUP", "~/.config/guitarmood/fcb-setup.json")).expanduser()
    return fcb.with_name("onboarding.json")


def flags(paths=None):
    """The owner's choices: {"dismissed", "skipped": [ids], "seen", "heard": {...}} (any may be missing)."""
    try:
        d = json.loads(dismiss_path(paths).read_text())
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def _set_flags(paths=None, **kw):
    d = {**flags(paths), **kw}
    p = dismiss_path(paths)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d) + "\n")
    os.replace(tmp, p)


def dismissed(paths=None):
    return bool(flags(paths).get("dismissed"))


def set_dismissed(on, paths=None):
    _set_flags(paths, dismissed=bool(on))


def set_skipped(step_id, on, paths=None):
    """Skip a step (it stops being next and counts as settled), or take it back."""
    skipped = [s for s in flags(paths).get("skipped", []) if s != step_id] + ([step_id] if on else [])
    _set_flags(paths, skipped=skipped)


def set_seen(paths=None):
    if not flags(paths).get("seen"):
        _set_flags(paths, seen=True)


def set_heard(in_db, paths=None):
    """The doctor heard the guitar go in (at in_db dBFS) and the rig's sound come out: the sound check."""
    _set_flags(paths, heard={"in_db": in_db, "at": time.strftime("%Y-%m-%d %H:%M")})


def _json(path):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return None


def _plural(n, word, many=None):
    return f"{n} {word if n == 1 else (many or word + 's')}"


# ------------------------------------------------------------------ one function per step
def rt_limit():
    """The session's real-time priority ceiling (RLIMIT_RTPRIO): 0 when real-time isn't allowed."""
    try:
        return resource.getrlimit(resource.RLIMIT_RTPRIO)[1]
    except (OSError, ValueError, AttributeError):
        return 0


def interfaces():
    """USB sound cards that aren't cameras: {port: name} (drops.usb_audio_devices, sysfs only)."""
    from . import drops
    return drops.usb_audio_devices()


def realtime(p):
    lim = rt_limit()
    if lim == resource.RLIM_INFINITY or lim > 0:
        return True, "allowed" + (f" (priority up to {lim})" if 0 < lim < 1000 else "")
    return False, "not allowed yet: the rig would crackle"


def interface(p):
    found = interfaces()
    if found:
        return True, " and ".join(sorted(set(found.values()))) + " on USB"
    return False, "no audio interface on USB"


def soundcheck(p):
    h = flags(p).get("heard")
    if isinstance(h, dict):
        return True, f"heard the guitar at {h.get('in_db', '?')} dBFS and the rig's sound" + (f" · {h['at']}" if h.get("at") else "")
    return False, "not heard yet: with the rig on, play a chord"


def cameras(p):
    d = _json(p.angles)
    n = len(d) if isinstance(d, list) else len(d.get("angles", [])) if isinstance(d, dict) else 0
    return n > 0, _plural(n, "camera") if n else "no cameras yet: Takes record the sound only"


def youtube(p):
    if (p.youtube / "token.json").is_file():
        return True, "signed in (a saved sign-in)"
    if (p.youtube / "client_secret.json").is_file():
        return False, "the client secret is saved: sign in once"
    return False, "not signed in: uploads wait until you do"


def tone3000(p):
    d = _json(p.t3k)
    ok = isinstance(d, dict) and bool(d.get("access_token") or d.get("refresh_token"))
    return ok, "connected" if ok else "not connected: only VIBE's new sounds need it"


def pedal(p):
    st = _json(p.fcb)
    how = (st or {}).get("how", "")
    detail = {"guide": "set up with the guide's press test", "owner": "marked as already set up",
              "pressed": "the pedal speaks GuitarMood's layout"}.get(how, "set up") if st else "not set up yet"
    return bool(st), detail


def guitar(p):
    """Done once a guitar is picked (`active` written) and it is the reference or has a calibration."""
    active = p.guitars / "active"
    gid = active.read_text().strip() if active.is_file() else ""
    if not gid:
        return False, "nothing picked yet: the JP70 reference plays until you pick yours"
    raw = _json(p.guitars / f"{gid}.json") or _json(p.shipped / f"{gid}.json")
    if raw is None:
        return False, f"the picked guitar ({gid}) has no profile"
    g = guitars.resolve(raw)
    name = g.get("name", gid)
    if gid == guitars.REFERENCE:
        return True, f"{name}, the reference: no calibration needed"
    if g.get("calibration"):
        return True, f"{name}, calibrated" + (f" ({g['voice']})" if g.get("voice") else "")
    return False, f"{name} picked, not calibrated yet"


def _songs(p):
    return [f for f in p.records.iterdir() if f.is_file() and f.suffix.lower() in AUDIO] if p.records.is_dir() else []


def song(p):
    n = len(_songs(p))
    return n > 0, _plural(n, "song") if n else "no songs yet"


def backing(p):
    songs = {f.stem for f in _songs(p)}
    folder = p.records / "backing"
    ready = {f.name.split(".")[0] for f in folder.glob("*.flac")} & songs if folder.is_dir() else set()
    queue = p.section.parent / "backing-queue"
    waiting = sum(1 for j in queue.glob("*.json") if (_json(j) or {}).get("state") in ("waiting", "running", "paused")) \
        if queue.is_dir() else 0
    parts = [f"{len(ready)} of {_plural(len(songs), 'song')} ready"] if songs else ["add a song first"]
    if waiting:
        parts.append(f"{waiting} rendering (waits while the rig plays)")
    return bool(ready), " · ".join(parts)


def section(p):
    n = sum(1 for _ in (p.section.parent / "sections").glob("*.json"))
    return n > 0, _plural(n, "Section") if n else "no Sections yet"


_log_cache = {}


def _passes(log):
    """(passes logged, scored, best score) from practice-log.jsonl, re-read only when it changes."""
    try:
        s = log.stat()
    except OSError:
        return 0, 0, None
    key = (str(log), s.st_size, s.st_mtime_ns)
    if key not in _log_cache:
        n = scored = 0
        best = None
        try:
            lines = log.read_text().splitlines()
        except OSError:
            lines = []
        for line in lines:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            n += 1
            if isinstance(e.get("score"), (int, float)):
                scored += 1
                best = e["score"] if best is None else max(best, e["score"])
        _log_cache.clear()
        _log_cache[key] = (n, scored, best)
    return _log_cache[key]


def scored_pass(p):
    n, scored, best = _passes(p.section.with_name("practice-log.jsonl"))
    if not scored:
        return False, (f"{_plural(n, 'pass')} logged, none scored yet" if n else "no passes yet")
    return True, f"{_plural(scored, 'scored pass', 'scored passes')} · best {best:g}"


def take(p):
    root = p.section.with_name("takes")
    sections = [d for d in root.iterdir() if d.is_dir() and not d.is_symlink()] if root.is_dir() else []
    kept = sum(1 for d in sections if (d / "keeper").is_symlink())
    recorded = sum(1 for d in sections for t in d.iterdir() if t.is_dir() and not t.is_symlink() and (t / "take.json").is_file())
    if kept:
        return True, f"{_plural(kept, 'Section')} with a kept Take · {_plural(recorded, 'Take')}"
    if recorded:  # recorded but none kept: keep one in TAKES
        return False, f"{_plural(recorded, 'Take')} recorded, none kept yet", "takes", "TAKES"
    return False, "no Takes yet"


def phone(p, live_clients=0):
    if live_clients:
        return True, f"{_plural(live_clients, 'phone')} connected now"
    heard = any(p.remote_cache.glob("*.m4a")) if p.remote_cache.is_dir() else False
    return heard, "a phone has played a Take" if heard else "not used yet"


# ------------------------------------------------------------------ the list
GROUPS = {"play": "TO PLAY", "learn": "TO LEARN", "film": "TO FILM", "more": "MORE"}

# id, group, title, why (one line), how (what to do, for the step's own screen), the panel its button
# opens ("" = none: the screen says how), its label, required, how it's checked
# (-> done, detail[, another panel, its label])
STEPS = [
    ("realtime", "play", "Real-time audio", "The rig needs real-time priority, or it crackles under load.",
     "In a terminal: sudo pacman -S realtime-privileges, then sudo usermod -aG realtime $USER. Log out and back in, "
     "then open GuitarMood again: this ticks itself.", "", "", True, realtime),
    ("interface", "play", "Plug in the audio interface", "The Scarlett carries the guitar in and the rig's sound out.",
     "Guitar into Input 2 with INST on, headphones into the headphone socket, USB into the laptop (not a hub, if you can).",
     "", "", True, interface),
    ("pedal", "play", "Set up the FCB1010", "Put GuitarMood's layout on the pedal, once, so every switch reaches the rig.",
     "A five-minute guide: pick the MIDI cable, send the layout, save it on the pedal, calibrate the expression pedals.",
     "fcb", "PEDAL SETUP", True, pedal),
    ("guitar", "play", "Pick your guitar", "A guitar other than the JP70 gets a match from a minute of playing, so it hits the presets the same.",
     "Pick the guitar you play. A new one plays a minute of chords and riffs, and GuitarMood matches it to the JP70.",
     "guitars", "GUITARS", True, guitar),
    ("soundcheck", "play", "Sound check", "Hear the rig: the guitar goes in, the sound comes out.",
     "With the rig on, play a chord. The doctor shows the signal from the guitar to your headphones, and names "
     "the one thing to fix if it stops.", "doctor", "OPEN THE DOCTOR", True, soundcheck),
    ("song", "learn", "Add a song", "Drop the record you want to learn into STUDIO.",
     "STUDIO: + ADD SONG, then pick a file you own.", "studio", "STUDIO", True, song),
    ("backing", "learn", "Let its Backing render", "Demucs takes the guitar out (about five minutes a song, only while the rig is off).",
     "It renders by itself the next time the rig is off (when you close GuitarMood).", "studio", "STUDIO", True, backing),
    ("section", "learn", "Save a Section", "Mark the bars you want to learn; Practice loops them with a two-bar run-in.",
     "In STUDIO, pick the song, mark where the part starts and ends, name it and SAVE & PRACTICE.",
     "studio", "STUDIO", True, section),
    ("pass", "learn", "Play a scored pass", "Every pass through the Section gets a score.",
     "Go UP to bank 9 (LEARN) and press SW1: play along, and the score shows after each pass.",
     "shorts", "LEARN", True, scored_pass),
    ("cameras", "film", "Add a camera", "A Take films the Section too: the fretboard, your picking hand, the room.",
     "In Cameras, add a phone (it streams over Wi-Fi) or a USB camera, and see its picture.",
     "cameras", "Cameras", False, cameras),
    ("take", "film", "Record a Take and keep it", "A Take is the Section at full speed, with the cameras.",
     "FILM (bank 8): SW1 starts three Takes, and the best is kept.", "shorts", "LEARN", True, take),
    ("youtube", "film", "Sign in to YouTube", "So a finished Short uploads from GuitarMood (always private first).",
     "TAKES has the sign-in. The first time needs a Google Cloud client secret: README, \"Publishing a Short\".",
     "takes", "TAKES", False, youtube),
    ("phone", "film", "Drive it from your phone", "Practice from the music stand: scan the code, and the phone is a remote.",
     "LEARN, then PHONE: scan the code with the phone's camera.", "phone", "PHONE", False, None),
    ("tone3000", "more", "Connect TONE3000", "Only for building new sounds with VIBE: the presets you have play without it.",
     "VIBE: CONNECT, and sign in in the browser.", "vibe", "VIBE", False, tone3000),
]

GOOD_TO_KNOW = [
    {"key": "I", "title": "PIPELINE", "why": "Every song from imported to a public Short, and the one thing to do next for each.",
     "action": "pipeline"},
    {"key": "H","title": "HISTORY", "why": "Every change GuitarMood makes can be undone (Ctrl+Z).", "action": "history"},
    {"key": "V", "title": "VIBE", "why": "Describe a tone in words, or tune the one you're playing.", "action": "vibe"},
    {"key": "", "title": "Cameras", "why": "Add camera angles, and every Take films the Section too.", "action": "cameras"},
]


def steps(paths=None, live_clients=0):
    """-> [{id, group, groupTitle, title, why, how, done, skipped, detail, action, label, required, next}], in
    order. `next` marks the first required step neither done nor skipped (the one the panel opens on)."""
    p = paths or Paths.default()
    skipped = set(flags(p).get("skipped", []))
    out = []
    for sid, group, title, why, how, action, label, required, check in STEPS:
        try:
            done, detail, *where = check(p) if check else phone(p, live_clients)
        except OSError as e:  # one unreadable folder never hides the rest
            done, detail, where = False, f"couldn't read it: {e}", []
        action, label = where or (action, label)
        out.append({"id": sid, "group": group, "groupTitle": GROUPS[group], "title": title, "why": why, "how": how,
                    "done": bool(done), "skipped": sid in skipped and not done, "detail": detail,
                    "action": action, "label": label, "required": required, "next": False})
    nxt = next((s for s in out if s["required"] and not s["done"] and not s["skipped"]), None)
    if nxt:
        nxt["next"] = True
    return out


def summary(rows):
    req = [s for s in rows if s["required"]]
    done = sum(s["done"] for s in req)
    settled = sum(s["done"] or s["skipped"] for s in req)
    return {"done": done, "total": len(req), "complete": settled == len(req),
            "skipped": sum(s["skipped"] for s in rows)}


def first_run(rows, paths=None):
    """A new install: SETUP was never shown and nothing that marks a played rig is there (the pedal set up,
    a guitar picked, a song). The first launch lands on SETUP then, and never again."""
    if flags(paths).get("seen"):
        return False
    done = {s["id"] for s in rows if s["done"]}
    return not done & {"pedal", "guitar", "song"}
