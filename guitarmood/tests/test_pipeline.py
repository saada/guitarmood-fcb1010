"""TRACK PIPELINE (pipeline.py, pipeline_bridge.py, experiments D75): every stage read from a tmp tree,
the gate (3 clean whole passes at 100 % per Section, under the current score rule), the one next
action, the caching, TODAY'S PLAN's hints, the bridge and QML, the phone's list. Nothing here reads
the owner's songs, calls YouTube or runs ffmpeg on a real file."""

import json
import os
import re
import time
from datetime import date
from pathlib import Path

import pytest

from guitarmood import covers, onboarding
from guitarmood.board import qr  # noqa: F401 - the rig repo on sys.path
from guitarmood.pipeline_bridge import Pipeline

import pipeline  # noqa: E402
import plan as plans  # noqa: E402
import practice  # noqa: E402
import progress  # noqa: E402
import studio  # noqa: E402

RULE = progress.RULE
QML = Path(__file__).resolve().parents[1] / "src/guitarmood/qml"


@pytest.fixture
def paths(tmp_path):
    return pipeline.Paths(records=tmp_path / "records", section=tmp_path / "shorts" / "section.json")


def write(path, text="x"):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def song(p, sid="in-the-name-of-god"):
    return write(p.records / f"{sid}.mp3")


def backing(p, sid="in-the-name-of-god"):
    for k in pipeline.BACKING_KINDS:
        write(p.records / "backing" / f"{sid}.{k}.flac")


def a_job(p, jid, state, progress_=0.0, **kw):
    write(p.queue / f"{jid}.json", json.dumps({"id": jid, "state": state, "progress": progress_, "note": "", "error": "", **kw}))


def section(p, sid, name, song_id="in-the-name-of-god", order=1):
    rec = p.records / f"{song_id}.mp3"
    write(p.library / f"{sid}.json", json.dumps({"name": name, "record": str(rec), "cue": 1.0, "first_note": 2.0,
                                                 "end": 40.0, "order": order}))


_n = [0]


def passes(p, sid, speeds_clean, rule=RULE, loop=None, day="2026-12-10"):
    """Log one pass per (speed, clean), each a second apart."""
    with p.log.open("a") if p.log.exists() else write(p.log, "").open("a") as f:
        for sp, clean in speeds_clean:
            _n[0] += 1
            t = f"{day}T20:{(_n[0] // 60) % 60:02d}:{_n[0] % 60:02d}"
            e = {"t": t, "section": sid, "name": sid, "key": f"r|{sid}|{_n[0]}", "speed": sp, "loop": loop,
                 "score": 90.0 if clean else 50.0, "clean": clean, "seconds": 40.0}
            if rule is not None:
                e["rule"] = rule
            f.write(json.dumps(e) + "\n")


def a_take(p, folder, record, name="20261211-200000", keeper=True, short=False, qc=None, youtube=None, sec_id=None):
    d = p.takes / folder / name
    write(d / "take.json", json.dumps({"take": 1, "section": {"id": sec_id or folder, "name": folder, "record": str(record)},
                                       "recorded": name, "keeper": keeper}))
    if keeper:
        link = d.parent / "keeper"
        link.unlink(missing_ok=True)
        os.symlink(name, link)
    if short:
        write(d / "short.mp4", "mp4")
    if qc is not None:
        time.sleep(0.01)
        write(d / "qc.json", json.dumps(qc))
    if youtube is not None:
        write(d / "youtube.json", json.dumps(youtube))
    return d


def card(p, sid="in-the-name-of-god", **kw):
    snap = pipeline.snapshot(p, alive=False, **kw)
    return next(c for c in snap["songs"] if c["id"] == sid)


# ---------------------------------------------------------------- shared numbers
def test_the_pipeline_reads_what_studio_and_render_write():
    assert set(pipeline.BACKING_KINDS) == {k for k, _ in studio.BACKINGS.values()}
    assert pipeline.AUDIO == studio.AUDIO and pipeline.ACTIVE == studio.ACTIVE
    t = {"folder": "solo", "name": "20261211-200000"}
    import render
    assert pipeline.render_job_id(t) == render.job_id(Path("/x/takes/solo/20261211-200000"))
    assert pipeline.KEYS == ["imported", "backing", "sections", "practicing", "ready", "filmed", "rendered", "checked",
                             "uploaded", "public"]


