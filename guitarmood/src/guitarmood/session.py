"""Done for today (experiments D104): what the session recap says, and the pedal gesture that asks for it.

The heavy jobs (Backings, renders and their QC: studio.py's queue) never run while the rig is live
(D57, D58): they wait, or freeze, until the rig closes. Before D104 the only way to close the rig was
to quit GuitarMood. "Done for today" stops the rig and keeps the app open: the queue runs, its
progress shows, and the recap follows. Starting to play again (a press on the pedal, or PLAY AGAIN)
brings the rig back, and the queue pauses again by itself.

Pure functions of what's on disk (the pass log, the Takes, the queue, tomorrow's plan); the Qt side
is session_bridge.Session.

  Gesture         the pedal's way to say it: the tuner (SW10) tapped TAPS times within WINDOW_S. A
                  player taps the tuner on and off; three taps in two seconds is never an accident,
                  and it ends with the tuner on, the rig muted, which is where a session ends anyway.
                  It arms a countdown of ARM_S seconds that any other press cancels.
  jobs_view()     the queue's jobs since "done" (or still active), with plain names and progress.
  recap()         minutes played, Sections practiced, clean passes, speed gains, takes kept, the
                  camera gap, Shorts ready to upload, the load guard and tomorrow's plan.
"""

import time
from collections import deque
from datetime import date, timedelta
from pathlib import Path

from .board import qr  # noqa: F401 - puts the rig repo on sys.path

import plan as plans  # noqa: E402
import progress  # noqa: E402
import qc  # noqa: E402

TAPS, WINDOW_S = 3, 2.0   # the tuner tapped this many times within this long: "done for today"
ARM_S = 5                 # then a countdown any other press cancels
MIN_GAP_S = 0.08          # taps closer than this aren't a foot: a replayed log (no timestamps) or switch bounce
ACTIVE = ("waiting", "running", "paused")


class Gesture:
    """Taps of the tuner switch -> True on the TAPS-th within WINDOW_S."""

    def __init__(self, taps=TAPS, window=WINDOW_S, min_gap=MIN_GAP_S):
        self.taps, self.window, self.min_gap = taps, window, min_gap
        self.times = deque()

    def tap(self, now=None):
        now = time.monotonic() if now is None else now
        if self.times and now - self.times[-1] < self.min_gap:
            return False  # no foot taps twice in 80 ms
        self.times.append(now)
        while self.times and now - self.times[0] > self.window:
            self.times.popleft()
        if len(self.times) >= self.taps:
            self.times.clear()
            return True
        return False

    def reset(self):
        self.times.clear()


# ---------------------------------------------------------------- the queue
def _job_name(j, studio):
    if j.get("kind") == "render":
        name = str(j.get("name") or "").split(" · ")[0] or Path(j.get("take", "")).parent.name
        return f"Short: {name}"
    try:
        title = studio.song(j["id"])["title"]
    except Exception:  # noqa: BLE001 - a song gone from RECORDS still has its id
        title = j["id"]
    return f"Backing: {title}"


def jobs_view(jobs, since, studio):
    """studio.jobs() -> the ones to show after "done": still active, or finished (or failed) since
    `since` (epoch s). -> {"jobs": [{"id", "kind", "name", "state", "progress", "note", "error"}],
    "active": n, "progress": 0..1 over them}."""
    out = []
    for j in jobs:
        st = j.get("state", "")
        if st not in ACTIVE and float(j.get("finished") or j.get("updated") or 0) < since:
            continue
        out.append({"id": j["id"], "kind": j.get("kind", "backing"), "name": _job_name(j, studio), "state": st,
                    "progress": 1.0 if st == "done" else round(float(j.get("progress") or 0.0), 3),
                    "note": j.get("note") or "", "error": (j.get("error") or "")[-200:]})
    active = sum(1 for j in out if j["state"] in ACTIVE)
    prog = sum(j["progress"] if j["state"] != "failed" else 1.0 for j in out) / len(out) if out else 1.0
    return {"jobs": out, "active": active, "progress": round(prog, 3)}


# ---------------------------------------------------------------- the recap
def _pct(x):
    return f"{round(x * 100)} %"


