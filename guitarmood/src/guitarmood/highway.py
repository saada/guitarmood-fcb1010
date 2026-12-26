"""LEARN's note highway (HighwayView.qml): the data it draws and the card after each pass, as plain
values, computed once per Section, level or pass, never per frame (the view moves one strip).

  lane_notes(tab, required)  the tab's notes as gems: string, fret, sustain, chord, repeat, required
  chords(notes)              each attack of two or more notes, for a bracket that groups them
  hand_spans(notes)          where the fretting hand sits (a WIDE-fret box), for the position hints
  grid(bars, beats, a, b)    bar lines (numbered from 1) and beat ticks between a and b
  pass_result(events, ...)   the results card: accuracy, hit/total, best streak, early/late tendency,
                             the bars that cost the most, against the best, and the next step

The judgements come from the `live` bridge's noteJudged (agent J's live detection; FakeLive replays
one in the tests): {id, t, string, fret, verdict: hit|early|late|wrong|miss, dt_ms, cents, at}.
A note is *right* when it was played on pitch inside the window (hit, early or late), and *clean*
when it was also on time (hit). Accuracy is right notes over the notes judged.
"""

from __future__ import annotations

CHORD_GAP = 0.03   # s: notes starting this close are one attack (notes.CHORD_GAP)
WIDE = 4           # frets a hand spans without stretching (notes.WIDE)
REPEAT_GAP = 0.32  # s: the same fret again on the same string this soon is drawn as a repeat tick
RIGHT = ("hit", "early", "late")
VERDICTS = ("hit", "early", "late", "wrong", "miss")
TENDENCY_MS = 12   # mean timing past this many ms early or late is a tendency worth saying
SPEED_TOP = 100
B_STANDARD = (35, 40, 45, 50, 55, 59, 64)  # notes.TUNING: low B .. high E, the JP70's (only a default)
# NOTES' spelling (tabs.NAMES): Eb, Ab, Bb for the flat tunings (C standard is C F Bb Eb G C), so both views
# name a string alike (D106 follow-up; test_highway checks they agree)
NAMES = ("C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B")
SPELL = {"Db": "C#", "D#": "Eb", "Gb": "F#", "G#": "Ab", "A#": "Bb"}  # a name given the other way


def tuning(value=None):
    """A tab's tuning (agent L's notes model: per song, 6 or 7 strings) as the highway draws it:
    -> {n (strings), midi (string 1 = the highest .. n, or None per string when only names are known),
    names (string 1 .. n; the top string lower-case when its letter repeats, as tab writes "e"), label}.
    value: MIDI numbers low to high (notes.TUNING's order), names low to high ("C G C F A D" or a list),
    {"midi": [...]} / {"names": [...]}, or None (B standard, the JP70's seven strings)."""
    if isinstance(value, dict):
        value = value.get("midi") or value.get("strings") or value.get("names")
    if isinstance(value, str):
        value = value.replace(",", " ").split()
    low_high = list(value) if value else list(B_STANDARD)
    midi, names = [], []
    for x in low_high:
        if isinstance(x, (int, float)) and not isinstance(x, bool):
            midi.append(int(x))
            names.append(NAMES[int(x) % 12])
        else:
            name = str(x).strip()
            letter = name.rstrip("0123456789-")
            letter = letter[:1].upper() + letter[1:]
            letter = SPELL.get(letter, letter)
            midi.append(None)
            names.append(letter)
    midi, names = midi[::-1], names[::-1]  # string 1 is the highest
    if len(names) > 1 and names[0] in names[1:]:
        names[0] = names[0].lower()
    label = " ".join(x[:1].upper() + x[1:] for x in names[::-1])  # "C F Bb Eb G C": the flats keep their b
    return {"n": len(names), "midi": midi, "names": names, "label": label}
DRILL_SHARE = 0.3  # the worst one or two bars hold this share of what went wrong: drill them


