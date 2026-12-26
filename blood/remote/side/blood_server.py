"""The Blood phone server in place of remote.make_server's: same constructor, same three methods. Nothing in the app uses it.

As a pytest plugin it puts the Blood server under GuitarMood's own tests (see blood/remote/README.md).
"""

import json
import os
import socket
import subprocess
import threading
from pathlib import Path

from guitarmood import remote as remote_mod

PAGE = Path(__file__).resolve().parents[1] / "page.html"  # the phone's own page; compare.py gives both servers the old one
BINARY = Path(os.environ.get("PHONE_SERVER_BINARY") or Path(__file__).resolve().parents[1] / "app/phone-server")


class BloodServer:
    def __init__(self, remote, host, port):
        self.remote, self.streams, self.sent = remote, 0, -1
        self.lock = threading.Lock()
        self.proc = subprocess.Popen([str(BINARY), socket.gethostbyname(host), str(port), str(remote_mod.PAGE)],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        word = self.proc.stdout.readline().split()
        if word[:1] != [b"listening"]:
            raise OSError(self.proc.communicate()[1].decode(errors="replace").strip() or "the phone server didn't start")
        self.server_address = (host, int(word[1]))

    def say(self, line):
        try:
            with self.lock:
                self.proc.stdin.write(line.encode() + b"\n")
                self.proc.stdin.flush()
        except (OSError, ValueError):
            pass  # it has ended

    def push(self):
        """The newest snapshot, once."""
        with self.lock:
            v, snap = self.remote.current()
            if v == self.sent:
                return
            self.sent = v
            try:
                self.proc.stdin.write(f"state {json.dumps(snap)}\n".encode())
                self.proc.stdin.flush()
            except (OSError, ValueError):
                pass

    def watch(self):
        while (got := self.remote.wait_change(self.sent, self)) is not False:
            if got:
                self.push()

    def ask(self, n, text):
        req = json.loads(text.partition(" ")[2])  # after which phone it is
        res = self.remote.call(str(req["action"]), req["arg"])
        self.push()  # the phone reads the state right after its answer
        self.say(f"answer {n} {json.dumps(res)}")

    def media(self, n, tid):
        try:
            got = self.remote.media(tid)
            word = "none" if got is None else f"file {got[1]} {got[0]}"
        except OSError as e:
            word = "error " + json.dumps(str(e))
        except Exception:  # noqa: BLE001 - the old server's thread ends here too
            word = "drop"
        self.say(f"media {n} {word if chr(10) not in word else 'drop'}")

    def serve_forever(self, poll_interval=0.5):
        self.say(f"token {self.remote._token}")
        self.push()
        threading.Thread(target=self.watch, daemon=True).start()
        for line in self.proc.stdout:
            what, _, rest = line.decode().rstrip("\n").partition(" ")
            if what == "stream":
                self.streams += int(rest)
                self.remote.stream_opened(int(rest))
            elif what in ("ask", "media"):
                threading.Thread(target=getattr(self, what), args=rest.split(" ", 1), daemon=True).start()
        if self.streams:
            self.remote.stream_opened(-self.streams)

    def shutdown(self):
        self.say("stop")
        try:
            self.proc.wait(2)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()

    def server_close(self):
        self.proc.stdin.close()


def pytest_configure(config):
    remote_mod.make_server = BloodServer
