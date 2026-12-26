"""The STUDIO view's backend (QML context property `studio`): songs (studio.py), their Backing
queue, the waveform, a preview player in the headphones, Claude's proposed Section (suggest.py),
and saving Sections into Practice's library.

The markers snap onto the song's steady beats (studio_analysis.song_grid, experiments D68): the grid
is worked out once per song as quiet background work (D66), and cached, and until it's there, or where the
beat isn't steady, the markers go where they're put.

The preview plays through the same path as Practice (mpv on the rig's interface, levelled to
practice.LEVEL_LUFS over the whole song) at full speed, and stops Practice's loop first so two
players never overlap. GUITARMOOD_STUDIO_AO=null plays to nowhere (tests, snapshots).
"""

import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from urllib.parse import unquote, urlparse

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from . import suggest
from .board import qr  # noqa: F401 - puts the rig repo on sys.path

import practice  # noqa: E402
import practice_coach  # noqa: E402
import studio  # noqa: E402
import studio_analysis  # noqa: E402
import tabs  # noqa: E402

TAB_EXTS = tabs.EXTS  # a dropped tab is the selected song's (D107)

SOURCES = {"song": None, "guitar": "guitar", "guitar+vocals": "guitar+vocals"}  # what the preview plays
NO_WAVE = "This song's sound can't be read. Add the song again."
NO_GUITAR_WAVE = "The guitar's part can't be read, so the waveform shows the song alone."


def song_grid(song_id):
    """The song's beat grid: cached, else studio_analysis.py song-grid (15–20 s the first time, D68)
    as quiet background work (one thread, idle priority: practice_coach.quiet, D66). Raises
    RuntimeError. Runs off the GUI thread."""
    if (g := studio_analysis.cached_song_grid(song_id)) is not None:
        return g
    out = subprocess.run(practice_coach.quiet(["uv", "run", "--quiet", studio_analysis.__file__, "song-grid", song_id]),
                         capture_output=True, text=True, timeout=900, stdin=subprocess.DEVNULL, env=practice_coach.quiet_env())
    if out.returncode != 0:
        lines = (out.stderr or "").strip().splitlines()
        raise RuntimeError(lines[-1] if lines else f"studio_analysis exited {out.returncode}")
    return json.loads(out.stdout.strip().splitlines()[-1])


def ao():
    if os.environ.get("GUITARMOOD_STUDIO_AO") == "null":
        return ["--ao=null"], {}
    return practice.jack_ao()