def practice_recap(ps, today):
    """Today's passes in a few numbers: minutes, Sections (passes, clean, best clean today), speed
    gains (best clean before today -> today's), takes and the camera gap of today's takes."""
    day = today.isoformat()
    mine = [p for p in ps if p["day"] == day]
    by = {}
    for p in mine:
        by.setdefault(p["section"], []).append(p)
    sections, gains = [], []
    for sid, rows in by.items():
        before = [p["speed"] for p in ps if p["section"] == sid and p["day"] < day and p["current"] and p["clean"] and not p["loop"]]
        now = [p["speed"] for p in rows if p["current"] and p["clean"] and not p["loop"]]
        b0, b1 = (max(before) if before else None), (max(now) if now else None)
        name = rows[-1]["name"] or sid
        sections.append({"id": sid, "name": name, "passes": len(rows), "clean": sum(1 for p in rows if p["clean"]),
                         "minutes": round(sum(p["seconds"] for p in rows) / 60.0, 1),
                         "best_clean": _pct(b1) if b1 else "", "top": max((p["score"] or 0) for p in rows)})
        if b1 is not None and (b0 is None or b1 > b0 + 1e-6):
            gains.append({"id": sid, "name": name, "from": _pct(b0) if b0 else "", "to": _pct(b1),
                          "text": f"{name}: clean {_pct(b0) + ' → ' if b0 else 'for the first time, at '}{_pct(b1)}"})
    sections.sort(key=lambda s: -s["minutes"])
    gap = []
    for sid in by:
        g = [x for x in progress.take_gap([p for p in ps if p["section"] == sid]) if x["day"] == day]
        if g:
            name = by[sid][-1]["name"] or sid
            gap.append({"id": sid, "name": name, **g[-1],
                        "text": f"{name}: take {round(g[-1]['take'])} vs practice {round(g[-1]['practice'])} at "
                                f"{_pct(g[-1]['speed'])}" + (f", {round(g[-1]['gap'])} points lost on camera" if g[-1]["gap"] > 0.5
                                                            else ", no camera gap")})
    return {"minutes": round(sum(p["seconds"] for p in mine) / 60.0, 1), "passes": len(mine),
            "clean": sum(1 for p in mine if p["clean"]), "sections": sections, "gains": gains,
            "takes": sum(1 for p in mine if p.get("take")), "gap": gap}


def shorts_ready(takes, today, limit=6):
    """Keepers whose Short is rendered and not uploaded yet, newest first: each with its QC in a word
    and whether UPLOAD asks first (takes_bridge.needs_confirm's rule). Also counts today's keepers."""
    out = []
    for t in takes:
        d = Path(t["dir"])
        if not (t.get("keeper") or t.get("is_current_keeper")) or not t.get("short"):
            continue
        if (d / "youtube.json").is_file():
            continue
        q = qc.load(d)
        state = "none" if not q else "stale" if q.get("stale") else "fail" if not q.get("ok") else "warn" if q.get("warnings") else "ok"
        out.append({"dir": str(d), "name": t["name"], "take": t.get("take") or 0, "recorded": t.get("recorded") or "",
                    "today": str(t.get("recorded") or "").startswith(today.isoformat()), "thumb": t.get("thumb") or "",
                    "qc": state, "asks": state in ("none", "stale", "fail"),
                    "line": {"ok": "checked, no problems", "warn": f"checked, with {len(q.get('warnings') or [])} warning(s)" if q else "",
                             "fail": "The check found problems: uploading asks first", "stale": "checked before its last render",
                             "none": "not checked yet"}[state]})
    kept_today = sum(1 for t in takes if t.get("keeper") and str(t.get("recorded") or "").startswith(today.isoformat()))
    return out[:limit], kept_today


def tomorrow_words(p):
    """Tomorrow's plan, briefly: its main Section, minutes and steps."""
    steps = p.get("steps") or []
    return {"main": p.get("main_name") or "", "minutes": p.get("minutes") or 0,
            "steps": [{"title": s["title"], "what": s["what"], "optional": bool(s.get("optional"))} for s in steps],
            "note": p.get("note") or "", "guards": [g for g in p.get("guards") or [] if g["kind"] == "rest"]}


def recap(log_path, today=None, takes=None, tomorrow_plan=None, plan_played=None):
    """The whole recap. log_path: the pass log; takes: render.takes(); tomorrow_plan: plan.build for
    tomorrow; plan_played: today's plan minutes (if a plan ran). Plain values only, for QML."""
    today = today or date.today()
    ps = progress.passes(log_path)
    pr = practice_recap(ps, today)
    ready, kept = shorts_ready(takes or [], today)
    played = max(pr["minutes"], plan_played or 0.0)
    head = (f"{round(played)} min played · {pr['passes']} pass{'' if pr['passes'] == 1 else 'es'} · "
            f"{pr['clean']} clean") if pr["passes"] else "No scored pass today"
    guards = [g for g in plans.guard_lines(ps, today) if g["kind"] in ("load", "day")]
    return {"day": today.isoformat(), "head": head, "minutes": round(played, 1), **{k: pr[k] for k in
            ("passes", "clean", "sections", "gains", "takes", "gap")}, "kept": kept, "ready": ready,
            "guards": guards, "tomorrow": tomorrow_words(tomorrow_plan) if tomorrow_plan else None,
            "streak": progress.streaks({p["day"] for p in ps}, today)[0]}


def tomorrow(today=None):
    return (today or date.today()) + timedelta(days=1)
