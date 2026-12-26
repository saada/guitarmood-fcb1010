"""GuitarMood's phone remote: drive Practice from the phone at the pedalboard (experiments D67).

Off by default. SHORTS → PHONE turns it on: it serves one page (remote.html) and a small JSON API
on this laptop's LAN address, behind a random token that is new each time it's turned on. The
window shows the URL with its token as a QR code. A request without the token gets a 403.

The HTTP side is the standard library's ThreadingHTTPServer on its own threads. PySide6-Essentials
has no QtHttpServer, and an event stream per phone wants a thread anyway. Those threads never touch
Qt, Practice or the Takes. An action becomes a job that a queued signal runs on the Qt thread,
through the same objects the window uses: the Bridge's shortsAction (and so the router's one
Practice), and the TAKES view's keep and remove. The phone's state is a snapshot built on the Qt
thread, which the HTTP threads only serialize. FILM IT (filming_bridge, D76) adds its pre-flight and
session ("film" in the state) and the ("film", open[:ID]/check/start/stop/next/close) action.

PLAY and TONE (experiments D102): PLAY is the board at the pedal, the playing sound and every bank's
switches as big targets ("press", "BANK:SW" -> the Bridge's pressAt, the pedal's own messages); TONE
is the tone words for the playing sound (tone_bridge.ToneBridge: "tone_word", "tone_ab" a/b/toggle,
"tone_undo", "tone_reset"; "tone_open" as the tab opens, so it follows the playing preset). The
stem mixer's faders are ("mix", "part=0-100" / "reset").

  GET  /?t=TOKEN              the page
  GET  /api/state?t=TOKEN     the snapshot (JSON)
  GET  /api/events?t=TOKEN    Server-Sent Events: the snapshot each time it changes, a ping every 15 s
  POST /api/action?t=TOKEN    {"action": ..., "arg": ...} -> {"ok": bool, "error": str, "v": version}
  GET  /media/ID?t=TOKEN      a Take to hear on the phone (Range requests: Safari needs them)

  GUITARMOOD_REMOTE=1                 turn it on at start (snapshots, benches)
  GUITARMOOD_REMOTE_HOST / _PORT      bind here instead of the LAN address / port 8079
  GUITARMOOD_REMOTE_CACHE=DIR         the phone's copies of Takes (not ~/.cache/guitarmood/remote)
  GUITARMOOD_REMOTE_TOKEN=...         this token instead of a random one (benches and screenshots only)
"""

import hashlib
import hmac
import json
import os
import re
import secrets
import socket
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from .board import qr  # noqa: F401 - puts the rig repo on sys.path

import practice_coach  # noqa: E402
import qc  # noqa: E402
import render  # noqa: E402

from .takes_bridge import qc_brief  # noqa: E402

HERE = Path(__file__).resolve().parent
PAGE = HERE / "remote.html"
PORT = 8079
PING_S = 15.0
TAKES_SHOWN = 30
PASSES_SHOWN = 30
CACHE_KEPT = 12  # the phone's copies of Takes kept (m4a, ~1 MB a minute)
COLOR_KEYS = ("accent", "background", "dark_background", "darker_background", "lighter_background", "selection",
              "muted", "foreground", "dark_foreground", "bright_foreground", "red", "yellow", "green", "cyan",
              "magenta", "orange")

# what the phone may ask: Practice's own presses (no argument), and those with a fixed set of answers
PRESSES = ("practice", "slower", "faster", "next", "record", "discard", "drill")
CHOICES = {"click": ("off", "count-in", "on"), "trainer": ("on", "off"), "hear": ("song", "backing"),
           "plan": ("start", "next", "resume", "stop"),  # TODAY'S PLAN (D74)
           "guide": ("0", "25", "50", "100"), "hearfirst": ("on", "off")}  # the guide guitar, hear then play (D79)
MIX_PARTS = ("guitar", "drums", "bass", "vocals")  # the stem mixer's faders (practice.MIX_PARTS, D102)
TONE_FOLLOW_S = 600  # a phone that opened TONE keeps it following the playing preset this long


