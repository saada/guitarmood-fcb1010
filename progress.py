"""PROGRESS: is the owner getting better? Per Section and overall, from Practice's pass log (experiments D72).

practice-log.jsonl has one line per scored pass (practice.Practice._passed). From D72 each line also
carries "rule" (coach.RULE: which score rule scored it) and "seconds" (the pass's length), and "best"
when the pass set a personal best.

Scores are compared only under one rule. The rule changed twice on the owner's first day (D63's
alignment, D65's free extras) and the old lines don't say which rule scored them, so a line with no
"rule", or an older one, is an old-rule pass. Old-rule passes are scored again from their kept DI
(shorts/passes/<section>/<time>.wav) as quiet background work, never while Practice plays or a Take
records (GuitarMood runs rescore()), into practice-rescore.jsonl beside the log. The log itself is
never rewritten. A pass whose DI is gone (Practice keeps the last 12 per Section) stays old-rule: it
counts toward passes, minutes and the streak, never toward a trend or a best.

Days are the local calendar days of each line's "t" (Practice writes local time), so a session over
midnight counts on both days. Reading is incremental: a file is re-read only from where it was left,
and only when its size or mtime moved.
"""

import json
import statistics
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path

RULE = 3  # coach.RULE (coach.py can't be imported here: numpy, librosa). test_progress checks they agree
RESCORE_NAME = "practice-rescore.jsonl"
DAYS = 28  # the minutes-per-day chart: the last four weeks
TAKE_KINDS = ("film", "mock")  # a pass logged as a take (D104): a FILM IT Take, or TODAY'S PLAN's MOCK TAKE
GAP_WINDOW = 14  # days: a take is set against the practice passes at its speed over this many days up to it
SCORE_KEYS = ("score", "clean", "expected", "hit", "missed", "extra", "timing", "pitch_ok", "latency_ms")


# ---------------------------------------------------------------- reading, incrementally
class JsonLines:
    """A JSON-lines file, read only as far as it grew: rows, and a version that moves when they do."""

    def __init__(self, path):
        self.path = Path(path)
        self.rows, self.version = [], 0
        self.generation = 0  # moves when the rows were read again from the top (not only appended to)
        self._pos, self._stamp = 0, None
        self._lock = threading.Lock()

    def read(self):
        with self._lock:
            try:
                st = self.path.stat()
            except OSError:
                if self._stamp is not None or self.rows:
                    self.rows, self._pos, self._stamp, self.version = [], 0, None, self.version + 1
                    self.generation += 1
                return self.rows
            stamp = (st.st_ino, st.st_size, st.st_mtime_ns)
            if stamp == self._stamp:
                return self.rows
            if self._stamp is None or st.st_ino != self._stamp[0] or st.st_size <= self._pos:
                rows, pos = [], 0  # new, replaced, shrunk or rewritten in place: from the top
                self.generation += 1
            else:
                rows, pos = list(self.rows), self._pos  # it grew: only the new lines
            try:
                with self.path.open("rb") as f:
                    f.seek(pos)
                    data = f.read()
            except OSError:
                return self.rows
            end = data.rfind(b"\n") + 1  # a line still being written waits for its newline
            for line in data[:end].splitlines():
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if isinstance(e, dict):
                    rows.append(e)
            self.rows, self._pos, self._stamp = rows, pos + end, stamp
            self.version += 1
            return self.rows


_readers = {}
_readers_lock = threading.Lock()


def reader(path):
    path = Path(path)
    with _readers_lock:
        if path not in _readers:
            _readers[path] = JsonLines(path)
        return _readers[path]


def rescore_path(log_path):
    return Path(log_path).with_name(RESCORE_NAME)


# ---------------------------------------------------------------- one pass, as PROGRESS sees it
def _num(x):
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def seconds_of(e):
    """The pass's length: logged from D72; before that, from its bars (a bar loop) or its Section's times."""
    s = _num(e.get("seconds"))
    if s and s > 0:
        return s
    speed = _num(e.get("speed")) or 1.0
    bars = [b for b in e.get("bars") or [] if isinstance(b, dict) and _num(b.get("start")) is not None]
    if e.get("loop") and bars:
        span = float(bars[-1].get("end", bars[-1]["start"])) - float(bars[0]["start"])
        return max(0.0, span + span / len(bars)) / speed  # and the bar of run-in before the loop
    try:
        _, cue, end = str(e.get("key", "")).rsplit("|", 2)
        return max(0.0, float(end) - float(cue)) / speed
    except ValueError:
        return 0.0


