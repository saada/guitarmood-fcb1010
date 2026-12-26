"""The old phone server and the Blood one, side by side on 127.0.0.1: the same bytes sent to both, their answers compared.

    PYTHONPATH=<repo>:<repo>/guitarmood/src python blood/remote/side/compare.py

Made-up data only. Prints each difference and "N wrong of M"; exits 1 when there is one.
"""

import json
import random
import re
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).resolve().parents[2] / "runner/side")]
import leave  # noqa: E402

leave.nothing()
import blood_server  # noqa: E402
from guitarmood import remote as old  # noqa: E402

TOKEN = "Tok_en-0123456789abcd"
broken = set()  # the requests with a changed byte: the new server may refuse what the old one let pass, never the reverse
SHORT, WAV, EMPTY, GONE, BROKEN, SILENT = (f"{i:012x}" for i in range(1, 7))


class Phone:
    """What a server needs of Remote, without Qt."""

    allowed, wait_change, current = old.Remote.allowed, old.Remote.wait_change, old.Remote.current

    def __init__(self, folder):
        self._token, self._server, self._cond = TOKEN, None, threading.Condition()
        self._version, self._snap, self.calls, self.streams, self.folder = 1, {"text": "é ▸", "n": [1, 2.5], "v": 1}, [], 0, folder

    def publish(self, text):
        with self._cond:
            self._version += 1
            self._snap = {"text": text, "v": self._version}
            self._cond.notify_all()

    def call(self, action, arg):
        self.calls.append((action, arg))
        return {"ok": action == "practice", "error": f"{action} {arg} ▸", "v": self._version}

    def stream_opened(self, n):
        with self._cond:
            self.streams += n

    def media(self, tid):
        if tid == SHORT:
            return self.folder / "a short.mp4", "video/mp4"
        if tid == WAV:
            return self.folder / "é.m4a", "audio/mp4"
        if tid == EMPTY:
            return self.folder / "empty", "audio/mp4"
        if tid == GONE:
            return self.folder / "gone", "audio/mp4"
        if tid == BROKEN:
            raise OSError("ffmpeg: no ▸")
        if tid == SILENT:
            raise ValueError("no")
        return None


def talk(port, data, half_close=True):
    """Sends data, reads to the end."""
    with socket.create_connection(("127.0.0.1", port), timeout=5) as s:
        s.sendall(data.replace(b"Host: x", b"Host: 127.0.0.1:%d" % port))  # the Blood server answers only to its own address
        if half_close:
            s.shutdown(socket.SHUT_WR)
        out = b""
        try:
            while chunk := s.recv(65536):
                out += chunk
        except ConnectionResetError:
            out += b"<reset>"
        return out


def answers(raw, state_head=False):
    """Every answer in raw: (status line, sorted headers, body), with the clock taken out."""
    out = []
    while raw:
        head, gap, rest = raw.partition(b"\r\n\r\n")
        if not gap:
            return [*out, ("tail", raw)]
        lines = head.decode("latin-1").split("\r\n")
        headers = {k.lower(): v.strip() for k, _, v in (x.partition(":") for x in lines[1:])}
        if "date" in headers:
            headers["date"] = re.sub(r"\d", "0", headers["date"][3:5]) + str(len(headers["date"]))
        for k in ("x-content-type-options", "content-security-policy"):
            headers.pop(k, None)  # stricter in Blood (attack.py)
        n = 0 if lines[0].split()[1] == "100" else int(headers.get("content-length", len(rest)))
        body = rest[:n]
        if b'"now": ' in body or state_head:
            headers.pop("content-length", None)  # the clock's digits: Python drops trailing zeros
        body = re.sub(rb'"now": \d+\.\d+', b'"now": 0', body)
        # an error page of http.server itself is HTML: only its status counts
        if headers.get("content-type", "").startswith("text/html") and lines[0].split()[1] in ("400", "431", "501", "505"):
            headers, body = {}, b""
        if lines[0].split()[1] in ("400", "431", "501", "505") and headers.get("content-type") == "text/plain":
            headers, body = {}, b""
        if not headers:
            lines[0] = " ".join(lines[0].split()[:2])
        out.append((lines[0], sorted(headers.items()), body))
        raw = rest[n:]
    return out


def get(path, *headers, method="GET", version="HTTP/1.1"):
    return "\r\n".join([f"{method} {path} {version}", "Host: x", *headers, "", ""]).encode()


def post(path, body, *headers, length=None):
    b = body if isinstance(body, bytes) else body.encode()
    return get(path, f"Content-Length: {len(b) if length is None else length}", *headers, method="POST") + b


