"""D110 GIG bench: start-up, frames and CPU over a whole-song run, and scores from replayed judges.

Each measured run is its own process (`bench_gig.py child ...`): GigView.qml in a window on the real gig
bridge (gig_bridge.Gig) and GIG's own highway bridge, FakeLive (guitarmood/tests/fixtures/fake_live.py)
replaying a SIMULATED judged whole song at real speed, as D106's highway bench does. The song: 16ths at
120 bpm for the whole record, the seven strings climbing and falling (audit/fixtures.py's dense riff), or one
of the owner's songs' real AUTO tabs (read only, for the load times).

  uv run --project guitarmood experiments/d110/bench_gig.py all OUTDIR [SECONDS]
      start.csv    press -> loaded -> count-in on screen (first frame) -> record playing (ms)
      perf.csv     fps, frame intervals and CPU over a whole-song run, the list and the end screen idle
      scores.csv   score / stars / accuracy for live-pass.jsonl's recorded passes and FakeLive replays
      run.csv      a simulated whole song end to end: press -> count-in -> song -> end screen, its numbers

Display paths as D106: gpu (a private headless sway, Qt's Wayland + OpenGL with vsync) and software
(QT_QPA_PLATFORM=offscreen). Never the owner's rig: no rigd, no FCB, no sound (no_rig; mpv to --ao=null).
"""

import csv
import json
import os
import resource
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
GM = REPO / "guitarmood"
sys.path.insert(0, str(GM / "tests/fixtures"))
sys.path.insert(0, str(GM / "tests"))
sys.path.insert(0, str(GM / "src"))
sys.path.insert(0, str(REPO / "experiments/d106"))
sys.path.insert(0, str(REPO))  # the rig repo: notes, practice (as guitarmood.board.qr puts it)
QUIET = ["chrt", "-i", "0", "nice", "-n", "19"]
BPM = 120.0
BEAT = 60 / BPM

HARNESS = b"""
import QtQuick
import QtQuick.Window
Window {
    id: win
    visible: true
    color: Ui.c.background
    Binding { target: Ui; property: "width"; value: win.width }
    Binding { target: Ui; property: "height"; value: win.height }
    GigView { id: view; objectName: "gv"; anchors.fill: parent; anchors.margins: Ui.margin }
}
"""


def song_view(seconds, first=2.0):
    """A whole SIMULATED song as gig.song_view gives one: 16ths at 120 bpm from `first` for `seconds`."""
    import notes
    riff = [35, 47, 50, 52, 54, 52, 50, 47, 40, 52, 55, 57, 59, 57, 55, 52]
    rows, t = [], first
    while t < first + seconds:
        bar = int((t - first) / (4 * BEAT))
        m = riff[round((t - first) / (BEAT / 4)) % len(riff)] + (5 if bar % 4 == 2 else 7 if bar % 4 == 3 else 0)
        rows.append([round(t, 4), round(BEAT / 4 * 0.9, 4), m, 0.7])
        t += BEAT / 4
    fing = notes.fingering(rows)
    tab = [{"id": notes.note_id(r[0], r[2]), "t": r[0], "d": r[1], "midi": r[2], "string": f[0] if f else 0,
            "fret": f[1] if f else -1, "tech": ""} for r, f in zip(rows, fing) if f]
    end = round(tab[-1]["t"] + 2.0, 3)
    beats = [round(first + i * BEAT, 4) for i in range(int((end - first) / BEAT) + 1)]
    section = {"name": "Bench song", "record": "/nonexistent/bench.mp3", "cue": 0.0, "first_note": 0.0, "end": end,
               "song_id": "bench"}
    return {"id": "gig:bench", "song": "bench", "name": "Bench song", "title": "Bench song", "artist": "SIMULATED",
            "from": 0.0, "to": end, "first_note": tab[0]["t"], "bars": beats[::4], "beats": beats, "loop": None,
            "loop_bars": None, "speed": 1.0, "tab": tab, "tuning": None, "source": "auto", "status": "", "section": section,
            "grid": {"beats": beats, "downbeats": beats[::4]}, "record": section["record"], "backing": "", "seconds": end}


def null_mpv(tone):
    """A real mpv (as GIG starts one) paused at 0 with no audio out: its start-up is in the press -> count-in time.
    The record (a sine as long as the song) is made before the press."""
    def make(view, speed):
        import practice
        from guitarmood.gig_bridge import MpvPlayer
        p = MpvPlayer.__new__(MpvPlayer)
        p.p = practice.Mpv(tone, 0.0, view["to"], speed, 0.0, ao=(["--ao=null"], {}), loop=False, paused=True,
                           sock=Path(tempfile.mkdtemp(prefix="d110-")) / "mpv.sock")
        return p
    return make


