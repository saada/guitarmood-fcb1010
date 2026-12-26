# /// script
# requires-python = ">=3.10"
# ///
"""FILM IT: one button films a Short (experiments D76). A pre-flight checks everything that can ruin
one, then 3 Takes of the Section are recorded back to back at 100 %, each scored like any pass, and
the best is kept and its render queued by itself. The other Takes go to the trash only once
the keeper's Short has rendered and passed its check.

The pre-flight (GuitarMood's FILM IT panel runs it; every check here is a pure function of what was
read). Each check is {"id", "label", "level": ok|warn|fail, "detail", "fix"}; START needs no fail.
  section  the Section loads and its Short (first note to end) fits: over 59.5 s fails (render.py
           refuses it: YouTube blocks a claimed Short over 60 s); outside 25-55 s warns
  rig      the rig is live and no Take is waiting for SW4/SW5: else it fails. TODAY'S PLAN running
           warns (FILM IT stops it)
  camera:* one per Angle (angles.json): a fresh snapshot or it fails; dim (mean brightness under
           DIM_LUMA of 255) warns; framing moved from the last keeper's (FRAMING_WARN) warns.
           No Angle at all fails: a Short needs a picture
  disk     free space against 3 Takes (Qtractor's float WAVs + each Angle's stream, measured rates)
           + the keeper's render + DISK_RESERVE_GB: under that fails, under it + 5 GB warns
  drops    dropouts, silences or USB cuts in the last DROPS_WINDOW_S (the health strip's log), or
           Qtractor over 70 % of its cycle: warns
  tuning   GuitarMood's tuner on the open strings (strum each once; SW10's readings count too):
           a string over TUNE_FAIL_CENTS off fails, over TUNE_WARN_CENTS or unread warns
  di       the guitar input's level from the passes Practice already kept (shorts/passes/, the last
           DI_MAX_AGE_S), else the tuner's strums: clipping warns, under DI_QUIET_DB warns
  remote   the phone remote: on, connected or off (never more than ok: it's information)

The session runs in Practice (practice.py's `film`), so the pedal and the phone drive it through the
router like any Shorts press. On the pedal it's the FILM bank, bank 8 (D100: practice.FILM_SWITCHES,
the router maps it live, nothing to flash), one DOWN from LEARN:
  SW1 START / STOP    armed (GuitarMood's pre-flight passed, or a first SW1): starts it; filming: stops
                      it, the best whole Take so far kept. With nothing armed the first SW1 arms the
                      current Section, the second rolls
  SW2 RETAKE          a Take recording stops, discarded, and goes again; between Takes the one just
                      recorded is discarded and goes again
  SW3 HEAR LAST       the last Take in the headphones (SW3 again stops it)
  SW4 KEEP            stop now and keep (the best whole Take so far)
  SW5 NEXT SECTION    not while filming
  anything else (speed, Section, click...) waits: "FILM IT is filming: SW1 stops it"
GuitarMood and the phone keep their actions: START, STOP, NEXT; "record" (the old SW4) starts an armed
session, stops a Take kept or starts the next now; "discard" (the old SW5) discards and goes again.
"take one of three" and the rest are heard in the headphones (cues.py, D100).
Each Take is a normal Take (practice.py: the rig's WAVs, every Angle, take.json) that plays the song
from the cue at 100 % with the count-in on, trainer off. Between Takes, while the next one waits
PAUSE_S, the Take just recorded is scored (practice_coach's quiet scorer: never during a Take, D66)
and logged like a pass at 100 %. STOP keeps the best whole Take so far; with none, nothing is kept and
every Take waits in TAKES, undecided.

The best Take (best_take): whole Takes only; one with every Angle beats one that lost an Angle; then
clean beats not clean, then the score, then timing (within 25 ms, then the mean |offset|), then the
later Take. It's kept (render.keep) and its render queued (render.queue_render: made while the rig
is closed). A session file, shorts/film/<started>.json, remembers the keeper and the rest; settle()
moves the rest to the desktop's trash once the keeper's Short is there and passed its check (GuitarMood
runs it at start and every SETTLE_S; `uv run filming.py settle` by hand). A Take that was kept by hand
meanwhile stays, and so do all of them while the trash can't be used (D140).

  uv run filming.py settle        the other Takes to the trash, where the keeper's Short passed its check
  uv run filming.py sessions      the FILM IT sessions on disk
"""

import json
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

OK, WARN, FAIL = "ok", "warn", "fail"
RANK = {OK: 0, WARN: 1, FAIL: 2}
TAKES = 3                     # Takes per session
PAUSE_S = 8.0                 # between Takes: breathe, and the last one is scored meanwhile
HANDOFF_S = 5.0               # after the keeper is chosen, TAKES opens on it (render QC / preview, D77)
SETTLE_S = 30.0               # GuitarMood looks for rendered keepers this often
SHORT_LONGEST_S, SHORT_RANGE = 59.5, (25.0, 55.0)  # render.py's LONGEST_S and SHORT_S..LONG_S
TUNE_WARN_CENTS, TUNE_FAIL_CENTS = 5.0, 10.0
TUNE_KEEP = 8                 # readings per string: their median is the string's
DIM_LUMA = 55.0               # mean brightness of the snapshot (0-255) under this: dim
FRAMING_WARN = 0.18           # mean |difference| (0-1) of 18x32 grey thumbnails against the last keeper's
GRAY_W, GRAY_H = 18, 32       # the comparison thumbnail (9:16, as the Short is framed)
DROPS_WINDOW_S = 600.0        # recent dropouts: the last 10 minutes
LOAD_WARN_PCT = 70            # Qtractor's share of its cycle (health.LOAD_WARN)
DI_MAX_AGE_S = 3 * 3600.0     # a pass this recent still says how the input is set
DI_CLIP_DBFS = -0.1           # a sample at or over this is clipped
DI_CLIPPED_SAMPLES = 3        # clipped samples before it counts
DI_QUIET_DB = -35.0           # the playing level (95th percentile of 50 ms RMS) under this: too quiet
STRUM_QUIET_DB = -40.0        # the tuner's loudest strum under this: too quiet (no pass to read)
DISK_RESERVE_GB, DISK_MARGIN_GB = 2.0, 5.0
AUDIO_MB_S = 0.96             # a Take's rig WAVs: Rig Print 2 + DI 1 + Record Print 2 channels, float32, 48 kHz
ANGLE_MB_S = {"srt": 1.6, "v4l2": 4.0}  # a phone at 12 Mbit/s (D55: 1.25 MB/s) and the BRIO's MJPEG, with margin
RENDER_EXTRA_MB = 300.0       # the keeper's render: its Angles copied to Matroska once, plus the Short
CUE_LEAD_S = 1.5              # "take one of three" (cues.py, D100) is heard before the first Take's count-in
TAKE_SLACK_S = 3.0            # a Take runs a little past the Section (Qtractor stops after the song)

