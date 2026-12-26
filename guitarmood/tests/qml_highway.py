"""LEARN's note highway offscreen (HighwayView.qml, ResultsCard.qml): the real highway bridge on a
made-up Section, FakeLive (tests/fixtures/fake_live.py) as the `live` bridge. Run by test_highway in
its own process (a QGuiApplication), and by hand for a look:

  python qml_highway.py events                       the scripted judgements; prints the view's state as JSON
  python qml_highway.py snap OUT.png 1280x800 [T|finish|results] [--dense] [--log LOG.json] [--best N]
                                                     a still: judged up to song time T, or the results card
                                                     (--best: this Section's best before the pass, at its speed and level)
  python qml_highway.py bench SECONDS WxH [--dense] [--log LOG.json] [--rate HZ]
                                                     a real-speed replay; prints frame and CPU numbers as JSON
  python qml_highway.py film DIR WxH T SECONDS [--skill P] [--fps N]
                                                     stills of a real-speed replay from song time T (a hit's glow, the
                                                     beat, the streak's light), DIR/0000.png on; prints what moved as JSON
  --met [ERROR]                                      a pretend metronome, on (with why it can't click)
"""

import json
import os
import resource
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures"))
sys.path.insert(0, str(HERE.parent / "src"))

from PySide6.QtCore import Property, QPointF, QObject, QTimer, QUrl, Signal, Slot  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQml import QQmlApplicationEngine  # noqa: E402
from PySide6.QtQuick import QQuickWindow  # noqa: E402, F401 - root objects come back as QQuickWindow

import fake_live  # noqa: E402
from guitarmood.highway_bridge import Highway  # noqa: E402

QML = HERE.parent / "src/guitarmood/qml"
BPM = 120.0
BEAT = 60 / BPM


C_STANDARD = [36, 43, 48, 53, 57, 62]  # a six-string in C standard, low to high (a record that isn't the JP70's)


def riff_tab(bars=8, first=2.0, six=False):
    """A made-up Section: a low-B chug with repeats, two-note power chords, a held note, a climb up the
    neck (positions move), at 120 bpm 4/4. -> (tab notes, bar starts, beats)."""
    tab = []
    t = first

    def note(t, s, f, d=BEAT / 4 * 0.9, tech=""):
        if six:
            s = min(s, 6)
        open_ = (C_STANDARD[::-1] if six else [64, 59, 55, 50, 45, 40, 35])[s - 1]
        tab.append({"id": f"{t:.3f}:{open_ + f}", "t": round(t, 4), "d": round(d, 4), "midi": open_ + f, "string": s, "fret": f, "tech": tech})

    for b in range(bars):
        base = [0, 3, 5, 7, 10, 12, 7, 5][b % 8]
        for k in range(16):
            tt = t + k * BEAT / 4
            if k in (0, 8):  # a power chord on the low strings
                note(tt, 7, base)
                note(tt, 6, base + 2)
                note(tt, 5, base + 2)
            elif k == 12:  # a held note up top, bent or with vibrato
                note(tt, 3, base + 2 + (b % 3), d=BEAT * 0.9, tech="b" if b % 2 else "~")
            elif k == 10:  # a hammer-on on the way
                note(tt, 4, base + 2, tech="h")
            elif k in (13, 14, 15):
                continue
            else:  # the chug: the same fret again and again on the low B
                note(tt, 7, base if k % 4 else base)
        t += 4 * BEAT
    bar_starts = [round(first + i * 4 * BEAT, 4) for i in range(bars)]
    beats = [round(first + i * BEAT, 4) for i in range(bars * 4)]
    return tab, bar_starts, beats


