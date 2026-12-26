"""What taps.sh measured, against its limits: taps.py OFF OFF ON ON, each a folder of live.sh's. With CSV=FILE the numbers go there too."""
import json, os, statistics, sys
from pathlib import Path

from quiet import cycles, measure


def used(d):
    """The taps' processor time between the two looks, in % of a core."""
    at = {}
    for i, f in enumerate(("taps-from", "taps-to")):
        for line in (d / f).read_text().splitlines():
            at.setdefault(line.split()[0], [0, 0])[i] = sum(map(int, line.rsplit(")", 1)[1].split()[11:13]))
    t = [float(x) for x in (d / "span").read_text().split()]
    return sum(b - a for a, b in at.values()) / (t[1] - t[0]), len(at)


def look(d):
    r = measure(d)
    all_ = cycles(d / "profile")
    whole = [(max(c["finish"] for c in clients) - clock["nsec"]) / 1e6 for clock, clients in all_ if clients]
    r |= {"name": d.name, "median": statistics.median(whole), "p99": sorted(whole)[int(len(whole) * .99)], "frames": sorted({c["duration"] for c, _ in all_}), "taps": used(d)}
    r["heard"] = {w: [x for line in (d / f"tap-{w}").read_text().splitlines() for x in json.loads(line)] for w in ("in", "out") if (d / f"tap-{w}").exists()}
    return r


def main():
    lim = {k: float(os.environ[k]) for k in ("LATE", "WORST", "WHOLE", "TAPS", "MORE", "CYCLES")}
    runs = [look(Path(p)) for p in sys.argv[1:5]]
    rows = ["run,cycles,late,worst_callback_ms,median_cycle_ms,p99_cycle_ms,worst_cycle_ms,frames,taps_cpu_percent,guitar_median_db,sound_median_db"]
    for r in runs:
        db = [f"{statistics.median(x['db'] for x in r['heard'][w]):.1f}" if r["heard"].get(w) else "" for w in ("in", "out")]
        rows.append(f"{r['name']},{r['cycles']},{r['late']},{max(r['worst'].values()):.2f},{r['median']:.2f},{r['p99']:.2f},{r['whole']:.2f},{'/'.join(map(str, r['frames']))},{r['taps'][0]:.2f},{','.join(db)}")
    print("\n".join(rows))
    if os.environ.get("CSV"):
        Path(os.environ["CSV"]).write_text("\n".join(rows) + "\n")
    off, on = runs[:2], runs[2:]
    levels = [statistics.median(x["db"] for x in r["heard"][w]) if r["heard"].get(w) else -200 for r in on for w in ("in", "out")]
    seconds = [len(r["heard"].get(w, [])) * 0.05 for r in on for w in ("in", "out")]
    checks = [
        ("cycles measured", min(r["cycles"] for r in runs), ">=", lim["CYCLES"] * 0.9),
        ("programs of the taps", min(r["taps"][1] for r in on), ">=", 4),
        ("what a tap heard, median dBFS", min(levels), ">=", -60),
        ("how long, s", min(seconds), ">=", 18),
        ("block size, frames", max(max(r["frames"]) for r in runs) - min(min(r["frames"]) for r in runs), "<=", 0),
        ("late cycles with taps", sum(r["late"] for r in on), "<=", lim["LATE"]),
        ("worst callback with taps, ms", max(max(r["worst"].values()) for r in on), "<=", lim["WORST"]),
        ("worst whole cycle with taps, ms", max(r["whole"] for r in on), "<=", lim["WHOLE"]),
        ("median whole cycle, ms more", statistics.mean(r["median"] for r in on) - statistics.mean(r["median"] for r in off), "<=", lim["MORE"]),
        ("the taps' CPU, % of a core", max(r["taps"][0] for r in on), "<=", lim["TAPS"]),
    ]
    bad = 0
    for what, got, how, limit in checks:
        ok = got >= limit if how == ">=" else got <= limit
        bad += not ok
        print(f"{'ok  ' if ok else 'OVER'} {what}: {got:.2f}, limit {how} {limit:g}")
    print("PASS" if not bad else "FAIL")
    sys.exit(bad > 0)


main()