_camera_lock = threading.Lock()  # a snapshot and a Take's recorder never open a camera at once


# ---------------------------------------------------------------- the pre-flight's checks (pure)
def check(id_, label, level, detail, fix="", **extra):
    return {"id": id_, "label": label, "level": level, "detail": detail, "fix": fix, **extra}


def short_seconds(s):
    return float(s["end"]) - float(s.get("first_note", s["cue"]))


def check_section(s=None, error=""):
    if s is None:
        return check("section", "Section", FAIL, error or "no Section", "Pick the Section in SHORTS or make it in STUDIO")
    secs = short_seconds(s)
    if secs > SHORT_LONGEST_S:
        return check("section", "Section", FAIL, f"{s['name']}: the Short would be {secs:.1f} s, over {SHORT_LONGEST_S} s "
                     "(a claimed Short over 60 s is blocked)", "Move the Section's end in STUDIO")
    if not SHORT_RANGE[0] <= secs <= SHORT_RANGE[1]:
        return check("section", "Section", WARN, f"{s['name']}: a {secs:.0f} s Short (aim for {SHORT_RANGE[0]:.0f}-"
                     f"{SHORT_RANGE[1]:.0f} s)", "It still renders; STUDIO moves the first note or the end")
    return check("section", "Section", OK, f"{s['name']}: a {secs:.0f} s Short, from the first note")


def check_rig(live, take=None, plan_running=False):
    if not live:
        return check("rig", "Rig", FAIL, "The rig isn't running", "GuitarMood starts it: wait a moment, or reopen GuitarMood")
    if take and take.get("state") in ("recording", "stopping"):
        return check("rig", "Rig", FAIL, f"Take {take.get('n')} is recording", "Let it end, or SW4 stops it")
    if take and take.get("state") == "pending":
        return check("rig", "Rig", FAIL, f"Take {take.get('n')} is waiting to be kept or discarded",
                     "In FILM (bank 8) SW4 keeps it, SW2 records it again")
    if plan_running:
        return check("rig", "Rig", WARN, "Live · TODAY'S PLAN is running: FILM IT stops it", "")
    return check("rig", "Rig", OK, "Live")


def check_drops(events, now, load_pct=None, window=DROPS_WINDOW_S):
    """events: the drop log's (health.py / drops.py): {"t", "kind", "count"?}."""
    recent = [e for e in events or [] if e.get("kind") in ("drop", "silence", "cut") and now - float(e.get("t", 0)) <= window]
    n = sum(int(e.get("count") or 1) for e in recent)
    loaded = load_pct is not None and load_pct >= LOAD_WARN_PCT
    if not recent and not loaded:
        return check("drops", "Dropouts", OK, f"None in the last {window / 60:.0f} minutes")
    parts = []
    if recent:
        ago = now - max(float(e["t"]) for e in recent)
        kinds = sorted({e["kind"] for e in recent})
        what = {"drop": "dropout", "silence": "silence", "cut": "USB cut"}
        parts.append(f"{n} {' / '.join(what[k] for k in kinds)}{'s' if n != 1 else ''} in the last {window / 60:.0f} min "
                     f"(the last {_ago(ago)} ago)")
    if loaded:
        parts.append(f"the rig at {load_pct} % of its cycle")
    return check("drops", "Dropouts", WARN, " · ".join(parts),
                 "Close what's busy (browser tabs, renders, OBS); DROPS & CUTS (D) says what was running")


def _ago(s):
    return f"{s:.0f} s" if s < 90 else f"{s / 60:.0f} min"


def take_mb(seconds, specs):
    """A Take's disk: the rig's WAVs and each Angle's stream, for `seconds`."""
    return seconds * (AUDIO_MB_S + sum(ANGLE_MB_S.get(a.get("kind"), 4.0) for a in specs))


def disk_needed_gb(seconds, specs, takes=TAKES):
    secs = seconds + TAKE_SLACK_S
    video = secs * sum(ANGLE_MB_S.get(a.get("kind"), 4.0) for a in specs)
    return (takes * take_mb(secs, specs) + video + RENDER_EXTRA_MB) / 1000 + DISK_RESERVE_GB


