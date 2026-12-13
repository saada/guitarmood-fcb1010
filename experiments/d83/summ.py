# /// script
# requires-python = ">=3.11"
# ///
"""summ.py DIR: the ab.sh logs → pwtop.csv, thermal.csv (beside this script) and a table.

Per second, the cycle's critical path is the work that must finish before the driver's next cycle:
Qtractor's W/Q + B/Q, Carla's slowest client's, or for rigd the slowest instance's W/Q + B/Q plus the bus's (the bus runs after
the instances). pw-top's WAIT counts from when a node was woken, so this sums the chain."""
import csv, statistics, sys
from collections import defaultdict
from pathlib import Path

src, here = Path(sys.argv[1]), Path(__file__).parent
DRIVER = "alsa_input.hw_USB_0"
rows, therm, table = [], [], []
for start in sorted(src.glob("*.start"), key=lambda p: int(p.stem.split("-")[0])):
    run, a, b = start.stem, int(start.read_text()), int((src / f"{start.stem}.end").read_text())
    host = {"q": "qtractor", "r": "rigd", "c": "carla"}[run[-1]]
    sec, err = defaultdict(dict), defaultdict(list)
    for line in (src / f"{run}.pw").read_text().splitlines():
        p = line.split()
        if len(p) < 11 or not p[0].isdigit() or not a <= int(p[0]) <= b or p[2] == "ID":
            continue
        name = p[-1]
        if not (name.startswith(("Qtractor", "rigd-", "T3K-")) or name == DRIVER):
            continue
        t, wq, bq, e = int(p[0]), float(p[8]), float(p[9]), int(p[10])
        sec[t][name] = wq + bq
        err[name].append(e)
        rows.append([run, host, t - a, name, wq, bq, e])
    paths = []
    for t, n in sec.items():
        inst = [v for k, v in n.items() if k.startswith(("Qtractor", "T3K-")) or (k.startswith("rigd-") and k != "rigd-bus")]
        if inst:
            paths.append(max(inst) + n.get("rigd-bus", 0.0))
    drops = sum(max(v) - min(v) for k, v in err.items() if k != DRIVER)
    drv = max(err[DRIVER]) - min(err[DRIVER]) if err[DRIVER] else 0
    th = [list(map(int, l.split())) for l in (src / f"{run}.therm").read_text().splitlines() if l.strip()]
    th = [x for x in th if a <= x[0] <= b]
    therm += [[run, host, x[0] - a, x[1] / 1000, x[2], x[3]] for x in th]
    table.append((run, host, drops, drv, statistics.mean(paths), max(paths),
                  statistics.mean(x[1] for x in th) / 1000, max(x[1] for x in th) / 1000,
                  statistics.mean(x[3] for x in th), th[-1][2] - th[0][2]))
with open(here / "pwtop.csv", "w", newline="") as f:
    csv.writer(f).writerows([["run", "host", "t", "node", "wq", "bq", "err"]] + rows)
with open(here / "thermal.csv", "w", newline="") as f:
    csv.writer(f).writerows([["run", "host", "t", "temp_c", "throttle_total", "clock_mhz"]] + therm)
print("| run | host | rig dropouts | driver ERR | critical path mean / max | temp mean / max | clock | throttle events |")
print("|---|---|---|---|---|---|---|---|")
for r in table:
    print(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]:.2f} / {r[5]:.2f} | {r[6]:.0f} / {r[7]:.0f} °C | {r[8]:.0f} MHz | {r[9]} |")
