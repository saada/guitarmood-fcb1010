"""Give a bank its presets from before D121 (their JSON and their rows in tone.csv); SW7-SW9 follow by themselves.
uv run experiments/d121/rollback.py 7, then `tone3000.py check` and `docs`. A plain `git revert` of a bank's commit
conflicts in tone.csv, because the next bank's rows sit beside it."""
# /// script
# requires-python = ">=3.11"
# dependencies = ["alsa-midi", "python-rtmidi", "numpy"]
# ///
import csv, io, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import rig  # noqa: E402
OLD = "a363d14"  # D120 merged, no preset touched yet
git = lambda *a: subprocess.run(["git", "-C", str(ROOT), *a], check=True, capture_output=True, text=True).stdout  # noqa: E731
pcs = {f"{pc:02d}" for bank, _, pc, _ in rig.SONGS if bank == int(sys.argv[1])}
git("checkout", OLD, "--", *(f"rigs/{pc}-*.json" for pc in sorted(pcs)))
sheet = ROOT / "rigs/tone.csv"
old = {l.split(",")[0]: l for l in git("show", f"{OLD}:rigs/tone.csv").splitlines()}
lines = sheet.read_text().splitlines()
width = len(next(csv.reader(lines[:1])))
for i, l in enumerate(lines):
    if (name := l.split(",")[0])[:2] in pcs and name in old:
        cells = next(csv.reader([old[name]])); b = io.StringIO()
        csv.writer(b, lineterminator="").writerow(cells + [""] * (width - len(cells))); lines[i] = b.getvalue()
sheet.write_text("\n".join(lines) + "\n")
print("back to before D121:", *sorted(pcs))
