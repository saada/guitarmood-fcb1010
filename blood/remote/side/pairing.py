"""Codes for one use, as a phone sees them. On 127.0.0.1, about 10 s.

    PYTHONPATH=<repo>:<repo>/guitarmood/src python blood/remote/side/pairing.py
"""

import http.client
import queue
import shutil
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
PAIRED = "/?t=paired"


def check(name, ok, detail=""):
    global wrong
    wrong += not ok
    print(f"{'ok   ' if ok else 'WRONG'} {name} {detail if not ok else ''}")


class Server:
    """`times`: how long a code, a quiet phone and any phone last, in ms."""

    def __init__(self, times=""):
        self.p = subprocess.Popen([str(BINARY), "127.0.0.1", "0", str(PAGE)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.port = int(self.p.stdout.readline().split()[1])
        self.codes = queue.Queue()
        threading.Thread(target=self.read, daemon=True).start()
        self.say(f"pair {times}".strip())
        self.say('state {"v": 1}')

    def read(self):
        for line in self.p.stdout:
            what, _, rest = line.strip().partition(" ")
            if what == "code":
                self.codes.put(rest)
            elif what == "ask":
                self.say(f'answer {rest.split()[0]} {{"ok": true}}')

    def say(self, line):
        self.p.stdin.write(line + "\n")
        self.p.stdin.flush()

    def code(self):
        return self.codes.get(timeout=5)

    def get(self, path, cookie="", method="GET", body=None, **more):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        c.request(method, path, body, ({"Cookie": cookie} if cookie else {}) | {k.replace("_", "-"): v for k, v in more.items()})
        r = c.getresponse()
        return r, (b"" if r.getheader("Content-Type") == "text/event-stream" else r.read())

    def scan(self, code):
        """What the phone's browser does with the QR's address: its cookie, or "" when it's sent away."""
        r, _ = self.get(f"/?c={code}")
        return r.getheader("Set-Cookie", "").split(";")[0] if r.status == 303 and r.getheader("Location") == PAIRED else ""

    def end(self):
        self.p.stdin.close()
        return self.p.wait(3)


s = Server()
first = s.code()
check("nobody without a code", s.get("/")[0].status == 403 and s.get(PAIRED)[0].status == 403 and s.get("/api/state?t=")[0].status == 403 and s.get("/?c=")[0].status == 403)
check("a wrong code", s.scan("0" * 32) == "" and s.codes.empty())
check("a look ahead doesn't spend it", s.get(f"/?c={first}", Sec_Purpose="prefetch")[0].status == 403 and s.codes.empty())
check("nor does HEAD or another path", s.get(f"/?c={first}", method="HEAD")[0].status == 403 and s.get(f"/api/state?c={first}")[0].status == 403)
r, _ = s.get(f"/?c={first}")
flags = r.getheader("Set-Cookie", "")
phone = flags.split(";")[0]
check("one scan pairs", r.status == 303 and r.getheader("Location") == PAIRED and "HttpOnly" in flags and "SameSite=Lax" in flags, flags)
second = s.code()
check("and the QR gets another code", second != first and len(second) == 32)
page = s.get(PAIRED, phone)
check("the page, and again", page[0].status == 200 and page[1] == Path(PAGE).read_bytes() and s.get(PAIRED, phone)[0].status == 200)
check("neither secret is in the page", first.encode() not in page[1] and phone.split("=")[1].encode() not in page[1])
check("its requests, as the page sends them", s.get("/api/state?t=paired", phone)[0].status == 200 and s.get("/api/events?t=paired", phone)[0].status == 200)
check("an action", b'"ok": true' in s.get("/api/action?t=paired", phone, "POST", '{"action": "a", "arg": ""}')[1])
check("the first code again, from another phone", s.scan(first) == "")
r, _ = s.get(f"/?c={first}", phone)
check("and from the paired one: the page", r.status == 303 and r.getheader("Set-Cookie") is None)
other = s.scan(second)
check("a second phone, and the first stays", other and s.get(PAIRED, other)[0].status == 200 and s.get(PAIRED, phone)[0].status == 200)
check("a made-up cookie", s.get("/", "guitarmood=" + "0" * 32)[0].status == 403 and s.get("/", "guitarmood=")[0].status == 403)
s.say("pair")
time.sleep(0.2)
check("OFF and on again: every phone out", s.get(PAIRED, phone)[0].status == 403 and s.get(PAIRED, other)[0].status == 403)
check("it ends", s.end() == 0)

s = Server("700 60000 60000")
old = s.code()
new = s.code()  # nobody scanned the first
check("a code that is too old", s.scan(old) == "" and s.scan(new) != "")
s.end()

s = Server("60000 1500 5000")
quiet, busy = s.scan(s.code()), s.scan(s.code())
stream = s.get("/api/events", busy)[0]
time.sleep(2.5)
check("a phone that was away", s.get("/api/state", quiet)[0].status == 403)
check("one that watched the whole time", s.get("/api/state", busy)[0].status == 200)
began = time.monotonic()
while stream.fp and stream.read1(9999) and time.monotonic() - began < 8:
    pass
check("its time ends the open page too", time.monotonic() - began < 6 and s.get("/api/state", busy)[0].status == 403)
s.end()

s = Server("60000 60000 60000")
s.say("token right")
check("a token still works beside it", s.get("/api/state?t=right")[0].status == 200 and s.get("/api/state?t=wrong")[0].status == 403)
s.end()
chrome = shutil.which("chromium") or shutil.which("google-chrome-stable")
if chrome:
    def opened(url):
        """The page as a browser with nothing saved shows it."""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            return subprocess.run([chrome, "--headless", "--disable-gpu", f"--user-data-dir={d}", "--no-first-run", "--timeout=2500", "--dump-dom", url],
                                  capture_output=True, text=True, timeout=30).stdout

    def ended(dom):
        return "expired" in dom.split("<body", 1)[-1].split(">", 1)[0]

    s = Server()
    dom = opened(f"http://127.0.0.1:{s.port}/?c={s.code()}")
    check("in a browser, one scan opens the live page", "<body" in dom and not ended(dom), dom[:300])
    dom = opened(f"http://127.0.0.1:{s.port}/?c={'0' * 32}")
    check("and a wrong code doesn't", "This link is old or wrong" in dom, dom[:300])
    s.end()
else:
    print("no Chromium here: the page itself wasn't opened")
print(f"{wrong} wrong")
sys.exit(wrong > 0)
