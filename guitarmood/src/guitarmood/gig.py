"""GIG (experiments D110): play a whole song start to finish, for fun, and get a big score at the end.

The record plays from its first second to its last (its Backing, the guitar taken out, when STUDIO
has made one) at the chosen speed, the note highway runs over the whole song's tab, and every note the
live judge (D108, `live.noteJudged`) calls scores points. Nothing here judges a note: the verdicts are
the judge's, the points and the multiplier are the game's.

  points   on time (hit) 100, early or late 50, a wrong note 0, a missed one 0
  ×        the run of right notes (hit, early or late, as the judge counts its streak): ×2 from the
           10th in a row, ×3 from the 25th, ×4 from the 50th. A wrong or missed note starts it again.
           A note scores its points times the multiplier it reached (the 10th right note is the first ×2).
  stars    from the accuracy (right ÷ judged, the judge's accuracy_pct): ★★★★★ 95 % or more, ★★★★ 85,
           ★★★ 70, ★★ 50, ★ under 50 (a song played to the end always earns one).
  no fail  a bad bar never ends the run: the song plays on to its end.

Difficulty is live_levels' level (1 anchors .. 5 every note), chosen before the run and fixed during it;
speed is the record's (100 % by default). A record is kept per song × level × speed × tab source in
GuitarMood's config dir (records.json, like progress.py's files: plain JSON, written atomically). An AUTO
tab (basic-pitch's guess, D61) is judged on timing only (D108): its records are kept apart and labelled.

Pure: songs(), song_view() and the records read files; nothing here touches Qt. gig_bridge.py is the
`gig` context property; qml/GigView.qml the mode's page.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path

POINTS = {"hit": 100, "early": 50, "late": 50, "wrong": 0, "miss": 0}
RIGHT = ("hit", "early", "late")
VERDICTS = ("hit", "early", "late", "wrong", "miss")
MULTIPLIER = ((50, 4), (25, 3), (10, 2))   # (a run of right notes this long, the ×), biggest first
STARS = ((95, 5), (85, 4), (70, 3), (50, 2))  # (accuracy % at least, stars); under the last: 1
SPEED_MIN, SPEED_TOP, SPEED_STEP = 50, 120, 5  # by hand, also while a song plays (D116)
SPEEDS = (100, 90, 80, 70, 60, 50)
LEVELS = 5
LEVEL_NAMES = {1: "ANCHORS", 2: "OUTLINE", 3: "ON THE BEAT", 4: "EIGHTHS", 5: "EVERY NOTE"}  # live_levels' layers
LEVEL_WORDS = {1: "a phrase's first note and the downbeats", 2: "each bar's highest and lowest note, and beat 3",
               3: "every note on a beat", 4: "every note on an eighth", 5: "every note"}
COUNT_IN = 4        # beats counted before the record starts
TAIL_S = 2.0        # the record plays on this long after the last note (every note's window closes)
HARD_BARS = 4       # the hardest stretch: up to this many bars in a row
RUNS_KEPT = 200     # the last runs kept beside the records (newest last)
DEFAULT_BEAT = 0.5  # s, a count-in's beat when the song gives none
SOUND_STREAK = "gig-streak"  # one short sound per multiplier step and per 50 after that (never per note)
SOUND_RECORD = "gig-record"  # a beaten record, on the end screen
SOUND_COUNT = "gig-count"    # the count-in: COUNT_IN clicks, made at the song's tempo (count_in_file)

# The pedal (D100's bank 9, LEARN's, while GIG is on screen or a song plays): the router's table names the
# switch by LEARN's action (practice.SWITCHES), and GIG answers it with its own job in the phase it's in.
# No flash, no new bank: banks 0-7 stay presets, 8 FILM, 9 LEARN (rig.verify() still holds).
SW_OF_ACTION = {"play": 1, "slower": 2, "faster": 3, "drill-cycle": 4, "next": 5}
SWITCHES = {
    "list": {1: "start", 2: "easier", 3: "harder", 4: "speed", 5: "next-song"},
    "countin": {1: "pause", 4: "restart", 5: "quit"},
    "playing": {1: "pause", 4: "restart", 5: "quit"},
    "paused": {1: "resume", 4: "restart", 5: "quit"},
    "done": {1: "again", 2: "easier", 3: "harder", 4: "practise", 5: "next-song"},
}
JOB_WORDS = {  # (on the switch, under it)
    "start": ("▶ GIG", "play the whole song"), "easier": ("EASIER", "fewer notes"), "harder": ("HARDER", "more notes"),
    "speed": ("SPEED", "the record's speed"), "next-song": ("NEXT SONG", "the next song"),
    "pause": ("PAUSE", "the song waits"), "resume": ("▶ RESUME", "play on"), "restart": ("RESTART", "from the top"),
    "quit": ("QUIT", "back to the songs"), "again": ("▶ AGAIN", "the same song again"),
    "practise": ("PRACTICE", "the hardest bars, in LEARN"),
}


# ---------------------------------------------------------------- scoring
def multiplier(streak):
    """The × a run of `streak` right notes has reached."""
    for at, m in MULTIPLIER:
        if streak >= at:
            return m
    return 1


def next_step(streak):
    """(the streak that steps the × up next, that ×), or (None, None) at the top."""
    for at, m in reversed(MULTIPLIER):
        if streak < at:
            return at, m
    return None, None


def milestone(streak):
    """A streak that gets the one short sound: each × step (10, 25, 50), then every 50."""
    return streak in {at for at, _ in MULTIPLIER} or (streak > 50 and streak % 50 == 0)


def max_score(n):
    """The score of n notes all on time (the multiplier climbing as it does)."""
    return sum(POINTS["hit"] * multiplier(k) for k in range(1, int(n) + 1))


def stars(accuracy, judged=1):
    """1-5 stars from the accuracy (right ÷ judged, %); 0 when nothing was judged."""
    if not judged:
        return 0
    for at, s in STARS:
        if accuracy >= at:
            return s
    return 1


def star_text(n):
    return "★" * int(n) + "☆" * (5 - int(n))


def group(n):
    """12340 -> "12,340" (the score, the same in QML: GigView's group())."""
    return f"{int(round(n)):,}"


class Tally:
    """One run's points, from the judge's verdicts in the order they came."""

    def __init__(self):
        self.score = 0
        self.streak = 0
        self.best_streak = 0
        self.mult = 1
        self.counts = {v: 0 for v in VERDICTS}
        self.events = []  # {id, t, verdict}: the hardest stretch is read from these

    def add(self, e):
        """A noteJudged event -> {points, mult, stepped (the × went up), milestone (a streak that gets a
        sound, or None), streak}; None for anything that isn't a verdict."""
        v = (e or {}).get("verdict")
        if v not in POINTS:
            return None
        right = v in RIGHT
        self.streak = self.streak + 1 if right else 0
        self.best_streak = max(self.best_streak, self.streak)
        m = multiplier(self.streak)
        stepped = m > self.mult
        self.mult = m
        pts = POINTS[v] * m
        self.score += pts
        self.counts[v] += 1
        self.events.append({"id": str(e.get("id", "")), "t": float(e.get("t") or 0.0), "verdict": v})
        return {"points": pts, "mult": m, "stepped": stepped, "streak": self.streak,
                "milestone": self.streak if right and milestone(self.streak) else None}

    @property
    def judged(self):
        return sum(self.counts.values())

    @property
    def accuracy(self):
        n = self.judged
        return 100.0 * sum(self.counts[v] for v in RIGHT) / n if n else 0.0

    def live(self):
        """The heads-up row's numbers: {score, scoreText, mult, streak, nextAt, nextMult, toNext, judged}."""
        at, m = next_step(self.streak)
        return {"score": self.score, "scoreText": group(self.score), "mult": self.mult, "streak": self.streak,
                "bestStreak": self.best_streak, "nextAt": at or 0, "nextMult": m or 0,
                "toNext": (at - self.streak) if at else 0, "judged": self.judged}


def score_events(events):
    """A whole list of noteJudged events, in the order they were sent -> its Tally (tests, the notebook's replays)."""
    t = Tally()
    for e in events:
        t.add(e)
    return t


# ---------------------------------------------------------------- the hardest stretch
def bar_index(t, bars):
    """The bar (from 0) that holds time t, or 0 before the first."""
    k = 0
    for i, x in enumerate(bars or []):
        if x <= t + 0.001:
            k = i
        else:
            break
    return k


def hardest(events, bars, width=HARD_BARS, end=None):
    """The stretch of up to `width` bars in a row that cost the most (a miss or a wrong note 1, early or
    late 0.5). -> {i, j (bars from 0), first, last (from 1), t0, t1, cost, slips, share} or None (a clean run,
    or no bars)."""
    bars = [float(x) for x in bars or []]
    if len(bars) < 2:
        return None
    cost, slips = {}, {}
    for e in events:
        v = e.get("verdict")
        c = 1.0 if v in ("miss", "wrong") else 0.5 if v in ("early", "late") else 0.0
        if c:
            b = bar_index(float(e.get("t") or 0.0), bars)
            cost[b] = cost.get(b, 0.0) + c
            slips[b] = slips.get(b, 0) + 1
    total = sum(cost.values())
    if total <= 0:
        return None
    best = None
    for i in sorted(cost):
        for j in range(i, min(i + width, len(bars))):
            c = sum(cost.get(k, 0.0) for k in range(i, j + 1))
            # the most cost; at equal cost the shorter stretch, then the earlier one
            if best is None or c > best[2] + 1e-9:
                best = (i, j, c)
    i, j, c = best
    while j > i and cost.get(j, 0.0) <= 0:
        j -= 1
    t1 = bars[j + 1] if j + 1 < len(bars) else (end if end is not None else bars[j] + (bars[j] - bars[j - 1]))
    return {"i": i, "j": j, "first": i + 1, "last": j + 1, "t0": round(bars[i], 3), "t1": round(float(t1), 3),
            "cost": round(c, 1), "slips": sum(slips.get(k, 0) for k in range(i, j + 1)), "share": round(c / total, 3)}


def bars_words(h):
    if not h:
        return ""
    return f"BAR {h['first']}" if h["first"] == h["last"] else f"BARS {h['first']}–{h['last']}"


# ---------------------------------------------------------------- the end screen
def end_result(tally, stats=None, before=None, song=None, level=1, speed=100, source="auto", bars=None, end=None,
               notes=None, partial=False):
    """The end screen's numbers. stats: the judge's passEnded (its counts and accuracy win: the judge is the
    truth); before: the record at this song × level × speed × source ({score, stars, ...}) or None.
    -> {score, scoreText, stars, accuracy, judged, notes, counts, bestStreak, maxScore, newRecord, firstRecord,
        recordBefore, hardest, song, title, artist, level, levelName, speed, source, guessed, partial}."""
    stats = dict(stats or {})
    counts = dict(tally.counts)
    if all(stats.get(v) is not None for v in VERDICTS):
        counts = {v: int(stats[v]) for v in VERDICTS}
    judged = sum(counts.values())
    acc = float(stats["accuracy_pct"]) if stats.get("accuracy_pct") is not None and judged else \
        (100.0 * sum(counts[v] for v in RIGHT) / judged if judged else 0.0)
    best_streak = max(tally.best_streak, int(stats.get("best_streak") or 0))
    st = stars(acc, judged)
    prev = (before or {}).get("score")
    finished = judged > 0 and not partial
    song = dict(song or {})
    return {"score": tally.score, "scoreText": group(tally.score), "stars": st, "starText": star_text(st),
            "accuracy": round(acc), "accuracyExact": round(acc, 1), "judged": judged,
            "notes": int(notes if notes is not None else stats.get("notes") or judged), "counts": counts,
            "bestStreak": best_streak, "maxScore": max_score(notes if notes is not None else judged),
            "newRecord": finished and prev is not None and tally.score > prev,
            "firstRecord": finished and prev is None,
            "recordBefore": prev, "recordBeforeText": group(prev) if prev is not None else "",
            "hardest": hardest(tally.events, bars, end=end), "song": song.get("id", ""), "title": song.get("title", ""),
            "artist": song.get("artist", ""), "level": int(level), "levelName": LEVEL_NAMES.get(int(level), ""),
            "speed": int(speed), "source": source, "guessed": source != "file", "partial": bool(partial)}


def end_lines(r):
    """The end screen's words, in its order (GigEnd.qml shows the same; tests read these)."""
    c = r.get("counts") or {}
    lines = [r.get("scoreText", "0"), r.get("starText", star_text(0))]
    if r.get("newRecord"):
        lines.append(f"NEW RECORD · WAS {r['recordBeforeText']}")
    elif r.get("firstRecord"):
        lines.append("FIRST RECORD AT THIS LEVEL AND SPEED")
    elif r.get("recordBefore") is not None:
        lines.append(f"RECORD {r['recordBeforeText']}")
    lines.append(f"ACCURACY {r.get('accuracy', 0)} %")
    lines.append(f"BEST STREAK {r.get('bestStreak', 0)}")
    lines.append(" · ".join(f"{w} {c.get(v, 0)}" for v, w in (("hit", "HIT"), ("early", "EARLY"), ("late", "LATE"),
                                                               ("wrong", "WRONG"), ("miss", "MISSED"))))
    h = r.get("hardest")
    lines.append(f"HARDEST STRETCH {bars_words(h)} · {h['slips']} SLIPS" if h else "NO SLIPS TO PRACTICE: A CLEAN GIG")
    lines.append(context_line(r))
    if r.get("guessed"):
        lines.append("AUTO TAB · GUESSED: JUDGED ON TIMING ONLY, ITS RECORDS KEPT APART")
    if r.get("partial"):
        lines.append("STOPPED BEFORE THE END: NOT A RECORD")
    return lines


def context_line(r):
    """'LEVEL 3 · ON THE BEAT · AT 90 % SPEED · REAL TAB' (a % on the end screen always says SPEED but the accuracy)."""
    return " · ".join(x for x in (f"LEVEL {r.get('level', 1)}", r.get("levelName", ""), f"AT {r.get('speed', 100)} % SPEED",
                                  "AUTO TAB" if r.get("guessed") else "REAL TAB") if x)


# ---------------------------------------------------------------- records (GuitarMood's config dir)
def gig_dir():
    """~/.config/guitarmood/gig (GUITARMOOD_GIG moves it: tests, the layout audit)."""
    return Path(os.environ.get("GUITARMOOD_GIG") or "~/.config/guitarmood/gig").expanduser()


def record_key(song, level, speed, source):
    """song × level × speed × tab source: an AUTO tab's records never mix with a real tab's."""
    return f"{song}|L{int(level)}|{int(speed)}|{'file' if source == 'file' else 'auto'}"


class Records:
    """records.json: {"version": 1, "records": {key: {score, stars, accuracy, best_streak, counts, t}}, "runs": [...]}."""

    def __init__(self, path=None):
        self.path = Path(path) if path else gig_dir() / "records.json"
        self.data = self._read()

    def _read(self):
        try:
            d = json.loads(self.path.read_text())
            if isinstance(d, dict):
                d.setdefault("records", {})
                d.setdefault("runs", [])
                return d
        except (OSError, ValueError):
            pass
        return {"version": 1, "records": {}, "runs": []}

    def _write(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, indent=1))
            tmp.replace(self.path)
        except OSError:
            pass  # a record not kept is no reason to stop the game

    def get(self, song, level, speed, source):
        return self.data["records"].get(record_key(song, level, speed, source))

    def for_song(self, song, speed, source):
        """{level: record} for a song at a speed and tab source (the card's row of stars)."""
        out = {}
        for lv in range(1, LEVELS + 1):
            r = self.get(song, lv, speed, source)
            if r:
                out[lv] = r
        return out

    def offer(self, result, when=None):
        """A finished run: kept as the record when it beats the one there (or is the first). Every run joins
        the runs list. -> (new record, the record before or None)."""
        key = record_key(result["song"], result["level"], result["speed"], result["source"])
        before = self.data["records"].get(key)
        stamp = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(when or time.time()))
        run = {"key": key, "t": stamp, "score": result["score"], "stars": result["stars"], "accuracy": result["accuracy"],
               "partial": bool(result.get("partial"))}
        self.data["runs"] = (self.data["runs"] + [run])[-RUNS_KEPT:]
        new = not result.get("partial") and result.get("judged", 0) > 0 and (before is None or result["score"] > before.get("score", 0))
        if new:
            self.data["records"][key] = {"score": result["score"], "stars": result["stars"], "accuracy": result["accuracy"],
                                         "best_streak": result["bestStreak"], "counts": result["counts"], "t": stamp}
        self._write()
        return new, before


