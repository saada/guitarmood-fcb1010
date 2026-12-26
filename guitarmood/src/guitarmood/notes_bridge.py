"""GuitarMood's NOTES view: the current Section's guitar part as a seven-string tab (notes.py,
experiments D61), its bars and loop, and a playhead on Practice's player.

The live tab (experiments D78): after each scored pass, every tab note it covered gets a mark (hit,
early, late, wrong, missed: pass_marks.py) from the last MARKED_PASSES passes, the newest brightest;
each bar shows how much of it wasn't right, and two or three plain lines say what to fix. A bar's
number loops it in Practice (again: the loop grows a bar each side). The owner corrects the tab here
(click a note, then keys), saved in notes.corrections.json, undoable from HISTORY; the listen check
plays a bar as a plucked string, then the record's own guitar.

notes.py's transcription needs basic-pitch, which lives in its own uv environment: the first time
a song is opened, `uv run notes.py transcribe` runs (off the UI thread, nice 19) and the view
fills in when it's done. Reading the cache and fingering it are plain Python, done here.
"""

import json
import re
import subprocess
import tempfile
import threading
import time
import wave
from pathlib import Path

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from .board import qr  # noqa: F401 - puts the rig repo on sys.path

import history  # noqa: E402
import notes  # noqa: E402
import pass_marks  # noqa: E402
import practice  # noqa: E402
import practice_coach  # noqa: E402
import studio  # noqa: E402
import tabs  # noqa: E402
import weak_spots  # noqa: E402

ROOT = Path(notes.__file__).resolve().parent
LEAD = 1.0  # s shown before the Section's first note


def default_part(section):
    """A solo's or a lead's rhythm part under it isn't what you're learning: show its top line."""
    return "top" if re.search(r"\b(solo|lead)", section.get("name", ""), re.I) else "all"


MARK_NEAR = 0.05  # s: a tab note this close to a missed note of the scorer's is marked (two transcriptions, D61)


MARKED_PASSES = 3  # the newest passes marked on the tab, faded by age


def passes_of(section, section_path=None):
    """The Section's newest scored passes' notes files (weak_spots, D71), newest first, usable ones only."""
    folder = Path(section_path or practice.SECTION).with_name("passes") / practice.slug(section["name"])
    return [r for r in weak_spots.load(folder, recent=MARKED_PASSES * 3) if not weak_spots.usable(r)][:MARKED_PASSES]


def pass_view(records, tab, bars):
    """The newest pass in words and numbers, for the strip under the tab."""
    if not records:
        return None
    r = records[0]
    stamp = str(r.get("pass") or "")
    when = f"{stamp[9:11]}:{stamp[11:13]}" if re.fullmatch(r"\d{8}-\d{6}", stamp) else ""
    per = pass_marks.bars(r)
    return {**pass_marks.summary(r), "when": when, "lines": pass_marks.feedback(r, tab),
            "bars": [{"bar": b, "share": x["share"], "bad": x["bad"], "notes": x["notes"],
                      "label": ", ".join(f"{x[k]} {k}" for k in ("missed", "late", "early", "wrong") if x[k])}
                     for b, x in sorted(per.items()) if b < max(1, len(bars))]}