# ---------------------------------------------------------------- every stage, in order
def test_each_stage_is_read_from_disk_with_its_one_next_action(paths):
    p = paths
    assert pipeline.snapshot(p, alive=False)["songs"] == []
    rec = song(p)
    c = card(p)
    assert (c["stage"], c["next"]["kind"], c["next"]["label"]) == ("imported", "backing", "MAKE THE BACKING")
    assert c["title"] == "in-the-name-of-god"  # no tags, no Sections: its id

    a_job(p, "in-the-name-of-god", "running", 0.45)
    c = pipeline.snapshot(p, alive=True)["songs"][0]  # while it renders, the Sections can be marked
    assert (c["stage"], c["next"]["kind"], c["next"]["label"]) == ("imported", "studio", "MARK SECTIONS")
    assert "while the Backing renders" in c["next"]["why"] and c["stages"][1]["note"] == "Backing rendering, 45 %"
    c = card(p)  # its worker died: queued again, as studio.job reads it
    assert c["stages"][1]["note"].startswith("Backing queued")
    a_job(p, "in-the-name-of-god", "failed", error="Demucs failed (1): out of memory")
    c = card(p)
    assert c["next"]["label"] == "MAKE THE BACKING AGAIN" and "out of memory" in c["next"]["why"]

    a_job(p, "in-the-name-of-god", "done", 1.0)
    backing(p)
    c = card(p)
    assert (c["stage"], c["next"]["kind"], c["next"]["label"]) == ("backing", "studio", "MARK SECTIONS")

    section(p, "itnog-unison-1", "In the Name of God unison, part 1", order=1)
    section(p, "itnog-solo", "In the Name of God solo", order=2)
    c = card(p)
    assert c["stage"] == "sections" and c["title"] == "In the Name of God"  # spelled as its Sections spell it
    assert c["next"]["kind"] == "practise" and c["next"]["section"] == "itnog-unison-1" and c["next"]["speed"] == 0.5
    assert c["next"]["label"] == "PRACTICE UNISON, PART 1 AT 50 %"

    passes(p, "itnog-unison-1", [(0.85, True), (1.0, True), (1.0, False)])
    c = card(p)
    assert c["stage"] == "practicing"
    assert c["gate"]["missing"] == ["unison, part 1: 1 of 3 clean at 100 %; best clean 100 %", "solo: not played yet"]

    passes(p, "itnog-unison-1", [(1.0, True), (1.0, True)])
    passes(p, "itnog-solo", [(1.0, True)] * 3)
    c = card(p)
    assert c["stage"] == "ready" and c["gate"]["met"]
    assert (c["next"]["kind"], c["next"]["label"], c["next"]["song"]) == ("film", "FILM IT", "in-the-name-of-god")

    d = a_take(p, "in-the-name-of-god-solo", rec, sec_id="itnog-solo")
    c = card(p)
    assert (c["stage"], c["next"]["kind"], c["next"]["label"]) == ("filmed", "render", "RENDER THE SHORT")
    assert c["take"]["dir"] == str(d)
    a_job(p, f"render--in-the-name-of-god-solo--{d.name}", "running", 0.3)
    c = pipeline.snapshot(p, alive=True)["songs"][0]
    assert c["next"]["label"] == "SHORT RENDERING" and not c["next"]["enabled"]
    a_job(p, f"render--in-the-name-of-god-solo--{d.name}", "failed", error="ffmpeg died")
    assert card(p)["next"]["label"] == "RENDER THE SHORT AGAIN"

    write(d / "short.mp4", "mp4")
    c = card(p)
    assert (c["stage"], c["next"]["kind"], c["next"]["label"]) == ("rendered", "preview", "CHECK THE SHORT")
    assert c["next"]["take"] == str(d) and c["stages"][7]["note"] == "not checked yet"

    time.sleep(0.01)
    write(d / "qc.json", json.dumps({"ok": False, "problems": ["the guitar is 4 dB under the Backing", "clipped at 0:31"]}))
    c = card(p)
    assert c["stage"] == "rendered" and c["next"]["label"].startswith("FIX: THE GUITAR IS 4 DB")
    assert "clipped at 0:31" in c["next"]["why"]

    write(d / "qc.json", json.dumps({"ok": True, "problems": []}))
    c = card(p)
    assert (c["stage"], c["next"]["kind"], c["next"]["label"]) == ("checked", "preview", "UPLOAD (PRIVATE)")

    write(d / "youtube.json", json.dumps({"video_id": "abc", "url": "https://youtube.com/shorts/abc", "privacy": "private"}))
    c = card(p)
    assert (c["stage"], c["next"]["kind"], c["next"]["label"]) == ("uploaded", "url", "MAKE IT PUBLIC IN THE YOUTUBE APP")
    assert c["next"]["url"] == "https://youtube.com/shorts/abc" and c["stages"][9]["note"] == "make it public in the YouTube app"

    write(d / "youtube.json", json.dumps({"video_id": "abc", "url": "https://youtube.com/shorts/abc", "privacy": "public"}))
    c = card(p)
    assert c["stage"] == "public" and c["done"] and c["next"]["label"] == "WATCH IT"
    assert [s["done"] for s in c["stages"]] == [True] * 10