# ---------------------------------------------------------------- the songs
def _repo():
    from .board import qr  # noqa: F401 - puts the rig repo on sys.path
    import notes
    import practice
    import studio
    import tabs
    return notes, practice, studio, tabs


def _clean_artist(a):
    a = str(a or "").strip()
    return a[:-8] if a.endswith(" - Topic") else a


def _cover(record, row):
    """The song's picture (a file URI, or ""): the one in its own file when it's been read out already (PIPELINE does),
    else its preset's album when that's by the same artist. Nothing is fetched or extracted here."""
    from . import covers
    try:
        if hit := covers.song_cover(record):
            return hit.as_uri()
        preset = (row or {}).get("preset") or ""
        same = str((covers.albums().get(preset) or {}).get("artist", "")).lower() == str((row or {}).get("artist") or "-").lower()
        return covers.uri_for(preset) if same else ""
    except Exception:  # noqa: BLE001 - a drawn poster instead
        return ""


def songs(records=None, speed=100):
    """The songs GIG can play: every song in STUDIO with stems (a tab, its AUTO guess, or the guitar stem
    to make one from), named from rigs/songs.csv when it's there (else the file's tags), by title.
    -> [{id, title, artist, inCsv, tuning, pitchSt, tab ("file" | "auto" | "none"), tabWords, seconds, backing, preset, cover,
         sections, best: {level: {score, stars}} at `speed` and the song's tab source}]."""
    notes, practice, studio, tabs = _repo()
    rec_dir = studio.RECORDS
    if not rec_dir.is_dir():
        return []
    out = []
    for f in sorted(rec_dir.iterdir()):
        if not f.is_file() or f.suffix.lower() not in studio.AUDIO:
            continue
        sid = f.stem
        d = studio.stems_dir(sid)
        if not d.is_dir():
            continue
        has_tab = (d / "tab.json").is_file() and tabs.load(sid) is not None
        has_auto = (d / "notes.json").is_file()
        if not (has_tab or has_auto or (d / "guitar.flac").is_file()):
            continue
        row = tabs._songs_row(sid)
        try:
            m = studio.meta(f)
        except Exception:  # noqa: BLE001 - a card with its file name
            m = {"title": sid, "artist": "", "duration": 0}
        try:
            tun = tabs.song_tuning(sid)
        except Exception:  # noqa: BLE001
            tun = {"name": "", "source": "assumed"}
        plan = (tabs.as_recorded(tun["strings"]) or {}) if tun.get("strings") and tun.get("source") != "assumed" else {}
        source = "file" if has_tab else "auto" if has_auto else "none"
        backing = studio.backing_path(sid, "guitar").is_file()
        card = {"id": sid, "title": (row or {}).get("song") or m.get("title") or sid,
                "artist": (row or {}).get("artist") or _clean_artist(m.get("artist")), "inCsv": row is not None,
                "tuning": tun.get("name", ""), "tuningSource": tun.get("source", ""), "tab": source,
                # the pitch shift that puts a standard-tuned guitar in the record's tuning (None: unknown, or no one shift does)
                "pitchSt": plan.get("shift") if plan and not plan.get("retune") else None,
                "tabWords": {"file": "REAL TAB", "auto": "AUTO · GUESSED", "none": "NO TAB YET"}[source],
                "seconds": round(float(m.get("duration") or 0)), "backing": backing,
                "preset": (row or {}).get("preset", ""), "cover": _cover(f, row)}
        if records is not None:
            card["best"] = {str(lv): {"score": r["score"], "scoreText": group(r["score"]), "stars": r["stars"]}
                            for lv, r in records.for_song(sid, speed, source).items()}
        out.append(card)
    return sorted(out, key=lambda c: c["title"].lower())


