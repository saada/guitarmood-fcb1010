"""Level every preset as rigd plays it, effects included: the two sides of a split pair even (the right trim),
the loudness on the house target (-14 LUFS, cleans -15), SW8's lift +3 dB. Writes rigs/tone.csv (out_db,
r_cab_db or r_amp_db, lead_db) and prints each step.  level.py ROUNDS [PC2 ...]"""
import csv, sys, time
from multiprocessing import Pool
import bench as b, knobs, tone3000 as t3k
from pathlib import Path
CSVF = Path("rigs/tone.csv")
LIFT = 3.0


def sheet(): return t3k.tone_sheet()


def presses(rig):
    """SW8, as the router sends it: the lead scene, and the lead pedal in slot 1 when the preset loads it off."""
    left = rig["left"][0]
    own = left["role"] == "boost" and left["type"] != "insert" and not left.get("enabled", True)
    return [b.LEAD] + ([22] if own and rig.get("instance") != "clean" and rig.get("scene") not in ("clean", "acoustic") else [])


def go(j):
    stem, what, tag = j
    b.c.SHEET["git"] = CSVF.read_text()
    rig = next(r for r in t3k.load_rigs() if t3k.rig_stem(r) == stem)
    x = b.render(stem, f"{tag}-{stem[:2]}-{what}", keep=False, fx=what != "dry", press=presses(rig) if what == "lead" else ())
    return stem, what, b.image(x) | {"peak": round(float(20 * b.np.log10(abs(x).max())), 1)}


def cell(stem, col): return float(knobs.read_cell(stem, col, CSVF) or 0)


if __name__ == "__main__":
    rounds, pick = int(sys.argv[1]), sys.argv[2:]
    rigs = {t3k.rig_stem(r): r for r in t3k.load_rigs() if t3k.rig_stem(r) and (not pick or t3k.rig_stem(r)[:2] in pick)}
    tags = sheet()["tags"]
    for n in range(rounds):
        jobs = [(s, w, f"lev{n}") for s, r in rigs.items() for w in (["dry"] if r.get("right") else []) + ["load", "lead"]]
        got = {}
        with Pool(3) as p:
            for s, w, m in p.imap_unordered(go, jobs): got[s, w] = m
        for s in rigs:
            r = next(x for x in t3k.load_rigs() if t3k.rig_stem(x) == s)
            clean = {"clean", "acoustic"} & set(tags.get(s, ()))
            load, led = got[s, "load"], got[s, "lead"]
            cells, tilt = {}, 0.0
            if r.get("right"):
                tilt = got[s, "dry"]["r_l"]
                end = t3k.end_block(r["right"]); col = "r_cab_db" if end["role"] == "cab" else "r_amp_db"
                star = 0.0 if end.get("out_db") is None else float(end["out_db"]) - r["_out_db"]
                if abs(tilt) > .1: cells[col] = round(star - tilt, 1)
            up = (-15.0 if clean else -14.0) - load["lufs"] + (tilt / 2)
            if abs(up) > .1: cells["out_db"] = round(cell(s, "out_db") + up, 1)
            lift = led["lufs"] - load["lufs"]
            old = t3k.fx_value(r, "lead.level.db")
            if abs(lift - LIFT) > .1: cells["lead_db"] = round(old + LIFT - lift, 1)
            print(f"{n} {s:26} {load['lufs']:7} tilt {tilt:5} lift {lift:5.2f} peak {load['peak']}/{led['peak']} -> {cells}", flush=True)
            if cells: knobs.write_cells(s, cells, CSVF)