def check_disk(free_bytes, seconds, specs, takes=TAKES):
    free, need = free_bytes / 1e9, disk_needed_gb(seconds, specs, takes)
    detail = f"{free:.1f} GB free · {takes} Takes and the render need ~{need:.1f} GB"
    if free < need:
        return check("disk", "Disk", FAIL, detail, "Free some space: old Takes in TAKES, or ~/Music/fcb-rig recordings")
    if free < need + DISK_MARGIN_GB:
        return check("disk", "Disk", WARN, detail + " (little to spare)", "Free some space soon")
    return check("disk", "Disk", OK, detail)


def camera_fix(spec, why=""):
    if spec.get("kind") == "srt":
        return f"On the {spec.get('name', 'phone')} phone: open Moblin and start streaming (port {spec.get('port')}), then check again"
    if "busy" in why:
        return "Close what's using it (the Cameras page, OBS), then check again"
    return "Plug it in (and its USB hub), then check again; set it up in Cameras"


def check_camera(spec, shot, ref=None):
    """One Angle. shot: {"ok", "why", "thumb", "luma", "gray"} from a fresh snapshot; ref: the last
    keeper's grey thumbnail of this Angle (or None)."""
    name = spec.get("name", "camera")
    label = f"{name.capitalize()} camera"
    extra = {"thumb": shot.get("thumb", ""), "angle": name, "kind": spec.get("kind", "")}
    if not shot.get("ok"):
        return check(f"camera:{name}", label, FAIL, f"No picture: {shot.get('why') or 'not reachable'}",
                     camera_fix(spec, shot.get("why", "")), **extra)
    luma, warns, fixes = shot.get("luma"), [], []
    if luma is not None and luma < DIM_LUMA:
        warns.append(f"dim (brightness {luma:.0f} of 255)")
        fixes.append("more light on the guitar (a lamp behind the camera)")
    moved = framing_change(shot.get("gray"), ref)
    if moved is not None and moved > FRAMING_WARN:
        warns.append(f"framing changed since the last keeper ({moved * 100:.0f} %)")
        fixes.append("compare the thumbnail: put the camera back if it wasn't meant to move")
    extra.update(luma=None if luma is None else round(luma, 1), moved=None if moved is None else round(moved, 3))
    if warns:
        return check(f"camera:{name}", label, WARN, "Picture · " + " · ".join(warns), "; ".join(fixes).capitalize(), **extra)
    bright = f" · brightness {luma:.0f}" if luma is not None else ""
    same = " · framed as the last keeper" if moved is not None else ""
    return check(f"camera:{name}", label, OK, f"Picture{bright}{same}", **extra)


def check_no_cameras():
    return check("cameras", "Cameras", FAIL, "No cameras set up: a Short needs a picture",
                 "In Cameras, add the phones and the BRIO")


def framing_change(a, b):
    """Mean |difference| (0-1) of two grey thumbnails (lists of 0-255), each levelled to its own mean
    first so a light turned on isn't a move. None if either is missing."""
    if not a or not b or len(a) != len(b):
        return None
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    return sum(abs((x - ma) - (y - mb)) for x, y in zip(a, b)) / (255.0 * len(a))


def fold_tuning(acc, reading):
    """Add one tuner reading (tuner.Tuner.reading) to acc {string index: [cents, ...]}. Only a live,
    pitched note near one of the strings counts. -> acc."""
    if not reading or not reading.get("live") or not reading.get("pitched"):
        return acc
    i, cents = reading.get("string", -1), reading.get("stringCents")
    if i is None or i < 0 or cents is None:
        return acc
    acc[int(i)] = (acc.get(int(i), []) + [float(cents)])[-TUNE_KEEP:]
    return acc