def make_tone(seconds):
    tone = Path(tempfile.mkdtemp(prefix="d110-")) / "tone.flac"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=f=110:d={max(2, seconds)}", str(tone)], check=True)
    return tone


def child(argv):
    """One measured run in this process: prints a JSON line."""
    from PySide6.QtCore import QObject, QTimer, QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6 import QtQuick  # noqa: F401 - the root comes back a QQuickWindow (its rendererInterface)
    import fake_live
    from guitarmood import gig as g
    from guitarmood.gig_bridge import ClockPlayer, Gig
    from guitarmood.highway_bridge import Highway, required_ids

    case, size, seconds = argv[0], argv[1], float(argv[2])
    level = int(os.environ.get("D110_LEVEL", "3"))
    song_s = float(os.environ.get("D110_SONG_S", "240"))
    app = QGuiApplication(sys.argv[:1])
    store = Path(tempfile.mkdtemp(prefix="d110-gig-"))
    owner = os.environ.get("D110_OWNER_SONG")  # one of the owner's songs: its real AUTO tab (read only)
    view = g.song_view(owner, 1.0) if owner else song_view(song_s)
    hwy = Highway(live=None, load=lambda: {}, store=store / "highway.json")
    card = {"id": view["song"], "title": view["title"], "artist": view["artist"], "tab": view["source"], "seconds": view["to"],
            "tuning": "", "tabWords": "AUTO · GUESSED", "backing": False, "best": {}}
    factory = null_mpv(make_tone(view["to"])) if case == "start-mpv" else (lambda v, s: ClockPlayer(v["section"]["end"], s))
    gig = Gig(highway=hwy, store=store, view_loader=lambda song, speed: dict(view, speed=speed),
              songs_loader=lambda records, speed: [dict(card)], no_rig=True, player_factory=factory)
    gig.setLevel(level)
    gig.refresh()
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("gig", gig)
    errors = []
    engine.warnings.connect(lambda ws: errors.extend(w.toString() for w in ws))
    engine.loadData(HARNESS, QUrl.fromLocalFile(str(GM / "src/guitarmood/qml/GigHarness.qml")))
    if not engine.rootObjects():
        sys.exit("\n".join(errors) or "the harness didn't load")
    win = engine.rootObjects()[0]

    def gfx():
        try:
            return str(win.rendererInterface().graphicsApi()).split(".")[-1]
        except Exception:  # noqa: BLE001
            return ""
    w, h = (int(x) for x in size.split("x"))
    win.setWidth(w)
    win.setHeight(h)
    gig.setShown(True)
    frames = []
    win.frameSwapped.connect(lambda: frames.append(time.perf_counter()))
    grid = {"beats": view["beats"], "downbeats": view["bars"]}
    req = required_ids(hwy.notes_for, view["tab"], level, grid)
    feed = fake_live.FakeLive(fake_live.gig_log(view, req, speed=1.0, weak_bars=(20, 21, 22), seed=110))
    out = {"case": case, "size": size, "level": level, "notes": len(view["tab"]), "required": len(req or []),
           "song_s": round(view["to"], 1)}
    st = {}

    def cpu():
        ru = resource.getrusage(resource.RUSAGE_SELF)
        return ru.ru_utime + ru.ru_stime

    def measure_start():
        def on_change():
            ph = gig.state["phase"]
            if ph == "countin" and "countin" not in st:
                st["countin"] = time.perf_counter()
                n0 = len(frames)

                def first_frame():
                    if len(frames) > n0:
                        st["frame"] = frames[n0]
                    else:
                        QTimer.singleShot(1, first_frame)
                first_frame()
            if ph == "playing" and "playing" not in st:
                st["playing"] = time.perf_counter()
        gig.changed.connect(on_change)
        st["press"] = time.perf_counter()
        gig.start()

        def done():
            if "frame" not in st or "playing" not in st:
                QTimer.singleShot(20, done)
                return
            out.update(loaded_ms=round(1000 * gig.timings.get("loaded", 0), 1),
                       countin_state_ms=round(1000 * (st["countin"] - st["press"]), 1),
                       countin_frame_ms=round(1000 * (st["frame"] - st["press"]), 1),
                       playing_ms=round(1000 * (st["playing"] - st["press"]), 1),
                       beat_ms=round(1000 * gig.state["run"]["beat"], 1), errors=errors[:3])
            gig.quit()
            print(json.dumps(out), flush=True)
            app.exit(0)
        QTimer.singleShot(50, done)

    def measure_run():
        gig.demo(feed)
        gig._countTimer.stop()
        gig._go()
        feed.start()
        st["t0"], st["c0"] = time.perf_counter(), cpu()
        frames.clear()

        def stop():
            wall = time.perf_counter() - st["t0"]
            c = cpu() - st["c0"]
            iv = sorted((b - a) * 1000 for a, b in zip(frames, frames[1:]))
            q = (lambda p: round(iv[min(len(iv) - 1, int(p * len(iv)))], 2)) if iv else (lambda p: None)
            out.update(seconds=round(wall, 2), frames=len(frames), fps=round(len(frames) / wall, 1),
                       cpu_pct=round(100 * c / wall, 1), ms_per_frame_cpu=round(1000 * c / max(1, len(frames)), 2),
                       interval_p50=q(0.5), interval_p95=q(0.95), interval_p99=q(0.99), interval_max=round(iv[-1], 2) if iv else None,
                       over_20ms=sum(x > 20 for x in iv), judged=feed.sent, score=gig.state["run"]["score"],
                       graphics=gfx(), load1=round(os.getloadavg()[0], 2),
                       errors=errors[:3])
            feed.stop()
            gig.quit()
            print(json.dumps(out), flush=True)
            app.exit(0)
        QTimer.singleShot(int(seconds * 1000), stop)

    def measure_idle(phase):
        if phase == "end":
            gig.demo(feed)
            gig._countTimer.stop()
            gig._go()
            gig._stop_watch()
            gig.finishNow()

        def go():
            st["t0"], st["c0"] = time.perf_counter(), cpu()
            frames.clear()
            QTimer.singleShot(int(seconds * 1000), stop)

        def stop():
            wall = time.perf_counter() - st["t0"]
            out.update(seconds=round(wall, 2), frames=len(frames), fps=round(len(frames) / wall, 1),
                       cpu_pct=round(100 * (cpu() - st["c0"]) / wall, 2), phase=gig.state["phase"],
                       graphics=gfx(), errors=errors[:3],
                       threads=len(__import__("threading").enumerate()))
            print(json.dumps(out), flush=True)
            app.exit(0)
        QTimer.singleShot(2000, go)  # after the end screen's pulse has run (3 loops, ~1.9 s)

    def measure_whole():
        """Press -> count-in -> the whole (short) song at real speed -> the end screen, with the watcher's own end."""
        gig.view_loader = lambda song, speed: dict(view, speed=speed)
        gig._feed = feed
        t0 = time.perf_counter()
        gig.start()

        def wait_playing():
            if gig.state["phase"] == "playing":
                feed.start()
                st["play"] = time.perf_counter()
                wait_done()
            else:
                QTimer.singleShot(5, wait_playing)

        def wait_done():
            if gig.state["phase"] == "done":
                r = gig.state["result"]
                out.update(total_s=round(time.perf_counter() - t0, 2), song_wall_s=round(time.perf_counter() - st["play"], 2),
                           score=r["score"], stars=r["stars"], accuracy=r["accuracy"], judged=r["judged"],
                           best_streak=r["bestStreak"], hardest=__import__("guitarmood.gig", fromlist=["x"]).bars_words(r["hardest"]),
                           first_record=r["firstRecord"], counts=json.dumps(r["counts"]), errors=errors[:3])
                print(json.dumps(out), flush=True)
                app.exit(0)
            else:
                QTimer.singleShot(50, wait_done)
        wait_playing()

    if case.startswith("start"):
        QTimer.singleShot(800, measure_start)
    elif case == "run":
        QTimer.singleShot(800, measure_run)
    elif case in ("list", "end"):
        QTimer.singleShot(800, lambda: measure_idle(case))
    elif case == "whole":
        QTimer.singleShot(800, measure_whole)
    app.exec()


