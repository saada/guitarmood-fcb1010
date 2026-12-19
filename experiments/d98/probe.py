"""GuitarMood startup / panel / idle / press probe (perf baseline b/gm_probe.py, extended for D98: per-thread
schedstat CPU, context switches as wakeups, timer-event counts, an event/flush/frame trace). Run with GuitarMood's venv:

  GM_T0=<epoch at spawn> uv run --no-sync --project guitarmood python gm_probe.py OUT.json [panels]

Wraps app.run() without editing it: a QQmlApplicationEngine subclass times load(), the root window's
first frameSwapped is the first frame, "ready" is the bridge's engine status leaving "starting".
With `panels`, after ready it opens each panel property on the root window and times the frame that
shows it (first = component created, second = reopened), then idles 20 s and reads CPU and memory.
"""
import json
import os
import sys
import time

T_PY = time.time()
OUT = sys.argv[1]
PANELS = "panels" in sys.argv[2:]
IDLE_S = float(os.environ.get("GM_IDLE_S", "20"))
T0 = float(os.environ.get("GM_T0", T_PY))
ev = {"python_start": T_PY - T0}


def mark(k):
    ev.setdefault(k, time.time() - T0)


import guitarmood.app as A  # noqa: E402
mark("imported")
from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402

holder = {}
FIFO = os.environ.get("GM_FIFO")
if FIFO:
    import threading

    def _open_writer():
        holder["fifo"] = open(FIFO, "w", buffering=1)  # blocks until the app's `cat FIFO` opens it
    threading.Thread(target=_open_writer, daemon=True).start()
BaseEngine, BaseBridge = A.QQmlApplicationEngine, A.Bridge


TRACE = []
if os.environ.get("GM_TRACE"):
    _oe, _fl, _arm = BaseBridge._on_event, BaseBridge._flush, getattr(BaseBridge, "_arm", None)
    def _on_event(self, ev, via="pedal"):
        TRACE.append(("ev", time.time() - T0, str(ev)[:40]))
        return _oe(self, ev, via)
    def _flush(self):
        TRACE.append(("flush", time.time() - T0))
        try:
            return _fl(self)
        finally:
            TRACE.append(("flush_end", time.time() - T0))
    BaseBridge._on_event, BaseBridge._flush = _on_event, _flush
    if _arm:
        def _arm2(self):
            TRACE.append(("arm", time.time() - T0))
            return _arm(self)
        BaseBridge._arm = _arm2


class Bridge(BaseBridge):
    def __init__(self, *a, **k):
        mark("bridge_init_start")
        super().__init__(*a, **k)
        mark("bridge_init_done")
        holder["bridge"] = self


class Engine(BaseEngine):
    def load(self, url):
        mark("qml_load_start")
        super().load(url)
        mark("qml_load_done")
        roots = self.rootObjects()
        if roots:
            win = roots[0]
            holder["win"] = win
            win.frameSwapped.connect(on_frame)
            QTimer.singleShot(0, after_load)


frames = []


def on_frame():
    frames.append(time.time() - T0)
    TRACE.append(("frame", frames[-1]))
    mark("first_frame")


def proc_cpu():
    """CPU seconds of every thread, ns resolution (schedstat), not the 10 ms ticks of stat."""
    tot = 0
    for t in os.listdir("/proc/self/task"):
        try:
            with open(f"/proc/self/task/{t}/schedstat") as f:
                tot += int(f.read().split()[0])
        except OSError:
            pass
    return tot / 1e9


def thread_cpu():
    """{"tid name": CPU seconds} per thread (schedstat)."""
    out = {}
    for t in os.listdir("/proc/self/task"):
        try:
            with open(f"/proc/self/task/{t}/schedstat") as f:
                ns = int(f.read().split()[0])
            with open(f"/proc/self/task/{t}/comm") as f:
                name = f.read().strip()
        except OSError:
            continue
        out[f"{'main' if int(t) == os.getpid() else t} {name}"] = ns / 1e9
    return out


