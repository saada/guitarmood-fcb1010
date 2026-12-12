"""Weak spots (experiments D71): the bars of a Section the owner keeps missing, across passes.

Each scored pass also keeps its notes (coach.py --notes): for every expected note of the record's
guitar part, its song time, bar and beat, and whether it was hit, how far off, and on the right pitch
class. They're written beside the pass's DI as <stamp>.notes.json (shorts/passes/<section>/), about
10 KB each (340 notes), so they outlive the DI (PASSES_KEPT) and history builds up.

A Section's weak spots are its recent usable passes, newest weighted most, folded per bar:
  - miss    the share of its expected notes not hit: what bars are ranked and coloured by
  - abs_ms  mean |timing error| of its hits (shown, not ranked)
  - wrong   the share of its hits on the wrong pitch class (shown as rough, not ranked)
  - trouble 1 - the bar's mean note credit, the scorer's own per-note weighting (coach.py)
D71, on the owner's 11 usable passes of In the Name of God's unison: per-bar misses repeat between
halves of the passes (Spearman 0.71-0.73, the worst bar of 4 passes in the other 4's worst three
98 % of the time), and so does the pitch reading (0.75-0.83), but a real DI's pitch reading can't be
told from the player yet (D59), and per-bar timing only repeats under the alignment it was scored
with (0.64 free, 0.42 at one pinned latency). So bars are ranked by misses. A note missed in at
least half of 4+ passes is marked; about 55-65 % of those marks recur in the next passes (D71).
Extras are never in it: on the real DI most are the detector firing on note endings and pick touches
(D65). A pass aligned a note off (pitch_ok under MIN_PITCH_OK: D63/D65) compares every note with its
neighbour, so it's left out, and said.
"""

import json
from pathlib import Path

NOTES_VERSION = 1
NOTES_KEPT = 200        # notes files kept per Section (each a few KB; the DIs are pruned at 12)
LOADED = 64             # the newest notes files read for weak spots
MIN_PITCH_OK = 0.5      # practice.HINT_PITCH: under it a pass was aligned a note off (D63: 0.11-0.27 vs 0.56-0.73)
MIN_PASSES = 4          # usable passes over a bar before it's ranked (D71: its worst bar then repeats 98 %)
RECENT = 16             # passes per note looked at, newest first
HALF_LIFE = 8.0         # passes: a pass this many back counts half
MARK_MISS = 0.5         # a note missed in at least this share of its passes is marked (D71: 55-65 % recur)
CLUSTER = 0.020         # s: one expected note's time across passes (a loop moves the stem's frames a little)
TOL_MS = 60.0           # coach.TOL
WRONG_PITCH_HIT = 0.25  # coach.WRONG_PITCH_HIT
TIMING_WEIGHT = 0.30    # coach.TIMING_WEIGHT
CLEAN_HIT, CLEAN_WITHIN = 0.93, 0.75  # coach.CLEAN, for one bar's notes in one pass
LEVELS = (0.05, 0.15, 0.30)  # miss share: solid / some / often / most (the BARS strip's four colours)
DRILL_BARS = 2          # the longest drill loop
DRILL_BACKOFF = 0.10    # never clean there: this much under the slowest speed they were played at


# ---------------------------------------------------------------- one pass's notes
def bar_of(t, bar_starts, end=None):
    """-> the bar (from 0, practice_coach.bars' numbering) holding song time t, or None outside."""
    if not bar_starts or t < bar_starts[0] - 0.05 or (end is not None and t > end + 0.05):
        return None
    k = 0
    while k + 1 < len(bar_starts) and bar_starts[k + 1] <= t:
        k += 1
    return k


def beat_of(t, beats, bar_start):
    """-> where t falls in its bar, in beats from 1 (1.5 = halfway between beats 1 and 2), or None."""
    bs = [b for b in beats or [] if b >= bar_start - 0.03]
    if len(bs) < 2 or t < bs[0] - 0.05:
        return None
    k = 0
    while k + 1 < len(bs) and bs[k + 1] <= t:
        k += 1
    span = (bs[k + 1] - bs[k]) if k + 1 < len(bs) else (bs[k] - bs[k - 1])
    return round(1 + k + max(0.0, t - bs[k]) / span, 2)


def pass_notes(result, grid=None, section=None, meta=None):
    """The notes file of one pass from coach.score(detail=True)'s result. grid: the Section's
    practice_coach grid (bars and beats), when it's known; section: the whole Section (not the loop).
    -> dict (columns, compact)."""
    import practice_coach as pc
    notes = result.get("notes") or []
    starts = pc.bars(grid, section) if grid and section else []
    end = float(section["end"]) if section else None
    out = {"v": NOTES_VERSION, **(meta or {}),
           **{k: result.get(k) for k in ("speed", "score", "clean", "pitch_ok", "latency_ms", "latency_confidence")},
           "t": [], "bar": [], "beat": [], "midi": [], "ms": [], "ok": [], "played": []}
    for n in notes:
        b = bar_of(n["t"], starts, end)
        out["t"].append(n["t"])
        out["bar"].append(b)
        out["beat"].append(beat_of(n["t"], grid.get("beats"), starts[b]) if b is not None else None)
        out["midi"].append(n.get("midi"))  # the stem's note (coach's pitch reading)
        out["ms"].append(n.get("ms"))
        out["ok"].append(n.get("ok"))
        out["played"].append(n.get("played_midi"))  # what the DI read as (rough: D73), for the per-pass notes
    return out


