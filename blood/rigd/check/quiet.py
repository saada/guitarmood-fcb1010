"""What a rig measured on its audio server (live.sh with PROFILE): its clients' cycles, and the measure endure.py judges."""
import json, os, re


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
