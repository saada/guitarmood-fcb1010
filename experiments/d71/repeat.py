# /// script
# requires-python = ">=3.10"
# ///
"""D71: are weak spots repeatable? From rescore.py's per-note CSV (no audio), with the shipped
weak_spots.aggregate:
  - split-half: the usable passes in order, odd against even, and many random halves; Spearman's rho
    of per-bar (and per-note) trouble and of each part of it (miss, |timing|, wrong pitch), with a
    permutation p, and how many of the top-3 bars the halves share (chance: 9/26 = 0.35 for 26 bars)
  - passes needed: two disjoint sets of n passes each, how often their top-3 bars agree; and the
    first n passes in order against all of them (what the owner sees as history builds)
  - the scorer's floor: the stem played as the DI, per bar, against the owner's trouble

  uv run experiments/d71/repeat.py [notes.csv] [tag]   -> repeat-*.csv beside it (tag: a suffix)
"""
import csv
import itertools
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))
import weak_spots as ws  # noqa: E402

METRICS = ("trouble", "miss", "abs_ms", "wrong")


def read(path, section="itnog-unison-1"):
    """notes.csv -> (records newest first as weak_spots.load gives them, the stem-self record or None).
    Only the passes rescore.py marked used, via passes.csv beside it when there."""
    passes_csv = Path(path).with_name(Path(path).name.replace("notes", "passes"))
    used = None
    if passes_csv.is_file():
        used = {r["pass"] for r in csv.DictReader(open(passes_csv)) if r["section"] == section and r["used"] == "1"}
    recs = {}
    for row in csv.DictReader(open(path)):
        if row["section"] != section:
            continue
        r = recs.setdefault(row["pass"], {"pass": row["pass"], "v": 1, "t": [], "bar": [], "midi": [], "ms": [], "ok": []})
        r["t"].append(float(row["t"]))
        r["midi"].append(int(row["midi"]) if row.get("midi") not in (None, "", "None") else None)
        r["bar"].append(int(row["bar"]) if row["bar"] not in ("", "None") else None)
        r["ms"].append(float(row["ms"]) if row["ms"] not in ("", "None") else None)
        r["ok"].append(None if row["ok"] == "" else row["ok"] == "1")
    control = recs.pop("stem-self", None)
    keep = [r for p, r in sorted(recs.items(), reverse=True) if used is None or p in used]
    return keep, control


