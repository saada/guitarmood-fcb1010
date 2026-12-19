"""D95: the studio and tracking panels before and after their migration, as the notebook's CSVs and tables.

  uv run --project guitarmood python experiments/d95/tables.py BEFORE_OUT AFTER_OUT

BEFORE_OUT / AFTER_OUT are tools/layout_audit.py --out folders (findings.csv, summary.csv, renders/) for
studio pipeline progress getstarted drops cameras. Writes experiments/d95/{before,after}-summary.csv,
rules.csv (findings by rule, before and after) and type.csv (the smallest and median text in px per panel
and size, from the renders: what's on top only, as the audit judges it), and prints the markdown tables.
"""

import csv
import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

from guitarmood.audit import lint

HERE = Path(__file__).resolve().parent
SIZES = ["640x400", "800x500", "960x1080", "1024x640", "1280x800", "1920x540", "1440x900", "1920x1080", "2560x1440",
         "1920x1080@2x"]
PANELS = ["studio", "pipeline", "progress", "drops", "cameras", "getstarted"]


def read(path):
    with open(path, newline="") as fh:
        return [r for r in csv.DictReader(fh) if r["panel"] in PANELS]


def write(name, rows, fields):
    with open(HERE / name, "w", newline="") as fh:
        w = csv.DictWriter(fh, fields)
        w.writeheader()
        w.writerows(rows)


def type_sizes(out):
    """{(panel, size): (min px, median px)} of the visible texts on the top layer."""
    res = {}
    for p in sorted((Path(out) / "renders").glob("*.json")):
        panel, _, size = p.stem.partition("@")
        if panel not in PANELS:
            continue
        dump = json.loads(p.read_text())
        tree = lint.Tree(dump)
        layer, _ = lint.active_layer(tree)
        px = [it["px"] for it in layer if it["kind"] == "text" and lint.is_subject(it) and it.get("px")]
        if px:
            res[(panel, size)] = (min(px), statistics.median(px))
    return res


def main(before, after):
    b, a = read(Path(before) / "summary.csv"), read(Path(after) / "summary.csv")
    fields = ["panel", "size", "hard", "soft", "info", "score"]
    write("before-summary.csv", b, fields)
    write("after-summary.csv", a, fields)

    rules = []
    for label, out in (("before", before), ("after", after)):
        c = defaultdict(Counter)
        for f in read(Path(out) / "findings.csv"):
            if f["severity"] != "info":
                c[f["panel"]][f["rule"] + ("" if f["severity"] == "hard" else "~soft")] += 1
        rules += [{"run": label, "panel": p, "rule": k, "n": n} for p in PANELS for k, n in sorted(c[p].items())]
    write("rules.csv", rules, ["run", "panel", "rule", "n"])

    tb, ta = type_sizes(before), type_sizes(after)
    write("type.csv", [{"run": label, "panel": p, "size": s, "min_px": t[(p, s)][0], "median_px": t[(p, s)][1]}
                       for label, t in (("before", tb), ("after", ta)) for p in PANELS for s in SIZES if (p, s) in t],
          ["run", "panel", "size", "min_px", "median_px"])

    by = {label: {(r["panel"], r["size"]): r for r in rows} for label, rows in (("before", b), ("after", a))}
    print("\nHard findings per size, before → after\n")
    print("| panel | " + " | ".join(SIZES) + " | hard | soft | score |")
    print("|---" * (len(SIZES) + 4) + "|")
    for p in PANELS:
        cells = [f"{by['before'].get((p, s), {}).get('hard', '–')} → {by['after'].get((p, s), {}).get('hard', '–')}" for s in SIZES]
        def total(run, key):
            return sum(int(r[key]) for (q, _), r in by[run].items() if q == p)
        sc = {k: sum(float(r["score"]) for (q, _), r in by[k].items() if q == p) / len(SIZES) for k in by}
        print(f"| {p} | " + " | ".join(cells) + f" | {total('before', 'hard')} → {total('after', 'hard')} | {total('before', 'soft')} → {total('after', 'soft')}"
              f" | {sc['before']:.0f} → {sc['after']:.0f} |")

    print("\nSmallest / median text on screen, px, before → after\n")
    show = ["640x400", "960x1080", "1920x540", "1440x900", "2560x1440"]
    print("| panel | " + " | ".join(show) + " |")
    print("|---" * (len(show) + 1) + "|")
    for p in PANELS:
        def f(t, s):
            return f"{t[(p, s)][0]:g} / {t[(p, s)][1]:g}" if (p, s) in t else "–"
        print(f"| {p} | " + " | ".join(f"{f(tb, s)} → {f(ta, s)}" for s in show) + " |")


if __name__ == "__main__":
    main(*sys.argv[1:])
