"""TODAY'S PLAN (experiments D74): about 20 minutes of practice built from the owner's own data, run
hands-free from the pedal, ending with what got better.

Pure: no files, no clock. practice.py gathers the inputs (the Section library, PROGRESS's passes,
the main Section's weak spots) and runs the plan; this module only decides.

The plan, in order (each step a Section, a bar loop or the whole Section, a speed, the trainer on or
off, and target minutes):
  1. WARM-UP      a Section already played clean, 10 % under its best clean speed. Else the easiest by
                  score (its best score's speed, 10 % under). Else the main Section, 10 % under the
                  slowest speed it was played at.
  2. WEAK SPOTS   D71's DRILL WEAK SPOTS on the main Section, exactly: its worst bar(s), its speed rule,
                  the trainer on. Until the bars rank (4 scored passes over a bar), FIND WEAK SPOTS:
                  whole passes at a speed already played, so the ranking can start.
  3. SPEED LADDER the main Section whole, the trainer on (3 clean in a row: +5 %), from its best clean
                  speed. Never clean yet: 10 % under the slowest it was played at (D71's rule).
  4. MOCK TAKE    (kind "perform") one whole pass at the best clean speed, decided when the step starts
                  (so today's ladder counts), played under the Take's rule: one attempt, the trainer
                  off, the stage's REC light on, and its score logged as a take ("take": "mock" in the
                  pass log, D104), so PROGRESS can chart the gap between practice and take scores. At
                  full speed it's a real Take, filmed (SW4's: it waits for SW4 keep or SW5 discard, never
                  kept on its own). A Take always plays at full speed, so under it this is one scored pass.
  5. REVIEW       optional: the Section played longest ago (LATELY days or more, or a filmed song's
                  not played today: D75), else one never played, at a speed it's comfortable at.
Guards (D104, market idea 16): after DAYS_OFF days or more without a pass, an optional EASE BACK IN
step comes first (the warm-up's Section, 20 % under its usual comfort speed, trainer off; NEXT skips
it), and a jump in practice minutes (load_guard: the last 7 days against the 3 weeks before, or today
against a usual day) is said on the plan card in plain words. Neither ever blocks the plan.
A brand-new user (no passes) gets FIRST PASSES at 50 %, a SPEED LADDER from there and a MOCK TAKE pass;
no Section at all, a pointer to GET STARTED. The main Section is the one practised last; with the
TRACK PIPELINE's hints (D75), among that day's the song closest to its gate, and never a filmed song's.

A step moves on when its time is up and the pass playing ends (never mid-pass), after its passes
(PERFORM: one), when its Take is kept or discarded, or on NEXT STEP (SW5). Time counts only while
Practice plays (or a Take records).

Speeds and stats come from PROGRESS's passes (progress.passes): clean and scores only under the
current score rule (`current`), so an old-rule pass counts as played (its speed, its day) but never
as clean (D72).
"""

import math
import time
from datetime import date, timedelta

VERSION = 1
SPEED_MIN, SPEED_MAX, SPEED_STEP, SPEED_START = 0.50, 1.00, 0.05, 0.50  # practice's (test_plan checks)
MIN_PASSES = 4        # weak_spots.MIN_PASSES: a bar ranks once this many scored passes cover it (D71)
BACKOFF = 0.10        # weak_spots.DRILL_BACKOFF: never clean, so this much under the slowest played
COMFORT = 0.10        # a warm-up or a review: this much under the speed it's known at
LATELY = 3            # days: a Section not played for this long is due a review
TARGET = 20.0         # minutes, the optional review included
MINUTES = {"warmup": 3.0, "weak": 6.0, "find": 6.0, "review": 3.0, "first": 8.0}
LADDER_MIN = 5.0      # the ladder fills the rest of TARGET, never under this
TITLES = {"warmup": "WARM-UP", "weak": "WEAK SPOTS", "find": "FIND WEAK SPOTS", "ladder": "SPEED LADDER",
          "perform": "MOCK TAKE", "review": "REVIEW", "first": "FIRST PASSES", "easein": "EASE BACK IN"}
