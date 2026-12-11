"""D67 bench: what the phone remote costs and how fast it answers, on localhost, on D67's made-up
Shorts folder (fixture.py), with GuitarMood's Remote and a stand-in for the Bridge that reads and
writes Practice's files the way the Bridge does with no router.

  uv run --project guitarmood python experiments/d67/remote_bench.py [IDLE_S]

Writes experiments/d67/latency.csv (every request) and experiments/d67/bench.csv (the summary).
Nothing reaches the rig: no router, no player, no Qtractor.
"""

import csv
import gzip
import json
import os
import shutil
import statistics
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fixture  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="d67-"))
os.environ["SHORTS_SECTION"] = str(fixture.build(TMP))  # before practice.py is imported
os.environ["GUITARMOOD_REMOTE_CACHE"] = str(TMP / "cache")

from PySide6.QtCore import QCoreApplication, QObject, Signal  # noqa: E402

from guitarmood import remote, theme  # noqa: E402
from guitarmood.board import qr  # noqa: E402

pm = qr.fcb_router.practice_mod
IDLE_S = float(sys.argv[1]) if len(sys.argv) > 1 else 60.0


class FilesBridge(QObject):
    """The Bridge's SHORTS side with no router: _refresh_shorts as app.py has it, select/hear on
    the files, and any other press answered the way the router's answer arrives (a refresh)."""
    shortsChanged = Signal()
    themeChanged = Signal()

    def __init__(self):
        super().__init__()
        self.colors, self.status = theme.palette(), {"engine": "demo"}
        self.shorts = {}
        self.refresh("")

    def refresh(self, text):
        lib = pm.library()
        sections = [{"id": x["id"], "name": x["name"], "seconds": round(x["end"] - x.get("first_note", x["cue"]), 1),
                     "backing": bool(x.get("backing_record"))} for x in lib]
        cur = pm.current_id()
        self.shorts = {"sections": sections, "current": cur or "", "hear": pm.hearing(), "coach": pm.coach_status(),
                       "name": next((x["name"] for x in sections if x["id"] == cur), ""), "text": text}
        self.shortsChanged.emit()

    def shortsAction(self, action, arg):
        if action == "select":
            pm.select(arg)
        elif action == "hear":
            pm.save_hearing(arg)
        self.refresh(f"{action} {arg}".strip())


class Hop(QObject):
    """Runs a function on the Qt thread (a QTimer made on another thread would never fire)."""
    go = Signal(object)

    def __init__(self):
        super().__init__()
        self.go.connect(self._do)

    def _do(self, f):
        f()


class Takes(QObject):  # keep/remove aren't benched
    state = {"confirm": ""}


def pctl(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))]


def cpu_of_threads(names):
    """CPU seconds (user + system) of this process's threads whose names start with one of names."""
    total = 0.0
    tick = os.sysconf("SC_CLK_TCK")
    for t in threading.enumerate():
        if t.native_id and any(t.name.startswith(n) for n in names):
            try:
                f = Path(f"/proc/self/task/{t.native_id}/stat").read_text().rsplit(")", 1)[1].split()
                total += (int(f[11]) + int(f[12])) / tick
            except OSError:
                pass
    return total


