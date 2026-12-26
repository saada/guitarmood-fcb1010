# /// script
# requires-python = ">=3.10"
# ///
"""Practice: the FCB's LEARN bank loops this week's Section of a song in the headphones, slowed
down with its pitch unchanged, and records nothing (the Shorts plan in ~/Projects/shorts, experiments D54);
the FILM bank films it. Two banks since D100 (the router maps both live; no flash).

How the owner uses it: go to bank 9 (SHORTS_BANK, LEARN). A Section with a "sound" switches the rig
to its preset once as it starts (never mid-pass); one without keeps the preset that plays. Only the
bottom row changes; SW6-10 keep the top row of the bank that preset came from
(fcb_router.Translator), and both expression pedals keep their jobs.

  LEARN (bank 9)
  SW1  Play/stop: loop the Section from its Cue Point to its end, at the Speed it was left at
       (a new Section starts at 50 %). The day's first SW1 starts TODAY'S PLAN when there is one.
  SW2  Speed -5 %   SW3  Speed +5 %   (50-100 %)
  SW4  Drill: weak spots (D71) -> CHAIN (from the last bar back, a bar per clean pass) -> whole Section
  SW5  Next: the plan's next step while it runs, else the next Section of the library
  FILM (bank 8, FILM_BANK)
  SW1  Start/stop FILM IT (filming.py, D76): the first press arms the current Section, the second
       rolls 3 Takes back to back and the best is kept by itself
  SW2  Retake: discard the Take recording (or the last one) and go again
  SW3  Hear the last Take   SW4  Keep: stop now and keep   SW5  Next Section
  A Take (the old SW4, still "record" from GuitarMood and the phone): the song from the Cue Point at
       full speed into the headphones, the rig's Rig Print + DI + Record Print (qtractor_rig) and every
       Angle (angles.py), until the Section's end; then FILM SW4 keeps it, SW2 records it again. Takes
       live in ~/Music/fcb-rig/shorts/takes/<section>/<time>/ with a take.json; `keeper` points at the
       Section's last kept one (experiments D55).
  TODAY'S PLAN (plan.py, D74): ~20 minutes built from the owner's data; each step sets the Section,
       loop, speed and trainer itself. After a restart the same day SW1 resumes it.
  Headphone cues (cues.py, D100): short pre-rendered files say the speed, chime a clean pass, and name
       SW4's mode and the Take; a chime due mid-pass waits for the loop's run-in.
       `uv run practice.py cues off` turns them off.

The Section is a small JSON file, ~/Music/fcb-rig/shorts/section.json (SHORTS_SECTION overrides):
{"name": "As I Am solo", "record": "/abs/path/song.flac", "cue": 321.0, "end": 368.0}
`cue` is where every pass starts (a couple of bars before the part, so there's a run-in) and `end`
where it loops back. The Shorts pipeline writes it; by hand: `uv run practice.py section FILE CUE END`.
Optional: "first_note" (where the Short starts), "backing_record" (the Record with the guitar
removed, which Practice plays when GuitarMood's SHORTS panel says Backing; Takes always play the
Record) and "backing" ({"remove": ["guitar", "vocals"]}, for the render).

The library: sections/<id>.json beside section.json, each a Section plus its "order". SW5 (idle)
and GuitarMood's SHORTS panel make one of them the current Section. Song or Backing, and each
Section's speed, are remembered in practice-state.json; the speed is shared by song and Backing.

The player is mpv on the JACK graph, beside Qtractor and at its quantum, wired to the interface
Qtractor plays through: it never passes through the rig. scaletempo2 does the time-stretch: mpv's
port of Chromium's WSOLA, what YouTube slows with in the browser. Rubber Band (D54) kept the pitch
just as exactly, but the owner heard it go "slightly out of tune" slowed down, and YouTube didn't
(D56: both within 1 cent; Rubber Band's phase vocoder smears, WSOLA splices). The Record is levelled to LEVEL_LUFS over the Section, so a
loud master sits under the rig's -14/-15 LUFS presets, never above a -1 dBFS peak.

  uv run practice.py section FILE CUE END [NAME]   set the Section (CUE/END: seconds or m:ss)
  uv run practice.py show                          print the Section and its Speed
  uv run practice.py list                          the library, ">" = the current Section
  uv run practice.py use ID                        make a library Section the current one
  uv run practice.py hear song|backing             what Practice plays

The guide guitar and hear, then play (experiments D79): with the Backing playing, the record's own
guitar stem can play under it at a level (GUIDE: off, quiet, half, full), so the owner leans on it,
then fades it out as the part comes. HEAR, THEN PLAY alternates the loop's passes: one with the guide
at full, the next at the owner's level for them to play, and only those are scored. The stem is one
more input of mpv's mix, so a level changes live (lavfi-complex, set at the loop's wrap) with no restart.

The stem mixer (experiments D102): under the Backing, the record's parts get their own levels, kept
per Section ("mix" with "part=0-100", "mix" "reset"): guitar (the guide's level), drums, vocals and
"bass & keys", the rest of the band. Only the guitar, drums and vocals stems are kept on disk (studio
KEEP_STEMS), so the rest is the Backing less its drums (and vocals): the Backing plays at the rest's
level and each kept stem adds the difference (mix_coefs), one more mpv input apiece, only once its
level is off the Backing's. A level change is live when its inputs are already there; adding an
input restarts the loop, as GUIDE does.
"""

import hashlib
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
from datetime import date, datetime, timedelta
from pathlib import Path

import plan as plans  # noqa: E402 - TODAY'S PLAN (D74)
import practice_coach as pc  # noqa: E402 - beside this file, on sys.path with it
import progress  # noqa: E402 - PROGRESS's reading of the pass log (D72)
import weak_spots as ws  # noqa: E402 - weak spots across passes (D71)

SHORTS_BANK = 9  # LEARN: the bottom row practices (D100: the bank split)
FILM_BANK = 8    # FILM: the bottom row films, one DOWN from LEARN (D100)
# What the pedal's bottom row sends Practice (fcb_router.Translator). The names are press() actions;
# GuitarMood and the phone keep their own ("practice", "record", "discard", ...), which still work.
SWITCHES = {1: "play", 2: "slower", 3: "faster", 4: "drill-cycle", 5: "next"}
FILM_SWITCHES = {1: "film-go", 2: "retake", 3: "hear-last", 4: "keep", 5: "film-next"}
FILM_ACTIONS = frozenset(FILM_SWITCHES.values())
# what each switch means, for `rig.py show`, README and GuitarMood's foot strip (pedal_status)
LEARN_WORDS = {1: ("PLAY / STOP", "the loop; with no plan yet today, starts TODAY'S PLAN"),
               2: ("−5 %", "slower"), 3: ("+5 %", "faster"),
               4: ("DRILL", "weak spots → chain → whole Section, round and round"),
               5: ("NEXT", "the plan's next step, else the next Section")}
FILM_WORDS = {1: ("START / STOP", "3 Takes of the Section, the best kept (first press arms, second rolls)"),
              2: ("RETAKE", "this Take again"), 3: ("HEAR LAST", "the last Take in the headphones"),
              4: ("KEEP", "stop now and keep"), 5: ("NEXT SECTION", "the next Section of the library")}
DRILL_MODES = ("whole", "drill", "chain")  # SW4's cycle (D100): the whole Section, its weak spots, the CHAIN drill
SECTION = Path(os.environ.get("SHORTS_SECTION", "~/Music/fcb-rig/shorts/section.json")).expanduser()
SPEED_MIN, SPEED_MAX, SPEED_STEP, SPEED_START = 0.50, 1.00, 0.05, 0.50
SPEED_TOP = 1.20  # by hand only (slower / faster): the trainer and the plan stop at the record's own speed
LEVEL_LUFS = -16.0  # the Record in the headphones: 1-2 LU under the rig's levelled presets (D22)
PEAK_CEILING_DB = -1.0
STRETCH = os.environ.get("SHORTS_STRETCH", "scaletempo2")  # mpv's time-stretch filter (D56); "rubberband" was D54's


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
    if s.get("id"):
        out["id"] = str(s["id"])
    if s.get("first_note") is not None:
        out["first_note"] = seconds(s["first_note"])
    if s.get("backing_record") and Path(s["backing_record"]).is_file():  # the Record minus the guitar (Demucs)
        out["backing_record"] = str(s["backing_record"])
    if isinstance(s.get("sound"), dict) and s["sound"].get("bank") is not None:  # its preset (D100)
        out["sound"] = {k: s["sound"][k] for k in ("bank", "switch", "pc", "name") if k in s["sound"]}
    if s.get("pitch_st") not in (None, ""):
        try:
            out["pitch_st"] = int(s["pitch_st"])
        except (TypeError, ValueError):
            pass
    return out


def section_key(s):
    return f"{s['record']}|{s['cue']:.3f}|{s['end']:.3f}"


# ---- the Section library: sections/<id>.json beside section.json, played in their "order"
def library_dir(section_path=None):
    return Path(section_path or SECTION).with_name("sections")


def library(section_path=None):
    """-> [Section, ...] in order; each with its "id" (the file's stem). Broken files are skipped."""
    out = []
    for f in sorted(library_dir(section_path).glob("*.json")):
        try:
            s = load_section(f)
        except SectionError:
            continue
        raw = json.loads(f.read_text())
        out.append({**s, "id": f.stem, "order": raw.get("order", 999),
                    **{k: raw[k] for k in ("bpm", "backing") if raw.get(k)}})  # the studio's
    return sorted(out, key=lambda s: (s["order"], s["id"]))


def current_id(section=None, section_path=None):
    """The library id of the current Section: its "id", else the one with the same Record and times."""
    try:
        s = section or load_section(section_path)
    except SectionError:
        return None
    if s.get("id"):
        return s["id"]
    return next((x["id"] for x in library(section_path) if section_key(x) == section_key(s)), None)


def hearing(section_path=None):
    """What Practice plays, as saved: "song" or "backing" (read-only; Practice writes it)."""
    try:
        return json.loads(Path(section_path or SECTION).with_name("practice-state.json").read_text()).get("hear", "song")
    except (OSError, ValueError):
        return "song"


def save_hearing(mode, section_path=None):
    """Set song/Backing with no Practice running (GuitarMood watching only). Practice uses its own
    locked writer; both replace the file atomically."""
    if mode not in ("song", "backing"):
        raise SectionError(f"hear the song or the backing, not {mode!r}")
    path = Path(section_path or SECTION).with_name("practice-state.json")
    try:
        state = json.loads(path.read_text())
    except (OSError, ValueError):
        state = {}
    state["hear"] = mode
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".hear.tmp")
    tmp.write_text(json.dumps(state, indent=1))
    tmp.replace(path)