def plan_brief(st):
    """TODAY'S PLAN as the phone shows it (practice.plan_status, D74): the steps and their state, the
    step playing and when it ends (the laptop's clock: each message carries its "now"), the summary."""
    st = st or {}
    p = st.get("plan") or {}
    states = st.get("states") or []
    steps = [{"title": s.get("title", ""), "what": s.get("what", ""), "why": s.get("why", ""), "minutes": s.get("minutes"),
              "optional": bool(s.get("optional")), "take": bool(s.get("take")),
              "state": states[i] if i < len(states) else "todo"} for i, s in enumerate(p.get("steps") or [])]
    rc = st.get("recap") or {}
    return {"state": st.get("state", ""), "step": st.get("step", -1), "steps": steps, "minutes": p.get("minutes"),
            "main": p.get("main_name", ""), "note": p.get("note", ""), "left_s": st.get("left_s"), "ends_at": st.get("ends_at"),
            "counting": bool(st.get("counting")), "up": bool(st.get("up")), "played": st.get("played"),
            "recap": {"lines": rc.get("lines") or [], "bests": rc.get("bests") or []} if rc else None}


def lan_address():
    """This laptop's address on the LAN: the source address of the default route. Connecting a UDP
    socket sends nothing; the kernel only picks the route."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))  # TEST-NET-1: never reached
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def qr_rows(text):
    """The QR code of text as rows of "0"/"1" (no quiet zone: the window draws it)."""
    import segno
    code = segno.make(text, error="m", micro=False)
    return ["".join("1" if m else "0" for m in row) for row in code.matrix]


def take_id(take_dir):
    return hashlib.sha1(str(take_dir).encode()).hexdigest()[:12]


def media_of(t):
    """What the phone plays of a Take (a render.takes() entry) -> (kind, [sources], label) or None.
    The finished Short; else its mastered sound (preview.wav); else the Rig Print with the song as
    heard (the Record Print, sample-aligned); else the Rig Print alone."""
    d = Path(t["dir"])
    if t.get("short"):
        return "short", [t["short"]], "the Short"
    if (d / "preview.wav").is_file():
        return "mix", [str(d / "preview.wav")], "the Short's sound"
    audio = t.get("audio") or {}
    if audio.get("rig") and audio.get("record"):
        return "heard", [audio["rig"], audio["record"]], "as heard"
    if audio.get("rig"):
        return "guitar", [audio["rig"]], "guitar only"
    return None


def _youtube_url(take_dir):
    try:
        return json.loads((Path(take_dir) / "youtube.json").read_text()).get("url", "") or ""
    except (OSError, ValueError, AttributeError):
        return ""


def cache_dir():
    return Path(os.environ.get("GUITARMOOD_REMOTE_CACHE") or Path.home() / ".cache/guitarmood/remote")


_transcoding = threading.Lock()


def phone_copy(sources, run=subprocess.run):
    """An AAC copy of a Take's WAVs that any phone plays (two sources are mixed as recorded),
    cached by the sources' paths, sizes and times. Made as quiet background work (D66: idle
    scheduling, nice 19, one thread). -> its path."""
    key = hashlib.sha1(json.dumps([(s, os.path.getsize(s), os.path.getmtime(s)) for s in sources]).encode()).hexdigest()[:16]
    out = cache_dir() / f"{key}.m4a"
    with _transcoding:  # Safari asks for a file several times at once: make it once
        if out.is_file():
            return out
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(".tmp.m4a")
        mix = ["-filter_complex", "amix=inputs=2:duration=longest:normalize=0,alimiter=limit=0.9"] if len(sources) == 2 else []
        cmd = practice_coach.quiet(["ffmpeg", "-v", "error", "-nostdin", "-y", "-threads", "1",
                                    *[a for s in sources for a in ("-i", s)], *mix, "-vn", "-c:a", "aac", "-b:a", "160k",
                                    "-threads", "1", "-movflags", "+faststart", str(tmp)])
        r = run(cmd, capture_output=True, text=True, timeout=300, env=practice_coach.quiet_env())
        if r.returncode != 0 or not tmp.is_file():
            tmp.unlink(missing_ok=True)
            raise OSError(f"ffmpeg: {(r.stderr or '').strip()[-200:]}")
        tmp.replace(out)
        old = sorted(out.parent.glob("*.m4a"), key=lambda p: p.stat().st_mtime, reverse=True)[CACHE_KEPT:]
        for p in old:
            p.unlink(missing_ok=True)
        return out


def byte_range(header, size):
    """A Range header ("bytes=a-b", "bytes=a-", "bytes=-n") -> (start, end) inclusive, or None if
    absent or not satisfiable."""
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", (header or "").strip())
    if not m or size == 0 or (not m[1] and not m[2]):
        return None
    if not m[1]:
        n = int(m[2])
        return (max(0, size - n), size - 1) if n else None
    start = int(m[1])
    end = min(int(m[2]), size - 1) if m[2] else size - 1
    return (start, end) if start <= end else None


class Remote(QObject):
    """The phone remote. bridge: the window's Bridge (shorts, shortsAction, shortsChanged, colors,
    status); takes: the TAKES view (keep, remove, state); router(): the FCB router or None."""
    changed = Signal()             # QML: state
    _call = Signal(object)         # from an HTTP thread: a job for the Qt thread
    _clients = Signal(int)

    def __init__(self, bridge, takes, router=lambda: None, list_takes=None, parent=None):
        super().__init__(parent)
        self.bridge, self.takes, self.router = bridge, takes, router
        self.list_takes = list_takes or render.takes
        self._state = {"on": False, "url": "", "qr": [], "clients": 0, "error": ""}
        self._server = self._token = None
        self._snap, self._body, self._version = {}, None, 0
        self._takes, self._media = [], {}
        self.pipeline = None  # () -> the PIPELINE's songs in brief (pipeline_bridge.Pipeline.rows, D75)
        self._cond = threading.Condition()
        self._streams = 0
        self._call.connect(self._run)
        self._clients.connect(self._on_clients)
        bridge.shortsChanged.connect(self._shorts_changed)
        if hasattr(bridge, "themeChanged"):
            bridge.themeChanged.connect(self._publish)
        # while it's on: once a second, what no signal tells (Practice on or off, a Take's state)
        self._poll = QTimer(self, interval=1000, timeout=self._publish)
        self.film = None  # FILM IT's panel (filming_bridge.FilmIt, D76), once set_film() is called
        self.tone = None  # the tone words (tone_bridge.ToneBridge, D102), once set_tone() is called
        self._tone_open = 0.0
        if hasattr(bridge, "stateChanged"):
            bridge.stateChanged.connect(self._publish)  # PLAY: a press, here or on the pedal

    def set_film(self, film):
        """FILM IT's pre-flight and session go to the phone, and its ("film", ...) action to it."""
        self.film = film
        film.changed.connect(self._publish)

    def set_tone(self, tone):
        """TONE's words and A/B go to the phone, and its tone_* actions to it (D102)."""
        self.tone = tone
        tone.changed.connect(self._publish)

    # ---------------------------------------------------------------- the window's side
    @Property("QVariantMap", notify=changed)
    def state(self):
        return self._state

    def _set(self, **kw):
        self._state = {**self._state, **kw}
        self.changed.emit()

    def _on_clients(self, n):
        self._set(clients=n)

    @Slot(bool)
    def setOn(self, on):
        if on and self._server is None:
            self.start()
        elif not on and self._server is not None:
            self.stop()

    def start(self, host=None, port=None):
        given = host or os.environ.get("GUITARMOOD_REMOTE_HOST")
        host = given or lan_address()
        port = int(port if port is not None else os.environ.get("GUITARMOOD_REMOTE_PORT") or PORT)
        token = os.environ.get("GUITARMOOD_REMOTE_TOKEN") or secrets.token_urlsafe(16)
        try:
            server = make_server(self, host, port)
        except OSError:
            try:  # the port is taken: any free one (the QR carries it)
                server = make_server(self, host, 0)
            except OSError as e:
                self._set(on=False, error=f"Couldn't listen on {host}: {e}")
                return
        self._token, self._server = token, server
        self._refresh_takes()
        self._publish()  # the first snapshot, before the first request
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.5}, daemon=True,
                         name="remote-http").start()
        url = f"http://{host}:{server.server_address[1]}/?t={token}"
        self._poll.start()
        self._set(on=True, url=url, qr=qr_rows(url), error="" if given or host != "127.0.0.1" else
                  "No LAN address found (no network?): only this laptop can open it")

    def stop(self):
        server, self._server, self._token = self._server, None, None  # every request from now on: 403
        self._poll.stop()
        with self._cond:
            self._cond.notify_all()  # the event streams see the server gone and end
        if server is not None:  # shutdown() waits out serve_forever's poll: not on the UI thread
            threading.Thread(target=lambda: (server.shutdown(), server.server_close()), daemon=True,
                             name="remote-stop").start()
        self._set(on=False, url="", qr=[], clients=0, error="")

    @Slot()
    def shutdown(self):
        if self._server is not None:
            self.stop()

    # ---------------------------------------------------------------- the snapshot (Qt thread)
    def _practice(self):
        r = self.router()
        return getattr(r, "practice", None) if r is not None else None

    def _refresh_takes(self):
        try:
            ts = self.list_takes()[:TAKES_SHOWN]
        except (OSError, ValueError):
            ts = []
        rows, media = [], {}
        for t in ts:
            tid = take_id(t["dir"])
            m = media_of(t)
            media[tid] = {"dir": t["dir"], "media": m}
            yt = _youtube_url(t["dir"])
            rows.append({"id": tid, "name": t["name"], "section": t["section"], "take": t.get("take") or 0,
                         "recorded": t.get("recorded") or Path(t["dir"]).name, "seconds": t.get("seconds") or 0,
                         "keeper": bool(t.get("is_current_keeper")), "kept": bool(t.get("keeper")),
                         "media": m[0] if m else "", "label": m[2] if m else "nothing recorded",
                         # the Short's QC verdict and UPLOAD (D77): the same rule as the window's
                         "short": bool(t.get("short")), "youtube": yt,
                         "qc": qc_brief(qc.load(t["dir"])) if t.get("short") else None})
        self._takes, self._media = rows, media

    def snapshot(self):
        sh = self.bridge.shorts or {}
        co = sh.get("coach") or {}
        passes = co.get("passes") or []
        pr = self._practice()
        take = getattr(pr, "take", None) if pr is not None else None
        colors = self.bridge.colors or {}
        status = getattr(self.bridge, "status", None) or {}
        return {
            "live": self.router() is not None, "engine": status.get("engine", ""),
            "on": bool(getattr(pr, "on", False)),
            "take": {"n": take.get("n"), "state": take.get("state"), "name": (take.get("section") or {}).get("name", "")}
            if take else None,
            "sections": [{k: x.get(k) for k in ("id", "name", "seconds", "backing")} for x in sh.get("sections") or []],
            "current": sh.get("current", ""), "name": sh.get("name", ""), "hear": sh.get("hear", "song"),
            "text": sh.get("text", ""),
            "coach": {"click": co.get("click", "off"), "trainer": bool(co.get("trainer")), "speed": co.get("speed"),
                      "guide": co.get("guide", 0), "hear_first": bool(co.get("hear_first")), "guide_ok": bool(co.get("guide_ok")),
                      "loop": co.get("loop"), "grid": bool(co.get("grid")), "steady": bool(co.get("steady")),
                      "bars": co.get("bars") or [], "clean_rule": co.get("clean_rule"), "clean_run": co.get("clean_run"),
                      "progress": co.get("progress") or {"best": "", "streak": 0},
                      "passes": [{k: p.get(k) for k in ("score", "clean", "speed")} for p in passes[-PASSES_SHOWN:]],
                      "weak": {k: (co.get("weak") or {}).get(k) for k in ("top", "drill", "passes", "min_passes", "bars")},
                      "last": passes[-1] if passes else None},
            "plan": plan_brief(sh.get("plan")),
            "film": self.film.brief() if self.film is not None else None,
            "mix": co.get("mix") or {"ok": False, "on": False, "why": "", "custom": False, "parts": []},
            "play": self._play(),
            "tone": self._tone_brief(),
            "takes": self._takes,
            "songs": self._songs(),
            "colors": {k: colors[k] for k in COLOR_KEYS if k in colors},
        }

    def _play(self):
        """PLAY: the playing bank and sound, and every bank's switches (the board's own labels)."""
        st = getattr(self.bridge, "state", None) or {}
        board = getattr(self.bridge, "board", None)
        banks = []
        for n in sorted(getattr(board, "banks", {}) or {}):
            b = board.banks[n]
            banks.append({"n": n, "title": b.title, "name": b.name, "kind": b.kind,
                          "sw": [{"sw": sw, "label": x.label, "kind": x.kind} for sw, x in sorted(b.switches.items())]})
        return {"bank": st.get("bank"), "title": st.get("title", ""), "name": st.get("name", ""),
                "playing": st.get("playing", ""), "facts": st.get("facts") or [], "tuning": st.get("tuning", ""),
                "switches": [{k: x.get(k) for k in ("sw", "kind", "label", "detail", "on", "known", "last")}
                             for x in st.get("switches") or []],
                "banks": banks}

    def _tone_brief(self):
        """TONE: the words for the playing sound, A/B and the last word heard."""
        if self.tone is None:
            return None
        t = self.tone.brief() or {}
        last = t.get("last") or {}
        return {"name": t.get("name", ""), "stem": t.get("stem", ""), "live": bool(t.get("live")), "why": t.get("why", ""),
                "busy": t.get("busy", ""), "error": t.get("error", ""), "shipped": t.get("shipped"),
                "canUndo": bool(t.get("canUndo")), "ab": t.get("ab") or {"ok": False, "on": "b"},
                "words": [{k: w.get(k) for k in ("word", "does", "ok", "reason")} for w in t.get("words") or []],
                "last": {"word": last.get("word", ""), "say": last.get("say", ""), "heardS": last.get("heardS"),
                         "diff": [d.get("text", "") for d in last.get("diff") or []]},
                "changes": [{"title": c.get("title", ""), "ago": c.get("ago", ""), "undone": bool(c.get("undone"))}
                            for c in (t.get("changes") or [])[:6]]}

    def _songs(self):
        """The PIPELINE in brief: each song, its stage and its next action (D75)."""
        try:
            return self.pipeline() if self.pipeline else []
        except Exception:  # noqa: BLE001 - the phone shows the rest
            return []

    def _publish(self):
        """Build the snapshot; if it changed, it's the next version and every event stream sends it."""
        if self._server is None:
            return
        if self.tone is not None and time.monotonic() - self._tone_open < TONE_FOLLOW_S:
            self.tone.follow()  # a phone on TONE: its words follow the playing preset
        snap = self.snapshot()
        body = json.dumps(snap, sort_keys=True, default=str)
        if body == self._body:
            return
        with self._cond:
            self._version += 1
            self._body = body
            self._snap = {**snap, "v": self._version}
            self._cond.notify_all()

    def _shorts_changed(self):
        if self._server is not None:
            self._refresh_takes()  # Practice spoke: a Take may have ended or been kept
            self._publish()

    # ---------------------------------------------------------------- actions (Qt thread)
    def _run(self, job):
        try:
            job["result"] = self.act(job["action"], job["arg"])
        except Exception as e:  # noqa: BLE001 - the phone hears why, the window carries on
            job["result"] = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        self._publish()
        job["result"]["v"] = self._version
        job["done"].set()

    def act(self, action, arg):
        """One of the phone's actions, on the Qt thread -> {"ok", "error"}."""
        arg = "" if arg is None else str(arg)
        sh = self.bridge.shorts or {}
        if action in (*PRESSES, "click", "trainer", "loop", "plan", "guide", "hearfirst", "mix") and self.router() is None:
            return {"ok": False, "error": "The rig isn't running: open it in GuitarMood to practice"}
        if action == "press" and self.router() is None:
            return {"ok": False, "error": "The rig isn't running: open it in GuitarMood to play"}
        if action in PRESSES:
            self.bridge.shortsAction(action, "")
        elif action in CHOICES:
            if arg not in CHOICES[action]:
                return {"ok": False, "error": f"{action}: {arg!r}?"}
            self.bridge.shortsAction(action, arg)
        elif action == "select":
            if arg not in {x["id"] for x in sh.get("sections") or []}:
                return {"ok": False, "error": "no such Section"}
            self.bridge.shortsAction("select", arg)
        elif action == "loop":
            if arg and not re.fullmatch(r"\d+-\d+", arg):
                return {"ok": False, "error": f"loop: {arg!r}?"}
            self.bridge.shortsAction("loop", arg)
        elif action in ("take_keep", "take_delete"):
            m = self._media.get(arg)
            if m is None:
                return {"ok": False, "error": "no such Take"}
            if action == "take_keep":
                self.takes.keep(m["dir"])
            else:  # the TAKES view asks twice; the phone asked already
                if (self.takes.state or {}).get("confirm") != m["dir"]:
                    self.takes.remove(m["dir"])
                self.takes.remove(m["dir"])
            self._refresh_takes()
        elif action in ("take_upload", "take_upload_anyway"):
            # the phone asked "upload anyway?" itself before sending take_upload_anyway (D77)
            m = self._media.get(arg)
            if m is None:
                return {"ok": False, "error": "no such Take"}
            yt = (self.takes.state or {}).get("youtube") or {}
            if not yt.get("signed_in"):
                return {"ok": False, "error": "Sign in to YouTube in GuitarMood first (TAKES)"}
            self.takes.upload(m["dir"], action == "take_upload_anyway")
            st = self.takes.state or {}
            if st.get("upload_confirm") == m["dir"]:
                self.takes.cancelUpload()
                return {"ok": False, "error": "The check found problems: confirm to upload it anyway"}
            if m["dir"] not in (st.get("busy") or {}):
                return {"ok": False, "error": st.get("message") or "Couldn't upload it"}
        elif action == "film":  # FILM IT (D76): the pre-flight and the session, through the window's panel
            if self.film is None:
                return {"ok": False, "error": "FILM IT isn't here"}
            return self.film.act(arg)
        elif action == "press":  # PLAY: a switch, as the pedal presses it (D102)
            m = re.fullmatch(r"(\d+):(\d+)", arg)
            board = getattr(self.bridge, "board", None)
            if not m or int(m[1]) not in (getattr(board, "banks", None) or {}) or not 1 <= int(m[2]) <= 10:
                return {"ok": False, "error": f"press: {arg!r}?"}
            if int(m[2]) not in board.banks[int(m[1])].switches:
                return {"ok": False, "error": "that switch is empty in this bank"}
            self.bridge.pressAt(int(m[1]), int(m[2]))
        elif action == "mix":  # the stem mixer (D102)
            part, _, level = arg.partition("=")
            if arg != "reset" and (part not in MIX_PARTS or not level.isdigit() or int(level) > 100):
                return {"ok": False, "error": f"mix: {arg!r}?"}
            self.bridge.shortsAction("mix", arg)
        elif action.startswith("tone_"):  # TONE (D102): the window's ToneBridge, the same words
            return self._tone_act(action, arg)
        elif action == "refresh":
            self._refresh_takes()
        else:
            return {"ok": False, "error": f"unknown action {action!r}"}
        return {"ok": True, "error": ""}

    def _tone_act(self, action, arg):
        t = self.tone
        if t is None:
            return {"ok": False, "error": "TONE isn't here"}
        if action == "tone_open":
            self._tone_open = time.monotonic()
            t.follow()
            return {"ok": True, "error": ""}
        st = t.brief() or {}
        if action != "tone_ab" and not st.get("live"):
            return {"ok": False, "error": (st.get("why") or "The rig isn't running") + ": nothing was changed"}
        if action == "tone_word":
            w = next((x for x in st.get("words") or [] if x.get("word") == arg), None)
            if w is None:
                return {"ok": False, "error": f"no word {arg!r} for this sound"}
            if not w.get("ok"):
                return {"ok": False, "error": w.get("reason") or "that word changes nothing here"}
            t.say(arg)
        elif action == "tone_ab":
            if arg not in ("a", "b", "toggle"):
                return {"ok": False, "error": f"tone_ab: {arg!r}?"}
            if not (st.get("ab") or {}).get("ok"):
                return {"ok": False, "error": "Tap a word first, then compare it with the sound before"}
            t.toggleAB() if arg == "toggle" else t.ab(arg)
        elif action == "tone_undo":
            if not st.get("canUndo"):
                return {"ok": False, "error": "Nothing to undo on this sound"}
            t.undoLast()
        elif action == "tone_reset":
            if st.get("shipped"):
                return {"ok": False, "error": "Already as shipped"}
            t.reset()
        else:
            return {"ok": False, "error": f"unknown action {action!r}"}
        return {"ok": True, "error": ""}

    # ---------------------------------------------------------------- for the HTTP threads
    def allowed(self, token):
        t = self._token
        return bool(t and token) and hmac.compare_digest(str(token).encode(), t.encode())

    def call(self, action, arg, timeout=3.0):
        """From an HTTP thread: run the action on the Qt thread and wait for its answer."""
        job = {"action": action, "arg": arg, "done": threading.Event(), "result": None}
        self._call.emit(job)
        if not job["done"].wait(timeout):
            return {"ok": False, "error": "GuitarMood didn't answer in time"}
        return job["result"]

    def current(self):
        with self._cond:
            return self._version, self._snap

    def wait_change(self, seen, server, timeout=PING_S):
        """Block until the snapshot is newer than `seen` (-> (version, snap)), the timeout (-> None)
        or this server stopping (-> False)."""
        with self._cond:
            self._cond.wait_for(lambda: self._version != seen or self._server is not server, timeout)
            if self._server is not server:
                return False
            if self._version == seen:
                return None
            return self._version, self._snap

    def stream_opened(self, delta):
        with self._cond:
            self._streams += delta
            n = self._streams
        self._clients.emit(n)

    def media(self, tid):
        """-> (path, content type) of a Take for the phone, or None."""
        m = self._media.get(tid)
        if m is None or m["media"] is None:
            return None
        kind, sources, _ = m["media"]
        if kind == "short":
            return Path(sources[0]), "video/mp4"
        return phone_copy(sources), "audio/mp4"


