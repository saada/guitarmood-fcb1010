"""D111 readability: the mini-games' type against the foot strip's, from the layout audit's probe dumps (audit/probe.py:
every visible Text with its font px and scene rect).

Per render of the round fixtures (games-hunt, games-pocket, games-shapes): the target's px (objectName gameTarget),
the HUD values' smallest and largest (gameHud), and the foot strip's height and its switch labels' largest px (the
UiStageText inside footStrip) and its smallest text. Per render of the hub (games): the cards' name, rule, BEST and
smallest text px (cardName, cardRule, cardBest, card*), and the smallest text anywhere in the cards.

  uv run --project guitarmood python experiments/d111/measure.py /tmp/d111-audit TAG >> experiments/d111/readability.csv
(the header only when the file is new)."""

import csv
import json
import sys
from pathlib import Path

KEYS = ["tag", "panel", "size", "foot_h", "foot_label_px_max", "foot_text_px_min", "target_px", "target_over_foot",
        "hud_px_min", "hud_px_max", "card_name_px", "card_rule_px", "card_best_px", "card_text_px_min", "card_h"]


def descendants(items, root):
    kids = {}
    for it in items:
        kids.setdefault(it.get("parent"), []).append(it)
    out, todo = [], [root["i"]]
    while todo:
        k = todo.pop()
        for c in kids.get(k, []):
            out.append(c)
            todo.append(c["i"])
    return out


def on_screen(it, W, H):
    x, y, w, h = it["rect"]
    return w > 0 and h > 0 and x >= -1 and y >= -1 and x + w <= W + 1 and y + h <= H + 1 and it.get("opacity", 1) > 0


def main(argv):
    out_dir = Path(argv[0]) / "renders"
    tag = argv[1] if len(argv) > 1 else ""
    header = "--header" in argv
    w = csv.DictWriter(sys.stdout, KEYS)
    if header:
        w.writeheader()
    for path in sorted(out_dir.glob("games*.json")):
        panel, _, size = path.stem.partition("@")
        if panel not in ("games", "games-hunt", "games-pocket", "games-shapes"):
            continue
        dump = json.loads(path.read_text())
        W, H = dump["window"]
        items = dump["items"]
        texts = [it for it in items if it.get("kind") == "text" and it.get("text", "").strip() and on_screen(it, W, H)]
        row = {"tag": tag, "panel": panel, "size": size}
        foot = next((it for it in items if it.get("name") == "footStrip" and on_screen(it, W, H)), None)
        if foot is not None:
            inside = {d["i"] for d in descendants(items, foot)}
            ft = [t for t in texts if t["i"] in inside]
            row["foot_h"] = round(foot["rect"][3])
            row["foot_label_px_max"] = max((t["px"] for t in ft if t["type"].startswith("UiStageText")), default="")
            row["foot_text_px_min"] = min((t["px"] for t in ft), default="")
        named = {}
        for t in texts:
            named.setdefault(t.get("name"), []).append(t["px"])
        if "gameTarget" in named:
            row["target_px"] = max(named["gameTarget"])
            if row.get("foot_label_px_max"):
                row["target_over_foot"] = round(row["target_px"] / row["foot_label_px_max"], 2)
        if "gameHud" in named:
            row["hud_px_min"], row["hud_px_max"] = min(named["gameHud"]), max(named["gameHud"])
        if panel == "games":
            cards = [it for it in items if it.get("type", "").startswith("MiniGameCard") and on_screen(it, W, H)]
            inside = {d["i"] for c in cards for d in descendants(items, c)}
            ct = [t for t in texts if t["i"] in inside]
            for k, n in (("card_name_px", "cardName"), ("card_rule_px", "cardRule"), ("card_best_px", "cardBest")):
                v = [t["px"] for t in ct if t.get("name") == n]
                row[k] = min(v) if v else ""
            row["card_text_px_min"] = min((t["px"] for t in ct), default="")
            row["card_h"] = round(max((c["rect"][3] for c in cards), default=0))
        w.writerow(row)


if __name__ == "__main__":
    main(sys.argv[1:])
