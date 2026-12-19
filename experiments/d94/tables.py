"""D94: the practice and filming panels before and after their move onto the responsive primitives.

  python3 experiments/d94/tables.py BEFORE_OUT AFTER_OUT

BEFORE_OUT / AFTER_OUT are guitarmood/tools/layout_audit.py --out folders (findings.csv, summary.csv,
renders/*.json) for the panels below. Writes experiments/d94/{before,after}-summary.csv, before-rules.csv
and text-sizes.csv (the smallest and median text, in logical px, of what's on top), and prints the
markdown tables.
"""

import csv
import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
SIZES = ["640x400", "800x500", "960x1080", "1024x640", "1280x800", "1920x540", "1440x900", "1920x1080", "2560x1440",
         "1920x1080@2x"]
PANELS = ["shorts", "plan", "phone", "takes", "short", "short-confirm", "film"]


def read(path):
    with open(path, newline="") as fh:
        return [r for r in csv.DictReader(fh) if r["panel"] in PANELS]


def write(name, rows, fields):
    with open(HERE / name, "w", newline="") as fh:
        w = csv.DictWriter(fh, fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def text_sizes(out):
    """panel -> (smallest, median) px of the texts on top, over every size (lint's own layer)."""
    sys.path.insert(0, str(HERE.parents[1] / "guitarmood/src"))
    from guitarmood.audit import lint
    sizes = defaultdict(list)
    for p in sorted((Path(out) / "renders").glob("*.json")):
        panel = p.stem.partition("@")[0]
        if panel not in PANELS:
            continue
        tree = lint.Tree(json.loads(p.read_text()))
        layer, _ = lint.active_layer(tree)
        sizes[panel] += [it["px"] for it in layer if it["kind"] == "text" and it.get("text") and it.get("px")]
    return {k: (min(v), statistics.median(v)) for k, v in sizes.items()}


def main(before, after):
    b_sum, a_sum = read(Path(before) / "summary.csv"), read(Path(after) / "summary.csv")
    fields = ["panel", "size", "hard", "soft", "info", "score"]
    write("before-summary.csv", b_sum, fields)
    write("after-summary.csv", a_sum, fields)
    rules = defaultdict(Counter)
    for f in read(Path(before) / "findings.csv"):
        if f["severity"] != "info":
            rules[f["panel"]][f["rule"] + ("" if f["severity"] == "hard" else "~soft")] += 1
    names = sorted({k for c in rules.values() for k in c})
    write("before-rules.csv", [{"panel": p, **{k: rules[p].get(k, 0) for k in names}} for p in PANELS], ["panel", *names])
    tb, ta = text_sizes(before), text_sizes(after)
    write("text-sizes.csv", [{"panel": p, "before_min": tb[p][0], "before_median": tb[p][1], "after_min": ta[p][0],
                              "after_median": ta[p][1]} for p in PANELS],
          ["panel", "before_min", "before_median", "after_min", "after_median"])

    def table(rows, what):
        by = {(r["panel"], r["size"]): r for r in rows}
        print(f"\n{what}: hard (soft) findings per size\n")
        print("| panel | " + " | ".join(SIZES) + " | hard | soft | score |")
        print("|---" * (len(SIZES) + 4) + "|")
        for p in PANELS:
            cells = [f"{by[(p, s)]['hard']} ({by[(p, s)]['soft']})" if (p, s) in by else "–" for s in SIZES]
            hard = sum(int(by[(p, s)]["hard"]) for s in SIZES if (p, s) in by)
            soft = sum(int(by[(p, s)]["soft"]) for s in SIZES if (p, s) in by)
            score = sum(float(by[(p, s)]["score"]) for s in SIZES if (p, s) in by) / max(1, sum((p, s) in by for s in SIZES))
            print(f"| {p} | " + " | ".join(cells) + f" | {hard} | {soft} | {score:.0f} |")
    table(b_sum, "Before")
    table(a_sum, "After")
    print("\n| panel | smallest text before | median before | smallest after | median after |\n|---|---|---|---|---|")
    for p in PANELS:
        print(f"| {p} | {tb[p][0]:g} | {tb[p][1]:g} | {ta[p][0]:g} | {ta[p][1]:g} |")


if __name__ == "__main__":
    main(*sys.argv[1:3])