def tuning_readings(acc):
    """-> {string index: its median cents} (strings with at least 3 readings)."""
    out = {}
    for i, xs in acc.items():
        if len(xs) >= 3:
            ys = sorted(xs)
            out[int(i)] = ys[len(ys) // 2]
    return out


def check_tuning(readings, names, listening=False):
    """readings: {string index: cents}; names: the strings low to high (the guitar's tuning)."""
    n = len(names)
    label = "Tuning"
    if not readings:
        how = "Listening: strum each open string once, low to high" if listening else "Not checked"
        return check("tuning", label, WARN, how, "Strum each open string once (or tune with SW10)", strings=_strings(names, readings))
    worst = max(readings, key=lambda i: abs(readings[i]))
    c = readings[worst]
    where = f"{_string(names, worst)} {c:+.0f} cents"
    if abs(c) > TUNE_FAIL_CENTS:
        return check("tuning", label, FAIL, f"The {where} off (over ±{TUNE_FAIL_CENTS:.0f})",
                     "Tune it (SW10 is the tuner), then strum it again", strings=_strings(names, readings))
    if abs(c) > TUNE_WARN_CENTS:
        return check("tuning", label, WARN, f"The {where} off", "A touch on the tuning peg (SW10 is the tuner)",
                     strings=_strings(names, readings))
    if len(readings) < n:
        left = [_string(names, i) for i in range(n) if i not in readings]
        return check("tuning", label, WARN, f"{len(readings)} of {n} strings in tune (worst {where}); not heard: {', '.join(left)}",
                     "Strum the others once", strings=_strings(names, readings))
    return check("tuning", label, OK, f"All {n} strings within ±{TUNE_WARN_CENTS:.0f} cents (worst: {where})",
                 strings=_strings(names, readings))


def _string(names, i):
    return f"low {names[0]}" if i == 0 else f"{names[i]} ({i + 1})" if 0 <= i < len(names) else f"string {i + 1}"


def _strings(names, readings):
    return [{"name": n, "cents": None if i not in readings else round(readings[i], 1)} for i, n in enumerate(names)]


def check_di(stats=None, strum_db=None):
    """stats: di_stats() of a recent pass (with "age_s"), else None; strum_db: the tuner's loudest
    strum (dBFS RMS), else None."""
    label = "Guitar input"
    if stats:
        when = f"a pass {_ago(stats.get('age_s', 0))} ago"
        if stats["clipped"] >= DI_CLIPPED_SAMPLES:
            return check("di", label, WARN, f"Clipping: {stats['clipped']} samples at full scale in {when} (peak {stats['peak_db']:+.1f} dBFS)",
                         "Turn the interface's input gain down a notch")
        if stats["p95_db"] < DI_QUIET_DB:
            return check("di", label, WARN, f"Quiet: {stats['p95_db']:.0f} dBFS while playing in {when}",
                         "Turn the interface's input gain up (and the guitar's volume)")
        return check("di", label, OK, f"Peak {stats['peak_db']:+.1f} dBFS, playing at {stats['p95_db']:.0f} dBFS ({when})")
    if strum_db is not None:
        if strum_db < STRUM_QUIET_DB:
            return check("di", label, WARN, f"Quiet: the strums peaked at {strum_db:.0f} dBFS",
                         "Turn the interface's input gain up (and the guitar's volume)")
        return check("di", label, OK, f"Strums at {strum_db:.0f} dBFS (no recent pass to read the peak from)")
    return check("di", label, OK, "Not measured: no pass in the last hours (a strum for the tuner measures it)")


def check_remote(state):
    state = state or {}
    if not state.get("on"):
        return check("remote", "Phone remote", OK, "Off: SHORTS → PHONE to start and stop from the pedalboard")
    n = int(state.get("clients") or 0)
    return check("remote", "Phone remote", OK, f"On · {n} phone{'s' if n != 1 else ''} connected" if n else
                 "On · no phone connected yet")


def verdict(checks):
    fails = [c for c in checks if c["level"] == FAIL]
    warns = [c for c in checks if c["level"] == WARN]
    return {"can_start": not fails, "fails": len(fails), "warns": len(warns),
            "worst": FAIL if fails else WARN if warns else OK,
            "line": (f"{len(fails)} to fix before filming" if fails else
                     f"Ready · {len(warns)} warning{'s' if len(warns) != 1 else ''}" if warns else "Ready to film")}


# ---------------------------------------------------------------- the pre-flight's readings (cheap, passive)
def gray(path, w=GRAY_W, h=GRAY_H, run=subprocess.run):
    """A snapshot as w x h grey levels (0-255), by ffmpeg. -> list, or None."""
    try:
        r = run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-vf", f"scale={w}:{h},format=gray",
                 "-f", "rawvideo", "-"], capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    data = r.stdout if r.returncode == 0 else b""
    return list(data) if len(data) == w * h else None


def luma(g):
    return sum(g) / len(g) if g else None