def test_a_check_of_an_older_render_is_not_a_check(paths):
    rec = song(paths)
    backing(paths)
    d = a_take(paths, "solo", rec, qc={"ok": True, "problems": []})
    time.sleep(0.01)
    write(d / "short.mp4", "a newer render")
    c = card(paths)
    assert c["stage"] == "rendered" and c["next"]["label"] == "CHECK THE SHORT"


def test_a_take_not_kept_is_not_filmed_and_the_furthest_take_is_the_songs_short(paths):
    rec = song(paths)
    backing(paths)
    a_take(paths, "solo", rec, name="20261211-190000", keeper=False)
    assert card(paths)["stage"] == "backing"
    a_take(paths, "solo", rec, name="20261211-200000", short=True, qc={"ok": True, "problems": []})
    old = a_take(paths, "intro", rec, name="20261210-200000", short=True,
                 youtube={"url": "https://youtube.com/shorts/x", "privacy": "private"})
    c = card(paths)
    assert c["take"]["dir"] == str(old) and c["stage"] == "uploaded" and c["takes"] == 2


# ---------------------------------------------------------------- the gate
def test_the_gate_counts_only_clean_whole_passes_at_full_speed_under_todays_rule(paths):
    song(paths)
    section(paths, "u1", "In the Name of God unison, part 1")
    passes(paths, "u1", [(1.0, True)] * 3, rule=1)  # an older rule: not counted
    passes(paths, "u1", [(1.0, True)] * 3, loop=[2, 3])  # bar loops: not counted
    passes(paths, "u1", [(0.95, True)] * 3)  # under 100 %
    passes(paths, "u1", [(1.0, False)] * 3)  # not clean
    g = card(paths)["gate"]
    assert not g["met"] and g["sections"][0]["clean_full"] == 0 and g["sections"][0]["best_clean"] == 0.95
    assert g["missing"] == ["unison, part 1: 0 of 3 clean at 100 %; best clean 95 %"]
    assert g["sections"][0]["progress"] == pytest.approx(0.475)

    # an old-rule pass scored again under today's rule counts (progress.passes, D72)
    rows = [json.loads(x) for x in paths.log.read_text().splitlines() if json.loads(x).get("rule") == 1]
    with progress.rescore_path(paths.log).open("w") as f:
        for e in rows:
            f.write(json.dumps({"t": e["t"], "key": e["key"], "for": RULE, "rule": RULE, "score": 91.0, "clean": True}) + "\n")
    g = card(paths)["gate"]
    assert g["met"] and g["sections"][0]["clean_full"] == 3 and g["progress"] == 1.0