def notes_path(wav):
    return Path(wav).with_suffix(".notes.json")


def save(wav, record):
    """Write a pass's notes beside its DI; keep the Section's newest NOTES_KEPT. -> the path."""
    path = notes_path(wav)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(record, separators=(",", ":")))
    tmp.replace(path)
    for old in sorted(path.parent.glob("*.notes.json"))[:-NOTES_KEPT]:
        old.unlink(missing_ok=True)
    return path


_parsed = {}  # path -> (mtime, record): the panel refreshes often, the files don't change


def load(folder, recent=LOADED):
    """A Section's notes files, newest first (at most `recent`)."""
    out = []
    for f in sorted(Path(folder).glob("*.notes.json"), reverse=True)[:recent]:
        try:
            m = f.stat().st_mtime
            hit = _parsed.get(str(f))
            if hit is None or hit[0] != m:
                hit = (m, json.loads(f.read_text()))
                _parsed[str(f)] = hit
            r = hit[1]
        except (OSError, ValueError):
            continue
        if r.get("v") != NOTES_VERSION:
            continue
        out.append({**r, "pass": r.get("pass") or f.name.split(".")[0]})
    return out


def usable(r):
    """-> "" if the pass counts, else why not."""
    if not r.get("t"):
        return "no notes"
    pok = r.get("pitch_ok")
    if pok is not None and pok < MIN_PITCH_OK:
        return f"aligned a note off (pitch {round(100 * pok)} %)"
    return ""


def credit(ms, ok):
    """A note's share of the score (coach.summarize, per note): a miss 0, a hit 0.70-1.00 by
    timing, a quarter of that on the wrong pitch class."""
    if ms is None:
        return 0.0
    tight = max(0.0, 1 - abs(ms) / TOL_MS)
    return (1.0 if ok in (None, True) else WRONG_PITCH_HIT) * (1 - TIMING_WEIGHT + TIMING_WEIGHT * tight)


# ---------------------------------------------------------------- many passes
def _clusters(records):
    """One id per expected note across passes: times within CLUSTER of each other are one note."""
    times = sorted({t for r in records for t in r["t"]})
    ids, cur, last = {}, -1, None
    for t in times:
        if last is None or t - last > CLUSTER:
            cur += 1
        ids[t] = cur
        last = t
    return ids


def _bar(r, k, bar_starts, end):
    if bar_starts:
        return bar_of(r["t"][k], bar_starts, end)
    bars = r.get("bar") or []
    return bars[k] if k < len(bars) else None