def cases():
    t = f"?t={TOKEN}"
    for path in ("/", "/index.html", "/api/state", "/api/events", "/api/action", "/nope", "/media/", "/media/nope", "/media/" + SHORT,
                 "/media/a/" + SHORT, "/media/%30", "/../etc/passwd", "/media/../../etc/passwd", "/api/state/", "/API/state"):
        for q in ("", "?t=", "?t=nope", f"?t={TOKEN[:-1]}", f"?t={TOKEN}x", f"?t={TOKEN.lower()}", f"?T={TOKEN}", f"#?t={TOKEN}",
                  f"?x=1&t=no&t={TOKEN}"):
            for m in ("GET", "HEAD"):
                yield get(path + q, method=m)
            yield post(path + q, '{"action": "practice"}')
        if path != "/api/events":
            for m in ("GET", "HEAD"):
                yield get(path + t, method=m)
            yield get(path + "?t=&t=" + TOKEN.replace("_", "%5F"))
            yield get(path, f"X-Token: {TOKEN}")
            yield get(path, f"x-token:   {TOKEN}")
            yield get(path, f"X-Token: {TOKEN} ")
            yield get(path + "?t=no", f"X-Token: {TOKEN}")
            yield get(path, "X-Token: no", f"X-Token: {TOKEN}")
            yield post(path + t, '{"action": "practice"}')
    for target in ("//api/state" + t, "///" + t, "http://x/api/state" + t, "http://x" + t, "https://x/api/state#a" + t, "api/state" + t,
                   "/api/state" + t + "#z", "/api/state;a" + t, "/api/state" + t + "&t=no", "*"):
        yield get(target)
    for v in ("HTTP/1.0", "HTTP/1.2", "HTTP/2.0", "HTTP/3", "HTTP/x.y", "http/1.1", "FTP/1.1"):
        yield get("/api/state" + t, version=v) * 2
        yield get("/api/state" + t, "Connection: keep-alive", version=v) * 2
    for m in ("PUT", "DELETE", "OPTIONS", "PATCH", "TRACE", "get", "CONNECT"):
        yield get("/api/state" + t, method=m)
        yield get("/api/state", method=m)
    yield get("/api/state" + t, "Connection: close") * 2
    yield get("/api/state" + t) * 3
    yield get("/api/state" + t) + get("/api/state") + get("/nope" + t) + post("/api/action" + t, '{"action": "next"}') + get("/api/state" + t)
    yield get("/api/state" + t).replace(b"\r\n", b"\n") * 2
    yield b"\r\n" + get("/api/state" + t)
    yield b"GARBAGE\r\n\r\n"
    yield b"GET / HTTP/1.1 more\r\n\r\n"
    for n in (100, 101, 150):
        yield get("/api/state" + t, *(f"X-{i}: 1" for i in range(n - 1)))
    act = "/api/action" + t
    for body in ('{"action": "practice", "arg": ""}', '{"action": "loop", "arg": "1-2"}', '{"action": "é", "arg": "▸"}',
                 '{"action": "\\u00e9 \\"q\\"", "arg": null}', '{"action": 5, "arg": 7}', '{"action": null}', '{"action": ["a"], "arg": {"b": 1}}',
                 "{}", "", "[]", "5", '"x"', "null", "{not json", '{"action": "a"} x', " ", '{"action":"a","action":"b"}', b'{"action": "\xff"}',
                 '  {"action": "a", "arg": true}  ', '{"action": "a", "arg": 1.5}', '{"action": "a", "arg": "' + "x" * 3000 + '"}',
                 '{"a": "' + "x" * 5000 + '"}'):
        yield post(act, body)
        yield post(act, body, "Connection: close")
    for n in ("abc", " 5 ", "+2", "2.0", "0x2", ""):
        yield post(act, "{}", length=n)
    yield post(act, '{"action": "practice"}', length=100)  # the phone goes away in the middle
    yield post(act, "{}", "Expect: 100-continue")
    sizes = {SHORT: 200_000, WAV: 10, EMPTY: 0}
    for tid, size in sizes.items():
        for r in (None, "", "bytes=0-1", "bytes=0-", "bytes=-3", "bytes=5-5", "bytes=9-", "bytes=10-", f"bytes={size}-", f"bytes=0-{size}", "bytes=-0",
                  "bytes=-999999999999999999999999", "bytes=99999999999999999999-", "bytes=0-99999999999999999999", "bytes=-", "bytes=a-b",
                  "bytes=1-2,4-5", "items=0-1", " bytes=0-1 ", "bytes= 0-1", "bytes=5-1", "Bytes=0-1", "bytes=70000-140000"):
            for m in ("GET", "HEAD"):
                yield get(f"/media/{tid}{t}", *([] if r is None else [f"Range: {r}"]), method=m)
    for tid in (GONE, BROKEN, SILENT, "0" * 12):
        yield get(f"/media/{tid}{t}")
        yield get(f"/media/{tid}")
    rnd = random.Random(1)
    good = [get("/api/state" + t), post(act, '{"action": "loop", "arg": "1-2"}'), get(f"/media/{WAV}{t}", "Range: bytes=2-5")]
    for _ in range(200):  # a byte changed anywhere
        b = bytearray(rnd.choice(good))
        b[rnd.randrange(len(b))] = rnd.choice(b"\0 /?&=%:;-.0aA~\r\n")
        broken.add(bytes(b))
        yield bytes(b)


