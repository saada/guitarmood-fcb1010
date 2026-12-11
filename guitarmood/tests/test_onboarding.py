"""GET STARTED (onboarding.py, onboarding_bridge.py; experiments D70): every step ticked from what's
on disk, in a tmp tree; the chip's one flag; the steps as QML sees them."""

import json
import os

import pytest

from guitarmood import onboarding
from guitarmood.onboarding_bridge import GetStarted

REQUIRED = ["pedal", "guitar", "song", "backing", "section", "pass", "take"]


@pytest.fixture
def paths(tmp_path):
    return onboarding.Paths(fcb=tmp_path / "config/fcb-setup.json", guitars=tmp_path / "config/guitars",
                            records=tmp_path / "records", section=tmp_path / "shorts/section.json",
                            remote_cache=tmp_path / "remote")


@pytest.fixture
def qapp():
    from PySide6.QtCore import QCoreApplication
    return QCoreApplication.instance() or QCoreApplication([])


def by_id(paths, **kw):
    return {s["id"]: s for s in onboarding.steps(paths, **kw)}


def write(path, text="x"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


# one artefact per step, in the guide's order
def pedal(p):
    write(p.fcb, json.dumps({"done": "2026-12-10 10:00:00", "how": "guide", "port": ""}))


def guitar(p):
    write(p.guitars / "active", "jp70\n")


def song(p):
    write(p.records / "as-i-am.mp3")


def backing(p):
    write(p.records / "backing" / "as-i-am.no-guitar.flac")


def section(p):
    write(p.section.parent / "sections" / "solo.json", json.dumps({"name": "solo", "record": "x", "cue": 1, "end": 9}))


def scored_pass(p):
    write(p.section.with_name("practice-log.jsonl"), json.dumps({"key": "k", "score": 72.5}) + "\n")


def take(p):
    d = p.section.with_name("takes") / "solo" / "20261210-101500"
    write(d / "take.json", json.dumps({"keeper": True}))
    os.symlink(d.name, d.parent / "keeper")


ARTEFACTS = [pedal, guitar, song, backing, section, scored_pass, take]


def test_an_empty_tree_has_nothing_done_and_the_pedal_next(paths):
    rows = onboarding.steps(paths)
    assert [s["id"] for s in rows] == REQUIRED + ["phone"]
    assert not any(s["done"] for s in rows)
    assert [s["id"] for s in rows if s["next"]] == ["pedal"]
    assert onboarding.summary(rows) == {"done": 0, "total": 7, "complete": False}
    assert all(s["title"] and s["why"] and s["detail"] and s["action"] and s["label"] for s in rows)
    assert not by_id(paths)["phone"]["required"]


def test_each_artefact_ticks_its_own_step_and_moves_next_on(paths):
    for i, make in enumerate(ARTEFACTS):
        make(paths)
        rows = by_id(paths)
        assert [k for k in REQUIRED if rows[k]["done"]] == REQUIRED[: i + 1], make.__name__
        nxt = [k for k, s in rows.items() if s["next"]]
        assert nxt == ([REQUIRED[i + 1]] if i + 1 < len(REQUIRED) else [])
    assert onboarding.summary(onboarding.steps(paths)) == {"done": 7, "total": 7, "complete": True}
    assert not by_id(paths)["phone"]["done"], "the optional step stays open"


def test_the_details_count_what_is_there(paths):
    for make in ARTEFACTS:
        make(paths)
    write(paths.records / "other.flac")
    rows = by_id(paths)
    assert rows["song"]["detail"] == "2 songs"
    assert rows["backing"]["detail"] == "1 of 2 songs ready"
    assert rows["section"]["detail"] == "1 Section"
    assert rows["pass"]["detail"] == "1 scored pass · best 72.5"
    assert rows["guitar"]["detail"].endswith("the reference: no calibration needed")


def test_a_guitar_is_done_when_picked_and_the_reference_or_calibrated(paths):
    assert not by_id(paths)["guitar"]["done"], "nothing picked: the reference plays by default, not by choice"
    write(paths.guitars / "strat.json", json.dumps({"id": "strat", "name": "Strat", "match": {"gain_db": 2}}))
    write(paths.guitars / "active", "strat\n")
    row = by_id(paths)["guitar"]
    assert not row["done"] and "not calibrated" in row["detail"]
    write(paths.guitars / "strat.json", json.dumps({"id": "strat", "name": "Strat", "calibration": {"at": "now"}}))
    assert by_id(paths)["guitar"]["done"]
    write(paths.guitars / "active", "gone\n")
    assert not by_id(paths)["guitar"]["done"]


def test_a_backing_counts_only_for_a_song_that_is_there_and_the_queue_shows(paths):
    write(paths.records / "backing" / "deleted-song.no-guitar.flac")
    assert not by_id(paths)["backing"]["done"]
    song(paths)
    write(paths.section.parent / "backing-queue" / "as-i-am.json", json.dumps({"state": "running"}))
    row = by_id(paths)["backing"]
    assert not row["done"] and "1 rendering" in row["detail"]


def test_an_unscored_pass_is_not_a_scored_one(paths):
    log = write(paths.section.with_name("practice-log.jsonl"), json.dumps({"key": "k", "score": None}) + "\nnot json\n")
    row = by_id(paths)["pass"]
    assert not row["done"] and row["detail"].startswith("1 pass logged")
    with log.open("a") as f:
        f.write(json.dumps({"key": "k", "score": 40}) + "\n")
    assert by_id(paths)["pass"]["done"]


def test_a_take_recorded_but_not_kept_points_at_the_takes_panel(paths):
    d = paths.section.with_name("takes") / "solo" / "20261210-101500"
    write(d / "take.json", json.dumps({}))
    row = by_id(paths)["take"]
    assert not row["done"] and row["action"] == "takes" and "1 Take recorded" in row["detail"]
    os.symlink(d.name, d.parent / "keeper")
    row = by_id(paths)["take"]
    assert row["done"] and row["action"] == "shorts"


def test_the_phone_step_ticks_from_a_live_phone_or_a_played_take(paths):
    assert not by_id(paths)["phone"]["done"]
    assert by_id(paths, live_clients=1)["phone"]["done"]
    write(paths.remote_cache / "abc.m4a")
    assert by_id(paths)["phone"]["done"]


def test_an_unreadable_folder_never_hides_the_rest(paths, monkeypatch):
    def boom(p):
        raise OSError("permission denied")
    monkeypatch.setattr(onboarding, "STEPS", [(*s[:-1], boom) if s[0] == "song" else s for s in onboarding.STEPS])
    rows = by_id(paths)
    assert not rows["song"]["done"] and "permission denied" in rows["song"]["detail"]
    assert len(rows) == 8


# ------------------------------------------------------------------ the chip's one flag
def test_dismissal_is_kept_next_to_the_fcb_setup_state(paths, monkeypatch):
    monkeypatch.delenv("GUITARMOOD_ONBOARDING", raising=False)
    assert onboarding.dismiss_path(paths) == paths.fcb.with_name("onboarding.json")
    assert not onboarding.dismissed(paths)
    onboarding.set_dismissed(True, paths)
    assert onboarding.dismissed(paths)
    assert json.loads(paths.fcb.with_name("onboarding.json").read_text()) == {"dismissed": True}
    onboarding.set_dismissed(False, paths)
    assert not onboarding.dismissed(paths)


def test_the_env_moves_the_flag(paths, tmp_path, monkeypatch):
    monkeypatch.setenv("GUITARMOOD_ONBOARDING", str(tmp_path / "elsewhere.json"))
    onboarding.set_dismissed(True, paths)
    assert (tmp_path / "elsewhere.json").is_file() and not paths.fcb.with_name("onboarding.json").exists()
    write(tmp_path / "elsewhere.json", "broken")
    assert not onboarding.dismissed(paths), "an unreadable flag shows the chip"


# ------------------------------------------------------------------ the bridge
def test_the_bridge_shows_the_chip_until_done_or_hidden(qapp, paths):
    gs = GetStarted(paths=paths, phones=lambda: 0)
    assert (gs.done, gs.total, gs.complete, gs.chip) == (0, 7, False, True)
    assert [s["id"] for s in gs.steps][:2] == ["pedal", "guitar"] and gs.goodToKnow
    seen = []
    gs.changed.connect(lambda: seen.append(gs.done))
    pedal(paths)
    gs.refresh()
    assert gs.done == 1 and seen == [1]
    gs.refresh()
    assert seen == [1], "nothing changed on disk: no redraw"
    gs.setDismissed(True)
    assert gs.dismissed and not gs.chip
    gs.setDismissed(False)
    for make in ARTEFACTS[1:]:
        make(paths)
    gs.refresh()
    assert gs.complete and not gs.chip


def test_qml_reads_the_steps_from_the_bridge(qapp, paths):
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    pedal(paths)
    gs = GetStarted(paths=paths, phones=lambda: 2)
    engine = QQmlEngine()
    engine.rootContext().setContextProperty("getStarted", gs)
    comp = QQmlComponent(engine)
    comp.setData(b"""import QtQml
QtObject {
    property int n: getStarted.steps.length
    property string next: getStarted.steps.find(s => s.next).id
    property bool pedalDone: getStarted.steps[0].done
    property string phone: getStarted.steps[7].detail
    property string chip: "GET STARTED " + getStarted.done + "/" + getStarted.total
    property bool shown: getStarted.chip
}""", "inline.qml")
    obj = comp.create()
    assert obj is not None, comp.errorString()
    assert obj.property("n") == 8
    assert obj.property("next") == "guitar"
    assert obj.property("pedalDone") is True
    assert obj.property("phone") == "2 phones connected now"
    assert obj.property("chip") == "GET STARTED 1/7"
    assert obj.property("shown") is True
    gs.setDismissed(True)
    assert obj.property("shown") is False
