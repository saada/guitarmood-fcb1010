"""The presets image-after.csv shows worse in mono than before: does a variant do better? (09, 19, 28, 32, 10)"""
from multiprocessing import Pool
import bench as b, level as lv
def al(on, off=.53, inv=None):
    def f(r):
        p = r.setdefault("params", {}); p["alignEnabled"], p["alignOffset"] = float(on), off
        if inv is not None: p["chainInvertRight"] = float(inv)
    return f
def mod(**k):
    def f(r): r["fx"]["mod"].update(k)
    return f
def pan(x, f):
    def g(r): f(r); r["params"]["chainPanLeft"], r["params"]["chainPanRight"] = x, 1 - x
    return g
# Round 1 (monofix.csv, its first rows): 0 ms and .485/.515/.53 of the align knob, both polarities; and four
# choruses on Is This Love, Rule the World and Every Breath. Round 2: finer steps around the best.
V = [(s, f"al{o}{'i' if i else ''}", al(1, o, i)) for s in ("09-radiohead", "10-nirvana", "28-pride-and-joy", "32-back-in-black")
     for o in (.49, .495, .505, .51) for i in ((1,) if s[:2] in ("09", "10") else (0,) if s[:2] == "32" else (0, 1))] + \
    [("28-pride-and-joy", "al.53p.3", pan(.3, al(1, .53, 0))), ("28-pride-and-joy", "0p.3", pan(.3, al(0, .5, 0)))]
def go(j):
    s, n, e = V[j]; b.c.SHEET["git"] = lv.CSVF.read_text()
    m = b.image(b.render(s, f"mf-{s[:2]}-{n}", edit=e, keep=False)); return s, n, m
if __name__ == "__main__":
    with Pool(3) as p:
        for s, n, m in p.imap(go, range(len(V))): print(s[:2], n.ljust(8), *(m[k] for k in ("lufs", "r_l", "corr", "dip", "dip_hz", "low_mean", "mono_loss")), flush=True)
