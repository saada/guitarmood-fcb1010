"""GET STARTED: the steps from nothing to a first scored pass and a kept Take (experiments D70).

Each step is ticked from what is on disk, never from a flag the owner sets: the FCB setup state,
the active guitar's profile, the songs and Backings in RECORDS, the Section library, Practice's
pass log and the Takes. The one flag kept is whether the footer chip was hidden (dismissed()).

steps() only lists folders, stats files and reads a few small JSON files (the pass log is read
again only when it changes), so the panel can call it every few seconds.
"""

import json
import os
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


def dismissed(paths=None):
    try:
        return bool(json.loads(dismiss_path(paths).read_text()).get("dismissed"))
    except (OSError, ValueError, AttributeError):
        return False


def set_dismissed(on, paths=None):
    p = dismiss_path(paths)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({"dismissed": bool(on)}) + "\n")
    os.replace(tmp, p)


def _json(path):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return None


def _plural(n, word, many=None):
    return f"{n} {word if n == 1 else (many or word + 's')}"


# ------------------------------------------------------------------ one function per step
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
# id, title, why (one line), the panel its button opens, its label, required, how it's checked
# (-> done, detail[, another panel, its label])
STEPS = [
    ("pedal", "Set up the FCB1010", "Put GuitarMood's layout on the pedal, once, so every switch reaches the rig.",
     "fcb", "PEDAL SETUP", True, pedal),
    ("guitar", "Pick your guitar", "A guitar other than the JP70 gets a match from a minute of playing, so it hits the presets the same.",
     "guitars", "GUITARS", True, guitar),
    ("song", "Add a song", "Drop the record you want to learn into STUDIO.",
     "studio", "STUDIO", True, song),
    ("backing", "Let its Backing render", "Demucs takes the guitar out (about five minutes a song, only while the rig is off).",
     "studio", "STUDIO", True, backing),
    ("section", "Save a Section", "Mark the bars you want to learn; Practice loops them with a two-bar run-in.",
     "studio", "STUDIO", True, section),
    ("pass", "Play a scored pass", "SHORTS, then PRACTICE (SW1): every pass through the Section gets a score.",
     "shorts", "SHORTS", True, scored_pass),
    ("take", "Record a Take and keep it", "SW4 records the Section at full speed with the cameras; SW4 again keeps it.",
     "shorts", "SHORTS", True, take),
    ("phone", "Drive it from your phone", "SHORTS, then PHONE: scan the code, and Practice is on the phone at the pedalboard.",
     "phone", "PHONE", False, None),
]

GOOD_TO_KNOW = [
    {"key": "I", "title": "PIPELINE", "why": "Every song from imported to a public Short, and the one thing to do next for each.",
     "action": "pipeline"},
    {"key": "H","title": "HISTORY", "why": "Every change GuitarMood makes can be undone (Ctrl+Z).", "action": "history"},
    {"key": "V", "title": "VIBE", "why": "Describe a tone in words, or tune the one you're playing.", "action": "vibe"},
    {"key": "", "title": "CAMERAS", "why": "Add camera angles, and every Take films the Section too.", "action": "cameras"},
]


def steps(paths=None, live_clients=0):
    """-> [{id, title, why, done, detail, action, label, required, next}], in order. `next` marks the
    first required step not done (the one the panel highlights)."""
    p = paths or Paths.default()
    out = []
    for sid, title, why, action, label, required, check in STEPS:
        try:
            done, detail, *where = check(p) if check else phone(p, live_clients)
        except OSError as e:  # one unreadable folder never hides the rest
            done, detail, where = False, f"couldn't read it: {e}", []
        action, label = where or (action, label)
        out.append({"id": sid, "title": title, "why": why, "done": bool(done), "detail": detail,
                    "action": action, "label": label, "required": required, "next": False})
    nxt = next((s for s in out if s["required"] and not s["done"]), None)
    if nxt:
        nxt["next"] = True
    return out


def summary(rows):
    req = [s for s in rows if s["required"]]
    done = sum(s["done"] for s in req)
    return {"done": done, "total": len(req), "complete": done == len(req)}
