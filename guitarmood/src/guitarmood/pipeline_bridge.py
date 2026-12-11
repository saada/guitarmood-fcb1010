"""The PIPELINE panel's bridge (experiments D75): pipeline.snapshot() for QML and the phone, re-read
every few seconds while it's open (a stat walk when nothing changed), each song's cover art and title
read in the background, and the seams the next components plug into.

The seams (FILM IT is D76, the Short's preview with its check and UPLOAD is D77):
  filmIt(song_id)      the card's FILM IT. Calls `film(song_id)` when FILM IT is wired in (app.py sets
                       Pipeline.film); until then emits filmFallback(song, its first Section), and
                       Main.qml opens SHORTS on that Section, ready for SW4's Take.
  openShort(take_dir)  CHECK THE SHORT, FIX, UPLOAD (PRIVATE). Calls `preview(take_dir)` when the
                       preview is wired in (Pipeline.preview); until then emits previewFallback(take,
                       its Section's folder), and Main.qml opens TAKES on that Section.
"""

import threading
from pathlib import Path

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from . import covers
from .board import qr  # noqa: F401 - puts the rig repo on sys.path

import pipeline  # noqa: E402

OPEN_MS, CLOSED_MS = 3000, 20000  # closed: the phone's list stays this fresh


def cached_meta(path):
    """A song's title and artist if STUDIO (or the cover thread) already read its tags, else None:
    the UI thread never runs ffprobe for the board."""
    import studio
    try:
        st = Path(path).stat()
    except OSError:
        return None
    return studio._META.get((str(path), st.st_mtime_ns, st.st_size))


def read_meta(path):
    import studio
    try:
        return studio.meta(path)
    except Exception:  # noqa: BLE001 - shown by its id
        return None


class Pipeline(QObject):
    changed = Signal()
    filmFallback = Signal(str, str)      # song id, its first Section: FILM IT isn't wired in yet
    previewFallback = Signal(str, str)   # take dir, its Section's takes/ folder: the preview isn't wired in yet
    said = Signal(str)
    _looked = Signal()                   # the cover thread is done

    def __init__(self, paths=None, plan=lambda: None, film=None, preview=None, art=True, parent=None):
        """paths: pipeline.Paths (None = the real ones); plan: () -> TODAY'S PLAN's {"main", "state"};
        film / preview: FILM IT's and the Short preview's entry points, once they exist; art: read
        covers and titles in the background (tests: off)."""
        super().__init__(parent)
        self.paths, self.plan, self.film, self.preview = paths, plan, film, preview
        self.art = art
        self._data = {"songs": [], "lanes": [{"key": k, "title": t, "count": 0} for k, t in pipeline.STAGES],
                      "next": None, "counts": {"songs": 0, "public": 0, "ready": 0}}
        self._open, self._read = False, False
        self._looking = None
        self._tried = set()
        self._looked.connect(self.refresh)
        self._timer = QTimer(self, interval=CLOSED_MS, timeout=self.refresh)
        self._timer.start()

    # ---------------------------------------------------------------- reading
    @Slot()
    def refresh(self):
        try:
            plan = self.plan() or None
        except Exception:  # noqa: BLE001 - the board without the plan's hint
            plan = None
        try:
            snap = pipeline.snapshot(self.paths, meta=cached_meta if self.art else None, plan=plan)
        except OSError as e:
            self.said.emit(f"Pipeline: {e}")
            return
        self._read = True
        songs, todo = [], []
        for c in snap["songs"]:
            cover = covers.song_cover(c["record"]) if self.art else None
            if self.art and (cover is None or cached_meta(c["record"]) is None) and c["record"] not in self._tried:
                todo.append(c["record"])
            songs.append({**c, "cover": cover.as_uri() if cover else ""})
        data = {**snap, "songs": songs}
        if data != self._data:
            self._data = data
            self.changed.emit()
        if todo:
            self._look(todo)

    def _look(self, records):
        """Tags and embedded cover art, read once per song on a worker thread (ffprobe, ffmpeg)."""
        if self._looking is not None and self._looking.is_alive():
            return
        self._tried.update(records)

        def run():
            for r in records:
                read_meta(r)
                if not covers.song_cover_tried(r):
                    covers.extract_song_cover(r)
            self._looked.emit()  # queued onto the Qt thread
        self._looking = threading.Thread(target=run, daemon=True, name="pipeline-art")
        self._looking.start()

    @Slot(bool)
    def setOpen(self, is_open):
        self._open = bool(is_open)
        self._timer.setInterval(OPEN_MS if is_open else CLOSED_MS)
        if is_open:
            self.refresh()

    @Property("QVariantMap", notify=changed)
    def data(self):
        return self._data

    def rows(self):
        """The phone's list (remote.py): song, stage, next."""
        if not self._read:
            self.refresh()
        return pipeline.brief(self._data)

    # ---------------------------------------------------------------- the seams
    @Slot(str)
    def filmIt(self, song_id):
        """FILM IT for a song (D76 implements it: set Pipeline.film)."""
        card = next((c for c in self._data["songs"] if c["id"] == song_id), None)
        if self.film is not None:
            self.film(song_id)
        else:
            first = card["gate"]["sections"][0]["id"] if card and card["gate"]["sections"] else ""
            self.filmFallback.emit(song_id, first)

    @Slot(str)
    def openShort(self, take_dir):
        """The Short's preview: its check, its fixes, its UPLOAD (D77 implements it: set Pipeline.preview)."""
        if self.preview is not None:
            self.preview(take_dir)
        else:
            self.previewFallback.emit(take_dir, Path(take_dir).parent.name)

    @Slot()
    def shutdown(self):
        self._timer.stop()
