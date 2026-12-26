"""The layout audit (D93): its rules on hand-made item trees, and every migrated panel rendered offscreen
at the quick sizes with no hard finding (audit/run.py MIGRATED; qml/README-UI.md says how to add one)."""

import shutil
from pathlib import Path

import pytest

from guitarmood.audit import lint, run

QML = Path(__file__).resolve().parents[1] / "src/guitarmood/qml"


def item(i, parent, kind="item", rect=(0, 0, 10, 10), **kw):
    qtype = {"text": "QQuickText", "mouse": "QQuickMouseArea", "rect": "QQuickRectangle", "flick": "QQuickFlickable"}
    return {"i": i, "parent": parent, "depth": 0, "type": kw.pop("type", qtype.get(kind, "QQuickItem")), "name": "", "kind": kind,
            "rect": list(rect), "opacity": 1, "clip": kw.pop("clip", False), "z": 0, "scroll": kw.pop("scroll", None), **kw}


def text(i, parent, rect, words="Close", px=14, content=None, ink=None, elide=3, truncated=False, **kw):
    content = content or [rect[2], rect[3]]
    return item(i, parent, "text", rect, text=words, px=px, elide=elide, wrap=0, fit=0, minPx=0, truncated=truncated,
                lines=1, maxLines=1, content=list(content), ink=list(ink or [rect[0], rect[1], *content]), **kw)


def mouse(i, parent, rect, **kw):
    return item(i, parent, "mouse", rect, enabled=True, buttons=1, **kw)


def box(i, parent, rect, fill=1.0, border=1, **kw):
    return item(i, parent, "rect", rect, fill=fill, border=border, radius=4, **kw)


def rules(items, w=800, h=600):
    return sorted((f["rule"], f["label"]) for f in lint.check({"window": [w, h], "items": items}) if f["severity"] != lint.INFO)


def test_a_clean_button_has_no_findings():
    assert rules([box(0, None, (10, 10, 120, 32)), text(1, 0, (20, 18, 60, 16)), mouse(2, 0, (10, 10, 120, 32))]) == []


def test_a_label_wider_than_its_button_escapes_it():
    found = rules([box(0, None, (10, 10, 60, 32)), text(1, 0, (12, 18, 90, 16), "Undo everything"), mouse(2, 0, (10, 10, 60, 32))])
    assert ("escapes-box", "Undo everything") in found


def test_a_button_past_the_window_is_off_window_unless_a_scroller_reaches_it():
    off = [box(0, None, (700, 10, 160, 32)), mouse(1, 0, (700, 10, 160, 32)), text(2, 0, (710, 18, 60, 16), "Save")]
    assert ("off-window", "Save") in rules(off)
    flick = item(0, None, "flick", (0, 0, 800, 600), clip=True, contentSize=[800, 1200], origin=[0, 0],
                 contentPos=[0, 0], interactive=True, contentOrigin=[0, 0, 800, 1200])
    below = [flick, box(1, 0, (10, 900, 160, 32), scroll=0), mouse(2, 1, (10, 900, 160, 32), scroll=0),
             text(3, 1, (20, 908, 60, 16), "Row", scroll=0)]
    assert rules(below) == []


def test_a_clip_that_cuts_is_clipped_and_one_that_hides_wholly_is_not():
    clip = item(0, None, "item", (0, 0, 100, 100), clip=True)
    assert ("clipped", "Strip") in rules([clip, text(1, 0, (80, 10, 60, 16), "Strip")])
    assert rules([clip, text(1, 0, (300, 10, 60, 16), "Strip")]) == []  # a strip scrolled by code


def test_text_overflow_without_elide_and_elision_is_only_info():
    assert ("text-overflow", "A long name") in rules([text(0, None, (0, 0, 50, 16), "A long name", content=[120, 16], ink=[0, 0, 120, 16])])
    elided = text(0, None, (0, 0, 50, 16), "A long name", content=[50, 16], elide=1, truncated=True)
    assert rules([elided]) == []
    assert [f["rule"] for f in lint.check({"window": [800, 600], "items": [elided]})] == ["elided"]


def test_small_targets_and_small_fonts():
    found = rules([mouse(0, None, (0, 0, 20, 20)), text(1, None, (100, 0, 40, 10), "tiny", px=9)])
    assert ("small-target", "QQuickMouseArea") in found and ("font-small", "tiny") in found
    assert [f["severity"] for f in lint.check({"window": [800, 600], "items": [mouse(0, None, (0, 0, 100, 26))]})] == ["soft"]


def test_partly_overlapping_buttons_and_texts_overlap_but_a_button_on_a_card_does_not():
    assert rules([mouse(0, None, (0, 0, 100, 40)), mouse(1, None, (60, 0, 100, 40))])[0][0] == "overlap"
    assert rules([mouse(0, None, (0, 0, 300, 100)), mouse(1, None, (10, 10, 100, 40))]) == []
    assert ("overlap", "BANK") in rules([text(0, None, (0, 0, 40, 16), "BANK"), text(1, None, (0, 8, 40, 30), "6")])