def di_stats(path):
    """A pass's DI (16-bit WAV, practice_coach.write_wav): {"peak_db", "p95_db" (50 ms RMS while
    playing), "clipped" (samples at full scale), "seconds"}, or None."""
    import wave

    import numpy as np
    try:
        with wave.open(str(path), "rb") as w:
            if w.getsampwidth() != 2:
                return None
            rate, ch = w.getframerate(), w.getnchannels()
            x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float64) / 32768.0
    except (OSError, EOFError, wave.Error):
        return None
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    if not len(x):
        return None
    block = max(1, int(rate * 0.05))
    b = x[: len(x) // block * block].reshape(-1, block) if len(x) >= block else x.reshape(1, -1)
    rms = 20 * np.log10(np.sqrt((b ** 2).mean(axis=1)) + 1e-9)
    clip = 10 ** (DI_CLIP_DBFS / 20)
    return {"peak_db": round(float(20 * np.log10(np.abs(x).max() + 1e-9)), 1), "p95_db": round(float(np.percentile(rms, 95)), 1),
            "clipped": int((np.abs(x) >= clip).sum()), "seconds": round(len(x) / rate, 1)}


def recent_pass(section_path, now=None, max_age=DI_MAX_AGE_S):
    """The newest pass DI Practice kept (shorts/passes/<section>/*.wav), if it's recent. -> (path, age s) or None."""
    now = time.time() if now is None else now
    root = Path(section_path).with_name("passes")
    best = None
    for f in root.glob("*/*.wav") if root.is_dir() else []:
        try:
            m = f.stat().st_mtime
        except OSError:
            continue
        if now - m <= max_age and (best is None or m > best[1]):
            best = (f, m)
    return (best[0], now - best[1]) if best else None


def framing_refs(takes_root):
    """The last keeper's framing: {angle: grey thumbnail} from the newest kept Take with a framing/
    folder (FILM IT saves the pre-flight's snapshots there when it keeps one)."""
    newest = None
    for f in Path(takes_root).glob("*/*/framing") if Path(takes_root).is_dir() else []:
        d = f.parent
        if d.is_symlink():
            continue
        try:
            info = json.loads((d / "take.json").read_text())
        except (OSError, ValueError):
            continue
        if info.get("keeper") and (newest is None or d.name > newest.name):
            newest = d
    if newest is None:
        return {}
    out = {}
    for jpg in sorted((newest / "framing").glob("*.jpg")):
        g = gray(jpg)
        if g:
            out[jpg.stem] = g
    return out


def save_framing(take_dir, thumbs):
    """Copy the pre-flight's snapshots {angle: jpg} into the kept Take, the next session's reference."""
    d = Path(take_dir) / "framing"
    d.mkdir(parents=True, exist_ok=True)
    for name, src in thumbs.items():
        if src and Path(src).is_file():
            shutil.copy2(src, d / f"{name}.jpg")


def snapshot(spec, out, shoot=None):
    """A fresh frame of one Angle into `out`, read for brightness and framing:
    -> {"ok", "why", "thumb", "luma", "gray"}. Never while a Take records (the camera lock)."""
    if shoot is None:
        import angles
        shoot = angles.snapshot
    with _camera_lock:
        try:
            ok, why = shoot(spec, out)
        except Exception as e:  # noqa: BLE001 - said on the check
            ok, why = False, str(e)[-160:]
    g = gray(out) if ok else None
    return {"ok": bool(ok), "why": why, "thumb": str(out) if ok else "", "gray": g, "luma": luma(g)}


# ---------------------------------------------------------------- the best Take (pure)
def rank(t):
    """A whole Take's place (higher is better): every Angle, clean, score, timing, later."""
    tm = t.get("timing") or {}
    score = t.get("score")
    return (not t.get("dropped"), bool(t.get("clean")), score if score is not None else -1.0,
            tm.get("within_25ms") or 0.0, -(tm["abs_ms"] if tm.get("abs_ms") is not None else 1e9), t.get("n", 0))


def best_take(takes):
    """The keeper among a session's Takes: whole ones only (played to the Section's end). -> one, or None."""
    whole = [t for t in takes if t.get("state") == "done"]
    return max(whole, key=rank) if whole else None


def take_words(t):
    """'take 2 (score 71, clean)'."""
    s = t.get("score")
    bits = ([f"score {s:.0f}"] if s is not None else ["unscored"]) + (["clean"] if t.get("clean") else [])
    return f"take {t['n']} ({', '.join(bits)})"


# ---------------------------------------------------------------- the session (in Practice, the router's thread)
def sessions_dir(section_path=None):
    import practice
    return Path(section_path or practice.SECTION).with_name("film")


def press(p, arg):
    """("film", arg) on Practice: "arm:ID" (the pre-flight passed: SW4 starts it), "start[:ID]",
    "next", "stop", "disarm"."""
    arg = str(arg or "")
    cmd, _, sid = arg.partition(":")
    f = p.film
    busy = f is not None and f.state not in ("armed", "done", "stopped", "failed")
    if cmd in ("arm", "start"):
        if busy:
            return f"FILM IT is filming {f.name}: SW1 stops it"
        if not sid and f is not None and f.state == "armed":
            sid = f.section_id
        if not sid:
            import practice
            sid = practice.current_id(section_path=p.section_path) or ""
        if not sid:
            return "FILM IT: no Section (pick one in SHORTS)"
        if f is None or f.state != "armed" or f.section_id != sid:
            p.film = f = Session(p, sid)
        return f.arm_words() if cmd == "arm" else f.start()
    if cmd == "disarm":
        if f is not None and f.state == "armed":
            p.film = None
            return "FILM IT disarmed"
        return ""
    if f is None or not busy:
        return "FILM IT isn't filming"
    if cmd == "stop":
        return f.stop()
    if cmd == "next":
        return f.go_now()
    return f"FILM IT: {arg!r}? (arm, start, next, stop or disarm)"


class Session:
    """One FILM IT session in Practice. press() answers the switches while it's armed or filming;
    its thread records the Takes, scores them between, and keeps the best."""

    def __init__(self, practice, section_id, takes=None, pause_s=None):
        import practice as pm
        self.p, self.pm = practice, pm
        self.section_id = section_id
        self.n_takes, self.pause_s = int(TAKES if takes is None else takes), float(PAUSE_S if pause_s is None else pause_s)
        self.state = "armed"
        self.takes = []           # {"n", "state": recording|done|stopped|discarded|failed, "dir", score...}
        self.section = None
        self.name = section_id
        self.keeper, self.job, self.message = None, None, ""
        self.started = self.decided = None
        self.wait_until = None    # wall time the next Take starts (between Takes)
        self.record = None        # the session file
        self._lock, self._save_lock = threading.RLock(), threading.Lock()
        self._go, self._quit, self._took = threading.Event(), threading.Event(), threading.Event()
        self._stop = False
        self._thread = None
        self._restore = {}
        try:
            s = pm.load_section(pm.library_dir(practice.section_path) / f"{section_id}.json")
            self.name = s["name"]
        except pm.SectionError:
            pass

    # ---- what it says, and what the panel and the phone show
    def say(self, text):
        with self._lock:
            self.message = text
        self.p.notify(text)

    def arm_words(self):
        return f"FILM IT armed · {self.name} · SW1 in bank 8 starts {self.n_takes} Takes (or START)"

    def status(self, now=None):
        now = time.time() if now is None else now
        with self._lock:
            takes = [{k: t.get(k) for k in ("n", "state", "score", "clean", "dropped", "dir", "take")} |
                     {"within_25ms": (t.get("timing") or {}).get("within_25ms")} for t in self.takes]
            counted = sum(1 for t in self.takes if t["state"] in ("done", "stopped"))
            cur = next((t["n"] for t in reversed(self.takes) if t["state"] == "recording"), None)
            if cur is None and self.state == "scoring" and self.takes:
                cur = self.takes[-1]["n"]
            return {"state": self.state, "section": self.section_id, "name": self.name, "of": self.n_takes,
                    "n": cur or min(self.n_takes, counted + 1), "takes": takes,
                    "left_s": round(max(0.0, self.wait_until - now), 1) if self.wait_until and self.state == "between" else None,
                    "keeper": dict(self.keeper) if self.keeper else None, "message": self.message,
                    "job": render_job(self.keeper["dir"]) if self.keeper else None,
                    "started": self.started, "live": True}

    # ---- the switches (router thread)
    def press(self, action, arg=None):
        """-> what to say, or None to let Practice handle the press as usual."""
        st = self.state
        if st in ("done", "stopped", "failed"):
            return None
        if st == "armed":
            if action == "record":
                return self.start()
            return None
        rec = self._recording()
        if action in ("practice", "play"):  # SW1 (the studio's own "stop" is refused below: it never ends a session)
            return self.stop()
        if action == "record":
            if rec is not None:
                return self.p._record_press()  # stop + keep: kept, but not whole (never the keeper)
            return self.go_now()
        if action == "discard":
            if rec is not None:
                return self.p._discard_press()
            return self.discard_last()
        return f"FILM IT is filming {self.name}: SW1 stops it"

    def _recording(self):
        t = self.p.take
        return t if t and t.get("film") is self and t["state"] in ("recording", "stopping") else None

    def start(self):
        with self._lock:
            if self.state != "armed":
                return f"FILM IT is {self.state}"
            self.state = "starting"
            self.started = time.strftime("%Y-%m-%dT%H:%M:%S")
        self._thread = threading.Thread(target=self._run, daemon=True, name="film-it")
        self._thread.start()
        return f"FILM IT · {self.name} · {self.n_takes} Takes at 100 %"

    def stop(self):
        with self._lock:
            if self.state in ("done", "stopped", "failed", "deciding"):
                return f"FILM IT is {self.state}"
            self._stop = True
        if self._recording() is not None:
            self.p._record_press()  # the Take stops (kept, not whole)
        self._go.set()
        return "FILM IT stopping: the best whole Take so far is kept"

    def go_now(self):
        if self.state != "between":
            return "FILM IT: the next Take starts on its own"
        self._go.set()
        return "Next Take: now"

    def discard_last(self):
        with self._lock:
            last = next((t for t in reversed(self.takes) if t["state"] in ("done", "stopped")), None)
            if self.state != "between" or last is None:
                return "No Take to discard"
            last["state"] = "discarded"
        if last.get("dir"):
            shutil.rmtree(last["dir"], ignore_errors=True)
        self._save()
        return f"Take {last['n']} discarded · it goes again"

    def close(self):
        """Practice is closing: the thread ends; a Take recording is finished by Practice (kept, undecided)."""
        with self._lock:
            self._stop = True
        self._quit.set()
        self._go.set()
        self._took.set()

    # ---- the Takes (Practice's worker calls this when one ends)
    def take_done(self, t, then):
        """then: None = it ran to the end (or Practice closed), "keep" = SW4/STOP mid-Take, "discard" = SW5."""
        with self._lock:
            # the newest with this folder: a discarded Take's name can come back within the same second
            rec = next((x for x in reversed(self.takes) if x.get("dir") == str(t["dir"])), None)
            if rec is not None:
                rec["dropped"] = sorted(set(t.get("dropped") or []))
                rec["state"] = ("discarded" if then == "discard" else "done" if t.get("reached_end") and then is None
                                else "stopped")
        self._took.set()

    # ---- the session's thread
    def _say_take(self, n):
        """"take two of three" in the headphones (cues.py, D100): at the start of the pause before it."""
        if self.n_takes == TAKES and 1 <= n <= TAKES:
            self.p.cues(f"take-{n}")

    def _setup(self):
        """The Section at 100 %, trainer off, count-in on (put back afterwards); Practice and any plan stop."""
        p, pm = self.p, self.pm
        if p._plan_running():
            p._plan_press("stop")
        if p.on:
            p._toggle()
        s = pm.select(self.section_id, p.section_path) if pm.current_id(section_path=p.section_path) != self.section_id \
            else pm.load_section(p.section_path)
        p.section = s
        p._apply_sound(s)  # the Section's own preset and pitch, before the first Take (D100)
        st = p._state()
        self._restore = {"trainer": bool(st.get("trainer", False)), "click": p.click_mode()}
        key = pm.section_key(s)

        def change(state):
            state.setdefault("speeds", {})[key] = 1.0
            state["trainer"] = False
            state["click"] = "count-in"
        p._write(change, "film")
        p.speed = 1.0
        return s

    def _restore_settings(self):
        if self._restore:
            r = self._restore
            self.p._write(lambda st: st.update(trainer=r["trainer"], click=r["click"]), "film")

    def _run(self):
        try:
            self.section = self._setup()
            with self._lock:
                self.state = "recording"
            self._save()
            self._say_take(1)
            if self._quit.wait(CUE_LEAD_S):  # "take one of three" is heard before the count-in
                return
            while not self._stop:
                counted = sum(1 for t in self.takes if t["state"] in ("done", "stopped"))
                if counted >= self.n_takes:
                    break
                if not self._take(counted + 1):
                    break
                counted = sum(1 for t in self.takes if t["state"] in ("done", "stopped"))
                if self._stop or counted >= self.n_takes:
                    break
                self._between(counted + 1)
            if not self._quit.is_set():
                self._decide()
        except Exception as e:  # noqa: BLE001 - said; the Takes stay as they are
            with self._lock:
                self.state = "failed"
            self.say(f"FILM IT stopped: {e}")
            self._save()
        finally:
            self._restore_settings()

    def _take(self, n):
        """Record Take n of the session and wait for it. -> False if it couldn't start."""
        with _camera_lock:  # a pre-flight snapshot in flight finishes first
            text = self.p._record_press(film=self)
        t = self.p.take
        if t is None or t.get("film") is not self:
            with self._lock:
                self.state = "failed"
            self.say(f"FILM IT: take {n} didn't start ({text})")
            return False
        rec = {"n": n, "state": "recording", "dir": str(t["dir"]), "take": t["n"], "dropped": []}
        with self._lock:
            self.takes.append(rec)
            self.state = "recording"
            self.wait_until = None
        self._took.clear()
        self.say(f"FILM IT · take {n} of {self.n_takes} · recording")
        while not self._took.wait(0.1):
            if self._quit.is_set():
                return False
            if self.p.take is not t and not self._took.is_set():  # it never started (no rig): Practice said why
                time.sleep(0.3)
                if not self._took.is_set():
                    with self._lock:
                        rec["state"] = "failed"
                        self.state = "failed"
                    self.say(f"FILM IT: take {n} didn't record (is the rig up?)")
                    return False
        if self._quit.is_set():
            return False
        if rec["state"] == "discarded":
            self.say(f"Take {n} discarded · it goes again")
        elif rec["state"] == "stopped":
            self.say(f"Take {n} stopped before the end: kept in TAKES, never the keeper")
        elif rec["state"] == "done":
            self._score(rec)
        self._save()
        return True

    def _score(self, rec):
        """The Take's DI scored like any pass at 100 % (practice_coach's quiet scorer: between Takes
        only, D66) and logged; its score goes into take.json too."""
        p, pm = self.p, self.pm
        with self._lock:
            self.state = "scoring"
        s = self.section
        if p.scorer is None:
            self.say(f"Take {rec['n']} of {self.n_takes} · unscored (no scorer here)")
            return
        import render
        di = render.audio_files(rec["dir"])["di"]
        if not di:
            self.say(f"Take {rec['n']}: no DI to score")
            return
        st = p._state()
        pinned = st.get("latency_ms")
        hints = st.get("latency_hints") or []
        hint = round(sorted(hints)[len(hints) // 2], 1) if hints and pinned is None else None
        try:
            r = p.scorer(di, {**s, "first_note": s.get("first_note", s["cue"])}, 1.0, latency_ms=pinned,
                         **({"hint_ms": hint} if hint is not None else {}))
        except Exception as e:  # noqa: BLE001 - the Take still counts, unscored
            self.say(f"Take {rec['n']}: couldn't score it ({e})")
            return
        with self._lock:
            rec.update(score=r.get("score"), clean=bool(r.get("clean")), timing=r.get("timing") or {},
                       hit=r.get("hit"), expected=r.get("expected"))
        best = p._passed({"section": s, "key": pm.section_key(s), "loop": None}, 1.0, r, say=False, take="film")
        try:
            info_path = Path(rec["dir"]) / "take.json"
            info = json.loads(info_path.read_text())
            info["film"] = {"session": self.started, "n": rec["n"], "score": rec["score"], "clean": rec["clean"],
                            "timing": rec["timing"]}
            tmp = info_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(info, indent=1) + "\n")
            tmp.replace(info_path)
        except (OSError, ValueError):
            pass
        self.say(f"Take {rec['n']} of {self.n_takes} · {take_words(rec).split('(', 1)[1].rstrip(')')}" + (f" · {best}" if best else ""))

    def _between(self, n):
        with self._lock:
            self.state = "between"
            self.wait_until = time.time() + self.pause_s
        self._go.clear()
        self._say_take(n)
        self.say(f"Take {n} of {self.n_takes} in {self.pause_s:.0f} s · SW1 stops · SW2 redoes the last")
        self._go.wait(self.pause_s)
        with self._lock:
            self.wait_until = None

    def _decide(self):
        with self._lock:
            self.state = "deciding"
            best = best_take(self.takes)
        if best is None:
            with self._lock:
                self.state = "stopped"
            n = sum(1 for t in self.takes if t["state"] == "stopped")
            self.say("FILM IT stopped: no whole Take, nothing kept" + (f" ({n} in TAKES, undecided)" if n else ""))
            self._save()
            return
        import render
        render.keep(best["dir"])
        try:
            render.queue_render(best["dir"])
            render_note = "rendering"
        except Exception as e:  # noqa: BLE001 - kept all the same: TAKES renders it again
            render_note = f"the render didn't queue ({e}): RENDER in TAKES"
        with self._lock:
            self.keeper = {k: best.get(k) for k in ("n", "dir", "score", "clean", "dropped", "take")}
            self.decided = time.strftime("%Y-%m-%dT%H:%M:%S")
        self._save("done")  # on disk before anyone sees "done" (settle() and the hand-off read it)
        with self._lock:
            self.state = "done"
        self.p.cues("kept")
        self.say(f"Kept {take_words(best)} · {render_note}")

    def _save(self, state=None):
        """The session file: what settle() needs once the keeper has rendered (and a trace if it stops)."""
        with self._save_lock:  # the session thread and a press (SW5 between Takes) may both save
            self._save_now(state)

    def _save_now(self, state):
        d = sessions_dir(self.p.section_path)
        with self._lock:
            started = self.started or time.strftime("%Y-%m-%dT%H:%M:%S")
            state = state or self.state
            rec = {"v": 1, "started": started, "decided": self.decided, "section": self.section_id, "name": self.name,
                   "of": self.n_takes, "state": {"done": "rendering"}.get(state, state),
                   "keeper": self.keeper["dir"] if self.keeper else None,
                   "others": [t["dir"] for t in self.takes if t.get("dir") and t["state"] in ("done", "stopped")
                              and (not self.keeper or t["dir"] != self.keeper["dir"])],
                   "takes": [{k: t.get(k) for k in ("n", "state", "dir", "take", "score", "clean", "dropped", "timing")}
                             for t in self.takes]}
        try:
            d.mkdir(parents=True, exist_ok=True)
            path = d / f"{started.replace(':', '').replace('-', '')}.json"
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(rec, indent=1) + "\n")
            tmp.replace(path)
            self.record = path
        except OSError as e:
            self.p.notify(f"FILM IT: couldn't save the session ({e})")


# ---------------------------------------------------------------- after the session: the render, then the rest go
def render_job(take_dir):
    """The keeper's render job, briefly: {"state", "progress", "note", "short"}."""
    import render
    import studio
    try:
        j = studio.job(render.job_id(take_dir)) or {}
    except (OSError, ValueError):
        j = {}
    short = Path(take_dir) / "short.mp4"
    state = j.get("state") or ("done" if short.is_file() else "")
    return {"state": state, "progress": j.get("progress") or 0.0, "note": j.get("note") or "", "error": j.get("error") or "",
            "short": short.is_file()}


def sessions(section_path=None):
    """The session files, newest first: [(path, record)]."""
    d = sessions_dir(section_path)
    out = []
    for f in sorted(d.glob("*.json"), reverse=True) if d.is_dir() else []:
        try:
            out.append((f, json.loads(f.read_text())))
        except (OSError, ValueError):
            continue
    return out


def last_status(section_path=None, max_age_s=12 * 3600, now=None):
    """The newest session as the panel shows it (after a restart, or with no live Practice), or None."""
    now = time.time() if now is None else now
    for f, rec in sessions(section_path):
        try:
            age = now - f.stat().st_mtime
        except OSError:
            continue
        if age > max_age_s:
            return None
        keeper = None
        if rec.get("keeper"):
            k = next((t for t in rec.get("takes") or [] if t.get("dir") == rec["keeper"]), {"n": None})
            keeper = {k2: k.get(k2) for k2 in ("n", "dir", "score", "clean", "dropped", "take")}
        state = {"rendering": "done", "settled": "done", "filming": "stopped", "recording": "stopped", "between": "stopped",
                 "scoring": "stopped", "starting": "stopped"}.get(rec.get("state"), rec.get("state"))
        msg = (f"Kept {take_words(keeper)} · " + ("rendered; the other Takes are in the trash" if rec.get("state") == "settled"
                                                   else f"the other Takes stay, because {rec['stays']}" if rec.get("stays")
                                                   else "rendering") if keeper and keeper.get("n") else
               "No whole Take: nothing kept")
        return {"state": state, "section": rec.get("section"), "name": rec.get("name"), "of": rec.get("of", TAKES),
                "n": None, "takes": [{k: t.get(k) for k in ("n", "state", "score", "clean", "dropped", "dir", "take")} |
                                     {"within_25ms": (t.get("timing") or {}).get("within_25ms")} for t in rec.get("takes") or []],
                "left_s": None, "keeper": keeper, "message": msg,
                "job": render_job(rec["keeper"]) if rec.get("keeper") else None, "started": rec.get("started"), "live": False}
    return None


def _save(path, rec):
    """The session file, whole or as it was (a full disk). -> written?"""
    tmp = path.with_suffix(".tmp")
    try:
        tmp.write_text(json.dumps(rec, indent=1) + "\n")
        tmp.replace(path)
        return True
    except OSError:
        tmp.unlink(missing_ok=True)
        return False


def settle(section_path=None, log=lambda text: None):
    """Every session whose keeper has rendered (its short.mp4 there, its job done or gone) and whose Short
    passed its check (qc.json: ok, and of this render): the other Takes go to the trash, unless one was
    kept by hand meanwhile. Never before, and never deleted (D140). While the check hasn't passed or the
    trash can't be used they stay, the session says why ("stays"), and the next call looks again. One
    brought back from the trash ("trashed" names it) stays. -> [dirs now in the trash]."""
    import qc
    import render
    gone = []
    for path, rec in sessions(section_path):
        if rec.get("state") != "rendering" or not rec.get("keeper"):
            continue
        keeper, stays = Path(rec["keeper"]), ""
        if not (keeper / "take.json").is_file():
            rec["state"] = "abandoned"  # the keeper was deleted by hand: the rest stay
            _save(path, rec)
            continue
        job = render_job(keeper)
        if not job["short"] or job["state"] in ("waiting", "running", "paused"):
            continue
        q = qc.load(keeper)
        if not q or not q.get("ok") or q.get("stale"):
            stays = "the Short hasn't passed its check"
        for d in (rec.get("others") or []) if not stays else []:
            try:
                info = json.loads((Path(d) / "take.json").read_text())
            except (OSError, ValueError):
                continue  # already gone
            if info.get("keeper") or d in rec.get("trashed", []):
                continue  # kept by hand, or brought back: it stays
            try:
                render.delete(d)
            except (OSError, render.RenderError) as e:
                stays = stays or str(e)
                continue
            gone.append(d)
            rec.setdefault("trashed", []).append(d)
            _save(path, rec)  # after each one, so a stop halfway knows what went
            log(f"moved to the trash: {d}")
        if stays:
            if stays != rec.get("stays"):
                log(f"{rec.get('name') or rec.get('section')}: the other Takes stay, because {stays}")
                rec["stays"] = stays
                _save(path, rec)
            continue
        rec.pop("stays", None)
        rec["state"], rec["settled"] = "settled", time.strftime("%Y-%m-%dT%H:%M:%S")
        _save(path, rec)
    return gone


def main(argv):
    if argv[1:2] == ["settle"]:
        gone = settle(log=print)
        print(f"{len(gone)} Take{'s' if len(gone) != 1 else ''} moved to the trash")
        return 0
    if argv[1:2] == ["sessions"]:
        if not sessions():
            print("No FILM IT session yet")
        for path, rec in sessions():
            best = next((t for t in rec.get("takes") or [] if t.get("dir") == rec.get("keeper")), None)
            print(f"{path.stem}  {rec.get('name')}  {rec.get('state')}  " + (take_words(best) if best else "nothing kept"))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