def test_the_gate_words_for_a_section_never_clean_and_one_only_old_rule():
    g = pipeline.gate([{"id": "a", "name": "Song riff"}, {"id": "b", "name": "Song solo"}],
                      [{"section": "a", "loop": None, "current": True, "clean": False, "speed": 0.8, "score": 61.0, "t": "1"},
                       {"section": "b", "loop": None, "current": False, "clean": False, "speed": 1.0, "score": None, "t": "2"}],
                      "Song")
    assert g["missing"] == ["riff: 0 of 3 clean at 100 %; no clean pass yet (best score 61 at 80 %)",
                            "solo: 0 of 3 clean at 100 %; no pass scored under today's rule yet"]
    assert pipeline.practise_speed(g["sections"][0]) == 0.7 and pipeline.practise_speed(g["sections"][1]) == 0.9


def test_the_gate_follows_the_current_rule(monkeypatch):
    rows = [{"section": "a", "loop": None, "current": True, "clean": True, "speed": 1.0, "score": 95.0, "t": str(i)}
            for i in range(3)]
    assert pipeline.gate([{"id": "a", "name": "a"}], rows)["met"]
    # the same lines once the rule moves on: progress.passes marks them not current
    old = [{**r, "current": False} for r in rows]
    assert not pipeline.gate([{"id": "a", "name": "a"}], old)["met"]


# ---------------------------------------------------------------- choosing the next action
def test_todays_plan_is_the_practise_action_for_its_song(paths):
    song(paths)
    backing(paths)
    section(paths, "u1", "In the Name of God unison, part 1", order=1)
    section(paths, "u2", "In the Name of God unison, part 2", order=2)
    passes(paths, "u2", [(0.7, False)])
    c = card(paths)
    assert c["next"]["section"] == "u2"  # the furthest from the gate, one already begun on a tie
    c = card(paths, plan={"main": "u1", "state": "ready"})
    assert (c["next"]["kind"], c["next"]["label"], c["next"]["section"]) == ("plan", "START TODAY'S PLAN", "u1")
    assert "unison, part 1" in c["next"]["why"]
    assert card(paths, plan={"main": "u1", "state": "paused"})["next"]["label"] == "RESUME TODAY'S PLAN"
    assert card(paths, plan={"main": "u1", "state": "done"})["next"]["kind"] == "practise"
    assert card(paths, plan={"main": "other", "state": "ready"})["next"]["kind"] == "practise"


def test_sections_are_marked_while_the_backing_renders_and_filming_waits_for_it(paths):
    song(paths)
    a_job(paths, "in-the-name-of-god", "waiting")
    c = card(paths)
    assert c["next"]["kind"] == "studio" and "while the Backing renders" in c["next"]["why"]
    section(paths, "u1", "In the Name of God unison, part 1")
    passes(paths, "u1", [(1.0, True)] * 3)
    c = card(paths)
    assert c["gate"]["met"] and c["stage"] == "ready" and not c["stages"][1]["done"]
    assert c["next"]["kind"] == "wait" and c["next"]["label"] == "BACKING QUEUED"  # a Short is mixed over the Backing


def test_cards_put_the_actionable_and_furthest_along_first_and_the_finished_last(paths):
    for sid in ("a-song", "b-song", "c-song", "d-song", "e-song"):
        song(paths, sid)
        backing(paths, sid)
    section(paths, "b1", "B song riff", "b-song")
    section(paths, "c1", "C song riff", "c-song", order=2)
    passes(paths, "c1", [(1.0, True)] * 3)
    d = a_take(paths, "d1", paths.records / "d-song.mp3", short=True,
               youtube={"url": "https://youtube.com/shorts/d", "privacy": "public"})
    a_take(paths, "e1", paths.records / "e-song.mp3", short=True,  # uploaded: the rest is the owner's, in the app
           youtube={"url": "https://youtube.com/shorts/e", "privacy": "private"})
    a_job(paths, "a-song", "running", 0.1)
    (paths.records / "backing" / "a-song.no-guitar.flac").unlink()
    snap = pipeline.snapshot(paths, alive=True)
    assert [c["id"] for c in snap["songs"]] == ["c-song", "b-song", "a-song", "e-song", "d-song"]
    assert snap["next"]["song"] == "c-song" and snap["next"]["label"] == "FILM IT"
    assert {x["key"]: x["count"] for x in snap["lanes"]}["public"] == 1 and snap["counts"]["public"] == 1
    assert str(d) == snap["songs"][-1]["take"]["dir"]
    brief = pipeline.brief(snap)
    assert brief[0] == {"id": "c-song", "title": "C song", "stage": "READY TO FILM", "next": "FILM IT",
                        "why": brief[0]["why"], "enabled": True, "lane": 4}


