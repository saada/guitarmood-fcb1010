# /// script
# requires-python = ">=3.10"
# dependencies = ["pyguitarpro==0.11", "numpy"]
# ///
"""D107 on the owner's real records (read only; only derived numbers are written here).

1. The recorded tuning, from the stems' transcriptions (notes.json, basic-pitch D61, made by STUDIO): how
   often each low note sounds. A seven-string in B would show B1 (35); E standard, E2 (40) as its floor;
   C standard (or drop C), C2 (36) and nothing under it. -> records_low.csv
2. A wrong tab: the bench riff aligned against each record's notes. It isn't in these songs, so its
   share of notes found and its per-bar error are what "this tab doesn't match" looks like. -> records_align.csv
3. Planted: the riff played into each record's real notes (D61-like misses and octaves, a known warp) at
   five places in the song, the record's own dense guitar standing in for the stray notes. -> records_align.csv

  uv run experiments/d107/real_records.py [RECORDS_DIR]   (default ~/Projects/shorts/records)
"""

import collections
import csv
import json
import math
import random
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))
import tabs  # noqa: E402
from bench import CONDITIONS, FIX  # noqa: E402

NAMES = "C C# D Eb E F F# G G# A Bb B".split()


def main(records):
    songs = sorted(p.name for p in (records / "stems").iterdir() if (p / "notes.json").is_file())
    low_rows, al_rows = [], []
    tab = tabs.keep(tabs.read(FIX), 1, FIX)
    tl = tabs.timeline(tab)
    for song in songs:
        notes = json.loads((records / "stems" / song / "notes.json").read_text())["notes"]
        count, weight = collections.Counter(), collections.Counter()
        for t, d, m, a in notes:
            count[int(m)] += 1
            weight[int(m)] += d * a
        total = sum(weight[m] for m in range(28, 48)) or 1
        for m in range(28, 48):
            low_rows.append({"song": song, "midi": m, "note": f"{NAMES[m % 12]}{m // 12 - 1}", "notes": count[m],
                             "weighted_share": round(weight[m] / total, 4)})
        # 2: the wrong tab
        al = tabs.align(tab, notes)
        al_rows.append({"song": song, "test": "wrong tab", "start_s": "", "median_ms": "", "p90_ms": "", "max_ms": "",
                        "reported_err_ms": al["error_ms"], "found": al["found"], "notes_in_song": len(notes)})
        # 3: planted at five places, D61-like misses and octaves, a 1.03 tempo and an 80 ms drift
        missed, octave, _, jit, k, amp, _ = CONDITIONS["d61-like"]
        end = max(t for t, *_ in notes)
        for j, start in enumerate([end * f for f in (0.1, 0.3, 0.5, 0.7, 0.85)]):
            rng = random.Random(j)

            def warp(s):
                return start + k * s + amp * math.sin(2 * math.pi * s / 9.0)
            rec = list(notes)
            for a in tabs.attacks(tab, tl):
                if rng.random() >= missed:
                    rec.append([warp(a["ts"]) + rng.gauss(0, jit), 0.2, a["midi"] + (12 if rng.random() < octave else 0), 0.6])
            rec.sort()
            al = tabs.align(tab, rec)
            e = sorted(abs(b["t0"] - warp(x["s0"])) * 1000 for b, x in zip(al["bars"], tl))
            al_rows.append({"song": song, "test": "planted", "start_s": round(start, 1), "median_ms": round(statistics.median(e), 1),
                            "p90_ms": round(e[int(0.9 * (len(e) - 1))], 1), "max_ms": round(e[-1], 1),
                            "reported_err_ms": al["error_ms"], "found": al["found"], "notes_in_song": len(notes)})
    for name, rows in (("records_low.csv", low_rows), ("records_align.csv", al_rows)):
        with open(HERE / name, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    for r in al_rows:
        print(r)


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path.home() / "Projects" / "shorts" / "records")
