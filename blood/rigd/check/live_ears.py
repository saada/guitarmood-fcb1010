"""Listens at a running rigd's ears: live_ears.py SOCKET OUT HOLD, from the cycle on that the guitarist holds (guitar.c). The lines go to OUT/ears-judge and OUT/ears-tuner until rigd stops."""
import os, socket, sys, threading, time


def hear(ask, name):
    s = socket.socket(socket.AF_UNIX)
    s.connect(sys.argv[1])
    s.sendall(ask)
    with open(f"{sys.argv[2]}/{name}", "w") as out:
        for line in s.makefile():
            out.write(line)
            out.flush()


while not os.path.exists(sys.argv[3]):
    time.sleep(0.01)
for ask in ((b"judge 1.0\n", "ears-judge"), (b"tuner\n", "ears-tuner")):
    threading.Thread(target=hear, args=ask).start()
time.sleep(0.5)  # rigd looks for callers ten times a second
os.unlink(sys.argv[3])
