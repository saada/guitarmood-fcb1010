"""pass_marks.py (experiments D78): one pass's notes file turned into marks on the tab, each bar's share
of notes not right, and the free lines on what to fix."""

from guitarmood.board import qr  # noqa: F401 - puts the rig repo on sys.path

import pass_marks as pm  # noqa: E402


def record(rows, **kw):
    """rows: (t, bar, beat, midi, ms, ok, played)."""
    cols = list(zip(*rows)) if rows else [[]] * 7
    return {"v": 1, "t": list(cols[0]), "bar": list(cols[1]), "beat": list(cols[2]), "midi": list(cols[3]),
            "ms": list(cols[4]), "ok": list(cols[5]), "played": list(cols[6]), **kw}


def test_each_note_gets_one_mark_from_its_timing_and_pitch():
    assert pm.mark(None, None) == "missed"
    assert pm.mark(3.0, False) == "wrong"  # a wrong pitch wins over its timing
    assert pm.mark(-30.0, True) == "early" and pm.mark(30.0, True) == "late"
    assert pm.mark(25.0, True) == "hit" and pm.mark(-10.0, None) == "hit"  # 25 ms is still on time (coach.CLEAN)


def test_tab_notes_take_the_mark_of_the_scorer_note_beside_them():
    r = record([(10.0, 0, 1, 45, 5.0, True, 45), (10.5, 0, 2, 48, None, None, None), (11.0, 0, 3, 50, 40.0, True, 50)])
    tab = [{"t": 10.02}, {"t": 10.04}, {"t": 10.49}, {"t": 10.9}, {"t": 11.04}, {"t": 30.0}]
    # a chord's notes (10.02, 10.04) share one onset; 10.9 is 100 ms from any: unmarked; 30 s: not in this pass
    assert pm.tab_marks(tab, r) == ["hit", "hit", "missed", "", "late", ""]


def test_bars_count_what_was_not_right():
    r = record([(10.0, 0, 1, 45, 5.0, True, 45), (10.5, 0, 2, 48, None, None, None),
                (12.0, 1, 1, 50, 3.0, True, 50), (12.5, 1, 2, 52, -40.0, True, 52), (13.0, None, None, 52, None, None, None)])
    b = pm.bars(r)
    assert set(b) == {0, 1}  # a note with no bar (no beat grid there) is left out
    assert b[0]["missed"] == 1 and b[0]["share"] == 0.5
    assert b[1]["early"] == 1 and b[1]["bad"] == 1
    rough = pm.bars(record([(10.0, 0, 1, 45, 5.0, False, 47)]))
    assert rough[0]["wrong"] == 1 and rough[0]["bad"] == 0  # a rough pitch read doesn't paint the bar (D73)


def test_the_lines_name_the_bar_the_drag_and_the_wrong_note():
    rows = [(10.0 + k * 0.25, 2, 1 + k % 4, 45, None if k in (1, 2, 3) else 4.0, None if k in (1, 2, 3) else True, 45)
            for k in range(8)]  # bar 3: three of eight missed, from beat 2
    rows += [(12.0 + k * 0.25, 3, 1 + k, 50, 38.0 + k, True, 50) for k in range(4)]  # bar 4: dragged ~40 ms
    rows += [(14.0, 4, 3, 47, 2.0, False, 45)]  # bar 5 beat 3: the DI read A, the stem B
    r = record(rows, score=71.0)
    lines = pm.feedback(r, tab=[{"t": 14.01, "midi": 59}])  # the tab has a B there
    assert lines[0].startswith("Bar 3: you missed three of 8 notes, from beat 2")
    assert lines[1].startswith("Bar 4: four notes late, about 40 ms") and "drag" in lines[1]
    assert lines[2] == "Bar 5, beat 3: it sounded like A, the tab has B (pitch reads are rough)."
    assert len(pm.feedback(r, max_lines=2)) == 2


def test_a_clean_pass_says_so_and_an_empty_one_says_nothing():
    r = record([(10.0 + k * 0.5, 0, 1 + k, 45, 6.0, True, 45) for k in range(4)])
    assert pm.feedback(r) == ["Every note there, 6 ms off on average. Two more like it and speed it up."]
    assert pm.feedback(record([])) == []
    early = record([(10.0 + k * 0.5, 0, 1 + k, 45, -35.0, True, 45) for k in range(4)])
    assert "rush" in pm.feedback(early)[0]


def test_older_notes_files_without_the_played_column_still_read():
    r = record([(14.0, 4, 3, 47, 2.0, False, None)])
    del r["played"]
    assert pm.feedback(r) == ["Bar 5, beat 3: a wrong note, by the pitch read (rough)."]
    s = pm.summary(r)
    assert s["counts"]["wrong"] == 1 and s["notes"] == 1 and s["abs_ms"] == 2.0
