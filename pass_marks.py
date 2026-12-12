"""Marks on the tab and the free notes after each pass (Live Tab and Practice Coach, Phase 1; experiments D78).

Each scored pass already keeps its notes (weak_spots.pass_notes, D71): for every note the scorer
expected from the record's guitar stem, its song time, bar and beat, how far off the owner's note
was (ms, None = missed) and whether its pitch class read right. This turns one pass into:

  - a mark per expected note: hit, early, late, wrong or missed. Early and late are past
    TIME_OK_MS (25 ms: coach.CLEAN's "within 25 ms"); wrong is a hit whose pitch class read wrong,
    which is rough (a third of the owner's hits read wrong, mostly the playing but unproven: D73).
  - a mark per tab note (notes.py's transcription, a different reading of the same stem, D61): the
    mark of the scorer's note within NEAR (50 ms) of it, else none.
  - each bar's share of notes missed, early or late: the red bar over the tab (wrong is rough, so
    it's counted beside it, not in it).
  - two or three plain lines on what to fix, from those marks alone, with no AI call (the spec's
    "free feedback"): the bar with the most misses, a bar played steadily late or early, and a
    wrong note, with what the DI read and what the tab has.

Extras are never marked or mentioned: most are the detector on note endings and pick touches (D65).
"""

import bisect