def song_sound(song_id):
    """The song's sound for a whole run (D100's Section sound): its first library Section's preset and pitch
    shift, else the song's suggested preset. -> {"sound": {...}?, "pitch_st": int?}."""
    notes, practice, studio, tabs = _repo()
    try:
        for s in studio.sections_of(song_id):
            snd = practice.section_sound(s)
            if snd.get("sound") or snd.get("pitch_st") is not None:
                return snd
    except Exception:  # noqa: BLE001 - the suggestion, then
        pass
    try:
        sug = studio.suggest_sound(song_id)
    except Exception:  # noqa: BLE001
        sug = None
    snd = studio.section_sound(sug) if sug else None
    return {"sound": snd} if snd else {}


def _song_grid(song_id):
    """The record's beats and bar starts from STUDIO's whole-song grid (D68): (beats, downbeats) or ([], [])."""
    try:
        from .board import qr  # noqa: F401
        import studio_analysis
        g = studio_analysis.cached_song_grid(song_id)
    except Exception:  # noqa: BLE001 - librosa missing, or no grid yet
        g = None
    beats = [float(b[0] if isinstance(b, (list, tuple)) else b) for b in (g or {}).get("beats") or []]
    if len(beats) < 8:
        return [], []
    lines = [float(x) for x in (g or {}).get("bars") or []]
    # the bar lines STUDIO draws are sparse (only where the kick is clear, D68): a bar is every 4th beat, in the
    # phase most of those lines agree with
    best, phase = -1, 0
    for p in range(4):
        downs = beats[p::4]
        hits = sum(1 for x in lines if min((abs(x - d) for d in downs), default=9) <= 0.06)
        if hits > best:
            best, phase = hits, p
    return beats, beats[phase::4]


