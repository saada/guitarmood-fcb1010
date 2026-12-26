"""Every preset as it plays: at load and with SW8 pressed. now.py TAG -> image-TAG.csv (loudness, image, SW8's lift)."""
import csv, sys
from multiprocessing import Pool
import bench as b


def go(j):
    s, v, tag = j
    try:
        sw8 = b.bank_ccs(int(s[:2]))[0]
        return s, v, b.image(b.render(s, f"{tag}-{s[:2]}-{v}", press=[sw8] if v == "lead" else ()))
    except Exception as e:  # noqa: BLE001
        print("FAIL", s, v, repr(e)[-500:], flush=True); return s, v, None


if __name__ == "__main__":
    tag, pick = sys.argv[1], sys.argv[2:]
    stems = [s for s in b.STEMS if not pick or s[:2] in pick]
    with Pool(3) as p: got = {(s, v): m for s, v, m in p.imap(go, [(s, v, tag) for s in stems for v in ("load", "lead")])}
    rows = []
    for s in stems:
        a, l = got[s, "load"], got[s, "lead"]
        rows.append({"preset": s, **a, "sw8_lift": round(l["lufs"] - a["lufs"], 2), "sw8_r_l": l["r_l"], "sw8_corr": l["corr"], "sw8_dip": l["dip"]})
        print(*rows[-1].values(), flush=True)
    if not pick:
        w = csv.DictWriter(open(f"experiments/d121/image-{tag}.csv", "w"), list(rows[0]), lineterminator="\n"); w.writeheader(); w.writerows(rows)