def lane_notes(tab, required=None):
    """tab: notes.section_notes' notes ({id, t, d, string, fret, tech, ...}); required: the ids the
    level asks for (None = all). -> the gems, by time: {id, t, d, s, f, tech, req, ch (chord index or
    -1), rep (a quick repeat of the note before it on its string: drawn small)}. Notes with no string
    (out of the seven-string's range) aren't drawn."""
    rows = sorted((n for n in tab or [] if int(n.get("string") or 0) > 0 and int(n.get("fret", -1)) >= 0),
                  key=lambda n: (float(n["t"]), -int(n["string"])))
    req = None if required is None else set(required)
    out, group, start = [], [], None
    last_on = {}  # string -> (t, fret) of the last note on it
    chord_no = -1

    def close():
        nonlocal chord_no
        if len(group) > 1:
            chord_no += 1
            for g in group:
                g["ch"] = chord_no
        group.clear()

    for n in rows:
        t = float(n["t"])
        if start is None or t - start > CHORD_GAP:
            close()
            start = t
        s, f = int(n["string"]), int(n["fret"])
        prev = last_on.get(s)
        g = {"id": str(n["id"]), "t": round(t, 4), "d": round(max(0.0, float(n.get("d") or 0)), 4), "s": s, "f": f,
             "tech": n.get("tech") or "", "req": req is None or str(n["id"]) in req, "ch": -1,
             "rep": bool(prev and prev[1] == f and t - prev[0] <= REPEAT_GAP)}
        last_on[s] = (t, f)
        group.append(g)
        out.append(g)
    close()
    for g in out:  # a chord's notes are never drawn as repeats: the shape reads as a whole
        if g["ch"] >= 0:
            g["rep"] = False
    return out


def chords(notes):
    """Each attack of two or more gems -> {t, lo, hi (strings, 1 = high e), n, req}: one bracket each."""
    by = {}
    for g in notes:
        if g["ch"] >= 0:
            c = by.setdefault(g["ch"], {"t": g["t"], "lo": g["s"], "hi": g["s"], "n": 0, "req": False})
            c["t"] = min(c["t"], g["t"])
            c["lo"], c["hi"] = min(c["lo"], g["s"]), max(c["hi"], g["s"])
            c["n"] += 1
            c["req"] = c["req"] or g["req"]
    return [by[k] for k in sorted(by)]


SHAPES = {(0, 7): "5", (0, 4, 7): "", (0, 3, 7): "m", (0, 4, 7, 10): "7", (0, 3, 7, 10): "m7", (0, 4, 7, 11): "maj7",
          (0, 2, 7): "sus2", (0, 5, 7): "sus4", (0, 3, 6): "dim", (0, 4, 8): "aug"}


def chord_name(midis):
    """An attack's chord by its pitches, the lowest as its root ("A5", "Em"); "" when it isn't one of SHAPES, so
    a name is never a guess (an inversion or a two-note third stays unnamed)."""
    if not midis or any(m is None for m in midis):
        return ""
    root = min(midis) % 12
    kind = SHAPES.get(tuple(sorted({(m - min(midis)) % 12 for m in midis})))
    return "" if kind is None else NAMES[root] + kind


def named(chs, notes, midi, bars=(), quiet_s=4.0):
    """`chords()` with what the view announces: name, fresh (another chord than the one before it, or the first
    after quiet_s), onBar (it starts a bar, where the bar's number is) and clear (seconds to the next fresh one). midi: the open strings, string 1 first."""
    by, out, last, last_t = {}, [], None, -1e9
    for g in notes:
        if g["ch"] >= 0 and 0 < g["s"] <= len(midi) and midi[g["s"] - 1] is not None:
            by.setdefault(g["ch"], []).append(midi[g["s"] - 1] + g["f"])
    for c, k in zip(chs, sorted({g["ch"] for g in notes if g["ch"] >= 0})):
        name = chord_name(by.get(k) or [])
        out.append({**c, "name": name, "fresh": bool(name) and (name != last or c["t"] - last_t > quiet_s),
                    "onBar": any(-0.05 < c["t"] - b < 0.12 for b in bars)})
        last, last_t = name, c["t"]
    nxt = 1e9
    for c in reversed(out):  # clear: how long until the next name shown, so two never meet
        c["clear"] = round(nxt - c["t"], 3)
        if c["fresh"]:
            nxt = c["t"]
    return out


