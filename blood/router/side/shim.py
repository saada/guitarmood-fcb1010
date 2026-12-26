"""blood_router.BloodRouter end to end, on ports made here: crashes, the fallback, unplugging, and one router at a time.

  python blood/router/side/shim.py        (blood_router.BINARY built; HOME and PYTHONPATH as for compare.py)

A pedal sends a numbered message every 2 ms, so every loss and every double shows. A watcher reads the sequencer's client list
the whole time: more than one router client, or two senders into the rig's port, is a failure. The Python router runs the
same unplugging for comparison.
"""

import os
import re
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(REPO), str(REPO / "blood/golden/router")]
import blood_router as br  # noqa: E402
import fcb_router as fr  # noqa: E402
import make  # noqa: E402
from alsa_midi import ControlChangeEvent, EventType, PortCaps, ProgramChangeEvent, SequencerClient  # noqa: E402

TAG = str(os.getpid())
PEDAL, RIG, OWN = f"Shim pedal {TAG}", f"Shim rig {TAG}", f"Shim router {TAG}"
fr.DEST = (RIG, "FCB")
STEP = 0.002
failed = 0


def check(what, ok, detail=""):
    global failed
    failed += not ok
    print(("ok    " if ok else "WRONG ") + what + (f": {detail}" if detail != "" else ""), flush=True)


def wait(cond, limit=8.0):
    end = time.monotonic() + limit
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.002)
    return False


class End:
    """The pedal's client or the rig's. replug() is a cable out and in again."""

    def __init__(self, name, port, caps):
        self.make = lambda: (c := SequencerClient(name), c.create_port(port, caps))
        self.client, self.port = self.make()

    def unplug(self):
        self.client.close()

    def plug(self):
        self.client, self.port = self.make()


class Bench:
    def __init__(self):
        self.pedal = End(PEDAL, "out", PortCaps.READ | PortCaps.SUBS_READ)
        self.rig = End(RIG, "FCB", PortCaps.WRITE | PortCaps.SUBS_WRITE)
        self.n, self.sent, self.got, self.midi = 0, {}, {}, []
        self.on, self.streaming, self.most, self.senders, self.looks = True, False, 0, 0, 0
        self.lock = threading.Lock()
        for f in (self._stream, self._listen, self._watch):
            threading.Thread(target=f, daemon=True).start()

    def send(self, ev):
        with self.lock:
            try:
                self.pedal.client.event_output(ev, port=self.pedal.port)
                self.pedal.client.drain_output()
            except Exception:  # noqa: BLE001 - unplugged
                pass

    def _stream(self):
        """Message k as a CC on channel 6: its controller and value are k's low 14 bits."""
        while self.on:
            if self.streaming:
                k = self.n
                self.n += 1
                self.sent[k] = time.monotonic()
                self.send(ControlChangeEvent(channel=5, param=k >> 7 & 127, value=k & 127))
            time.sleep(STEP)

    def _listen(self):
        while self.on:
            try:
                e = self.rig.client.event_input(timeout=0.05)
            except Exception:  # noqa: BLE001 - unplugged
                time.sleep(0.01)
                continue
            if e is None:
                continue
            now = time.monotonic()
            if e.type == EventType.CONTROLLER and e.channel == 5:
                self.got.setdefault(e.param << 7 | e.value, []).append(now)
            elif e.type == EventType.CONTROLLER:
                self.midi.append(("cc", e.channel, e.param, e.value))
            elif e.type == EventType.PGMCHANGE:
                self.midi.append(("pc", e.channel, e.value))
            elif e.type == EventType.CONTROL14:
                self.midi.append(("c14", e.channel, e.param, e.value))

    def _watch(self):
        while self.on:
            text = Path("/proc/asound/seq/clients").read_text()
            self.most = max(self.most, text.count(f'"{OWN}"'))
            rig = re.search(rf'"{RIG}".*?(?=\nClient|\Z)', text, re.S)
            froms = re.findall(r"Connected From: (.*)", rig[0]) if rig else []
            self.senders = max(self.senders, sum(len(f.split(",")) for f in froms))
            self.looks += 1
            time.sleep(0.0005)

    def owners(self):
        return Path("/proc/asound/seq/clients").read_text().count(f'"{OWN}"')

    def around(self, action, settle=1.0, judge=True):
        """Streams through `action`. -> (messages lost, longest silence in ms)."""
        first = self.n
        self.streaming = True
        time.sleep(0.5)
        action()
        time.sleep(settle)
        self.streaming = False
        time.sleep(0.1)
        ks = range(first, self.n)
        lost = [k for k in ks if k not in self.got]
        times = [self.sent[ks[0]]] + sorted(t for k in ks for t in self.got.get(k, []))
        if not judge:
            return len(lost), max(b - a for a, b in zip(times, times[1:])) * 1000
        check("nothing came twice", all(len(self.got.get(k, [])) <= 1 for k in ks))
        check("the stream was back at its end", ks[-1] in self.got)
        return len(lost), max(b - a for a, b in zip(times, times[1:])) * 1000