_merged = {}


def passes(log_path, rescores=None):
    """Every logged pass, oldest first: {t, day, section, name, key, speed, loop, seconds, score, clean,
    timing (share within 25 ms), pitch, rule, rescored, current}. `current`: scored under RULE, by
    Practice or again from its DI, so its score compares with every other current one."""
    log, res = reader(log_path), reader(rescores or rescore_path(log_path))
    rows, again = log.read(), res.read()
    stamp = (log.version, res.version)
    hit = _merged.get(log.path)
    if hit and hit[0] == stamp:
        return hit[2]
    out, done = [], 0
    if hit and hit[1] == (log.generation, res.version):  # only new passes since: convert just those
        out, done = list(hit[2]), hit[3]
    by = {(r.get("t"), r.get("key")): r for r in again if r.get("rule") == RULE and _num(r.get("score")) is not None}
    for e in rows[done:]:
        t = e.get("t")
        if not isinstance(t, str) or len(t) < 10:
            continue
        rule = e.get("rule")
        src, rescored = e, False
        if rule != RULE and (t, e.get("key")) in by:
            src, rescored = by[(t, e.get("key"))], True
        timing = src.get("timing") if isinstance(src.get("timing"), dict) else {}
        loop = e.get("loop")
        p = {"t": t, "day": t[:10], "section": e.get("section") or e.get("key") or "?", "name": e.get("name") or "",
             "key": e.get("key"), "speed": round(_num(e.get("speed")) or 1.0, 2),
             "loop": tuple(loop) if isinstance(loop, (list, tuple)) and len(loop) == 2 else None,
             "seconds": round(seconds_of(e), 1), "score": _num(src.get("score")), "clean": bool(src.get("clean")),
             "timing": _num(timing.get("within_25ms")), "pitch": _num(src.get("pitch_ok")),
             "rule": src.get("rule"), "rescored": rescored, "best": e.get("best") or "",
             "take": e.get("take") if e.get("take") in TAKE_KINDS else ""}
        p["current"] = p["rule"] == RULE and p["score"] is not None
        out.append(p)
    _merged[log.path] = (stamp, (log.generation, res.version), out, len(rows))
    return out


# ---------------------------------------------------------------- personal bests
def pct(speed):
    return f"{round(speed * 100)} %"


def _scope(p):
    return (p["section"], p["loop"])


def _loop_words(loop):
    if not loop:
        return ""
    i, j = int(loop[0]), int(loop[1])
    return f" · bar {i + 1}" if i == j else f" · bars {i + 1}–{j + 1}"


def best_news(before, entry):
    """What a new pass (a log line about to be written) beat, said in a few words, or "".
    Only against passes of the same Section and bar loop, scored under the same rule:
      clean at a speed no clean pass reached before   -> "New best: clean at 85 %"
      the top score at a speed played before          -> "New best at 85 %: 62 (was 58)"."""
    rule, score = entry.get("rule"), _num(entry.get("score"))
    if rule is None or score is None:
        return ""
    loop = entry.get("loop")
    me = {"section": entry.get("section") or entry.get("key") or "?",
          "loop": tuple(loop) if isinstance(loop, (list, tuple)) and len(loop) == 2 else None}
    speed = round(_num(entry.get("speed")) or 1.0, 2)
    same = [p for p in before if p["rule"] == rule and p["score"] is not None and _scope(p) == _scope(me)]
    where = _loop_words(me["loop"])
    if entry.get("clean"):
        top = max((p["speed"] for p in same if p["clean"]), default=None)
        if top is None or speed > top + 1e-6:
            return f"New best: clean at {pct(speed)}{where}"
    at = [p["score"] for p in same if abs(p["speed"] - speed) < 1e-6]
    if at and score > max(at):
        return f"New best at {pct(speed)}: {score:g} (was {max(at):g}){where}"
    return ""