def hand_spans(notes, wide=WIDE, min_s=0.0):
    """Where the fretting hand sits: runs of fretted notes that fit a box `wide` frets across (an open
    string fits any box). -> [{t0, t1, lo, hi}] in time order; t1 is the next box's start (or the
    last note's end). Each box is the position a guitarist would name ("frets 7-10")."""
    spans = []
    cur = None
    for g in notes:
        if g["f"] <= 0:
            continue
        if cur is not None and max(cur["hi"], g["f"]) - min(cur["lo"], g["f"]) <= wide:  # WIDE frets plus a one-fret stretch
            cur["lo"], cur["hi"] = min(cur["lo"], g["f"]), max(cur["hi"], g["f"])
            cur["end"] = g["t"] + g["d"]
            continue
        if cur is not None:
            spans.append(cur)
        cur = {"t0": g["t"], "lo": g["f"], "hi": g["f"], "end": g["t"] + g["d"]}
    if cur is not None:
        spans.append(cur)
    merged = []
    for s in spans:  # a box too short to name (one note out and back) folds into the one before it
        if merged and s["end"] - s["t0"] < min_s:
            merged[-1]["lo"], merged[-1]["hi"] = min(merged[-1]["lo"], s["lo"]), max(merged[-1]["hi"], s["hi"])
            merged[-1]["end"] = s["end"]
            continue
        merged.append(s)
    out = []
    for i, s in enumerate(merged):
        t1 = merged[i + 1]["t0"] if i + 1 < len(merged) else s["end"]
        out.append({"t0": round(s["t0"], 4), "t1": round(max(t1, s["t0"]), 4), "lo": s["lo"], "hi": s["hi"]})
    return out


def grid(bars, beats, a, b):
    """Bar lines {t, n (from 1)} and beat ticks (times, the bar lines left out) between a and b."""
    bars = [float(x) for x in bars or []]
    lines = [{"t": round(x, 4), "n": i + 1} for i, x in enumerate(bars) if a - 0.001 <= x <= b + 0.001]
    on_bar = set(round(x, 3) for x in bars)
    ticks = [round(float(x), 4) for x in beats or [] if a - 0.001 <= float(x) <= b + 0.001 and round(float(x), 3) not in on_bar]
    return {"bars": lines, "beats": ticks}


def bar_of(t, bars):
    """The bar (from 0) that holds time t, or 0 before the first."""
    k = 0
    for i, x in enumerate(bars or []):
        if x <= t + 0.001:
            k = i
    return k


def streaks(events):
    """(the current run of right notes, the longest) over events in time order."""
    run = best = 0
    for e in events:
        if e.get("verdict") in RIGHT:
            run += 1
            best = max(best, run)
        else:
            run = 0
    return run, best


def worst_span(costs, most=2):
    """The run of at most `most` neighbouring bars with the highest cost -> (i, j, share of all cost)."""
    total = sum(costs.values())
    if total <= 0:
        return None
    best = None
    for i in sorted(costs):
        for j in range(i, i + most):
            c = sum(costs.get(k, 0) for k in range(i, j + 1))
            if best is None or c > best[2] + 1e-9:
                best = (i, j, c)
    i, j, c = best
    while j > i and costs.get(j, 0) <= 0:
        j -= 1
    while i < j and costs.get(i, 0) <= 0:
        i += 1
    return i, j, c / total


