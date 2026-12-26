"""The old Python, in rehearse.py's made-up home: it writes a week of state with its own code, reads it all, or adds a little more.

    python rehearse_python.py write|read|more|install REPO      (HOME and the rest of the environment are rehearse.py's)

`read` prints what it sees as one line of JSON.
"""

import json
import os
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

WHAT, REPO = sys.argv[1], Path(sys.argv[2]).resolve()
HOME = Path(os.environ["HOME"])
assert str(HOME).startswith("/dev/shm/"), "only in a made-up home"
sys.path[:0] = [str(REPO), str(REPO / "guitarmood/src")]
import guitars  # noqa: E402
import history  # noqa: E402
import plan  # noqa: E402
import practice  # noqa: E402
import progress  # noqa: E402
import render  # noqa: E402
import studio  # noqa: E402
from guitarmood import drops, gig, minigames, onboarding, tuner  # noqa: E402

SHORTS = practice.SECTION.parent


class Then:
    """The time, on another day: `practice` logs a pass with strftime alone."""

    def __init__(self, at):
        self.at = at

    def strftime(self, how, *_):
        return self.at.strftime(how)

    def __getattr__(self, name):
        return getattr(time, name)


def passes(days):
    """Passes as Practice logs them, on made-up days."""
    p = practice.Practice(player=object, ao=[], angles=[], scorer=lambda *_a, **_k: {})
    lib = practice.library()
    for back in days:
        for k in range(4):
            s = lib[(back + k) % len(lib)]
            at = datetime.combine(date.today() - timedelta(days=back), datetime.min.time()).replace(hour=0, minute=1 + 2 * k)
            practice.time = Then(at)
            score = 95.0 - 2 * back + k
            p._passed({"section": s, "key": practice.section_key(s), "loop": [0, 1] if k == 3 else None}, 0.7 + 0.05 * (k % 3),
                      {"score": score, "clean": score > 90, "expected": 12, "hit": 11, "missed": 1, "extra": 0, "timing": {"within_25ms": 0.8, "mean_ms": 3.2}, "pitch_ok": 0.96,
                       "latency_ms": 21.5, "bars": [{"start": 0.0, "end": 2.0}], "rule": progress.RULE, "seconds": 9.5}, say=False, take="film" if back == 2 and k == 0 else None)
    practice.time = time
    p._remember("speeds", practice.section_key(lib[0]), 0.85)
    p._remember_value("trainer", True)
    p._remember_value("click", "on")
    p.close()


def take(section, name, keep):
    d = SHORTS / "takes" / section["id"] / name
    d.mkdir(parents=True)
    render._write_info(d, {"section": section, "recorded": f"{name[:4]}-{name[4:6]}-{name[6:8]} 12:00:00", "keeper": False, "seconds": 7.0, "speed": 1.0, "angles": []})
    if keep:
        render.keep(d)


def write():
    song = studio.add_song(HOME / "made up.flac", queue=False)["id"]
    ids = [studio.save_section(song, n, a, b, bpm=120)["id"] for n, a, b in (("Intro", 2.0, 8.0), ("Riff", 10.0, 18.0), ("Coda", 20.0, 27.0))]
    studio.save_section(song, "Riff", 10.0, 18.5, section_id=ids[1], bpm=120)
    practice.select(ids[0])
    passes([6, 5, 4, 2, 1, 0])
    run = plan.new_run(practice.today_plan(), time.time())
    run["acc"][0] = 61.5
    practice.save_run(run)
    s = json.loads((SHORTS / f"sections/{ids[0]}.json").read_text()) | {"id": ids[0]}
    for name, keep in (("20260101-120000", True), ("20260102-120000", False)):
        take(s, name, keep)
    (HOME / ".config/guitarmood/guitars").mkdir(parents=True, exist_ok=True)
    guitars.save({"id": "made-up-guitar", "name": "Made-up Guitar", "strings": 6, "match": {**guitars.flat_match(), "gain_db": -2.5}, "note": "é and – stay"})
    guitars.save({**guitars.get("made-up-guitar"), "match": {**guitars.flat_match(), "gain_db": -1.5}})
    voiced = next(g for g in guitars.load_all() if g.get("voices"))
    guitars.set_voice(voiced["id"], voiced["voices"][-1]["id"])
    guitars.set_active("made-up-guitar")
    store = minigames.Store()
    for k, score in enumerate((300, 900, 450)):
        store.record("hunt", {"game": "hunt", "score": score, "hits": 9 + k, "wrong": 1}, f"2026-01-0{k + 1}T10:00:00")
    store.add_sync(0.012)
    store.set_option("hunt", {"string": 2})
    records = gig.Records()
    for k in range(3):
        records.offer({"song": song, "level": 2 + k % 2, "speed": 100, "source": "file", "score": 1000 * (k + 1), "stars": 3, "accuracy": 88, "bestStreak": 40, "counts": {"hit": 50, "miss": 4}, "judged": 54}, time.time() - 86400 * k)
    onboarding.set_seen()
    onboarding.set_skipped("fcb", True)
    onboarding.set_heard(-22.0)
    tuner.SETTINGS.write_text(json.dumps({"a4": 442.0}) + "\n")
    log = drops.DropLog()
    for k in range(3):
        log.add({"kind": "drop", "key": f"k{k}", "t": time.time() - 90000 * (k + 1), "title": f"{k + 1} dropouts on a made-up node", "count": k + 1, "clues": ["a made-up clue"], "ctx": {"quantum": 512, "top": [["made", 40]]}})


def read():
    lib = practice.library()
    pages = progress.summary(progress.passes(SHORTS / "practice-log.jsonl"))
    run = practice.load_run()
    print(json.dumps({
        "sections": {s["id"]: [s["name"], s["cue"], s["end"]] for s in lib}, "current": practice.current_id(),
        "passes": pages["totals"]["passes"], "minutes": pages["totals"]["minutes"], "days": pages["totals"]["days"], "bests": {s["id"]: [s["best_clean"], s["best_score"]] for s in pages["sections"]},
        "plan": [run["state"], run["step"], round(sum(run["acc"]), 1)] if run else None, "speeds": sorted(json.loads((SHORTS / "practice-state.json").read_text()).get("speeds", {}).values()),
        "takes": sorted([Path(t["dir"]).name, bool(t["keeper"])] for t in render.takes()),
        "guitars": sorted(g["id"] for g in guitars.load_all()), "guitar": guitars.active_id(), "level": guitars.get("made-up-guitar")["match"]["gain_db"],
        "history": [[m["id"], m["title"], bool(m.get("is_undo"))] for m in history.entries()],
        "games": minigames.Store().data, "gigs": gig.Records().data, "flags": onboarding.flags(), "a4": json.loads(tuner.SETTINGS.read_text()).get("a4"),
        "drops": [e["title"] for e in drops.DropLog().events],
    }))


def more():
    passes([0])
    studio.save_section(studio.songs()[0]["id"], "Again", 3.0, 9.0, bpm=120)
    minigames.Store().record("hunt", {"game": "hunt", "score": 5000, "hits": 20, "wrong": 0}, "2026-01-09T10:00:00")


def launcher():
    from guitarmood import install
    install.install()


{"write": write, "read": read, "more": more, "install": launcher}[WHAT]()