def dense_tab(seconds=40.0, first=63.0):
    """The layout audit's dense Section (audit/fixtures.py): 16ths at 120 bpm for 40 s, climbing and
    falling over the seven strings, fingered by notes.py. -> (tab, bars, beats)."""
    sys.path.insert(0, str(HERE.parents[1]))
    import notes
    riff = [35, 47, 50, 52, 54, 52, 50, 47, 40, 52, 55, 57, 59, 57, 55, 52]
    rows, t = [], 1.0
    while t < first + seconds:
        bar = int((t - 1.0) / (4 * BEAT))
        m = riff[round((t - 1.0) / (BEAT / 4)) % len(riff)] + (5 if bar % 4 == 2 else 7 if bar % 4 == 3 else 0)
        if t >= first - 1.0:
            rows.append([round(t, 4), round(BEAT / 4 * 0.9, 4), m, 0.7])
        t += BEAT / 4
    fing = notes.fingering(rows)
    tab = [{"id": notes.note_id(r[0], r[2]), "t": r[0], "d": r[1], "midi": r[2], "string": f[0] if f else 0,
            "fret": f[1] if f else -1, "tech": ""} for r, f in zip(rows, fing)]
    beats = [round(1.0 + i * BEAT, 4) for i in range(int((first + seconds) / BEAT))]
    bars = [b for b in beats[::4] if first - 0.05 <= b < first + seconds]
    return tab, bars, [b for b in beats if first - 1 <= b <= first + seconds]


def recorded_levels(log):
    """A recorded log (J's): the notes it asked for at its own level; every note at the top level."""
    if not log or not log.get("levels") or log.get("required") is None:
        return None
    asked, at, top = set(log["required"]), int(log.get("level") or log["levels"]), int(log["levels"])
    return lambda tab, lv: [n for n in tab if lv >= top or (lv == at and n["id"] in asked)]


class FakeMetronome(QObject):
    """metronome_bridge.Metronome's face, with no thread and no sound."""
    changed = Signal()

    def __init__(self, error=""):
        super().__init__()
        self._on, self._sound, self._level, self._error = True, 0, 3, error

    on = Property(bool, lambda self: self._on, notify=changed)
    sound = Property(str, lambda self: ["wood", "stick"][self._sound], notify=changed)
    level = Property(int, lambda self: self._level, notify=changed)
    levels = Property(int, lambda self: 5, constant=True)
    sounds = Property("QVariantList", lambda self: [{"key": "wood", "word": "Woodblock"}, {"key": "stick", "word": "Stick"}], constant=True)
    error = Property(str, lambda self: self._error, notify=changed)

    @Slot()
    def toggle(self):
        self._on = not self._on
        self.changed.emit()

    @Slot(str)
    def setSound(self, name):
        self._sound = ["wood", "stick"].index(name)
        self.changed.emit()

    @Slot(int)
    def setLevel(self, n):
        self._level = n
        self.changed.emit()


def world(dense=False, log_path=None, speed=0.85, level=None, store=None, loop=None, six=False, source="auto", skill=0.86):
    given = None
    if log_path:
        given = fake_live.from_jsonl(log_path) if str(log_path).endswith(".jsonl") else json.loads(Path(log_path).read_text())
    if given and given.get("tab"):
        tab, bars, beats = given["tab"], given.get("bars") or [], given.get("beats") or []
        loop = loop or given.get("loop")
        speed = float(given.get("speed") or speed) if given.get("passes") else speed  # a recording: its own speed
    else:
        tab, bars, beats = dense_tab() if dense else riff_tab(six=six)
    first = tab[0]["t"]
    end = bars[-1] + 4 * BEAT if bars else float(given.get("to") or tab[-1]["t"] + 1.0)
    section = {"id": "test-section", "name": "Test riff" if not dense else "Dance of Eternity: the unison run",
               "from": first - 1.0, "to": end, "first_note": first, "bars": bars, "beats": beats,
               "loop": loop, "loop_bars": None, "speed": speed, "tab": tab, "status": "",
               "tuning": C_STANDARD if six else None, "source": source}
    log = given if given else fake_live.make_log(
        tab, speed=speed, a=first - 1.0, b=end, bars=bars, weak_bars=(2, 5) if skill < 1 else (), seed=11, skill=skill)
    feed = fake_live.FakeLive(log)
    calls = []
    hw = Highway(live=feed, act=lambda a, b: calls.append([a, b]), load=lambda: section,
                 store=store or Path(tempfile.mkdtemp(prefix="highway-")) / "highway.json",
                 notes_for=recorded_levels(given) or (fake_live.every_other if level else None),
                 max_level=(given or {}).get("levels") or (3 if level else 0))
    hw.refresh()
    if level:
        hw.setLevel(level)
    return feed, hw, calls, section


