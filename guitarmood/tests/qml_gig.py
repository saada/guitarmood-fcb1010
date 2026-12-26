"""GIG's page and the mini-games' offscreen (GigView.qml, GigEnd.qml, MiniGamesView.qml; D119): the real bridges on a made-up
song, no rig, no sound. Run by test_gig_qml in its own process (a QGuiApplication); prints one JSON object. By hand:

  python qml_gig.py gig                      the song select, a run note by note, the pause, the results and a skip
  python qml_gig.py small                    a page that starts with no width at all, then gets one
  python qml_gig.py games                    a round's answers and the end screen
  python qml_gig.py shots DIR WxH            stills of the moments between: the score counting, the stars landing, a burst
  python qml_gig.py bench WxH [run|end]      ms a frame while a busy run plays, or the results do (offscreen: the software rasterizer's cost
                                             is in it; QT_QUICK_BACKEND=rhi QSG_RHI_BACKEND=opengl for the GPU's path)
Everything takes --still: Fx.off, so every screen is in its final state at once.
"""

import json
import os
import resource
import shutil
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE / "fixtures"), str(HERE), str(HERE.parent / "src")]
os.environ["QT_QPA_PLATFORM"] = "offscreen"  # set, not setdefault: the desktop session exports its own, and a test never opens a window there
os.environ.pop("QT_SCALE_FACTOR", None)
os.environ["GUITARMOOD_NO_RIG"] = "1"
os.environ.setdefault("QSG_RENDER_LOOP", "basic")
TMP = Path(tempfile.mkdtemp(prefix="gm-gig-"))
os.environ["GUITARMOOD_MINIGAMES"] = str(TMP / "games.json")
(TMP / "games.json").write_text(json.dumps({"best": {"hunt": {"score": 4180, "at": 1}, "pocket": {"score": 23650, "at": 1}, "shapes": {"score": 2870, "at": 1}}}))

from PySide6.QtCore import QObject, QPoint, Property, QUrl, Qt, Signal  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQml import QQmlApplicationEngine  # noqa: E402
from PySide6.QtQuick import QQuickItem, QQuickWindow  # noqa: E402, F401 - root objects come back as these
from PySide6.QtTest import QTest  # noqa: E402

from test_gig import synth_view  # noqa: E402
from guitarmood import theme  # noqa: E402
from guitarmood.gig_bridge import ClockPlayer, Gig  # noqa: E402
from guitarmood.highway_bridge import Highway  # noqa: E402
from guitarmood.minigames_bridge import Games  # noqa: E402

QML = Path(os.environ.get("GM_QML") or HERE.parent / "src/guitarmood/qml")  # GM_QML: bench another version of the pages
SRC = """
import QtQuick
Window {
    id: w
    width: %d; height: %d; visible: true; color: Ui.c.background
    property string page: "%s"
    property int picked: 0
    Binding { target: Ui; property: "width"; value: w.width }
    Binding { target: Ui; property: "height"; value: w.height }
    Component.onCompleted: Fx.off = %s
    function setPlaying(on) { Fx.playing = on }
    GigView { anchors { fill: parent; margins: Ui.margin } visible: w.page === "gig"; onMinigamePicked: w.picked++ }
    MiniGamesView { anchors { fill: parent; margins: Ui.margin } visible: w.page === "games" }
}
"""


class Rig(QObject):
    """What a view reads off `rig`: the theme and the pedal's press counter."""
    changed = Signal()

    def __init__(self):
        super().__init__()
        self._presses = 0

    @Property("QVariantMap", notify=changed)
    def state(self):
        return {"presses": self._presses}

    @Property("QVariantMap", constant=True)
    def colors(self):
        return theme.palette()

    @Property(str, constant=True)
    def font(self):
        return "monospace"

    def press(self):
        self._presses += 1
        self.changed.emit()


class Judge(QObject):
    """The live judge, by hand: verdicts are sent one at a time."""
    noteJudged = Signal("QVariantMap", arguments=["e"])
    passEnded = Signal("QVariantMap", arguments=["s"])
    songTimeChanged = Signal()
    runningChanged = Signal()

    def __init__(self):
        super().__init__()
        self._t, self._on = 0.0, False

    @Property(float, notify=songTimeChanged)
    def songTime(self):
        return self._t

    @Property(bool, notify=runningChanged)
    def running(self):
        return self._on

    def at(self, t, on=None):
        self._t = t
        if on is not None and on != self._on:
            self._on = on
            self.runningChanged.emit()
        self.songTimeChanged.emit()


