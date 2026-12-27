"""A mouse for a private Wayland display, spoken to straight on its socket (zwlr_virtual_pointer_v1), so nothing needs installing.

    python hands.py SOCKET WIDTH HEIGHT < lines        click X Y | drag X Y X2 Y2 | wheel X Y AMOUNT | tilt X Y AMOUNT | swipe X Y DX DY, each answered with "ok"

SOCKET is a whole path: it never looks at WAYLAND_DISPLAY, so it can't reach the desktop it is started from by mistake.
"""

import socket
import struct
import sys
import time

BUTTON_LEFT = 0x110


def text(s):
    b = s.encode() + b"\0"
    return struct.pack("<I", len(b)) + b + b"\0" * (-len(b) % 4)


class Mouse:
    def __init__(self, path, w, h):
        self.s = socket.socket(socket.AF_UNIX)
        self.s.connect(path)
        self.w, self.h = w, h
        self.send(1, 1, struct.pack("<I", 2))  # wl_display.get_registry -> 2
        self.send(1, 0, struct.pack("<I", 3))  # sync -> 3
        name, seen = None, b""
        while name is None:
            seen += self.s.recv(65536)
            while len(seen) >= 8 and len(seen) >= (size := struct.unpack_from("<I", seen, 4)[0] >> 16):
                who, op = struct.unpack_from("<I", seen)[0], struct.unpack_from("<I", seen, 4)[0] & 0xFFFF
                if who == 2 and op == 0:
                    n = struct.unpack_from("<I", seen, 12)[0]
                    if seen[16 : 16 + n - 1] == b"zwlr_virtual_pointer_manager_v1":
                        name = struct.unpack_from("<I", seen, 8)[0]
                elif who == 3 and name is None:
                    sys.exit("this display has no virtual pointer")
                seen = seen[size:]
        self.send(2, 0, struct.pack("<I", name) + text("zwlr_virtual_pointer_manager_v1") + struct.pack("<II", 1, 4))
        self.send(4, 0, struct.pack("<II", 0, 5))  # any seat, the pointer is 5

    def send(self, who, op, body=b""):
        self.s.sendall(struct.pack("<II", who, (8 + len(body)) << 16 | op) + body)

    def now(self):
        return int(time.monotonic() * 1000) & 0xFFFFFFFF

    def move(self, x, y):
        self.send(5, 1, struct.pack("<IIIII", self.now(), int(x), int(y), self.w, self.h))
        self.send(5, 4)
        time.sleep(0.05)

    def click(self, x, y):
        self.move(x, y)
        for down in (1, 0):
            self.send(5, 2, struct.pack("<III", self.now(), BUTTON_LEFT, down))
            self.send(5, 4)
            time.sleep(0.04)

    def drag(self, x, y, x2, y2):
        self.move(x, y)
        self.send(5, 2, struct.pack("<III", self.now(), BUTTON_LEFT, 1))
        self.send(5, 4)
        for i in range(1, 9):
            self.move(x + (x2 - x) * i / 8, y + (y2 - y) * i / 8)
        self.send(5, 2, struct.pack("<III", self.now(), BUTTON_LEFT, 0))
        self.send(5, 4)
        time.sleep(0.04)

    def wheel(self, x, y, amount):
        self.move(x, y)
        self.send(5, 3, struct.pack("<IIi", self.now(), 0, int(float(amount) * 256)))
        self.send(5, 4)


    def tilt(self, x, y, amount):
        """A wheel pushed sideways."""
        self.move(x, y)
        self.send(5, 5, struct.pack("<I", 3))
        self.send(5, 3, struct.pack("<IIi", self.now(), 1, int(amount * 256)))
        self.send(5, 4)

    def swipe(self, x, y, dx, dy):
        """Two fingers on a touchpad, both ways in each frame, and then lifted."""
        self.move(x, y)
        for _ in range(10):
            self.send(5, 5, struct.pack("<I", 1))
            for axis, by in ((0, dy), (1, dx)):
                if by:
                    self.send(5, 3, struct.pack("<IIi", self.now(), axis, round(by / 10 * 256)))
            self.send(5, 4)
            time.sleep(0.012)
        self.send(5, 5, struct.pack("<I", 1))
        for axis in (0, 1):
            self.send(5, 6, struct.pack("<II", self.now(), axis))
        self.send(5, 4)


def main():
    m = Mouse(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]))
    for line in sys.stdin:
        w = line.split()
        {"click": m.click, "drag": m.drag, "wheel": m.wheel, "tilt": m.tilt, "swipe": m.swipe}[w[0]](*(float(x) for x in w[1:]))
        print("ok", flush=True)


if __name__ == "__main__":
    main()
