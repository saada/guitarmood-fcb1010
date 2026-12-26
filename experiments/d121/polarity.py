"""The two amps of each split preset at the same instant (no align, balance level, no effects): as they are
and with the right one inverted. -> polarity.csv. D121_QUAD adds the Mesa Quad pair for Images and Words."""
import csv, sys
from multiprocessing import Pool
import bench as b, tone3000 as t3k
SPLIT = [r for r in t3k.load_rigs() if r.get("right") and t3k.rig_stem(r)]
V30 = {"role": "cab", "type": "ir", "tone_id": 45023, "model_id": 239354, "enabled": True, "label": "Mesa 4x12 Celestion V30, SM57"}
def quad(l, r):
    amp = lambda m: {"role": "amp", "type": "nam", "tone_id": 1036, "model_id": m, "enabled": True, "label": f"Mesa Quad Preamp + 2:90 ({m})"}
    def f(rig):
        rig["left"] = rig["left"][:2] + [amp(l), dict(V30)]
        rig["right"] = [amp(r), dict(V30)]
    return f
JOBS = [(t3k.rig_stem(r), n, None) for r in SPLIT for n in (0, 1)] + [("34-images-and-words", n, q) for q in ((434197, 434196), (434196, 434196)) for n in (0, 1)]
def go(j):
    stem, inv, q = j
    x = b.render(stem, f"pol2-{stem[:2]}-{inv}-{q and q[0]}", fx=False, params={"chainInvertRight": float(inv)}, edit=quad(*q) if q else None)
    return stem + (f"+quad{q[0]}" if q else ""), inv, b.image(x)
if __name__ == "__main__":
    with Pool(3) as p, open("experiments/d121/polarity.csv", "w", newline="") as f:
        w = None
        for s, i, m in p.imap(go, JOBS, chunksize=1):
            w = w or csv.writer(f); 
            if f.tell() == 0: w.writerow(["preset", "right_inverted", *m])
            w.writerow([s, i, *m.values()]); print(s, i, *m.values(), flush=True)
