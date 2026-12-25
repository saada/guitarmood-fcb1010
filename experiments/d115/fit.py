"""D115: GIG's frets on the owner's rig at -4: the share that sounds the pitch the tab holds for the record.
`cd guitarmood && uv run python ../experiments/d115/fit.py` writes fit.csv (reads the owner's stems, changes nothing)."""
import csv
from pathlib import Path

from guitarmood import gig
from guitarmood.board import qr  # noqa: F401 - puts the repo's modules on the path
import tabs

rows = []
for song in ("as-i-am", "in-the-name-of-god"):
    for label, view_shift in (("before (saved choice, shift ignored)", None), ("after (fits the rig)", -4)):
        v = gig.song_view(song, 1.0, shift=view_shift)
        ok = sum(tabs.OWNER[n["string"] - 1] + n["fret"] - 4 == n["midi"] for n in v["tab"])
        rows.append({"song": song, "tab": v["source"], "gig": label, "mode": v["mode"], "lanes": len(v["tuning"]),
                     "notes": len(v["tab"]), "right_pitch_at_minus_4_pct": round(100 * ok / len(v["tab"]), 1)})
with open(Path(__file__).with_name("fit.csv"), "w", newline="") as f:
    c = csv.DictWriter(f, rows[0]); c.writeheader(); c.writerows(rows)
print(*rows, sep="\n")