# ---------------------------------------------------------------- the summary PROGRESS shows
def _day(s):
    return date.fromisoformat(s)


def _short(d):
    return f"{d.strftime('%b')} {d.day}"


def streaks(days, today):
    """(the streak still running: days in a row up to today, or up to yesterday if today has no pass
    yet; the longest ever)."""
    ds = sorted({_day(d) if isinstance(d, str) else d for d in days})
    longest = run = 0
    prev = None
    for d in ds:
        run = run + 1 if prev is not None and d - prev == timedelta(days=1) else 1
        longest, prev = max(longest, run), d
    have = set(ds)
    d = today if today in have else today - timedelta(days=1)
    cur = 0
    while d in have:
        cur, d = cur + 1, d - timedelta(days=1)
    return cur, longest


def _mode_speed(ps):
    """The speed most passes of a day were played at (a tie goes to the faster one)."""
    counts = {}
    for p in ps:
        counts[p["speed"]] = counts.get(p["speed"], 0) + 1
    return max(counts, key=lambda s: (counts[s], s))


def _med(xs):
    xs = [x for x in xs if x is not None]
    return round(statistics.median(xs), 3) if xs else None


def take_gap(ps, window=GAP_WINDOW):
    """The camera gap (D104, market idea 3): per day with a take (a FILM IT Take or a MOCK TAKE, current
    rule, whole Section), the takes' median score against the median of the practice passes at the same
    speed over the `window` days up to that day (same rule, whole Section, not takes). gap = practice -
    take: the points lost when it counts. A day whose takes have no practice at their speed to compare
    is left out. -> [{"day", "label", "speed", "take", "practice", "gap", "n_take", "n_practice", "kinds"}]."""
    whole = [p for p in ps if p["current"] and p["loop"] is None]
    takes = {}
    for p in whole:
        if p.get("take"):
            takes.setdefault(p["day"], []).append(p)
    out = []
    for day in sorted(takes):
        sp = _mode_speed(takes[day])
        at = [p for p in takes[day] if p["speed"] == sp]
        lo = (_day(day) - timedelta(days=window - 1)).isoformat()
        prac = [p["score"] for p in whole if not p.get("take") and p["speed"] == sp and lo <= p["day"] <= day]
        if not prac:
            continue
        t, q = _med([p["score"] for p in at]), _med(prac)
        out.append({"day": day, "label": _short(_day(day)), "speed": sp, "take": t, "practice": q,
                    "gap": round(q - t, 1), "n_take": len(at), "n_practice": len(prac),
                    "kinds": sorted({p["take"] for p in at})})
    return out


def trend(ps):
    """One point a day from a Section's current whole-Section passes: the medians of the passes at the
    speed most of that day's were played at, so a day's slow warm-up doesn't blur its real work and
    each point says which speed it is."""
    days = {}
    for p in ps:
        if p["current"] and p["loop"] is None:
            days.setdefault(p["day"], []).append(p)
    out = []
    for day in sorted(days):
        sp = _mode_speed(days[day])
        at = [p for p in days[day] if p["speed"] == sp]
        out.append({"day": day, "label": _short(_day(day)), "speed": sp, "n": len(at), "all": len(days[day]),
                    "score": _med([p["score"] for p in at]),
                    "timing": _med([None if p["timing"] is None else 100 * p["timing"] for p in at]),
                    "pitch": _med([None if p["pitch"] is None else 100 * p["pitch"] for p in at])})
    return out