class Studio(QObject):
    songsChanged = Signal()
    songChanged = Signal()
    peaksChanged = Signal()
    playChanged = Signal()
    askChanged = Signal()
    messageChanged = Signal()
    gridChanged = Signal()
    _peaks = Signal(str, object)
    _grid = Signal(str, object)
    _gain = Signal(str, float)
    _added = Signal(object, str)
    _said = Signal(str)

    def __init__(self, stop_practice=None, after_save=None, playing=None):
        super().__init__()
        self.stop_practice = stop_practice or (lambda: None)
        self.after_save = after_save or (lambda: None)
        self.playing = playing or (lambda: None)  # the sound playing now: {bank, switch, pc, name} or None (D100)
        self._suggested = {}  # song id -> its suggested sound (studio.suggest_sound), once per song
        self._songs, self._song, self._peaksv = [], {}, {"id": "", "rate": 20, "duration": 0, "peaks": []}
        self._play = {"playing": False, "pos": 0.0, "source": "song"}
        self._ask, self._message = {}, ""
        self._player, self._gains = None, {}
        self._open = False
        self._gridv, self._grid_times, self._grids_running = {"id": "", "state": "none"}, [], set()
        self._poll = QTimer(self, interval=2000, timeout=self._refresh)
        self._clock = QTimer(self, interval=50, timeout=self._tick)
        self._peaks.connect(self._on_peaks)
        self._grid.connect(self._on_grid)
        self._gain.connect(lambda sid, g: self._gains.__setitem__(sid, g))
        self._added.connect(self._on_added)
        self._said.connect(self._say)
        self._refresh()

    # ---------------------------------------------------------------- properties
    @Property("QVariantList", notify=songsChanged)
    def songs(self):
        return self._songs

    @Property("QVariantMap", notify=songChanged)
    def song(self):
        return self._song

    @Property("QVariantMap", notify=peaksChanged)
    def wave(self):
        return self._peaksv

    @Property("QVariantMap", notify=playChanged)
    def play(self):
        return self._play

    @Property("QVariantMap", notify=askChanged)
    def ask(self):
        return self._ask

    @Property("QVariantMap", notify=gridChanged)
    def grid(self):
        """{id, state: none|loading|ready|failed, beats: [[t, steady], ...], bars: [t, ...], beat, steady_share}"""
        return self._gridv

    @Property(str, notify=messageChanged)
    def message(self):
        return self._message

    @Property(str, constant=True)
    def startSection(self):
        """GUITARMOOD_STUDIO_SECTION (tests / snapshots, with GUITARMOOD_STUDIO_SONG): load this saved Section."""
        return os.environ.get("GUITARMOOD_STUDIO_SECTION", "")

    def _say(self, text):
        self._message = text
        self.messageChanged.emit()

    # ---------------------------------------------------------------- open / close, polling
    @Slot()
    def open(self):
        self._open = True
        self._refresh()
        self._poll.start()
        if not self._song and self._songs:
            self.selectSong(self._songs[0]["id"])

    @Slot()
    def close(self):
        self._open = False
        self._poll.stop()
        self.stop()

    def _refresh(self):
        try:
            rows = studio.songs()
        except (OSError, studio.StudioError) as e:
            rows = []
            self._say(f"Studio: {e}")
        self._songs = [self._row(s) for s in rows]
        self.songsChanged.emit()
        if self._song.get("id"):
            fresh = next((s for s in rows if s["id"] == self._song["id"]), None)
            if fresh:
                self._set_song(fresh)
        self._refresh_ask()

    @staticmethod
    def _row(s):
        j = s.get("job") or {}
        ready = all(s["backings"].values())
        if j.get("state") in ("waiting", "running", "paused", "failed") and not (ready and j["state"] == "failed"):
            state = j["state"]
        else:
            state = "ready" if ready else "none"
        label = {"ready": "Backing ready", "none": "no Backing", "failed": "Backing failed",
                 "waiting": j.get("note") or "Backing queued",
                 "running": f"separating {round(100 * j.get('progress', 0))} %",
                 "paused": f"paused at {round(100 * j.get('progress', 0))} %: the rig is live"}[state]
        return {"id": s["id"], "title": s["title"], "artist": s["artist"], "duration": s["duration"],
                "backing": state, "backingText": label, "progress": j.get("progress", 0.0),
                "error": j.get("error", "") if state == "failed" else ""}

    def _set_song(self, s):
        row = self._row(s)
        try:
            secs = [{"id": x["id"], "name": x["name"], "cue": x["cue"], "first_note": x.get("first_note", x["cue"]),
                     "end": x["end"], "remove": studio.section_remove(x), "bpm": float(x.get("bpm") or 0),
                     "sound": x.get("sound") or {}, "hasPitch": "pitch_st" in x, "pitch_st": int(x.get("pitch_st") or 0)}
                    for x in studio.sections_of(s["id"])]
        except (OSError, studio.StudioError):
            secs = []
        if s["id"] not in self._suggested:
            try:
                self._suggested[s["id"]] = studio.suggest_sound(s["id"]) or {}
            except Exception:  # noqa: BLE001 - no suggestion: the Section plays whatever is on
                self._suggested[s["id"]] = {}
        new = {**row, "record": s["record"], "sections": secs, "suggested": self._suggested[s["id"]],
               "backings": {k: bool(v) for k, v in s["backings"].items()}}
        if new != self._song:
            self._song = new
            self.songChanged.emit()

    # ---------------------------------------------------------------- songs
    @Slot(str)
    def selectSong(self, song_id):
        if song_id == self._song.get("id"):
            return
        self.stop()
        try:
            s = studio.song(song_id)
        except studio.StudioError as e:
            self._say(str(e))
            return
        self._song = {}
        self._set_song(s)
        self._peaksv = {"id": song_id, "rate": 20, "duration": s["duration"], "peaks": []}
        self.peaksChanged.emit()
        self._play = {**self._play, "pos": 0.0}
        self.playChanged.emit()
        self._refresh_ask()
        threading.Thread(target=self._load_wave, args=(song_id, s["record"]), daemon=True, name="studio-peaks").start()
        self._set_grid({"id": song_id, "state": "loading"})
        if song_id not in self._grids_running:
            self._grids_running.add(song_id)
            threading.Thread(target=self._load_grid, args=(song_id,), daemon=True, name="studio-grid").start()

    def _load_wave(self, song_id, record):
        try:
            p = studio.peaks(record)
        except Exception as e:  # noqa: BLE001 - said in a sentence (_on_peaks); ffmpeg's own words go to the log
            print(f"studio: waveform of {song_id}: {e}", file=sys.stderr)
            try:  # the guitar stem may be the only broken file: the song alone still draws
                p = {**studio.peaks(record, guitar=os.devnull), "note": NO_GUITAR_WAVE}
            except Exception:  # noqa: BLE001
                p = {"error": NO_WAVE, "peaks": [], "guitar": [], "duration": 0}
        self._peaks.emit(song_id, p)
        if song_id not in self._gains:
            try:
                lufs, peak = practice.measure(record, 0, studio.meta(record)["duration"] or 36000)
                self._gain.emit(song_id, practice.gain_for(lufs, peak))
            except Exception:  # noqa: BLE001 - the preview plays at a safe default instead
                pass

    def _on_peaks(self, song_id, p):
        if song_id != self._song.get("id"):
            return
        note = p.pop("note", "")
        self._peaksv = {"id": song_id, **p}  # with "error", the waveform's place says it
        self.peaksChanged.emit()
        if note:
            self._say(note)

    # ---------------------------------------------------------------- the beat grid, and snapping onto it
    def _load_grid(self, song_id):
        try:
            g = song_grid(song_id)
        except Exception as e:  # noqa: BLE001 - shown; the markers just don't snap
            g = {"error": str(e)}
        self._grid.emit(song_id, g)

    def _on_grid(self, song_id, g):
        self._grids_running.discard(song_id)
        if song_id != self._song.get("id"):
            return
        if "error" in g:
            self._set_grid({"id": song_id, "state": "failed", "error": g["error"][-200:]})
            return
        self._set_grid({"id": song_id, "state": "ready", "beats": g.get("beats", []), "bars": g.get("bars", []),
                        "beat": g.get("beat", 0.0), "steady_share": g.get("steady_share", 0.0)})

    def _set_grid(self, g):
        self._gridv = g
        self._grid_times = [b[0] for b in g.get("beats", [])]
        self.gridChanged.emit()

    @Slot(float, result=float)
    def snap(self, t):
        """A marker at t onto the nearest steady beat, if one is near (studio_analysis.snap_to_beat); else t."""
        if self._gridv.get("state") != "ready":
            return float(t)
        return float(studio_analysis.snap_to_beat(float(t), self._gridv["beats"], times=self._grid_times))

    @Slot(float, result=str)
    def place(self, t):
        """"bar" (on a bar line the kick suggests), "beat" (on a steady beat) or ""."""
        return studio_analysis.grid_place(float(t), self._gridv) if self._gridv.get("state") == "ready" else ""

    @Slot(str)
    def addSong(self, url):
        """A file from the picker or a drop (a file:// URL or a path); copied and queued off the GUI thread."""
        path = Path(unquote(urlparse(url).path) if url.startswith("file:") else url).expanduser()
        if path.suffix.lower() in TAB_EXTS:  # a Guitar Pro / MusicXML tab: the selected song's real tab (D107)
            self._add_tab(path)
            return
        self._say(f"Adding {path.name}…")

        def work():
            try:
                self._added.emit(studio.add_song(path), "")
            except (OSError, studio.StudioError) as e:
                self._added.emit(None, str(e))
        threading.Thread(target=work, daemon=True, name="studio-add").start()

    def _add_tab(self, path):
        """tabs.py import in its own uv environment, off the GUI thread: its biggest guitar track (or the one
        kept last time), laid on the record. NOTES shows it, with the other tracks one tap away."""
        sid = self._song.get("id")
        if not sid:
            self._say(f"{path.name} is a tab: pick its song first, then drop it again.")
            return
        self._say(f"Reading the tab {path.name} for {self._song.get('title') or sid}…")

        def work():
            out = subprocess.run(["uv", "run", "--quiet", str(Path(studio.__file__).with_name("tabs.py")), "import", sid, str(path)],
                                 capture_output=True, text=True, timeout=300)
            if out.returncode:
                err = [x for x in (out.stderr or "").splitlines() if x.strip()]
                self._said.emit(f"Couldn't read the tab: {err[-1].removeprefix('tabs: ') if err else 'tabs.py failed'}")
                return
            r = json.loads(out.stdout.strip().splitlines()[-1])
            on = (f", on the record ±{r['error_ms']:.0f} ms" if r.get("error_ms") is not None else ", at its own tempo (no notes yet)")
            self._said.emit(f"Tab kept: {r['track_name']} in {r['tuning']}{on}. NOTES (N) shows it.")
        threading.Thread(target=work, daemon=True, name="studio-tab").start()

    def _on_added(self, s, error):
        if error:
            self._say(f"Couldn't add it: {error}")
            return
        self._refresh()
        self.selectSong(s["id"])
        self._say(f"Added {s['title']}." + (" Its Backing is queued: it's made while the rig is closed." if s.get("job") else ""))

    @Slot(str)
    def queueBacking(self, song_id):
        try:
            studio.queue_backing(song_id)
            self._say("Backing queued: Demucs runs while the rig is closed (about 5 minutes a song).")
        except (OSError, studio.StudioError) as e:
            self._say(f"Couldn't queue it: {e}")
        self._refresh()

    @Slot(str)
    def cancelBacking(self, song_id):
        studio.cancel_backing(song_id)
        self._refresh()

    # ---------------------------------------------------------------- the preview
    @Slot(float, float)
    def playRange(self, start, end):
        """Play from start to end (end <= 0: the song's end) at full speed."""
        if not self._song.get("id"):
            return
        self.stop(keep_pos=True)
        self.stop_practice()
        dur = self._song.get("duration") or 0
        start = max(0.0, min(float(start), dur - 0.1 if dur else float(start)))
        end = float(end) if end > start else (dur or start + 600)
        src = self._play["source"]
        record = self._song["record"]
        if SOURCES.get(src):
            if not self._song["backings"].get(src):
                self._say("No Backing yet: playing the song.")
            else:
                record = str(studio.backing_path(self._song["id"], src))
        gain = self._gains.get(self._song["id"], -10.0)
        try:
            self._player = practice.Mpv(record, start, end, 1.0, gain, ao=ao(), loop=False)
        except (RuntimeError, OSError) as e:
            self._say(f"Preview: {e}")
            return
        self._play = {**self._play, "playing": True, "pos": start, "start": start, "end": end}
        self.playChanged.emit()
        self._clock.start()

    @Slot(float)
    def playFrom(self, t):
        self.playRange(t, 0)

    @Slot()
    def toggle(self):
        if self._play["playing"]:
            self.stop(keep_pos=True)
        else:
            self.playFrom(self._play.get("pos", 0.0))

    @Slot()
    def stop(self, keep_pos=True):
        self._clock.stop()
        if self._player is not None:
            self._player.close()
            self._player = None
        if self._play["playing"]:
            self._play = {**self._play, "playing": False}
            self.playChanged.emit()

    @Slot(str)
    def setSource(self, src):
        if src not in SOURCES:
            return
        was = self._play["playing"]
        self._play = {**self._play, "source": src}
        self.playChanged.emit()
        if was:
            self.playRange(self._play["pos"], self._play.get("end", 0))

    def _tick(self):
        p = self._player
        if p is None:
            return
        if not p.alive():
            self.stop()
            return
        try:
            pos = p.command("get_property", "time-pos")
        except (RuntimeError, OSError, ValueError):
            pos = None
        if pos is not None:
            self._play = {**self._play, "pos": float(pos)}
            self.playChanged.emit()

    # ---------------------------------------------------------------- Ask Claude
    @Slot(str)
    def askClaude(self, part):
        sid = self._song.get("id")
        if not sid:
            return
        try:
            suggest.start(sid, part)
        except (ValueError, RuntimeError, OSError, studio.StudioError) as e:
            self._say(f"Ask Claude: {e}")
            return
        self._refresh_ask()
        self._say(f"Claude is looking for \"{' '.join(part.split())}\": a few minutes.")

    @Slot()
    def cancelAsk(self):
        if self._ask.get("id"):
            suggest.cancel(self._ask["id"])
            self._refresh_ask()

    def _refresh_ask(self):
        sid = self._song.get("id")
        st = suggest.latest(sid) if sid else None
        new = {}
        if st:
            new = {"id": st["id"], "part": st["part"], "state": st["state"], "error": st["error"],
                   "elapsed": st["elapsed"] or 0, "result": st["result"] or {},
                   "log": [x["text"] for x in suggest.log(st["id"], 6)]}
        if new != self._ask:
            self._ask = new
            self.askChanged.emit()

    # ---------------------------------------------------------------- Sections
    @Slot("QVariantMap", result=str)
    def saveSection(self, s):
        """{name, cue, first_note, end, remove, id?, bpm?} -> the saved id ("" if refused)."""
        sid = self._song.get("id")
        if not sid:
            return ""
        try:
            out = studio.save_section(sid, s.get("name", ""), s["first_note"], s["end"], cue=s.get("cue"),
                                      remove=s.get("remove") or "guitar", section_id=s.get("id") or None,
                                      bpm=s.get("bpm") or None)
        except (KeyError, ValueError, OSError, studio.StudioError) as e:
            self._say(f"Not saved: {e}")
            return ""
        self._refresh()
        self.after_save()
        self._say(f"Saved \"{out['name']}\" ({studio.fmt(out['end'] - out['first_note'])} from the first note).")
        return out["id"]

    @Slot(str, str)
    def setSectionSound(self, section_id, how):
        """STUDIO's SOUND row (D100): "playing" = the preset playing now, "suggested" = the song's
        (songs.csv, its album), "none" = whatever is on when practice starts."""
        if how == "playing":
            sound = self.playing()
            if not sound:
                self._say("Nothing playing that the board knows: press a preset switch first.")
                return
        elif how == "suggested":
            sound = self._suggested.get(self._song.get("id")) or None
        else:
            sound = None
        self._set_sound(section_id, sound=sound)

    @Slot(str, int)
    def setSectionPitch(self, section_id, st):
        """STUDIO's RECORD − / +: how far the record is from the guitar's tuning, in semitones. A number that is only kept (D138)."""
        self._set_sound(section_id, pitch_st=max(-12, min(12, int(st))))

    @Slot(str)
    def clearSectionPitch(self, section_id):
        self._set_sound(section_id, pitch_st=None)

    def _set_sound(self, section_id, **kw):
        try:
            out = studio.set_section_sound(section_id, **kw)
        except (OSError, ValueError, studio.StudioError) as e:
            self._say(f"Not saved: {e}")
            return
        self._refresh()
        self.after_save()
        snd = (out.get("sound") or {}).get("name")
        self._say(f"\"{out.get('name', section_id)}\" starts on {snd or 'whatever is playing'}"
                  + (f"; its record is at {out['pitch_st']:+d} semitones" if "pitch_st" in out else "") + ".")

    @Slot(str)
    def deleteSection(self, section_id):
        studio.delete_section(section_id)
        self._refresh()
        self.after_save()
        self._say("Section deleted.")
