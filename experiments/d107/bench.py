# /// script
# requires-python = ">=3.10"
# dependencies = ["pyguitarpro==0.11", "numpy"]
# ///
"""D107 bench: how close tabs.align lays a real tab's bars on the record, and the two ways to play a
record tuned off B E A D G B E.

Alignment (simulated, no audio): the bench riff (make_tab.py: a 2/4 pickup, bars 2-5 repeated, a tempo
change, a 3/4 bar) is "played" by a band whose clock is a known warp of the tab's (a lead-in, its own
tempo, a slow sine drift), and "heard" the way basic-pitch hears a stem (D61: ~78 % precise, ~79 %
found): attacks missed, some an octave out, onset jitter, stray notes. tabs.align gets only those notes
(and, in the +grid runs, a beat grid with its own jitter); its bar starts are compared with the warp's.
Every condition runs 20 seeds (held out from the sweep that chose align's settings). -> align_bars.csv (one row per played bar) and align_summary.csv.

Tuning: the riff's frets re-read in each named tuning (the same shapes, the record's pitches moved),
then fingered both ways; (a) "as recorded" sounds at OWNER + fret + the Section's pitch shift, (b) "mine"
at OWNER + fret. -> tuning.csv: the plan, and how many of the notes sound the same pitch both ways.

Digit size: the fret numbers' pixel size at the layout audit's ten window sizes, before (D61's chips:
max(11, min(Ui.px(13)*sqrt(zoom), gap*0.45))) and after (max(14, round(Ui.stage*0.42*zoom))), from the
QML formulas at zoom 1 (the old gap term, about lane/7, never binds at these sizes). -> digits.csv.

  uv run experiments/d107/bench.py [--sweep]
"""

import csv
import math
import random
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
import tabs  # noqa: E402

FIX = ROOT / "guitarmood" / "tests" / "fixtures" / "d107-riff.gp5"

CONDITIONS = {  # name: (missed, octave, stray per 10 s, jitter s, tempo scale, drift amplitude s, grid?)
    "clean": (0.0, 0.0, 0, 0.003, 1.00, 0.0, False),
    "d61-like": (0.21, 0.10, 6, 0.008, 1.03, 0.08, False),
    "d61-like+grid": (0.21, 0.10, 6, 0.008, 1.03, 0.08, True),
    "hard": (0.40, 0.20, 15, 0.015, 0.95, 0.15, False),
    "hard+grid": (0.40, 0.20, 15, 0.015, 0.95, 0.15, True),
}
SEEDS = range(100, 120)  # held out: align's drift penalty and refine rounds were chosen on seeds 0-11 (sweep.csv)


def heard(tab, cond, seed):
    missed, octave, stray, jit, k, amp, grid = cond
    rng = random.Random(seed)
    lead = rng.uniform(3.0, 12.0)
    period = rng.uniform(6.0, 14.0)
    phase = rng.uniform(0, 2 * math.pi)

    def warp(s):
        return lead + k * s + amp * math.sin(2 * math.pi * s / period + phase) - amp * math.sin(phase)
    tl = tabs.timeline(tab)
    rec = []
    for a in tabs.attacks(tab, tl):
        if rng.random() < missed:
            continue
        rec.append([warp(a["ts"]) + rng.gauss(0, jit), 0.2, a["midi"] + (12 if rng.random() < octave else 0), 0.6])
    end = warp(tl[-1]["s1"])
    rec += [[rng.uniform(lead, end), 0.1, rng.randint(36, 76), 0.3] for _ in range(int(stray * (end - lead) / 10))]
    beats = None
    if grid:  # a beat grid of the band's quarter notes, each 10 ms off at random
        beats = []
        for tb in tl:
            beats += [warp(tabs.tab_seconds(tb, j) + tb["s0"]) + rng.gauss(0, 0.010) for j in range(math.ceil(tb["len"] - 1e-6))]
    return sorted(rec), beats, [warp(t["s0"]) for t in tl]


def bench_align(out_bars, out_sum):
    tab = tabs.keep(tabs.read(FIX), 1, FIX)
    rows, summ = [], []
    for name, cond in CONDITIONS.items():
        errs, reported, found, worst = [], [], [], []
        for seed in SEEDS:
            rec, beats, truth = heard(tab, cond, seed)
            al = tabs.align(tab, rec, beats)
            e = []
            for b, t in zip(al["bars"], truth):
                d = (b["t0"] - t) * 1000
                e.append(abs(d))
                rows.append({"condition": name, "seed": seed, "played_bar": b["p"] + 1, "true_t0": round(t, 4),
                             "found_t0": b["t0"], "error_ms": round(d, 1), "reported_err_ms": b["err_ms"], "found": b["found"]})
                if b["err_ms"] is not None:
                    reported.append((abs(d), b["err_ms"]))
            errs += e
            worst.append(max(e))
            found.append(al["found"] or 0)
        errs.sort()
        r = [x for x, _ in reported]
        rr = [y for _, y in reported]
        mr, mrr = statistics.mean(r), statistics.mean(rr)
        cov = sum((a - mr) * (b - mrr) for a, b in reported)
        corr = cov / math.sqrt(sum((a - mr) ** 2 for a in r) * sum((b - mrr) ** 2 for b in rr) or 1)
        summ.append({"condition": name, "runs": len(SEEDS), "bars": len(errs), "median_ms": round(statistics.median(errs), 1),
                     "p90_ms": round(errs[int(0.9 * (len(errs) - 1))], 1), "max_ms": round(errs[-1], 1),
                     "within_30ms": round(sum(x <= 30 for x in errs) / len(errs), 3),
                     "worst_bar_median_ms": round(statistics.median(worst), 1), "found_median": round(statistics.median(found), 3),
                     "reported_vs_true_r": round(corr, 2)})
    for path, data in ((out_bars, rows), (out_sum, summ)):
        with open(path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(data[0]))
            w.writeheader()
            w.writerows(data)
    return summ