def guess_bars(tab, a, b):
    """Bars for an AUTO guess with no beat grid yet: the median gap between attacks, doubled until it's
    at least 0.3 s, four of those a bar from the first note (live_levels guesses its beat the same way)."""
    ts = sorted({round(float(x["t"]), 3) for x in tab or [] if x.get("string")})
    if len(ts) < 2:
        return []
    gaps = sorted(y - x for x, y in zip(ts, ts[1:]) if y - x > notes.CHORD_GAP)
    beat = gaps[len(gaps) // 2] if gaps else 0.5
    while beat < 0.3:
        beat *= 2
    out, t = [], ts[0]
    while t < b - 0.05 and len(out) < 400:
        out.append(round(t, 4))
        t += 4 * beat
    return out


def section_view(section, coach, part="all", records=None, corrections=None, beats=None, mode=None):
    """The view's data for one Section: notes (or None), bars and loop, and the weak spots (D71):
    the worst bars' levels and the notes missed in at least half of the last passes, plain values.
    records: its newest passes' notes files (passes_of), for each note's marks and the pass's words.
    The tab as drawn (D107): `score` {bars, strings, labels, first} from a real tab (source "file") or
    the AUTO guess quantized onto the beat grid (beats: the grid's, for its 16ths), `tuning` (the
    record's), `plan` (tabs.as_recorded), `mode` ("recorded" | "mine")."""
    sn = notes.section_notes(section, lead=LEAD, part=part, corrections=corrections, mode=mode)
    bars = list(coach.get("bars") or [])
    loop = coach.get("loop")
    span = None
    if loop and bars:
        i, j = int(loop[0]), int(loop[1])
        if 0 <= i <= j < len(bars):
            span = [bars[i], bars[j + 1] if j + 1 < len(bars) else float(section["end"])]
    weak = coach.get("weak") or {}
    marks = sorted(float(m["t"]) for m in weak.get("marks") or [])
    tab = sn["notes"] if sn else None
    records = records or []
    if tab is not None:
        per_pass = [pass_marks.tab_marks(tab, r) for r in records]
        tab = [{**x, "missed": any(abs(x["t"] - t) <= MARK_NEAR for t in marks),
                "marks": [pm[k] for pm in per_pass]} for k, x in enumerate(tab)]
    c = corrections if corrections is not None else notes.load_corrections(notes.song_of(section))
    verified = [notes.is_verified(c, b) for b in bars]
    levels = {b["bar"]: b["level"] for b in weak.get("bars") or [] if b.get("ready")}
    end = float(section["end"])
    score = None
    if sn is not None:
        if sn.get("score"):
            score = dict(sn["score"])
            drawn = score["bars"]
        else:  # AUTO: on Practice's bars (the grid's), else bars guessed from the notes
            grid = bars or guess_bars(tab, sn["from"], end)
            drawn = tabs.auto_score(tab or [], [x for x in grid if x < end], end, beats)
            shown = sn.get("shown") or list(tabs.OWNER)
            score = {"bars": drawn, "strings": len(shown), "labels": tabs.labels(shown), "first": sn.get("first", 1),
                     "guessed_grid": not bars}
        by_id = {x["id"]: x for x in tab or []}
        for bar in drawn:
            for beat in bar["beats"]:
                for n in beat["notes"]:
                    x = by_id.get(n["id"])
                    n["marks"] = x["marks"] if x else []
                    n["missed"] = bool(x and x["missed"])
                    n["edited"] = bool(x and x.get("edited"))
                    n["added"] = bool(x and x.get("added"))
                    n["t"] = x["t"] if x else beat["t"]
        tabs.cb_map(tabs.layout(drawn), bars, end)
        score["source"] = sn["source"]
        score["tuning"] = list(sn.get("shown") or tabs.OWNER)
    tun = (sn or {}).get("tuning") or tabs.song_tuning(notes.song_of(section))
    plan = (sn or {}).get("plan") or tabs.as_recorded(tun["strings"])
    return {"id": section.get("id", ""), "name": section.get("name", ""),
            "from": float(section.get("first_note", section["cue"])) - LEAD, "to": end,
            "first_note": float(section.get("first_note", section["cue"])),
            "pass": pass_view(records, tab or [], bars), "verified": verified,
            "all_verified": bool(bars) and all(verified),
            "notes": tab, "bars": bars, "loop": span, "loop_bars": list(loop) if loop and span else None,
            "speed": coach.get("speed") or 0,
            "marks": marks, "weak": [{"bar": b, "level": levels[b], "rank": k + 1} for k, b in enumerate(weak.get("top") or [])
                                     if b in levels], "weak_passes": weak.get("passes") or 0,
            "source": (sn or {}).get("source", ""), "mode": (sn or {}).get("mode", "mine"), "score": score,
            "tuning": tun, "plan": plan, "pitch_st": section.get("pitch_st"),
            "file": (sn or {}).get("file", ""), "track_name": (sn or {}).get("track_name", ""),
            "align": (sn or {}).get("align")}


class Notes(QObject):
    changed = Signal()
    posChanged = Signal()
    _done = Signal(str, str)  # song id, error ("" = transcribed)
    _job = Signal(str, str, str)  # kind ("tracks" | "import"), song id, JSON result or "!error"

    def __init__(self, position=None, act=None, ao=None, parent=None):
        """position: () -> Practice's player position in the Record (s), or None when it isn't playing.
        act(action, arg): a Practice action (the bar loops, and "stop" before the listen check).
        ao: the listen check's audio out (mpv args, env); default Practice's."""
        super().__init__(parent)
        self.position = position or (lambda: None)
        self.act = act or (lambda action, arg: None)
        self.ao = ao
        self._state = {"section": None, "status": "", "busy": False, "part": "all", "techs": list(notes.TECHS),
                       "message": "", "listening": -1}
        self._raw = None  # the current Section as read (its song, for the corrections)
        self._player = None  # the listen check's mpv
        self._last_file = ""  # the tab file being imported
        self._parts = {}  # Section id -> the part picked for it this session
        self._pos = -1.0
        self._running = set()
        self._importing = False
        self._clock = QTimer(self, interval=33, timeout=self._tick)
        self._done.connect(self._transcribed)
        self._job.connect(self._job_done)
        self._state.update(picker=None, importing=False)

    @Property("QVariantMap", notify=changed)
    def state(self):
        return self._state

    @Property(float, notify=posChanged)
    def pos(self):
        return self._pos

    def _set(self, **kw):
        self._state = {**self._state, **kw}
        self.changed.emit()

    @Slot()
    def open(self):
        self.refresh()
        self._clock.start()

    @Slot()
    def close(self):
        self._clock.stop()
        self.stopListening()

    @Slot()
    def refresh(self):
        """Read the current Section again (the SHORTS panel or SW5 may have moved on)."""
        try:
            s = practice.load_section(practice.SECTION)
        except practice.SectionError:
            self._set(section=None, status="No Section yet: make one in the STUDIO")
            return
        cur = practice.current_id(s)
        s = {**s, "id": cur or ""}
        try:
            coach = practice.coach_status()
        except Exception:  # noqa: BLE001 - the notes show without bars
            coach = {}
        part = self._parts.get(s["id"]) or default_part(s)
        try:
            records = passes_of(s)
        except Exception:  # noqa: BLE001 - the tab shows without marks
            records = []
        try:  # the Section's own pitch shift (D100: the library's copy wins)
            s["pitch_st"] = practice.section_sound(s).get("pitch_st")
        except Exception:  # noqa: BLE001 - shown as none
            pass
        try:  # the grid's beats, for an AUTO guess's 16ths
            beats = (practice_coach.cached_grid(s, Path(practice.SECTION).with_name("grids")) or {}).get("beats")
        except Exception:  # noqa: BLE001 - quantized on even beats
            beats = None
        self._raw = s
        view = section_view(s, coach, part, records, beats=beats)
        song = notes.song_of(s)
        status = ""
        stem = (notes.studio.stems_dir(song) / "guitar.flac").is_file()
        if view["notes"] is None:
            if not stem:
                status = "No guitar stem for this song yet: its Backing (STUDIO) makes one"
            else:
                status = "Transcribing the guitar part (the first time also installs the note model: a few minutes)"
                self._transcribe(song)
        elif view["source"] == "file" and stem and notes.cached(song) is None:
            status = "Transcribing the record's guitar, to lay the tab on it"  # then tabs.realign (D107)
            self._transcribe(song)
        self._set(section=view, status=status, busy=song in self._running or self._importing, part=part)

    @Slot(str)
    def setPart(self, part):
        """"all" or "top" (the top line), for the current Section."""
        sec = self._state.get("section") or {}
        if part in ("all", "top") and sec:
            self._parts[sec.get("id", "")] = part
            self.refresh()

    def follow(self):
        """The current Section, Practice's speed or its bars changed: read them again if open."""
        if self._clock.isActive():
            self.refresh()

    def _transcribe(self, song):
        if song in self._running:
            return
        self._running.add(song)

        def run():
            out = subprocess.run(["nice", "-n", "19", "uv", "run", "--quiet", str(ROOT / "notes.py"), "transcribe", song],
                                 capture_output=True, text=True, timeout=1800)
            err = ""
            if out.returncode != 0:
                lines = [x for x in (out.stderr or "").strip().splitlines() if "WARNING" not in x and "Warning" not in x]
                err = lines[-1] if lines else "notes.py failed"
            self._done.emit(song, err)
        threading.Thread(target=run, daemon=True, name="notes-transcribe").start()

    def _transcribed(self, song, err):
        if not song:  # the listen check ended
            self._player = None
            self._set(listening=-1, **({"message": err} if err else {}))
            return
        self._running.discard(song)
        if err:
            self._set(status=f"Couldn't transcribe it: {err}", busy=False)
            return
        tab = tabs.load(song)
        if tab is not None and (tab.get("align") or {}).get("method") == "tempo":
            try:  # the tab was imported before the record's notes were there: lay it on them now
                tabs.realign(song)
            except Exception as e:  # noqa: BLE001 - said in the panel
                self._say(f"Tab: couldn't align it ({e})")
        self.refresh()

    def _tick(self):
        try:
            p = self.position()
        except Exception:  # noqa: BLE001 - the player is coming or going
            p = None
        p = -1.0 if p is None else float(p)
        if abs(p - self._pos) > 1e-4:
            self._pos = p
            self.posChanged.emit()

    # ---------------------------------------------------------------- bar loops from the tab
    @Slot(int)
    def tapBar(self, k):
        """Loop bar k (from 0) in Practice; a bar already in the loop grows it a bar each side."""
        sec = self._state.get("section") or {}
        n = len(sec.get("bars") or [])
        if not 0 <= k < n:
            return
        loop = sec.get("loop_bars")
        if loop and loop[0] <= k <= loop[1]:
            i, j = max(0, loop[0] - 1), min(n - 1, loop[1] + 1)
        else:
            i = j = k
        self._say(self.act("loop", f"{i}-{j}") or (f"Loop: bar {i + 1}" if i == j else f"Loop: bars {i + 1}–{j + 1}"))
        self.refresh()

    @Slot()
    def loopAll(self):
        self._say(self.act("loop", "") or "Loop: the whole Section")
        self.refresh()

    def _say(self, text):
        self._set(message=str(text or ""))

    # ---------------------------------------------------------------- correcting the tab
    def _change(self, title, fn):
        """Apply fn to the song's corrections, kept in HISTORY first (Ctrl+Z puts it back)."""
        if self._raw is None:
            return
        song = notes.song_of(self._raw)
        c = notes.load_corrections(song)
        try:
            fn(c)
        except (KeyError, ValueError) as e:
            return self._say(f"Tab: {e}")
        history.record("tab", f"Tab · {self._raw.get('name', song)}: {title}", [notes.corrections_path(song)])
        try:
            notes.save_corrections(song, c)
        except OSError as e:
            return self._say(f"Tab: couldn't save ({e})")
        self._say("")
        self.refresh()

    def _note(self, nid):
        return next((x for x in (self._state.get("section") or {}).get("notes") or [] if x["id"] == nid), None)

    def _open(self, string):
        """The open note of the owner's string as the tab shows it now (the record's tuning or theirs), or None."""
        sec = self._state.get("section") or {}
        shown = (sec.get("score") or {}).get("tuning") or sec.get("shown") or list(tabs.OWNER)
        first = int((sec.get("score") or {}).get("first") or 1)
        k = int(string) - first
        return shown[k] if 0 <= k < len(shown) else None

    @Slot(str, int, int)
    def setNote(self, nid, string, fret):
        """Put a tab note on string (1 = high E .. 7 = low B, the owner's) at fret, on the tuning shown."""
        x = self._note(nid)
        o = self._open(string)
        if x is None or o is None or not 0 <= fret <= notes.FRETS:
            return
        was = f"{x['string']}/{x['fret']}" if x["string"] else "?"
        self._change(f"{was} → string {string} fret {fret}",
                     lambda c: notes.edit(c, nid, string=string, fret=fret, midi=o + fret))

    @Slot(str, int)
    def movePitch(self, nid, step):
        """A semitone up or down on its own string (onto the next string when it runs off the neck)."""
        x = self._note(nid)
        if x is None:
            return
        m = int(x["midi"]) + int(step)
        string = x["string"] or 1
        o = self._open(string)
        fret = m - o if o is not None else -1
        if not 0 <= fret <= notes.FRETS:
            pos = sorted(((s, m - self._open(s)) for s in range(1, 8) if self._open(s) is not None and 0 <= m - self._open(s) <= notes.FRETS),
                         key=lambda p: abs(p[1] - max(0, x["fret"])))
            if not pos:
                return
            string, fret = pos[0]
        self.setNote(nid, string, fret)

    @Slot(str, int)
    def moveString(self, nid, step):
        """The same pitch on the next string down (step 1: thicker) or up (-1)."""
        x = self._note(nid)
        if x is None or not x["string"]:
            return
        string = x["string"] + int(step)
        o = self._open(string)
        if o is None:
            return
        fret = int(x["midi"]) - o
        if 0 <= fret <= notes.FRETS:
            self.setNote(nid, string, fret)

    @Slot(str, str)
    def setTech(self, nid, tech):
        if self._note(nid) is not None and tech in notes.TECHS:
            self._change(f"technique {tech or 'none'}", lambda c: notes.edit(c, nid, tech=tech))

    @Slot(str)
    def deleteNote(self, nid):
        x = self._note(nid)
        if x is not None:
            self._change(f"deleted {x['string']}/{x['fret']} at {x['t']:.2f} s", lambda c: notes.edit(c, nid, delete=True))

    @Slot(float, int, int, result=str)
    def addNote(self, t, string, fret):
        """A note the tab is missing, at song time t. -> its id."""
        o = self._open(string)
        if o is None or not 0 <= fret <= notes.FRETS:
            return ""
        out = []
        self._change(f"added string {string} fret {fret} at {t:.2f} s",
                     lambda c: out.append(notes.add(c, t, string, fret, midi=o + fret)))
        return out[0] if out else ""

    @Slot(int)
    def toggleVerified(self, k):
        """Bar k (from 0) checked by ear, or not any more."""
        sec = self._state.get("section") or {}
        bars = sec.get("bars") or []
        if not 0 <= k < len(bars):
            return
        on = not (sec.get("verified") or [False] * len(bars))[k]
        self._change(f"bar {k + 1} {'verified' if on else 'not verified'}", lambda c: notes.set_verified(c, bars[k], on))

    # ---------------------------------------------------------------- a real tab (D107)
    def _song(self):
        return notes.song_of(self._raw) if self._raw is not None else ""

    def _tabs(self, *args, timeout=300):
        return run_tabs(*args, timeout=timeout)

    def _run_job(self, kind, song, *args):
        self._importing = True
        self._set(importing=True, busy=True)

        def run():
            try:
                self._job.emit(kind, song, json.dumps(self._tabs(*args)))
            except Exception as e:  # noqa: BLE001 - said in the panel
                self._job.emit(kind, song, "!" + str(e))
        threading.Thread(target=run, daemon=True, name=f"notes-tab-{kind}").start()

    @Slot(str)
    def importTab(self, url):
        """A Guitar Pro or MusicXML file for the current Section's song (dropped, or picked): its tracks
        first; one guitar track (or the one kept last time) is imported straight away, else the owner picks."""
        path = _local(url)
        song = self._song()
        if not song:
            return self._say("Tab: no Section yet")
        if not path.lower().endswith(tabs.EXTS):
            return self._say(f"Tab: {Path(path).name} isn't a Guitar Pro or MusicXML file")
        self._last_file = path
        self._say(f"Reading {Path(path).name}…")
        self._run_job("tracks", song, "tracks", path)

    @Slot(int)
    def chooseTrack(self, index):
        """The track picked from the file's list (the picker)."""
        pk = self._state.get("picker") or {}
        if not pk.get("file") or index < 0:
            return
        self._set(picker=None)
        self._say(f"Importing {Path(pk['file']).name}, track {index + 1}…")
        self._run_job("import", pk["song"], "import", pk["song"], pk["file"], "--track", str(index))

    @Slot()
    def cancelImport(self):
        self._set(picker=None, message="")

    def _job_done(self, kind, song, result):
        self._importing = False
        self._set(importing=False, busy=song in self._running)
        if result.startswith("!"):
            return self._say(f"Tab: {result[1:]}")
        r = json.loads(result)
        if kind == "tracks":
            ts = [t for t in r["tracks"] if t["notes"]]
            path = self._pending_path(r)
            if not ts:
                return self._say("Tab: no track in that file has notes")
            keep = tabs.settings(song).get("track_name")
            if len(ts) == 1 or any(t["name"] == keep for t in ts):
                pick = next((t["index"] for t in ts if t["name"] == keep), ts[0]["index"] if len(ts) == 1 else r["pick"])
                self._say(f"Importing {Path(path).name}…")
                return self._run_job("import", song, "import", song, path, "--track", str(pick))
            return self._set(picker={"song": song, "file": path, "title": r.get("title") or Path(path).stem,
                                     "tracks": r["tracks"], "pick": r["pick"]}, message="")
        history.record("tab", f"Tab · {song}: imported", [tabs.tab_path(song), tabs.settings_path(song)])
        err = f" · aligned ±{r['error_ms']:.0f} ms, {round(100 * (r['found'] or 0))} % of its notes heard" if r.get("error_ms") is not None else \
            " · not aligned yet (the record's notes come first)"
        self._say(f"Tab: {r['track_name'] or 'track ' + str(r['track'] + 1)}, {r['tuning']}, {r['played']} bars{err}")
        self.refresh()

    def _pending_path(self, r):
        return self._last_file

    @Slot(str, int)
    def importTrack(self, url, track):
        """Import a known track straight away (tests, the CLI's way)."""
        song = self._song()
        if song:
            self._run_job("import", song, "import", song, _local(url), "--track", str(track))

    @Slot(str)
    def setMode(self, mode):
        """ "recorded" (the record's shapes, the rig pitch-shifted) or "mine" (fingered on B E A D G B E)."""
        song = self._song()
        if song and mode in ("recorded", "mine"):
            tabs.save_settings(song, mode=mode)
            self.refresh()

    @Slot(int)
    def setPitch(self, st):
        """Keep how far the current Section's record is from the guitar's tuning, in semitones (0: nothing kept), undoable
        from HISTORY. The rig's own pitch stays where the owner set it (D138)."""
        sec = self._state.get("section") or {}
        sid = sec.get("id")
        if not sid:
            return
        try:
            studio.set_section_sound(sid, pitch_st=None if st == 0 else int(st))
        except studio.StudioError as e:
            return self._say(f"Pitch: {e}")
        self._say(f"Kept: the record is at {st:+d} st. The rig's pitch is yours to set" if st else "Kept: the record needs no pitch shift")
        self.refresh()

    @Slot(int)
    def nudge(self, ms):
        """The tab ms later on the record (negative: earlier), by ear; kept for the next alignment."""
        song = self._song()
        if not song or tabs.load(song) is None:
            return
        st = tabs.nudge(song, ms / 1000.0)
        self._say(f"Tab moved {ms:+d} ms (in all {st['nudge'] * 1000:+.0f} ms by ear)")
        self.refresh()

    @Slot()
    def removeTab(self):
        song = self._song()
        if song and tabs.load(song) is not None:
            history.record("tab", f"Tab · {song}: back to the AUTO guess", [tabs.tab_path(song)])
            tabs.remove(song)
            self._say("Back to the AUTO guess from the record")
            self.refresh()

    @Slot(str)
    def setTuning(self, name):
        """The record's tuning when no tab says ("C standard", "Drop D", "B standard (7)"): the owner's word."""
        song = self._song()
        if song and tabs.named(name):
            tabs.save_settings(song, tuning=name)
            self.refresh()

    # ---------------------------------------------------------------- the listen check
    @Slot(int)
    def listen(self, k):
        """Bar k as the tab has it (a plucked string), then the record's own guitar there, at Practice's speed."""
        sec = self._state.get("section") or {}
        bars = sec.get("bars") or []
        if self._raw is None or not 0 <= k < len(bars):
            return
        self.stopListening()
        a = bars[k]
        b = bars[k + 1] if k + 1 < len(bars) else sec["to"]
        song = notes.song_of(self._raw)
        stem = notes.studio.stems_dir(song) / "guitar.flac"
        tab = [x for x in sec.get("notes") or [] if x["string"]]
        speed = float(sec.get("speed") or 1.0) or 1.0
        self.act("stop", "")
        self._set(listening=k, message=f"Bar {k + 1}: the tab, then the record")

        def run():
            try:
                path = ab_clip(tab, a, b, stem, float(notes.studio.stem_lag(song)))
                from . import studio_bridge
                self._player = practice.Mpv(str(path), 0.0, 1e6, speed, 0.0, ao=self.ao or studio_bridge.ao(), loop=False)
                while self._player is not None and self._player.alive():
                    time.sleep(0.1)
                self._done.emit("", "")
            except Exception as e:  # noqa: BLE001 - said in the panel
                self._done.emit("", f"listen: {e}")
        threading.Thread(target=run, daemon=True, name="notes-listen").start()

    @Slot()
    def stopListening(self):
        p, self._player = self._player, None
        if p is not None:
            p.close()
        if self._state.get("listening", -1) != -1:
            self._set(listening=-1)


def run_tabs(*args, timeout=300):
    """tabs.py in its own uv environment (PyGuitarPro), quietly. -> its last stdout line as JSON."""
    out = subprocess.run(practice_coach.quiet(["uv", "run", "--quiet", str(ROOT / "tabs.py"), *args]),
                         capture_output=True, text=True, timeout=timeout, env=practice_coach.quiet_env())
    if out.returncode != 0:
        lines = [x for x in (out.stderr or "").strip().splitlines() if x.strip()]
        raise RuntimeError(lines[-1].removeprefix("tabs: ") if lines else f"tabs.py exited {out.returncode}")
    return json.loads(out.stdout.strip().splitlines()[-1])


def _local(url):
    """A dropped or picked file's path, from a file:// URL or a plain path."""
    from urllib.parse import unquote, urlparse
    u = str(url)
    return unquote(urlparse(u).path) if u.startswith("file:") else u


SR = 48000
GAP = 0.5  # s of quiet between the tab and the record


def ab_clip(tab, a, b, stem, lag, sr=SR):
    """One WAV: the tab's notes in [a, b) as a plucked string, GAP of quiet, then the record's guitar
    stem over the same bar (its lag taken off), each levelled to the same peak."""
    import numpy as np
    x = notes.synth(tab, a, b, sr)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0.0, a + lag):.3f}", "-t", f"{b - a:.3f}", "-i", str(stem),
                          "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    y = np.frombuffer(raw, dtype="<f4").astype(np.float64)
    y = y / (float(np.abs(y).max()) or 1.0) * 0.5
    out = np.concatenate([x, np.zeros(int(GAP * sr)), y])
    path = Path(tempfile.gettempdir()) / "guitarmood-listen.wav"
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.clip(out, -1, 1) * 32767).astype("<i2").tobytes())
    return path