def test_a_panel_hides_the_board_and_its_actions_must_show():
    board = [text(0, None, (0, 0, 40, 8), "tiny", px=6)]
    scrim = box(1, None, (0, 0, 800, 600), border=0)
    flick = item(2, 1, "flick", (100, 100, 600, 300), clip=True, contentSize=[600, 900], origin=[0, 0], contentPos=[0, 0],
                 interactive=True, contentOrigin=[100, 100, 600, 900])
    save = [mouse(3, 2, (110, 700, 120, 32), scroll=2), text(4, 2, (120, 708, 40, 16), "Save", scroll=2)]
    close = [mouse(5, 1, (650, 20, 120, 32)), text(6, 1, (660, 28, 50, 16), "Close")]
    found = rules(board + [scrim, flick] + save + close)
    assert found == [("action-hidden", "Save")]  # the board's tiny font is behind the panel: not judged
    assert ("no-close", "QQuickRectangle") in [(f["rule"], f["label"]) for f in
                                               lint.check({"window": [800, 600], "items": board + [scrim]})]


def test_an_exempt_item_skips_its_rules():
    thin = mouse(1, 0, (0, 0, 8, 200))
    assert rules([item(0, None, audit="exempt"), thin]) == []
    assert rules([item(0, None, audit=["small-target"]), thin]) == []
    assert rules([item(0, None, type="ScrollMark"), thin]) == []


def test_the_primitives_are_registered_and_documented():
    assert "singleton Ui 1.0 Ui.qml" in (QML / "qmldir").read_text()
    readme = (QML / "README-UI.md").read_text()
    for f in QML.glob("Ui*.qml"):
        assert f.stem in readme, f"{f.name} isn't in qml/README-UI.md"
        assert "D93" in f.read_text()[:600], f"{f.name}: say what it is, with an example, at the top"


@pytest.fixture(scope="session")
def audit_fixture(tmp_path_factory):
    """audit/fixtures.py's data, built once per test process (each xdist worker has its own)."""
    from guitarmood.audit import fixtures
    root = tmp_path_factory.mktemp("audit-fixture")
    fixtures.build(root)
    return root


# One test per panel (it was one 80 s test): each renders its panel at the QUICK sizes in its own GuitarMood,
# so pytest-xdist spreads the panels over its workers (D98).
@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="the fixture songs need ffmpeg")
@pytest.mark.parametrize("panel", list(run.MIGRATED))
def test_every_migrated_panel_has_no_hard_finding(panel, audit_fixture, tmp_path):
    findings, recs = run.audit([panel], run.QUICK, [], tmp_path, audit_fixture, jobs=1, sheets=False, log=lambda *_: None)
    assert len(recs) == len(run.QUICK)
    bad = run.hard_findings(findings, panel)
    if bad:  # once more before failing: a layout bug comes back, a render starved by a loaded machine doesn't
        tmp_path = tmp_path / "again"
        findings, recs = run.audit([panel], run.QUICK, [], tmp_path, audit_fixture, jobs=1, sheets=False, log=lambda *_: None)
        bad = run.hard_findings(findings, panel)
    report = "\n".join(f"{f['panel']} {f['size']} {f['rule']}: {f['label']!r} {f['within']} {f['detail']}" for f in bad[:30])
    assert not bad, f"{len(bad)} hard layout findings (see {tmp_path}/findings.csv):\n{report}"


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="the fixture songs need ffmpeg")
def test_the_highway_has_learns_whole_stage_on_a_big_window(audit_fixture, tmp_path):
    """D106 follow-up: while the highway is up (pinned here, as while a loop plays), NOTES' pane steps aside
    and the LEARN HOME row folds into the view's controls, so its lanes, and its gems, get the room."""
    run.audit(["highway"], [(1920, 1080)], [], tmp_path, audit_fixture, jobs=1, sheets=False, log=lambda *_: None)
    import json
    dump = json.loads((tmp_path / "renders" / "highway@1920x1080.json").read_text())
    named = {it["name"]: it for it in dump["items"] if it.get("name")}
    slot = named["highwaySlot"]["rect"]
    assert slot[2] >= 0.95 * dump["window"][0]  # the stage's width (it was 1015 of 1920 beside NOTES)
    assert "learnHomeButton" not in named and "highwayHome" in named  # the way home, in the view
    assert not any(it["type"].startswith("NotesPanel") for it in dump["items"])
    # ... and the foot strip is one row then (SW1-5 and EXP B), about half its height: the gems first
    strip = named["footStrip"]["rect"]
    assert strip[3] <= 0.15 * dump["window"][1]  # a quarter of the window when not practicing (D99)
    texts = [it for it in dump["items"] if it.get("kind") == "text" and it.get("text")]
    assert not [t for t in texts if t["text"] == "SW6"]  # the top row's switches aren't cells
    wah = [t for t in texts if t["text"] == "Wah"]
    assert len(wah) == 1 and wah[0]["rect"][3] < 40  # but its names are a line, in running text

    jobs = [t["px"] for t in texts if t["text"] in ("Today", "Drill", "Next")]
    W, H = dump["window"]
    gems = [t["px"] for t in texts if t.get("name") == "gemFret"
            and t["rect"][0] >= -1 and t["rect"][0] + t["rect"][2] <= W + 1 and t["rect"][1] + t["rect"][3] <= H + 1]
    assert len(jobs) == 3 and min(jobs) >= 0.9 * max(gems)  # SW1-5 still read at least as big as the notes, about


def test_a_screen_that_does_not_load_is_a_hard_finding():
    from guitarmood.audit import run as r
    said = "file:///x/ToneView.qml:12:5: UiFoo is not a type\nfile:///x/A.qml:3: TypeError: Cannot read property 'x' of null\nqt.qpa: hello"
    assert r.qml_errors(said) == ["file:///x/ToneView.qml:12:5: UiFoo is not a type"]
