# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa>=0.10", "numpy", "soundfile"]
# ///
"""D68: the saved Sections' markers against the whole song's grid (studio_analysis.song_grid), what
STUDIO's snap does to them, and what snapping to the kick's bar lines would have done instead.
Read-only on the Sections (~/Music/fcb-rig/shorts/sections/*.json).

  uv run --script experiments/d68/snap_check.py   -> markers.csv, phase.csv, song_grid.csv beside it
  XDG_CACHE_HOME=$(mktemp -d) uv run --script experiments/d68/snap_check.py --cold   (a first run's cost)
"""

import csv
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
import numpy as np  # noqa: E402

import studio_analysis as sa  # noqa: E402

SECTIONS = Path.home() / "Music/fcb-rig/shorts/sections"
PHASE_MS = 30  # two bar-1 estimates agree when they're this close


def snap_to_bar(t, bar_lines, beat):
    """The rule first planned (not shipped): onto the nearest bar 1 the kick picks, if its beat is steady,
    within a quarter bar (one beat, at most 0.6 s)."""
    if not bar_lines:
        return t
    x = min(bar_lines, key=lambda b: abs(b - t))
    return x if abs(x - t) <= min(0.6, beat) else t


def kick_bars(song):
    """Every bar 1 the kick picks (song_grid's bar_starts before its filter), on the Record's timeline."""
    f = sa.features(song)
    on = sa._onsets(song, f["beats"][0] - 0.2, f["beats"][-1] + 0.4)
    beats, _ = sa._snap_beats(f["beats"].astype(float), on)
    starts, _ = sa.bar_starts(sa._kick_at(beats, on))
    return beats[starts] - on["shift"]


def write(name, rows):
    with open(HERE / name, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main():
    secs = [json.loads(f.read_text()) | {"id": f.stem} for f in sorted(SECTIONS.glob("*.json"))]
    songs = sorted({Path(s["record"]).stem for s in secs})
    grids, kicks = {}, {}
    for song in songs:
        t0 = time.monotonic()
        sa.features(song)
        t1 = time.monotonic()
        grids[song] = sa.song_grid(song)
        kicks[song] = kick_bars(song)
        t2 = time.monotonic()
        g = grids[song]
        print(f"{song}: features {t1 - t0:.1f} s, song grid {t2 - t1:.1f} s; {len(g['beats'])} beats of {g['beat']:.3f} s, "
              f"{100 * g['steady_share']:.0f} % steady; {len(g['bars'])} bar lines drawn; "
              f"{len(json.dumps(g)) / 1024:.0f} KiB")
    if "--cold" in sys.argv:
        return
    write("song_grid.csv", [{"song": song, "beat": i + 1, "t": t, "steady": int(ok), "bar_line": int(t in set(g["bars"]))}
                            for song, g in grids.items() for i, (t, ok) in enumerate(g["beats"])])
    rows, phase = [], []
    for s in secs:
        song = Path(s["record"]).stem
        g = grids[song]
        times = np.array([b[0] for b in g["beats"]])
        for which in ("cue", "first_note", "end"):
            t = float(s.get(which, s["cue"]))
            k = int(np.argmin(np.abs(times - t)))
            kb = kicks[song]
            steady_bars = [b for b in kb if g["beats"][int(np.argmin(np.abs(times - b)))][1]]
            bar_t = snap_to_bar(t, steady_bars, g["beat"])
            near_bar = float(kb[np.argmin(np.abs(kb - t))])
            snapped = sa.snap_to_beat(t, g["beats"])
            rows.append({"section": s["id"], "marker": which, "t": t, "nearest_beat": k + 1, "beat_t": times[k],
                         "beat_offset_ms": round(1000 * (t - times[k]), 1), "beat_steady": int(g["beats"][k][1]),
                         "snap_t": round(snapped, 4), "snap_moved_ms": round(1000 * (snapped - t), 1),
                         "kick_bar_offset_ms": round(1000 * (t - near_bar), 1),
                         "bar_snap_moved_ms": round(1000 * (bar_t - t), 1)})
        # bar 1 inside the Section: Practice's per-Section grid (D60) against the kick's song-wide pick
        pg = sa.grid(song, s["cue"], s["end"])
        kb = kicks[song]
        for d in pg["downbeats"]:
            if s.get("first_note", s["cue"]) - 0.05 <= d <= s["end"]:
                off = float(kb[np.argmin(np.abs(kb - d))] - d)
                phase.append({"section": s["id"], "section_grid_steady": int(pg["steady"]), "downbeat": d,
                              "song_wide_offset_ms": round(1000 * off, 1),
                              "offset_beats": round(off / g["beat"], 2), "agree": int(abs(off) <= PHASE_MS / 1000)})
    write("markers.csv", rows)
    write("phase.csv", phase)
    print("\nsection          marker          t  beat off(ms) steady  snap(ms)  kick bar(ms)  bar snap(ms)")
    for r in rows:
        print(f"{r['section']:16s} {r['marker']:10s} {r['t']:8.2f} {r['beat_offset_ms']:13.1f} {r['beat_steady']:6d}"
              f" {r['snap_moved_ms']:9.1f} {r['kick_bar_offset_ms']:13.1f} {r['bar_snap_moved_ms']:13.1f}")
    print(f"\nbar 1: per-Section grid vs the song-wide kick (agree = within {PHASE_MS} ms)")
    for sid in sorted({p["section"] for p in phase}):
        p = [x for x in phase if x["section"] == sid]
        beats_off = np.round([x["offset_beats"] for x in p]).astype(int)
        print(f"  {sid:16s} {len(p):3d} bars, agree {np.mean([x['agree'] for x in p]):.0%}; "
              f"off by (beats): {dict(zip(*np.unique(beats_off, return_counts=True)))}")
    allp = [x["agree"] for x in phase]
    print(f"  all: {len(allp)} bars, agree {np.mean(allp):.0%}")
    print("\nsteady beats inside each Section (first note to end)")
    for s in secs:
        g = grids[Path(s["record"]).stem]
        inside = [ok for t, ok in g["beats"] if s.get("first_note", s["cue"]) <= t <= s["end"]]
        print(f"  {s['id']:16s} {len(inside):4d} beats, {np.mean(inside) if inside else 0:.0%} steady")


if __name__ == "__main__":
    main()