def ranks(x):
    order = sorted(range(len(x)), key=lambda i: x[i])
    r = [0.0] * len(x)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and x[order[j + 1]] == x[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2
        i = j + 1
    return r


def spearman(a, b):
    """Spearman's rho (ties averaged); None with under 3 pairs or no spread."""
    pairs = [(x, y) for x, y in zip(a, b) if x is not None and y is not None]
    if len(pairs) < 3:
        return None
    ra, rb = ranks([p[0] for p in pairs]), ranks([p[1] for p in pairs])
    n = len(pairs)
    ma, mb = sum(ra) / n, sum(rb) / n
    sa = sum((x - ma) ** 2 for x in ra) ** 0.5
    sb = sum((y - mb) ** 2 for y in rb) ** 0.5
    if not sa or not sb:
        return None
    return sum((x - ma) * (y - mb) for x, y in zip(ra, rb)) / (sa * sb)


def perm_p(a, b, rho, n=2000, seed=0):
    """One-sided permutation p of rho (shuffling one side's labels)."""
    if rho is None:
        return None
    rng = random.Random(seed)
    b = list(b)
    hits = 0
    for _ in range(n):
        rng.shuffle(b)
        r = spearman(a, b)
        hits += r is not None and r >= rho
    return (hits + 1) / (n + 1)


def by_bar(recs, metric="trouble"):
    agg = ws.aggregate(recs, half_life=None, min_passes=1)
    return {b["bar"]: b[metric] for b in agg["bars"]}


def by_note(recs, metric="trouble"):
    agg = ws.aggregate(recs, half_life=None, min_passes=1)
    return {round(n["t"], 2): n[metric] for n in agg["notes"]}


def top(d, k=3):
    return {b for b, _ in sorted(((b, v) for b, v in d.items() if v is not None), key=lambda x: -x[1])[:k]}


def compare(a, b, metric="trouble", level="bar", k=3):
    f = by_bar if level == "bar" else by_note
    da, db = f(a, metric), f(b, metric)
    keys = sorted(set(da) & set(db))
    if level == "note":  # the same note in both halves: times within CLUSTER
        db_keys = sorted(db)
        keys, pairs = [], []
        for t in sorted(da):
            near = min(db_keys, key=lambda u: abs(u - t)) if db_keys else None
            if near is not None and abs(near - t) <= ws.CLUSTER:
                pairs.append((da[t], db[near]))
        xa, xb = [p[0] for p in pairs], [p[1] for p in pairs]
        return spearman(xa, xb), len(pairs), None
    xa, xb = [da[x] for x in keys], [db[x] for x in keys]
    rho = spearman(xa, xb)
    return rho, len(keys), len(top({x: da[x] for x in keys}, k) & top({x: db[x] for x in keys}, k))


def analyse(recs, control=None, draws=300, seed=1):
    """-> (summary rows, per-bar rows, passes-needed rows)."""
    chrono = recs[::-1]
    odd, even = chrono[0::2], chrono[1::2]
    summary = []
    for level in ("bar", "note"):
        for m in METRICS:
            rho, n, overlap = compare(odd[::-1], even[::-1], m, level)
            p = None
            if level == "bar" and rho is not None:
                da, db = by_bar(odd, m), by_bar(even, m)
                keys = sorted(set(da) & set(db))
                p = perm_p([da[x] for x in keys], [db[x] for x in keys], rho)
            # many random halves
            rng = random.Random(seed)
            rhos, ovs = [], []
            for _ in range(draws if level == "bar" else max(20, draws // 10)):
                idx = list(range(len(chrono)))
                rng.shuffle(idx)
                h = len(idx) // 2
                ra, ov, _n = None, None, None
                ra, _n, ov = compare([chrono[i] for i in idx[:h]], [chrono[i] for i in idx[h:]], m, level)
                if ra is not None:
                    rhos.append(ra)
                if ov is not None:
                    ovs.append(ov)
            rhos.sort()
            summary.append({"level": level, "metric": m, "items": n, "odd_even_rho": r3(rho), "perm_p": r3(p),
                            "odd_even_top3_shared": overlap, "random_halves_rho_median": r3(med(rhos)),
                            "random_halves_rho_p10": r3(rhos[len(rhos) // 10] if rhos else None),
                            "random_halves_top3_shared_mean": r3(sum(ovs) / len(ovs)) if ovs else None})
    # per bar: all passes, each half, the stem as the DI
    allb = ws.aggregate(recs, half_life=None, min_passes=1)["bars"]
    ob, eb = by_bar(odd), by_bar(even)
    cb = {b["bar"]: b for b in ws.aggregate([control], half_life=None, min_passes=1)["bars"]} if control else {}
    bars = [{"bar": b["bar"] + 1, "notes": b["notes"], "trouble": b["trouble"], "miss": b["miss"], "abs_ms": b["abs_ms"],
             "wrong": b["wrong"], "odd_trouble": ob.get(b["bar"]), "even_trouble": eb.get(b["bar"]),
             "stem_self_miss": cb.get(b["bar"], {}).get("miss"), "stem_self_wrong": cb.get(b["bar"], {}).get("wrong"),
             "stem_self_trouble": cb.get(b["bar"], {}).get("trouble")} for b in allb]
    # passes needed: two disjoint sets of n passes (random draws), per ranking metric
    need = []
    for m in ("trouble", "miss"):
        rng = random.Random(seed)
        final = top(by_bar(recs, m))
        for n in range(1, len(chrono) + 1):
            ovs, rhos, top1, prec = [], [], 0, []
            if 2 * n <= len(chrono):
                for _ in range(draws):
                    idx = rng.sample(range(len(chrono)), 2 * n)
                    a, b = [chrono[i] for i in idx[:n]], [chrono[i] for i in idx[n:]]
                    rho, _k, ov = compare(a, b, m)
                    ovs.append(ov)
                    if rho is not None:
                        rhos.append(rho)
                    top1 += bool(top(by_bar(a, m), 1) & top(by_bar(b, m), 3))  # worst bar of a in b's worst three
                    if m == "miss" and len(prec) < 60:  # notes missed in >= half of a: missed in >= half of b too?
                        f = note_flags(a, b, "miss")
                        if f["precision"] is not None:
                            prec.append(f["precision"])
            rhos.sort()
            first = top(by_bar(chrono[:n][::-1], m))
            need.append({"metric": m, "n": n, "disjoint_top3_shared_mean": r3(sum(ovs) / len(ovs)) if ovs else None,
                         "disjoint_top1_in_other_top3": r3(top1 / draws) if ovs else None,
                         "disjoint_rho_median": r3(med(rhos)),
                         "disjoint_missed_note_flag_precision": r3(sum(prec) / len(prec)) if prec else None,
                         "first_n_top3_shared_with_all": len(first & final)})
    flags = [note_flags(odd, even, m, at) for m in ("miss", "wrong", "trouble") for at in (0.5,)]
    flags += [note_flags(even, odd, m, at) for m in ("miss", "wrong", "trouble") for at in (0.5,)]
    reg, rho = by_pitch(recs)
    for r in reg:
        r["rho_wrong_vs_midi"] = rho
    if control:
        creg, _ = by_pitch([control])
        for r, c in zip(reg, creg):
            r["stem_self_wrong"] = c["wrong"]
    return summary, bars, need, flags, reg


def note_flags(a, b, metric, at=0.5):
    """Notes flagged (metric >= at) in half a: how many are flagged in half b too, against b's base rate."""
    da, db = by_note(a, metric), by_note(b, metric)
    keys = sorted(db)
    pairs = []
    for t in sorted(da):
        near = min(keys, key=lambda u: abs(u - t)) if keys else None
        if near is not None and abs(near - t) <= ws.CLUSTER and da[t] is not None and db[near] is not None:
            pairs.append((da[t] >= at, db[near] >= at))
    fa = sum(x for x, _ in pairs)
    both = sum(x and y for x, y in pairs)
    base = sum(y for _, y in pairs) / len(pairs) if pairs else None
    return {"metric": metric, "flag_at": at, "notes": len(pairs), "flagged_a": fa, "flagged_b": sum(y for _, y in pairs),
            "also_in_b": both, "precision": r3(both / fa) if fa else None, "b_base_rate": r3(base)}


def by_pitch(recs):
    """Wrong-pitch and miss rate of each expected note against its pitch (the stem's, coach's reading):
    does the DI's pitch reading fail on low notes whatever the playing?"""
    ids = ws._clusters(recs)
    notes = {}
    for r in recs:
        for k, t in enumerate(r["t"]):
            n = notes.setdefault(ids[t], {"midi": r["midi"][k] if r.get("midi") else None, "hits": 0, "wrong": 0, "n": 0})
            n["n"] += 1
            if r["ms"][k] is not None:
                n["hits"] += 1
                n["wrong"] += r["ok"][k] is False
    rows = []
    for lo, hi, name in ((0, 40, "B1-D#2 (low B string)"), (40, 45, "E2-G#2"), (45, 52, "A2-D#3"), (52, 60, "E3-B3"), (60, 128, "C4 up")):
        sel = [n for n in notes.values() if n["midi"] is not None and lo <= n["midi"] < hi]
        hits = sum(n["hits"] for n in sel)
        rows.append({"register": name, "notes": len(sel), "miss": r3(1 - hits / sum(n["n"] for n in sel)) if sel else None,
                     "wrong": r3(sum(n["wrong"] for n in sel) / hits) if hits else None})
    xs = [(n["midi"], n["wrong"] / n["hits"]) for n in notes.values() if n["hits"] and n["midi"] is not None]
    return rows, r3(spearman([x for x, _ in xs], [y for _, y in xs]))


def med(x):
    return x[len(x) // 2] if x else None


def r3(x):
    return None if x is None else round(x, 3)


def write(path, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main(argv):
    src = Path(argv[1]) if len(argv) > 1 else HERE / "notes.csv"
    tag = argv[2] if len(argv) > 2 else ""
    recs, control = read(src)
    print(f"{len(recs)} usable passes", flush=True)
    summary, bars, need, flags, reg = analyse(recs, control)
    for name, rows in (("repeat-summary", summary), ("repeat-bars", bars), ("repeat-passes-needed", need),
                       ("repeat-note-flags", flags), ("repeat-pitch", reg)):
        write(src.with_name(f"{name}{tag}.csv"), rows)
        for r in rows:
            print(r)


if __name__ == "__main__":
    main(sys.argv)
