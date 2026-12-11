"""TRACK PIPELINE (experiments D75): every song the owner imported, as a card moving through the
stages to a published Short, each stage read from disk, each card with one next action.

  IMPORTED        the song is in RECORDS (STUDIO's add_song copied it there)
  BACKING READY   both Backings are in RECORDS/backing/ (Demucs; its job in backing-queue/ says
                  waiting, rendering or failed)
  SECTIONS MARKED a Section of the library (sections/*.json) is made from the song
  PRACTISING      a pass of one of its Sections is in the pass log
  READY TO FILM   THE GATE: every Section of the song has GATE_CLEAN clean whole passes at 100 %,
                  scored under the current score rule (progress.passes' `current`: coach.RULE, or
                  scored again from the kept DI, D72)
  FILMED          a kept Take of one of its Sections (takes/<section>/<time>/take.json, keeper)
  RENDERED        that Take's short.mp4 (render.py; its job in backing-queue/ says rendering)
  CHECKED         that Take's qc.json, written by the render QC (D77): {"ok": bool, "problems": [...]};
                  missing, or older than short.mp4, is "not checked yet"
  UPLOADED        that Take's youtube.json (youtube.py: always PRIVATE)
  PUBLIC          youtube.json records "privacy": "public". Nothing in code makes a Short public:
                  the owner does it in the YouTube app, so an upload waits here for that

A card sits in the lane of the furthest stage it reached. Its next action is decided in one place
(next_action) from what's missing, with the stage before it as a fallback (a Section marked before its
Backing finished still says the Backing is rendering).

The song's Short is its Take furthest along (published before uploaded before checked before rendered
before only kept), then the newest. A song with Takes of several Sections shows that one.

Pure reads: directory listings, stats and small JSON files; the pass log through progress.passes
(incremental). snapshot() is cached on a stamp of those stats, so the panel can ask every few seconds.
Tags need ffprobe, so the caller passes titles in (meta=, from what's already read); without one, a
song's title is its id spelled as its Sections' names spell it ("In the Name of God"), else the id.

plan_hints() is what TODAY'S PLAN (plan.py, practice.today_plan) takes from here: each Section's song's
progress toward the gate (the plan centres on the song closest to it) and the Sections of filmed songs
(kept in the plan's REVIEW rotation, never its main Section).
"""

import fcntl
import json
import os
from dataclasses import dataclass
from pathlib import Path

import progress

AUDIO = {".mp3", ".flac", ".wav", ".m4a", ".ogg", ".opus", ".aac", ".aiff"}  # studio.AUDIO
BACKING_KINDS = ("no-guitar", "no-guitar-no-vocals")  # studio.BACKINGS' file kinds (test_pipeline checks)
GATE_CLEAN = 3       # clean whole passes at full speed, per Section
FULL = 1.0           # full speed
ACTIVE = ("waiting", "running", "paused")  # studio.ACTIVE

STAGES = [
    ("imported", "IMPORTED"),
    ("backing", "BACKING READY"),
    ("sections", "SECTIONS MARKED"),
    ("practising", "PRACTISING"),
    ("ready", "READY TO FILM"),
    ("filmed", "FILMED"),
    ("rendered", "RENDERED"),
    ("checked", "CHECKED"),
    ("uploaded", "UPLOADED"),
    ("public", "PUBLIC"),
]
KEYS = [k for k, _ in STAGES]


@dataclass
class Paths:
    records: Path   # studio.RECORDS: the songs, backing/
    section: Path   # practice.SECTION: sections/, practice-log.jsonl, takes/, backing-queue/ beside it

    @classmethod
    def default(cls):
        import practice
        import studio
        return cls(records=Path(studio.RECORDS), section=Path(practice.SECTION))

    @property
    def library(self):
        return self.section.with_name("sections")

    @property
    def log(self):
        return self.section.with_name("practice-log.jsonl")

    @property
    def takes(self):
        return self.section.with_name("takes")

    @property
    def queue(self):
        return self.section.parent / "backing-queue"


