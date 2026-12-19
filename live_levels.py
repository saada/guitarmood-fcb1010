"""Difficulty levels for LEARN's live mode (experiments D105): which tab notes a pass asks for.

Shared by the live judge (live_bridge: only these notes are judged) and the note highway (agent K's
view draws the others faint), so both read one pure function:

    notes_for(tab, level, grid=None) -> the tab notes level `level` asks for, in time order

Level 1 asks for the anchors only; each level adds the next layer; LEVELS (5) asks for every note.
Notes are kept or dropped by attack (a chord is one attack, notes.CHORD_GAP), never a chord split.
Each attack gets a rank, the lowest level that asks for it:

  1  anchors: a phrase's first attack (after a gap of a beat or more, or the pass's first), and an
     attack on a downbeat (within 1/8 beat of it). The hand lands where the music lands.
  2  the outline: each bar's highest and lowest note (a riff's shape, its pedal note and its peak),
     and every attack on beat 3 (the bar's other strong beat).
  3  every attack on a beat.
  4  every attack on an eighth (the off-beat "and").
  5  everything (sixteenths, grace notes, fills).

With no beat grid (the Section's isn't analysed yet) the beat is guessed from the tab itself: the
median gap between attacks, doubled until it's at least 0.3 s, and bars as four of those from the
first note. So the levels still thin a part out sensibly, only less exactly.

next_level(level, history) is the adaptive rule: two passes in a row at or above UP_PCT (the
accuracy live_judge.Judge.stats reports) move up a level; two under DOWN_PCT move down one.
"""

from bisect import bisect_left

LEVELS = 5
CHORD_GAP = 0.03          # s: notes.CHORD_GAP
ON_BEAT = 0.125           # of a beat: an attack this close to a beat is on it
PHRASE_GAP_BEATS = 1.0    # a gap this long (in beats) before an attack starts a phrase
UP_PCT, DOWN_PCT = 90.0, 60.0
STEADY = 2                # passes in a row


def _attacks(tab, gap=CHORD_GAP):
    out = []
    for x in sorted(tab, key=lambda x: (float(x["t"]), int(x.get("midi") or 0))):
        if out and float(x["t"]) - float(out[-1][0]["t"]) <= gap:
            out[-1].append(x)
        else:
            out.append([x])
    return out


def _guess_grid(times):
    """A beat grid from the attacks alone: (beats, downbeats)."""
    if len(times) < 2:
        t0 = times[0] if times else 0.0
        return [t0 + 0.5 * k for k in range(9)], [t0, t0 + 2.0]
    gaps = sorted(b - a for a, b in zip(times, times[1:]) if b - a > CHORD_GAP)
    beat = gaps[len(gaps) // 2] if gaps else 0.5
    while beat < 0.3:
        beat *= 2
    n = int((times[-1] - times[0]) / beat) + 2
    beats = [times[0] + k * beat for k in range(n + 1)]
    return beats, beats[::4]


def _beat_pos(t, beats):
    """(beat index, fraction of the way to the next beat) of song time t, or None outside the grid."""
    k = bisect_left(beats, t + 1e-9) - 1
    if k < 0:
        k = 0
        if t < beats[0] - 0.5 * ((beats[1] - beats[0]) if len(beats) > 1 else 0.5):
            return None
    span = (beats[k + 1] - beats[k]) if k + 1 < len(beats) else (beats[k] - beats[k - 1] if k else 0.5)
    return k, (t - beats[k]) / span if span > 0 else 0.0


def ranks(tab, grid=None):
    """{note id: rank 1..LEVELS} for every tab note (see the module doc)."""
    groups = _attacks(tab)
    if not groups:
        return {}
    times = [float(g[0]["t"]) for g in groups]
    beats = list((grid or {}).get("beats") or [])
    downs = list((grid or {}).get("downbeats") or [])
    if len(beats) < 2:
        beats, downs = _guess_grid(times)
    beat_len = sorted(b - a for a, b in zip(beats, beats[1:]))[len(beats) // 2 - 1] if len(beats) > 2 else 0.5
    down_set = downs

    def near_down(t):
        k = bisect_left(down_set, t)
        return any(0 <= j < len(down_set) and abs(down_set[j] - t) <= ON_BEAT * beat_len for j in (k - 1, k))

    rank = []
    for k, (t, g) in enumerate(zip(times, groups)):
        pos = _beat_pos(t, beats)
        frac = None if pos is None else pos[1]
        on = frac is not None and (frac <= ON_BEAT or frac >= 1 - ON_BEAT)
        # which beat of the bar (0-based) it's on, when it's on one
        bar_beat = None
        if on and downs:
            kb = pos[0] + (1 if frac >= 1 - ON_BEAT else 0)
            bt = beats[min(kb, len(beats) - 1)]
            d = bisect_left(downs, bt + 1e-6) - 1
            if d >= 0:
                bar_beat = sum(1 for b in beats if downs[d] - 1e-6 <= b < bt - 1e-6)
        phrase = k == 0 or t - times[k - 1] >= PHRASE_GAP_BEATS * beat_len
        if phrase or near_down(t):
            r = 1
        elif on and bar_beat == 2:
            r = 2
        elif on:
            r = 3
        elif frac is not None and abs(frac - 0.5) <= ON_BEAT:
            r = 4
        else:
            r = 5
        rank.append(r)
    # each bar's highest and lowest note: rank 2 at most
    bar_of = []
    for t in times:
        d = bisect_left(downs, t + ON_BEAT * beat_len) - 1 if downs else -1
        bar_of.append(d)
    by_bar = {}
    for k, b in enumerate(bar_of):
        by_bar.setdefault(b, []).append(k)
    for ks in by_bar.values():
        hi = max(ks, key=lambda k: (max(int(x.get("midi") or 0) for x in groups[k]), -k))
        lo = min(ks, key=lambda k: (min(int(x.get("midi") or 0) for x in groups[k]), k))
        for k in (hi, lo):
            rank[k] = min(rank[k], 2)
    out = {}
    for r, g in zip(rank, groups):
        for x in g:
            out[x.get("id")] = r
    return out


def notes_for(tab, level, grid=None):
    """The tab notes level `level` (1..LEVELS, clamped) asks for, in time order. grid: the Section's
    beat grid (practice_coach: {"beats", "downbeats"}), or None to guess one from the tab."""
    level = max(1, min(LEVELS, int(level)))
    tab = sorted(tab, key=lambda x: (float(x["t"]), int(x.get("midi") or 0)))
    if level >= LEVELS:
        return list(tab)
    r = ranks(tab, grid)
    return [x for x in tab if r.get(x.get("id"), LEVELS) <= level]


def counts(tab, grid=None):
    """How many notes each level asks for: [n at level 1, ..., n at LEVELS]."""
    r = ranks(tab, grid)
    return [sum(1 for x in tab if r.get(x.get("id"), LEVELS) <= lv) for lv in range(1, LEVELS + 1)]


def next_level(level, history, up=UP_PCT, down=DOWN_PCT, steady=STEADY):
    """The adaptive step: history is the last passes' accuracy_pct at this level, newest last."""
    last = list(history)[-steady:]
    if len(last) == steady and all(a >= up for a in last):
        return min(LEVELS, level + 1)
    if len(last) == steady and all(a < down for a in last):
        return max(1, level - 1)
    return level