def run_child(case, size, seconds, env):
    p = subprocess.run([*QUIET, sys.executable, __file__, "child", case, size, str(seconds)], env=env, capture_output=True,
                       text=True, timeout=600)
    lines = [x for x in p.stdout.splitlines() if x.startswith("{")]
    if not lines:
        raise RuntimeError(p.stderr[-1500:])
    return json.loads(lines[-1])


def write(path, rows):
    keys = []
    for r in rows:
        keys += [k for k in r if k not in keys]
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, keys)
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {path}")


def scores(out):
    """Score / stars / accuracy from recorded and replayed verdicts (the game's arithmetic on the judge's calls)."""
    import fake_live
    from guitarmood import gig as g
    rows = []
    log = fake_live.from_jsonl(GM / "tests/fixtures/live-pass.jsonl")
    for p in log["passes"]:
        t = g.score_events(p["events"])
        r = g.end_result(t, p.get("ended"), None, notes=len(p["events"]))
        rows.append({"source": "live-pass.jsonl: the real judge on the D108 bench (recorded)", "pass": (p.get("ended") or {}).get("pass"),
                     "partial": (p.get("ended") or {}).get("partial"), "notes": len(p["events"]), "score": r["score"],
                     "max_score": g.max_score(len(p["events"])), "stars": r["stars"], "accuracy": r["accuracy"],
                     "best_streak": r["bestStreak"], **{v: r["counts"][v] for v in g.VERDICTS}})
    view = song_view(240)
    for skill in (0.99, 0.95, 0.9, 0.86, 0.75, 0.6, 0.45):
        for seed in (1, 2, 3):
            ev = fake_live.gig_log(view, None, skill=skill, seed=seed, weak_bars=(20, 21, 22))["events"]
            t = g.score_events(ev)
            r = g.end_result(t, None, None, bars=view["bars"], end=view["to"], notes=len(ev))
            rows.append({"source": f"FakeLive make_log skill {skill} (SIMULATED)", "pass": seed, "partial": False,
                         "notes": len(ev), "score": r["score"], "max_score": g.max_score(len(ev)), "stars": r["stars"],
                         "accuracy": r["accuracy"], "best_streak": r["bestStreak"], **{v: r["counts"][v] for v in g.VERDICTS},
                         "hardest": g.bars_words(r["hardest"])})
    write(out / "scores.csv", rows)