# the guards (D104): days off before EASE BACK IN; a load jump is the last 7 days' minutes at LOAD_RATIO x the
# weekly average of the 3 weeks before (and at least LOAD_MIN_MIN), or today's at DAY_RATIO x the median
# day played in the 4 weeks before (and at least DAY_MIN_MIN). Gentle numbers: a warning, never a block.
DAYS_OFF = 3
EASE = 0.20           # EASE BACK IN: this much under the warm-up Section's known speed
EASE_MIN = 3.0
LOAD_RATIO, LOAD_MIN_MIN = 1.5, 60.0
DAY_RATIO, DAY_MIN_MIN = 2.0, 45.0


def clamp(x):
    return round(min(SPEED_MAX, max(SPEED_MIN, x)), 2)


def pct(x):
    return f"{round(x * 100)} %"


def bars_words(loop):
    if not loop:
        return "whole"
    i, j = int(loop[0]), int(loop[1])
    return f"bar {i + 1}" if i == j else f"bars {i + 1}–{j + 1}"


def iso(epoch):
    """Local time as Practice's log writes it."""
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(epoch))


# ---------------------------------------------------------------- what the data says per Section
def stats(passes):
    """progress.passes() rows -> {section id: what the plan needs}: passes (any rule), the last day and
    time, the speeds played (whole Section, else loops), the best clean speed and the best score
    (current rule, whole Section only)."""
    out = {}
    for p in passes:
        s = out.setdefault(p["section"], {"passes": 0, "last_day": "", "last_t": "", "whole": set(), "loops": set(),
                                          "best_clean": None, "best": None, "current": 0})
        s["passes"] += 1
        s["last_day"], s["last_t"] = max(s["last_day"], p["day"]), max(s["last_t"], p["t"])
        (s["loops"] if p["loop"] else s["whole"]).add(p["speed"])
        if p["current"] and not p["loop"]:
            s["current"] += 1
            if p["clean"] and (s["best_clean"] is None or p["speed"] > s["best_clean"]):
                s["best_clean"] = p["speed"]
            if s["best"] is None or (p["score"], p["speed"]) > (s["best"]["score"], s["best"]["speed"]):
                s["best"] = {"score": p["score"], "speed": p["speed"]}
    for s in out.values():
        speeds = s["whole"] or s["loops"]
        s["slowest"] = min(speeds) if speeds else None
        s["fastest"] = max(speeds) if speeds else None
        s["whole"], s["loops"] = sorted(s["whole"]), sorted(s["loops"])
    return out


def pick_main(sections, st, current=None, priority=None, filmed=()):
    """The Section being worked on: the library Section practised last (ties: library order); with
    none played, the current one; else the library's first.
    With the TRACK PIPELINE's hints (pipeline.plan_hints, D75): a filmed song's Sections are never the
    main one while another Section was played (they stay in the REVIEW rotation), and among the
    Sections last played on the same day, the song closest to the gate wins (priority: section id ->
    its song's progress, 0..1), then the one played last. With none played, the current one, else the
    closest to the gate."""
    ids = [x["id"] for x in sections]
    filmed = set(filmed or ())
    played = [i for i in ids if i in st]
    played = [i for i in played if i not in filmed] or played
    if played:
        if priority:
            day = max(st[i]["last_day"] for i in played)
            played = [i for i in played if st[i]["last_day"] == day]
            return max(played, key=lambda i: (priority.get(i, 0.0), st[i]["last_t"], -ids.index(i)))
        return max(played, key=lambda i: (st[i]["last_t"], -ids.index(i)))
    if current in ids and current not in filmed:
        return current
    open_ = [i for i in ids if i not in filmed] or ids
    if priority and open_:
        return max(open_, key=lambda i: (priority.get(i, 0.0), -ids.index(i)))
    if current in ids:
        return current
    return open_[0] if open_ else None


