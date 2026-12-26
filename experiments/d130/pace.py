"""The verdict on `rigd fx pace` against limits.txt: uv run experiments/d130/pace.py RAW.csv SLOW.csv"""
import csv, math, sys
rows = [(r["language"], int(r["frames"]), int(r["block"]), float(r["us"]), int(r["heap_calls"])) for r in csv.DictReader(open(sys.argv[1]))]
frames = rows[0][1]
period = frames / 0.048
warm = 2 * 48000 / frames
print(f"{frames} frames, period {period:.0f} us; heap calls in the warm-up:", {k: sum(r[4] for r in rows if r[0] == k and r[2] < warm) for k in ("blood", "rust")})
got = {}
for k in ("blood", "rust"):
    v = [r for r in rows if r[0] == k and r[2] >= warm]
    t = sorted(r[3] for r in v)
    at = lambda q: t[min(len(t) - 1, int(len(t) * q))]
    got[k] = dict(calls=len(t), median=at(.5), p99=at(.99), p999=at(.999), worst=t[-1], slow=sum(x > period / 10 for x in t), late=sum(x > period for x in t), heap=sum(r[4] for r in v))
    print(k, got[k])


def wilson(k, n, z=1.96):
    p = k / n
    m, w = (p + z * z / 2 / n) / (1 + z * z / n), z / (1 + z * z / n) * math.sqrt(p * (1 - p) / n + z * z / 4 / n / n)
    return m - w, m + w


b, r = got["blood"], got["rust"]
pb, pr = b["slow"] / b["calls"], r["slow"] / r["calls"]
upper = pb - pr + math.hypot(wilson(b["slow"], b["calls"])[1] - pb, pr - wilson(r["slow"], r["calls"])[0])
checks = {"heap": b["heap"] == r["heap"] == 0, "late": b["late"] == 0, "p99.9": b["p999"] <= 1.5 * r["p999"],
          "slow": upper <= 0.0003 if frames < 1024 else b["slow"] <= r["slow"]}
print(f"p99.9 ratio {b['p999'] / r['p999']:.2f}, slow-rate difference at most {100 * upper:.3f} %")
print("PASS" if all(checks.values()) else "FAIL", checks)
with open(sys.argv[2], "a", newline="") as f:
    csv.writer(f).writerows([[k, frames, *got[k].values()] for k in got])