def coach_status(section_path=None, history=40):
    """What GuitarMood shows of the coaching, from the files (any thread): the click, the trainer,
    the current Section's bars (once its grid is found) and loop, and its passes, newest last."""
    path = Path(section_path or SECTION)
    try:
        state = json.loads(path.with_name("practice-state.json").read_text())
    except (OSError, ValueError):
        state = {}
    out = {"click": state.get("click", "off"), "trainer": bool(state.get("trainer", False)),
           "latency_ms": state.get("latency_ms"), "guide": int(state.get("guide", 0) or 0),
           "hear_first": bool(state.get("hear_first", False)), "guide_ok": False, "guide_levels": list(GUIDE_LEVELS),
           "clean_run": CLEAN_RUN, "clean_rule": CLEAN_RULE, "bars": [], "steady": False, "grid": False, "loop": None, "passes": [],
           "speed": None, "progress": {"best": "", "streak": 0}}
    try:
        s = load_section(path)
    except SectionError:
        return out
    key = section_key(s)
    out["guide_ok"] = bool(s.get("backing_record")) and guide_stem(s) is not None and state.get("hear", "song") == "backing"
    out["guide"] = mix_levels(state, s)["guitar"]  # the Section's own guide level, once its mix is saved (D102)
    out["mix"] = mix_brief(state, s, state.get("hear", "song"))
    out["speed"] = state.get("speeds", {}).get(key, SPEED_START)
    out["loop"] = state.get("loops", {}).get(key)
    g = pc.cached_grid(s, path.with_name("grids"))
    if g is not None:
        out.update(grid=True, steady=bool(g.get("steady")), bars=[round(b, 3) for b in pc.bars(g, s)])
    out["weak"] = weak_status(s, g, path)
    try:
        lines = path.with_name("practice-log.jsonl").read_text().splitlines()
    except OSError:
        lines = []
    for line in reversed(lines):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("key") == key:
            out["passes"].insert(0, {k: e.get(k) for k in ("t", "speed", "loop", "score", "clean", "hit", "expected",
                                                            "extra", "pitch_ok", "timing", "bars", "best")})
            if len(out["passes"]) >= history:
                break
    try:  # the Section's best and the day streak, under the current score rule (PROGRESS, D72)
        out["progress"] = progress.section_brief(progress.passes(path.with_name("practice-log.jsonl")),
                                                 current_id(s, path) or key)
    except Exception:  # noqa: BLE001 - the panel shows the rest
        out["progress"] = {"best": "", "streak": 0}
    return out


def weak_status(s, grid=None, section_path=None):
    """The Section's weak spots (weak_spots.status, D71) from its passes' notes, on its bars now."""
    path = Path(section_path or SECTION)
    starts = pc.bars(grid, s) if grid else None
    return ws.status(path.with_name("passes") / slug(s["name"]), starts, s["end"], (grid or {}).get("beats"),
                     clamp=clamp_speed, start=SPEED_START)


def drill_mode(state, key):
    """SW4's place in its cycle for a Section (D100): "chain" while a CHAIN drill runs, "drill" while
    the loop is still the one DRILL WEAK SPOTS set, else "whole" (a loop set by hand counts as whole)."""
    if (state.get("chain") or {}).get(key):
        return "chain"
    d = (state.get("drills") or {}).get(key)
    if d and list(d) == list((state.get("loops") or {}).get(key) or []):
        return "drill"
    return "whole"


def section_sound(s, section_path=None):
    """The Section's sound as saved now (D100): {"sound": {bank, switch, pc, name}?, "pitch_st": int?}.
    The library file wins over section.json, which is a copy made when the Section was picked."""
    if s.get("id"):
        fresh = _library_section(s["id"], section_path)
        if fresh is not None:
            s = fresh
    return {k: s[k] for k in ("sound", "pitch_st") if k in s}


def pedal_status(section_path=None):
    """What the pedal's bottom rows mean right now, for GuitarMood's foot strip (from the files):
    LEARN (bank 9) and FILM (bank 8), each [{sw, label, detail}], SW4's drill mode, and the cues."""
    path = Path(section_path or SECTION)
    try:
        state = json.loads(path.with_name("practice-state.json").read_text())
    except (OSError, ValueError):
        state = {}
    try:
        mode = drill_mode(state, section_key(load_section(path)))
    except SectionError:
        mode = "whole"
    learn = {sw: list(w) for sw, w in LEARN_WORDS.items()}
    learn[4][0] = {"whole": "DRILL", "drill": "CHAIN", "chain": "WHOLE"}[mode]  # what SW4 does next
    learn[4][1] = {"whole": "the weak spots (then the chain, then the whole Section)",
                   "drill": "drilling weak spots now: next, the chain from the last bar",
                   "chain": "chaining from the last bar now: next, the whole Section"}[mode]
    row = lambda words: [{"sw": sw, "label": w[0], "detail": w[1]} for sw, w in sorted(words.items())]
    return {"learnBank": SHORTS_BANK, "filmBank": FILM_BANK, "learn": row(learn), "film": row(FILM_WORDS),
            "drill": mode, "cues": bool(state.get("cues", True))}


# ---- TODAY'S PLAN (plan.py, experiments D74): built from the files, run by Practice
PLAN_NAME = "practice-plan.json"  # today's run, only to resume it after a restart the same day
PLAN_SAVE_S = 15.0                # while a step counts, its time is saved this often


def plan_path(section_path=None):
    return Path(section_path or SECTION).with_name(PLAN_NAME)


def load_run(section_path=None, today=None):
    """Today's plan run as saved, or None (none, another day's, another version, unreadable)."""
    try:
        run = json.loads(plan_path(section_path).read_text())
    except (OSError, ValueError):
        return None
    day = (today or date.today()).isoformat()
    if not isinstance(run, dict) or run.get("v") != plans.VERSION or run.get("day") != day or not run.get("plan"):
        return None
    return run


def save_run(run, section_path=None):
    path = plan_path(section_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(run, indent=1))
    tmp.replace(path)


def _library_section(section_id, section_path=None):
    try:
        return {**load_section(library_dir(section_path) / f"{section_id}.json"), "id": section_id}
    except SectionError:
        return None


def today_plan(section_path=None, today=None):
    """Today's plan from what's on disk: the library, PROGRESS's passes, the main Section's weak spots."""
    path = Path(section_path or SECTION)
    today = today or date.today()
    try:
        lib = library(path)
    except OSError:
        lib = []
    sections = [{"id": x["id"], "name": x["name"], "seconds": round(x["end"] - x["cue"], 2)} for x in lib]
    ps = progress.passes(path.with_name("practice-log.jsonl"))
    cur = current_id(section_path=path)
    try:  # the TRACK PIPELINE's hints (D75): the song closest to its gate, filmed songs in REVIEW
        import pipeline
        hints = pipeline.plan_hints(path, lib, ps)
    except Exception:  # noqa: BLE001 - without them, the plan is D74's
        hints = {}
    prio, filmed = hints.get("priority"), hints.get("filmed") or ()
    main = plans.pick_main(sections, plans.stats([p for p in ps if p["section"] in {x["id"] for x in sections}]), cur,
                           prio, filmed)
    weak = None
    s = _library_section(main, path) if main else None
    if s is not None:
        g = pc.cached_grid(s, path.with_name("grids"))
        if g is not None:
            weak = weak_status(s, g, path)
    return plans.build(today, sections, ps, current=cur, weak=weak, priority=prio, filmed=filmed)


def _files_stamp(path):
    """What a plan is built from, as stats: SHORTS refreshes on every word Practice says, and building
    one reads the library, the log and the main Section's notes (~8 ms with weak spots, D74)."""
    out = []
    for f in (path, path.with_name("practice-log.jsonl"), progress.rescore_path(path.with_name("practice-log.jsonl")),
              path.with_name("grids"), library_dir(path), *sorted(library_dir(path).glob("*.json")),
              path.with_name("passes"), *sorted(path.with_name("passes").glob("*/")),
              path.with_name("takes"), *sorted(path.with_name("takes").glob("*/"))):  # a kept Take (D75)
        try:
            st = f.stat()
            out.append((str(f), st.st_mtime_ns, st.st_size))
        except OSError:
            out.append((str(f), None, None))
    return tuple(out)


_plan_cache = {}


def _cached(key, make):
    hit = _plan_cache.get(key[0])
    if hit is None or hit[0] != key:
        hit = (key, make())
        _plan_cache[key[0]] = hit
    return hit[1]


def _drilled_misses(run, section_path=None):
    """The drilled bars' share of notes missed before the plan and during it (weak_spots, equal weights
    today: a drill is many passes of the same bars), for the summary. None without a drill."""
    path = Path(section_path or SECTION)
    bars = run.get("drilled")
    s = _library_section(run["plan"].get("main"), path) if run["plan"].get("main") else None
    if not bars or s is None:
        return None
    g = pc.cached_grid(s, path.with_name("grids"))
    if g is None:
        return None
    def stamp(t, slack=0):  # the log's local time -> a pass file's stamp
        return (datetime.fromisoformat(t) + timedelta(seconds=slack)).strftime("%Y%m%d-%H%M%S")
    starts, t0 = pc.bars(g, s), stamp(run["started"])
    t1 = stamp(run["ended"], plans.SLACK_S) if run.get("ended") else None
    recs = ws.load(path.with_name("passes") / slug(s["name"]))

    def miss(rs, half_life):
        agg = ws.aggregate(rs, starts, s["end"], g.get("beats"), half_life=half_life, min_passes=1,
                           recent=ws.RECENT if half_life else 10_000)
        sel = [b for b in agg["bars"] if bars[0] <= b["bar"] <= bars[1]]
        n = sum(b["notes"] for b in sel)
        return {"miss": round(sum(b["miss"] * b["notes"] for b in sel) / n, 3) if n else None,
                "passes": min((b["passes"] for b in sel), default=0)}
    before = [r for r in recs if str(r.get("pass", "")) < t0]
    during = [r for r in recs if str(r.get("pass", "")) >= t0 and (t1 is None or str(r.get("pass", "")) <= t1)]
    return {"bars": list(bars), "before": miss(before, ws.HALF_LIFE), "today": miss(during, 0)}


def plan_status(section_path=None, practice=None, now=None, today=None):
    """What SHORTS and the phone show of TODAY'S PLAN (any thread): the plan (today's, or the run's),
    each step's state, the step playing, its time left, and the summary once it's over.
    practice: the router's live Practice, else the saved run (paused until resumed) or a fresh plan."""
    path = Path(section_path or SECTION)
    now = time.time() if now is None else now
    today = today or date.fromtimestamp(now)
    live = practice is not None and practice.plan_live()
    run = practice.plan_snapshot() if practice is not None else None
    if run is None:
        run = load_run(path, today)
        if run is not None and run["state"] == "running":
            plans.resumed(run, now)
    if run is None:
        p = _cached((("plan", str(path)), today, _files_stamp(path)), lambda: today_plan(path, today))
        n = len(p["steps"])
        return {"state": "ready" if n else "setup", "plan": p, "step": -1, "states": ["next"] + ["todo"] * (n - 1) if n else [],
                "left_s": None, "ends_at": None, "counting": False, "recap": None, "played": 0.0}
    state = run["state"] if run["state"] != "running" else ("running" if live else "paused")
    counting = bool(live and practice.playing_now())
    left = plans.left(run, now)
    out = {"state": state, "plan": run["plan"], "step": run["step"] if run["state"] == "running" else -1,
           "states": plans.step_states(run), "left_s": round(left), "ends_at": round(now + left, 1) if counting else None,
           "counting": counting, "up": bool(run.get("up")), "take": run.get("take"), "played": round(sum(run["acc"]) / 60.0, 1),
           "started": run["started"], "recap": None}
    if run["state"] != "running":
        try:
            out["recap"] = _cached((("recap", str(path)), run["started"], run.get("ended"), _files_stamp(path)), lambda: plans.recap(
                run, progress.passes(path.with_name("practice-log.jsonl")), _drilled_misses(run, path)))
        except Exception as e:  # noqa: BLE001 - the card says the rest
            out["recap"] = {"lines": [f"No summary: {e}"], "bests": []}
    return out