def pass_minutes(section, speed):
    """One pass of the whole Section (its run-in included) at this speed, in minutes."""
    return max(0.1, float(section.get("seconds") or 60.0)) / max(SPEED_MIN, speed) / 60.0


def _minutes(kind, section, speed, at_least=None):
    """A step's target: its share of the plan, never under one pass (a step never cuts one)."""
    m = max(at_least if at_least is not None else MINUTES.get(kind, 3.0), pass_minutes(section, speed))
    return math.ceil(m * 2 - 1e-9) / 2  # up to the half minute


def _step(kind, section, speed, why, loop=None, trainer=False, minutes=None, **extra):
    st = {"kind": kind, "title": TITLES[kind], "section": section["id"], "name": section["name"],
          "loop": list(loop) if loop else None, "speed": clamp(speed), "trainer": bool(trainer),
          "minutes": minutes if minutes is not None else _minutes(kind, section, speed), "why": why,
          "passes": None, "take": False, "optional": False, "drill": False, "speed_from": ""}
    st.update(extra)
    at = pct(st["speed"])
    if kind == "perform":  # decided when it starts (resolve_speed)
        at = f"best clean ({at})" if extra.get("clean") else "where the ladder ends"
        st["mock"] = True  # D104: under the Take's rule, its score logged as a take
    elif kind == "ladder":
        at = f"from {at}"
    st.pop("clean", None)
    st["what"] = f"{section['name']} · {bars_words(st['loop'])} · {at}" + (" · trainer" if st["trainer"] else "")
    return st


