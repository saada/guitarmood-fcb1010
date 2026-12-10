"""GuitarMood's TAKES view: every Take of the Shorts, heard and watched, kept or deleted, rendered
into its Short and published (render.py, experiments D58; youtube.py).

render.py and youtube.py run as their own uv scripts (librosa and Google's client live there,
not in GuitarMood): the mastered preview and the upload are subprocesses, read line by line.
Rendering itself is a job of studio's queue, made while the rig is closed.
"""

import json
import os
import signal
import subprocess
import threading
from pathlib import Path

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from .board import qr  # noqa: F401 - puts the rig repo on sys.path

import practice  # noqa: E402
import render  # noqa: E402

ROOT = Path(render.__file__).resolve().parent
PREVIEW_GAIN_DB = -2.0  # the Short is mastered to -14 LUFS; Practice plays at -16 (D54)


def ao():
    if os.environ.get("GUITARMOOD_STUDIO_AO") == "null":
        return ["--ao=null"], {}
    return practice.jack_ao()


def _url(path):
    if not path:
        return ""
    p = Path(path)
    try:
        return f"file://{p}?{int(p.stat().st_mtime)}"
    except OSError:
        return ""


def describe(t):
    """One Take for QML: plain values only."""
    d = Path(t["dir"])
    try:
        yt = json.loads((d / "youtube.json").read_text())
    except (OSError, ValueError):
        yt = None
    job = t.get("job") or None
    report = t.get("report") or {}
    return {"dir": str(d), "name": t["name"], "section": t["section"], "take": t.get("take") or 0,
            "recorded": t.get("recorded") or d.name, "seconds": t.get("seconds") or 0,
            "keeper": bool(t.get("is_current_keeper")), "kept": bool(t.get("keeper")),
            "angles": sorted({k for k, v in (t.get("angles") or {}).items() if v} | set(t.get("dropped") or [])),
            "dropped": t.get("dropped") or [],
            "short": t.get("short") or "", "thumb": _url(t.get("thumb")),
            "preview": (d / "preview.wav").is_file(),
            "job": {"state": job.get("state", ""), "progress": job.get("progress") or 0, "note": job.get("note") or ""}
            if job else None,
            "warnings": list(report.get("warnings") or [])[:3],
            "youtube": {"url": yt.get("url", ""), "privacy": yt.get("privacy", "private"),
                        "comment": bool(yt.get("comment_id")), "thumbnail": bool(yt.get("thumbnail"))} if yt else None}