def song_view(song_id, speed=1.0, shift=None):
    """The whole song as the note highway draws it (highway_bridge.load_current's shape) and as the live judge
    hears it: -> {id, name, title, artist, from, to, first_note, bars, beats, loop, loop_bars, speed, tab, tuning,
    source, status, section (the whole song as a Section: cue 0, its end the last note + TAIL_S), grid (the beats
    and downbeats both the highway and the judge pick the level's notes by), record, backing, seconds}.
    shift: the rig's pitch shift now (semitones; None: unknown). A guessed tab's frets fit it (D115), over NOTES'
    own choice. A real tab stays on the record's strings and frets whatever TUNING says, unless NOTES says "mine";
    GIG offers the pitch it needs."""
    notes, practice, studio, tabs = _repo()
    from .notes_bridge import default_part
    import live_levels
    rec = studio.record_path(song_id)
    try:
        m = studio.meta(rec)
    except Exception:  # noqa: BLE001
        m = {"title": song_id, "artist": "", "duration": 0}
    row = tabs._songs_row(song_id)
    title = (row or {}).get("song") or m.get("title") or song_id
    dur = float(m.get("duration") or 0)
    section = {"name": title, "record": str(rec), "cue": 0.0, "first_note": 0.0, "end": max(dur, 1.0), "song_id": song_id}
    section.update({k: v for k, v in song_sound(song_id).items() if k == "pitch_st"})
    try:
        plan = tabs.as_recorded(tabs.song_tuning(song_id)["strings"]) or {}
        fit = notes.fitting_mode(plan, section.get("pitch_st", shift))
        if fit and tabs.load(song_id) is None:  # a real tab keeps its shapes (or NOTES' choice): TUNING follows it (D124)
            section["tab_mode"] = fit
        sn = notes.section_notes(section, lead=0.0, part=default_part(section))
    except Exception:  # noqa: BLE001 - said on the card
        sn = None
    tab = [x for x in (sn or {}).get("notes") or [] if x.get("string") and x.get("fret", -1) is not None and x.get("fret", -1) >= 0]
    status = "" if tab else "No tab yet: GIG transcribes the guitar stem first (a few minutes)"
    last = max((float(x["t"]) + float(x.get("d") or 0)) for x in tab) if tab else 0.0
    end = min(dur, last + TAIL_S) if dur > last + 0.5 else last + TAIL_S
    section["end"] = round(max(end, 1.0), 3)
    beats, downs = [], []
    score = (sn or {}).get("score")
    if score and score.get("bars"):  # a real tab: its own bars, each split into its time signature's beats
        for bar in score["bars"]:
            t0, t1 = float(bar["t0"]), float(bar["t1"])
            n = int((bar.get("ts") or [4, 4])[0]) or 4
            downs.append(round(t0, 4))
            beats += [round(t0 + k * (t1 - t0) / n, 4) for k in range(n)]
    else:
        beats, downs = _song_grid(song_id)
    if len(beats) < 2 and tab:  # no grid: the beat guessed from the tab (live_levels' own guess)
        times = sorted({round(float(x["t"]), 4) for x in tab})
        beats, downs = live_levels._guess_grid(times)
    beats = [b for b in beats if b <= section["end"] + 0.001]
    downs = [b for b in downs if b <= section["end"] + 0.001]
    shown = (sn or {}).get("shown")
    tun = None
    if shown:
        tun = [int(x) for x in reversed(shown)]
        off = int((sn or {}).get("first") or 1) - 1
        if off:
            tab = [dict(x, string=int(x["string"]) - off) for x in tab]
    backing = studio.backing_path(song_id, "guitar")
    return {"id": f"gig:{song_id}", "song": song_id, "name": title, "title": title,
            "artist": (row or {}).get("artist") or _clean_artist(m.get("artist")), "from": 0.0, "to": section["end"],
            "first_note": float(tab[0]["t"]) if tab else 0.0, "bars": downs, "beats": beats, "loop": None, "loop_bars": None,
            "speed": float(speed), "tab": tab, "tuning": tun, "source": (sn or {}).get("source") or "", "status": status,
            "section": section, "grid": {"beats": beats, "downbeats": downs, "steady": True, "first_note": 0.0},
            "record": str(rec), "backing": str(backing) if backing.is_file() else "", "seconds": dur,
            "mode": (sn or {}).get("mode", "")}