# ---------------------------------------------------------------- caching
def test_the_snapshot_is_cached_on_the_files_stats(paths, monkeypatch):
    song(paths)
    section(paths, "u1", "In the Name of God unison, part 1")
    calls = []
    real = pipeline.takes
    monkeypatch.setattr(pipeline, "takes", lambda p: calls.append(1) or real(p))
    a = pipeline.snapshot(paths, alive=False)
    b = pipeline.snapshot(paths, alive=False)
    assert a is b and len(calls) == 1
    passes(paths, "u1", [(1.0, True)])  # a new pass: read again
    c = pipeline.snapshot(paths, alive=False)
    assert c is not a and len(calls) == 2 and c["songs"][0]["stage"] == "practicing"
    a_take(paths, "u1", paths.records / "in-the-name-of-god.mp3")  # a kept Take: read again
    assert pipeline.snapshot(paths, alive=False)["songs"][0]["stage"] == "filmed" and len(calls) == 3
    assert pipeline.snapshot(paths, alive=False, plan={"main": "u1", "state": "ready"}) is not None and len(calls) == 4
    n = len(calls)
    t0 = time.perf_counter()
    for _ in range(50):
        pipeline.snapshot(paths, alive=False, plan={"main": "u1", "state": "ready"})
    assert len(calls) == n and (time.perf_counter() - t0) / 50 < 0.01


# ---------------------------------------------------------------- TODAY'S PLAN's hints
def row(section_, t, speed=1.0, clean=False):
    return {"t": t, "day": t[:10], "section": section_, "name": section_, "key": f"k|{section_}", "speed": speed,
            "loop": None, "seconds": 40.0, "score": 80.0, "clean": clean, "timing": 0.7, "pitch": 0.6, "rule": RULE,
            "rescored": False, "best": "", "current": True}


SECS = [{"id": "a1", "name": "A riff", "seconds": 40.0}, {"id": "b1", "name": "B riff", "seconds": 40.0},
        {"id": "c1", "name": "C riff", "seconds": 40.0}]


def test_the_plan_centres_on_the_song_closest_to_the_gate_among_the_last_days():
    ps = [row("a1", "2026-12-10T20:00:00", 0.9, True), row("b1", "2026-12-10T20:30:00", 0.6)]
    st = plans.stats(ps)
    assert plans.pick_main(SECS, st) == "b1"  # D74: practiced last
    assert plans.pick_main(SECS, st, priority={"a1": 0.45, "b1": 0.3}) == "a1"  # the same day: closer to the gate
    older = [row("a1", "2026-12-09T20:00:00", 0.9, True), row("b1", "2026-12-10T20:30:00", 0.6)]
    assert plans.pick_main(SECS, plans.stats(older), priority={"a1": 0.45, "b1": 0.3}) == "b1"  # the last day decides
    assert plans.pick_main(SECS, st, priority={"a1": 0.45, "b1": 0.3}, filmed={"a1"}) == "b1"  # filmed: not the main
    assert plans.pick_main(SECS, {}, priority={"c1": 0.2}) == "c1"  # none played, no current one
    assert plans.pick_main(SECS, {}, current="b1", priority={"c1": 0.2}) == "b1"