def proc_cpu_ticks():
    with open("/proc/self/stat") as f:
        p = f.read().rsplit(")", 1)[1].split()
    return (int(p[11]) + int(p[12])) / os.sysconf("SC_CLK_TCK")


def mem():
    r = {}
    with open("/proc/self/smaps_rollup") as f:
        for line in f:
            k, v = line.split(":", 1)
            if k in ("Rss", "Pss"):
                r[k.lower() + "_mb"] = round(int(v.split()[0]) / 1024, 1)
    with open("/proc/self/status") as f:
        for line in f:
            if line.startswith("Threads:"):
                r["threads"] = int(line.split()[1])
    return r


def ctx():
    """Voluntary + involuntary context switches: (main thread, whole process). A wakeup of a thread
    that slept is one voluntary switch when it sleeps again."""
    def read(path):
        v = 0
        with open(path) as f:
            for line in f:
                if line.startswith(("voluntary_ctxt_switches", "nonvoluntary_ctxt_switches")):
                    v += int(line.split()[1])
        return v
    me = os.getpid()
    main = read(f"/proc/self/task/{me}/status")
    tot = 0
    for t in os.listdir("/proc/self/task"):
        try:
            tot += read(f"/proc/self/task/{t}/status")
        except OSError:
            pass
    return main, tot


def children_cpu():
    """CPU of child processes still running (pw-top, pw-record...)."""
    out = []
    me = os.getpid()
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            with open(f"/proc/{d}/stat") as f:
                s = f.read()
            ppid = int(s.rsplit(")", 1)[1].split()[1])
            if ppid == me:
                out.append(s.split("(", 1)[1].split(")", 1)[0])
        except OSError:
            pass
    return out


PANEL_PROPS = ["guitarsOpen", "vibeOpen", "shortsOpen", "dropsOpen", "notesOpen", "historyOpen", "setlistOpen",
               "progressOpen", "pipelineOpen", "getStartedOpen", "fcbOpen", "takesOpen", "camerasOpen", "studioOpen"]


