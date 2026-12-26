"""A made-up YouTube for the tests, on 127.0.0.1 only. The same script of answers drives youtube.py (Fake, in Python) and
the Blood port (the server below), and both keep the same log: each call, its words and its body.

    python3 youtube_fake.py PORT_FILE TOKEN_FILE [SITE]     (ends when its parent does; SITE: how it calls itself in an upload's address)

The server also says whether each request carried the token in its header alone, and whether any program's command line
shows it. POST /script sets the answers, GET /log reads the log."""

import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qsl, urlsplit

DEFAULT = {"channels.list": [[200, {"items": []}]], "videos.list": [[200, {"items": [{"processingDetails": {"processingStatus": "succeeded"}}]}]], "playlists.list": [[200, {"items": []}]], "playlists.insert": [[200, {"id": "PL1"}]],
           "playlistItems.insert": [[200, {"id": "PI1"}]], "commentThreads.insert": [[200, {"id": "C1"}]], "thumbnails.set": [[200, {}]], "videos.update": [[200, {}]]}


def refused(status, why, message="refused"):
    return [status, {"error": {"code": status, "message": message, "errors": [{"reason": why, "message": message}] if why else []}}]


class HttpError(Exception):
    def __init__(self, status, body):
        super().__init__(status)
        e = body.get("error", {})
        self.status_code, self.reason, self.error_details = status, e.get("message", "").replace("ECHO", "Bearer (hidden)"), e.get("errors") or ""


class Script:
    """Answers in order; the last one repeats."""

    def __init__(self, script):
        self.replies = {**DEFAULT, **{k: v for k, v in script.items() if k != "upload"}}
        self.upload = list(script.get("upload", []))
        self.used, self.log = {}, []

    def answer(self, name, query, body):
        self.log.append([name, dict(sorted(query.items())), body])
        i = self.used.get(name, 0)
        self.used[name] = i + 1
        xs = self.replies[name]
        return xs[min(i, len(xs) - 1)]


class Fake:
    """What youtube.py calls in place of Google's client."""

    def __init__(self, script, chunk):
        self.s, self.chunk = Script(script), chunk

    def __getattr__(self, resource):
        return lambda: type("R", (), {"__getattr__": lambda _r, method: lambda **kw: self.call(f"{resource}.{method}", kw)})()

    def call(self, name, kw):
        body, media = kw.pop("body", None), kw.pop("media_body", None)
        q = {k: ("true" if v is True else str(v)) for k, v in kw.items() if v is not None}
        if name == "videos.insert":
            return FakeUpload(self, q, body, media)

        def execute():
            status, reply = self.s.answer(name, q, Path(media).stat().st_size if media else body)
            if status >= 400:
                raise HttpError(status, reply)
            return reply
        return SimpleNamespace(execute=execute)


class FakeUpload:
    def __init__(self, fake, q, body, media):
        self.f, self.q, self.body, self.total = fake, q, body, Path(media).stat().st_size
        self.started, self.at, self.client_at, self.unsure = False, 0, 0, False

    def next_chunk(self):
        up = self.f.s.upload
        if not self.started:
            self.f.s.log.append(["videos.insert", self.q, self.body])
            step = up.pop(0) if up else "go"
            if step != "go":
                fail(step)
            self.started = True
        step = up.pop(0) if up else "go"
        sent = 0 if self.unsure else min(self.f.chunk, self.total - self.client_at)
        self.f.s.log.append(["piece", "?" if self.unsure else self.client_at, sent])
        self.unsure = True
        if step == "lost":
            self.at += sent
            raise ConnectionResetError()
        if step not in ("go", "half"):
            fail(step)
        self.at += sent // 2 if step == "half" else sent
        self.unsure = False
        self.client_at = self.at
        if self.at >= self.total:
            return None, {"id": "VID1", "status": {"privacyStatus": self.f.s.replies.get("privacy", "private")}}
        return SimpleNamespace(progress=lambda: self.at / self.total), None


def fail(step):
    if step == "drop":
        raise ConnectionResetError()
    raise HttpError(*step)


