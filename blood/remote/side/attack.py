"""Attacks on the phone page's server, on 127.0.0.1 with made-up data: each check says what must happen. About 40 s.

    PYTHONPATH=<repo>:<repo>/guitarmood/src python blood/remote/side/attack.py

Codes that are wrong, spent or too old are pairing.py's; a phone that goes quiet is limits.py's.
"""

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).resolve().parents[2] / "runner/side")]
import leave  # noqa: E402

leave.nothing()
from blood_server import BINARY, PAGE  # noqa: E402

wrong = 0
TICK = os.sysconf("SC_CLK_TCK")
EVIL = "<img src=x onerror=\"document.title='run'\"><script>document.title='run'</script>'\"&amp;"


def check(name, ok, detail=""):
    global wrong
    wrong += not ok
    print(f"{'ok   ' if ok else 'WRONG'} {name} {detail if not ok else ''}", flush=True)


class Server:
    def __init__(self, state=None, page=PAGE):
        self.p = subprocess.Popen([str(BINARY), "127.0.0.1", "0", str(page)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.port = int(self.p.stdout.readline().split()[1])
        self.lines, self.codes, self.slow = [], [], 0.0
        threading.Thread(target=self.read, daemon=True).start()
        self.say("pair")
        self.say("state " + json.dumps(state or {"v": 1}))
        while not self.codes:
            time.sleep(0.01)
        r = self.raw(f"GET /?c={self.codes[-1]}")
        self.cookie = re.search(rb"Set-Cookie: (guitarmood=\w+)", r)[1].decode()

    def read(self):
        for line in self.p.stdout:
            what, _, rest = line.rstrip("\n").partition(" ")
            if what == "code":
                self.codes.append(rest)
            else:
                self.lines.append(line.rstrip("\n"))
            if what == "ask" and not self.slow:
                self.say(f'answer {rest.split(" ")[0]} {{"ok": true}}')

    def say(self, line):
        self.p.stdin.write(line + "\n")
        self.p.stdin.flush()

    def heard(self, what):
        return [x for x in self.lines if x.startswith(what)]

    def open(self):
        return socket.create_connection(("127.0.0.1", self.port), timeout=6)

    def raw(self, first, *headers, body=b"", host=None, cookie=False, close=True):
        """One request as bytes -> the whole answer."""
        lines = [first + " HTTP/1.1"] + ([f"Host: {host or f'127.0.0.1:{self.port}'}"] if host != "" else []) + list(headers)
        if cookie:
            lines.append(f"Cookie: {self.cookie}")
        if body:
            lines.append(f"Content-Length: {len(body)}")
        if close:
            lines.append("Connection: close")
        s = self.open()
        out = b""
        try:
            s.sendall("\r\n".join([*lines, "", ""]).encode("latin-1") + body)
            while part := s.recv(65536):
                out += part
        except OSError:
            pass
        s.close()
        return out

    def code(self, *a, **k):
        r = self.raw(*a, **k)
        return int(r.split(b" ", 2)[1]) if r.startswith(b"HTTP/") else 0

    def act(self, body=b'{"action": "press", "arg": "1:1"}', *headers, **more):
        return self.code("POST /api/action?t=paired", *headers, body=body, **{"cookie": True, **more})

    def cpu(self):
        a = Path(f"/proc/{self.p.pid}/stat").read_text().rsplit(")", 1)[1].split()
        return (int(a[11]) + int(a[12])) / TICK

    def mb(self):
        return int(re.search(r"VmRSS:\s+(\d+)", Path(f"/proc/{self.p.pid}/status").read_text())[1]) / 1024

    def end(self):
        self.p.stdin.close()
        return self.p.wait(3)


s = Server()
mine = f"http://127.0.0.1:{s.port}"
check("the paired phone's own requests go through", s.code("GET /api/state?t=paired", cookie=True) == 200 and s.act() == 200 and s.act(b"{}", f"Origin: {mine}") == 200)

# ---- without a session
asked = len(s.lines)
codes = [s.code(f"GET {p}") for p in ("/", "/?t=paired", "/api/state", "/api/events", "/media/0123456789ab", "/nothing", "/index.html")]
codes += [s.act(cookie=False), s.code("HEAD /"), s.code("GET /api/state", "Cookie: guitarmood=" + "0" * 32), s.code("GET /api/state", "X-Token: paired")]
check("nothing without a session, and GuitarMood isn't asked", codes == [403] * len(codes) and len(s.lines) == asked, str(codes))

# ---- another site's page, or a name that points here
asked = len(s.heard("ask"))
for what, headers in (("another site", ["Origin: https://example.com"]), ("another program on this laptop", [f"Origin: http://127.0.0.1:{s.port + 1}"]), ("a page without an origin", ["Origin: null"]),
                      ("a browser that says so", ["Sec-Fetch-Site: cross-site"]), ("a name that starts like ours", [f"Origin: {mine}.example.com"])):
    check(f"{what} can't post, with the phone's own cookie", s.act(b"{}", *headers) == 403)
code = s.codes[-1]
for host in ("example.com", f"example.com:{s.port}", "", f"127.0.0.1:{s.port + 1}", f"127.0.0.1:{s.port}.example.com", f"127.0.0.1:{s.port}@example.com"):
    got = (s.code("GET /api/state?t=paired", host=host, cookie=True), s.code("GET /?t=paired", host=host, cookie=True), s.code(f"GET /?c={code}", host=host), s.act(host=host))
    check(f"nor does it answer to {host or 'no name'}", all(x in (400, 403) for x in got), str(got))
check("two names are none", s.code("GET /api/state?t=paired", "Host: example.com", cookie=True) in (400, 403) and s.code("GET /api/state", "Host: 127.0.0.1", host="example.com", cookie=True) in (400, 403))
check("none of it reached GuitarMood or spent the code", len(s.heard("ask")) == asked and s.codes[-1] == code)
head = s.raw("GET /?t=paired", cookie=True).split(b"\r\n\r\n")[0].decode()
check("no other page can frame it, and no script but its own runs", "frame-ancestors 'none'" in head and "script-src 'sha256-" in head and "nosniff" in head, head)

# ---- paths
paths = ["/..", "/../../etc/passwd", "/media/../../../etc/passwd", "/media/..%2f..%2fetc%2fpasswd", "/media/%2e%2e/%2e%2e/etc/passwd", "//etc/passwd", "/media/0123456789ab/../../../etc/passwd", "/media//etc/passwd",
         "/remote.html", "/%00", "/media/0123456789ab%00", "/media/", "/api/../../etc/passwd", "file:///etc/passwd"]
got = {p: s.code(f"GET {p}", cookie=True) for p in paths}
check("a path never leads to a file", all(x == 404 for x in got.values()) and not s.heard("media"), str(got))

# ---- odd bodies
asked = len(s.heard("ask"))
for body in (b'{"action": "press", "arg": [\n"x",\r\n1]}', b'{"action": "x"\n,"arg": {"a":\ncode 1\n}}', b'{"action":\n"press",\n"arg":\n"1:1"}'):
    s.act(body)
time.sleep(0.2)
odd = [x for x in s.lines if not re.match(r"(ask|media) \d+ |stream -?1$|listening ", x)]
check("a line end in a body stays inside its line", not odd, str(odd))
deep = [s.act(b"[" * 4000), s.act(b'{"action": "a", "arg": ' + b"[" * 2000 + b"]" * 2000 + b"}"), s.act(b"\xff\x00{"), s.act(b'{"action": "' + b"a" * 100000 + b'"}')]
check("nested, broken and too long bodies", s.p.poll() is None and s.code("GET /api/state?t=paired", cookie=True) == 200, str(deep))

# ---- size
before = s.mb()
check("a head of a megabyte", s.code("GET /", "X: " + "a" * 1_000_000) in (0, 431))
c = s.open()
c.sendall(f"POST /api/action HTTP/1.1\r\nHost: 127.0.0.1:{s.port}\r\nContent-Length: 99999999999999\r\n\r\n".encode())
try:
    for _ in range(300):
        c.sendall(b"a" * 65536)
except OSError:
    pass
c = s.open()  # an open page that sends and sends
c.sendall(f"GET /api/events?t=paired HTTP/1.1\r\nHost: 127.0.0.1:{s.port}\r\nCookie: {s.cookie}\r\n\r\n".encode())
c.settimeout(2)
try:
    c.recv(9999)
    for _ in range(600):
        c.sendall(b"a" * 65536)
except OSError:
    pass
check("what's sent without end isn't kept", s.mb() - before < 12, f"{before:.0f} -> {s.mb():.0f} MB")
c.close()

# ---- many at once
crowd = [s.open() for _ in range(300)]
for x in crowd:
    try:
        x.sendall(b"GET / HT")
    except OSError:
        pass
check("300 strangers don't keep the phone out", s.code("GET /api/state?t=paired", cookie=True) == 200)
for x in crowd:
    x.close()
streams = []
for _ in range(80):  # one phone, page after page, none of them read
    x = s.open()
    x.sendall(f"GET /api/events?t=paired HTTP/1.1\r\nHost: 127.0.0.1:{s.port}\r\nCookie: {s.cookie}\r\n\r\n".encode())
    streams.append(x)
time.sleep(5)  # the crowd and the pages come in at 60 a second, and each second the extra pages are hung up
files = 0
for _ in range(10):  # and it stays so
    files = max(files, len(list(Path(f"/proc/{s.p.pid}/fd").iterdir())))
    time.sleep(0.1)
check("one phone can't take every place", files < 20 and s.code("GET /api/state?t=paired", cookie=True) == 200, f"{files} files")
for x in streams:
    x.close()
time.sleep(0.5)

# ---- fast
stop = threading.Event()
tries = [0, 0]


def guess():
    while not stop.is_set():
        try:
            tries[1] += s.code(f"GET /?c={os.urandom(16).hex()}") not in (403, 0)
            tries[0] += 1
        except OSError:
            pass


live = s.open()
live.sendall(f"GET /api/events?t=paired HTTP/1.1\r\nHost: 127.0.0.1:{s.port}\r\nCookie: {s.cookie}\r\n\r\n".encode())
time.sleep(0.3)
live.recv(99999)
code, cpu, began = s.codes[-1], s.cpu(), time.monotonic()
crew = [threading.Thread(target=guess, daemon=True) for _ in range(16)]
for x in crew:
    x.start()
late = []
for i in range(10):
    time.sleep(0.4)
    t = time.monotonic()
    s.say(f'state {{"v": {i + 2}}}')
    text = b""
    while f'"v": {i + 2},'.encode() not in text:
        text += live.recv(9999)
    late.append(time.monotonic() - t)
used = (s.cpu() - cpu) / (time.monotonic() - began)
stop.set()
for x in crew:
    x.join(8)
check("guessing codes: none is let in, and the code isn't spent", tries[1] == 0 and tries[0] > 100 and s.codes[-1] == code, str(tries))
check("meanwhile the open page stays quick", max(late) < 0.3, f"{max(late):.2f} s")
check("and it costs next to nothing", used < 0.12, f"{used:.0%} of a core at {tries[0] / (time.monotonic() - began):.0f} a second")
live.close()

asked, cpu, began = len(s.heard("ask")), s.cpu(), time.monotonic()
c = s.open()
one = f"POST /api/action?t=paired HTTP/1.1\r\nHost: 127.0.0.1:{s.port}\r\nCookie: {s.cookie}\r\nContent-Length: 2\r\n\r\n{{}}".encode()
said = b""
while time.monotonic() - began < 3:
    c.sendall(one)
    said += c.recv(9999)
passed = len(s.heard("ask")) - asked
check("a phone that presses without end: GuitarMood gets a few a second", passed <= 60 and b"Too many" in said, f"{passed} in 3 s")
check("and that costs next to nothing", (s.cpu() - cpu) / 3 < 0.12, f"{(s.cpu() - cpu) / 3:.0%}")
c.close()
time.sleep(3)
check("a moment later its press goes through", b'"ok": true' in s.raw("POST /api/action?t=paired", body=b"{}", cookie=True))
c = [s.open() for _ in range(12)]
for x in c:
    x.sendall(f"GET /media/0123456789ab?t=paired HTTP/1.1\r\nHost: 127.0.0.1:{s.port}\r\nCookie: {s.cookie}\r\n\r\n".encode())
time.sleep(0.6)
check("a Take asked for 12 times at once is made 4 times at most", 1 <= len(s.heard("media")) <= 4, str(len(s.heard("media"))))
for x in c:
    x.close()
check("it ends as ever", s.end() == 0)

# ---- names with HTML in them, in a real browser
chrome = shutil.which("chromium") or shutil.which("google-chrome-stable")
if chrome:
    e = EVIL
    state = {
        "v": 1, "live": True, "engine": "live", "on": True, "take": None, "sections": [{"id": e, "name": e, "seconds": 9, "backing": True}], "current": e, "name": e, "hear": "song", "text": e,
        "coach": {"click": "off", "trainer": False, "speed": 0.7, "guide": 0, "hear_first": False, "guide_ok": True, "loop": None, "grid": True, "steady": True, "bars": [0, 1, 2], "progress": {"best": e, "streak": 1},
                  "passes": [{"score": 80, "clean": True, "speed": 0.7}], "weak": {"top": [], "drill": None, "passes": 1, "min_passes": 4, "bars": []}, "last": {"score": 80, "clean": True, "speed": 0.7, "best": e}},
        "plan": {"state": "running", "step": 0, "steps": [{"title": e, "what": e, "why": e, "minutes": 5, "optional": False, "take": False, "state": e}], "minutes": 5, "main": e, "note": e, "left_s": 9, "ends_at": None,
                 "counting": False, "up": False, "played": 1, "recap": {"lines": [e], "bests": [e]}},
        "film": {"open": True, "section": e, "name": e, "checks": [{"level": "fail", "label": e, "detail": e, "fix": e}], "message": e, "verdict": {"text": e, "can_start": False}, "session": None, "checking": False},
        "mix": {"ok": True, "on": True, "why": e, "custom": True, "parts": [{"part": "guitar", "label": e, "level": 50}]},
        "play": {"bank": 1, "title": e, "name": e, "playing": e, "facts": [e], "switches": [{"sw": 1, "kind": "preset", "label": e, "detail": e, "on": True}], "banks": [{"n": 1, "title": e, "name": e, "kind": "p", "sw": [{"sw": 1, "label": e, "kind": "preset"}]}]},
        "tone": {"name": e, "stem": e, "live": True, "why": e, "busy": "", "error": e, "shipped": False, "canUndo": True, "ab": {"ok": True, "on": "b"}, "words": [{"word": e, "does": e, "ok": True, "reason": e}],
                 "last": {"word": e, "say": e, "heardS": 1, "diff": [e]}, "changes": [{"title": e, "ago": e, "undone": False}]},
        "takes": [{"id": "0123456789ab", "name": e, "section": e, "take": 1, "recorded": e, "seconds": 9, "keeper": False, "kept": False, "media": "guitar", "label": e, "short": True, "youtube": "", "qc": {"state": "ok", "line": e}}],
        "songs": [{"id": e, "title": e, "stage": e, "next": e, "enabled": True}], "colors": {"accent": "#7aa2f7"},
    }

    def shown(change):
        """The page's body as Chrome has it, once the state is drawn."""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            # Chrome gives it as soon as it has loaded: a picture that takes 5 s leaves time for the state
            page = Path(d) / "page.html"
            text = PAGE.read_text()
            assert change[0] in text
            page.write_text(text.replace(*change).replace("</body>", '<i><img id="hold" src="/media/0123456789ab"></i></body>'))
            s = Server(state, page)
            threading.Thread(target=lambda: (time.sleep(5), s.say("media 1 none")), daemon=True).start()
            dom = subprocess.run([chrome, "--headless", "--disable-gpu", f"--user-data-dir={d}", "--no-first-run", "--timeout=12000", "--dump-dom", f"http://127.0.0.1:{s.port}/?c={s.codes[-1]}"], capture_output=True, text=True, timeout=40).stdout
            s.end()
            return dom.replace('<img id="hold"', "")

    dom = shown(("", ""))
    n = len(re.findall(r"&lt;img src=x", dom))
    check("names with HTML in them are shown as they're written", n >= 20 and "<img" not in dom and "<title>run" not in dom, f"{n} shown, {dom.count('<img')} as HTML {re.findall(r'.{60}<img', dom)[:3]}")
    dom = shown(('function esc(s) { return String(s == null ? "" : s)', 'function esc(s) { return String(s == null ? "" : s); return ""'))
    check("and were the page to forget that, nothing in them would run", "<img src=" in dom and "<title>run" not in dom, f"{dom.count('<img src=')} as HTML")
else:
    print("no Chromium here: the page itself wasn't opened")
print(f"{wrong} wrong")
sys.exit(wrong > 0)
