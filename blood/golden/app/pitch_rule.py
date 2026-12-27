"""Only the owner's own pitch controls move the pitch shift (AGENTS.md, D124 and D138): one place in the sources may tell the rig another
pitch, one writes the sheet, and one call leads to both. No Section, song or preset does.

    python3 golden/app/pitch_rule.py     (from anywhere)
"""

import re
import sys
from pathlib import Path

BLOOD = Path(__file__).resolve().parents[2]
LOOK = {"asks": r'\.Router\("pitch ', "sends": r"send_sysex\(.*0x7D", "others": r"work\.Retune\b|retune\.sysex\(", "star": r"retune\.star_text\(", "verb": r'"tuning", \[',
        "set": r"\.pitch\.set\(", "by hand": r'"F0", *"7D"(?!, *"02")'}  # 02 is a Take's "still here"
MAY = {"asks": ["app/pitch.blood"], "sends": ["router/alsa/seq.blood"], "star": ["rigwork/tuning.blood"], "verb": ["app/pitch.blood"], "set": ["app/screen.blood"],
       "by hand": ["applogic/retune.blood"]}
where = {}
for f in sorted(BLOOD.rglob("*.blood")):
    rel = str(f.relative_to(BLOOD))
    if rel.startswith(("vendor/", "golden/")) or "test" in f.name or "/golden" in rel or "golden.blood" in rel or "/bench/" in rel:
        continue
    for line in f.read_text().splitlines():
        for name, look in LOOK.items():
            if re.search(look, line.split("//")[0]):
                where.setdefault(name, []).append(rel)
if where != MAY:
    print("something else may move the pitch shift:", {k: v for k, v in where.items() if v != MAY.get(k)}, "or these no longer do:", [k for k in MAY if k not in where])
print(f"who may move the pitch shift: {len(MAY)} checks, {sum(where.get(k) != MAY.get(k) for k in where.keys() | MAY.keys())} wrong")
sys.exit(where != MAY)
