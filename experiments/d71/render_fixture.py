# /// script
# requires-python = ">=3.10"
# ///
"""D71: a copy of the Shorts folder for offscreen renders of the weak spots, with the owner's kept
passes of the unison as notes files (from notes.csv). Reads the owner's Sections, grids, log and state;
writes only under OUT, never into ~/Music/fcb-rig.

  python3 experiments/d71/render_fixture.py OUT [N]   (N: only the newest N passes, to show "not yet")
  SHORTS_SECTION=OUT/section.json GUITARMOOD_PANEL=shorts ... uv run guitarmood
"""
import csv
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))
import weak_spots as ws  # noqa: E402

SHORTS = Path("~/Music/fcb-rig/shorts").expanduser()


def main(out, n=None):
    out = Path(out)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    for name in ("sections", "grids"):
        shutil.copytree(SHORTS / name, out / name)
    shutil.copy(SHORTS / "sections" / "itnog-unison-1.json", out / "section.json")
    shutil.copy(SHORTS / "practice-log.jsonl", out / "practice-log.jsonl")
    state = json.loads((SHORTS / "practice-state.json").read_text())
    state.update(trainer=False, click="off")
    (out / "practice-state.json").write_text(json.dumps(state))
    used = {r["pass"] for r in csv.DictReader(open(HERE / "passes.csv")) if r["section"] == "itnog-unison-1" and r["pass"] != "stem-self"}
    recs = {}
    for row in csv.DictReader(open(HERE / "notes.csv")):
        if row["section"] != "itnog-unison-1" or row["pass"] not in used:
            continue
        r = recs.setdefault(row["pass"], {"v": ws.NOTES_VERSION, "pass": row["pass"], "speed": 1.0, "t": [], "bar": [],
                                          "beat": [], "midi": [], "ms": [], "ok": []})
        r["t"].append(float(row["t"]))
        r["bar"].append(int(row["bar"]) if row["bar"] else None)
        r["beat"].append(float(row["beat"]) if row["beat"] else None)
        r["midi"].append(int(row["midi"]))
        r["ms"].append(float(row["ms"]) if row["ms"] else None)
        r["ok"].append(None if row["ok"] == "" else row["ok"] == "1")
    pinfo = {r["pass"]: r for r in csv.DictReader(open(HERE / "passes.csv"))}
    folder = out / "passes" / "in-the-name-of-god-unison-part-1"
    keep = sorted(recs)[-n:] if n else sorted(recs)
    for p in keep:
        info = pinfo[p]
        ws.save(folder / f"{p}.wav", {**recs[p], "speed": float(info["speed"]), "pitch_ok": float(info["pitch_ok"])})
    print(f"{len(keep)} passes -> {folder}")


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else None)