def _json(path):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return None


def _real(p):
    return os.path.realpath(str(p))


def pct(x):
    return f"{round(x * 100)} %"


# ---------------------------------------------------------------- the gate (pure)
def title_from(song_id, names):
    """A song's title without its tags: the words of its id as a Section's name spells them ("in the
    name of god" + "In the Name of God intro" -> "In the Name of God"), else its id."""
    words = song_id.replace("-", " ").strip()
    for n in names:
        if n.lower().startswith(words) and (len(n) == len(words) or not n[len(words)].isalnum()):
            return n[:len(words)]
    return song_id


def short_name(name, title):
    """A Section's name without its song's title in front: "In the Name of God unison, part 1" ->
    "unison, part 1"."""
    if title and name.lower().startswith(title.lower()) and len(name) > len(title):
        rest = name[len(title):].lstrip(" -–:·,")
        return rest or name
    return name


def section_gate(passes):
    """One Section's passes (progress.passes rows) -> how far it is toward the gate."""
    whole = [p for p in passes if p["loop"] is None]
    cur = [p for p in whole if p["current"]]
    clean = [p for p in cur if p["clean"]]
    full = sum(1 for p in clean if p["speed"] >= FULL - 1e-6)
    old_full = sum(1 for p in whole if not p["current"] and p["speed"] >= FULL - 1e-6)
    best_clean = max((p["speed"] for p in clean), default=None)
    best = max(cur, key=lambda p: (p["score"], p["speed"]), default=None)
    return {"passes": len(passes), "clean_full": full, "best_clean": best_clean,
            "best_score": {"score": best["score"], "speed": best["speed"]} if best else None,
            "old_full": old_full, "played": bool(passes),
            "slowest": min((p["speed"] for p in whole), default=None), "met": full >= GATE_CLEAN}


def section_progress(g):
    """0..1 toward the gate: half for the best clean speed, half for the clean passes at 100 %."""
    if g["met"]:
        return 1.0
    return round(0.5 * (g["best_clean"] or 0.0) + 0.5 * min(g["clean_full"], GATE_CLEAN) / GATE_CLEAN, 4)


def gate_words(name, g):
    """What a Section still needs, in the owner's words."""
    if g["met"]:
        return f"{name}: {GATE_CLEAN} of {GATE_CLEAN} clean at 100 %"
    if not g["played"]:
        return f"{name}: not played yet"
    s = f"{name}: {g['clean_full']} of {GATE_CLEAN} clean at 100 %"
    if g["best_clean"] is not None:
        s += f"; best clean {pct(g['best_clean'])}"
    elif g["best_score"]:
        s += f"; no clean pass yet (best score {g['best_score']['score']:g} at {pct(g['best_score']['speed'])})"
    elif g["old_full"] or g["passes"]:
        s += "; no pass scored under today's rule yet"
    return s


def gate(sections, passes, title=""):
    """A song's Sections ([{"id", "name"}], library order) and every pass -> the gate: met when every
    Section has GATE_CLEAN clean whole passes at 100 % under the current rule."""
    by = {}
    for p in passes:
        by.setdefault(p["section"], []).append(p)
    rows = []
    for s in sections:
        g = section_gate(by.get(s["id"], []))
        name = short_name(s["name"], title)
        rows.append({"id": s["id"], "name": s["name"], "short": name, **g, "progress": section_progress(g),
                     "words": gate_words(name, g)})
    met = bool(rows) and all(r["met"] for r in rows)
    prog = round(sum(r["progress"] for r in rows) / len(rows), 4) if rows else 0.0
    missing = [r["words"] for r in rows if not r["met"]]
    return {"met": met, "sections": rows, "progress": prog, "missing": missing,
            "done": sum(r["met"] for r in rows), "total": len(rows)}