def main(argv):
    if argv and argv[0] == "child":
        return child(argv[1:])
    out = Path(argv[1] if len(argv) > 1 else "experiments/d110")
    secs = float(argv[2]) if len(argv) > 2 else 60
    what = argv[0] if argv else "all"
    base = {**os.environ, "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "QT_QPA_PLATFORM": "offscreen",
            "PYTHONPATH": str(GM / "src")}
    base.pop("GUITARMOOD_REDUCED_MOTION", None)
    if what in ("all", "scores"):
        scores(out)
    if what in ("all", "start"):
        rows = []
        for rep in range(5):
            rows.append({"run": rep, "song": "SIMULATED 240 s", **run_child("start", "1920x1080", 0, base)})
            rows.append({"run": rep, "song": "SIMULATED 240 s + mpv (null out)", **run_child("start-mpv", "1920x1080", 0, base)})
        for sid in ("as-i-am", "in-the-name-of-god"):  # the owner's songs: their real AUTO tabs (read only)
            for rep in range(3):
                rows.append({"run": rep, "song": f"{sid} (real AUTO tab)", **run_child("start", "1920x1080", 0, {**base, "D110_OWNER_SONG": sid})})
        write(out / "start.csv", rows)
    if what in ("all", "perf"):
        rows = []
        import bench_highway as d106
        for size in ("1280x800", "1920x1080"):
            try:
                proc, wenv = d106.sway(size)
            except (OSError, RuntimeError) as e:
                print(f"gpu path skipped: {e}")
                break
            try:
                env = {**base, **wenv}
                rows.append({"path": "gpu", **run_child("run", size, secs, env)})
                if size == "1920x1080":
                    rows.append({"path": "gpu", **run_child("run", size, 243, env), "case": "run the whole song"})
                    rows.append({"path": "gpu", **run_child("run", size, secs, {**env, "D110_LEVEL": "5"})})
                    rows.append({"path": "gpu", **run_child("run", size, secs, {**env, "GUITARMOOD_REDUCED_MOTION": "1"}),
                                 "case": "run reduced motion"})
                    rows.append({"path": "gpu", **run_child("list", size, 10, env)})
                    rows.append({"path": "gpu", **run_child("end", size, 10, env)})
            finally:
                proc.terminate()
                proc.wait(10)
        for size in ("1280x800", "1920x1080"):
            rows.append({"path": "software", **run_child("run", size, secs, base)})
        rows.append({"path": "software", **run_child("list", "1920x1080", 10, base)})
        rows.append({"path": "software", **run_child("end", "1920x1080", 10, base)})
        write(out / "perf.csv", rows)
    if what in ("all", "whole"):
        rows = [{"path": "software", **run_child("whole", "1280x800", 0, {**base, "D110_SONG_S": "60"})},
                {"path": "software", **run_child("whole", "1280x800", 0, {**base, "D110_SONG_S": "60", "D110_LEVEL": "5"})}]
        write(out / "run.csv", rows)


if __name__ == "__main__":
    main(sys.argv[1:])