def aggregate(records, bar_starts=None, end=None, beats=None, half_life=HALF_LIFE, min_passes=MIN_PASSES, recent=RECENT):
    """Fold passes (newest first, as load() gives them) into per-bar and per-note trouble. Each note
    counts its own `recent` newest passes (a bar loop drilled 20 times doesn't push the other bars'
    passes out), weighted by how far back among them. bar_starts/end: the Section's bars now
    (practice_coach.bars), else each pass's own "bar".
    -> {"passes": used, "skipped": [(pass, why)], "bars": [...], "notes": [...]}; a bar is "ready"
    with min_passes passes over it."""
    used, skipped = [], []
    for r in records:
        why = usable(r)
        (skipped.append((r.get("pass"), why)) if why else used.append(r))
    ids = _clusters(used)
    notes = {}
    seen = {}  # bar -> the passes over it
    for r in used:
        bars_here = set()
        for k, t in enumerate(r["t"]):
            n = notes.setdefault(ids[t], {"t": [], "bar": None, "w": 0.0, "miss": 0.0, "credit": 0.0, "hw": 0.0,
                                         "abs": 0.0, "wrong": 0.0, "passes": 0})
            if n["passes"] >= recent:
                continue
            w = 0.5 ** (n["passes"] / half_life) if half_life else 1.0
            ms, ok = r["ms"][k], r["ok"][k]
            b = _bar(r, k, bar_starts, end)
            bars_here.add(b)
            n["t"].append(t)
            n["bar"] = b if n["bar"] is None else n["bar"]
            n["w"] += w
            n["passes"] += 1
            n["credit"] += w * credit(ms, ok)
            if ms is None:
                n["miss"] += w
            else:
                n["hw"] += w
                n["abs"] += w * abs(ms)
                n["wrong"] += w * (1.0 if ok is False else 0.0)
        for b in bars_here - {None}:
            seen[b] = seen.get(b, 0) + 1
    out_notes = []
    for n in sorted(notes.values(), key=lambda n: min(n["t"])):
        t = sorted(n["t"])[len(n["t"]) // 2]
        out_notes.append({"t": round(t, 3), "bar": n["bar"], "passes": n["passes"],
                          "beat": beat_of(t, beats, bar_starts[n["bar"]]) if beats and bar_starts and n["bar"] is not None else None,
                          "miss": round(n["miss"] / n["w"], 3), "trouble": round(1 - n["credit"] / n["w"], 3),
                          "abs_ms": round(n["abs"] / n["hw"], 1) if n["hw"] else None,
                          "wrong": round(n["wrong"] / n["hw"], 3) if n["hw"] else None})
    bars = {}
    for n in out_notes:
        if n["bar"] is not None:
            bars.setdefault(n["bar"], []).append(n)
    out_bars = []
    for b, ns in sorted(bars.items()):
        hit_abs = [n["abs_ms"] for n in ns if n["abs_ms"] is not None]
        wrongs = [n["wrong"] for n in ns if n["wrong"] is not None]
        passes = min(seen.get(b, 0), recent)
        out_bars.append({"bar": b, "notes": len(ns), "passes": passes, "ready": passes >= min_passes,
                         "miss": round(sum(n["miss"] for n in ns) / len(ns), 3),
                         "abs_ms": round(sum(hit_abs) / len(hit_abs), 1) if hit_abs else None,
                         "wrong": round(sum(wrongs) / len(wrongs), 3) if wrongs else None,
                         "trouble": round(sum(n["trouble"] for n in ns) / len(ns), 3)})
    return {"passes": len(used), "skipped": skipped, "bars": out_bars, "notes": out_notes}


def ranked(agg, k=3, key="miss"):
    """The k worst ready bars, worst first (ties: the scorer's trouble). Bars missing nothing aren't weak."""
    return sorted((b for b in agg["bars"] if b["ready"] and b[key] > 0), key=lambda b: (-b[key], -b["trouble"]))[:k]


def level(miss):
    """0-3: solid, some, often, most (LEVELS)."""
    return sum(miss >= x for x in LEVELS)


def bar_clean(r, bars, bar_starts=None, end=None):
    """Did these bars come out clean in pass r (coach.CLEAN on their notes alone)? None if not in it."""
    sel = [k for k in range(len(r["t"])) if _bar(r, k, bar_starts, end) in bars]
    if not sel:
        return None
    hits = [r["ms"][k] for k in sel if r["ms"][k] is not None]
    return bool(hits) and len(hits) >= CLEAN_HIT * len(sel) and sum(abs(m) <= 25 for m in hits) >= CLEAN_WITHIN * len(hits)


def drill(records, agg, bar_starts=None, end=None, n_bars=DRILL_BARS, clamp=lambda x: round(min(1.0, max(0.5, x)), 2),
          start=0.5):
    """What DRILL WEAK SPOTS loops, and how fast. The worst ready bar, and the bar beside it if that
    one is in the worst three too (at most n_bars). The speed: the fastest these bars came out clean
    at in a usable pass (coach's clean rule on their notes), else DRILL_BACKOFF under the slowest
    they were played at. -> {"loop": [i, j], "speed": x, "bars": [...], "clean_at": x or None,
    "played_at": slowest or None} or None (no ready bars yet)."""
    top = ranked(agg, 3)
    if not top:
        return None
    worst = top[0]["bar"]
    others = {b["bar"] for b in top[1:]}
    lo = hi = worst
    for nb in (worst + 1, worst - 1):
        if hi - lo + 1 < n_bars and nb in others:
            lo, hi = min(lo, nb), max(hi, nb)
    span = list(range(lo, hi + 1))
    clean, played = [], []
    for r in records:
        if usable(r) or r.get("speed") is None:
            continue
        c = bar_clean(r, span, bar_starts, end)
        if c is None:
            continue
        played.append(float(r["speed"]))
        if c:
            clean.append(float(r["speed"]))
    if clean:
        speed = clamp(max(clean))
    elif played:
        speed = clamp(min(played) - DRILL_BACKOFF)
    else:
        speed = start
    return {"loop": [lo, hi], "speed": speed, "bars": span, "clean_at": max(clean) if clean else None,
            "played_at": min(played) if played else None}


def status(folder, bar_starts=None, end=None, beats=None, **drill_kw):
    """What the SHORTS panel, the NOTES view and the phone show: each bar's misses (and its timing
    and rough pitch), the worst few, the notes to mark, and the drill it would start. Plain values."""
    recs = load(folder)
    agg = aggregate(recs, bar_starts, end, beats)
    top = ranked(agg, 3)
    marks = [{"t": n["t"], "bar": n["bar"], "beat": n["beat"], "miss": n["miss"]}
             for n in agg["notes"] if n["passes"] >= MIN_PASSES and n["miss"] >= MARK_MISS]
    most = max((b["passes"] for b in agg["bars"]), default=0)
    return {"passes": agg["passes"], "need": max(0, MIN_PASSES - most), "min_passes": MIN_PASSES,
            "skipped": [{"pass": p, "why": w} for p, w in agg["skipped"]], "levels": list(LEVELS),
            "bars": [{**{k: b[k] for k in ("bar", "miss", "abs_ms", "wrong", "passes", "ready")}, "level": level(b["miss"])}
                     for b in agg["bars"]],
            "top": [b["bar"] for b in top], "marks": marks, "drill": drill(recs, agg, bar_starts, end, **drill_kw)}