def next_step(acc, speed, level, max_level, span, wrong_share=0.0):
    """The one thing to do next, from the pass: {kind, label, why, arg}. kinds: level-up, speed-up,
    drill, level-down, slower, again, film. arg: the practice action's argument (a loop "i-j" from 0).
    A % here is always the trainer's speed and says so: the card's one bare % is its accuracy (D106 follow-up)."""
    levels = max_level is not None and max_level > 1
    if acc >= 95 and levels and level < max_level:
        return {"kind": "level-up", "label": f"LEVEL UP · {level + 1}", "why": "clean enough to add notes", "arg": str(level + 1)}
    if acc >= 90 and (speed or SPEED_TOP) < SPEED_TOP:
        return {"kind": "speed-up", "label": "FASTER · +5 % SPEED", "why": f"clean enough at {speed} % speed", "arg": ""}
    if acc >= 90:
        return {"kind": "film", "label": "READY TO FILM", "why": "clean at full speed: FILM is bank 8", "arg": ""}
    if span is not None and span[2] >= DRILL_SHARE and acc >= 50:
        i, j = span[0], span[1]
        label = f"DRILL BAR {i + 1}" if i == j else f"DRILL BARS {i + 1}–{j + 1}"
        return {"kind": "drill", "label": label, "why": f"{max(1, round(span[2] * 10))} in 10 of what went wrong is there", "arg": f"{i}-{j}"}
    if acc < 60 and levels and level > 1:
        return {"kind": "level-down", "label": f"LEVEL DOWN · {level - 1}", "why": "fewer notes until it sits", "arg": str(level - 1)}
    if acc < 60 and (speed or SPEED_TOP) > 50:
        return {"kind": "slower", "label": "SLOWER · −5 % SPEED", "why": f"too many slips at {speed or SPEED_TOP} % speed", "arg": ""}
    return {"kind": "again", "label": "AGAIN", "why": "one more pass", "arg": ""}


def pass_result(events, bars, speed=None, level=1, max_level=None, best=None, stats=None):
    """The results card for one pass.
    events: the pass's judgements in time order (ghost notes, not required at this level, left out).
    bars: the Section's bar starts (s). speed: the trainer's % (85). level/max_level: the difficulty.
    best: this Section's best so far at this speed and level ({accuracy, ...}) or None.
    stats: the live bridge's passStats, which win for accuracy when given (J's live score).
    -> {total, hit, early, late, wrong, miss, right, accuracy, clean, best_streak, tendency, tendency_ms,
        bars: [{bar, cost, miss, wrong, early, late}] (worst first, top 3), best_before, delta, new_best,
        next: next_step(...)}"""
    events = [e for e in events or [] if e.get("verdict") in VERDICTS]
    total = len(events)
    counts = {v: sum(e["verdict"] == v for e in events) for v in VERDICTS}
    right = counts["hit"] + counts["early"] + counts["late"]
    acc = round(100 * right / total) if total else 0
    if stats and stats.get("accuracy_pct") is not None and total:
        acc = round(float(stats["accuracy_pct"]))
    _, best_streak = streaks(events)
    if stats and stats.get("best_streak") is not None:
        best_streak = max(best_streak, int(stats["best_streak"]))
    timed = [float(e["dt_ms"]) for e in events if e["verdict"] in RIGHT and e.get("dt_ms") is not None]
    mean = sum(timed) / len(timed) if timed else 0.0
    tendency = "early" if mean <= -TENDENCY_MS else "late" if mean >= TENDENCY_MS else "on time"
    per = {}
    for e in events:
        b = bar_of(float(e["t"]), bars)
        row = per.setdefault(b, {"bar": b, "cost": 0.0, "miss": 0, "wrong": 0, "early": 0, "late": 0})
        v = e["verdict"]
        if v in ("miss", "wrong"):
            row[v] += 1
            row["cost"] += 1.0
        elif v in ("early", "late"):
            row[v] += 1
            row["cost"] += 0.5
    costly = sorted((r for r in per.values() if r["cost"] > 0), key=lambda r: (-r["cost"], r["bar"]))[:3]
    span = worst_span({b: r["cost"] for b, r in per.items()})
    if len(per) < 2 or len([x for x in bars or [] if x is not None]) < 2:
        costly, span = [], None  # one bar (or no bar grid yet): drilling it is the whole pass again
    before = (best or {}).get("accuracy")
    new_best = total > 0 and (before is None or acc > before)
    return {**counts, "total": total, "right": right, "accuracy": acc,
            "clean": total > 0 and counts["miss"] == 0 and counts["wrong"] == 0,
            "best_streak": best_streak, "tendency": tendency, "tendency_ms": round(mean),
            "bars": [{**r, "cost": round(r["cost"], 1)} for r in costly],
            "best_before": before, "delta": None if before is None else acc - before, "new_best": new_best,
            "first_best": new_best and before is None,
            "speed": speed, "level": level,
            "next": next_step(acc, speed, level, max_level, span, counts["wrong"] / total if total else 0.0)}