def start(cls, **kw):
    table, ranges, exp_a = make.load("layout")
    news, status = [], []
    r = cls(source=PEDAL, dest=fr.DEST, name=OWN, table=table, watch=False, on_events=lambda a, e: news.append((a, e)),
            on_status=status.append)
    r.translator = fr.Translator(table, ranges, exp_a)
    r.news, r.status = news, status
    r.gig = kw.get("gig")
    r.thread = threading.Thread(target=r.run, daemon=True)
    r.thread.start()
    check(f"{cls.__name__} starts", r.ready.wait(5))
    time.sleep(0.3)
    return r


def stop(b, r):
    t0 = time.monotonic()
    r.stop()
    check("stops within GuitarMood's 2 s", r.closed.wait(2), f"{(time.monotonic() - t0) * 1000:.0f} ms")
    r.thread.join(3)
    check("no router is left", b.owners() == 0)
    me = b.pedal.client
    subs = [(s.addr.client_id, s.addr.port_id) for s in me.list_port_subscribers(b.pedal.port)]
    check("the pedal is linked back to the rig", subs == [(b.rig.client.client_id, b.rig.port.port_id)], subs)


def kill(r):
    p = r.proc
    p.kill()
    wait(lambda: r.proc is not p or br._gave_up)


def address(bank, sw):
    a = fr.address(bank, sw)
    return ProgramChangeEvent(channel=a[1], value=a[2]) if a[0] == "pc" else ControlChangeEvent(channel=a[1], param=a[2], value=a[3])


class FakePractice:
    def press(self, action, arg=None):
        return f"did {action} {arg}"

    def close(self):
        self.closed = True


def crashes(b):
    r = start(br.BloodRouter, gig=lambda a: "GIG has it" if a == "play" else None)
    r.practice = FakePractice()
    b.send(address(9, 1)), b.send(address(9, 2))
    wait(lambda: len([e for _, e in r.news if e and e[0][0] == "shorts"]) == 2)
    said = [e[0] for _, e in r.news if e and e[0][0] == "shorts"]
    check("GIG answers first, Practice the rest", said == [("shorts", "GIG has it"), ("shorts", "did slower None")], said)
    r.inject(("shorts", "drill", "x"))
    check("Practice answers the screen", wait(lambda: (None, [("shorts", "did drill x")]) in r.news))
    pc = next(e[2] for e in r.translator.table[0, 1] if e[:2] == ("pc", 0))
    b.send(address(0, 1)), b.send(address(0, 9)), b.send(ControlChangeEvent(channel=0, param=7, value=64))
    time.sleep(0.5)
    wants = [fr.address(0, 9)] * 2
    model = fr.Translator(r.translator.table, {}, "wah")
    model.translate(fr.address(0, 1), 0.0), model.translate(wants[0], 0.0)
    third = [e for e in model.translate(wants[1], 0.0)[1] if e[0] == "cc"]
    lost, gap = b.around(lambda: kill(r))
    print(f"      kill -9: {lost} of {b.n} messages lost, {gap:.0f} ms of silence")
    check("back within half a second", gap < 500)
    b.midi.clear()
    b.send(address(0, 9))
    time.sleep(0.2)
    check("the next stomp goes on from before the crash", b.midi == third, b.midi)
    b.midi.clear()
    b.send(ControlChangeEvent(channel=0, param=7, value=65))
    time.sleep(0.3)
    want = fr.volume14_for_db(fr.volume_taper_db(65 / 127))
    v = [e[3] for e in b.midi if e[0] == "c14"]
    check("EXP B goes on without a jump", bool(v) and v == sorted(v) and v[-1] == want and v[0] >= fr.volume14_for_db(fr.volume_taper_db(64 / 127)), v)
    lost, gap = b.around(lambda: kill(r))
    print(f"      kill -9 again: {lost} lost, {gap:.0f} ms")
    lost, gap = b.around(lambda: kill(r), settle=2.0)
    print(f"      third kill -9, the Python router takes over: {lost} lost, {gap:.0f} ms")
    check("the Python router plays", br._gave_up and r.client is not None and any("routerWarning" in s for s in r.status))
    b.midi.clear()
    b.send(address(0, 9))
    time.sleep(0.2)
    check("and goes on from there too", [e for e in b.midi if e[0] == "cc"] == [e for e in model.translate(wants[0], 0.0)[1] if e[0] == "cc"], b.midi)
    check("with the preset", r.translator.heavy_pc == pc)
    check("three crashes and the takeover: one sender into the rig at most", b.senders == 1, b.senders)
    b.senders = 0
    stop(b, r)  # the Python router's own close links the pedal first (docs/blood-old-bugs.md)
    print(f"      the Python router's shutdown: up to {b.senders} senders at once")


