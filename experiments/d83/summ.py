# /// script
# requires-python = ">=3.11"
# ///
"""summ.py DIR...: the ab.sh logs (each run named DIR/run) → pwtop.csv, thermal.csv (beside this script) and a table.

Per second, the cycle's critical path is the work that must finish before the driver's next cycle:
Qtractor's W/Q + B/Q, Carla's slowest client's, or for rigd the slowest instance's W/Q + B/Q plus the bus's (the bus runs after
the instances). pw-top's WAIT counts from when a node was woken, so this sums the chain."""
import csv, statistics, sys
from collections import defaultdict
from pathlib import Path

here = Path(__file__).parent
DRIVER = "alsa_input.hw_USB_0"
rows, therm, table = [], [], []
starts = [s for d in sys.argv[1:] for s in sorted(Path(d).glob("*.start"), key=lambda p: int(p.stem.split("-")[0]))]
for start in starts:
    src = start.parent
    if not (src / f"{start.stem}.end").exists():
        continue  # still running
    run, a, b = f"{src.name}/{start.stem}", int(start.read_text()), int((src / f"{start.stem}.end").read_text())
    host = {"q": "qtractor", "r": "rigd", "c": "carla"}[start.stem[-1]]
    sec, err = defaultdict(dict), defaultdict(list)
    for line in (src / f"{start.stem}.pw").read_text().splitlines():
        p = line.split()
        if len(p) < 11 or not p[0].isdigit() or not a <= int(p[0]) <= b or p[2] == "ID":
            continue
        name = p[-1]
        if not (name.startswith(("Qtractor", "rigd-", "T3K-")) or name == DRIVER):
            continue
        t, e = int(p[0]), int(p[9])
        err[name].append(e)
        try:
            wq, bq = float(p[7]), float(p[8])
        except ValueError:  # pw-top prints +++ when a value overflows its column
            print(f"{run} {t - a}s {name}: {p[7]} {p[8]}, timing skipped", file=sys.stderr)
            continue
        sec[t][name] = wq + bq
        rows.append([run, host, t - a, name, wq, bq, e])
    paths = []
    for t, n in sec.items():
        inst = [v for k, v in n.items() if k.startswith(("Qtractor", "T3K-")) or (k.startswith("rigd-") and k != "rigd-bus")]
        if inst:
            paths.append(max(inst) + n.get("rigd-bus", 0.0))
    drops = sum(max(v) - min(v) for k, v in err.items() if k != DRIVER)
    drv = max(err[DRIVER]) - min(err[DRIVER]) if err[DRIVER] else 0
    th = [list(map(int, l.split())) for l in (src / f"{start.stem}.therm").read_text().splitlines() if l.strip()]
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
print("\n| run | host | heavy B/Q mean / max | clean | harmony |")
print("|---|---|---|---|---|")
per = defaultdict(list)
for run, host, t, name, wq, bq, e in rows:
    per[run, host, name.split("-")[-1]].append(bq)
for run in dict.fromkeys(r[0] for r in table):
    host = next(r[1] for r in table if r[0] == run)
    if host == "qtractor":
        continue
    cell = lambda k: f"{statistics.mean(per[run, host, k]):.2f} / {max(per[run, host, k]):.2f}"
    print(f"| {run} | {host} | {cell('heavy')} | {cell('clean')} | {cell('harmony')} |")
