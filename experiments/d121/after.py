"""Every preset as rigd plays it now, its effects included: at load and with SW8 as the router sends it.
after.py [TAG [09 28 ...]] -> image-after.csv (now.py's columns, so the two files compare)."""
import csv, sys
from multiprocessing import Pool
import level as lv


if __name__ == "__main__":
    tag = sys.argv[1] if len(sys.argv) > 1 else "after"
    file, pick = f"experiments/d121/image-{tag}.csv", sys.argv[2:]
    old = {r["preset"]: r for r in csv.DictReader(open(file))} if pick else {}
    every = [lv.t3k.rig_stem(r) for r in lv.t3k.load_rigs() if lv.t3k.rig_stem(r)]
    stems = [s for s in every if not pick or s[:2] in pick]
    got = {}
    with Pool(3) as p:
        for s, w, m in p.imap_unordered(lv.go, [(s, w, tag) for s in stems for w in ("load", "lead")]): got[s, w] = m
    rows = []
    for s in stems:
        a, l = got[s, "load"], got[s, "lead"]
        a.pop("peak")
        rows.append({"preset": s, **a, "sw8_lift": round(l["lufs"] - a["lufs"], 2), "sw8_r_l": l["r_l"], "sw8_corr": l["corr"], "sw8_dip": l["dip"]})
        print(*rows[-1].values(), flush=True)
    new = {r["preset"]: r for r in rows}
    w = csv.DictWriter(open(file, "w"), list(rows[0]), lineterminator="\n"); w.writeheader(); w.writerows([new.get(s) or old[s] for s in every])