def unplugging(b, cls):
    r = start(cls)
    old = cls is fr.Router
    for what, end in (("pedal", b.pedal), ("rig", b.rig)):
        def out_and_in(end=end):
            with b.lock:
                end.unplug()
            time.sleep(0.3)
            with b.lock:
                end.plug()
        lost, gap = b.around(out_and_in, settle=1.6, judge=not old)
        print(f"      {cls.__name__}: {what} out for 300 ms: {lost} messages lost, {gap:.0f} ms of silence"
              + ("" if r.thread.is_alive() else ". It died: the engine starts a new one 2 s later"))
    if r.thread.is_alive():
        stop(b, r)
    else:
        r.closed.wait(2)


def endings(b):
    """A crash and a stop at the same moment, both orders, then this process's own death."""
    for k in range(10):
        br._ends.clear()
        r = start(br.BloodRouter)
        p = r.proc
        if k % 2:
            r.stop()
            p.kill()
        else:
            p.kill()
            time.sleep(0.001 * k)
            r.stop()
        ok = r.closed.wait(2)
        r.thread.join(3)
        check(f"crash and stop together {k}", ok and b.owners() == 0 and not r.thread.is_alive())
    code = ("import sys, os; sys.argv=['x']; sys.path.insert(0, %r); import shim; import blood_router as br\n"
            "shim.PEDAL, shim.RIG, shim.OWN = %r, %r, %r\nshim.fr.DEST = (shim.RIG, 'FCB')\nr = shim.start(br.BloodRouter); print('up', flush=True)\nimport time; time.sleep(60)")
    child = subprocess.Popen([sys.executable, "-c", code % (str(Path(__file__).parent), PEDAL, RIG, OWN)], stdout=subprocess.PIPE, text=True)
    while (line := child.stdout.readline()) and line.strip() != "up":
        pass
    check("a router under another process", b.owners() == 1)
    child.send_signal(signal.SIGKILL)
    child.wait()
    check("GuitarMood's own kill -9 takes the program with it", wait(lambda: b.owners() == 0, 2))


def main():
    b = Bench()
    try:
        crashes(b)
        br._ends.clear()
        br._gave_up = False
        b.senders = 0
        unplugging(b, br.BloodRouter)
        check("no crash from unplugging", not br._ends)
        endings(b)
        check("the Blood router unplugged, crashed and stopped: one sender into the rig at most", b.senders == 1, b.senders)
        unplugging(b, fr.Router)
    finally:
        b.on = False
        time.sleep(0.1)
    check("never two routers", b.most == 1, f"most {b.most} in {b.looks} looks")
    print(f"{failed} wrong")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
