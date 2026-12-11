"""D73: the hypotheses, from the CSVs only (hits.csv, pyin.csv). Prints the tables the notebook quotes and
writes confusion.csv (expected x read pitch class, owner's hits) and intervals.csv.

  python3 experiments/d73/analyze.py
"""
import collections
import csv
import random
import statistics as st
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAMES = "C C# D D# E F F# G G# A A# B".split()


def pc(x):
    return None if x in ("", None) else int(round(float(x))) % 12


def load():
    rows = list(csv.DictReader(open(HERE / "pyin.csv")))
    stem = [r for r in csv.DictReader(open(HERE / "hits.csv")) if r["pass"] == "stem-self"]
    return rows, stem


def h1_tuning(rows, stem):
    print("== H1 tuning / reference offset")
    for name, g in (("owner", rows), ("stem as DI", stem)):
        iv = collections.Counter((int(r["played_midi"]) - int(r["midi"])) % 12 for r in g)
        n = len(g)
        print(f"  {name}: (read - expected) mod 12 over {n} hits:",
              " ".join(f"{k}:{iv[k] / n:.3f}" for k in range(12)))
    di = [(float(r["di_pyin"]) - round(float(r["di_pyin"]))) * 100 for r in rows if r["di_pyin"]]
    sm = {r["t"]: float(r["stem_pyin"]) for r in rows if r["stem_pyin"]}
    sc = [(m - round(m)) * 100 for m in sm.values()]
    print(f"  pyin cents off A440: DI median {st.median(di):+.0f} (n {len(di)}), stem median {st.median(sc):+.0f} (n {len(sc)})"
          " [pyin's grid is 10 cents]")
    with open(HERE / "intervals.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["side", "interval_semitones", "hits"])
        for name, g in (("owner", rows), ("stem-self", stem)):
            for k, v in sorted(collections.Counter(int(r["played_midi"]) - int(r["midi"]) for r in g).items()):
                w.writerow([name, k, v])


def h2_harmonics(rows):
    print("== H2 octave / harmonic reads")
    wrong = [r for r in rows if r["ok"] == "0"]
    iv = collections.Counter((int(r["played_midi"]) - int(r["midi"])) % 12 for r in wrong)
    print(f"  wrong hits {len(wrong)}: a fifth (7) {iv[7]}, a fourth (5) {iv[5]}, ±1 {iv[1] + iv[11]}, ±2 {iv[2] + iv[10]}, ±3 {iv[3] + iv[9]}")
    oct_ = sum(1 for r in rows if (int(r["played_midi"]) - int(r["midi"])) in (-24, -12, 12, 24))
    print(f"  hits read whole octaves off (already right: classes are compared): {oct_} of {len(rows)}")
    lo = [r for r in rows if int(r["midi"]) < 55]
    hi = [r for r in rows if int(r["midi"]) >= 55]
    for name, g in (("expected < G3", lo), ("expected >= G3", hi)):
        print(f"  {name}: wrong {sum(r['ok'] == '0' for r in g) / len(g):.3f} of {len(g)}")


def neighbours(rows):
    exp = sorted({(round(float(r["t"]), 3), int(r["midi"])) for r in rows})
    idx = {t: i for i, (t, _) in enumerate(exp)}
    return exp, idx


def h3_timing(rows):
    print("== H3 the window (windows.csv has the re-reads); the timing of wrong hits")
    exp, idx = neighbours(rows)
    ms = collections.defaultdict(list)
    for r in rows:
        i = idx[round(float(r["t"]), 3)]
        e, d = exp[i][1] % 12, int(r["played_midi"]) % 12
        p = exp[i - 1][1] % 12 if i > 0 else None
        n = exp[i + 1][1] % 12 if i + 1 < len(exp) else None
        k = "right" if r["ok"] == "1" else "= previous note" if d == p else "= next note" if d == n else "other"
        ms[k].append(float(r["ms"]))
    for k, v in ms.items():
        print(f"  {k:16s} {len(v):5d} hits, median {st.median(v):+.1f} ms, early {sum(x < 0 for x in v) / len(v):.2f}")
    random.seed(0)
    wrong = [r for r in rows if r["ok"] == "0"]
    pm = [int(r["played_midi"]) for r in wrong]
    random.shuffle(pm)
    def nb(g, reads):
        c = 0
        for r, x in zip(g, reads):
            i = idx[round(float(r["t"]), 3)]
            c += any(x % 12 == exp[j][1] % 12 != int(r["midi"]) % 12 for j in (i - 1, i + 1) if 0 <= j < len(exp))
        return c
    print(f"  wrong reads equal to a neighbour's class: {nb(wrong, [int(r['played_midi']) for r in wrong])}"
          f" (reads shuffled among wrong hits: {nb(wrong, pm)})")


def h4_reads(rows):
    print("== H4 the expected side, and the DI side, read a second way (pyin)")
    c = collections.Counter()
    for r in rows:
        dc, dp, sc, sp = int(r["played_midi"]) % 12, pc(r["di_pyin"]), int(r["midi"]) % 12, pc(r["stem_pyin"])
        if dp is None or sp is None:
            c["a side unvoiced for pyin"] += 1
            continue
        c[("coach ok" if r["ok"] == "1" else "coach wrong",
           "DI reads agree" if dc == dp else "DI reads differ",
           "stem reads agree" if sc == sp else "stem reads differ",
           "pyin DI = pyin stem" if dp == sp else "pyin DI != pyin stem")] += 1
    for k, v in sorted(c.items(), key=lambda x: -x[1]):
        print(f"  {v:5d}  {k}")
    sure = [r for r in rows if pc(r["di_pyin"]) == int(r["played_midi"]) % 12 and pc(r["stem_pyin"]) == int(r["midi"]) % 12]
    diff = sum(int(r["played_midi"]) % 12 != int(r["midi"]) % 12 for r in sure)
    print(f"  both sides read alike by both methods: {len(sure)} hits; of them the DI's class differs from the stem's"
          f" on {diff} ({diff / len(sure):.3f})")
    seen = {}
    for r in rows:
        if r["stem_pyin"]:
            seen[r["t"]] = (int(r["midi"]) % 12, pc(r["stem_pyin"]))
    agree = sum(a == b for a, b in seen.values())
    print(f"  stem notes: coach and pyin agree on {agree} of {len(seen)}")


def per_note(rows):
    print("== per expected note, across the 11 passes: what the owner's DI reads")
    by = collections.defaultdict(list)
    for r in rows:
        by[r["t"]].append(r)
    cat, wrong = collections.Counter(), collections.Counter()
    for t, g in by.items():
        if len(g) < 6:
            continue
        e = int(g[0]["midi"]) % 12
        mode, mc = collections.Counter(int(r["played_midi"]) % 12 for r in g).most_common(1)[0]
        k = ("same class every pass (>= 60 %), = expected" if mode == e else "same class every pass (>= 60 %), != expected") \
            if mc / len(g) >= 0.6 else "scattered (no class in 60 % of passes)"
        cat[k] += 1
        wrong[k] += sum(r["ok"] == "0" for r in g)
    for k in cat:
        print(f"  {k:48s} notes {cat[k]:4d}  wrong hits {wrong[k]}")


def confusion(rows):
    m = collections.Counter((int(r["midi"]) % 12, int(r["played_midi"]) % 12) for r in rows)
    with open(HERE / "confusion.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["expected \\ read"] + NAMES)
        for e in range(12):
            w.writerow([NAMES[e]] + [m[(e, d)] for d in range(12)])


def playing_signs(rows):
    print("== signs of playing: note speed, scattered notes, the evening's order")
    exp = sorted({round(float(r["t"]), 3) for r in rows})
    gap = {t: (t - exp[i - 1]) if i else None for i, t in enumerate(exp)}
    for name, lo, hi in (("< 100 ms after the last note", 0, 0.1), ("100-160 ms", 0.1, 0.16), ("> 160 ms", 0.16, 9)):
        g = [r for r in rows if gap[round(float(r["t"]), 3)] is not None and lo <= gap[round(float(r["t"]), 3)] < hi]
        print(f"  {name:30s} hits {len(g):5d}  wrong {sum(r['ok'] == '0' for r in g) / len(g):.3f}")
    by = collections.defaultdict(list)
    for r in rows:
        by[r["t"]].append(r)
    for label, want in (("scattered notes", False), ("notes read alike every pass", True)):
        w = [r for g in by.values() if len(g) >= 6
             for r in g if r["ok"] == "0"
             and (collections.Counter(int(x["played_midi"]) % 12 for x in g).most_common(1)[0][1] / len(g) >= 0.6) == want]
        a = sum(1 for r in w if pc(r["di_pyin"]) == int(r["played_midi"]) % 12)
        print(f"  wrong hits on {label}: {len(w)}, pyin reads the same wrong class on {a} ({a / max(1, len(w)):.2f})")
    order = sorted({r["pass"] for r in rows})
    ok = [sum(r["ok"] == "1" for r in rows if r["pass"] == p) / sum(1 for r in rows if r["pass"] == p) for p in order]
    rb = [sorted(ok).index(x) for x in ok]
    n = len(ok)
    rho = 1 - 6 * sum((a - b) ** 2 for a, b in zip(range(n), rb)) / (n * (n * n - 1))
    print(f"  right share by pass, in order: {' '.join(f'{x:.2f}' for x in ok)}  (Spearman rho with order {rho:+.2f})")


def grains():
    g = [r for r in csv.DictReader(open(HERE / "grains.csv")) if r["timbre"] == "owner-di"]
    w = [r for r in g if r["ok"] == "0"]
    a = sum(1 for r in w if pc(r["pyin_read"]) == int(r["coach_read"]) % 12)
    print(f"== D59's grain bench, no wrong note: coach wrong on {len(w)} of {len(g)}; pyin reads coach's wrong class on {a}")


if __name__ == "__main__":
    rows, stem = load()
    h1_tuning(rows, stem)
    h2_harmonics(rows)
    h3_timing(rows)
    h4_reads(rows)
    per_note(rows)
    playing_signs(rows)
    grains()
    confusion(rows)
