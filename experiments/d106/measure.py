"""Readability of LEARN's note highway at every window size, from the layout audit's probe dumps.

For the `highway` and `highway-results` fixtures, each render's JSON (audit/probe.py) holds every
visible Text with its font pixel size and scene rect. This reads, per size: the fret digits on the gems
on screen (smallest, median, largest; how many), the lane height, the hand / last-note / streak /
accuracy values in the heads-up row, and the results card's accuracy.

Then the same for the view alone filling the window (tests/qml_highway.py snap: what a LEARN page that
gives it the whole stage shows), panel "alone" / "alone-results".

  uv run --project guitarmood experiments/d106/measure.py [/tmp/guitarmood-audit] > experiments/d106/readability.csv

--slot-only skips the view-alone renders; --tag T names the slot's rows "highway-T", "highway-results-T"
(the follow-up's rows: `measure.py /tmp/k2-audit --slot-only --tag full >> readability.csv` without the header).
"""

import csv
import json
import os
import statistics
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SIZES = ["640x400", "800x500", "960x1080", "1024x640", "1280x800", "1920x540", "1440x900", "1920x1080", "2560x1440"]

NAMES = {"handNow": "hand_px", "callout": "last_note_px", "streak": "streak_px", "accuracy": "accuracy_px",
         "resultsAccuracy": "card_accuracy_px", "resultsAccuracyTiny": "card_accuracy_px"}


def on_screen(rec, w, h):
    x, y, rw, rh = rec["rect"]
    return rw > 0 and x >= -1 and y >= -1 and x + rw <= w + 1 and y + rh <= h + 1


def main(argv):
    slot_only = "--slot-only" in argv
    tag = argv[argv.index("--tag") + 1] if "--tag" in argv else ""
    argv = [a for i, a in enumerate(argv) if not a.startswith("--") and (i == 0 or argv[i - 1] != "--tag")]
    out_dir = Path(argv[0] if argv else "/tmp/guitarmood-audit") / "renders"
    keys = ["panel", "size", "gems", "fret_px_min", "fret_px_median", "fret_px_max", "hand_px", "last_note_px",
            "streak_px", "accuracy_px", "card_accuracy_px"]
    w = csv.DictWriter(sys.stdout, keys)
    w.writeheader()
    for path in sorted(out_dir.glob("highway*.json")):
        panel, _, size = path.stem.partition("@")
        panel = f"{panel}-{tag}" if tag else panel
        dump = json.loads(path.read_text())
        W, H = dump["window"]
        row = {"panel": panel, "size": size}
        frets = []
        for it in dump["items"]:
            if it.get("kind") != "text" or not on_screen(it, W, H):
                continue
            if it.get("name") == "gemFret" and it.get("text"):
                frets.append(it["px"])
            elif it.get("name") in NAMES and it.get("text"):
                row[NAMES[it["name"]]] = max(row.get(NAMES[it["name"]], 0), it["px"])
        if frets:
            row.update(gems=len(frets), fret_px_min=min(frets), fret_px_median=statistics.median(frets), fret_px_max=max(frets))
        w.writerow(row)
    if slot_only:
        return
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "OMP_NUM_THREADS": "1"}
    for panel, when in (("alone", "9.3"), ("alone-results", "finish")):
        for size in SIZES:
            r = subprocess.run(["chrt", "-i", "0", "nice", "-n", "19", sys.executable, str(REPO / "guitarmood/tests/qml_highway.py"),
                                "snap", f"/tmp/d106-{panel}-{size}.png", size, when, "--level", "2",
                                "--log", str(REPO / "guitarmood/tests/fixtures/live-pass.json")],
                               env=env, capture_output=True, text=True, timeout=120)
            px = json.loads([x for x in r.stdout.splitlines() if x.startswith("{")][-1])["px"]
            row = {"panel": panel, "size": size}
            frets = px.pop("gemFret", [])
            if frets:
                row.update(gems=len(frets), fret_px_min=min(frets), fret_px_median=statistics.median(frets), fret_px_max=max(frets))
            for name, v in px.items():
                if name in NAMES and v:
                    row[NAMES[name]] = max(v)
            w.writerow(row)


if __name__ == "__main__":
    main(sys.argv[1:])