class Takes(QObject):
    changed = Signal()
    _said = Signal(str)
    _heard = Signal(str, str)      # take dir, preview.wav (or "" and the error in the message)
    _status = Signal(object)        # youtube.py status
    _busy = Signal(str, str)        # take dir, what it's doing ("" = done)

    def __init__(self, stop_practice=None, parent=None):
        super().__init__(parent)
        self.stop_practice = stop_practice or (lambda: None)
        self._state = {"takes": [], "section": "", "playing": "", "busy": {}, "message": "", "youtube": None,
                       "confirm": ""}
        self._player = self._video = None
        self._procs = {}
        self._poll = QTimer(self, interval=2000, timeout=self.refresh)
        self._clock = QTimer(self, interval=300, timeout=self._tick)
        self._said.connect(self._say)
        self._heard.connect(self._play_preview)
        self._status.connect(self._got_status)
        self._busy.connect(self._set_busy)

    @Property("QVariantMap", notify=changed)
    def state(self):
        return self._state

    def _set(self, **kw):
        self._state = {**self._state, **kw}
        self.changed.emit()

    def _say(self, text):
        self._set(message=text)

    # ---------------------------------------------------------------- the list
    @Slot(str)
    def open(self, section=""):
        self._set(section=section or "", confirm="", message="")
        self.refresh()
        self._poll.start()
        if self._state["youtube"] is None:
            self._check_youtube()

    @Slot()
    def close(self):
        self._poll.stop()
        self.stop()

    @Slot(str)
    def show(self, section):
        self._set(section=section or "", confirm="")
        self.refresh()

    @Slot()
    def refresh(self):
        try:
            ts = [describe(t) for t in render.takes(self._state["section"] or None)]
        except (OSError, ValueError) as e:
            ts = []
            self._say(f"Takes: {e}")
        self._set(takes=ts)

    # ---------------------------------------------------------------- hearing and watching
    @Slot(str)
    def hear(self, take_dir):
        """The Short's mastered sound (Backing + Rig Print + Dry Blend), made once, then played."""
        self.stop()
        self.stop_practice()
        self._busy.emit(take_dir, "mixing…")

        def run():
            out = subprocess.run(["nice", "-n", "19", "uv", "run", "--quiet", str(ROOT / "render.py"), "preview", take_dir],
                                 capture_output=True, text=True, timeout=600)
            self._busy.emit(take_dir, "")
            wav = Path(take_dir) / "preview.wav"
            if out.returncode != 0 or not wav.is_file():
                lines = (out.stderr or out.stdout or "").strip().splitlines()
                self._said.emit(f"Couldn't mix it: {lines[-1] if lines else 'render.py failed'}")
                self._heard.emit(take_dir, "")
            else:
                self._heard.emit(take_dir, str(wav))
        threading.Thread(target=run, daemon=True, name="takes-preview").start()

    def _play_preview(self, take_dir, wav):
        if not wav:
            return
        try:
            secs = render.wav_seconds(wav)
            self._player = practice.Mpv(wav, 0.0, secs, 1.0, PREVIEW_GAIN_DB, ao=ao(), loop=False)
        except (RuntimeError, OSError, ValueError, render.RenderError) as e:
            self._say(f"Couldn't play it: {e}")
            return
        self._set(playing=take_dir, message="")
        self._clock.start()

    @Slot(str)
    def watch(self, take_dir):
        """The Short itself, in a window, its sound in the headphones."""
        short = Path(take_dir) / "short.mp4"
        if not short.is_file():
            self._say("No Short yet: RENDER makes it")
            return
        self.stop()
        self.stop_practice()
        args, env = ao()
        try:
            self._video = subprocess.Popen(["mpv", "--no-config", "--force-window=immediate", "--keep-open=no",
                                            "--title=GuitarMood · Short", *args, str(short)], env={**os.environ, **env},
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                                           start_new_session=True)
        except OSError as e:
            self._say(f"Couldn't play it: {e}")
            return
        self._set(playing=take_dir)
        self._clock.start()

    @Slot()
    def stop(self):
        self._clock.stop()
        if self._player is not None:
            self._player.close()
            self._player = None
        if self._video is not None:
            if self._video.poll() is None:
                os.killpg(self._video.pid, signal.SIGTERM)
                try:
                    self._video.wait(2)
                except subprocess.TimeoutExpired:
                    os.killpg(self._video.pid, signal.SIGKILL)
            self._video = None
        if self._state["playing"]:
            self._set(playing="")

    def _tick(self):
        if (self._player is not None and not self._player.alive()) or (self._video is not None and self._video.poll() is not None):
            self.stop()

    # ---------------------------------------------------------------- deciding
    @Slot(str)
    def keep(self, take_dir):
        try:
            render.keep(take_dir)
        except (OSError, render.RenderError) as e:
            self._say(f"Keep: {e}")
            return
        self._say("Kept: this Take is the Section's keeper")
        self.refresh()

    @Slot(str)
    def remove(self, take_dir):
        """Twice: the first press asks."""
        if self._state["confirm"] != take_dir:
            self._set(confirm=take_dir, message="DELETE again to delete this Take for good (its Short too)")
            return
        if self._state["playing"] == take_dir:
            self.stop()
        try:
            render.delete(take_dir)
        except (OSError, render.RenderError) as e:
            self._set(confirm="", message=f"Delete: {e}")
            return
        self._set(confirm="", message="Deleted")
        self.refresh()

    @Slot()
    def cancelConfirm(self):
        if self._state["confirm"]:
            self._set(confirm="", message="")

    @Slot(str)
    def renderShort(self, take_dir):
        try:
            render.queue_render(take_dir, spawn=None if not os.environ.get("SHORTS_NO_WORKER") else (lambda: None))
        except (OSError, render.RenderError, ValueError) as e:
            self._say(f"Render: {e}")
            return
        self._say("Rendering: it runs while the rig is closed (it pauses whenever Qtractor starts)")
        self.refresh()

    # ---------------------------------------------------------------- YouTube
    def _check_youtube(self):
        def run():
            out = subprocess.run(["uv", "run", "--quiet", str(ROOT / "youtube.py"), "status"], capture_output=True,
                                 text=True, timeout=120)
            text = (out.stdout or "").strip()
            secret = Path(os.environ.get("GUITARMOOD_YOUTUBE", "~/.config/guitarmood/youtube")).expanduser() / "client_secret.json"
            self._status.emit({"signed_in": text.startswith("Signed in:"),
                               "channel": text.split(":", 1)[1].strip() if text.startswith("Signed in:") else "",
                               "client_secret": secret.is_file(), "detail": text or (out.stderr or "").strip()[-200:]})
        threading.Thread(target=run, daemon=True, name="takes-youtube").start()

    def _got_status(self, s):
        self._set(youtube=s)

    @Slot()
    def signIn(self):
        """youtube.py auth: Google's sign-in page opens in the browser."""
        self._busy.emit("youtube", "signing in…")

        def run():
            out = subprocess.run(["uv", "run", "--quiet", str(ROOT / "youtube.py"), "auth"], capture_output=True, text=True,
                                 timeout=600)
            self._busy.emit("youtube", "")
            lines = (out.stdout if out.returncode == 0 else out.stderr or "").strip().splitlines()
            self._said.emit(lines[-1] if lines else "")
            self._check_youtube()
        threading.Thread(target=run, daemon=True, name="takes-auth").start()

    @Slot(str)
    def publish(self, take_dir):
        """youtube.py publish: private upload, the playlist, the comment, the thumbnail."""
        yt = self._state["youtube"] or {}
        if not yt.get("signed_in"):
            self._say("Sign in to YouTube first")
            return
        if take_dir in self._procs:
            return
        self._busy.emit(take_dir, "uploading…")

        def run():
            p = subprocess.Popen(["uv", "run", "--quiet", str(ROOT / "youtube.py"), "publish", take_dir],
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, stdin=subprocess.DEVNULL)
            self._procs[take_dir] = p
            last = ""
            for line in p.stdout:
                line = line.strip()
                if line:
                    last = line
                    if line.split()[0] in ("upload", "playlist", "comment", "thumbnail", "processing"):
                        self._busy.emit(take_dir, line)
            err = p.stderr.read().strip().splitlines()
            p.wait()
            self._procs.pop(take_dir, None)
            self._busy.emit(take_dir, "")
            self._said.emit("Uploaded (private): pin the comment and make it public in the YouTube app" if p.returncode == 0
                            else f"Publish: {err[-1] if err else last or 'youtube.py failed'}")
        threading.Thread(target=run, daemon=True, name="takes-publish").start()

    def _set_busy(self, key, what):
        busy = dict(self._state["busy"])
        if what:
            busy[key] = what
        else:
            busy.pop(key, None)
        self._set(busy=busy)
        if not what:
            self.refresh()

    def shutdown(self):
        """App closing: the players stop. An upload in flight finishes on its own (youtube.py writes
        youtube.json after each step, and `youtube.py finish` completes any step left)."""
        self.close()