# ---------------------------------------------------------------- the plan
def build(today, sections, passes, current=None, weak=None, target=TARGET, priority=None, filmed=()):
    """Today's plan. today: a date (or ISO string); sections: the library in order, each {"id", "name",
    "seconds" (cue to end at full speed)}; passes: progress.passes() rows, oldest first; current: the
    current Section's id; weak: weak_spots.status() of the main Section on its bars (its "drill",
    "need", "passes"), or None; priority, filmed: the TRACK PIPELINE's hints (pick_main; a filmed
    song's Sections are due a REVIEW once a day, D75). Deterministic: the same inputs give the same plan.
    -> {"v", "day", "kind": "setup"|"new"|"plan", "main", "main_name", "steps": [...], "minutes", "note"}."""
    day = today.isoformat() if isinstance(today, date) else str(today)
    base = {"v": VERSION, "day": day, "steps": [], "main": None, "main_name": "", "minutes": 0.0}
    if not sections:
        return {**base, "kind": "setup",
                "note": "No Section yet. GET STARTED (? or F1) walks you to your first: a song in STUDIO, a Section marked."}
    by = {x["id"]: x for x in sections}
    st = stats([p for p in passes if p["section"] in by])
    filmed = set(filmed or ())
    main_id = pick_main(sections, st, current, priority, filmed)
    main = by[main_id]
    ms = st.get(main_id)
    if not ms:  # nothing played on any Section in the library: a first session
        return _first(base, main, target)
    steps = []

    # 1. warm-up: something already clean, else the easiest by score, else the main Section, slower
    clean = sorted((i for i in by if i in st and st[i]["best_clean"]), key=lambda i: st[i]["last_t"], reverse=True)
    clean.sort(key=lambda i: i == main_id)  # stable: another Section before the main one
    scored = sorted((i for i in by if i in st and st[i]["best"]),
                    key=lambda i: (st[i]["best"]["score"], st[i]["best"]["speed"], i != main_id), reverse=True)
    if clean:
        w = clean[0]
        sp = clamp(st[w]["best_clean"] - COMFORT)
        why = f"Clean at {pct(st[w]['best_clean'])} before: 10 % under it, to settle in."
    elif scored:  # never clean: comfortable is under both its best score's speed and the slowest played
        w = scored[0]
        low = min(st[w]["best"]["speed"], st[w]["slowest"])
        sp = clamp(low - COMFORT)
        why = (f"Nothing clean yet; your best score is here ({st[w]['best']['score']:.0f} at {pct(st[w]['best']['speed'])}): "
               f"10 % under {'that' if low == st[w]['best']['speed'] else 'the slowest you played it (' + pct(low) + ')'}, to settle in.")
    else:
        w = main_id
        sp = clamp(ms["slowest"] - COMFORT)
        why = f"10 % under the slowest you've played it ({pct(ms['slowest'])}), to settle in."
    off = days_off(passes, day)
    if off is not None and off >= DAYS_OFF:  # D104: back after days off, gently, before the warm-up
        steps.append(_step("easein", by[w], clamp(sp - (EASE - COMFORT)),
                           f"{off} days since your last pass: easy playing first, a notch under the warm-up's speed, "
                           "the trainer off. Stop if anything aches; NEXT (SW5) skips it.",
                           minutes=_minutes("easein", by[w], clamp(sp - (EASE - COMFORT)), EASE_MIN), optional=True,
                           speed_from="fixed", guard=True))
    steps.append(_step("warmup", by[w], sp, why, speed_from="fixed"))

    # 2. weak spots: D71's drill exactly once the bars rank; until then, whole passes so they can
    d = (weak or {}).get("drill")
    if d:
        why = (f"Your most-missed {bars_words(d['loop'])} across your last {weak.get('passes', 0)} passes (D71), "
               + (f"at {pct(d['speed'])}, where they came out clean before" if d.get("clean_at") else
                  f"10 % under your slowest there ({pct(d['played_at'])})" if d.get("played_at") else f"at {pct(d['speed'])}")
               + "; the trainer speeds it up.")
        steps.append(_step("weak", main, d["speed"], why, loop=d["loop"], trainer=True, drill=True, speed_from="drill"))
    else:
        need = (weak or {}).get("need", MIN_PASSES)
        need = need if isinstance(need, int) and need > 0 else MIN_PASSES
        sp = ms["best_clean"] or ms["slowest"]
        why = (f"Weak spots rank once {MIN_PASSES} scored passes cover a bar ({MIN_PASSES - need} so far): "
               f"whole passes at {pct(sp)}, a speed you've played, so they compare.")
        steps.append(_step("find", main, sp, why, minutes=_minutes("find", main, sp, min(10.0, max(MINUTES["find"], need * pass_minutes(main, sp)))),
                           speed_from="fixed"))

    # 3. speed ladder: from the best clean speed, else D71's back-off
    if ms["best_clean"]:
        lad = ms["best_clean"]
        why = f"From your best clean speed ({pct(lad)}): 3 clean passes in a row and the trainer adds 5 %."
    else:
        lad = clamp(ms["slowest"] - BACKOFF)
        why = (f"Never clean yet: 10 % under the slowest you've played it ({pct(ms['slowest'])}); "
               "3 clean passes in a row and the trainer adds 5 %.")
    ladder = _step("ladder", main, lad, why, trainer=True, speed_from="best_clean")

    # 4. perform: one whole pass at the best clean speed (decided when it starts); a Take at full speed
    perf_sp = ms["best_clean"] or lad
    take = perf_sp >= SPEED_MAX
    why = ("One attempt at your best clean speed, under the Take's rule: trainer off, the REC light on, the "
           "score logged as a take. " +
           ("At full speed it's filmed, a real Take: SW4 keeps it, SW5 discards it." if take else
            "A Take films at full speed only, so this one is scored, not filmed.")) if ms["best_clean"] else \
        ("One attempt at the speed the ladder reaches (no clean speed yet), under the Take's rule: trainer "
         "off, the REC light on, the score logged as a take. At full speed it's filmed: SW4 keeps it, SW5 discards it.")
    perform = _step("perform", main, perf_sp, why, passes=1, take=take, speed_from="perform", clean=bool(ms["best_clean"]),
                    minutes=_minutes("perform", main, perf_sp, at_least=0.5))

    # 5. review (optional): played longest ago, LATELY days or more; else one never played
    used = {main_id, w}
    t0 = date.fromisoformat(day)
    # a filmed song's Sections (D75) are due once a day, so the song stays ready to film again
    stale = [i for i in by if i not in used and i in st and ((t0 - date.fromisoformat(st[i]["last_day"])).days >= LATELY
                                                           or (i in filmed and st[i]["last_day"] < day))]
    fresh = [i for i in by if i not in used and i not in st]
    review = None
    if stale:
        r = min(stale, key=lambda i: st[i]["last_day"])  # min keeps library order on ties
        rs = st[r]
        sp = clamp(rs["best_clean"] - COMFORT) if rs["best_clean"] else clamp(rs["slowest"] - BACKOFF)
        ago = (t0 - date.fromisoformat(rs["last_day"])).days
        why = (f"Filmed, last played {ago} day{'' if ago == 1 else 's'} ago: a pass or two so it stays ready."
               if r in filmed else f"Last played {ago} days ago: a pass or two so it doesn't fade.")
        review = _step("review", by[r], sp, why, optional=True, speed_from="fixed")
    elif fresh:
        r = fresh[0]
        review = _step("review", by[r], SPEED_START, "Not played yet: a first slow pass, so it's started.",
                       optional=True, speed_from="fixed")

    rest = sum(s["minutes"] for s in steps) + perform["minutes"] + (review["minutes"] if review else 0)
    ladder["minutes"] = _minutes("ladder", main, lad, max(LADDER_MIN, target - rest))
    steps += [ladder, perform] + ([review] if review else [])
    return _done({**base, "kind": "plan", "main": main_id, "main_name": main["name"], "steps": steps,
                  "guards": guard_lines(passes, day),
                  "note": "" if ms["current"] else
                  "Your passes so far were scored under an older rule: they count as played, not as clean or best (D72)."})