def section_summary(ps):
    whole = [p for p in ps if p["current"] and p["loop"] is None]
    clean = [p for p in whole if p["clean"]]
    best_clean = None
    if clean:
        top = max(p["speed"] for p in clean)
        first = min((p for p in clean if p["speed"] == top), key=lambda p: p["t"])
        best_clean = {"speed": top, "pct": pct(top), "day": first["day"], "when": _short(_day(first["day"]))}
    best_score = None
    if whole:
        b = max(whole, key=lambda p: (p["score"], p["speed"], p["t"]))
        best_score = {"score": b["score"], "speed": b["speed"], "pct": pct(b["speed"]), "day": b["day"],
                      "when": _short(_day(b["day"]))}
    tr = trend(ps)
    gap = take_gap(ps)
    change = ""
    if len(tr) >= 2 and tr[0]["speed"] == tr[-1]["speed"] and tr[0]["score"] is not None and tr[-1]["score"] is not None:
        d = tr[-1]["score"] - tr[0]["score"]
        change = f"{d:+.0f} since {tr[0]['label']} at {pct(tr[0]['speed'])}"
    last = ps[-1]
    return {"id": last["section"], "name": last["name"], "passes": len(ps),
            "minutes": round(sum(p["seconds"] for p in ps) / 60, 1),
            "old": sum(1 for p in ps if not p["current"]), "rescored": sum(1 for p in ps if p["rescored"]),
            "loops": sum(1 for p in ps if p["loop"] is not None),
            "first_day": ps[0]["day"], "last_day": last["day"], "last_t": last["t"], "last": _short(_day(last["day"])),
            "best_clean": best_clean, "best_score": best_score, "trend": tr, "change": change,
            "gap": gap, "takes": sum(1 for p in ps if p.get("take"))}


def summary(ps, today=None, days=DAYS):
    """What the PROGRESS view shows, from passes(): the Sections (most recently practiced first), the
    minutes per day of the last `days`, the streak and the totals."""
    today = today or date.today()
    by = {}
    for p in ps:
        by.setdefault(p["section"], []).append(p)
    sections = sorted((section_summary(v) for v in by.values()), key=lambda s: s["last_t"], reverse=True)
    minutes, count = {}, {}
    for p in ps:
        minutes[p["day"]] = minutes.get(p["day"], 0.0) + p["seconds"] / 60
        count[p["day"]] = count.get(p["day"], 0) + 1
    span = []
    for i in range(days - 1, -1, -1):
        d = today - timedelta(days=i)
        k = d.isoformat()
        span.append({"day": k, "label": _short(d), "weekday": d.strftime("%a"),
                     "minutes": round(minutes.get(k, 0.0), 1), "passes": count.get(k, 0)})
    cur, longest = streaks(minutes.keys(), today)
    week = sum(x["minutes"] for x in span[-7:])
    return {"rule": RULE, "sections": sections, "days": span, "streak": cur, "longest": longest,
            "today": today.isoformat() in minutes,
            "totals": {"passes": len(ps), "minutes": round(sum(p["seconds"] for p in ps) / 60, 1),
                       "days": len(minutes), "week_minutes": round(week, 1),
                       "old": sum(1 for p in ps if not p["current"]), "rescored": sum(1 for p in ps if p["rescored"])}}


def section_brief(ps, section_id, today=None):
    """The few words SHORTS and the phone show for one Section: its best and the streak."""
    today = today or date.today()
    mine = [p for p in ps if p["section"] == section_id]
    s = section_summary(mine) if mine else None
    cur, _ = streaks({p["day"] for p in ps}, today)
    best = ""
    if s and s["best_clean"]:
        best = f"clean at {s['best_clean']['pct']}"
    elif s and s["best_score"]:
        best = f"{s['best_score']['score']:g} at {s['best_score']['pct']}"
    return {"best": best, "streak": cur}


# ---------------------------------------------------------------- old-rule passes, scored again
class RescoreError(Exception):
    pass


def _stamp_of(wav):
    try:
        return datetime.strptime(Path(wav).stem, "%Y%m%d-%H%M%S").strftime("%Y-%m-%dT%H:%M:%S")
    except ValueError:
        return None


