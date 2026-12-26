"""What the Blood phone server does when GuitarMood or a phone goes quiet. On 127.0.0.1, about 35 s.

    PYTHONPATH=<repo>:<repo>/guitarmood/src python blood/remote/side/limits.py
"""

import socket
import subprocess
import sys
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).resolve().parents[2] / "runner/side")]
import leave  # noqa: E402

leave.nothing()
from blood_server import BINARY, PAGE  # noqa: E402

wrong = 0


def check(name, ok, detail=""):
    global wrong
    wrong += not ok
    print(f"{'ok   ' if ok else 'WRONG'} {name} {detail}")


def start():
    p = subprocess.Popen([str(BINARY), "127.0.0.1", "0", str(PAGE)], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    port = int(p.stdout.readline().split()[1])
    p.stdin.write(b'token right\nstate {"v": 1}\n')
    p.stdin.flush()
    return p, port


def send(port, text):
    s = socket.create_connection(("127.0.0.1", port), timeout=40)
    s.sendall(text.replace(" HTTP/1.1\r\n", f" HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n").encode())
    return s


def threads(p):
    return Path(f"/proc/{p.pid}/status").read_text().split("Threads:")[1].split()[0]


p, port = start()
quiet = send(port, "GET / HT")  # never finishes its request
stream = send(port, "GET /api/events?t=right HTTP/1.1\r\n\r\n")
began = time.monotonic()
s = send(port, 'POST /api/action?t=right HTTP/1.1\r\nContent-Length: 2\r\n\r\n{}')
got = s.recv(9999)
check("an action GuitarMood doesn't answer", b"didn't answer in time" in got, f"{time.monotonic() - began:.1f} s")
p.stdin.write(b'answer 1 {"ok": true}\n'), p.stdin.flush()  # too late: nobody waits for it
s.sendall(b"GET /api/state?t=right HTTP/1.1\r\nHost: 127.0.0.1:%d\r\n\r\n" % port)
check("the late answer goes nowhere", b'"v": 1' in s.recv(9999))
s.sendall(b'POST /api/action?t=right HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nContent-Length: -5\r\n\r\n' % port)
check("a negative length is refused", b"400 Bad Request" in s.recv(9999))
crowd = [send(port, "GET / HT") for _ in range(200)]
time.sleep(0.3)
s = send(port, "GET /api/state?t=right HTTP/1.1\r\n\r\n")
check("200 strangers don't keep the phone out", b"200 OK" in s.recv(9999), f"{len(list(Path(f'/proc/{p.pid}/fd').iterdir()))} files, {threads(p)} threads")
text = b""
while b": ping" not in text and time.monotonic() - began < 20:
    text += stream.recv(9999)
check("a quiet stream gets a ping, and the strangers didn't end it", b": ping" in text, f"{time.monotonic() - began:.1f} s")
late = send(port, "GET / HT")
began = time.monotonic()
check("an unfinished request is let go", late.recv(99) == b"", f"{time.monotonic() - began:.1f} s")
p.stdin.close()
check("GuitarMood's end ends it", p.wait(2) == 0)
p, port = start()
p.kill(), p.wait()
print(f"{wrong} wrong")
sys.exit(wrong > 0)
