"""FILM IT's panel (QML context property `filming`, experiments D76): the pre-flight with each check's
fix and every camera's thumbnail, START once nothing fails, the Takes and their scores as they come
in, and the hand-off once the keeper is chosen. The rules are filming.py's; the session itself runs
in the router's Practice (practice.py `film`), so the pedal, this panel and the phone drive one session.

The pre-flight is cheap and passive: one snapshot per camera (ffmpeg, a frame), the disk's free
space, the newest pass Practice already kept (for the input level), the health strip's drop log, and
GuitarMood's tuner on the open strings while the panel is open (SW10's readings count too). It runs
again every RECHECK_S while the panel is open and nothing is filming, and never during a Take.

The seam to what comes after (render QC, preview and UPLOAD, D77): keeperReady(take dir, section id),
HANDOFF_S after the keeper is chosen (or at once from OPEN IN TAKES). Main.qml has the one handler.

  GUITARMOOD_FILM_SHOTS=DIR   snapshots and benches: each camera's frame is DIR/<angle>.jpg, no camera is opened
"""

import json
import os
import shutil
import threading
import time
from pathlib import Path

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from .board import qr  # noqa: F401 - puts the rig repo on sys.path

import filming  # noqa: E402
import practice  # noqa: E402

def thumbs_dir():
    """The pre-flight's snapshots (GUITARMOOD_FILM_THUMBS overrides: tests)."""
    if d := os.environ.get("GUITARMOOD_FILM_THUMBS"):
        return Path(d)
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "guitarmood/film"
RECHECK_S = 15.0       # the pre-flight again while the panel is open and idle
TUNE_LISTEN_S = 90.0   # GuitarMood's tuner listens this long at most per opening
TUNE_EMIT_S = 0.2      # the tuning check redraws at most this often


def fixture_shoot(folder):
    """A snapshot from DIR/<angle>.jpg (GUITARMOOD_FILM_SHOTS): no camera is opened."""
    def shoot(spec, out):
        src = Path(folder) / f"{spec.get('name')}.jpg"
        if not src.is_file():
            return False, "not plugged in"
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, out)
        return True, ""
    return shoot


def _url(path):
    return f"file://{path}?{time.time():.3f}" if path else ""