def sweep(out):
    """How align's drift penalty and per-bar refine were chosen: seeds 0-11, d61-like and hard."""
    import itertools
    tab = tabs.keep(tabs.read(FIX), 1, FIX)
    data = {c: [heard(tab, CONDITIONS[c], sd) for sd in range(12)] for c in ("d61-like", "hard")}
    keep = tabs.REFINE
    rows = []
    for drift, ref in itertools.product([0.0, 0.03, 0.06, 0.1, 0.25, 0.5, 1.5], [(0.0, 99, 0), (0.08, 2, 2), (0.08, 2, 4)]):
        tabs.REFINE = ref
        row = {"drift": drift, "refine_window_s": ref[0], "refine_min_notes": ref[1], "refine_rounds": ref[2]}
        for c, runs in data.items():
            e = sorted(abs(b["t0"] - t) * 1000 for rec, beats, truth in runs
                       for b, t in zip(tabs.align(tab, rec, beats, drift=drift)["bars"], truth))
            row |= {f"{c}_median_ms": round(statistics.median(e), 1), f"{c}_p90_ms": round(e[int(0.9 * (len(e) - 1))], 1),
                    f"{c}_max_ms": round(e[-1], 1), f"{c}_within_30ms": round(sum(x <= 30 for x in e) / len(e), 3)}
        rows.append(row)
        print(row, flush=True)
    tabs.REFINE = keep
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def finger(*args):
    import notes  # its fingering, as NOTES uses it (basic-pitch is only imported to transcribe)
    return notes._finger_high_first(*args)


def bench_tuning(out):
    base = tabs.keep(tabs.read(FIX), 1, FIX)
    rows = []
    for name in ("E standard", "Eb standard", "D standard", "C# standard", "C standard", "B standard", "Drop D", "Drop C",
                 "B standard (7)", "A standard (7)"):
        t = tabs.named(name)
        tab = dict(base, tuning=list(t) if len(t) >= 6 else base["tuning"])
        tab["bars"] = [dict(b, beats=[dict(x, notes=[dict(n, midi=t[n["s"] - 1] + n["f"]) for n in x["notes"] if n["s"] <= len(t)])
                                     for x in b["beats"]]) for b in base["bars"]]
        tab["align"] = tabs.align(tab, [], nudge=0.0)
        plan = tabs.as_recorded(t)
        a = tabs.section_score(0, 1e9, tab, mode="recorded", fingering=finger)
        b = tabs.section_score(0, 1e9, tab, mode="mine", fingering=finger)
        sh = a["plan"]["shift"] if a["mode"] == "recorded" else 0
        tuned = list(tabs.OWNER)  # the owner's guitar with the plan's retune (Drop D: string 6 down to D)
        for st, _, to in (a["plan"] or {}).get("retune", []):
            tuned[st - 1] = to
        same = sum(tuned[x["string"] - 1] + x["fret"] + sh == tabs.OWNER[y["string"] - 1] + y["fret"] == x["midi"]
                   for x, y in zip(a["notes"], b["notes"]))
        lowest = min(n["midi"] for n in b["notes"])
        rows.append({"tuning": name, "strings": len(t), "as_recorded_strings": "" if plan is None else
                     f"{1 + plan['offset']}-{len(t) + plan['offset']}", "pitch_shift_st": "" if plan is None else plan["shift"],
                     "retune": "" if plan is None else " ".join(f"s{s}:{tabs.note_name(a_)}->{tabs.note_name(b_)}" for s, a_, b_ in plan["retune"]),
                     "notes": len(a["notes"]), "same_pitch_both_ways": same, "lowest_note": tabs.note_name(lowest),
                     "below_owner_low_B": sum(n["midi"] < tabs.OWNER[-1] for n in b["notes"]),
                     "mine_max_fret": max(n["fret"] for n in b["notes"]), "mine_mode": b["mode"]})
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return rows


SIZES = [(640, 400), (800, 500), (960, 1080), (1024, 640), (1280, 800), (1920, 540), (1440, 900), (1920, 1080),
         (2560, 1440), (3840, 2160)]


def bench_digits(out):
    rows = []
    for w, h in SIZES:
        scale = max(0.9, min(1.6, min(w / 1440, h / 900)))
        old = max(11, round(13 * scale))
        stage = round(max(28, min(96, h * 0.075, w * 0.05)))
        new = max(14, round(stage * 0.42))
        rows.append({"window": f"{w}x{h}", "ui_scale": round(scale, 3), "ui_stage": stage, "before_px": old, "after_px": new,
                     "ratio": round(new / old, 2)})
    with open(out, "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0]))
        wr.writeheader()
        wr.writerows(rows)
    return rows


if __name__ == "__main__":
    if "--sweep" in sys.argv:
        sweep(HERE / "sweep.csv")
    for r in bench_align(HERE / "align_bars.csv", HERE / "align_summary.csv"):
        print(r)
    for r in bench_tuning(HERE / "tuning.csv"):
        print(r)
    for r in bench_digits(HERE / "digits.csv"):
        print(r)