def test_a_filmed_song_stays_in_the_review_rotation():
    ps = [row("a1", "2026-12-09T20:00:00", 1.0, True), row("c1", "2026-12-10T19:00:00", 0.8, True),
          row("b1", "2026-12-10T20:30:00", 0.6)]
    p = plans.build(date(2026, 12, 11), SECS, ps, current="b1")
    assert p["main"] == "b1" and p["steps"][0]["section"] == "c1"  # the warm-up: clean before, played last
    assert p["steps"][-1]["kind"] == "perform"  # D74: a1 was played two days ago, not due a review yet
    p = plans.build(date(2026, 12, 11), SECS, ps, current="b1", priority={"a1": 1.0, "b1": 0.2, "c1": 0.1}, filmed={"a1"})
    assert p["main"] == "b1"
    review = p["steps"][-1]
    assert review["kind"] == "review" and review["section"] == "a1" and review["optional"] and "Filmed" in review["why"]
    assert review["speed"] == 0.9  # 10 % under its best clean speed
    # played today already: not again today
    ps.append(row("a1", "2026-12-11T09:00:00", 1.0, True))
    p = plans.build(date(2026, 12, 11), SECS, ps, current="b1", priority={"a1": 1.0, "b1": 0.2, "c1": 0.1}, filmed={"a1"})
    assert p["steps"][-1]["kind"] == "perform"


def test_hints_give_each_section_its_songs_progress_and_the_filmed_ones():
    lib = [{"id": "a1", "name": "A riff", "record": "/r/a.mp3"}, {"id": "a2", "name": "A solo", "record": "/r/a.mp3"},
           {"id": "b1", "name": "B riff", "record": "/r/b.mp3"}]
    ps = [row("a1", f"2026-12-10T20:0{i}:00", 1.0, True) for i in range(3)]
    h = pipeline.hints(lib, ps, ["/r/b.mp3"])
    assert h["priority"] == {"a1": 0.5, "a2": 0.5, "b1": 0.0} and h["filmed"] == ["b1"]


def test_todays_plan_from_disk_uses_the_pipelines_hints(paths, monkeypatch):
    monkeypatch.setattr(practice, "SECTION", paths.section)
    for sid in ("a-song", "b-song"):
        song(paths, sid)
    section(paths, "a1", "A riff", "a-song", order=1)
    section(paths, "b1", "B riff", "b-song", order=2)
    passes(paths, "a1", [(1.0, True), (1.0, True)], day="2026-12-11")  # two of three: close to the gate
    passes(paths, "b1", [(0.6, False)], day="2026-12-11")  # played last, far from it
    p = practice.today_plan(paths.section, date(2026, 12, 11))
    assert p["main"] == "a1"
    a_take(paths, "a-riff", paths.records / "a-song.mp3", sec_id="a1")  # filmed: the other one is the main
    p = practice.today_plan(paths.section, date(2026, 12, 12))
    assert p["main"] == "b1" and "a1" in [x["section"] for x in p["steps"]]  # still played: the warm-up here


# ---------------------------------------------------------------- the bridge, QML, the phone, the way in
@pytest.fixture
def qapp():
    from PySide6.QtCore import QCoreApplication
    return QCoreApplication.instance() or QCoreApplication([])