def beat_period(view):
    """The count-in's beat: the median beat near the first note (the part the owner comes in on)."""
    beats = view.get("beats") or []
    first = float(view.get("first_note") or 0.0)
    near = [b for b in beats if b >= first - 0.12][:9] or beats[:9]
    gaps = sorted(b - a for a, b in zip(near, near[1:]) if b > a)
    p = gaps[len(gaps) // 2] if gaps else DEFAULT_BEAT
    return max(0.3, min(1.2, p))


def count_in_file(period, out_dir, n=COUNT_IN, sr=48000, sound="wood", level_db=0.0):
    """The count-in as one file: n of the metronome's own hits `period` s apart, "one" the higher (D116), so its
    beats keep time with each other whatever a player's start-up takes. -> the FLAC's name (no suffix) in out_dir."""
    from .board import qr  # noqa: F401 - the rig repo on sys.path
    import metronome
    import numpy as np
    out_dir = Path(out_dir)
    name = f"{SOUND_COUNT}-{sound}-{level_db:g}-{int(round(period * 1000))}"
    path = out_dir / f"{name}.flac"
    if path.is_file():
        return name
    out_dir.mkdir(parents=True, exist_ok=True)
    beats = [k * period for k in range(n)]
    y = metronome.render(beats, beats[:1], period * (n - 1) - 0.6, sr, sound) / 32767 * 10 ** (level_db / 20)
    _flac(y, path, sr, 20 * float(np.log10(np.abs(y).max())))
    return name


def _flac(y, path, sr, level_dbfs):
    import numpy as np
    peak = float(np.max(np.abs(y))) or 1.0
    y = (y / peak * 10 ** (level_dbfs / 20) * 32767).astype(np.int16)
    tmp = path.with_suffix(".tmp.flac")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "s16le", "-ar", str(sr), "-ac", "1", "-i", "-",
                    "-c:a", "flac", str(tmp)], input=y.tobytes(), check=True, timeout=30)
    tmp.replace(path)