def _first(base, main, target):
    """No passes yet: slow whole passes (weak spots need 4), the trainer from 50 %, one performance."""
    first = _step("first", main, SPEED_START, f"Play along slowly: every pass is scored, and after {MIN_PASSES} your weak spots rank.",
                  minutes=_minutes("first", main, SPEED_START, max(MINUTES["first"], MIN_PASSES * pass_minutes(main, SPEED_START))),
                  speed_from="fixed")
    perform = _step("perform", main, SPEED_START, "One attempt at the speed the ladder reaches, under the Take's rule: "
                    "trainer off, the REC light on, the score logged as a take.",
                    passes=1, speed_from="perform", minutes=_minutes("perform", main, SPEED_START, at_least=0.5))
    ladder = _step("ladder", main, SPEED_START, "The trainer: 3 clean passes in a row and it adds 5 %.", trainer=True,
                   speed_from="best_clean")
    ladder["minutes"] = _minutes("ladder", main, SPEED_START, max(LADDER_MIN, target - first["minutes"] - perform["minutes"]))
    return _done({**base, "kind": "new", "main": main["id"], "main_name": main["name"], "steps": [first, ladder, perform],
                  "note": "Your first session. GET STARTED (? or F1) has the rest: a Take, the phone."})


def _done(p):
    p.setdefault("guards", [])
    for i, s in enumerate(p["steps"]):
        s["i"] = i
    p["minutes"] = round(sum(s["minutes"] for s in p["steps"]), 1)
    return p


# ---------------------------------------------------------------- guards (D104): days off, load jumps
def _as_date(d):
    return d if isinstance(d, date) else date.fromisoformat(str(d)[:10])


def days_off(passes, today):
    """Whole days since the last pass before `today` (None with no pass before it)."""
    t0 = _as_date(today)
    days = [p["day"] for p in passes if p.get("day") and p["day"] < t0.isoformat()]
    if not days or any(p.get("day") == t0.isoformat() for p in passes):
        return None if not days else 0  # played today already: not back from a break any more
    return (t0 - date.fromisoformat(max(days))).days