NAMES = {("GET", "channels"): "channels.list", ("GET", "videos"): "videos.list", ("PUT", "videos"): "videos.update", ("GET", "playlists"): "playlists.list", ("POST", "playlists"): "playlists.insert", ("POST", "playlistItems"): "playlistItems.insert",
         ("POST", "commentThreads"): "commentThreads.insert", ("POST", "thumbnails/set"): "thumbnails.set"}


def serve(port_file, token_file, site=""):
    token = Path(token_file).read_text().strip()
    st = SimpleNamespace(s=None, got=b"", total=0, wrong=[], echo=False)

    def check(h, body):
        if h.headers.get("Authorization") != f"Bearer {token}":
            st.wrong.append("no sign-in")
        if token in h.path or token.encode() in body or any(token in v for k, v in h.headers.items() if k != "Authorization"):
            st.wrong.append("token outside its header")
        for p in Path("/proc").glob("[0-9]*/cmdline"):
            try:
                if token.encode() in p.read_bytes():
                    st.wrong.append("token on a command line")
            except OSError:
                pass

    class H(BaseHTTPRequestHandler):
        def log_message(self, *_a):
            pass

        def reply(self, status, body, **headers):
            data = json.dumps(body).encode()
            self.send_response(status)
            for k, v in headers.items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def step(self, step):
            """Plays a failure: True when it answered (or hung up)."""
            if step in ("drop", "lost"):
                self.close_connection = True
                return True
            if isinstance(step, list):
                self.reply(step[0], json.loads(json.dumps(step[1]).replace("ECHO", self.headers.get("Authorization", ""))))
                return True
            return False

        def go(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            url = urlsplit(self.path)
            q = dict(parse_qsl(url.query, keep_blank_values=True))
            if url.path == "/script":
                st.s, st.got, st.wrong = Script(json.loads(body)), b"", []
                return self.reply(200, {})
            if url.path == "/log":
                import hashlib
                return self.reply(200, {"log": st.s.log, "wrong": sorted(set(st.wrong)), "sha": hashlib.sha256(st.got).hexdigest() if st.got else ""})
            check(self, body)
            up = st.s.upload
            if url.path == "/resumable/upload/youtube/v3/videos":
                q.pop("uploadType")
                q.pop("alt")
                st.total = int(self.headers["X-Upload-Content-Length"])
                st.s.log.append(["videos.insert", q, json.loads(body)])
                if not self.step(up.pop(0) if up else "go"):
                    self.reply(200, {}, Location=f"{site}/session/1")
                return None
            if url.path == "/session/1":
                first = self.headers["Content-Range"].split(" ")[1].split("/")[0]
                at = None if first == "*" else int(first.split("-")[0])
                if at not in (None, len(st.got)):
                    st.wrong.append("a piece from the wrong place")
                st.s.log.append(["piece", "?" if at is None else at, len(body)])
                step = up.pop(0) if up else "go"
                if step in ("go", "half", "lost"):
                    st.got += body[:len(body) // 2] if step == "half" else body
                if self.step(step):
                    return None
                if len(st.got) >= st.total:
                    return self.reply(200, {"id": "VID1", "status": {"privacyStatus": st.s.replies.get("privacy", "private")}})
                return self.reply(308, {}, **({"Range": f"bytes=0-{len(st.got) - 1}"} if st.got else {}))
            what = url.path.split("/youtube/v3/", 1)[1]
            q.pop("uploadType", None)
            status, answer = st.s.answer(NAMES[self.command, what], q, len(body) if what == "thumbnails/set" else json.loads(body) if body else None)
            text = json.dumps(answer).replace("ECHO", self.headers.get("Authorization", ""))
            return self.reply(status, json.loads(text))
        do_GET = do_POST = do_PUT = go

    parent = os.getppid()

    def leave():
        while os.getppid() == parent:
            time.sleep(0.2)
        os._exit(0)
    threading.Thread(target=leave, daemon=True).start()
    server = HTTPServer(("127.0.0.1", 0), H)
    tmp = Path(port_file + ".tmp")
    tmp.write_text(str(server.server_port))
    tmp.replace(port_file)
    server.serve_forever()


if __name__ == "__main__":
    serve(*sys.argv[1:4])