def render_sounds(out_dir, sr=22050, level_dbfs=-20.0):
    """sounds/cues/gig-streak.flac and gig-record.flac, synthesised here (no samples, nothing downloaded):
    a streak step is a quick rising pair of plucked tones (0.32 s); a record is a short rising four-note
    arpeggio with a shimmer (0.9 s). Both peak at cues.LEVEL_DBFS, as every cue does. -> the names made."""
    import numpy as np
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    def pluck(f, dur, decay):
        t = np.arange(int(dur * sr)) / sr
        env = np.exp(-t / decay) * np.minimum(1.0, t / 0.004)
        return env * (np.sin(2 * np.pi * f * t) + 0.35 * np.sin(4 * np.pi * f * t) + 0.12 * np.sin(6 * np.pi * f * t))

    def place(y, x, at):
        i = int(at * sr)
        y[i:i + len(x)] += x[:max(0, len(y) - i)]

    streak = np.zeros(int(0.32 * sr))
    place(streak, pluck(880.0, 0.2, 0.05), 0.0)       # A5
    place(streak, pluck(1318.5, 0.22, 0.07), 0.08)    # E6: up a fifth
    _flac(streak.astype(np.float32), out_dir / f"{SOUND_STREAK}.flac", sr, level_dbfs)
    record = np.zeros(int(0.9 * sr))
    for k, f in enumerate((523.25, 659.25, 783.99, 1046.5)):  # C5 E5 G5 C6
        place(record, pluck(f, 0.6 if k == 3 else 0.3, 0.18 if k == 3 else 0.08), 0.09 * k)
    t = np.arange(len(record)) / sr
    record += 0.15 * np.sin(2 * np.pi * 2093.0 * t) * np.exp(-np.maximum(0, t - 0.27) / 0.2) * (t >= 0.27)
    _flac(record.astype(np.float32), out_dir / f"{SOUND_RECORD}.flac", sr, level_dbfs)
    return [SOUND_STREAK, SOUND_RECORD]