class World:
    def __init__(self, page, size=(1280, 800), still=False):
        self.app = QGuiApplication.instance() or QGuiApplication([])
        if self.app.platformName() != "offscreen":
            sys.exit(f"refusing to open a window on {self.app.platformName()}")
        self.rig, self.judge = Rig(), Judge()
        view = synth_view()
        hwy = Highway(live=None, load=lambda: {}, store=TMP / "hw.json")
        cards = [{"id": view["song"], "title": "The Longest Song Title of Them All (Live at the Old Theatre, 2004 Remaster)", "artist": view["artist"],
                  "tab": "file", "seconds": view["to"], "tuning": "C standard", "pitchSt": -4, "backing": True},
                 {"id": "song-b", "title": "Second", "artist": "Somebody Else", "tab": "auto", "seconds": 301, "tuning": "", "backing": True},
                 {"id": "song-c", "title": "Third", "artist": "Another", "tab": "none", "seconds": 0, "tuning": "", "backing": False}]

        def songs(records, speed):
            return [{**c, "best": {str(lv): {"score": r["score"], "scoreText": f"{r['score']:,}", "stars": r["stars"]}
                                   for lv, r in records.for_song(c["id"], speed, "file" if c["tab"] == "file" else "auto").items()}} for c in cards]
        self.gig = Gig(highway=hwy, store=TMP / "gig", view_loader=lambda song, speed: dict(view, speed=speed), songs_loader=songs, no_rig=True)
        self.gig.setShown(True)
        self.games = Games()
        self.games.setShown(page == "games")
        self.errors = []
        self.eng = QQmlApplicationEngine()
        self.eng.warnings.connect(lambda ws: self.errors.extend(w.toString() for w in ws))
        for name, obj in (("rig", self.rig), ("gig", self.gig), ("games", self.games)):
            self.eng.rootContext().setContextProperty(name, obj)
        self.eng.loadData((SRC % (*size, page, str(still).lower())).encode(), QUrl.fromLocalFile(str(QML / "_gig.qml")))
        if not self.eng.rootObjects():
            sys.exit("\n".join(self.errors))
        self.win = self.eng.rootObjects()[0]
        self.win.requestActivate()  # keys go to it
        self.wait(120)

    def wait(self, ms):
        QTest.qWait(ms)

    def find(self, name, root=None):
        for it in (root or self.win.contentItem()).childItems():
            if it.objectName() == name:
                return it
            if (hit := self.find(name, it)) is not None:
                return hit
        return None

    def click(self, name):
        it = self.find(name)
        p = it.mapToScene(it.boundingRect().center()).toPoint()
        QTest.mouseClick(self.win, Qt.LeftButton, Qt.NoModifier, QPoint(p.x(), p.y()))

    def run(self, t=20.0):
        """A run under way at song time t, the clock held there, no note judged yet."""
        self.gig.player_factory = lambda view, speed: ClockPlayer(view["section"]["end"], speed)
        self.gig.demo(self.judge)
        self.gig._countTimer.stop()
        self.win.setPlaying(True)
        self.notes = iter(self.gig.hwy.view["notes"])

    def go(self):
        self.gig._go()
        self.gig._stop_watch()

    def play(self, *verdicts):
        for v in verdicts:
            n = next(self.notes)
            self.judge.at(n["t"])
            self.judge.noteJudged.emit({"id": n["id"], "t": n["t"], "verdict": v, "dt_ms": 0})

    def end(self):
        self.gig.finishNow()
        for _ in range(100):
            self.wait(10)
            if self.gig.state["phase"] == "done":
                break
        self.win.setPlaying(False)


