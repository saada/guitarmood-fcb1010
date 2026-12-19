"""Tuner: pluck -> first reading / within 1 cent / tuned mark (stiff-string model, as perf-baseline's
tuner_lat.py), the accuracy after it settles (D40's measure), and the hop's compute.
Run with PYTHONPATH=<checkout>/guitarmood/src and cwd <checkout>/guitarmood.
  python tuner_bench.py OUT.csv LABEL"""
import csv, math, sys, time
import numpy as np
sys.path.insert(0, "tests")
from guitarmood import tuner as T
from test_tuner import string_tone
SR = T.SR
rows = []
hops = []
for name, hz in [("B1", 61.735), ("E2", 82.407), ("A2", 110.0), ("D3", 146.83), ("G3", 196.0), ("B3", 246.94), ("E4", 329.63)]:
    for detune in (0.0, -7.3, 12.0):
        for inh in (0.0, 2e-4):
            f = hz * 2 ** (detune / 1200)
            x = np.concatenate([np.random.default_rng(1).normal(0, 1e-4, SR // 2), string_tone(f, seconds=2.5, inharmonic=inh)])
            tu = T.Tuner(lambda r: None, a4=440.0)
            est = T.Estimator()
            onset = SR // 2
            out, raw = [], []
            for i in range(0, len(x) - T.HOP, T.HOP):
                t0 = time.perf_counter()
                res = est.feed(x[i:i + T.HOP])
                hops.append(time.perf_counter() - t0)
                for hz_, lvl in res:
                    t_end = i + T.HOP
                    raw.append((t_end, hz_))
                    out.append((t_end, tu.reading(hz_, lvl, t_end / SR)))
            first = next(((te - onset) / SR * 1000 for te, r in out if te > onset and r.get("pitched")), None)
            first_note = next((r.get("note") for te, r in out if te > onset and r.get("pitched")), None)
            settled = [h for te, h in raw if te > onset and h][10:]
            err = [abs(1200 * math.log2(h / f)) for h in settled]
            disp = [(te, r) for te, r in out if te > onset and r.get("pitched") and r.get("live")]
            within = next(((te - onset) / SR * 1000 for te, r in disp if abs(1200 * math.log2(r["hz"] / f)) <= 1.0), None)
            tuned = next(((te - onset) / SR * 1000 for te, r in out if te > onset and any(s.get("tuned") for s in r.get("strings", []))), None)
            wrong = sum(1 for te, r in disp if r["string"] != [35, 40, 45, 50, 55, 59, 64].index(round(69 + 12 * math.log2(hz / 440)))) if disp else None
            rows.append({"label": sys.argv[2], "string": name, "detune": detune, "inharmonic": inh,
                         "first_pitched_ms": round(first, 1) if first else None, "first_note": first_note,
                         "within_1c_ms": round(within, 1) if within else None, "tuned_mark_ms": round(tuned, 1) if tuned else None,
                         "median_err_c": round(float(np.median(err)), 3) if err else None, "max_err_c": round(max(err), 3) if err else None,
                         "wrong_string_readings": wrong})
w = csv.DictWriter(open(sys.argv[1], "w", newline=""), fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
fp = [r["first_pitched_ms"] for r in rows]
print(sys.argv[2], "first reading ms: median %.1f max %.1f" % (np.median(fp), max(fp)),
      "| B1/E2 max %.1f" % max(r["first_pitched_ms"] for r in rows if r["string"] in ("B1", "E2")),
      "| above E2 max %.1f" % max(r["first_pitched_ms"] for r in rows if r["string"] not in ("B1", "E2")),
      "| within 1c median %.1f" % np.median([r["within_1c_ms"] for r in rows if r["within_1c_ms"]]),
      "| err median-of-medians %.3f worst %.3f" % (np.median([r["median_err_c"] for r in rows]), max(r["max_err_c"] for r in rows)),
      "| wrong-string readings %d" % sum(r["wrong_string_readings"] or 0 for r in rows),
      "| first notes wrong %d" % sum(1 for r in rows if r["first_note"] != r["string"][0]),
      "| hop ms median %.3f p99 %.3f" % (1000 * np.median(hops), 1000 * np.percentile(hops, 99)))