HARNESS = b"""
import QtQuick
import QtQuick.Window
Window {
    id: win
    visible: true
    color: Ui.c.background
    Binding { target: Ui; property: "width"; value: win.width }
    Binding { target: Ui; property: "height"; value: win.height }
    HighwayView { id: view; objectName: "hv"; anchors.fill: parent; anchors.margins: Ui.margin }
}
"""


def open_window(feed, hw, size, met=None):
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("live", feed)
    engine.rootContext().setContextProperty("highway", hw)
    if met is not None:
        engine.rootContext().setContextProperty("metronome", met)
    errors = []
    engine.warnings.connect(lambda ws: errors.extend(w.toString() for w in ws))
    engine.loadData(HARNESS, QUrl.fromLocalFile(str(QML / "HighwayHarness.qml")))
    if not engine.rootObjects():
        sys.exit("\n".join(errors) or "the harness didn't load")
    win = engine.rootObjects()[0]
    w, h = (int(x) for x in size.lower().split("x"))
    win.setWidth(w)
    win.setHeight(h)
    return engine, win, win.findChild(QObject, "hv"), errors


def find_all(item, name, out=None):
    out = [] if out is None else out
    if item.objectName() == name:
        out.append(item)
    for c in item.childItems():
        find_all(c, name, out)
    return out


def text_px(view, win):
    """The font px of the named texts on screen: the gems' fret digits (on screen, required and ghost) and the HUD."""
    out = {}

    def walk(item):
        for k in item.childItems():
            if k.isVisible() and k.opacity() > 0:
                name = k.objectName()
                if name in ("gemFret", "handNow", "callout", "streak", "accuracy", "resultsAccuracy", "resultsAccuracyTiny"):
                    p = k.mapToScene(QPointF(0, 0))
                    if -1 <= p.x() <= win.width() and -1 <= p.y() <= win.height():
                        f = k.property("font")
                        out.setdefault(name, []).append(f.pixelSize() if f is not None else 0)
                walk(k)
    walk(view)
    return {k: sorted(v) for k, v in out.items()}


def card_texts(view):
    """Every visible text on the results card, in item order: [[objectName, text]]."""
    out = []

    def walk(item):
        for k in item.childItems():
            if not k.isVisible() or k.opacity() <= 0:
                continue
            if k.inherits("QQuickText") and k.property("text"):
                out.append([k.objectName(), k.property("text")])
            walk(k)
    card = view.findChild(QObject, "resultsCard")
    if card is not None and card.isVisible():
        walk(card)
    return out


