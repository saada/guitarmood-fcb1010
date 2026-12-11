"""D74: TODAY'S PLAN as practice.today_plan() builds it from a Shorts folder, as CSV. Reads only.

  python3 experiments/d74/today.py [SECTION_JSON] [YYYY-MM-DD] > plan.csv
(default: the owner's ~/Music/fcb-rig/shorts/section.json, today)
"""
import csv
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import practice  # noqa: E402

path = Path(sys.argv[1] if len(sys.argv) > 1 else "~/Music/fcb-rig/shorts/section.json").expanduser()
day = date.fromisoformat(sys.argv[2]) if len(sys.argv) > 2 else date.today()
p = practice.today_plan(path, day)
w = csv.writer(sys.stdout)
w.writerow(["day", "kind", "main", "total_min", "step", "title", "section", "loop", "speed", "trainer", "minutes", "passes",
            "take", "optional", "speed_from", "what", "why", "note"])
for s in p["steps"]:
    w.writerow([p["day"], p["kind"], p["main"], p["minutes"], s["i"] + 1, s["title"], s["section"],
                "-".join(str(b + 1) for b in s["loop"]) if s["loop"] else "", s["speed"], s["trainer"], s["minutes"],
                s["passes"] or "", s["take"], s["optional"], s["speed_from"] or "", s["what"], s["why"], p["note"]])
