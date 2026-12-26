"""What quiet.sh measured, against its limits: quiet.py RUST RUST BLOOD BLOOD, each a folder of live.sh's."""
import json, os, re, sys
from pathlib import Path


CLIENTS = 3 if os.environ.get("CONFIG", "all") != "all" else 5  # front, bus and an amp each


def cycles(path):
    """-> (the driver's line, rigd's clients' lines, the next cycle's start) for each whole cycle."""
    out, clock, driver, mine = [], None, None, []
    for line in path.read_text().splitlines():
        try:
            r = json.loads(line.strip().lstrip("[").rstrip(",]"))
        except ValueError:
            continue
        if r.get("type") == "clock":
            clock, mine = r, []
            out.append((clock, mine))
        elif r.get("type") == "follower" and r["name"].startswith("rigd-"):
            mine.append(r)
    return out[1:-1]


def measure(d):
    late, worst, spent, n, prios = 0, {}, [], 0, set()
    for clock, clients in cycles(d / "profile"):
        n += 1
        late += len(clients) != CLIENTS or any(c["status"] != "finished" or c["finish"] > clock["next_nsec"] for c in clients)
        for c in clients:
            if c["finish"] >= c["awake"]:
                worst[c["name"]] = max(worst.get(c["name"], 0), (c["finish"] - c["awake"]) / 1e6)
        spent.append((max(c["finish"] for c in clients) - clock["nsec"]) / 1e6 if clients else 0)
    a, b = (sum(map(int, (d / f).read_text().rsplit(")", 1)[1].split()[11:13])) for f in ("stat-from", "stat-to"))
    t = [float(x) for x in (d / "span").read_text().split()]
    ours, theirs = None, None
    if (d / "heap").exists():
        # whose call it is: the first module above the C and C++ libraries
        ours = theirs = 0
        for place in re.split(r"\n(?=\d+ x )", (d / "heap").read_text())[1:]:
            head, *calls = place.splitlines()
            if "after the signal" in head:
                continue
            mods = [m for m in (c.strip().split("+0x")[0] for c in calls) if not m.startswith(("heap.so", "libstdc++", "libc.so"))]
            if mods and mods[0] == "blood":
                ours += int(head.split()[0])
            else:
                theirs += int(head.split()[0])
    return {"cycles": n, "late": late, "worst": worst, "whole": max(spent, default=0), "cpu": 100 * (b - a) / 100 / (t[1] - t[0]), "ours": ours, "theirs": theirs}


def main():
    LIMIT = {k: float(os.environ[k]) for k in ("LATE", "WORST", "WHOLE", "CPU", "HEAP")}
    runs = [measure(Path(p)) for p in sys.argv[1:5]]
    for p, r in zip(sys.argv[1:5], runs):
        heap = "" if r["ours"] is None else f", heap calls in cycles {r['ours']} ours, {r['theirs']} the plugins'"
        print(f"{Path(p).name}: {r['cycles']} cycles, {r['late']} late; worst ms " + ", ".join(f"{k[5:]} {v:.2f}" for k, v in sorted(r["worst"].items())) + f"; worst whole cycle {r['whole']:.2f} ms; CPU {r['cpu']:.1f}% of a core{heap}")
    rust, blood = runs[:2], runs[2:]
    ratio = sum(r["cpu"] for r in blood) / max(sum(r["cpu"] for r in rust), 1e-9)
    least = min(r["cycles"] for r in runs)
    worst = lambda rs: max((v for r in rs for v in r["worst"].values()), default=99)  # noqa: E731
    checks = [("cycles measured", least, ">=", float(os.environ["CYCLES"]) * 0.9)]
    if os.environ.get("CPUS"):
        checks.append(("CPU, Blood against Rust", ratio, "<=", LIMIT["CPU"]))
    else:
        print(f"CPU, Blood against Rust: {ratio:.2f}, no verdict: fast and slow processors decide it (CPUS=...)")
        for who, rs in (("Rust", rust), ("Blood", blood)):
            checks += [
                (f"late cycles, {who}", sum(r["late"] for r in rs), "<=", LIMIT["LATE"]),
                (f"worst callback, {who}, ms", worst(rs), "<=", LIMIT["WORST"]),
                (f"worst whole cycle, {who}, ms", max(r["whole"] for r in rs), "<=", LIMIT["WHOLE"]),
            ]
        checks.append(("our heap calls, Blood", sum(99 if r["ours"] is None else r["ours"] for r in blood), "<=", LIMIT["HEAP"]))
    bad = 0
    for what, got, how, limit in checks:
        ok = got >= limit if how == ">=" else got <= limit
        bad += not ok
        print(f"{'ok  ' if ok else 'OVER'} {what}: {got:.2f}, limit {how} {limit:g}")
    print("PASS" if not bad else "FAIL")
    sys.exit(bad > 0)


if __name__ == "__main__":
    main()