def bottleneck(g):
    """The Section to practise next for the gate: the least far along (ties: library order)."""
    todo = [r for r in g["sections"] if not r["met"]]
    return min(todo, key=lambda r: (r["progress"], not r["played"])) if todo else None  # ties: one already begun


def practise_speed(r):
    """Where that Section's practice starts (plan.py's rules): its best clean speed, else 10 % under
    the slowest it was played at, else 50 %."""
    if r["best_clean"] is not None:
        return r["best_clean"]
    if r["slowest"] is not None:
        return round(max(0.5, r["slowest"] - 0.10), 2)
    return 0.5


# ---------------------------------------------------------------- Takes (reads)
_take_cache = {}


def _take_json(d):
    f = d / "take.json"
    try:
        st = f.stat()
    except OSError:
        return None
    key = (str(f), st.st_mtime_ns, st.st_size)
    hit = _take_cache.get(str(f))
    if hit and hit[0] == key:
        return hit[1]
    info = _json(f)
    _take_cache[str(f)] = (key, info)
    return info


def _mtime(p):
    try:
        return p.stat().st_mtime_ns
    except OSError:
        return None


def describe_take(d, info, keeper_link=False):
    """A Take folder -> what the pipeline needs of it."""
    s = (info or {}).get("section") or {}
    short, qc_path, yt_path = d / "short.mp4", d / "qc.json", d / "youtube.json"
    short_t = _mtime(short)
    qc = None
    qc_t = _mtime(qc_path)
    if short_t is not None and qc_t is not None and qc_t >= short_t:  # a QC of an older render doesn't count
        raw = _json(qc_path)
        if isinstance(raw, dict) and "ok" in raw:
            probs = raw.get("problems") or []
            probs = [p if isinstance(p, str) else str(p.get("text") or p.get("message") or p.get("what") or p)
                     if isinstance(p, dict) else str(p) for p in (probs if isinstance(probs, list) else [probs])]
            qc = {"ok": bool(raw.get("ok")), "problems": probs}
    yt = _json(yt_path) if yt_path.is_file() else None
    yt = yt if isinstance(yt, dict) else ({"url": "", "privacy": "private"} if yt_path.is_file() else None)
    return {"dir": str(d), "folder": d.parent.name, "name": d.name, "section": s.get("id") or d.parent.name,
            "section_name": s.get("name") or d.parent.name, "record": s.get("record") or "",
            "recorded": (info or {}).get("recorded") or d.name,
            "kept": bool((info or {}).get("keeper")) or keeper_link,
            "short": str(short) if short_t is not None else "", "qc": qc,
            "youtube": {"url": yt.get("url") or "", "privacy": yt.get("privacy") or "private"} if yt else None}


def takes(paths):
    """Every Take under takes/ -> [describe_take(...)]."""
    root = paths.takes
    out = []
    if not root.is_dir():
        return out
    for sec in sorted(root.iterdir()):
        if not sec.is_dir() or sec.is_symlink():
            continue
        link = sec / "keeper"
        target = None
        if link.is_symlink():
            try:
                target = os.readlink(link)
            except OSError:
                target = None
        for d in sorted(sec.iterdir()):
            if d.is_symlink() or not d.is_dir():
                continue
            info = _take_json(d)
            if info is None:
                continue
            out.append(describe_take(d, info, keeper_link=(target == d.name)))
    return out


def take_rank(t):
    """How far a Take got: 5 public, 4 uploaded, 3 checked OK, 2 rendered, 1 kept, 0 not kept."""
    yt = t["youtube"]
    if yt and yt["privacy"] == "public":
        return 5
    if yt:
        return 4
    if t["short"] and t["qc"] and t["qc"]["ok"]:
        return 3
    if t["short"]:
        return 2
    return 1 if t["kept"] else 0


def song_take(ts):
    """A song's Short: its kept (or published) Take furthest along, then the newest."""
    ok = [t for t in ts if t["kept"] or t["youtube"] or t["short"]]
    return max(ok, key=lambda t: (take_rank(t), t["recorded"], t["name"])) if ok else None


