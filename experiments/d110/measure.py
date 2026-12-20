"""D110 follow-up: how big GIG reads, from the layout audit's probe dumps (D106's measure.py method).

Each render's JSON (audit/probe.py) holds every visible Text with its font pixel size and scene rect. Per size:
- gig-run: the fret digits on the gems on screen (median, max; how many), SCORE, ×N, LAST NOTE, STREAK, and the
  foot strip's biggest SW1-5 label (SCORE should be at least that)
- gig: the song cards' titles, the chosen level's stars and best, the L1-L5 cells, and the mini-games cards shown

  uv run --project guitarmood experiments/d110/measure.py AUDIT_OUT TAG >> experiments/d110/readability.csv
  (AUDIT_OUT: an audit --out with gig / gig-run renders; TAG: before | after; --header writes the header first)
"""

import csv
import statistics
import sys
from pathlib import Path
import json

KEYS = ["tag", "panel", "size", "gems", "fret_px_median", "fret_px_max", "score_px", "mult_px", "last_note_px", "streak_px",
        "foot_label_px", "card_title_px", "card_stars_px", "card_best_px", "level_cell_px", "minigame_cards"]
RUN = {"gigScore": "score_px", "gigMult": "mult_px", "callout": "last_note_px", "streak": "streak_px"}
CARD = {"gigCardTitle": "card_title_px", "gigCardStars": "card_stars_px", "gigCardBest": "card_best_px", "cardName": "minigame_cards"}


def on_screen(rec, w, h):
    x, y, rw, rh = rec["rect"]
    return rw > 0 and x >= -1 and y >= -1 and x + rw <= w + 1 and y + rh <= h + 1


def row_for(path, tag):
    panel, _, size = path.stem.partition("@")
    dump = json.loads(path.read_text())
    W, H = dump["window"]
    row = {"tag": tag, "panel": panel, "size": size}
    frets, foot, cells, titles, games = [], [], [], [], 0
    for it in dump["items"]:
        if it.get("kind") != "text" or not it.get("text") or not on_screen(it, W, H):
            continue
        name, px, text = it.get("name") or "", it["px"], it["text"]
        y = it["rect"][1]
        if name == "gemFret":
            frets.append(px)
        elif name in RUN:
            row[RUN[name]] = max(row.get(RUN[name], 0), px)
        elif name == "cardName":
            games += 1
        elif name in CARD:
            row[CARD[name]] = max(row.get(CARD[name], 0), px)
        elif panel == "gig" and name != "gigSongTitle" and text in ("Eruption", "Hysteria", "Pull Me Under"):
            row["card_title_px"] = max(row.get("card_title_px", 0), px)  # the fixture's songs: the cards before objectNames
        elif text in ("L1", "L2", "L3", "L4", "L5") or text.startswith(("L1 ", "L2 ", "L3 ", "L4 ", "L5 ")):
            cells.append(px)
        elif y > H * 0.82 and text in ("PAUSE", "RESTART", "QUIT", "GIG", "EASIER", "HARDER", "NEXT SONG"):
            foot.append(px)
    if frets:
        row.update(gems=len(frets), fret_px_median=round(statistics.median(frets)), fret_px_max=max(frets))
    if foot:
        row["foot_label_px"] = max(foot)
    if cells:
        row["level_cell_px"] = min(cells)
    if panel == "gig":
        row["minigame_cards"] = games
    return row


def main(argv):
    header = "--header" in argv
    argv = [a for a in argv if a != "--header"]
    out, tag = Path(argv[0]) / "renders", argv[1] if len(argv) > 1 else ""
    w = csv.DictWriter(sys.stdout, KEYS)
    if header:
        w.writeheader()
    for path in sorted(out.glob("gig*.json")):
        if path.stem.partition("@")[0] in ("gig", "gig-run"):
            w.writerow(row_for(path, tag))


if __name__ == "__main__":
    main(sys.argv[1:])
