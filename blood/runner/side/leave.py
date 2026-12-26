"""Nothing a check starts outlives it, however it ends: its own end, a mistake, Ctrl-C, `timeout`'s TERM, or a -9.

    import leave; leave.nothing()        first thing, before anything is started

The check goes on in a process below two others. The first is the one its caller knows: it passes signals on and says how it ended. The
second is in a session of its own and is who the kernel gives orphans to, so a program that made itself a session is found too. When the
check has ended, or the first process has died even of a -9, the second kills all that's left. A check that passed but left something
running ends with 1 and says what.
"""
import ctypes
import os
import signal
import sys
import time
from pathlib import Path

PDEATHSIG, SUBREAPER = 1, 36
ASKED = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)
GRACE_S = 8.0  # for a check that's asked to end: its own `finally`
done = False


def prctl(what, value):
    if ctypes.CDLL(None, use_errno=True).prctl(what, value, 0, 0, 0):
        raise OSError(ctypes.get_errno(), "prctl")


def below(top):
    """Every process under `top` that still runs, with its words."""
    kids = {}
    for p in Path("/proc").iterdir():
        if p.name.isdigit():
            try:
                state, parent = (p / "stat").read_text().rsplit(")", 1)[1].split()[:2]
                if state != "Z":
                    kids.setdefault(int(parent), []).append((int(p.name), (p / "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace").strip()))
            except (OSError, ValueError):
                pass
    out, look = [], [top]
    while look:
        for pid, words in kids.get(look.pop(), []):
            out.append((pid, words))
            look.append(pid)
    return out


def reap():
    """Those that ended -> {pid: status}"""
    out = {}
    while True:
        try:
            pid, status = os.waitpid(-1, os.WNOHANG)
        except ChildProcessError:
            return out
        if not pid:
            return out
        out[pid] = status


def keeper(first):
    """The second process: starts the check, then ends what it left. Never returns in this process."""
    asked = []
    for s in ASKED:
        signal.signal(s, lambda n, _: asked.append(n))
    prctl(SUBREAPER, 1)
    prctl(PDEATHSIG, signal.SIGTERM)
    if os.getppid() != first:
        os._exit(1)
    me = os.getpid()
    check = os.fork()
    if not check:
        prctl(PDEATHSIG, signal.SIGTERM)
        if os.getppid() != me:
            os._exit(1)
        signal.signal(signal.SIGINT, signal.default_int_handler)  # a script's background has it off, for everything below too
        signal.signal(signal.SIGHUP, signal.SIG_DFL)
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
        return
    status, kill_at = None, None
    while status is None:
        status = reap().get(check)
        if asked and kill_at is None:
            os.kill(check, signal.SIGTERM)
            kill_at = time.monotonic() + GRACE_S
        if kill_at and time.monotonic() > kill_at and status is None:
            os.kill(check, signal.SIGKILL)
        time.sleep(0.02)
    end = time.monotonic() + (0 if asked else 1.5)  # what's on its way out may finish
    while below(me) and time.monotonic() < end and not asked:
        reap()
        time.sleep(0.02)
    left = below(me)
    while now := below(me):
        for pid, _ in now:
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        reap()
        time.sleep(0.02)
    code = os.waitstatus_to_exitcode(status)
    if left and not asked:
        print("left running, and ended now:", *(f"\n  {pid} {words[:200]}" for pid, words in left), file=sys.stderr, flush=True)
        code = code or 1
    os._exit(code if code >= 0 else 128 - code)


def nothing():
    global done
    if done:
        return
    done = True
    sys.stdout.flush()
    sys.stderr.flush()
    first = os.getpid()
    second = os.fork()
    if not second:
        os.setsid()
        return keeper(first)
    for s in ASKED:
        signal.signal(s, lambda n, _: os.kill(second, signal.SIGTERM))
    while True:
        try:
            _, status = os.waitpid(second, 0)
            break
        except InterruptedError:
            pass
    code = os.waitstatus_to_exitcode(status)
    os._exit(code if code >= 0 else 128 - code)