def test_the_bridge_hands_qml_the_board_and_film_it_has_a_seam(qapp, paths):
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    song(paths)
    backing(paths)
    section(paths, "u1", "In the Name of God unison, part 1")
    passes(paths, "u1", [(1.0, True)] * 3)
    pl = Pipeline(paths=paths, plan=lambda: {"main": "u1", "state": "ready"}, art=False)
    pl.refresh()
    seen = []
    pl.filmFallback.connect(lambda s, sec: seen.append(("film", s, sec)))
    pl.previewFallback.connect(lambda t, f: seen.append(("preview", t, f)))
    engine = QQmlEngine()
    engine.rootContext().setContextProperty("pipeline", pl)
    comp = QQmlComponent(engine)
    comp.setData(b"""import QtQml
QtObject {
    property int n: pipeline.data.songs.length
    property string stage: pipeline.data.songs[0].stage_title
    property string label: pipeline.data.next.label
    property string lane: pipeline.data.lanes[4].title + " " + pipeline.data.lanes[4].count
    function press() { if (pipeline.data.next.kind === "film") pipeline.filmIt(pipeline.data.next.song) }
}""", "inline.qml")
    obj = comp.create()
    assert obj is not None, comp.errorString()
    assert (obj.property("n"), obj.property("stage"), obj.property("label"), obj.property("lane")) == \
        (1, "READY TO FILM", "FILM IT", "READY TO FILM 1")
    from PySide6.QtCore import QMetaObject
    QMetaObject.invokeMethod(obj, "press")
    assert seen == [("film", "in-the-name-of-god", "u1")]
    got = []
    pl.film = got.append  # FILM IT (D76) wired in
    QMetaObject.invokeMethod(obj, "press")
    assert got == ["in-the-name-of-god"] and len(seen) == 1
    pl.openShort("/x/takes/solo/20261211-200000")
    assert seen[-1] == ("preview", "/x/takes/solo/20261211-200000", "solo")
    pl.preview = got.append  # the Short's preview (D77) wired in
    pl.openShort("/x/t")
    assert got[-1] == "/x/t"
    passes(paths, "u1", [(1.0, False)])
    changed = []
    pl.changed.connect(lambda: changed.append(1))
    pl.refresh()
    pl.refresh()
    assert len(changed) == 1  # redrawn on change only
    assert pl.rows()[0]["next"] == "FILM IT"


def test_the_phone_gets_the_songs_in_brief(qapp):
    from test_remote import FakeBridge, FakeTakes

    from guitarmood import remote
    r = remote.Remote(FakeBridge(), FakeTakes(), router=lambda: None, list_takes=lambda: [])
    assert r.snapshot()["songs"] == []
    r.pipeline = lambda: [{"id": "a", "title": "A", "stage": "PRACTICING", "next": "PRACTICE RIFF AT 50 %"}]
    assert r.snapshot()["songs"][0]["next"] == "PRACTICE RIFF AT 50 %"
    r.pipeline = lambda: 1 / 0
    assert r.snapshot()["songs"] == []
    page = (Path(remote.__file__).parent / "remote.html").read_text()
    assert "renderSongs(s)" in page and 'id="songs"' in page


def test_a_songs_cover_is_pulled_out_once(tmp_path):
    rec = write(tmp_path / "a-song.mp3", "audio")
    assert covers.song_cover(rec) is None and not covers.song_cover_tried(rec)
    calls = []

    def fake(cmd, **kw):
        calls.append(cmd)
        Path(cmd[-1]).write_bytes(b"\xff\xd8" + b"0" * 2000)
        return type("R", (), {"returncode": 0})()
    out = covers.extract_song_cover(rec, run=fake)
    assert out == covers.song_cover(rec) and out.is_file() and str(out).startswith(str(covers.folder()))
    assert covers.extract_song_cover(rec, run=fake) == out and len(calls) == 1
    none = write(tmp_path / "b-song.mp3", "audio")
    assert covers.extract_song_cover(none, run=lambda cmd, **kw: type("R", (), {"returncode": 1})()) is None
    assert covers.song_cover_tried(none) and covers.song_cover(none) is None


def test_the_way_in_a_free_key_shorts_and_get_started():
    main = (QML / "Main.qml").read_text()
    keys = []
    for m in re.finditer(r"Shortcut \{\s*(sequence: \"([^\"]+)\"|sequences: \[([^\]]+)\])", main):
        keys += [m.group(2)] if m.group(2) else re.findall(r'"([^"]+)"', m.group(3))
    taken = [k for k in keys if k != "Escape"]
    assert taken.count("I") == 1 and len(taken) == len(set(taken))  # "I" is the PIPELINE's alone
    assert 'onActivated: win.toggle("pipeline")' in main and 'action === "pipeline"' in main  # LEARN's page (D105)
    assert '{ text: "PIPELINE", hint: "I"' in (QML / "ShortsPanel.qml").read_text()  # its key as the button's hint (D94)
    assert any(t["action"] == "pipeline" and t["key"] == "I" for t in onboarding.GOOD_TO_KNOW)