def select(section_id, section_path=None):
    """Make a library Section the current one (section.json, written atomically). -> the Section."""
    path = Path(section_path or SECTION)
    src = library_dir(path) / f"{section_id}.json"
    if not src.is_file():
        raise SectionError(f"no Section {section_id!r} in {library_dir(path)}")
    s = {**json.loads(src.read_text()), "id": section_id}
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(s, indent=1) + "\n")
    tmp.replace(path)
    return load_section(path)


def cue_name_speed(speed):
    """0.85 -> "speed-85": the spoken speed's cue (cues.py), at the nearest 5 %."""
    return f"speed-{int(round(speed * 20)) * 5}"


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


CLICK_MODES = ("off", "count-in", "on")
CLEAN_RUN = 3     # clean passes in a row at one speed before the trainer speeds it up a step
CLEAN_RULE = {"hit_share": 0.93, "extra_share": None, "within_25ms": 0.75}  # coach.CLEAN's, for the panel (D65)
LATENCY_AGREE, LATENCY_SPREAD_MS, LATENCY_CONFIDENCE = 3, 15.0, 0.1  # learning the rig's capture latency
HINT_PITCH, HINT_KEPT = 0.5, 7  # passes this well aligned (pitch_ok) feed the latency hint, the last few (D63)
PASSES_KEPT = 12  # the last passes' DI kept per Section (shorts/passes/), to hear back
CLICK_PEAK = 0.35  # -9 dBFS before the Section's gain: about as loud as the levelled song's beat
COUNT_IN = 4       # beats counted in before the first note
CLICK_VERSION = 2  # 2: the count-in is the played part's tempo, counted back from the first note (D63)
GUIDE_LEVELS = (0, 25, 50, 100)  # the guide guitar's steps, % of the record's own level (0: the Backing alone)
MIX_PARTS = ("guitar", "drums", "bass", "vocals")  # the stem mixer's faders (D102), in the page's order
MIX_LABELS = {"guitar": "Guitar", "drums": "Drums", "bass": "Bass & keys", "vocals": "Vocals"}
MIX_STEMS = ("guitar", "drums", "vocals")  # the stems studio keeps (KEEP_STEMS): "bass" is the Backing's rest


def sample_rate(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=sample_rate",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True, timeout=30).stdout.strip()
    return int(out) if out.isdigit() and int(out) >= 8000 else 48000  # ffprobe says 0 for a non-audio file


def count_in(grid, cue, first, n=COUNT_IN):
    """The count-in: n beats at the tempo of the part you're about to play, counted back from the beat
    your first note lands on, so "1 2 3 4" puts you on it. Not the tracker's beats before the first
    note: a run-in is often the end of the part before, in another tempo, and its beats then drift
    off the drums 140-370 ms (In the Name of God's unison, experiments D63). Beats before the cue are
    left out. -> (times, the first played beat)."""
    import numpy as np
    after = [b for b in grid.get("beats", []) if b >= first - 0.12][:9]
    if len(after) < 3:
        return [], None
    period = float(np.median(np.diff(after)))
    anchor = after[0] if abs(after[0] - first) <= 0.35 * period else first
    return [round(anchor - k * period, 4) for k in range(n, 0, -1) if anchor - k * period >= cue - 0.01], anchor


def click_track(grid, cue, end, path, mode="on", sr=48000, shift=0.0):
    """A click on the song's own beats (studio_analysis.grid, experiments D60) as a FLAC on the
    Record's timeline: silence, then a 25 ms blip on each beat, higher on bar 1. mpv mixes it in
    before the time-stretch, so it stays on the drums at any speed and loops with the Section.
    `sr` must be the played file's own rate: mpv mixes a track at another rate ~30 ms off (D60).
    Before the first note it's the count-in (count_in: the played part's tempo, the first count high);
    mode "count-in" stops there, "on" carries on with every beat. The grid is in the Record's time;
    `shift` (s) moves it onto another file's (a Backing runs stem_lag late). -> path."""
    import numpy as np
    first = grid.get("first_note", cue)
    counts, anchor = count_in(grid, cue, first)
    beats = list(counts)
    if mode != "count-in":
        start = anchor - 0.05 if anchor is not None else first - 0.05
        beats += [b for b in grid.get("beats", []) if start <= b <= end]
    downs = set(round(b, 3) for b in grid.get("downbeats", []))
    if len(counts) == COUNT_IN:
        downs.add(round(counts[0], 3))  # "one"
    n = int((end + 1.0) * sr)
    y = np.zeros(n, dtype=np.int16)
    t = np.arange(int(0.025 * sr)) / sr
    for b in beats:
        f = 1760.0 if round(b, 3) in downs else 1320.0
        blip = (CLICK_PEAK * 32767 * np.sin(2 * np.pi * f * t) * np.exp(-t / 0.006)).astype(np.int16)
        i = int(round((b + shift) * sr))
        y[i:i + len(blip)] = blip[:max(0, min(len(blip), n - i))]
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp" + path.suffix)
    codec = "flac" if path.suffix == ".flac" else "pcm_s16le"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "s16le", "-ar", str(sr), "-ac", "1", "-i", "-",
                    "-c:a", codec, str(tmp)], input=y.tobytes(), check=True, timeout=120)
    tmp.replace(path)
    return path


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
    import rig_host
    want = [(f"{c}:{p}", dst) for (c, p), dst in zip(qtractor_rig.PRACTICE_PORTS, rig_host.RECORD_PRINT_IN)]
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

    def __init__(self, record, cue, end, speed, gain_db, ao=None, sock=None, loop=True, paused=False, click=None,
                 guide=None, stems=(), main=1.0):
        """guide: (the guitar stem, its level 0-1) to play under a Backing (D79). stems: [(a stem, its
        coefficient)] and main: the Backing's own level, the stem mixer's (D102, mix_coefs)."""
        args, env = ao if ao is not None else jack_ao()
        stems = list(stems or ())
        self._mix = (bool(click), gain_db, guide is not None)
        self._stems = [str(p) for p, _ in stems]
        self._levels = (main, [c for _, c in stems])
        if click:  # mixed in before the stretch, so it keeps to the beat at any speed (D60); its own level,
            # not the Record's gain (that --af applies to the mix)
            args = [*args, f"--audio-files={click}"]
        if guide is not None:  # the record's guitar stem, the Backing's own clock (both Demucs, D60)
            args = [*args, f"--audio-files-append={guide[0]}"]
        for path, _ in stems:  # the stem mixer's other parts, on the same clock
            args = [*args, f"--audio-files-append={path}"]
        if click or guide is not None or stems or main != 1.0:
            args = [*args, f"--lavfi-complex={mix_graph(bool(click), gain_db, guide[1] if guide is not None else None, main, [c for _, c in stems])}"]
        self._cmd_lock = threading.Lock()
        runtime = Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp")
        self.sock = Path(sock or runtime / f"fcb-practice-{os.getpid()}.sock")
        self.sock.unlink(missing_ok=True)
        self.proc = subprocess.Popen(
            ["mpv", "--no-config", "--no-video", "--no-terminal", "--idle=no", f"--input-ipc-server={self.sock}",
             f"--start={cue}", *([f"--ab-loop-a={cue}", f"--ab-loop-b={end}", "--ab-loop-count=inf"] if loop else [f"--end={end}"]),
             f"--speed={speed}", f"--af={STRETCH},lavfi=[volume={gain_db}dB]", *(["--pause"] if paused else []),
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
        with self._cmd_lock:  # the worker and the pass watcher both ask
            return self._command(cmd)

    def position(self):
        """Where in the Record it is (s), or None."""
        try:
            return self.command("get_property", "time-pos")
        except (OSError, RuntimeError, ValueError):
            return None

    def _command(self, cmd):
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

    def set_guide(self, level):
        """The guide guitar's level (0-1), live: mpv rebuilds its mix in a few ms (D79). False if this
        player has no guide input."""
        click, gain_db, has = self._mix
        if not has:
            return False
        main, coefs = self._levels
        self.command("set_property", "lavfi-complex", mix_graph(click, gain_db, level, main, coefs))
        return True

    def set_mix(self, guide, stems, main):
        """The stem mixer's levels, live (D102): the guide's level, [(stem, coefficient)] and the Backing's
        own. False if this player lacks one of those inputs (the caller restarts it with them)."""
        click, gain_db, has = self._mix
        if (guide is not None and not has) or [str(p) for p, _ in stems] != self._stems:
            return False
        coefs = [c for _, c in stems]
        self.command("set_property", "lavfi-complex", mix_graph(click, gain_db, (guide or 0.0) if has else None, main, coefs))
        self._levels = (main, coefs)
        return True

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


def mix_graph(click, gain_db, guide=None, main=1.0, stems=()):
    """mpv's lavfi-complex: the main file (aid1, at `main`), the click (aid2, its own level: the Record's
    gain is applied to the mix after), the guide guitar stem (next aid, at `guide` 0-1, D79), then the
    stem mixer's stems, each at its coefficient (D102: negative takes a part out of the Backing)."""
    parts, ins, k = [], ["[aid1]"], 2
    if main != 1.0:
        parts.append(f"[aid1]volume={float(main):.3f}[m]")
        ins = ["[m]"]
    if click:
        parts.append(f"[aid{k}]volume={-gain_db}dB[c]")
        ins.append("[c]")
        k += 1
    if guide is not None:
        parts.append(f"[aid{k}]volume={max(0.0, min(1.0, float(guide))):.3f}[g]")
        ins.append("[g]")
        k += 1
    for n, c in enumerate(stems):
        parts.append(f"[aid{k}]volume={float(c):.3f}[s{n}]")
        ins.append(f"[s{n}]")
        k += 1
    parts.append(f"{''.join(ins)}amix=inputs={len(ins)}:normalize=0[ao]")
    return ";".join(parts)


def mix_stems(s):
    """{part: path} of the stems the mixer plays beside a Section's Backing (studio's, D57/D102)."""
    try:
        import studio
        d = studio.stems_dir(Path(s["record"]).stem)
    except Exception:  # noqa: BLE001 - no studio song: no stems
        return {}
    return {p: d / f"{p}.flac" for p in MIX_STEMS if (d / f"{p}.flac").is_file()}


def backing_vocals(s):
    """Does the Section's Backing keep the vocals (no-guitar) or take them out too (no-guitar-no-vocals)?"""
    return "no-vocals" not in Path(str(s.get("backing_record") or "")).name


def mix_levels(state, s):
    """The Section's mix, % per part: its saved one (state["mixes"]), else the Backing as made: the
    guide's level for the guitar, the band at 100, the vocals as the Backing has them."""
    saved = (state.get("mixes") or {}).get(section_key(s)) or {}
    out = {"guitar": int(state.get("guide", 0) or 0), "drums": 100, "bass": 100, "vocals": 100 if backing_vocals(s) else 0}
    for p in MIX_PARTS:
        try:
            out[p] = max(0, min(100, int(saved.get(p, out[p]))))
        except (TypeError, ValueError):
            pass
    return out


def mix_coefs(s, levels):
    """The mixer's % levels -> (the Backing's level, {stem: coefficient}). The Backing is everything but
    the guitar (and the vocals, if it took them out), so at the rest's level r each kept stem adds the
    difference: drums d - r, vocals v - r (or v), the guitar g on its own."""
    r = levels["bass"] / 100
    return r, {"guitar": levels["guitar"] / 100, "drums": levels["drums"] / 100 - r,
               "vocals": levels["vocals"] / 100 - (r if backing_vocals(s) else 0.0)}


def mix_brief(state, s, hearing):
    """The mixer as the panels and the phone show it."""
    stems = mix_stems(s)
    has_backing = bool(s.get("backing_record"))
    ok = has_backing and all(p in stems for p in MIX_STEMS)
    levels = mix_levels(state, s)
    default = levels == mix_levels({**state, "mixes": {}}, s)
    why = "" if ok and hearing == "backing" else ("Hear the Backing to mix the parts" if ok
                                                  else "The mixer needs the song's Backing and stems (STUDIO makes them)")
    return {"ok": ok, "on": ok and hearing == "backing", "why": why, "custom": not default,
            "parts": [{"part": p, "label": MIX_LABELS[p], "level": levels[p]} for p in MIX_PARTS]}


def guide_stem(s):
    """The guitar stem a Section's guide plays, if its song has one (studio's stems, D57)."""
    try:
        import studio
        p = studio.stems_dir(Path(s["record"]).stem) / "guitar.flac"
    except Exception:  # noqa: BLE001 - no studio song: no guide
        return None
    return p if p.is_file() else None


def headphone_cue():
    """Two short beeps in the headphones (the interface the rig plays through), not waited for."""
    cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "guitarmood/cue-dropped.wav"
    try:
        if not cache.exists():
            cache.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                            "aevalsrc='0.25*sin(2*PI*1320*t)*lt(mod(t\\,0.22)\\,0.11)':d=0.44:s=48000",
                            "-ac", "2", str(cache)], check=True, timeout=10)
        args, env = jack_ao()
        subprocess.Popen(["mpv", "--no-config", "--no-video", "--no-terminal", *args, str(cache)],
                         env={**os.environ, **env}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         stdin=subprocess.DEVNULL, start_new_session=True)
    except (OSError, subprocess.SubprocessError):
        pass  # the warning is still on screen


