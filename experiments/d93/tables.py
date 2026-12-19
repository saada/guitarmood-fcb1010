"""D93: the layout audit's runs, as the notebook's CSVs and tables.

  python3 experiments/d93/tables.py BASELINE_OUT AFTER_OUT [MIGRATED_OUT]

BASELINE_OUT / AFTER_OUT / MIGRATED_OUT are tools/layout_audit.py --out folders (findings.csv,
summary.csv); the migrated panels' rows in AFTER_OUT are replaced by MIGRATED_OUT's (a later run).
Writes experiments/d93/{baseline,after}-summary.csv, baseline-rules.csv, board-split.csv and prints
the markdown tables.
"""

import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
SIZES = ["640x400", "800x500", "960x1080", "1024x640", "1280x800", "1920x540", "1440x900", "1920x1080", "2560x1440",
         "1920x1080@2x"]
MIGRATED = {"board", "history", "setlist"}


def read(path):
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def write(name, rows, fields):
    with open(HERE / name, "w", newline="") as fh:
        w = csv.DictWriter(fh, fields)
        w.writeheader()
        w.writerows(rows)


def merged(after, migrated, kind):
    rows = read(Path(after) / kind)
    if migrated:
        rows = [r for r in rows if r["panel"] not in MIGRATED] + read(Path(migrated) / kind)
    return rows


def main(base, after, migrated=None):
    b_sum, a_sum = read(Path(base) / "summary.csv"), merged(after, migrated, "summary.csv")
    b_find, a_find = read(Path(base) / "findings.csv"), merged(after, migrated, "findings.csv")
    fields = ["panel", "size", "hard", "soft", "info", "score"]
    write("baseline-summary.csv", b_sum, fields)
    write("after-summary.csv", a_sum, fields)

    rules = defaultdict(Counter)
    for f in b_find:
        if f["severity"] != "info":
            rules[f["panel"]][f["rule"] + ("" if f["severity"] == "hard" else "~soft")] += 1
    names = sorted({k for c in rules.values() for k in c})
    write("baseline-rules.csv", [{"panel": p, **{k: rules[p].get(k, 0) for k in names}} for p in sorted(rules)], ["panel", *names])

    split = []
    for label, rows in (("before", b_find), ("after", a_find)):
        for size in SIZES:
            fs = [f for f in rows if f["panel"] == "board" and f["size"] == size and f["severity"] == "hard"]
            pb = [f for f in fs if "Pedalboard" in f["within"].split("<")]
            split.append({"run": label, "size": size, "hard": len(fs), "pedalboard": len(pb), "rest": len(fs) - len(pb)})
    write("board-split.csv", split, ["run", "size", "hard", "pedalboard", "rest"])

    def table(sums, title):
        by = defaultdict(dict)
        for r in sums:
            by[r["panel"]][r["size"]] = r
        print(f"\n{title}\n")
        print("| panel | " + " | ".join(SIZES) + " | hard | soft | score |")
        print("|---" * (len(SIZES) + 4) + "|")
        for p in sorted(by, key=lambda p: -sum(int(r["hard"]) for r in by[p].values())):
            cells = [by[p].get(s, {}).get("hard", "–") for s in SIZES]
            hard = sum(int(r["hard"]) for r in by[p].values())
            soft = sum(int(r["soft"]) for r in by[p].values())
            score = sum(float(r["score"]) for r in by[p].values()) / len(by[p])
            print(f"| {p} | " + " | ".join(cells) + f" | {hard} | {soft} | {score:.0f} |")

    table(b_sum, "Baseline: hard findings per panel per size")
    table([r for r in a_sum if r["panel"] in MIGRATED], "After: the migrated panels")
    print("\nBoard, hard findings in and outside the Pedalboard\n")
    print("| run | " + " | ".join(SIZES) + " |")
    print("|---" * (len(SIZES) + 1) + "|")
    for label in ("before", "after"):
        rows = [r for r in split if r["run"] == label]
        print(f"| {label} | " + " | ".join(f"{r['rest']} + {r['pedalboard']}" for r in rows) + " |")


if __name__ == "__main__":
    main(*sys.argv[1:])