def main(argv):
    mode = argv[0] if argv else "events"
    dense = "--dense" in argv
    log_path = argv[argv.index("--log") + 1] if "--log" in argv else None
    level = int(argv[argv.index("--level") + 1]) if "--level" in argv else None
    app = QGuiApplication(sys.argv[:1])
    feed, hw, calls, section = world(dense, log_path, level=level, six="--six" in argv,
                                     source="file" if "--file" in argv else "auto",
                                     skill=float(argv[argv.index("--skill") + 1]) if "--skill" in argv else 0.86)
    met = None
    if "--met" in argv:
        k = argv.index("--met") + 1
        met = FakeMetronome(argv[k] if len(argv) > k and not argv[k].startswith("--") else "")
    if "--best" in argv:  # a best kept before this pass, where the bridge looks for it
        key = f"{round(float(hw.view.get('speed') or 1.0) * 100)}|{hw.level}"
        hw._saved.setdefault("best", {}).setdefault(hw.view.get("id", ""), {})[key] = {"accuracy": int(argv[argv.index("--best") + 1])}
    if "--rate" in argv:
        feed._timer.setInterval(max(5, int(1000 / float(argv[argv.index("--rate") + 1]))))

    if mode == "snap":
        out, size = argv[1], argv[2]
        when = argv[3] if len(argv) > 3 and not argv[3].startswith("--") else "8"
        engine, win, view, errors = open_window(feed, hw, size, met)
        if "--more" in argv:
            view.setProperty("toolsMore", True)

        def go():
            if when in ("finish", "results"):
                feed.finish()
            else:
                feed.seek(float(when) if float(when) > 20 or not (dense or log_path) else section["first_note"] + float(when), running=False)
        QTimer.singleShot(200, go)

        def grab():
            if view.findChild(QObject, "resultsCard").property("counting"):  # a loaded machine draws the count-up late: read where it lands
                QTimer.singleShot(100, grab)
                return
            win.grabWindow().save(out)
            err, row = view.findChild(QObject, "metronomeError"), view.findChild(QObject, "highwayTools")
            print(json.dumps({"errors": errors, "card": bool(view.property("cardOpen")), "px": text_px(view, win),
                              "cardTexts": card_texts(view), "metError": err.property("text") if err.isVisible() else "",
                              "tools": [k.objectName() for k in row.childItems() if k.isVisible()], "toolsInside": row.x() >= 0 and row.x() + row.width() <= view.width(), "top": view.findChild(QObject, "accuracy").property("text"),
                              "results": dict(hw.results or {}),
                              "levelChip": view.findChild(QObject, "levelChip").property("text"),
                              "required": hw.view.get("required"), "ghosts": hw.view.get("ghosts"), "notes": len(hw.view.get("notes") or [])}))
            app.exit(0)
        QTimer.singleShot(1500, grab)
        app.exec()
        return

    if mode == "film":
        out, size, at, seconds = Path(argv[1]), argv[2], float(argv[3]), float(argv[4])
        out.mkdir(parents=True, exist_ok=True)
        engine, win, view, errors = open_window(feed, hw, size, met)
        seen = {"beat": 0.0, "burn": 0, "tier": 0, "flare": 0.0, "pips": 0, "frames": 0, "streak": 0}

        def begin():
            feed.start()
            feed._wall0 -= at / feed.speed

        def grab():
            win.grabWindow().save(str(out / f"{seen['frames']:04d}.png"))
            seen["frames"] += 1
            seen["beat"] = max(seen["beat"], view.findChild(QObject, "beatGlow").opacity())
            seen["burn"] = max(seen["burn"], len(find_all(view, "holdBurn")))
            seen["tier"] = max(seen["tier"], view.property("tier"))
            seen["streak"] = max(seen["streak"], view.property("streakNow"))
            seen["flare"] = max(seen["flare"], view.findChild(QObject, "stageLight").property("flare"))
            seen["pips"] = max(seen["pips"], view.property("moveIn"))
        shots = QTimer(interval=int(1000 / (float(argv[argv.index("--fps") + 1]) if "--fps" in argv else 25)), timeout=grab)
        QTimer.singleShot(400, begin)
        QTimer.singleShot(700, shots.start)
        QTimer.singleShot(int(700 + 1000 * seconds), lambda: (shots.stop(), feed.stop(), print(json.dumps({**seen, "errors": errors})), app.exit(0)))
        app.exec()
        return

    if mode == "bench":
        seconds, size = float(argv[1]), argv[2]
        still, alone = "--still" in argv, "--feed-only" in argv  # held still (idle) / FakeLive with no window
        frames, py = [], [0]
        if alone:
            engine, win, view, errors = None, None, None, []
        else:
            engine, win, view, errors = open_window(feed, hw, size, met)
            win.frameSwapped.connect(lambda: frames.append(time.perf_counter()))
        feed.noteJudged.connect(lambda e: py.__setitem__(0, py[0] + 1))  # the bridge's only Python per note
        state = {}

        def start():
            state["ru0"] = resource.getrusage(resource.RUSAGE_SELF)
            state["t0"] = time.perf_counter()
            frames.clear()
            if still:
                feed.seek(section["first_note"] + 9.3, running=False)
            else:
                feed.start()

        def stop():
            ru = resource.getrusage(resource.RUSAGE_SELF)
            wall = time.perf_counter() - state["t0"]
            cpu = (ru.ru_utime - state["ru0"].ru_utime) + (ru.ru_stime - state["ru0"].ru_stime)
            iv = sorted((b - a) * 1000 for a, b in zip(frames, frames[1:]))
            q = (lambda p: round(iv[min(len(iv) - 1, int(p * len(iv)))], 2)) if iv else (lambda p: None)
            print(json.dumps({"size": size, "seconds": round(wall, 2), "frames": len(frames),
                              "fps": round(len(frames) / wall, 1) if wall else 0, "cpu_pct": round(100 * cpu / wall, 1),
                              "ms_per_frame_cpu": round(1000 * cpu / max(1, len(frames)), 2),
                              "interval_p50": q(0.5), "interval_p95": q(0.95), "interval_p99": q(0.99),
                              "interval_max": round(iv[-1], 2) if iv else None, "over_20ms": sum(x > 20 for x in iv),
                              "judged": feed.sent, "notes": len(section["tab"]), "errors": errors[:5],
                              "python_calls_per_s": round(py[0] / wall, 1), "song_updates_per_s": round(1000 / feed._timer.interval(), 1),
                              "graphics": str(win.rendererInterface().graphicsApi()).split(".")[-1] if win else "",
                              "load1": round(os.getloadavg()[0], 2)}))
            feed.stop()
            app.exit(0)
        QTimer.singleShot(800, start)
        QTimer.singleShot(int(800 + seconds * 1000), stop)
        app.exec()
        return

    # ---- events: the scripted checks test_highway reads
    engine, win, view, errors = open_window(feed, hw, "1280x800")
    out = []

    def gem_states():
        return {it.property("gi"): it.property("vd") for it in find_all(view, "") if it.property("vd") is not None and it.property("gi") is not None}

    def snap(name):
        rec = {"step": name, "callout": view.findChild(QObject, "callout").property("text"),
               "streak": view.findChild(QObject, "streak").property("text"),
               "accuracy": view.findChild(QObject, "accuracy").property("text"),
               "card": bool(view.property("cardOpen")), "calls": list(calls), "live_calls": list(feed.calls),
               "window": [view.property("gLo"), view.property("gHi")], "now": round(view.property("now"), 3),
               "results": dict(hw.results or {}), "handNow": view.findChild(QObject, "handNow").property("text")}
        out.append(rec)

    # two notes of the replayed pass made into a wrong one (heard a whole tone up) and a late one
    tab = sorted(section["tab"], key=lambda x: x["t"])
    gw, gl = tab[40], tab[41]
    for e in feed.events:
        if e["id"] == gw["id"]:
            e.update(verdict="wrong", dt_ms=10.0, cents=None)
        elif e["id"] == gl["id"]:
            e.update(verdict="late", dt_ms=31.4, cents=2.0)
    feed.heards = sorted([h for h in feed.heards if abs(h["t"] - gw["t"]) > 0.2]
                         + [{"t": gw["t"] - 0.005, "midi": gw["midi"] + 2, "string_guess": gw["string"], "level_db": -20}],
                         key=lambda h: h["t"])
    lat = feed.lat + 0.001

    def step_seek():
        feed.seek(gw["t"] - 0.3)
        QTimer.singleShot(150, lambda: (snap("seek"), step_wrong()))

    def step_wrong():
        feed.seek(min(gw["t"] + lat, gl["t"] + lat - 0.0005))
        QTimer.singleShot(100, lambda: (snap("wrong"), step_late()))

    def step_late():
        feed.seek(gl["t"] + lat)
        QTimer.singleShot(100, lambda: (snap("late"), step_finish()))

    def step_finish():
        feed.finish()
        QTimer.singleShot(300, lambda: (snap("finish"), step_next()))

    def step_next():  # the card's next step, pressed
        btn = view.findChild(QObject, "nextStep")
        btn.clicked.emit()
        QTimer.singleShot(150, lambda: (snap("next"), done()))

    def done():
        print(json.dumps({"steps": out, "errors": errors}))
        app.exit(0)

    QTimer.singleShot(300, step_seek)
    app.exec()


if __name__ == "__main__":
    os.environ["QT_QPA_PLATFORM"] = "offscreen"  # not a default: the owner's shell exports wayland
    main(sys.argv[1:])