def make_server(remote, host, port):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "GuitarMood"
        sys_version = ""

        def log_message(self, *args):  # quiet: GuitarMood's terminal is the rig's
            pass

        def _token(self):
            q = parse_qs(urlsplit(self.path).query)
            return (q.get("t") or [""])[0] or self.headers.get("X-Token", "")

        def _send(self, code, body, ctype="application/json", extra=()):
            data = body if isinstance(body, bytes) else body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            for k, v in extra:
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

        def _refuse(self):
            self._send(403, "This link is old or wrong: turn the phone remote on in GuitarMood (SHORTS → PHONE) "
                            "and scan its new code.\n", "text/plain; charset=utf-8")

        def do_GET(self):
            path = urlsplit(self.path).path
            if not remote.allowed(self._token()):
                return self._refuse()
            if path in ("/", "/index.html"):
                csp = ("default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
                       "img-src 'self' data:; media-src 'self'")
                return self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8",
                                  [("Content-Security-Policy", csp)])
            if path == "/api/state":
                return self._send(200, json.dumps({**remote.current()[1], "now": time.time()}))
            if path == "/api/events":
                return self._events()
            if path.startswith("/media/"):
                return self._media(path.rsplit("/", 1)[-1])
            self._send(404, "not found\n", "text/plain")

        do_HEAD = do_GET

        def do_POST(self):
            if not remote.allowed(self._token()):
                return self._refuse()
            if urlsplit(self.path).path != "/api/action":
                return self._send(404, "not found\n", "text/plain")
            try:
                n = int(self.headers.get("Content-Length") or 0)
                req = json.loads(self.rfile.read(min(n, 4096)) or b"{}")
                action, arg = str(req.get("action", "")), req.get("arg", "")
            except (ValueError, AttributeError):
                return self._send(400, json.dumps({"ok": False, "error": "bad request"}))
            self._send(200, json.dumps(remote.call(action, arg)))

        def _events(self):
            server = self.server
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.send_header("X-Accel-Buffering", "no")
            self.end_headers()
            self.close_connection = True
            remote.stream_opened(+1)
            try:
                seen, snap = remote.current()
                self.wfile.write(f"retry: 1500\ndata: {json.dumps({**snap, 'now': time.time()})}\n\n".encode())
                self.wfile.flush()
                while True:
                    got = remote.wait_change(seen, server)
                    if got is False:
                        return
                    if got is None:
                        self.wfile.write(b": ping\n\n")
                    else:
                        seen, snap = got
                        self.wfile.write(f"data: {json.dumps({**snap, 'now': time.time()})}\n\n".encode())
                    self.wfile.flush()
            except OSError:  # the phone went away (BrokenPipe, reset)
                return
            finally:
                remote.stream_opened(-1)

        def _media(self, tid):
            try:
                got = remote.media(tid)
            except OSError as e:
                return self._send(500, f"{e}\n", "text/plain")
            if got is None:
                return self._send(404, "no such Take\n", "text/plain")
            path, ctype = got
            size = path.stat().st_size
            rng = byte_range(self.headers.get("Range"), size)
            if self.headers.get("Range") and rng is None:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            start, end = rng or (0, size - 1)
            self.send_response(206 if rng else 200)
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(end - start + 1))
            if rng:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            if self.command == "HEAD":
                return
            try:
                with path.open("rb") as f:
                    f.seek(start)
                    left = end - start + 1
                    while left > 0:
                        chunk = f.read(min(65536, left))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        left -= len(chunk)
            except OSError:
                return

    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    return server