# ---------------------------------------------------------------- jobs (reads)
def _worker_alive(queue):
    lock = queue / ".worker.lock"
    if not lock.exists():
        return False
    try:
        with lock.open("a") as fh:
            try:
                fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                return True
            fcntl.flock(fh, fcntl.LOCK_UN)
    except OSError:
        return False
    return False


def job(paths, job_id, alive=None):
    """A queue job as studio.job reads it: a running one whose worker died is waiting again."""
    j = _json(paths.queue / f"{job_id}.json")
    if not isinstance(j, dict):
        return None
    state = j.get("state", "")
    if state in ("running", "paused") and not (alive if alive is not None else _worker_alive(paths.queue)):
        state = "waiting"
    return {"state": state, "progress": float(j.get("progress") or 0.0), "note": j.get("note") or "",
            "error": (j.get("error") or "")[-200:]}


def render_job_id(t):
    return f"render--{t['folder']}--{t['name']}"  # render.job_id


def job_words(j, what):
    if j["state"] == "waiting":
        return f"{what} queued" + (f": {j['note']}" if j["note"] else ": it runs while the rig is closed")
    if j["state"] == "paused":
        return f"{what} paused while the rig plays ({round(100 * j['progress'])} %)"
    if j["state"] == "running":
        return f"{what} rendering, {round(100 * j['progress'])} %"
    if j["state"] == "failed":
        return f"{what} failed: {j['error'] or 'see STUDIO'}"
    return ""


# ---------------------------------------------------------------- one song
def _action(kind, label, why, enabled=True, **target):
    return {"kind": kind, "label": label, "why": why, "enabled": bool(enabled), **target}


def next_action(card, plan=None):
    """The one thing to do next for a song (pure: from its card). plan: {"main": section id, "state"}
    of TODAY'S PLAN. kinds: studio, backing, wait, plan, practise, film, render, preview, url, done."""
    sid, g, b, t = card["id"], card["gate"], card["backing"], card["take"]
    bj = b["job"]
    backing_wait = bj and bj["state"] in ACTIVE

    def backing_step():
        if backing_wait:
            return _action("wait", "BACKING " + ("RENDERING" if bj["state"] == "running" else "QUEUED"),
                           job_words(bj, "The Backing") + ". Nothing to do: it's automatic.", enabled=False, song=sid)
        if bj and bj["state"] == "failed":
            return _action("backing", "MAKE THE BACKING AGAIN", job_words(bj, "The Backing") + ".", song=sid)
        return _action("backing", "MAKE THE BACKING", "Demucs takes the guitar out (about five minutes, only while the rig is closed).",
                       song=sid)

    # after filming: the Short, its check, its upload, then public
    if t:
        rj = t.get("job")
        if t["youtube"]:
            if t["youtube"]["privacy"] == "public":
                return _action("url", "WATCH IT", "It's public. Done.", url=t["youtube"]["url"], take=t["dir"])
            return _action("url", "MAKE IT PUBLIC IN THE YOUTUBE APP",
                           "Uploaded as private. Open it in the YouTube app and make it public there.",
                           url=t["youtube"]["url"], take=t["dir"])
        if t["short"]:
            if t["qc"] is None:
                return _action("preview", "CHECK THE SHORT", "Rendered. Watch it once; the check looks for problems before upload.",
                               take=t["dir"], section=t["section"], folder=t["folder"])
            if not t["qc"]["ok"]:
                first = t["qc"]["problems"][0] if t["qc"]["problems"] else "the check failed"
                return _action("preview", "FIX: " + first.upper()[:48], "The check found: " + "; ".join(t["qc"]["problems"] or [first]) + ".",
                               take=t["dir"], section=t["section"], folder=t["folder"])
            return _action("preview", "UPLOAD (PRIVATE)", "Checked. Upload it as a private Short, then make it public in the app.",
                           take=t["dir"], section=t["section"], folder=t["folder"])
        if not b["ready"]:  # a Short is mixed over the Backing
            return backing_step()
        if rj and rj["state"] in ACTIVE:
            return _action("wait", "SHORT " + ("RENDERING" if rj["state"] == "running" else "QUEUED"),
                           job_words(rj, "The Short") + ". Nothing to do: it's automatic.", enabled=False, take=t["dir"])
        if rj and rj["state"] == "failed":
            return _action("render", "RENDER THE SHORT AGAIN", job_words(rj, "The Short") + ".", take=t["dir"])
        return _action("render", "RENDER THE SHORT", "Filmed and kept: render it into a Short (made while the rig is closed).",
                       take=t["dir"])

    if not g["total"]:
        if not b["ready"] and not backing_wait:
            return backing_step()
        why = "Mark the bars you want to film in STUDIO" + (" while the Backing renders." if backing_wait else ".")
        return _action("studio", "MARK SECTIONS", why, song=sid)

    if not g["met"]:
        r = bottleneck(g)
        plan = plan or {}
        through = f"{g['done']} of {g['total']} Section{'' if g['total'] == 1 else 's'} through the gate ({GATE_CLEAN} clean at 100 % each)."
        main = next((x for x in g["sections"] if x["id"] == plan.get("main")), None)
        if main and plan.get("state") in ("ready", "running", "paused"):
            label = {"ready": "START TODAY'S PLAN", "running": "BACK TO TODAY'S PLAN", "paused": "RESUME TODAY'S PLAN"}[plan["state"]]
            return _action("plan", label, f"Today's plan centres on {main['short']}. {through}", song=sid, section=main["id"],
                           state=plan["state"])
        sp = practise_speed(r)
        return _action("practise", f"PRACTISE {r['short'].upper()} AT {pct(sp)}", f"{r['words']}. {through}",
                       song=sid, section=r["id"], speed=sp)

    if not b["ready"]:
        return backing_step()
    return _action("film", "FILM IT", f"Every Section is clean {GATE_CLEAN} times at 100 %: film it.", song=sid,
                   section=g["sections"][0]["id"])