class QtractorTransport:
    """The rig's recorder: Qtractor's armed tracks (Rig Print, DI, Record Print) via MMC, or rigd's
    recorder, which takes the same MMC and writes the same three files (rig_host.py)."""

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

    outside_click = False  # True in GuitarMood: its metronome strikes the click (metronome_bridge.py, D116)

    def __init__(self, section=None, notify=None, player=Mpv, ao=None, transport=None, angles=None, link=None, cue=None,
                 grid_runner=None, capture=None, scorer=None, cues=None, on_sound=None, hear=None):
        self.section_path = Path(section or SECTION)
        # a camera dropping mid-Take is heard as well as shown (two beeps in the headphones); only
        # with the real player, so a test never beeps
        self.cue = cue if cue is not None else (headphone_cue if player is Mpv and ao is None else (lambda: None))
        # the headphone cues (cues.py, D100): spoken speed, chimes, take counts; tests pass a list's append
        if cues is None:
            import cues as cues_mod
            cues = cues_mod.play if player is Mpv and ao is None else (lambda *names: None)
        self._cue_out = cues
        self._cue_wait = []  # cues held for the loop's next run-in, so none lands on the notes
        # a Section's sound (D100): (sound, pitch_st, name) when practice or filming starts on it. The
        # router sends the preset's switch (fcb_router.Router._sound); GuitarMood says the record's pitch
        # when the rig is elsewhere, and never moves it (D138).
        self.on_sound = on_sound or (lambda sound, pitch, name: None)
        self.hear_cmd = hear  # FILM's SW3 HEAR LAST: the player command (tests pass their own)
        self._hear_proc = None
        self.state_path = self.section_path.with_name("practice-state.json")
        self.takes_dir = self.section_path.with_name("takes")
        self.notify = notify or (lambda text: None)
        self.player_cls, self.ao = player, ao
        self.transport = transport or QtractorTransport()
        self.link = link or (link_record_print if ao is None else (lambda: True))
        self.player = self.section = self.take = None
        self.on = False
        self.speed = SPEED_START
        # coaching (D60): the beat grid, clicks, passes heard and scored. Only the real player
        # listens to the guitar and scores by default (coach.py, D59); tests pass their own.
        real = player is Mpv and ao is None
        self.grids_dir = self.section_path.with_name("grids")
        self.clicks_dir = self.section_path.with_name("clicks")  # a few small FLACs, pruned
        self.passes_dir = self.section_path.with_name("passes")
        self.log_path = self.section_path.with_name("practice-log.jsonl")
        self.grid_runner = grid_runner or subprocess.run
        self.capture_cls = capture or pc.Capture
        self.scorer = scorer if scorer is not None else (pc.default_scorer if real and pc.scorer_available() else None)
        self.passes = self.capture = None
        self.now = {}
        self._fetching, self._rates = set(), {}
        self._scoring = threading.Lock()
        self._clean_run, self._clean_at = 0, None
        self._lat = []
        self._turn = None  # HEAR, THEN PLAY (D79): "hear" or "play", the pass going round now; None: off
        self._lock = threading.Lock()
        self._take_lock = threading.Lock()
        self._jobs = queue.Queue()
        self._worker = threading.Thread(target=self._work, daemon=True, name="practice")
        self._worker.start()
        self.angles = []
        self._jobs.put((self._open_angles, angles))
        # TODAY'S PLAN (D74): today's run, if one was going when GuitarMood closed. It waits, paused,
        # until SW1 or RESUME sets its step up again; its time so far is kept.
        self._plan_lock = threading.RLock()
        self.plan_run = load_run(self.section_path)
        if self.plan_run is not None and self.plan_run["state"] == "running":
            plans.resumed(self.plan_run, time.time())
        self._plan_on = False
        self._mock = None  # the Section key whose next played pass is TODAY'S PLAN's MOCK TAKE (D104)
        self._plan_ticker = None
        self._plan_quit = threading.Event()
        self.film = None  # FILM IT (filming.Session, D76): armed or filming, it answers the switches first

    # ---- the switches (router thread: no waiting here)
    def press(self, action, arg=None):
        """SW1-5 ("practice", "slower", "faster", "record", "discard"), or from GuitarMood:
        ("select", id), ("hear", "song"/"backing"), ("next",), ("stop",) (the studio previews),
        ("angles",) (the CAMERAS panel saved angles.json), and the coaching: ("click", "off"/"count-in"/
        "on"), ("loop", "i-j" bars from 0, or "" for the whole Section), ("trainer", "on"/"off"),
        ("drill",) (loop the weak spots at a speed they come out clean at, the trainer on: D71), and
        ("plan", "start"/"next"/"resume"/"stop") (TODAY'S PLAN, D74). While a plan runs, SW5 (no Take
        to keep or discard) and "next" are its NEXT STEP, and SW1 resumes one paused by a restart.
        ("film", "arm:ID"/"start:ID"/"next"/"stop"/"disarm") is FILM IT (filming.py, D76): while it's
        armed or filming, its session answers the switches first."""
        if action == "film":
            import filming  # noqa: E402 - beside this file
            return filming.press(self, arg)
        if action in FILM_ACTIONS:  # the FILM bank's bottom row (bank 8, D100)
            return self._film_press(action)
        if action == "cues":  # the headphone cues on or off (D100)
            on = arg in ("on", True, "1", "true")
            self._remember_value("cues", on)
            return f"Headphone cues {'on' if on else 'off'}"
        if self.film is not None and (said := self.film.press(action, arg)) is not None:
            return said
        if action == "record":
            return self._record_press()
        if action == "discard":
            if self.take and self.take["state"] in ("recording", "pending"):
                return self._discard_press()
            action = "next"  # SW5 with no Take to decide on: the next Section
        if self.take and self.take["state"] in ("recording", "stopping"):
            return f"Take {self.take['n']} is recording: in FILM (bank 8) SW4 stops and keeps it, SW2 records it again"
        if action == "play":  # LEARN's SW1 (D100)
            return self._play_press()
        if action == "drill-cycle":  # LEARN's SW4 (D100)
            return self._drill_cycle()
        if action == "plan":  # TODAY'S PLAN (D74)
            return self._plan_press(arg)
        if action == "mix":  # the stem mixer (D102): "part=0-100" or "reset", kept per Section
            return self._mix_press(arg)
        if action in ("click", "click-sound", "click-level", "loop", "trainer", "latency", "drill", "guide", "hearfirst"):  # GuitarMood's coaching controls
            return self._coach_press(action, arg)
        if action == "grid":  # GuitarMood wants the current Section's bars, Practice on or not
            try:
                s = self.section or load_section(self.section_path)
            except SectionError as e:
                return f"Bars: {e}"
            if pc.cached_grid(s, self.grids_dir) is None:
                self._fetch_grid(s)
            return f"Finding the bars in {s['name']}"
        if action == "angles":  # GuitarMood's CAMERAS panel saved angles.json
            self._jobs.put((self._close_angles,))
            self._jobs.put((self._open_angles, None))
            return "Cameras: reloading angles.json"
        if action == "stop":  # the studio's preview is about to play: the loop stops, nothing else changes
            return self._toggle() if self.on else "Practice is off"
        if action == "practice":
            return self._plan_press("resume") if self._plan_paused() else self._toggle()
        if action == "next":
            return self._plan_press("next") if self._plan_running() else self._next()
        if action == "select":
            return self._select(arg)
        if action == "hear":
            return self._hear(arg)
        return self._nudge(-SPEED_STEP if action == "slower" else SPEED_STEP)

    # ---- what plays: the song (the Record) or its Backing (the guitar removed), for every Section
    def hearing(self):
        return self._state().get("hear", "song")

    def _playing(self, s):
        """-> (the file to play, what to call it). A Section with no Backing yet plays the song."""
        if self.hearing() == "backing":
            if s.get("backing_record"):
                return s["backing_record"], "Backing"
            return s["record"], "song (no Backing yet)"
        return s["record"], "song"

    def _label(self, s):
        lib = library(self.section_path)
        ids = [x["id"] for x in lib]
        sid = current_id(s, self.section_path)
        where = f"{ids.index(sid) + 1}/{len(ids)} " if sid in ids else ""
        what = self._playing(s)[1]
        return f"{where}{s['name']}" + ("" if what == "song" else f" · {what}")

    def _toggle(self):
        if self.on:
            self.on = False
            self._cue_wait = []
            self._jobs.put((self._stop,))
            return "Practice off"
        try:
            self.section = load_section(self.section_path)
        except SectionError as e:
            return f"Practice: {e}"
        self.speed = self._saved().get(section_key(self.section), SPEED_START)
        self.on = True
        self._apply_sound(self.section)  # before the loop: its first notes are on the Section's preset
        self._jobs.put((self._start, dict(self.section), self.speed))
        return f"Practice {pct(self.speed)} · {self._label(self.section)}"

    def _switched(self, s):
        """A new Section (or song/Backing): restart the loop on it if Practice is on."""
        before, self.section = self.section, s
        if not self.on:
            return f"Section {self._label(s)} · SW1 practices it"
        self.speed = self._saved().get(section_key(s), SPEED_START)
        if before is None or section_key(before) != section_key(s):  # a new Section: its sound, once
            self._apply_sound(s)
        self._jobs.put((self._start, dict(s), self.speed))
        return f"Practice {pct(self.speed)} · {self._label(s)}"

    def _next(self):
        lib = library(self.section_path)
        if not lib:
            return f"No Sections saved in {library_dir(self.section_path)}"
        ids = [x["id"] for x in lib]
        cur = current_id(section_path=self.section_path)
        nxt = ids[(ids.index(cur) + 1) % len(ids)] if cur in ids else ids[0]
        return self._select(nxt)

    def _select(self, section_id):
        try:
            s = select(section_id, self.section_path)
        except (SectionError, OSError) as e:
            return f"Section: {e}"
        return self._switched(s)

    def _hear(self, mode):
        if mode not in ("song", "backing"):
            return f"Hear: {mode!r}? (song or backing)"
        self._remember_value("hear", mode)
        try:
            s = load_section(self.section_path)
        except SectionError as e:
            return f"Hear the {mode} · {e}"
        return self._switched(s)

    def _nudge(self, step):
        if not self.on:
            return "Practice is off: SW1 starts it"
        new = round(min(SPEED_TOP, max(SPEED_MIN, self.speed + step)), 2)
        if new == self.speed:
            return f"Practice {pct(new)} · {'the fastest' if step > 0 else 'the slowest'}"
        self.speed = new
        self._jobs.put((self._set_speed, new))
        self._remember("speeds", section_key(self.section), new)
        self.cues(cue_name_speed(new))
        return f"Practice {pct(new)} · {self.section['name']}"

    def _record_press(self, film=None):
        """SW4. film: a FILM IT session (filming.Session) records this Take: it gets the finished Take
        (filming.Session.take_done) instead of SW4/SW5 deciding, and the Take counts in (D76)."""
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
            if t["dir"].exists():  # two Takes in one second (FILM IT's back-to-back Takes, in a test)
                t["dir"] = t["dir"].with_name(f"{t['dir'].name}-{n}")
            if film is not None:
                t["film"] = film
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
        self._plan_quit.set()
        if self.film is not None:  # FILM IT: its thread stops; a Take recording is kept, undecided
            self.film.close()
        with self._plan_lock:  # a plan going on is saved as it is: it resumes after a restart today
            r = self.plan_run
            if r is not None and r["state"] == "running":
                plans.count(r, False, time.time())
        if r is not None:
            self._plan_save()
        self.on = False
        with self._take_lock:
            t = self.take
            if t and t["state"] == "recording":  # shutting down mid-Take: keep the files, undecided
                t["state"] = "stopping"
                self._jobs.put((self._finish, t, None))
        self._jobs.put((self._stop,))  # the loop and HEAR LAST's player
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
        self._write(lambda state: state.setdefault(kind, {}).__setitem__(key, value), kind[:-1])

    def _remember_value(self, key, value):
        self._write(lambda state: state.__setitem__(key, value), key)

    def _write(self, change, what):
        with self._lock:
            state = self._state()
            change(state)
            try:
                self.state_path.parent.mkdir(parents=True, exist_ok=True)
                tmp = self.state_path.with_suffix(".tmp")
                tmp.write_text(json.dumps(state, indent=1))
                tmp.replace(self.state_path)
            except OSError as e:
                self.notify(f"Practice: couldn't save the {what} ({e})")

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

    def _gain(self, s, record=None):
        """The level for one file over the Section (the song and its Backing each get their own)."""
        record = record or s["record"]
        key = section_key({**s, "record": record})
        gain = self._state().get("gains", {}).get(key)
        if gain is None:
            gain = gain_for(*measure(record, s["cue"], s["end"]))
            self._remember("gains", key, gain)
        return gain

    def _start(self, s, speed):
        self._stop()
        if not self.on:  # switched off again while this was queued
            return
        record = self._playing(s)[0]
        gain = self._gain(s, record)
        a, first, b = s["cue"], s.get("first_note", s["cue"]), s["end"]
        loop = self._loop_of(s)
        mode = self.click_mode()
        grid = pc.cached_grid(s, self.grids_dir)
        if grid is None and (loop or mode != "off"):
            self._fetch_grid(s)  # in the background; the loop restarts with them once it's here
        note = None
        if grid is not None and loop:
            try:
                a, first, b = pc.loop_range(grid, s, loop)
            except ValueError as e:
                note = f"Loop: {e}"
        click = None
        if grid is not None and mode != "off":
            if grid.get("steady") and self.outside_click:
                pass  # struck beside the record, not stretched with it (D116)
            elif grid.get("steady"):
                click = self._click(s, grid, record, a, first, b, mode)
            else:
                note = "No steady beat in this Section, so no click: its run-in counts you in"
        guide = self._guide_input(s, record)
        self._turn = ("hear" if self.hear_first() else None) if guide is not None else None
        if self.hear_first() and guide is None:
            note = "Hear, then play needs the Backing and the song's guitar stem (STUDIO makes them)"
        if guide is not None:
            guide = (guide, 1.0 if self._turn == "hear" else self.guide_level() / 100)
        stems, main = self._mix_inputs(s, record)
        self.player = self.player_cls(record, a, b, speed, gain, ao=self.ao, **({"click": click} if click else {}),
                                      **({"guide": guide} if guide is not None else {}),
                                      **({"stems": stems, "main": main} if stems or main != 1.0 else {}))
        self.link()
        if not self.on:
            self._stop()
            return
        self.now = {"key": section_key(s), "section": s, "a": a, "first": first, "b": b, "loop": loop}
        self._listen(speed)
        if note:
            self.notify(note)

    def _set_speed(self, speed):
        if self.player is not None and self.player.alive():
            self.player.set_speed(speed)
            if self.passes is not None:
                self.passes.speed_changed(speed)

    def _stop(self):
        self._stop_hearing()
        if self.passes is not None:
            self.passes.close()
            self.passes = None
        if self.player is not None:
            self.player.close()
            self.player = None
        if not self.on and self.capture is not None:  # Practice is off (or a Take): stop listening too
            self.capture.close()
            self.capture = None

    # ---- coaching (practice_coach, experiments D60): click, bar loops, each pass scored
    def click_mode(self):
        m = self._state().get("click", "off")
        return m if m in CLICK_MODES else "off"

    def click_lag(self):
        """How late the file playing runs against the beat grid (a Backing's encoder delay, D60), for the metronome."""
        now = self.now or {}
        s = now.get("section")
        if not s or str(self._playing(s)[0]) == str(s["record"]):
            return 0.0
        return float((pc.cached_grid(s, self.grids_dir) or {}).get("stem_lag", 0.0) or 0.0)

    def trainer_on(self):
        return bool(self._state().get("trainer", False))

    def guide_level(self):
        """The guide guitar's level, % (D79): the Section's mix's guitar once saved (D102)."""
        try:
            st = self._state()
            if self.section is not None:
                return mix_levels(st, self.section)["guitar"]
            return max(0, min(100, int(st.get("guide", 0) or 0)))
        except (TypeError, ValueError):
            return 0

    def _mix_inputs(self, s, record):
        """The stem mixer's extra inputs under this file: ([(stem, coefficient)], the Backing's level), only
        under the Section's Backing and only for the parts whose level is off it ([] and 1.0 otherwise)."""
        if str(record) != str(s.get("backing_record") or ""):
            return [], 1.0
        stems = mix_stems(s)
        main, coefs = mix_coefs(s, mix_levels(self._state(), s))
        return [(stems[p], coefs[p]) for p in ("drums", "vocals") if p in stems and abs(coefs[p]) > 1e-6], main

    def hear_first(self):
        return bool(self._state().get("hear_first", False))

    def _guide_input(self, s, record):
        """The guitar stem to mix under this file, or None: only under the Section's Backing, and only
        when wanted (a level above 0, or HEAR, THEN PLAY on), so a plain Backing plays as before."""
        if str(record) != str(s.get("backing_record") or "") or not (self.guide_level() or self.hear_first()):
            return None
        return guide_stem(s)

    def _turn_wrap(self):
        """HEAR, THEN PLAY: the loop went round, so the other turn starts: the guide up full to hear it,
        or down to the owner's level to play it (the watcher's thread; mpv's mix changes live)."""
        if self._turn is None or self.player is None:
            return
        self._turn = "play" if self._turn == "hear" else "hear"
        try:
            self.player.set_guide(1.0 if self._turn == "hear" else self.guide_level() / 100)
        except (OSError, RuntimeError, ValueError):
            return
        self.notify("Your turn: play it" if self._turn == "play" else "Listen: the record's guitar")

    def _remember_mix(self, s, levels):
        key = section_key(s)

        def change(st):
            mixes = st.setdefault("mixes", {})
            mixes[key] = {**mix_levels(st, s), **levels}
            if mixes[key] == mix_levels({**st, "mixes": {}}, s):
                mixes.pop(key)  # back as the Backing was made: nothing to remember
        self._write(change, "mix")

    def _mix_press(self, arg):
        """The stem mixer (D102): one part's level, or every part back as the Backing was made."""
        try:
            s = self.section or load_section(self.section_path)
        except SectionError as e:
            return f"Mix: {e}"
        arg = str(arg or "")
        if arg == "reset":
            self._write(lambda st: (st.get("mixes") or {}).pop(section_key(s), None), "mix")
            text = "Mix: the Backing as it was made"
        else:
            part, _, level = arg.partition("=")
            if part not in MIX_PARTS:
                return f"Mix: {part!r}? ({', '.join(MIX_PARTS)})"
            try:
                level = max(0, min(100, int(float(level))))
            except ValueError:
                return f"Mix: {arg!r}? (part=0-100)"
            if not mix_brief(self._state(), s, "backing")["ok"]:
                return "Mix: the mixer needs the song's Backing and stems (STUDIO makes them)"
            self._remember_mix(s, {part: level})
            text = f"Mix: {MIX_LABELS[part]} {level} %"
        if self.hearing() != "backing":
            return text + " (it plays under the Backing: hear the Backing to use it)"
        if self.on and self.section is not None and section_key(self.section) == section_key(s):
            self._jobs.put((self._apply_mix, dict(s)))
        return text

    def _apply_mix(self, s):
        """The mix heard: live when the player has every input it needs, else the loop restarts with them."""
        record = self._playing(s)[0]
        stems, main = self._mix_inputs(s, record)
        guide = self._guide_input(s, record)
        level = 1.0 if self._turn == "hear" else self.guide_level() / 100
        p = self.player
        if p is not None and p.alive() and hasattr(p, "set_mix"):
            try:
                if p.set_mix(level if guide is not None else None, stems, main):
                    return
            except (OSError, RuntimeError, ValueError):
                pass
        if self.on:
            self._start(s, self.speed)

    def _loop_of(self, s):
        loop = self._state().get("loops", {}).get(section_key(s))
        return list(loop) if loop else None

    def _fetch_grid(self, s):
        key = section_key(s)
        with self._lock:
            if key in self._fetching:
                return
            self._fetching.add(key)

        def run():
            try:
                self.notify(f"Finding the beat in {s['name']} (the first time takes a minute)")
                g = pc.fetch_grid(s, self.grids_dir, run=self.grid_runner)
                n = len(pc.bars(g, s))
                self.notify(f"{n} bars in {s['name']}" + ("" if g.get("steady") else " · no steady beat for a click")
                            if n else f"No bars found in {s['name']}")
            except Exception as e:  # noqa: BLE001 - said, and Practice goes on without it
                self.notify(f"Couldn't find the beat: {e}")
                return
            finally:
                with self._lock:
                    self._fetching.discard(key)
            if self.on and self.section is not None and section_key(self.section) == key:
                self._jobs.put((self._start, dict(self.section), self.speed))
        threading.Thread(target=run, daemon=True, name="practice-grid").start()

    def _click(self, s, grid, record, a, first, b, mode):
        shift = grid.get("stem_lag", 0.0) if str(record) != str(s["record"]) else 0.0  # a Backing runs late (D60)
        sr = self._rates.get(str(record)) or self._rates.setdefault(str(record), sample_rate(record))
        name = hashlib.sha1(json.dumps([CLICK_VERSION, str(record), section_key(s), mode, a, first, b, shift, sr,
                                        grid.get("beats", [])[:3]]).encode()).hexdigest()[:16]
        path = self.clicks_dir / f"{name}.flac"
        if not path.is_file():
            path.parent.mkdir(parents=True, exist_ok=True)
            for old in sorted(path.parent.glob("*.flac"), key=lambda f: f.stat().st_mtime)[:-8]:
                old.unlink(missing_ok=True)  # a few kept, not one per tweak forever
            click_track({**grid, "first_note": first}, a, b, path, mode, sr=sr, shift=shift)
        return path

    def _count_in(self, s):
        """The count-in click for a Take from the cue (FILM IT, D76): the Section's own, once its beat
        grid is cached and steady; else None (its run-in counts you in)."""
        grid = pc.cached_grid(s, self.grids_dir)
        if grid is None or not grid.get("steady"):
            return None
        first = s.get("first_note", s["cue"])
        try:
            return self._click(s, grid, s["record"], s["cue"], first, s["end"], "count-in")
        except (OSError, subprocess.SubprocessError, ValueError) as e:
            self.notify(f"FILM IT: no count-in ({e})")
            return None

    def _listen(self, speed):
        """Watch the loop's passes: each is scored (with a scorer), and a plan step ends only as one does."""
        plan_on = self.plan_live()
        if (self.scorer is None and not plan_on and self._turn is None) or not hasattr(self.player, "position"):
            return
        if self.scorer is not None and (self.capture is None or not self.capture.alive()):
            try:
                self.capture = self.capture_cls()
            except (OSError, RuntimeError, SystemExit) as e:
                self.notify(f"Scoring off: can't hear the guitar ({e})")
                self.scorer = None
                if not plan_on:
                    return
        now = dict(self.now)
        with self._plan_lock:  # this player's wraps count for the step it was set up for, and no other
            at = self.plan_run["step"] if plan_on and self.plan_run is not None else None
        turns = self._turn is not None

        def wrapped():
            if at is not None:
                self._wrapped(at)
            if turns:
                self._turn_wrap()
            self._flush_cues()  # the run-in: cues held off the last pass's notes (D100)
        self.passes = pc.Passes(self.player, now["a"], speed, lambda t0, t1, sp: self._pass_heard(now, t0, t1, sp),
                                on_wrap=wrapped)

    def _pass_heard(self, now, t0, t1, speed):
        """A pass went round (the watcher's thread): score it on its own thread, one at a time."""
        if self.scorer is None or self._turn == "hear":  # a pass heard, not played (D79): not scored
            return
        take = None
        if self._mock is not None and self._mock == now["key"] and not now["loop"]:
            self._mock, take = None, "mock"  # the MOCK TAKE's one attempt: its first played pass (D104)
        if not self._scoring.acquire(blocking=False):
            return  # still scoring the last one: this one goes unscored
        threading.Thread(target=self._score, args=(now, t0, t1, speed, take), daemon=True, name="practice-score").start()

    def recording(self):
        t = self.take
        return bool(t) and t["state"] in ("recording", "stopping")

    def _score(self, now, t0, t1, speed, take=None):
        try:
            time.sleep(0.4)  # the pass's last samples arrive
            x = self.capture.between(t0, t1) if self.capture is not None else []
            if len(x) < 0.8 * (t1 - t0) * pc.SR or pc.level_dbfs(x) < pc.QUIET_DBFS:
                return  # not all heard, or listened to rather than played
            s = now["section"]
            folder = self.passes_dir / slug(s["name"])
            wav = pc.write_wav(folder / f"{time.strftime('%Y%m%d-%H%M%S')}.wav", x)
            for old in sorted(folder.glob("*.wav"))[:-PASSES_KEPT]:
                old.unlink(missing_ok=True)
            while self.recording():  # a Take started: it alone runs until it's done; the pass waits, saved (D66)
                time.sleep(0.5)
            pinned = self._state().get("latency_ms")
            hints = self._state().get("latency_hints") or []
            hint = round(sorted(hints)[len(hints) // 2], 1) if hints and pinned is None else None
            r = self.scorer(wav, {**s, "cue": now["a"], "first_note": now["first"], "end": now["b"]}, speed,
                            latency_ms=pinned, **({"hint_ms": hint} if hint is not None else {}))
            if pinned is None:
                self._learn_latency(r)
                self._learn_hint(r)
            self._keep_notes(now, wav, r)
            self._passed(now, speed, r, wav, take=take)
        except Exception as e:  # noqa: BLE001 - said; Practice goes on
            self.notify(f"Score: {e}")
        finally:
            self._scoring.release()

    def _keep_notes(self, now, wav, r):
        """Each expected note's result beside the pass's DI, for the weak spots (D71)."""
        if not r.get("notes"):
            return
        s = now["section"]
        try:
            ws.save(wav, ws.pass_notes(r, pc.cached_grid(s, self.grids_dir), s,
                                       {"pass": Path(wav).stem, "key": now["key"], "loop": now["loop"]}))
        except OSError as e:
            self.notify(f"Practice: couldn't keep the pass's notes ({e})")

    def _learn_latency(self, r):
        """The rig's capture latency is the same every pass (the player's sound out, the guitar back
        in: one PipeWire graph, one quantum), but in a riff that repeats every 16th the scorer can
        find it a 16th off (D60). So it's learned once: LATENCY_AGREE confident passes in a row that
        agree within LATENCY_SPREAD_MS, then kept and given to every score after."""
        lat, conf = r.get("latency_ms"), r.get("latency_confidence")
        if lat is None or conf is None or conf < LATENCY_CONFIDENCE:
            self._lat = []
            return
        self._lat = (self._lat + [float(lat)])[-LATENCY_AGREE:]
        if len(self._lat) == LATENCY_AGREE and max(self._lat) - min(self._lat) <= LATENCY_SPREAD_MS:
            pinned = round(sorted(self._lat)[LATENCY_AGREE // 2], 1)
            self._remember_value("latency_ms", pinned)
            self.notify(f"Latency learned: {pinned:+.0f} ms (every score uses it from now on)")

    def _learn_hint(self, r):
        """A pass whose notes line up with the right pitches (pitch_ok >= HINT_PITCH) found the real
        latency, not one a note off: its latency joins the hint the next scores also try (D63)."""
        lat, pok = r.get("latency_ms"), r.get("pitch_ok")
        if lat is None or pok is None or pok < HINT_PITCH:
            return
        self._write(lambda st: st.update(latency_hints=((st.get("latency_hints") or []) + [float(lat)])[-HINT_KEPT:]),
                    "latency_hints")

    def _passed(self, now, speed, r, wav=None, say=True, take=None):
        """Log the pass; with the trainer on, CLEAN_RUN clean passes in a row speed it up a step.
        say=False: logged, not said (a FILM IT Take says its own score, D76). take: "film" (a FILM IT Take)
        or "mock" (TODAY'S PLAN's MOCK TAKE), kept in the log so PROGRESS can set take scores against
        practice ones (D104). -> the personal best said, or ""."""
        entry = {"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "section": current_id(now["section"], self.section_path),
                 **({"pass": Path(wav).stem} if wav else {}),  # its DI and notes in passes/<section>/ (D71)
                 "name": now["section"]["name"], "key": now["key"], "speed": speed, "loop": now["loop"],
                 **{k: r.get(k) for k in ("score", "clean", "expected", "hit", "missed", "extra", "timing", "pitch_ok",
                                          "latency_ms", "bars", "rule", "seconds")},
                 **({"take": take} if take else {})}
        try:  # a personal best under the same score rule, said with the score (D72)
            best = progress.best_news(progress.passes(self.log_path), entry)
        except Exception:  # noqa: BLE001 - a nicety: the pass is logged either way
            best = ""
        if best:
            entry["best"] = best
        try:
            with self.log_path.open("a") as f:
                f.write(json.dumps(entry) + "\n")
        except OSError as e:
            self.notify(f"Practice: couldn't log the pass ({e})")
        clean = bool(r.get("clean"))
        self._clean_run = self._clean_run + 1 if clean and self._clean_at == (now["key"], speed) else int(clean)
        self._clean_at = (now["key"], speed)
        text = f"{r.get('score', '?')} · {'clean' if clean else 'not clean'}"
        if take == "mock":
            text = f"Mock take · {text}"
        cue = ["clean"] if clean else []
        live = self.on and self.section is not None and section_key(self.section) == now["key"]
        chain = (self._state().get("chain") or {}).get(now["key"]) if live else None
        if chain and list(now["loop"] or []) == [chain["from"], chain["bars"] - 1]:  # the CHAIN drill (D100)
            text, cue = self._chain_passed(now["key"], chain, clean, text)
        elif self.trainer_on() and live:
            if self._clean_run >= CLEAN_RUN and abs(self.speed - speed) < 1e-6:
                new = clamp_speed(speed + SPEED_STEP)
                self._clean_run = 0
                if new > speed:
                    self.speed = new
                    self._jobs.put((self._set_speed, new))
                    self._remember("speeds", now["key"], new)
                    text = f"{CLEAN_RUN} clean in a row · {pct(speed)} → {pct(new)}"
                    cue = ["step-up", cue_name_speed(new)]
                else:
                    text = f"{CLEAN_RUN} clean at full speed: FILM (bank 8) records the Takes"
            else:
                text += f" · {self._clean_run}/{CLEAN_RUN} at {pct(speed)}"
        if say:
            self.notify(f"Pass · {text}" + (f" · {best}" if best else ""))
            self._cue_gap(*cue, *(["new-best"] if best else []))
        return best

    def _coach_press(self, action, arg):
        if action == "click":
            if arg not in CLICK_MODES:
                return f"Click: {arg!r}? (off, count-in or on)"
            self._remember_value("click", arg)
            text = {"off": "Click off", "count-in": "Click: a count-in only", "on": "Click on"}[arg]
            if self.outside_click and self.section is not None and pc.cached_grid(self.section, self.grids_dir) is not None:
                return text  # GuitarMood's metronome strikes it, live: the record plays on
        elif action == "click-sound":
            self._remember_value("click_sound", str(arg))
            return f"Metronome: {arg}"
        elif action == "click-level":
            arg = max(1, min(5, int(arg)))
            self._remember_value("click_level", arg)
            return f"Metronome level {arg}"
        elif action == "drill":
            return self._drill()
        elif action == "guide":  # the guide guitar's level under the Backing, % (D79)
            try:
                level = max(0, min(100, int(float(arg))))
            except (TypeError, ValueError):
                return f"Guide guitar: {arg!r}? (0-100)"
            had = self._guide_input(self.section, self._playing(self.section)[0]) if self.on and self.section else None
            self._remember_value("guide", level)
            if self.section is not None and (self._state().get("mixes") or {}).get(section_key(self.section)):
                self._remember_mix(self.section, {"guitar": level})  # a Section with its own mix keeps its guide
            text = f"Guide guitar {level} %" if level else "Guide guitar off"
            if self.hearing() != "backing":
                return text + " (it plays under the Backing: hear the Backing to use it)"
            if had is not None and self.player is not None and hasattr(self.player, "set_guide"):
                if self._turn != "hear":  # on a heard pass it's at full; the level is for the played ones
                    try:
                        self.player.set_guide(level / 100)
                    except (OSError, RuntimeError, ValueError):
                        pass
                return text  # live, no restart
        elif action == "hearfirst":
            on = arg in ("on", True, "1", "true")
            self._remember_value("hear_first", on)
            text = "Hear, then play: on (one pass the record's guitar, the next yours)" if on else "Hear, then play: off"
        elif action == "latency":  # forget the learned latency: the next passes learn it again
            self._write(lambda st: (st.pop("latency_ms", None), st.pop("latency_hints", None)), "latency")
            self._lat = []
            return "Latency: learning it again from the next passes"
        elif action == "trainer":
            on = arg in ("on", True, "1", "true")
            self._remember_value("trainer", on)
            self._clean_run = 0
            return f"Speed trainer {'on' if on else 'off'}" + (f": {CLEAN_RUN} clean passes speed it up {pct(SPEED_STEP)}" if on else "")
        else:  # loop: "i-j" (bars, from 0), or "" for the whole Section
            try:
                s = self.section or load_section(self.section_path)
            except SectionError as e:
                return f"Loop: {e}"
            key = section_key(s)
            self._write(lambda st: (st.get("chain") or {}).pop(key, None), "chain")  # a loop by hand ends a chain
            if not arg:
                self._write(lambda st: st.setdefault("loops", {}).pop(key, None), "loop")
                text = f"Loop: all of {s['name']}"
            else:
                try:
                    i, j = (int(x) for x in str(arg).split("-"))
                    assert 0 <= i <= j
                except (ValueError, AssertionError):
                    return f"Loop: {arg!r}? (bars as 3-4)"
                self._remember("loops", key, [i, j])
                text = f"Loop: bars {i + 1}–{j + 1}" if i != j else f"Loop: bar {i + 1}"
        if self.on and self.section is not None:
            self._jobs.put((self._start, dict(self.section), self.speed))
        return text

    def _drill(self):
        """DRILL WEAK SPOTS (D71): loop the worst bar (and its neighbour if that's weak too), with the
        loop's usual run-in, at the fastest speed it came out clean at (else 10 % under the slowest it
        was played at), and the speed trainer on to ramp it up as it comes out clean."""
        try:
            s = self.section or load_section(self.section_path)
        except SectionError as e:
            return f"Drill: {e}"
        grid = pc.cached_grid(s, self.grids_dir)
        if grid is None:
            self._fetch_grid(s)
            return f"Drill: finding the bars in {s['name']} first"
        st = weak_status(s, grid, self.section_path)
        d = st["drill"]
        if d is None:
            return (f"Drill: weak spots need {ws.MIN_PASSES} scored passes over a bar"
                    f" ({st['passes']} so far): play the whole Section a few times")
        key = section_key(s)
        lo, hi = d["loop"]
        self._remember("loops", key, [lo, hi])
        self._write(lambda st: (st.setdefault("drills", {}).__setitem__(key, [lo, hi]),
                                (st.get("chain") or {}).pop(key, None)), "drill")  # SW4's cycle (D100)
        self._remember("speeds", key, d["speed"])
        self._remember_value("trainer", True)
        self._clean_run = 0
        bars = f"bar {lo + 1}" if lo == hi else f"bars {lo + 1}–{hi + 1}"
        why = (f"clean at {pct(d['clean_at'])} before" if d["clean_at"] else
               f"not clean yet at {pct(d['played_at'])}" if d["played_at"] else "new")
        text = f"Drill: {bars} at {pct(d['speed'])} ({why}) · trainer on"
        if self.on and self.section is not None and section_key(self.section) == key:
            self.speed = d["speed"]
            self._jobs.put((self._start, dict(self.section), self.speed))
        else:
            self._toggle()
        return text

    # ---- LEARN's SW1 and SW4 (D100: the bank split), the CHAIN drill, the Section's sound
    def _play_press(self):
        """LEARN's SW1: the loop stops if it plays; else a plan paused by a restart resumes, today's
        plan starts if none ran today, or the loop plays."""
        if self.on:
            return self._toggle()
        if self._plan_paused():
            return self._plan_press("resume")
        if self.plan_run is None:  # none today yet: SW1 is TODAY'S PLAN (a plan with no steps: the loop)
            text = self._plan_press("start")
            if self._plan_running():
                return text
        return self._toggle()

    def _drill_cycle(self):
        """LEARN's SW4: the whole Section -> its weak spots (DRILL, D71) -> the CHAIN drill -> the whole
        Section. With no weak spots ranked yet, it goes straight to the chain."""
        try:
            s = self.section or load_section(self.section_path)
        except SectionError as e:
            return f"Drill: {e}"
        key = section_key(s)
        mode = drill_mode(self._state(), key)
        if mode == "whole":
            text = self._drill()
            if drill_mode(self._state(), key) == "drill":
                self.cues("drill")
                return text
            chained = self._chain_start(s)
            return chained if drill_mode(self._state(), key) == "chain" else f"{text} · {chained}"
        if mode == "drill":
            return self._chain_start(s)
        return self._whole(s)

    def _restart_or_play(self, s, speed=None):
        """A drill set the loop: the loop goes round on it now (restarted), or starts."""
        if self.on and self.section is not None and section_key(self.section) == section_key(s):
            if speed is not None:
                self.speed = speed
            self._jobs.put((self._start, dict(self.section), self.speed))
        elif not self.on:
            self._toggle()

    def _chain_start(self, s):
        """THE CHAIN drill (backward chaining, market idea 6): loop the Section's last bar; each clean
        pass adds the bar before it, until the whole Section goes round. Speed stays where it is."""
        grid = pc.cached_grid(s, self.grids_dir)
        if grid is None:
            self._fetch_grid(s)
            return f"Chain: finding the bars in {s['name']} first"
        n = len(pc.bars(grid, s))
        if n < 2:
            return f"Chain: {s['name']} has {n} bar{'s' if n != 1 else ''}, nothing to chain"
        key = section_key(s)

        def change(st):
            st.setdefault("chain", {})[key] = {"from": n - 1, "bars": n}
            st.setdefault("loops", {})[key] = [n - 1, n - 1]
            (st.get("drills") or {}).pop(key, None)
        self._write(change, "chain")
        self._clean_run = 0
        self.cues("chain")
        self._restart_or_play(s)
        return f"Chain: bar {n} of {n} first · each clean pass adds the bar before it"

    def _whole(self, s):
        key = section_key(s)

        def change(st):
            for k in ("chain", "loops", "drills"):
                (st.get(k) or {}).pop(key, None)
        self._write(change, "loop")
        self.cues("whole")
        self._restart_or_play(s)
        return f"Whole Section: {s['name']}"

    def _chain_passed(self, key, chain, clean, text):
        """A pass of the chain's loop was scored: clean adds the bar before (the loop restarts in its
        run-in), the first bar reached ends the chain on the whole Section. -> (what to say, cues)."""
        if not clean:
            return f"{text} · the chain waits for a clean pass", []
        i, n = chain["from"] - 1, chain["bars"]
        self._clean_run = 0
        if i < 0:
            def done(st):
                for k in ("chain", "loops"):
                    (st.get(k) or {}).pop(key, None)
            self._write(done, "chain")
            said, cue = f"Chain done: all {n} bars clean · the whole Section now", ["chain-done"]
        else:
            def more(st):
                st.setdefault("chain", {})[key] = {"from": i, "bars": n}
                st.setdefault("loops", {})[key] = [i, n - 1]
            self._write(more, "chain")
            said, cue = f"Chain: clean · now from bar {i + 1} ({n - i} of {n} bars)", ["step-up"]
        if self.on and self.section is not None:
            self._jobs.put((self._start, dict(self.section), self.speed))
        return said, cue

    def _apply_sound(self, s):
        """The Section's own sound (D100), once, as practice or filming starts on it: never mid-pass."""
        snd = section_sound(s, self.section_path)
        if snd:
            try:
                self.on_sound(snd.get("sound"), snd.get("pitch_st"), s["name"])
            except Exception as e:  # noqa: BLE001 - the loop plays on whatever preset is on
                self.notify(f"Section sound: {e}")

    # ---- the headphone cues (cues.py, D100)
    def cues_on(self):
        return bool(self._state().get("cues", True))

    def cues(self, *names):
        """Play cues now (unless they're turned off): for a press, said as it happens."""
        if names and self.cues_on():
            self._cue_out(*names)

    def _cue_gap(self, *names):
        """Cues for between passes: now, while the loop is in its run-in (or not playing); else held
        for the next wrap, so a chime never lands on the notes."""
        if not names or not self.cues_on():
            return
        pos, first = None, self.now.get("first")
        if self.on and self.player is not None and hasattr(self.player, "position"):
            try:
                pos = self.player.position()
            except Exception:  # noqa: BLE001 - say it now, then
                pos = None
        if pos is not None and first is not None and pos >= first - 1.0 * self.speed:
            self._cue_wait.extend(names)
            return
        self._cue_out(*names)

    def _flush_cues(self):
        names, self._cue_wait = self._cue_wait, []
        if names and self.on:
            self.cues(*names)

    # ---- FILM's bottom row (bank 8, D100)
    def _film_press(self, action):
        import filming  # noqa: E402 - beside this file
        f = self.film
        busy = f is not None and f.state not in ("armed", "done", "stopped", "failed")
        t = self.take
        plain = t if t and t.get("film") is None else None
        waits = f"Take {plain['n']} waits: SW4 keeps it, SW2 records it again" if plain else ""
        if action == "film-go":  # SW1: START / STOP. The first press arms (GuitarMood's pre-flight may have)
            if busy:
                self.cues("stopped")
                return f.stop()
            if plain and plain["state"] == "recording":
                return self._record_press()  # a Take started elsewhere: stop and keep
            if plain:
                return waits
            if f is not None and f.state == "armed":
                return f.start()
            text = filming.press(self, "arm")
            if self.film is not None and self.film.state == "armed":
                self.cues("film")
                return text.replace("SW1 in bank 8 starts", "SW1 again starts")
            return text
        if action == "retake":  # SW2: this Take again
            if busy:
                if f._recording() is not None:
                    self.cues("again")
                    return self._discard_press()  # the session records it again
                if f.state == "between":
                    self.cues("again")
                    return f.discard_last()
                return f"FILM IT is {f.state}: nothing to take again yet"
            if plain and plain["state"] in ("recording", "pending"):
                said = self._discard_press()
                self.cues("again")
                self._jobs.put((self._retake,))  # after the discard: the worker runs them in order
                return f"{said} · again"
            return "No Take to record again: SW1 starts filming"
        if action == "hear-last":  # SW3
            return self._hear_last()
        if action == "keep":  # SW4: stop now and keep
            if busy:
                return f.stop()
            if plain and plain["state"] in ("recording", "pending"):
                self.cues("kept")
                return self._record_press()
            return "No Take to keep"
        # film-next, SW5: the next Section
        if busy:
            return f"FILM IT is filming {f.name}: SW1 stops it"
        if plain:
            return waits
        if f is not None and f.state == "armed":
            self.film = None  # armed for the Section before
        return self._next()

    def _retake(self):
        self.notify(self._record_press())

    def _last_take_dir(self):
        """The newest Take on disk (any Section): its folder, or None."""
        if not self.takes_dir.is_dir():
            return None
        takes = [d for d in self.takes_dir.glob("*/*") if d.is_dir() and not d.is_symlink() and (d / "take.json").is_file()]
        return max(takes, key=lambda d: d.stat().st_mtime, default=None)

    def _hear_last(self):
        """FILM's SW3: the last Take in the headphones (its mastered preview if it has one, else the
        rig and the song as recorded). SW3 again stops it."""
        if self.recording():
            return "A Take is recording"
        if self._hear_proc is not None and self._hear_proc.poll() is None:
            self._jobs.put((self._stop_hearing,))
            return "Stopped hearing the Take"
        d = self._last_take_dir()
        if d is None:
            return "No Take yet"
        if self.on:
            self.on = False
            self._jobs.put((self._stop,))
        self._jobs.put((self._hear_take, d))
        return f"Hearing the last Take · {d.parent.name} · SW3 stops it"

    def _hear_take(self, d):
        if self.hear_cmd is not None:
            self._hear_proc = self.hear_cmd(d)
            return
        import render  # noqa: E402 - beside this file
        a = render.audio_files(d)
        files = [d / "preview.wav"] if (d / "preview.wav").is_file() else [x for x in (a["rig"], a["record"]) if x]
        if not files:
            self.notify("That Take has no sound to play")
            return
        args, env = jack_ao()
        cmd = ["mpv", "--no-config", "--no-video", "--no-terminal", *args, str(files[0])]
        if len(files) == 2:
            cmd += [f"--external-file={files[1]}", "--lavfi-complex=[aid1][aid2]amix=inputs=2:normalize=0[ao]"]
        self._hear_proc = subprocess.Popen(cmd, env={**os.environ, **env}, stdout=subprocess.DEVNULL,
                                           stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, start_new_session=True)

    def _stop_hearing(self):
        proc, self._hear_proc = self._hear_proc, None
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(2)
            except subprocess.TimeoutExpired:
                proc.kill()

    # ---- TODAY'S PLAN (plan.py, experiments D74)
    def plan_live(self):
        """A plan is running and set up (not paused by a restart)."""
        with self._plan_lock:
            r = self.plan_run
            return r is not None and r["state"] == "running" and self._plan_on

    def _plan_running(self):
        r = self.plan_run
        return r is not None and r["state"] == "running"

    def _plan_paused(self):
        return self._plan_running() and not self._plan_on

    def plan_snapshot(self):
        """A copy of the run, for another thread to read."""
        with self._plan_lock:
            return json.loads(json.dumps(self.plan_run)) if self.plan_run is not None else None

    def playing_now(self):
        """What a plan step's time counts: Practice on (its loop playing), or a Take recording."""
        return bool(self.on) or self.recording()

    def _plan_save(self):
        with self._plan_lock:
            r = self.plan_run
            if r is None:
                return
            r["saved_at"] = time.time()
            try:
                save_run(r, self.section_path)
            except OSError as e:
                self.notify(f"Plan: couldn't save it ({e})")

    def _plan_press(self, arg):
        now = time.time()
        if arg == "start":  # a new plan from today's data (one done, stopped or paused today is replaced)
            try:
                p = today_plan(self.section_path)
            except Exception as e:  # noqa: BLE001 - said
                return f"Plan: {e}"
            if not p["steps"]:
                return f"Plan: {p['note']}"
            with self._plan_lock:
                self.plan_run = plans.new_run(p, now, self.trainer_on())
                self._plan_on = True
            self._plan_save()
            self._plan_ticking()
            return self._plan_setup()
        if not self._plan_running():
            return "No plan running: TODAY'S PLAN in SHORTS starts one"
        if arg == "resume":
            if self._plan_on:
                return "The plan is running"
            self._plan_on = True
            self._plan_ticking()
            return self._plan_setup()
        if arg == "next":
            t = self.take
            if t and t["state"] == "pending":  # the plan never keeps or discards a Take for the owner
                return f"Take {t['n']} waits: in FILM (bank 8) SW4 keeps it, SW2 records it again"
            return self._plan_advance("next", self.plan_run["step"])
        if arg == "stop":
            with self._plan_lock:
                r = self.plan_run
                plans.finish(r, now, "stopped")
                self._plan_on = False
            self._mock = None
            self._remember_value("trainer", bool(r.get("trainer_before")))
            self._plan_save()
            return f"Plan stopped · {sum(r['acc']) / 60:.0f} min played · the summary is in SHORTS"
        return f"Plan: {arg!r}? (start, next, resume or stop)"

    def _plan_advance(self, how, at):
        """The step at `at` ends; the next one is set up, or the plan is done. -> what to say ("" if
        that step had already moved on)."""
        with self._plan_lock:
            r = self.plan_run
            if r is None or r["state"] != "running" or r["step"] != at:
                return ""
            nxt = plans.advance(r, time.time(), how)
            self._plan_on = nxt is not None  # NEXT on a plan paused by a restart picks it up too
        self._plan_save()
        if nxt is None:
            self._mock = None
            self._remember_value("trainer", bool(r.get("trainer_before")))
            if self.on:
                self._toggle()
            return f"Today's plan done · {sum(r['acc']) / 60:.0f} min played · the summary is in SHORTS"
        self._plan_ticking()
        self.cues("next-step")
        return self._plan_setup()

    def _plan_job(self, how, at):
        text = self._plan_advance(how, at)
        if text:
            self.notify(text)

    def _plan_setup(self):
        """Set the current step up (its Section, loop, speed and trainer) and play it, or record its Take."""
        with self._plan_lock:
            r = self.plan_run
            step = plans.current(r) if r is not None else None
            if step is None:
                return ""
            r.update(wraps=0, up=False, take=None)
            head = f"Plan {r['step'] + 1}/{len(r['plan']['steps'])} · {step['title']}"
        if _library_section(step["section"], self.section_path) is None:
            return f"{head}: {step['name']} isn't in the library any more (NEXT STEP skips it)"
        try:
            s = (select(step["section"], self.section_path) if current_id(section_path=self.section_path) != step["section"]
                 else load_section(self.section_path))
        except (SectionError, OSError) as e:
            return f"{head}: {e}"
        self.section = s
        key = section_key(s)
        grid = pc.cached_grid(s, self.grids_dir)
        if grid is None:
            self._fetch_grid(s)  # the bars: weak spots and loops need them
        if step.get("drill") and grid is not None and (d := weak_status(s, grid, self.section_path)["drill"]):
            with self._plan_lock:
                r["drilled"] = list(d["loop"])
            return f"{head} · {self._drill()}"  # D71's drill, exactly
        try:
            best = max((p["speed"] for p in progress.passes(self.log_path) if p["section"] == step["section"]
                        and p["current"] and p["clean"] and not p["loop"]), default=None)
        except Exception:  # noqa: BLE001 - the plan's own speed then
            best = None
        speed, take = plans.resolve_speed(step, best, self._saved().get(key))
        if take:  # PERFORM at full speed: a Take as SW4 records it, waiting for SW4 keep or SW5 discard
            text = self._record_press()
            with self._plan_lock:
                r["take"] = "started" if self.take is not None else None
            return f"{head} · {text}"
        loop = None if step.get("drill") else step.get("loop")
        self._mock = key if step.get("mock") and not loop else None  # D104: its first played pass is the take

        def change(st):
            loops = st.setdefault("loops", {})
            if loop:
                loops[key] = list(loop)
            else:
                loops.pop(key, None)
            st.setdefault("speeds", {})[key] = speed
            st["trainer"] = bool(step.get("trainer"))
        self._write(change, "plan")
        self._clean_run = 0
        if self.on:
            self.speed = speed
            self._apply_sound(s)
            self._jobs.put((self._start, dict(s), speed))
        else:
            self._toggle()
        return (f"{head} · {s['name']} · {plans.bars_words(loop)} · {pct(speed)}" + (" · trainer on" if step.get("trainer") else "")
                + (" · one pass" if step.get("passes") == 1 else f" · {step['minutes']:g} min"))

    def _plan_ticking(self):
        if self._plan_ticker is not None and self._plan_ticker.is_alive():
            return
        self._plan_quit.clear()
        self._plan_ticker = threading.Thread(target=self._plan_tick, daemon=True, name="practice-plan")
        self._plan_ticker.start()

    def _plan_tick(self, every=0.5):
        """While a plan runs: count the step's time while Practice plays, say once when it's up, move on
        when its Take is kept or discarded, and save the run now and then (to resume after a restart)."""
        saved = time.monotonic()
        while not self._plan_quit.wait(every):
            now, say, go = time.time(), "", None
            with self._plan_lock:
                r = self.plan_run
                if r is None or r["state"] != "running" or not self._plan_on:
                    return
                changed = plans.count(r, self.playing_now(), now)
                step = plans.current(r)
                if step.get("take"):
                    if r.get("take") == "started" and self.take is None:
                        go = ("take", r["step"])
                elif not step.get("passes") and not r["up"] and plans.elapsed(r, now) >= step["minutes"] * 60:
                    r["up"], changed = True, True
                    say = f"Plan: time's up for {step['title']} · it moves on when this pass ends (SW5: now)"
            if changed or time.monotonic() - saved >= PLAN_SAVE_S:
                self._plan_save()
                saved = time.monotonic()
            if say:
                self.notify(say)
            if go:
                self._jobs.put((self._plan_job, *go))

    def _wrapped(self, at):
        """A pass of plan step `at` just ended (the watcher's thread): the step moves on if it's due."""
        with self._plan_lock:
            r = self.plan_run
            if r is None or r["state"] != "running" or not self._plan_on or r["step"] != at:
                return
            r["wraps"] += 1
            go = plans.due(r, time.time())
            how = "passes" if (plans.current(r) or {}).get("passes") else "time"
        if go:
            self._jobs.put((self._plan_job, how, at))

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
                    self.cue()
            click = self._count_in(s) if t.get("film") is not None else None  # FILM IT counts you in (D76)
            self.player = self.player_cls(s["record"], s["cue"], s["end"], 1.0, gain, ao=self.ao, loop=False, paused=True,
                                          **({"click": click} if click else {}))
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
                    self.notify(f"Take {t['n']}: the {a.name} Angle dropped (FILM SW2 records it again; the Short can do without it)")
                    self.cue()
            if not player.alive():
                with self._take_lock:
                    if t["state"] == "recording":
                        t["state"] = "stopping"
                        t["reached_end"] = True  # played to the Section's end: a whole Take (FILM IT, D76)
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
        if t.get("film") is not None:  # FILM IT's Take: the session decides, not SW4/SW5 (D76)
            with self._take_lock:
                if self.take is t:
                    self.take = None
            if then == "discard":
                shutil.rmtree(t["dir"], ignore_errors=True)
            t["film"].take_done(t, then)
            return
        if then:
            with self._take_lock:
                if self.take is t:
                    self.take = None
            self._settle(t, then)
            return
        t["state"] = "pending"
        note = f" · {', '.join(missing)} dropped" if missing else ""
        self.notify(f"Take {t['n']} done{note} · FILM SW4 keep · SW2 again")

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
        p = Practice(player=None, angles=[])
        speed = p._saved().get(section_key(s), SPEED_START)
        played, what = p._playing(s)
        p.close()
        print(f"{s['name']}: {s['cue']:.1f}-{s['end']:.1f} s of {played} ({what}) · Speed {pct(speed)}")
    elif args[:1] == ["list"]:
        cur = current_id()
        for x in library():
            back = "song + Backing" if x.get("backing_record") else "song"
            print(f"{'>' if x['id'] == cur else ' '} {x['id']:18s} {x['name']} ({x['end'] - x.get('first_note', x['cue']):.0f} s, {back})")
    elif args[:1] == ["use"] and len(args) == 2:
        s = select(args[1])
        print(f"Section: {s['name']} -> {SECTION}")
    elif args[:1] == ["hear"] and len(args) == 2 and args[1] in ("song", "backing"):
        p = Practice(player=None, angles=[])
        p._remember_value("hear", args[1])
        p.close()
        print(f"Practice plays the {args[1]} (from the next SW1)")
    elif args[:1] == ["cues"] and len(args) == 2 and args[1] in ("on", "off"):
        p = Practice(player=None, angles=[])
        print(p.press("cues", args[1]))
        p.close()
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    try:
        main()
    except SectionError as e:
        sys.exit(f"practice: {e}")