# ---------------------------------------------------------------- the pedal
def job_of(phase, action):
    """LEARN's router action (practice.SWITCHES) in a GIG phase -> GIG's job, or "" (that switch rests then)."""
    sw = SW_OF_ACTION.get(action)
    return SWITCHES.get(phase, {}).get(sw, "") if sw else ""


def job_words(job, ctx=None):
    """(the switch's label, what it does) for a GIG job, with the game's state (state.py's foot strip)."""
    ctx = ctx or {}
    if job == "speed":
        return f"SPEED {ctx.get('next_speed', 90)} %", f"now {ctx.get('speed', 100)} %, press for {ctx.get('next_speed', 90)} %"
    if job in ("easier", "harder"):
        lv = int(ctx.get("level") or 3)
        to = max(1, lv - 1) if job == "easier" else min(LEVELS, lv + 1)
        return JOB_WORDS[job][0], f"level {lv} → {to}" if to != lv else f"level {lv} (the {'lowest' if job == 'easier' else 'top'})"
    return JOB_WORDS.get(job, (job.upper(), ""))


def next_speed(speed):
    """SW4's speed cycle on the song list: 100 → 90 → … → 50 → 100."""
    speeds = list(SPEEDS)
    i = speeds.index(speed) if speed in speeds else 0
    return speeds[(i + 1) % len(speeds)]


if __name__ == "__main__":
    import sys
    if sys.argv[1:2] == ["sounds"]:
        print(render_sounds(sys.argv[2] if len(sys.argv) > 2 else Path(__file__).resolve().parents[3] / "sounds" / "cues"))
    else:
        sys.exit("python -m guitarmood.gig sounds [DIR]   make sounds/cues/gig-*.flac")