def pending(log_path, passes_dir=None):
    """Old-rule passes whose DI is still kept and that haven't been tried under RULE: [(line, wav)],
    oldest first. A pass's DI is written just before it's scored, and Practice scores one pass at a
    time, so it's the newest WAV of its Section stamped after the line before it and not after it."""
    import practice
    log_path = Path(log_path)
    passes_dir = Path(passes_dir or log_path.with_name("passes"))
    done = {(r.get("t"), r.get("key")) for r in reader(rescore_path(log_path)).read() if r.get("for") == RULE}
    listing, out, prev = {}, [], ""
    for e in reader(log_path).read():
        t = e.get("t")
        if not isinstance(t, str):
            continue
        if e.get("rule") != RULE and (t, e.get("key")) not in done and e.get("name"):
            folder = passes_dir / practice.slug(e["name"])
            if folder not in listing:
                try:
                    listing[folder] = sorted((s, w) for w in folder.glob("*.wav") if (s := _stamp_of(w)))
                except OSError:
                    listing[folder] = []
            near = [w for s, w in listing[folder] if prev < s <= t]
            if near:
                out.append((e, near[-1]))
        prev = max(prev, t)
    return out


def section_for(e, section_path):
    """The Section as Practice scored the pass: its Record and times from the line's key, its first
    note from the library, and a bar loop from the cached beat grid."""
    import practice
    import practice_coach as pc
    try:
        record, cue, end = str(e["key"]).rsplit("|", 2)
        cue, end = float(cue), float(end)
    except (KeyError, ValueError):
        raise RescoreError("the line has no Section key") from None
    lib = practice.library_dir(section_path) / f"{e.get('section')}.json"
    try:
        s = json.loads(lib.read_text())
    except (OSError, ValueError):
        raise RescoreError(f"Section {e.get('section')!r} is no longer in the library") from None
    if f"{s.get('record')}|{float(s.get('cue', -1)):.3f}|{float(s.get('end', -1)):.3f}" != e["key"]:
        raise RescoreError("the Section was marked again since: its first note may have moved")
    s = {**s, "record": record, "cue": cue, "end": end}
    loop = e.get("loop")
    if loop:
        grid = pc.cached_grid(s, Path(section_path).with_name("grids"))
        if grid is None:
            raise RescoreError("a bar loop, and the Section's beat grid isn't cached")
        a, first, b = pc.loop_range(grid, s, loop)
        s.update(cue=a, first_note=first, end=b)
    return s


_write_lock = threading.Lock()


def _append(path, row):
    with _write_lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as f:
            f.write(json.dumps(row) + "\n")


def rescore(log_path, scorer, busy=lambda: False, section_path=None, passes_dir=None):
    """Score old-rule passes again under RULE from their kept DI, oldest first and one at a time,
    into practice-rescore.jsonl. Stops as soon as busy() is true (Practice playing, a Take recording)
    and picks up there next time. A pass that can't be scored again is noted, so it isn't retried.
    scorer: practice_coach.default_scorer (quiet background work, D66). -> passes scored."""
    import practice
    log_path = Path(log_path)
    section_path = Path(section_path or log_path.with_name("section.json"))
    out = rescore_path(log_path)
    hints = [float(r["latency_ms"]) for r in reader(out).read()
             if _num(r.get("latency_ms")) is not None and (_num(r.get("pitch_ok")) or 0) >= practice.HINT_PITCH]
    n = 0
    for e, wav in pending(log_path, passes_dir):
        if busy():
            break
        # "for": the rule this try was for (a scorer on another rule still counts as tried)
        row = {"t": e["t"], "key": e.get("key"), "for": RULE, "rule": RULE, "wav": Path(wav).name,
               "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
        try:
            s = section_for(e, section_path)
            hk = hints[-practice.HINT_KEPT:]
            hint = round(sorted(hk)[len(hk) // 2], 1) if hk else None  # Practice's latency hint (D63)
            r = scorer(wav, s, float(e.get("speed") or 1.0), **({"hint_ms": hint} if hint is not None else {}))
        except Exception as x:  # noqa: BLE001 - noted, and the next pass goes on
            _append(out, {**row, "error": str(x) or type(x).__name__})
            continue
        row.update({"rule": r.get("rule"), **{k: r.get(k) for k in SCORE_KEYS}})
        _append(out, row)
        if _num(r.get("latency_ms")) is not None and (_num(r.get("pitch_ok")) or 0) >= practice.HINT_PITCH:
            hints.append(float(r["latency_ms"]))
        n += 1
    return n
