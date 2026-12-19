"""D96's tables from the layout audit's summaries: hard findings per panel per size, before and after.

  python3 experiments/d96/tables.py experiments/d96/before-sizes.csv experiments/d96/after-sizes.csv
"""

import csv
import sys

SIZES = ["640x400", "800x500", "960x1080", "1024x640", "1280x800", "1920x540", "1440x900", "1920x1080", "2560x1440",
         "1920x1080@2x"]
PANELS = ["board", "notes", "vibe", "search", "search-query", "tuner", "fcb", "guitars", "phone"]


def load(path):
    out = {}
    for r in csv.DictReader(open(path)):
        out.setdefault(r["panel"], {})[r["size"]] = (int(r["hard"]), int(r["soft"]))
    return out


def main(before, after):
    b, a = load(before), load(after)
    print("| panel | " + " | ".join(SIZES) + " | hard | soft |")
    print("|---" * (len(SIZES) + 3) + "|")
    for p in PANELS:
        for tag, d in (("before", b), ("after", a)):
            if p not in d:
                continue
            row = [str(d[p].get(s, ("–", "–"))[0]) for s in SIZES]
            hard = sum(v[0] for v in d[p].values())
            soft = sum(v[1] for v in d[p].values())
            print(f"| {p} {tag} | " + " | ".join(row) + f" | {hard} | {soft} |")


if __name__ == "__main__":
    main(*sys.argv[1:3])