def gig_events(still):
    w = World("gig", still=still)
    out = {}
    text = lambda n: w.find(n).property("text")  # noqa: E731
    out["title"], out["best"] = text("gigSongTitle"), text("gigBest")
    out["rows"] = sum(w.find(f"gigCard_{i}") is not None for i in ("song-b", "song-c", w.gig.songs[0]["id"]))
    w.click("gigCard_song-b")
    out["clicked"] = [w.gig.state["song"], text("gigSongTitle")]
    w.click("gigLevel4")
    out["level"] = w.gig.state["level"]
    QTest.keyClick(w.win, Qt.Key_Left)
    out["left"] = w.gig.state["song"]
    out["game_row"] = w.find("minigame_pocket") is not None
    w.run()
    out["count"] = [w.find("gigCount").property("visible"), text("gigCountNumber")]
    w.go()
    w.wait(20)
    fx = w.find("gigHudFx")
    w.play(*["hit"] * 9)
    out["at9"] = [text("gigMult"), fx.property("bursts"), w.gig.state["run"]["score"]]
    w.play("hit")
    out["at10"] = [text("gigMult"), fx.property("bursts"), text("gigShout")]
    w.wait(400)
    out["score_drawn"] = text("gigScore")
    w.play("miss")
    out["miss"] = [text("gigMult"), fx.property("breaks"), text("gigShout")]
    hud, hw = w.find("gigHudFx"), w.find("highwayView")
    out["hud_clear_of_lanes"] = hud.height() <= hw.property("hudH") + 0.5 and bool(hud.property("clip"))
    w.wait(1800)
    out["shout_gone"] = text("gigShout")
    w.play(*["hit"] * 12)
    w.gig.pause()
    w.wait(20)
    out["paused"] = w.find("gigPaused").property("visible")
    w.click("gigResume")
    out["resumed"] = w.gig.state["phase"]
    w.gig._countTimer.stop()
    w.go()
    w.end()
    end = w.find("gigEnd")
    out["end0"] = [end.property("showing"), end.property("landed")]
    out["accessible"] = w.gig.state["result"]["scoreText"]
    w.rig.press()  # a switch on the pedal
    out["pressed"] = [end.property("showing"), end.property("landed"), text("gigFinalScore")]
    out["stars"] = w.gig.state["result"]["stars"]
    out["first"] = [text("gigRecordWords"), end.property("celebrated")]
    # again, better: a new record, left to run
    w.run()
    breaks = fx.property("breaks")
    w.go()
    out["restart_breaks"] = fx.property("breaks") - breaks
    w.play(*["hit"] * 40)
    w.end()
    w.wait(300)
    out["mid"] = [end.property("showing"), end.property("landed"), end.property("celebrated")]
    w.wait(3200)
    out["settled"] = [end.property("showing"), end.property("landed"), end.property("celebrated"), text("gigRecordWords"), text("gigFinalScore")]
    out["result"] = {k: w.gig.state["result"][k] for k in ("stars", "scoreText", "newRecord")}
    # a button works while the sequence runs
    w.run()
    w.go()
    w.play(*["hit"] * 41)
    w.end()
    out["early"] = end.property("showing")
    w.click("gigSongsBack")
    out["early_phase"] = w.gig.state["phase"]
    return w, out


def games_events(still):
    w = World("games", still=still)
    w.win.resize(620, 330)  # a small tile: every name whole beside its best
    w.wait(100)

    def names(it):
        for c in it.childItems():
            if c.objectName() == "cardName" and c.isVisible():
                yield [c.property("text"), c.property("truncated")]
            yield from names(c)
    out = {"small_names": sorted(names(w.win.contentItem()))}
    w.win.resize(1280, 800)
    w.games.demo("round:hunt")
    w.wait(30)
    view = w.find("miniGames")
    out["target"] = w.find("gameTarget").property("text")
    for e in ({"kind": "hit", "played": "E", "points": 100}, {"kind": "wrong", "played": "F"}, {"kind": "miss"}):
        w.games.verdict.emit(e)
        w.wait(30)
    w.games.demo("end:hunt")
    w.wait(30)
    r = w.games.state["end"]
    out["new"] = r["newBest"]
    out["end0"] = view.property("toldBest")
    w.rig.press()
    out["pressed"] = [view.property("toldBest"), w.find("gameFinalScore").property("text") == f"{r['score']:,}", view.property("celebrated")]
    return w, out


def small(still):
    """The app makes the page before it has a size: a grid of equal cells under 0 px wide never returns from Qt's layout."""
    w = World("gig", (10, 10), still)
    w.win.resize(640, 400)
    w.wait(100)
    return w, {"width": w.find("gigView").width(), "title": w.find("gigSongTitle").width()}


def game_shots(folder, size):
    out = Path(folder)
    w = World("games", size)
    grab = lambda n: w.win.grabWindow().save(str(out / f"games-{n}-{size[0]}x{size[1]}.png"))  # noqa: E731
    w.wait(500)
    grab("pick")
    for g in ("hunt", "pocket", "shapes"):
        w.games.demo(f"card:{g}")
        w.wait(500)
        grab(f"card-{g}")
        w.games.demo(f"round:{g}")
        w.wait(300)
        w.games.verdict.emit({"kind": "hit", "played": "E", "points": 100})
        w.wait(110)
        grab(f"hit-{g}")
        w.wait(600)
        w.games.verdict.emit({"kind": "wrong", "played": "F"})
        w.wait(80)
        grab(f"wrong-{g}")
        w.games.demo(f"end:{g}")
        w.wait(1150)
        grab(f"end-{g}")
    return w, {}


