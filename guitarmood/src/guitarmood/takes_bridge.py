"""GuitarMood's TAKES view: every Take of the Shorts, heard and watched, kept or deleted, rendered
into its Short and published (render.py, experiments D58; youtube.py).

render.py and youtube.py run as their own uv scripts (librosa and Google's client live there,
not in GuitarMood): the mastered preview and the upload are subprocesses, read line by line.
Rendering itself is a job of studio's queue, made while the rig is closed.

The SHORT preview (experiments D77) is one Take's Short: its shots, qc.py's verdict with a fix for
each problem, the title, description and tags it uploads with (editable), and UPLOAD, always
private. A Short that failed QC, or wasn't checked for its last render, uploads only after "upload
anyway". openShort(take_dir) is the seam other views call (FILM IT, after it keeps a Take).

The cut (D101): HOOK FIRST (the default: the Take's best 1-2 s, then the Section, looping) or
STRAIGHT, the tab on or off, and THREE CUTS (straight, hook, tab) for title and A/B tests; each is a
take.json "short" option and renders again. A QC fix that's a render setting ("render_with") is
one tap: renderWith sets it and renders.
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
import qc  # noqa: E402
import render  # noqa: E402
import youtube  # noqa: E402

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
            "qc": qc_brief(qc.load(d)) if t.get("short") else None,
            "youtube": {"url": yt.get("url", ""), "privacy": yt.get("privacy", "private"),
                        "comment": bool(yt.get("comment_id")), "thumbnail": bool(yt.get("thumbnail"))} if yt else None}


def qc_brief(q):
    """A verdict for a TAKES row (and the phone): {"state": "ok"|"warn"|"fail"|"stale"|"none", "line"}."""
    if not q:
        return {"state": "none", "line": "not checked"}
    if q.get("stale"):
        return {"state": "stale", "line": "checked before the last render: CHECK again"}
    state = "fail" if not q.get("ok") else "warn" if q.get("warnings") else "ok"
    return {"state": state, "line": qc.summary(q)}


def _short_job(d):
    j = render.studio.job(render.job_id(d))
    if not j:
        return None
    return {"state": j.get("state", ""), "progress": j.get("progress") or 0, "note": j.get("note") or "",
            "error": (j.get("error") or "")[-300:]}


def short_view(take_dir):
    """The SHORT preview of one Take, for QML: the Short, its shots, its QC, what it uploads as."""
    d = Path(take_dir)
    info = json.loads((d / "take.json").read_text())
    s = info.get("section") or {}
    short = d / "short.mp4"
    q = qc.load(d) if short.is_file() else None
    try:
        yt = json.loads((d / "youtube.json").read_text())
    except (OSError, ValueError):
        yt = None
    try:
        meta, meta_error = youtube.fill(d)
    except (youtube.YouTubeError, OSError, ValueError) as e:
        meta, meta_error = {"title": "", "description": "", "tags": []}, str(e)
    angles = [n for n, v in (info.get("angles") or {}).items() if v]
    checks = []
    for c in (q or {}).get("checks") or []:
        checks.append({k: c.get(k) for k in ("id", "label", "level", "detail", "fix", "fix_kind", "angle", "at")}
                      | {"value": "" if c.get("value") is None else str(c.get("value")),
                         "button": c.get("button") or "", "set": json.dumps(c["set"]) if c.get("set") else ""})
    shots = [{"start": x["start"], "end": x["end"], "angle": x["angle"], "frame": _url(d / x["frame"]) if x.get("frame") else ""}
             for x in (q or {}).get("shots") or []]
    try:
        report = json.loads((d / "short.json").read_text()) if short.is_file() else {}
    except (OSError, ValueError):
        report = {}
    opts = render.options(info)
    cut = report.get("cut") or {}
    hook = cut.get("hook") or {}
    try:
        tc = json.loads((d / "cuts" / "cuts.json").read_text())
    except (OSError, ValueError):
        tc = None
    return {"dir": str(d), "name": s.get("name") or d.parent.name, "take": info.get("take") or 0,
            "options": {"cut": opts["cut"], "tab": opts["tab"] not in (False, "off", 0, None), "cuts": bool(opts.get("cuts")),
                        "hook_rank": int(opts.get("hook_rank") or 0)},
            "cut": {"kind": cut.get("kind", "plain" if report else ""),
                    "hook": f"{hook['start']:.1f}-{hook['end']:.1f} s" if hook else "",
                    "tab": bool(report.get("tab")), "encoder": (report.get("encoder") or {}).get("kind", "")},
            "test_cuts": {"cuts": [{"name": c["name"], "file": c["file"], "thumb": _url(c.get("thumb")), "seconds": c.get("duration") or 0}
                                   for c in tc.get("cuts") or [] if Path(c.get("file", "")).is_file()],
                          "titles": tc.get("titles") or []} if tc else None,
            "short": str(short) if short.is_file() else "", "thumb": _url(d / "thumb.jpg") if (d / "thumb.jpg").is_file() else "",
            "job": _short_job(d), "angles": angles, "skip": list(info.get("skip") or []),
            "qc": None if q is None else {"ok": bool(q.get("ok")), "stale": bool(q.get("stale")), "checked": q.get("checked", ""),
                                          "problems": q.get("problems") or [], "warnings": q.get("warnings") or [],
                                          "summary": qc.summary(q), "checks": checks,
                                          "passed": len([c for c in checks if c["level"] == "ok"])},
            "shots": shots,
            "meta": {"title": meta.get("title", ""), "description": meta.get("description", ""),
                     "tags": ", ".join(meta.get("tags") or [])},
            "meta_error": meta_error, "edited": (d / "upload.json").is_file(),
            "youtube": {"url": yt.get("url", ""), "privacy": yt.get("privacy", "private")} if yt else None}


def needs_confirm(view):
    """UPLOAD asks again unless the Short was checked, for this render, and nothing failed."""
    q = view.get("qc")
    return q is None or q["stale"] or not q["ok"]


class Takes(QObject):
    changed = Signal()
    openRequested = Signal()        # openShort: the window opens TAKES on the SHORT preview
    _said = Signal(str)
    _heard = Signal(str, str)      # take dir, preview.wav (or "" and the error in the message)
    _status = Signal(object)        # youtube.py status
    _busy = Signal(str, str)        # take dir, what it's doing ("" = done)

    def __init__(self, stop_practice=None, parent=None):
        super().__init__(parent)
        self.stop_practice = stop_practice or (lambda: None)
        self._state = {"takes": [], "section": "", "playing": "", "busy": {}, "message": "", "youtube": None,
                       "confirm": "", "short": {}, "upload_confirm": ""}
        self._short_dir = ""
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
        self.closeShort()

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
        if self._short_dir:
            self._refresh_short()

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
            self._set(confirm=take_dir, message="Press again: this Take and its Short go to the trash")
            return
        if self._state["playing"] == take_dir:
            self.stop()
        try:
            render.delete(take_dir)
        except (OSError, render.RenderError) as e:
            self._set(confirm="", message=f"Delete: {e}")
            return
        self._set(confirm="", message="In the trash: your file manager can put it back")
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
        self._say("Rendering: it runs while the rig is closed (it pauses whenever the rig starts)")
        self.refresh()

    # ---------------------------------------------------------------- the SHORT preview (D77)
    @Slot(str)
    def openShort(self, take_dir):
        """The hand-off seam: show this Take's Short, its QC and UPLOAD (FILM IT calls it after it
        keeps the best Take and queues its render; TAKES' SHORT button too). Opens TAKES if needed;
        a Short still rendering shows its progress until it lands."""
        d = Path(take_dir).expanduser()
        if not (d / "take.json").is_file():
            self._say(f"Not a Take: {d}")
            return
        self._short_dir = str(d)
        self._set(upload_confirm="", message="")
        self._refresh_short()
        self.openRequested.emit()
        if not self._poll.isActive():
            self._poll.start()

    @Slot()
    def closeShort(self):
        self._short_dir = ""
        if self._state["short"] or self._state["upload_confirm"]:
            self._set(short={}, upload_confirm="")

    def _refresh_short(self):
        try:
            view = short_view(self._short_dir)
        except (OSError, ValueError) as e:
            self._short_dir = ""
            self._set(short={}, message=f"Short: {e}")
            return
        view["checking"] = ("check:" + self._short_dir) in self._state["busy"]
        view["uploading"] = self._state["busy"].get(self._short_dir, "")
        self._set(short=view)

    @Slot(str, str)
    def setMeta(self, key, value):
        """An edit to the title, description or tags (tags: comma-separated), kept in <take>/upload.json."""
        if not self._short_dir or key not in youtube.EDITABLE:
            return
        path = Path(self._short_dir) / "upload.json"
        try:
            edits = json.loads(path.read_text())
        except (OSError, ValueError):
            edits = {}
        if (self._state["short"].get("meta") or {}).get(key) == value:
            return
        edits[key] = value
        tmp = path.with_name(".upload.json.tmp")
        tmp.write_text(json.dumps(edits, indent=1, ensure_ascii=False) + "\n")
        tmp.replace(path)
        self._refresh_short()

    @Slot()
    def resetMeta(self):
        """Back to what the song's tags say."""
        if self._short_dir:
            (Path(self._short_dir) / "upload.json").unlink(missing_ok=True)
            self._refresh_short()

    @Slot(str, bool)
    def upload(self, take_dir, anyway=False):
        """UPLOAD (private). A Short that failed QC, or wasn't checked for this render, asks first:
        the first press sets upload_confirm, and only `anyway` uploads it."""
        try:
            view = short_view(take_dir)
        except (OSError, ValueError) as e:
            self._say(f"Upload: {e}")
            return
        take_dir = view["dir"]  # one spelling (no trailing slash) for upload_confirm and busy
        if not view["short"]:
            self._say("No Short yet: it's still rendering")
            return
        if view["youtube"]:
            self._say(f"Already uploaded: {view['youtube']['url']}")
            return
        if view["meta_error"]:
            self._say(f"Fix the title, description or tags first: {view['meta_error']}")
            return
        if needs_confirm(view) and not anyway:
            q = view["qc"]
            why = ("it wasn't checked" if q is None else "it was checked before the last render" if q["stale"]
                   else f"The check found {len(q['problems'])} problem{'s' if len(q['problems']) != 1 else ''}: " + "; ".join(q["problems"]))
            self._set(upload_confirm=take_dir, message=f"Upload anyway? {why}. It goes up private either way.")
            return
        self._set(upload_confirm="")
        self.publish(take_dir)

    @Slot()
    def cancelUpload(self):
        if self._state["upload_confirm"]:
            self._set(upload_confirm="", message="")

    @Slot(str)
    def recheck(self, take_dir):
        """QC again (qc.py check, idle priority; it waits while the rig is live)."""
        key = "check:" + take_dir
        if key in self._state["busy"]:
            return
        self._busy.emit(key, "checking…")

        def run():
            out = subprocess.run([*qc.quiet(), "uv", "run", "--quiet", str(ROOT / "qc.py"), "check", take_dir],
                                 capture_output=True, text=True, timeout=1800, env={**os.environ, **qc.QUIET_ENV})
            self._busy.emit(key, "")
            lines = [x for x in (out.stdout or "").splitlines() if x.startswith(("OK", "NOT OK"))]
            err = (out.stderr or "").strip().splitlines()
            self._said.emit(f"Checked: {lines[-1]}" if lines else f"Check: {err[-1] if err else 'qc.py failed'}")
        threading.Thread(target=run, daemon=True, name="takes-qc").start()

    @Slot(str, str)
    def renderWith(self, take_dir, settings):
        """A fix or a choice that's a render setting (D101): take.json "short" options (a JSON object,
        e.g. {"cut": "plain"}, {"hook_rank": 1}, {"tab": "off"}, {"cuts": true}), then render again."""
        try:
            change = json.loads(settings) if isinstance(settings, str) else dict(settings)
            if not isinstance(change, dict):
                raise ValueError("not a setting")
            d = render._take_dir(take_dir)
            info = render._info(d)
            info["short"] = {**(info.get("short") or {}), **change}
            render._write_info(d, info)
        except (OSError, ValueError, render.RenderError) as e:
            self._say(f"Render: {e}")
            return
        self.renderShort(take_dir)
        words = {"cut": lambda v: "hook first" if v == "hook" else "straight", "tab": lambda v: "with the tab" if v not in ("off", False) else "without the tab",
                 "hook_rank": lambda v: f"on hook {int(v) + 1}", "cuts": lambda v: "with the three test cuts" if v else "without the test cuts"}
        said = ", ".join(words[k](v) for k, v in change.items() if k in words)
        self._say(f"Rendering again{(' ' + said) if said else ''} (while the rig is closed); it's checked again when it's done")

    @Slot(str)
    def watchFile(self, path):
        """One of the test cuts (cuts/*.mp4), in a window like WATCH."""
        p = Path(path)
        if p.suffix != ".mp4" or p.parent.name != "cuts" or not p.is_file():
            self._say("No such cut")
            return
        self.stop()
        self.stop_practice()
        args, env = ao()
        try:
            self._video = subprocess.Popen(["mpv", "--no-config", "--force-window=immediate", "--keep-open=no",
                                            f"--title=GuitarMood · {p.stem} cut", *args, str(p)], env={**os.environ, **env},
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                                           start_new_session=True)
        except OSError as e:
            self._say(f"Couldn't play it: {e}")
            return
        self._set(playing=str(p))
        self._clock.start()

    @Slot(str, str, bool)
    def renderWithout(self, take_dir, angle, without=True):
        """A fix that's a render setting: render again without (or with again) one Angle (take.json "skip")."""
        try:
            d = render._take_dir(take_dir)
            info = render._info(d)
            skip = [a for a in (info.get("skip") or []) if a != angle] + ([angle] if without and angle else [])
            usable = [a for a, v in (info.get("angles") or {}).items() if v and a not in skip and a not in (info.get("dropped") or [])]
            if not usable:
                self._say(f"Can't leave out the {angle.title()} camera: no other camera would be left")
                return
            info["skip"] = skip
            render._write_info(d, info)
        except (OSError, ValueError, render.RenderError) as e:
            self._say(f"Render: {e}")
            return
        self.renderShort(take_dir)
        if angle:
            self._say(f"Rendering again {'without' if without else 'with'} the {angle.title()} camera "
                      "(while the rig is closed); it's checked again when it's done")

    # ---------------------------------------------------------------- YouTube
    def _check_youtube(self):
        def run():
            if (fake := os.environ.get("GUITARMOOD_YOUTUBE_STATUS")) is not None:  # snapshots: no call to Google
                out = subprocess.CompletedProcess([], 0, fake, "")
            else:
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
        elif self._short_dir:
            self._refresh_short()

    def shutdown(self):
        """App closing: the players stop. An upload in flight finishes on its own (youtube.py writes
        youtube.json after each step, and `youtube.py finish` completes any step left)."""
        self.close()