def after_load():
    win = holder["win"]
    app = QGuiApplication.instance()

    def wait_ready(n=[0]):
        b = holder.get("bridge")
        st = (b.status or {}).get("engine") if b is not None else None
        if st and st != "starting":
            ev["ready_status"] = st
            mark("ready")
            QTimer.singleShot(int(os.environ.get("GM_SETTLE_MS", "1500")), start_panels if PANELS else start_idle)
            return
        n[0] += 1
        if n[0] > 3000:
            ev["ready_status"] = f"timeout:{st}"
            return start_idle()
        QTimer.singleShot(5, wait_ready)

    panel_res = []
    queue = [(p, k) for p in PANEL_PROPS for k in ("first", "second")]

    def start_panels():
        step()

    def step():
        if not queue:
            ev["panels"] = panel_res
            return QTimer.singleShot(1000, start_idle)
        prop, kind = queue.pop(0)
        n0 = len(frames)
        t = time.time()
        win.setProperty(prop, True)
        t_set = time.time() - t

        def done(k=[0]):
            if len(frames) > n0 or k[0] > 400:
                panel_res.append({"panel": prop, "open": kind, "set_ms": round(t_set * 1000, 1),
                                  "frame_ms": round((T0 + frames[-1] - t) * 1000, 1) if len(frames) > n0 else None})
                win.setProperty(prop, False)
                QTimer.singleShot(250, step)
                return
            k[0] += 1
            QTimer.singleShot(1, done)
        QTimer.singleShot(0, done)

    press_res = []

    def start_presses(i=[0]):
        f = holder.get("fifo")
        if f is None or i[0] >= int(os.environ.get('GM_PRESSES', '30')):
            ev["presses"] = press_res
            return QTimer.singleShot(500, start_idle_real)
        prog = 2 + (i[0] % 2)
        n0 = len(frames)
        t = time.time()
        TRACE.append(("write", time.time() - T0))
        f.write(f" 24:0   Program change          0, program {prog}\n")
        f.flush()
        i[0] += 1

        def done(k=[0]):
            if len(frames) > n0 or k[0] > 1000:
                press_res.append(round((T0 + frames[-1] - t) * 1000, 1) if len(frames) > n0 else None)
                k[0] = 0
                QTimer.singleShot(int(os.environ.get('GM_GAP', '150')) + (i[0] * 37) % 100, start_presses)
                return
            k[0] += 1
            QTimer.singleShot(1, done)
        QTimer.singleShot(0, done)

    def start_idle():
        if FIFO and "presses" not in ev:
            return start_presses()
        start_idle_real()

    def start_idle_real():
        if os.environ.get("GM_TIMERS"):
            from PySide6.QtCore import QEvent, QObject as QO
            counts = {}

            class F(QO):
                def eventFilter(self, obj, e):
                    if e.type() in (QEvent.Timer, QEvent.MetaCall, QEvent.UpdateRequest, QEvent.DeferredDelete) or int(e.type()) >= 1000:
                        try:
                            k = f"{int(e.type())}:{obj.metaObject().className()}:{type(obj).__name__}:{obj.objectName()}:{getattr(e, 'timerId', lambda: '')()}"
                        except Exception:
                            k = f"{int(e.type())}:?"
                        counts[k] = counts.get(k, 0) + 1
                    return False
            holder["filter"] = F()
            app.installEventFilter(holder["filter"])
            ev["event_counts"] = counts
            from PySide6.QtCore import QObject as QO2
            run = []
            seen, objs = set(), []
            def walk(it):
                for o in [it] + it.findChildren(QO2):
                    if id(o) not in seen:
                        seen.add(id(o)); objs.append(o)
                for c in it.childItems() if hasattr(it, "childItems") else []:
                    walk(c)
            walk(win.contentItem())
            objs += win.findChildren(QO2)
            for o in objs:
                cn = o.metaObject().className()
                if ("Animation" in cn or "Timer" in cn) and o.property("running"):
                    p = o.parent()
                    chain = []
                    while p is not None and len(chain) < 6:
                        chain.append(f"{p.metaObject().className()}:{p.objectName()}")
                        p = p.parent()
                    run.append([cn, o.property("loops"), o.property("interval"), chain])
            ev["running_anims"] = run
        ev["mem_ready"] = mem()
        if os.environ.get("GM_PROFILE"):  # the main thread's Python while idle (Qt's own C++ isn't in it)
            import cProfile
            holder["prof"] = cProfile.Profile()
            holder["prof"].enable()
        threads0 = thread_cpu()
        c0, t0, f0 = proc_cpu(), time.time(), len(frames)
        x0 = ctx()

        def end():
            dt = time.time() - t0
            ev["idle_s"] = round(dt, 1)
            ev["idle_cpu_pct"] = round(100 * (proc_cpu() - c0) / dt, 2)
            t1 = thread_cpu()
            ev["idle_cpu_pct_by_thread"] = sorted(([k, round(100 * (v - threads0.get(k, 0)) / dt, 3)] for k, v in t1.items()),
                                                  key=lambda kv: -kv[1])[:6]
            if holder.get("prof"):
                import io, pstats
                holder["prof"].disable()
                buf = io.StringIO()
                pstats.Stats(holder["prof"], stream=buf).sort_stats("tottime").print_stats(15)
                ev["profile"] = buf.getvalue()
            ev["idle_frames_per_s"] = round((len(frames) - f0) / dt, 2)
            x1 = ctx()
            ev["idle_wakeups_main_per_s"] = round((x1[0] - x0[0]) / dt, 1)
            ev["idle_wakeups_all_per_s"] = round((x1[1] - x0[1]) / dt, 1)
            ev["mem_idle"] = mem()
            ev["children"] = children_cpu()
            if TRACE:
                ev["trace"] = TRACE
            with open(OUT, "w") as f:
                json.dump(ev, f, indent=1)
            app.exit(0)
        QTimer.singleShot(int(IDLE_S * 1000), end)

    wait_ready()


A.QQmlApplicationEngine, A.Bridge = Engine, Bridge
mark("run_called")
try:
    A.run()
except SystemExit:
    pass