def minutes_by_day(passes):
    out = {}
    for p in passes:
        if p.get("day"):
            out[p["day"]] = out.get(p["day"], 0.0) + float(p.get("seconds") or 0.0) / 60.0
    return out


def load_guard(passes, today):
    """A jump in practice minutes, from the pass log's seconds (what Practice scored: a floor on the time
    played). week: the last 7 days (today in) against the weekly average of the 21 days before, once
    there are 14 days of history before the week; day: today against the median day played in the 28
    days before. -> {"week": {...} or None, "day": {...} or None, "warn": bool}."""
    t0 = _as_date(today)
    by = minutes_by_day(passes)
    if not by:
        return {"week": None, "day": None, "warn": False}

    def span(a, b):  # days t0-a .. t0-b (a >= b), minutes
        return sum(by.get((t0 - timedelta(days=i)).isoformat(), 0.0) for i in range(b, a + 1))
    first = date.fromisoformat(min(by))
    week = None
    if (t0 - first).days >= 7 + 14:
        acute, chronic = span(6, 0), span(27, 7) / 3.0
        ratio = acute / chronic if chronic > 0 else None
        week = {"minutes": round(acute, 1), "usual": round(chronic, 1), "ratio": round(ratio, 2) if ratio else None,
                "warn": acute >= LOAD_MIN_MIN and (ratio is None or ratio >= LOAD_RATIO)}
    before = sorted(v for k, v in by.items() if (t0 - timedelta(days=28)).isoformat() <= k < t0.isoformat() and v > 0)
    day = None
    if len(before) >= 3:
        usual = before[len(before) // 2] if len(before) % 2 else (before[len(before) // 2 - 1] + before[len(before) // 2]) / 2
        today_m = by.get(t0.isoformat(), 0.0)
        day = {"minutes": round(today_m, 1), "usual": round(usual, 1), "ratio": round(today_m / usual, 2) if usual else None,
               "warn": today_m >= DAY_MIN_MIN and usual > 0 and today_m >= DAY_RATIO * usual}
    return {"week": week, "day": day, "warn": bool((week or {}).get("warn") or (day or {}).get("warn"))}


def _hm(m):
    return f"{m / 60:.1f} h" if m >= 90 else f"{round(m)} min"


def guard_lines(passes, today):
    """The guards in plain words for the plan card and the recap: [{"kind", "text", "tone"}]. Gentle:
    what the numbers say and one easy thing to do; never a block."""
    out = []
    off = days_off(passes, today)
    if off is not None and off >= DAYS_OFF:
        out.append({"kind": "rest", "tone": "info",
                    "text": f"Back after {off} days off: EASE BACK IN comes first, easy and optional (NEXT skips it)."})
    g = load_guard(passes, today)
    if (g["week"] or {}).get("warn"):
        w = g["week"]
        than = f"{w['ratio']:.1f}x your usual {_hm(w['usual'])} a week" if w["ratio"] else "with no practice in the weeks before"
        out.append({"kind": "load", "tone": "warn",
                    "text": f"Practice jumped: {_hm(w['minutes'])} in the last 7 days, {than}. Sudden jumps are when "
                            "hands and tendons complain: keep to the plan's time, and stop if anything aches."})
    if (g["day"] or {}).get("warn"):
        d = g["day"]
        out.append({"kind": "day", "tone": "warn",
                    "text": f"{_hm(d['minutes'])} played today, {d['ratio']:.1f}x your usual day ({_hm(d['usual'])}). "
                            "A break now keeps tomorrow's practice possible."})
    return out


def resolve_speed(step, best_clean=None, saved=None):
    """A step's speed when it starts: the ladder from today's best clean speed if it moved past the
    plan's; PERFORM at the best clean speed now, else where the Section was left (the ladder's top).
    -> (speed, take)."""
    sp = step["speed"]
    if step.get("speed_from") == "best_clean" and best_clean:
        sp = max(sp, best_clean)
    elif step.get("speed_from") == "perform":
        sp = best_clean or saved or sp
    sp = clamp(sp)
    return sp, step.get("speed_from") == "perform" and sp >= SPEED_MAX


# ---------------------------------------------------------------- running it (a plain dict, saved as JSON)
def new_run(p, now, trainer_before=False):
    return {"v": VERSION, "day": p["day"], "plan": p, "step": 0, "acc": [0.0] * len(p["steps"]), "since": None,
            "saved_at": now, "wraps": 0, "started": iso(now), "ended": None, "state": "running", "log": [],
            "take": None, "up": False, "drilled": None, "trainer_before": bool(trainer_before)}


def current(run):
    steps = run["plan"]["steps"]
    return steps[run["step"]] if run["state"] == "running" and 0 <= run["step"] < len(steps) else None


def elapsed(run, now):
    """Seconds the current step has been played."""
    if current(run) is None:
        return 0.0
    return run["acc"][run["step"]] + (max(0.0, now - run["since"]) if run["since"] is not None else 0.0)


def left(run, now):
    s = current(run)
    return max(0.0, s["minutes"] * 60.0 - elapsed(run, now)) if s else 0.0


def count(run, playing, now):
    """Time counts while Practice plays. -> True if that just started or stopped."""
    if current(run) is None:
        return False
    if playing and run["since"] is None:
        run["since"] = now
        return True
    if not playing and run["since"] is not None:
        run["acc"][run["step"]] += max(0.0, now - run["since"])
        run["since"] = None
        return True
    return False


def due(run, now):
    """After a pass ends: does the step move on? Its passes are done, or its time is up. A Take step
    waits for the Take to be kept or discarded instead."""
    s = current(run)
    if s is None or s.get("take"):
        return False
    if s.get("passes"):  # PERFORM: its passes, however long they take
        return run["wraps"] >= s["passes"]
    return elapsed(run, now) >= s["minutes"] * 60.0


def advance(run, now, how):
    """The current step ends ("time", "passes", "take" or "next"); the next one starts counting where
    this one was (playing or not). -> the new step, or None when the plan is done."""
    s = current(run)
    if s is None:
        return None
    playing = run["since"] is not None
    count(run, False, now)
    run["log"].append({"step": run["step"], "how": how, "at": iso(now), "played": round(run["acc"][run["step"]], 1)})
    run["step"] += 1
    run.update(wraps=0, take=None, up=False)
    if run["step"] >= len(run["plan"]["steps"]):
        run.update(state="done", ended=iso(now))
        return None
    if playing:
        run["since"] = now
    return current(run)


def finish(run, now, state="stopped"):
    if run["state"] != "running":
        return
    count(run, False, now)
    if current(run) is not None:
        run["log"].append({"step": run["step"], "how": "stop", "at": iso(now), "played": round(run["acc"][run["step"]], 1)})
    run.update(state=state, ended=iso(now))


def resumed(run, now):
    """A run read back from disk (GuitarMood restarted): the time counted up to its last save stays;
    it counts again once Practice plays."""
    if run.get("since") is not None and current(run) is not None:
        run["acc"][run["step"]] += max(0.0, min(now, run.get("saved_at") or now) - run["since"])
    run["since"] = None
    return run


def step_states(run):
    """Each step's state for the card: done, skipped (NEXT before it was a minute in), now, next, todo."""
    n = len(run["plan"]["steps"])
    how = {e["step"]: e for e in run["log"]}
    out = []
    for i in range(n):
        if i in how:
            h = how[i]["how"]
            out.append("stopped" if h == "stop" else "skipped" if h == "next" and how[i]["played"] < 60 else "done")
        elif run["state"] == "running" and i == run["step"]:
            out.append("now")
        elif run["state"] == "running" and i == run["step"] + 1:
            out.append("next")
        else:
            out.append("todo" if run["state"] == "running" else "skipped")
    return out


# ---------------------------------------------------------------- what got better
SLACK_S = 20  # a pass scored this long after the plan ended (its score lands ~1.5 s after it) still counts


def _within(t, start, end):
    if t < start:
        return False
    if end is None:
        return True
    try:
        from datetime import datetime, timedelta
        return t <= (datetime.fromisoformat(end) + timedelta(seconds=SLACK_S)).strftime("%Y-%m-%dT%H:%M:%S")
    except ValueError:
        return True


def recap(run, passes, weak=None):
    """The end-of-plan summary in plain words, from PROGRESS's passes (and the drilled bars' misses,
    before and during the plan, from weak_spots: {"bars": [i, j], "before": {"miss", "passes"},
    "today": {"miss", "passes"}}). Honest about what one session can show."""
    start, end = run["started"], run.get("ended")
    p = run["plan"]
    main, name = p.get("main"), p.get("main_name") or "the main Section"
    mine = [x for x in passes if _within(x["t"], start, end)]
    played = sum(run["acc"]) / 60.0
    out = {"minutes": round(played, 1), "passes": len(mine), "scored_minutes": round(sum(x["seconds"] for x in mine) / 60.0, 1),
           "best_before": None, "best_now": None, "lines": [], "bests": []}
    out["lines"].append(f"{played:.0f} min played · {len(mine)} pass{'' if len(mine) == 1 else 'es'} scored")
    before = [x for x in passes if x["t"] < start and x["section"] == main and x["current"] and not x["loop"]]
    today = [x for x in mine if x["section"] == main and x["current"] and not x["loop"]]
    b0 = max((x["speed"] for x in before if x["clean"]), default=None)
    b1 = max((x["speed"] for x in before + today if x["clean"]), default=None)
    out["best_before"], out["best_now"] = b0, b1
    if b1 is not None and (b0 is None or b1 > b0):
        out["lines"].append(f"Best clean speed, {name}: {pct(b0) + ' → ' if b0 else 'first clean pass, at '}{pct(b1)}")
    elif b0 is not None:
        out["lines"].append(f"Best clean speed, {name}: still {pct(b0)} (no faster clean pass today)")
    else:
        top = max(today, key=lambda x: (x["score"], x["speed"]), default=None)
        out["lines"].append(f"{name}: no clean pass yet"
                            + (f"; top score today {top['score']:g} at {pct(top['speed'])}" if top else "")
                            + " (clean = 93 % of notes hit and 75 % of them within 25 ms)")
        if top:
            prev = [x["score"] for x in before if abs(x["speed"] - top["speed"]) < 1e-6]
            if prev:
                out["lines"].append(f"Before today at {pct(top['speed'])}: best {max(prev):g}. One session's top score "
                                    "swings with the day as much as with practice.")
    if weak and weak.get("bars"):
        bw = bars_words(weak["bars"]).capitalize()
        b, t = weak.get("before") or {}, weak.get("today") or {}
        if (t.get("passes") or 0) < MIN_PASSES:
            out["lines"].append(f"{bw}: {t.get('passes') or 0} pass{'' if t.get('passes') == 1 else 'es'} over them today, "
                                f"too few to compare (weak spots need {MIN_PASSES})")
        elif (b.get("passes") or 0) < MIN_PASSES:
            out["lines"].append(f"{bw}: {round(100 * t['miss'])} % of notes missed today; too few passes before today to compare")
        else:
            d = 100 * (t["miss"] - b["miss"])
            word = "about the same" if abs(d) < 5 else "down" if d < 0 else "up"
            out["lines"].append(f"{bw}: {round(100 * b['miss'])} % of notes missed before today, {round(100 * t['miss'])} % today "
                                f"over {t['passes']} passes ({word}). Misses per bar repeat between sessions (D71); "
                                "their timing and pitch are rough, so they're not compared.")
    seen = []
    for x in mine:
        if x.get("best") and x["best"] not in seen:
            seen.append(x["best"])
    out["bests"] = seen[-3:]
    out["lines"].append("One session is one point: a good or bad day moves these as much as practice does.")
    return out
