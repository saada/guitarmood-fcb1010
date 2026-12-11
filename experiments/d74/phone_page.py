"""D74: serve the phone page with TODAY'S PLAN for screenshots: a render fixture's Shorts folder
(render_fixture.py) and a stand-in router whose Practice is on, the plan 2 minutes into its second
step (the run made with plan.py's own functions, as practice.plan_status shows a live one). Nothing
plays. Runs until SECONDS pass.

  uv run --project guitarmood python experiments/d74/phone_page.py SECTION_JSON PORT TOKEN [SECONDS] [STATE]
STATE: running (default) or done (the fixture's finished plan, as saved)
"""

import os
import sys
import time
from pathlib import Path

SECTION, PORT, TOKEN = Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
SECONDS = float(sys.argv[4]) if len(sys.argv) > 4 else 60.0
STATE = sys.argv[5] if len(sys.argv) > 5 else "running"
os.environ["GUITARMOOD_REMOTE_TOKEN"] = TOKEN
os.environ["SHORTS_SECTION"] = str(SECTION)

from PySide6.QtCore import QCoreApplication, QObject, QTimer, Signal  # noqa: E402

from guitarmood import remote, theme  # noqa: E402
from guitarmood.board import qr  # noqa: E402, F401 - the rig repo on sys.path

import plan as plans  # noqa: E402
import practice as pm  # noqa: E402


def plan_state():
    if STATE == "done":
        return pm.plan_status(SECTION)
    now = time.time()
    run = plans.new_run(pm.today_plan(SECTION), now - 320)
    plans.count(run, True, now - 320)
    plans.advance(run, now - 120, "time")  # the warm-up, then 2 minutes into the next step
    left = plans.left(run, now)
    return {"state": "running", "plan": run["plan"], "step": run["step"], "states": plans.step_states(run),
            "left_s": round(left), "ends_at": round(now + left, 1), "counting": True, "up": False,
            "played": round(sum(run["acc"]) / 60 + 2, 1), "recap": None}


class Bridge(QObject):
    shortsChanged = Signal()
    themeChanged = Signal()

    def __init__(self):
        super().__init__()
        self.colors, self.status = theme.palette(), {"engine": "demo"}
        lib = pm.library(SECTION)
        sections = [{"id": x["id"], "name": x["name"], "seconds": round(x["end"] - x.get("first_note", x["cue"]), 1),
                     "backing": bool(x.get("backing_record"))} for x in lib]
        cur = pm.current_id(section_path=SECTION)
        st = plan_state()
        step = st["plan"]["steps"][st["step"]] if st["state"] == "running" else None
        self.shorts = {"sections": sections, "current": cur or "", "hear": pm.hearing(SECTION), "coach": pm.coach_status(SECTION),
                       "name": next((x["name"] for x in sections if x["id"] == cur), ""), "plan": st,
                       "text": f"Plan {st['step'] + 1}/{len(st['plan']['steps'])} · {step['title']} · {step['what']}" if step else ""}

    def shortsAction(self, action, arg):
        pass


class Practice:
    on = True
    take = None


class Router:
    practice = Practice()


class Takes(QObject):
    state = {"confirm": ""}


def main():
    app = QCoreApplication([])
    rm = remote.Remote(Bridge(), Takes(), router=lambda: Router(), list_takes=lambda: [])
    rm.start(host="127.0.0.1", port=PORT)
    QTimer.singleShot(int(SECONDS * 1000), lambda: app.exit(0))
    app.exec()
    rm.shutdown()


if __name__ == "__main__":
    main()