def main():
    app = QCoreApplication([])
    bridge = FilesBridge()
    rm = remote.Remote(bridge, Takes(), router=lambda: None)
    rm.start(host="127.0.0.1", port=0)
    hop = Hop()
    url = rm.state["url"]
    base, tok = url.split("/?t=")
    rows, summary = [], []

    def get(path, data=None):
        req = urllib.request.Request(f"{base}{path}{'&' if '?' in path else '?'}t={tok}",
                                     data=json.dumps(data).encode() if data is not None else None,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.read()

    def add(metric, values, unit, note=""):
        summary.append({"metric": metric, "n": len(values), "median": round(statistics.median(values), 3),
                        "p95": round(pctl(values, 0.95), 3), "max": round(max(values), 3), "unit": unit, "note": note})

    def bench():
        try:
            # the page
            page = remote.PAGE.read_bytes()
            add("page bytes", [len(page)], "B")
            add("page bytes gzip", [len(gzip.compress(page, 9))], "B", "for comparison; served uncompressed on the LAN")
            st = get("/api/state")
            add("state bytes", [len(st)], "B", "3 Sections, 12 passes (last with 16 bars), 3 Takes")
            # GET /api/state
            ms = []
            for i in range(300):
                t = time.perf_counter()
                get("/api/state")
                ms.append(1000 * (time.perf_counter() - t))
                rows.append(("state", i, round(ms[-1], 3)))
            add("GET /api/state round trip", ms, "ms", "a new TCP connection each")
            # POST /api/action: hear song/backing, a real file write and refresh on the Qt thread
            ms = []
            for i in range(300):
                t = time.perf_counter()
                res = json.loads(get("/api/action", {"action": "hear", "arg": "song" if i % 2 else "backing"}))
                ms.append(1000 * (time.perf_counter() - t))
                assert res["ok"], res
                rows.append(("action", i, round(ms[-1], 3)))
            add("POST /api/action round trip", ms, "ms", "hear song/backing: Practice's file written and re-read on the Qt thread")
            # tap -> the phone's event stream shows it
            ms, got = [], {}
            cond = threading.Condition()

            def listen():
                with urllib.request.urlopen(f"{base}/api/events?t={tok}", timeout=30) as r:
                    for line in r:
                        if line.startswith(b"data: "):
                            s = json.loads(line[6:])
                            with cond:
                                got["hear"], got["t"] = s["hear"], time.perf_counter()
                                cond.notify_all()
                        if got.get("stop"):
                            return
            threading.Thread(target=listen, daemon=True, name="bench-sse").start()
            time.sleep(0.5)
            for i in range(100):
                want = "backing" if bridge.shorts["hear"] == "song" else "song"
                t = time.perf_counter()
                threading.Thread(target=get, args=("/api/action", {"action": "hear", "arg": want}), daemon=True).start()
                with cond:
                    cond.wait_for(lambda: got.get("hear") == want, 5)
                    ms.append(1000 * (got["t"] - t))
                rows.append(("tap_to_event", i, round(ms[-1], 3)))
                time.sleep(0.05)
            add("tap -> event stream update", ms, "ms", "from the POST leaving to the new state arriving on the open stream")
            got["stop"] = True
            # the snapshot on the Qt thread
            ms = []
            done = threading.Event()

            def snaps():
                for _ in range(200):
                    t = time.perf_counter()
                    json.dumps(rm.snapshot())
                    ms.append(1000 * (time.perf_counter() - t))
                done.set()
            hop.go.emit(snaps)
            done.wait(30)
            add("snapshot build + JSON (Qt thread)", ms, "ms")
            ms = []
            done.clear()

            def takes():
                for _ in range(50):
                    t = time.perf_counter()
                    rm._refresh_takes()
                    ms.append(1000 * (time.perf_counter() - t))
                done.set()
            hop.go.emit(takes)
            done.wait(30)
            add("Takes list refresh (Qt thread)", ms, "ms", "3 Takes; on Practice's word, the Takes tab and keep/delete only")
            # a Take on the phone: the AAC copy (cold), then cached
            for t in rm.snapshot()["takes"]:
                src = sum(os.path.getsize(s) for s in rm._media[t["id"]]["media"][1])
                c0 = time.perf_counter()
                body = get(f"/media/{t['id']}")
                cold = 1000 * (time.perf_counter() - c0)
                c0 = time.perf_counter()
                get(f"/media/{t['id']}")
                warm = 1000 * (time.perf_counter() - c0)
                add(f"Take '{t['label']}' cold (AAC copy made)", [cold], "ms", f"30 s; {src} B of WAV -> {len(body)} B")
                add(f"Take '{t['label']}' cached", [warm], "ms")
            # idle: one phone connected and nothing changing, then the remote off
            for phase in ("on, one phone, idle", "off"):
                if phase == "off":
                    hop.go.emit(rm.stop)
                    time.sleep(1.0)
                else:
                    threading.Thread(target=lambda: urllib.request.urlopen(f"{base}/api/events?t={tok}", timeout=IDLE_S + 30).read(),
                                     daemon=True, name="bench-idle-phone").start()
                    time.sleep(1.0)
                p0, w0 = time.process_time(), time.perf_counter()
                th0 = cpu_of_threads(("remote-http", "Thread-"))
                time.sleep(IDLE_S)
                p1, w1 = time.process_time(), time.perf_counter()
                th1 = cpu_of_threads(("remote-http", "Thread-"))
                add(f"process CPU, {phase}", [100 * (p1 - p0) / (w1 - w0)], "% of a core", f"{IDLE_S:.0f} s; the whole bench process")
                if phase != "off":
                    add(f"server threads' CPU, {phase}", [100 * (th1 - th0) / (w1 - w0)], "% of a core",
                        "remote-http + its request threads, from /proc/self/task (10 ms ticks)")
        finally:
            hop.go.emit(lambda: app.exit(0))

    threading.Thread(target=bench, daemon=True, name="bench").start()
    app.exec()
    rm.shutdown()
    shutil.rmtree(TMP, ignore_errors=True)
    with (HERE / "latency.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["kind", "i", "ms"])
        w.writerows(rows)
    with (HERE / "bench.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, ["metric", "n", "median", "p95", "max", "unit", "note"])
        w.writeheader()
        w.writerows(summary)
    for s in summary:
        print(f"{s['metric']:<48} n={s['n']:<4} median {s['median']:>10} p95 {s['p95']:>10} max {s['max']:>10} {s['unit']}  {s['note']}")


if __name__ == "__main__":
    main()
