"""rigs/board.csv, the board as Blood reads it, from rig.py's tables: python3 blood/pedal/golden/board_csv.py [--check]

Run it after an edit of rig.py's SONGS, *_TOGGLES, SONG_TOGGLES or BANK_NAMES. --check writes nothing and ends with 1 when the two differ.
At the switch rig.py goes, and the file is the one place.
"""
import csv
import io
import sys
from pathlib import Path

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))
import rig  # noqa: E402

out = io.StringIO()
w = csv.writer(out, lineterminator="\n")
w.writerow(["bank", "switch", "kind", "number", "name"])
row = lambda bank, toggles: [w.writerow([bank, sw, "effect", cc, name]) for sw, cc, name in toggles]  # noqa: E731
for bank in sorted(rig.BANK_NAMES):
    w.writerow([bank, "", "title", "", rig.BANK_NAMES[bank]])
    for b, sw, pc, name in sorted(rig.SONGS, key=lambda s: s[1]):
        if b == bank:
            w.writerow([bank, sw, "preset", pc, name])
    if bank in rig.BANK_TOGGLES:
        row(bank, rig.BANK_TOGGLES[bank])
row("other", rig.TOGGLES)
row("scenes", rig.SCENE_TOGGLES)
for (pc, sw), (cc, name) in rig.SONG_TOGGLES.items():
    w.writerow([f"preset {pc}", sw, "effect", cc, name])
f = REPO / "rigs/board.csv"
if sys.argv[1:] == ["--check"]:
    if not f.exists() or f.read_text() != out.getvalue():
        sys.exit("rigs/board.csv isn't rig.py's board: run python3 blood/pedal/golden/board_csv.py")
    print("rigs/board.csv is rig.py's board: 0 wrong")
else:
    f.write_text(out.getvalue())