class FilmIt(QObject):
    changed = Signal()
    keeperReady = Signal(str, str)  # the hand-off (D77): the keeper's Take folder, its Section id
    _done = Signal(object)          # the pre-flight thread's readings, onto the Qt thread
    _tuned = Signal(object)         # GuitarMood's own tuner, onto the Qt thread
    _settled = Signal(object)

    def __init__(self, router=lambda: None, health=None, remote=None, tuning=None, shoot=None, tuner_cls=None,
                 recheck_s=RECHECK_S, settle_s=filming.SETTLE_S, handoff_s=filming.HANDOFF_S, parent=None):
        super().__init__(parent)
        self.router, self.health, self.remote = router, health, remote
        self.tuning = tuning or self._guitar_tuning
        folder = os.environ.get("GUITARMOOD_FILM_SHOTS")
        self.shoot = shoot or (fixture_shoot(folder) if folder else None)  # None: angles.snapshot
        self.tuner_cls = tuner_cls
        self.handoff_s = handoff_s
        self._state = {"open": False, "song": "", "sections": [], "section": "", "name": "", "checks": [],
                       "verdict": filming.verdict([]), "checking": False, "session": None, "message": "",
                       "handoff_in": None, "checked_ms": None, "view": "preflight"}
        self._readings = {}       # the thread's last: {"section", "cameras", "disk", "di", ...}
        self._tune, self._strum_db, self._tune_emit, self._tune_dirty = {}, None, 0.0, False
        self._tuner, self._tuner_until = None, 0.0
        self._thread, self._again, self._closed = None, False, False
        self.thumbs = thumbs_dir()  # read once: a pre-flight never writes anywhere else
        self._armed = ""
        self._handed = ""         # the keeper already handed off
        self._result = False      # a session ran since the panel opened: its Takes and result stay up
        self._handoff_at = None
        self._read_at = -1e9      # the last look at the session files
        self._done.connect(self._on_done)
        self._tuned.connect(self.tuner_reading)
        self._settled.connect(self._on_settled)
        self._recheck = QTimer(self, interval=int(recheck_s * 1000), timeout=self._tick_check)
        self._poll = QTimer(self, interval=500, timeout=self._tick)
        self._poll.start()
        self._settler = QTimer(self, interval=int(settle_s * 1000), timeout=self.settle)
        self._settler.start()
        self._first_settle = QTimer(self, singleShot=True, interval=2000, timeout=self.settle)
        self._first_settle.start()  # a keeper that rendered while GuitarMood was closed

    @staticmethod
    def _guitar_tuning():
        from . import calibrate
        return (calibrate.guitars.active().get("tuning") or "B E A D G B E").split()

    # ---------------------------------------------------------------- the model
    @Property("QVariantMap", notify=changed)
    def state(self):
        return self._state

    def _set(self, **kw):
        self._state = {**self._state, **kw}
        self.changed.emit()

    def _practice(self):
        r = self.router()
        return getattr(r, "practice", None) if r is not None else None

    def _session(self):
        p = self._practice()
        return getattr(p, "film", None) if p is not None else None

    def filming_now(self):
        """A session past arming: no snapshot, no tuner, no new pre-flight."""
        f = self._session()
        return f is not None and f.state not in ("armed", "done", "stopped", "failed")

    # ---------------------------------------------------------------- opening it
    @Slot(str)
    def filmIt(self, song_id):
        """The pipeline's FILM IT (D75): a song that's Ready to film. Its Sections are offered; the
        first one without a keeper is picked. A library Section id works too."""
        lib = self._library()
        mine = [x for x in lib if x["id"] == song_id]
        if not mine:
            try:
                import studio
                rec = str(studio.record_path(song_id))
                mine = [x for x in lib if x["record"] == rec]
            except Exception:  # noqa: BLE001 - no such song: said below
                mine = []
        if not mine:
            self._set(open=True, song=song_id, sections=[], section="", name="", message=f"No Section of {song_id!r} to film")
            return
        pick = next((x for x in mine if not self._has_keeper(x)), mine[0])
        self._open(pick["id"], song_id, mine)

    @Slot(str)
    def filmSection(self, section_id):
        """FILM IT for one Section (SHORTS' button, the phone): it and its song's other Sections."""
        lib = self._library()
        s = next((x for x in lib if x["id"] == section_id), None)
        if s is None:
            cur = practice.current_id()
            s = next((x for x in lib if x["id"] == cur), lib[0] if lib else None)
        if s is None:
            self._set(open=True, sections=[], section="", name="", message="No Sections yet: make one in STUDIO")
            return
        self._open(s["id"], "", [x for x in lib if x["record"] == s["record"]])

    @Slot(str)
    def choose(self, section_id):
        if self.filming_now() or section_id == self._state["section"]:
            return
        s = next((x for x in self._library() if x["id"] == section_id), None)
        if s is not None:
            self._disarm()
            self._set(section=s["id"], name=s["name"], message="")
            self.check()

    @staticmethod
    def _library():
        try:
            return practice.library()
        except OSError:
            return []

    @staticmethod
    def _has_keeper(s):
        return (practice.SECTION.with_name("takes") / practice.slug(s["name"]) / "keeper").is_symlink()

    def _open(self, sid, song, sections):
        name = next((x["name"] for x in sections if x["id"] == sid), sid)
        rows = [{"id": x["id"], "name": x["name"], "seconds": round(filming.short_seconds(x), 1),
                 "keeper": self._has_keeper(x)} for x in sections]
        if sid != self._state["section"]:
            self._disarm()
        if not self.filming_now():
            self._result = False
        self._set(open=True, song=song, sections=rows, section=sid, name=name, message="", handoff_in=None,
                  view="session" if self._result else "preflight")
        self._listen()
        self.check()
        self._recheck.start()
        self._poll.setInterval(500)  # open: twice a second again (D98)

    @Slot()
    def close(self):
        """The panel closes: the tuner stops, an armed session disarms. A session filming goes on."""
        self._recheck.stop()
        self._stop_tuner()
        self._disarm()
        self._handoff_at = None
        if self._state["open"]:
            self._set(open=False, handoff_in=None)

    # ---------------------------------------------------------------- the pre-flight
    @Slot()
    def check(self):
        """Run the pre-flight (again). The Qt side's readings now; the cameras, disk and input on a thread."""
        if self.filming_now() or not self._state["section"]:
            return
        if self._thread is not None and self._thread.is_alive():
            self._again = True
            return
        self._again = False
        self._set(checking=True)
        sid = self._state["section"]
        # the paths are read here, on the Qt thread: the thread never reads a global that changes under it
        where = (practice.SECTION, practice.library_dir(), self.thumbs)
        self._thread = threading.Thread(target=self._preflight, args=(sid, where), daemon=True, name="film-preflight")
        self._thread.start()

    def _tick_check(self):
        if self._state["open"] and not self.filming_now():
            self.check()

    def _preflight(self, sid, where):
        section_path, library, thumbs = where
        t0 = time.monotonic()
        out = {"section_id": sid, "section": None, "section_error": "", "specs": [], "shots": {}, "refs": {}}
        try:
            out["section"] = practice.load_section(library / f"{sid}.json")
        except practice.SectionError as e:
            out["section_error"] = str(e)
        try:
            out["specs"] = json.loads(section_path.with_name("angles.json").read_text())
        except FileNotFoundError:
            out["specs"] = []
        except (OSError, ValueError) as e:
            out["specs_error"] = str(e)
        shots = {}

        def one(spec):
            name = spec.get("name") or "angle"
            shots[name] = filming.snapshot(spec, thumbs / f"{name}.jpg", self.shoot)
        threads = [threading.Thread(target=one, args=(s,), daemon=True) for s in out["specs"]]
        for t in threads:  # every camera at once: a silent phone doesn't hold up the others
            t.start()
        for t in threads:
            t.join(15)
        out["shots"] = shots
        out["refs"] = filming.framing_refs(section_path.with_name("takes"))
        try:
            out["free"] = shutil.disk_usage(section_path.parent if section_path.parent.exists() else Path.home()).free
        except OSError:
            out["free"] = None
        got = filming.recent_pass(section_path)
        stats = filming.di_stats(got[0]) if got else None
        out["di"] = dict(stats, age_s=got[1]) if stats else None
        out["ms"] = round((time.monotonic() - t0) * 1000)
        self._done.emit(out)

    def _on_done(self, out):
        if out["section_id"] != self._state["section"]:
            self._set(checking=False)
            return self.check()
        self._readings = out
        self._assemble(checking=False, checked_ms=out.get("ms"))
        if self._again:
            self.check()

    def _assemble(self, **kw):
        """Every check from the last readings and what the Qt side knows now."""
        r = self._readings
        if not r:
            return self._set(**kw)
        s = r.get("section")
        checks = [filming.check_section(s, r.get("section_error", ""))]
        p = self._practice()
        take = getattr(p, "take", None) if p is not None else None
        plan = bool(p is not None and p._plan_running())
        checks.append(filming.check_rig(self.router() is not None, take, plan))
        specs = r.get("specs") or []
        if r.get("specs_error"):
            checks.append(filming.check("cameras", "Cameras", filming.FAIL, f"angles.json: {r['specs_error']}",
                                        "Film, Cameras: save the cameras again"))
        elif not specs:
            checks.append(filming.check_no_cameras())
        for spec in specs:
            name = spec.get("name") or "angle"
            c = filming.check_camera(spec, r["shots"].get(name) or {"ok": False, "why": "no answer"}, r["refs"].get(name))
            c["thumb"] = _url(c.get("thumb"))
            checks.append(c)
        if s is not None and r.get("free") is not None:
            checks.append(filming.check_disk(r["free"], float(s["end"]) - float(s["cue"]), specs))
        events = list(getattr(getattr(self.health, "log", None), "events", None) or [])
        load = ((getattr(self.health, "state", None) or {}).get("audio") or {}).get("load")
        checks.append(filming.check_drops(events, time.time(), load))
        checks.append(self._tuning_check())
        checks.append(filming.check_di(r.get("di"), self._strum_db))
        checks.append(filming.check_remote(getattr(self.remote, "state", None)))
        v = filming.verdict(checks)
        self._set(checks=checks, verdict=v, **kw)
        self._arm(v)

    def _tuning_check(self):
        try:
            names = list(self.tuning())
        except Exception:  # noqa: BLE001 - the JP70's
            names = "B E A D G B E".split()
        return filming.check_tuning(filming.tuning_readings(self._tune), names, listening=self._tuner is not None)

    # ---------------------------------------------------------------- the tuner (open strings)
    def _listen(self):
        """GuitarMood's tuner on the guitar input while the panel's open (unless SW10's is on: its
        readings come here anyway). Only with the rig live: it reads the rig's input."""
        if self._tuner is not None or self.router() is None:
            return
        self._tune, self._strum_db = {}, None
        cls = self.tuner_cls
        if cls is None:
            from . import tuner
            cls = tuner.Tuner
        try:
            self._tuner = cls(self._tuned.emit, tuning=" ".join(self.tuning())).start()
        except Exception as e:  # noqa: BLE001 - the check says it wasn't heard
            self._tuner = None
            self._set(message=f"Tuner: {e}")
            return
        self._tuner_until = time.monotonic() + TUNE_LISTEN_S

    def _stop_tuner(self):
        t, self._tuner = self._tuner, None
        if t is not None:
            t.stop()

    @Slot("QVariantMap")
    def tuner_reading(self, reading):
        """One tuner reading (this panel's tuner, or SW10's through the Bridge)."""
        if not reading or reading.get("error"):
            if reading and reading.get("error") and self._tuner is not None:
                self._stop_tuner()
            return
        filming.fold_tuning(self._tune, reading)
        if reading.get("pitched") and reading.get("level_db") is not None:
            self._strum_db = max(self._strum_db if self._strum_db is not None else -200.0, float(reading["level_db"]))
        names = list(self.tuning()) if self._tuner is not None else None
        if self._tuner is not None and (len(filming.tuning_readings(self._tune)) >= len(names or [])
                                         or time.monotonic() > self._tuner_until):
            self._stop_tuner()  # every string heard (or long enough): no capture left running
        self._tune_dirty = True
        if time.monotonic() - self._tune_emit >= TUNE_EMIT_S:
            self._tune_redraw()

    def _tune_redraw(self):
        """The tuning check again from the readings so far (throttled; _tick draws the last of a burst)."""
        if self._tune_dirty and self._readings and self._state["open"]:
            self._tune_dirty, self._tune_emit = False, time.monotonic()
            self._assemble()

    # ---------------------------------------------------------------- the session
    def _inject(self, arg):
        r = self.router()
        if r is None:
            return False
        r.inject(("shorts", "film", arg))
        return True

    def _arm(self, v):
        """Armed while the panel is open and the pre-flight passes: SW4 starts the session."""
        sid = self._state["section"]
        if self.filming_now():
            return
        if self._state["open"] and v["can_start"] and sid and self._armed != sid:
            if self._inject(f"arm:{sid}"):
                self._armed = sid
        elif (not v["can_start"] or not self._state["open"]) and self._armed:
            self._disarm()

    def _disarm(self):
        if self._armed and not self.filming_now():
            self._inject("disarm")
        self._armed = ""

    @Slot()
    def start(self):
        if self.filming_now():
            return
        v = self._state["verdict"]
        if not self._readings or self._state["checking"] and not v.get("can_start"):
            return self._set(message="The pre-flight is still checking")
        if not v.get("can_start"):
            return self._set(message=f"{v['fails']} to fix first: each says how")
        self._recheck.stop()
        self._stop_tuner()
        if not self._inject(f"start:{self._state['section']}"):
            return self._set(message="The rig isn't running")
        self._armed = ""
        self._handed = ""
        self._result = True
        self._set(message="", handoff_in=None, view="session")

    @Slot()
    def stop(self):
        self._inject("stop")

    @Slot()
    def next(self):
        self._inject("next")

    def _tick(self):
        """Twice a second: the session as it stands, the hand-off countdown."""
        self._tune_redraw()
        f = self._session()
        if f is not None and f.state != "armed":
            st = f.status()
        elif self._state["open"]:  # no live session: the last one on disk for this Section (after a restart)
            now = time.monotonic()
            if now - self._read_at >= 2.0 or (self._state["session"] or {}).get("live"):
                self._read_at = now
                st = filming.last_status()
                if st is not None and st.get("section") != self._state["section"]:
                    st = None
            else:
                st = self._state["session"]
        else:
            st = None
        if self.filming_now():
            self._result = True
        if st is not None and st.get("state") == "done" and st.get("keeper") and st.get("live") \
                and st["keeper"]["dir"] != self._handed:
            self._handed = st["keeper"]["dir"]
            self._save_framing(st["keeper"]["dir"])
            self._handoff_at = time.monotonic() + self.handoff_s
        left = None if self._handoff_at is None else max(0.0, self._handoff_at - time.monotonic())
        shown = None if left is None or left <= 0 else round(left)
        view = "session" if self._result else "preflight"
        if st != self._state["session"] or shown != self._state["handoff_in"] or view != self._state["view"]:
            self._set(session=st, handoff_in=shown, view=view)
        if left is not None and left <= 0:
            self.handoff()
        # nothing open, filming or handing off: look every 2 s (a session the pedal starts), not twice a second (D98)
        quiet = not self._state["open"] and f is None and self._handoff_at is None and self._tuner is None
        self._poll.setInterval(2000 if quiet else 500)

    def _save_framing(self, take_dir):
        thumbs = {k: v.get("thumb") for k, v in (self._readings.get("shots") or {}).items() if v.get("ok")}
        try:
            filming.save_framing(take_dir, thumbs)
        except OSError:
            pass

    @Slot()
    def handoff(self):
        """The keeper goes to TAKES (and render QC / preview / UPLOAD after it, D77)."""
        self._handoff_at = None
        st = self._state["session"] or {}
        k = st.get("keeper")
        if k and k.get("dir"):
            self.keeperReady.emit(k["dir"], st.get("section") or "")

    @Slot()
    def settle(self):
        """The other Takes go to the trash once the keeper's Short passed its check (filming.settle), off the Qt thread."""
        if self._closed:
            return
        path = practice.SECTION  # read here, on the Qt thread

        def run():
            said = []
            gone = filming.settle(path, said.append)
            self._settled.emit((len(gone), next((t for t in said if "stay" in t), "")))
        threading.Thread(target=run, daemon=True, name="film-settle").start()

    def _on_settled(self, result):
        n, stay = result
        if stay:
            self._set(message=stay)
        elif n:
            self._set(message=f"The Short passed its check: {n} other Take{'s are' if n != 1 else ' is'} in the trash")

    # ---------------------------------------------------------------- the phone (remote.py)
    def brief(self):
        """What the phone shows: the pre-flight (no thumbnails, no paths) and the session."""
        st = self._state
        se = st.get("session")
        return {"open": bool(st["open"]), "section": st["section"], "name": st["name"],
                "sections": [{k: x[k] for k in ("id", "name", "seconds", "keeper")} for x in st["sections"]],
                "checks": [{k: c.get(k, "") for k in ("id", "label", "level", "detail", "fix")} for c in st["checks"]],
                "verdict": st["verdict"], "checking": bool(st["checking"]), "message": st["message"], "view": st["view"],
                "session": {k: v for k, v in se.items() if k not in ("takes", "keeper", "job")} |
                {"takes": [{k: t.get(k) for k in ("n", "state", "score", "clean", "dropped")} for t in se.get("takes") or []],
                 "keeper": {k: (se.get("keeper") or {}).get(k) for k in ("n", "score", "clean")} if se.get("keeper") else None,
                 "job": {k: (se.get("job") or {}).get(k) for k in ("state", "progress", "note")} if se.get("job") else None}
                if se else None}

    def act(self, arg):
        """The phone's ("film", arg): open[:ID], check, start, stop, next, close. -> {"ok", "error"}."""
        cmd, _, sid = str(arg or "").partition(":")
        if cmd == "open":
            self.filmSection(sid)
        elif cmd == "check":
            self.check()
        elif cmd == "close":
            self.close()
        elif cmd in ("start", "stop", "next"):
            if self.router() is None:
                return {"ok": False, "error": "The rig isn't running: open it in GuitarMood"}
            if cmd == "start":
                if not self._state["open"]:
                    return {"ok": False, "error": "Open FILM IT first: the pre-flight runs before the Takes"}
                self.start()
                if self._state["message"]:
                    return {"ok": False, "error": self._state["message"]}
            else:
                getattr(self, cmd)()
        else:
            return {"ok": False, "error": f"film: {arg!r}?"}
        return {"ok": True, "error": ""}

    @Slot()
    def shutdown(self):
        self._closed = True
        self._recheck.stop()
        self._poll.stop()
        self._settler.stop()
        self._first_settle.stop()
        if self._thread is not None:
            self._thread.join(5)  # a pre-flight in flight finishes (its snapshots are bounded by their timeouts)
        self._stop_tuner()