def brief(x):
    if isinstance(x, tuple) and len(x) == 2 and isinstance(x[0], list):
        return [(r[0], len(str(r)), r[-1][:60]) for r in x[0]], x[1]
    return str(x)[:300]


def main():
    wrong = total = known = strict = 0

    def check(name, a, b):
        nonlocal wrong, total
        total += 1
        if a != b:
            wrong += 1
            if wrong <= 25:
                print(f"{str(name)[:200]}\n   old {brief(a)}\n   new {brief(b)}")

    with tempfile.TemporaryDirectory() as d:
        folder = Path(d)
        (folder / "a short.mp4").write_bytes(bytes(random.Random(2).randbytes(200_000)))
        (folder / "é.m4a").write_bytes(b"0123456789")
        (folder / "empty").write_bytes(b"")
        phones, ports, servers = [], [], []
        for make in (old.make_server, blood_server.BloodServer):
            p = Phone(folder)
            p._server = make(p, "127.0.0.1", 0)
            if make is old.make_server:
                p._server.handle_error = lambda *a: None  # its own exceptions: the connection just ends
            threading.Thread(target=p._server.serve_forever, daemon=True).start()
            phones.append(p), servers.append(p._server), ports.append(p._server.server_address[1])
        for data in cases():
            for p in phones:
                p.calls.clear()
            a, b = (answers(talk(port, data), data.startswith(b"HEAD") and b"/api/state" in data) for port in ports)
            # known, and stricter: the old server reads the body of a POST it refused as the next request
            if data.startswith(b"POST") and len(a) > len(b) > 0 and a[:len(b)] == b and all(x[0] == "HTTP/1.1 400" for x in a[len(b):]):
                known, a = known + 1, b
            if data in broken and a != b and [x[0] for x in b] in ([], ["HTTP/1.1 400"]) and not phones[1].calls:
                strict, a = strict + 1, b
            # a request that names no address, or another one: the new server goes no further
            if data in broken and b and b"answers only to its own address" in b[-1][2] and a[:len(b) - 1] == b[:-1] and not phones[1].calls[len(b) - 1:]:
                strict, a, phones[0].calls[:] = strict + 1, b, phones[1].calls
            check(data, (a, phones[0].calls), (b, phones[1].calls))
        # the stream: the first state, each change, and its end when the server stops
        got = []
        for p, port in zip(phones, ports):
            s = socket.create_connection(("127.0.0.1", port), timeout=5)
            s.sendall(get(f"/api/events?t={TOKEN}").replace(b"Host: x", b"Host: 127.0.0.1:%d" % port))
            text = b""
            for i in range(4):
                while text.count(b"data: ") < i + 1:
                    more = s.recv(65536)
                    if not more:
                        sys.exit(f"the stream ended early: {text[:200]}")
                    text += more
                p.publish(f"change {i} ▸") if i < 3 else None
            check("one stream counted", p.streams, 1)
            began = time.monotonic()
            p._server, server = None, p._server
            with p._cond:
                p._cond.notify_all()
            server.shutdown(), server.server_close()
            while chunk := s.recv(65536):
                text += chunk
            check("the stream ends at once", time.monotonic() - began < 2, True)
            time.sleep(0.2)
            check("no stream left", p.streams, 0)
            got.append(answers(text))
        check("the stream", *got)
        for port in ports:
            try:
                talk(port, get(f"/api/state?t={TOKEN}"))
                check("nobody listens after OFF", port, None)
            except ConnectionRefusedError:
                check("nobody listens after OFF", 1, 1)
    print(f"{wrong} wrong of {total}; {known} where the old server took a refused body for a request, "
          f"{strict} broken requests that only the new one refuses")
    return wrong > 0


if __name__ == "__main__":
    sys.exit(main())
