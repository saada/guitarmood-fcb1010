"""D99: read two layout-audit runs (before = HEAD's GuitarMood, after = this branch) and measure, per window
size, what a guitarist 2 m away can read mid-song:

  glance.csv  size, view, value, before_px, after_px   the rendered font size of each mid-song value
              (0 = not on screen); views: board (PLAY), learn (the pedal in bank 9), panel (LEARN/SHORTS panel)
  states.csv  size, view, before, after                 how many of SW6-10's on/off states are on screen
              (inside the window and not cut by a clipping parent such as the pedalboard's sideways scroll)

  uv run --project guitarmood python experiments/d99/measure.py /tmp/c-before /tmp/c-after experiments/d99

The runs: guitarmood/tools/layout_audit.py board learn shorts [--src HEAD's guitarmood/src] --out DIR, on the
audit fixture (audit/fixtures.py: SIMULATED data, no rig; "learn" replays fcb-live.log's head and then
fcb-learn.log's bank-9 presses through the router's Translator).
"""

import csv
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "guitarmood/src"))
from guitarmood.audit import lint, run  # noqa: E402

SIZES = [f"{w}x{h}" for w, h in run.SIZES] + ["1920x1080@2x"]


def load(root, panel, size):
    p = Path(root) / "renders" / f"{panel}@{size}.json"
    return json.loads(p.read_text()) if p.exists() else None


def visible(tree, it):
    """Wholly inside the window and not cut by a clipping ancestor (a scrolled-away pedal is not visible)."""
    r = it.get("ink") or it["rect"]
    if not lint.inside(r, tree.win, tol=2):
        return False
    for a in tree.ancestors(it):
        if a.get("clip") and not lint.inside(r, a["rect"], tol=2):
            return False
    return it.get("opacity", 1) > 0.05


def covered(tree):
    """The items under the topmost full-window panel are hidden (lint's rule): ids drawn before it."""
    covers = [it for it in tree.items if it["kind"] == "rect" and it.get("fill", 0) >= 0.85
              and lint.inside(tree.win, it["rect"], tol=2)]
    if not covers:
        return set()
    top = max(covers, key=lambda it: it["i"])
    return {it["i"] for it in tree.items if it["i"] < top["i"] and not tree.is_ancestor(top, it)}


def texts(dump):
    tree = lint.Tree(dump)
    hidden = covered(tree)
    return tree, [it for it in tree.items if it["kind"] == "text" and it.get("text") and it["i"] not in hidden
                  and visible(tree, it)]


def px_of(ts, pred):
    found = [t["px"] for t in ts if pred(t["text"])]
    return max(found) if found else 0


def toggle_states(tree, ts):
    """SW6-10 whose state shows: an 'SWn' silkscreen on screen (a pedal's badge before, a foot-strip cell after),
    or the tiny board's chip ("7 Chorus", lit or not) before D99."""
    sws = {t["text"][2:] for t in ts if re.fullmatch(r"SW(6|7|8|9|10)", t["text"])}
    sws |= {m.group(1) for t in ts if (m := re.match(r"^(6|7|8|9|10) [A-Z]", t["text"]))}
    return len(sws)


def toggle_label_px(tree, ts, dump):
    """The size of SW6-10's job words: a foot-strip cell's biggest text, else the badge itself."""
    best = {}
    for t in ts:
        if not re.fullmatch(r"SW(6|7|8|9|10)", t["text"]):
            continue
        cell = tree.by.get(t["parent"])
        sibs = [x for x in ts if x["parent"] == t["parent"] and x is not t]
        px = max([x["px"] for x in sibs if "FootCell" in (cell or {}).get("type", "")] + [t["px"]])
        best[t["text"]] = max(best.get(t["text"], 0), px)  # each switch once, where it reads biggest
    return sorted(best.values())


def main(before, after, out):
    out = Path(out)
    glance, states = [], []
    for size in SIZES:
        row = {}
        for tag, root in (("before", before), ("after", after)):
            for view, panel in (("board", "board"), ("learn", "learn"), ("panel", "shorts")):
                d = load(root, panel, size)
                if d is None:
                    continue
                tree, ts = texts(d)
                row[(tag, view, "sound name")] = px_of(ts, lambda s: s == "Eruption")
                row[(tag, view, "speed %")] = px_of(ts, lambda s: s == "85 %")
                row[(tag, view, "last score")] = px_of(ts, lambda s: s == "94")
                row[(tag, view, "clean x/3")] = px_of(ts, lambda s: bool(re.search(r"\b\d/3\b", s)))  # its own value, or a line
                labels = toggle_label_px(tree, ts, d)
                row[(tag, view, "SW6-10 words (min)")] = labels[0] if labels else 0
                row[(tag, view, "SW6-10 words (median)")] = labels[len(labels) // 2] if labels else 0
                if view != "panel":
                    row[(tag, view, "states")] = toggle_states(tree, ts)
        for view in ("board", "learn", "panel"):
            for value in ("sound name", "speed %", "last score", "clean x/3", "SW6-10 words (min)", "SW6-10 words (median)"):
                if ("before", view, value) in row or ("after", view, value) in row:
                    glance.append({"size": size, "view": view, "value": value,
                                   "before_px": row.get(("before", view, value), ""), "after_px": row.get(("after", view, value), "")})
            if view != "panel":
                states.append({"size": size, "view": view, "before": row.get(("before", view, "states"), ""),
                               "after": row.get(("after", view, "states"), "")})
    with open(out / "glance.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, ["size", "view", "value", "before_px", "after_px"])
        w.writeheader()
        w.writerows(glance)
    with open(out / "states.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, ["size", "view", "before", "after"])
        w.writeheader()
        w.writerows(states)
    return glance, states


if __name__ == "__main__":
    g, s = main(*sys.argv[1:4])
    for r in g:
        print(r)
    for r in s:
        print(r)