TIME_OK_MS = 25.0   # a hit within this is on time (coach.CLEAN within_25ms)
NEAR = 0.05         # s: a tab note this close to the scorer's note takes its mark (notes_bridge.MARK_NEAR)
STEADY_MS = 25.0    # a bar whose hits average this late (or early) is dragged (or rushed)
STEADY_HITS = 3     # ... over at least this many hits
MARKS = ("hit", "early", "late", "wrong", "missed")
NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
WORDS = {2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine"}


def mark(ms, ok, time_ok=TIME_OK_MS):
    """One expected note's mark from its timing (ms, None = missed) and pitch reading (ok)."""
    if ms is None:
        return "missed"
    if ok is False:
        return "wrong"
    if ms < -time_ok:
        return "early"
    if ms > time_ok:
        return "late"
    return "hit"


def marks(record):
    """The mark of each expected note of one pass's notes file, in its order."""
    oks = record.get("ok") or []
    return [mark(ms, oks[k] if k < len(oks) else None) for k, ms in enumerate(record.get("ms") or [])]


def tab_marks(tab, record, near=NEAR):
    """A mark per tab note ({"t": ...}) from one pass: the mark of the nearest expected note within
    `near`, else "" (the scorer heard no note there, or the pass didn't cover it)."""
    ts = record.get("t") or []
    ms = marks(record)
    order = sorted(range(len(ts)), key=lambda k: ts[k])
    out = []
    keys = [ts[k] for k in order]
    for x in tab:
        t = float(x["t"])
        i = bisect.bisect_left(keys, t)
        best = None
        for j in (i - 1, i):
            if 0 <= j < len(keys) and abs(keys[j] - t) <= near and (best is None or abs(keys[j] - t) < abs(keys[best] - t)):
                best = j
        out.append(ms[order[best]] if best is not None else "")
    return out


def bars(record):
    """Per bar of one pass: {bar: {"notes", "bad", "missed", "early", "late", "wrong", "share"}}, share =
    bad / notes, bad = missed, early or late. Wrong isn't counted in it: on the owner's real passes a
    quarter to a third of hits read wrong (D73), which would paint every bar. Notes with no bar (no
    beat grid yet) are left out."""
    out = {}
    for b, m in zip(record.get("bar") or [], marks(record)):
        if b is None:
            continue
        r = out.setdefault(int(b), {"notes": 0, "bad": 0, **{k: 0 for k in MARKS if k != "hit"}})
        r["notes"] += 1
        if m != "hit":
            r[m] += 1
            r["bad"] += m != "wrong"
    for r in out.values():
        r["share"] = round(r["bad"] / r["notes"], 3)
    return out


def note_name(midi):
    return NAMES[int(midi) % 12]


def _count(n):
    return WORDS.get(n, str(n))


def _where(record, k):
    """"Bar 12, beat 3" (bars from 1, as the tab shows them), or the song time when there's no grid."""
    b = (record.get("bar") or [None] * (k + 1))[k]
    if b is None:
        return f"At {record['t'][k]:.1f} s"
    beat = (record.get("beat") or [None] * (k + 1))[k]
    return f"Bar {int(b) + 1}" + (f", beat {int(beat)}" if beat is not None else "")


def feedback(record, tab=None, max_lines=3, near=NEAR):
    """Two or three plain lines on one pass, from its marks only (no AI). tab: the tab's notes
    ({"t", "midi"}), to say what the tab has where a note read wrong. -> [str], most useful first."""
    ts, ms = record.get("t") or [], record.get("ms") or []
    if not ts:
        return []
    ms_marks = marks(record)
    per = bars(record)
    lines = []
    # 1. the bar with the most misses
    missy = sorted((b for b, r in per.items() if r["missed"]), key=lambda b: (-per[b]["missed"], b))
    if missy:
        b = missy[0]
        r = per[b]
        beats = [record["beat"][k] for k in range(len(ts)) if (record.get("bar") or [None] * len(ts))[k] == b
                 and ms_marks[k] == "missed" and (record.get("beat") or [None] * len(ts))[k] is not None]
        frm = f", from beat {int(min(beats))}" if beats else ""
        what = "the note" if r["notes"] == 1 else f"{_count(r['missed'])} of {r['notes']} notes"
        lines.append(f"Bar {b + 1}: you missed {what}{frm}. Loop it slower until it's all there.")
    # 2. a bar played steadily late or early (its hits' mean), the steadiest first
    steady = []
    for b in per:
        hits = [ms[k] for k in range(len(ts)) if (record.get("bar") or [None] * len(ts))[k] == b and ms[k] is not None]
        if len(hits) >= STEADY_HITS:
            mean = sum(hits) / len(hits)
            if abs(mean) >= STEADY_MS:
                steady.append((abs(mean), b, mean, len(hits)))
    if steady:
        _, b, mean, n = max(steady)
        late = mean > 0
        lines.append(f"Bar {b + 1}: {_count(n)} notes {'late' if late else 'early'}, about {round(abs(mean) / 5) * 5:.0f} ms: "
                     + ("you drag here; lean on the click." if late else "you rush here; let the click lead."))
    # 3. the first wrong note, with what the DI read and what the tab has there (rough: D73)
    played = record.get("played") or []
    for k, m in enumerate(ms_marks):
        if m != "wrong":
            continue
        got = played[k] if k < len(played) else None
        want = None
        if tab:
            near_tab = [x for x in tab if abs(float(x["t"]) - ts[k]) <= near and x.get("midi") is not None]
            if near_tab:
                want = min(near_tab, key=lambda x: abs(float(x["t"]) - ts[k]))["midi"]
        if want is None:
            want = (record.get("midi") or [None] * (k + 1))[k]
        if got is not None and want is not None and int(got) % 12 != int(want) % 12:
            lines.append(f"{_where(record, k)}: it sounded like {note_name(got)}, "
                         f"the tab has {note_name(want)} (pitch reads are rough).")
        else:
            lines.append(f"{_where(record, k)}: a wrong note, by the pitch read (rough).")
        break
    if not lines:
        hits = [m for m in ms if m is not None]
        if hits and len(hits) == len(ms):
            spread = sum(abs(m) for m in hits) / len(hits)
            lines.append(f"Every note there, {round(spread)} ms off on average. Two more like it and speed it up.")
        elif hits:
            lines.append(f"{len(hits)} of {len(ms)} notes, none of it bunched in one bar.")
    return lines[:max_lines]


def summary(record):
    """The pass's numbers for the tab's header: score, notes right, mean timing off, marks counted."""
    ms_marks = marks(record)
    hits = [m for m in record.get("ms") or [] if m is not None]
    counts = {k: ms_marks.count(k) for k in MARKS}
    n = len(ms_marks)
    return {"score": record.get("score"), "clean": record.get("clean"), "speed": record.get("speed"),
            "notes": n, "counts": counts, "right": round(counts["hit"] / n, 3) if n else None,
            "abs_ms": round(sum(abs(m) for m in hits) / len(hits), 1) if hits else None}