def stages_of(card):
    """Each stage reached or not, with a word about it."""
    g, b, t = card["gate"], card["backing"], card["take"]
    bj = b["job"]
    reached = {
        "imported": True,
        "backing": b["ready"],
        "sections": g["total"] > 0,
        "practising": any(r["played"] for r in g["sections"]),
        "ready": g["met"],
        "filmed": bool(t and t["kept"]) or bool(t and (t["short"] or t["youtube"])),
        "rendered": bool(t and t["short"]),
        "checked": bool(t and t["qc"] and t["qc"]["ok"]),
        "uploaded": bool(t and t["youtube"]),
        "public": bool(t and t["youtube"] and t["youtube"]["privacy"] == "public"),
    }
    notes = {
        "backing": "ready" if b["ready"] else (job_words(bj, "Backing") if bj else "not made"),
        "sections": f"{g['total']} Section{'' if g['total'] == 1 else 's'}" if g["total"] else "none yet",
        "practising": f"{sum(r['passes'] for r in g['sections'])} passes" if reached["practising"] else "not yet",
        "ready": f"{g['done']} of {g['total']} Sections through the gate" if g["total"] else "",
        "filmed": (t["section_name"] if t else "") if reached["filmed"] else "",
        "rendered": "short.mp4" if reached["rendered"] else (job_words(t["job"], "Short") if t and t.get("job") else ""),
        "checked": ("OK" if t["qc"]["ok"] else "problems: " + "; ".join(t["qc"]["problems"])) if t and t["qc"] else
        ("not checked yet" if t and t["short"] else ""),
        "uploaded": "private" if reached["uploaded"] else "",
        "public": "public" if reached["public"] else ("make it public in the YouTube app" if reached["uploaded"] else ""),
    }
    return [{"key": k, "title": title, "done": reached[k], "note": notes.get(k, "")} for k, title in STAGES]