def shots(folder, size):
    out = Path(folder)
    w = World("gig", size)
    grab = lambda n: w.win.grabWindow().save(str(out / f"{n}-{size[0]}x{size[1]}.png"))  # noqa: E731
    w.wait(600)
    grab("select")
    w.run()
    w.wait(60)
    grab("count")
    w.go()
    w.play(*["hit"] * 24)
    w.wait(500)
    w.play("hit")
    w.wait(110)
    grab("burst")
    w.wait(500)
    w.play("miss")
    w.wait(130)
    grab("break")
    w.play(*["hit"] * 30)
    w.gig.pause()
    w.wait(500)
    grab("pause")
    w.gig.resume()
    w.gig._countTimer.stop()
    w.go()
    w.gig.records.offer({"song": w.gig.state["song"], "level": w.gig.state["level"], "speed": 100, "source": "file",
                         "score": 900, "stars": 2, "accuracy": 55, "bestStreak": 9, "judged": 40, "counts": {}, "partial": False})
    w.end()
    w.wait(350)
    grab("end-counting")
    w.wait(1000)
    grab("end-stars")
    w.wait(1000)
    grab("end-record")
    w.wait(1500)
    grab("end")
    return w, {"shots": sorted(p.name for p in out.glob(f"*-{size[0]}x{size[1]}.png"))}


def bench(size, what="run", seconds=6.0):
    """What a frame costs while things move. run: 8 notes a second judged, 1 in 14 missed (the score rolling, the × growing and
    breaking, over the lanes). end: a new record's results from the first frame, the score counting, the stars, the burst.
    ms: a frame's own time, from its sync to its swap (one thread: QSG_RENDER_LOOP=basic)."""
    w = World("gig", size)
    w.run()
    w.go()
    w.wait(400)
    if what == "end":
        seconds = 3.0
        w.gig.records.offer({"song": w.gig.state["song"], "level": w.gig.state["level"], "speed": 100, "source": "file",
                             "score": 900, "stars": 2, "accuracy": 55, "bestStreak": 9, "judged": 40, "counts": {}, "partial": False})
        w.play(*["hit"] * 40)
        w.wait(600)
        w.gig.finishNow()
    ms, began = [], [0.0]
    w.win.beforeSynchronizing.connect(lambda: began.__setitem__(0, time.perf_counter()))
    w.win.frameSwapped.connect(lambda: ms.append(1000 * (time.perf_counter() - began[0])))
    c0, t0, k = time.process_time(), time.monotonic(), 0
    if what == "run":
        w.judge.at(0.0, True)
    while (t := time.monotonic() - t0) < seconds:
        if what == "run":
            w.judge.at(t)
            if t * 8 > k:
                k += 1
                try:
                    w.play("miss" if k % 14 == 0 else "hit")
                except StopIteration:
                    pass
        w.wait(30)
    cpu = time.process_time() - c0
    ms.sort()
    at = lambda q: round(ms[min(len(ms) - 1, int(q * len(ms)))], 2) if ms else None  # noqa: E731
    return w, {"size": list(size), "what": what, "phase": w.gig.state["phase"], "frames": len(ms), "fps": round(len(ms) / seconds, 1),
               "ms_median": at(0.5), "ms_p95": at(0.95), "ms_max": at(1), "cpu_ms_per_frame": round(1000 * cpu / max(1, len(ms)), 2),
               "cpu_pct": round(100 * cpu / seconds, 1), "rss_mb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024}


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--still"]
    still = "--still" in sys.argv
    wh = lambda s: tuple(map(int, s.split("x")))  # noqa: E731
    world, result = {"gig": lambda: gig_events(still), "games": lambda: games_events(still), "small": lambda: small(still),
                     "gameshots": lambda: game_shots(args[1], wh(args[2])), "shots": lambda: shots(args[1], wh(args[2])),
                     "bench": lambda: bench(wh(args[1]), *args[2:3])}[args[0]]()
    result["errors"] = world.errors
    print(json.dumps(result))
    sys.stdout.flush()
    shutil.rmtree(TMP, ignore_errors=True)
    os._exit(0)  # the views read context properties: no teardown order to argue with
