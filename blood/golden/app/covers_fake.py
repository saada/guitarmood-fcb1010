"""Made-up MusicBrainz and Cover Art Archive on 127.0.0.1, for covers_fetch.py and window.py: `script` says what each record gets."""

import json
import re
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlsplit


class Sites:
    def __init__(self, script):
        """script: {album: how}, "" for the rest. how: a picture's bytes, or a word below."""
        self.script, self.asked, self.busy = script, [], {}
        me = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *_a):
                pass

            def say(self, status, body, kind, **more):
                self.send_response(status)
                for k, v in {"Content-Type": kind, "Content-Length": len(body), **more}.items():
                    self.send_header(k, str(v))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                u = urlsplit(self.path)
                me.asked.append((self.path, self.headers.get("User-Agent"), self.headers.get("Accept")))
                if u.path == "/ws/2/release-group/":
                    album = re.search(r'releasegroup:"(.*?)" AND', parse_qs(u.query)["query"][0])[1]
                    how = me.script.get(album, me.script.get("", "no match"))
                    if how == "busy twice" and me.busy.setdefault(album, 0) < 2 or how == "busy":
                        me.busy[album] = me.busy.get(album, 0) + 1
                        return self.say(503, b"busy", "text/plain")
                    if how == "search breaks":
                        return self.say(500, b"", "text/plain")
                    key = str(abs(hash(album)))
                    me.script[key] = how
                    groups = [] if how == "no match" else [{"id": "wrong", "first-release-date": "1901-01-01"}, {"id": key, "first-release-date": me.year(album)}]
                    return self.say(200, json.dumps({"release-groups": groups}).encode(), "application/json; charset=utf-8")
                key = u.path.split("/")[2]
                how = me.script.get(key, "no art")
                if u.path.startswith("/release-group/") and how != "no art":
                    return self.say(307, b"", "text/plain", Location=f"/moved/{key}")
                if isinstance(how, bytes):
                    return self.say(200, how, "image/png" if how[:4] == b"\x89PNG" else "image/jpeg")
                if how == "a page":
                    return self.say(200, b"<html>" + b"x" * 5000, "text/html")
                if how == "tiny":
                    return self.say(200, b"x" * 999, "image/jpeg")
                if how == "cut off":
                    self.send_response(200)
                    self.send_header("Content-Type", "image/jpeg")
                    self.send_header("Content-Length", "50000")
                    self.end_headers()
                    self.wfile.write(b"x" * 4000)
                    self.close_connection = True
                    return None
                return self.say(200 if how == "busy twice" else 404, b"y" * 3000, "image/jpeg")
        self.year = lambda _album: "1984"
        self.server = HTTPServer(("127.0.0.1", 0), H)
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