def lane_of(stages):
    """The furthest stage reached."""
    return max(i for i, s in enumerate(stages) if s["done"])


def song_card(song_id, record, title, artist, sections, passes, song_takes, backing_ready, backing_job, plan=None):
    g = gate(sections, passes, title)
    t = song_take(song_takes)
    card = {"id": song_id, "record": str(record), "title": title or song_id, "artist": artist or "",
            "gate": g, "backing": {"ready": backing_ready, "job": backing_job}, "take": t,
            "takes": sum(1 for x in song_takes if x["kept"])}
    card["stages"] = stages_of(card)
    card["lane"] = lane_of(card["stages"])
    card["stage"] = KEYS[card["lane"]]
    card["stage_title"] = STAGES[card["lane"]][1]
    card["next"] = next_action(card, plan)
    card["done"] = card["stage"] == "public"
    return card


def outside(c):
    """Its next step is the owner's, outside GuitarMood (make it public in the YouTube app): nothing here
    ever records that, so such a card mustn't hold NEXT UP for good."""
    return c["next"]["kind"] == "url"


def order(cards):
    """Actionable here first, then the furthest along (closest to a published Short), then the closest
    to the gate; waiting on the YouTube app next; finished ones last."""
    return sorted(cards, key=lambda c: (c["done"], outside(c), not c["next"]["enabled"], -c["lane"], -c["gate"]["progress"],
                                        c["title"].lower()))


# ---------------------------------------------------------------- the whole board, from disk
def _songs(paths):
    r = paths.records
    if not r.is_dir():
        return []
    return sorted((f for f in r.iterdir() if f.is_file() and f.suffix.lower() in AUDIO and not f.name.startswith(".")),
                  key=lambda f: f.name)


_lib_cache = {}


def library(paths):
    """The Section library as raw JSON (id, name, record, order), in the library's order."""
    out = []
    d = paths.library
    for f in sorted(d.glob("*.json")) if d.is_dir() else []:
        try:
            st = f.stat()
        except OSError:
            continue
        key = (st.st_mtime_ns, st.st_size)
        hit = _lib_cache.get(str(f))
        if hit is None or hit[0] != key:
            raw = _json(f)
            hit = (key, raw if isinstance(raw, dict) and raw.get("record") and raw.get("name") else None)
            _lib_cache[str(f)] = hit
        if hit[1]:
            out.append({"id": f.stem, "name": hit[1]["name"], "record": hit[1]["record"], "order": hit[1].get("order", 999)})
    return sorted(out, key=lambda s: (s["order"], s["id"]))


def _stamp(paths):
    """Stats of everything snapshot() reads (the pass log by its reader's versions)."""
    out = []

    def add(p):
        try:
            st = p.stat()
            out.append((str(p), st.st_mtime_ns, st.st_size))
        except OSError:
            out.append((str(p), None))
    for p in (paths.records, paths.records / "backing", paths.library, paths.queue, paths.takes):
        add(p)
    for p in sorted(paths.library.glob("*.json")) if paths.library.is_dir() else []:
        add(p)
    for p in sorted(paths.queue.glob("*.json")) if paths.queue.is_dir() else []:
        add(p)
    if paths.takes.is_dir():
        for sec in sorted(paths.takes.iterdir()):
            add(sec)
            if sec.is_dir() and not sec.is_symlink():
                for d in sorted(sec.iterdir()):
                    if d.is_dir() and not d.is_symlink():
                        add(d)
                        for name in ("take.json", "short.mp4", "qc.json", "youtube.json"):  # rewritten in place too
                            add(d / name)
    log, res = progress.reader(paths.log), progress.reader(progress.rescore_path(paths.log))
    log.read()
    res.read()
    out.append(("log", log.version, res.version))
    return tuple(out)


_cache = {}


