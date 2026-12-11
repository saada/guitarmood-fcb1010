# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa>=0.10", "numpy", "soundfile"]
# ///
"""D65: the owner's kept passes under the shipped scoring (extras not scored) against D63's (extras
half a miss). -> experiments/d65/rescore-final.csv"""
import csv
import json
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))
import coach  # noqa: E402

PASSES = Path("~/Music/fcb-rig/shorts/passes").expanduser()
SECTIONS = Path("~/Music/fcb-rig/shorts/sections").expanduser()
log = [json.loads(line) for line in open(Path("~/Music/fcb-rig/shorts/practice-log.jsonl").expanduser())]
rows = []
for d, sec_id in {"in-the-name-of-god-unison-part-1": "itnog-unison-1", "in-the-name-of-god-unison-part-2": "itnog-unison-2"}.items():
    for wav in sorted((PASSES / d).glob("*.wav")):
        t = datetime.strptime(wav.stem, "%Y%m%d-%H%M%S")
        near = min((e for e in log if e["section"] == sec_id), key=lambda e: abs((datetime.fromisoformat(e["t"]) - t).total_seconds()))
        row = {"section": sec_id, "pass": wav.stem, "speed": near["speed"]}
        for tag, cost, extra_share in (("d63", 0.5, 0.10), ("d65", 0.0, None)):
            coach.EXTRA_COST, coach.CLEAN["extra_share"] = cost, extra_share
            r = coach.score(wav, SECTIONS / f"{sec_id}.json", near["speed"], song_id="in-the-name-of-god")
            row.update({f"{tag}_score": r["score"], f"{tag}_clean": r["clean"], "hit": r["hit"], "expected": r["expected"],
                        "extra": r["extra"], "within_25ms": r["timing"]["within_25ms"], "pitch_ok": r["pitch_ok"]})
        rows.append(row)
        print(row, flush=True)
with open(HERE / "rescore-final.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