def snapshot(paths=None, meta=None, plan=None, alive=None):
    """The board: {"songs": [cards, in order], "lanes": [{key, title, count}], "next": the first card's
    action and song, "counts"}. meta: song file -> {"title", "artist"} or None (title_from); plan: TODAY'S PLAN's
    {"main", "state"}; alive: the queue worker's state (None: look). Cached on the files' stats."""
    paths = paths or Paths.default()
    stamp = (_stamp(paths), json.dumps(plan or {}, sort_keys=True), _worker_alive(paths.queue) if alive is None else alive)
    key = (str(paths.records), str(paths.section))
    hit = _cache.get(key)
    titles = {}
    songs = _songs(paths)
    for f in songs:
        m = {}
        if meta:
            try:
                m = meta(f) or {}
            except Exception:  # noqa: BLE001 - a song whose tags can't be read is shown by its id
                m = {}
        titles[f.stem] = (m.get("title") or "", m.get("artist") or "")
    stamp = (*stamp, tuple(sorted(titles.items())))
    if hit and hit[0] == stamp:
        return hit[1]
    alive = stamp[2]
    lib = library(paths)
    ps = progress.passes(paths.log)
    ts = takes(paths)
    for t in ts:
        t["job"] = job(paths, render_job_id(t), alive)
    cards = []
    for f in songs:
        sid, rec = f.stem, _real(f)
        secs = [s for s in lib if _real(s["record"]) == rec]
        ids = {s["id"] for s in secs}
        mine = [p for p in ps if p["section"] in ids]
        st = [t for t in ts if t["record"] and _real(t["record"]) == rec]
        ready = all((paths.records / "backing" / f"{sid}.{k}.flac").is_file() for k in BACKING_KINDS)
        title, artist = titles[sid]
        title = title or title_from(sid, [s["name"] for s in secs])
        cards.append(song_card(sid, f, title, artist, secs, mine, st, ready, job(paths, sid, alive), plan))
    cards = order(cards)
    lanes = [{"key": k, "title": title, "count": sum(1 for c in cards if c["stage"] == k)} for k, title in STAGES]
    first = next((c for c in cards if c["next"]["enabled"] and not c["done"]), None)  # outside ones sort after
    out = {"songs": cards, "lanes": lanes,
           "next": {"song": first["id"], "title": first["title"], **first["next"]} if first else None,
           "counts": {"songs": len(cards), "public": sum(c["done"] for c in cards),
                      "ready": sum(1 for c in cards if c["gate"]["met"])}}
    _cache[key] = (stamp, out)
    return out


def brief(snap, limit=30):
    """The phone's list: song, stage, next."""
    return [{"id": c["id"], "title": c["title"], "stage": c["stage_title"], "next": c["next"]["label"],
             "why": c["next"]["why"], "enabled": c["next"]["enabled"], "lane": c["lane"]} for c in snap["songs"][:limit]]


# ---------------------------------------------------------------- what TODAY'S PLAN takes from here
def hints(lib, passes, kept_records):
    """lib: the library ([{"id", "record"}, ...]); passes: progress.passes rows; kept_records: the
    Records of kept Takes. -> {"priority": {section id: its song's progress toward the gate (0..1)},
    "filmed": [section ids of songs with a kept Take]}."""
    by_rec = {}
    for s in lib:
        by_rec.setdefault(_real(s["record"]), []).append(s)
    kept = {_real(r) for r in kept_records if r}
    prio, filmed = {}, []
    for rec, secs in by_rec.items():
        g = gate([{"id": s["id"], "name": s.get("name", s["id"])} for s in secs], passes)
        for s in secs:
            prio[s["id"]] = g["progress"]
            if rec in kept:
                filmed.append(s["id"])
    return {"priority": prio, "filmed": sorted(filmed)}


def plan_hints(section_path, lib, passes):
    """hints() from the Takes beside section.json (practice.today_plan)."""
    paths = Paths(records=Path("/"), section=Path(section_path))
    kept = [t["record"] for t in takes(paths) if t["kept"] or t["youtube"]]
    return hints(lib, passes, kept)
