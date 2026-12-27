"""How long a rig's cycles take: worst.py OUT..., each a run of worst.sh. A line each: from the cycle's start to the last client's end, and
each client from its wake-up to its end. `wakes`: from when a client may run until it does, added up along the longest way (front, an amp, bus)."""
import sys
from pathlib import Path

import quiet


def of(values, q):
    v = sorted(values)
    return v[min(len(v) - 1, int(q * len(v)))] if v else 0.0


def read(d):
    whole, late, each, wakes = [], 0, {}, []
    for clock, clients in quiet.cycles(d / "profile"):
        c = {x["name"][5:]: x for x in clients}
        late += len(c) != quiet.CLIENTS or any(x["status"] != "finished" or x["finish"] > clock["next_nsec"] for x in clients)
        if len(c) != quiet.CLIENTS:
            continue
        whole.append((max(x["finish"] for x in clients) - clock["nsec"]) / 1e6)
        for k, x in c.items():
            each.setdefault(k, []).append((x["finish"] - x["awake"]) / 1e6)
        last = max((x for k, x in c.items() if k not in ("front", "bus")), key=lambda x: x["finish"])
        wakes.append(sum(x["awake"] - x["signal"] for x in (c["front"], last, c["bus"])) / 1e6)
    a, b = (sum(map(int, (d / f).read_text().rsplit(")", 1)[1].split()[11:13])) for f in ("stat-from", "stat-to"))
    t = [float(x) for x in (d / "span").read_text().split()]
    return {"cycles": len(whole), "late": late, "whole": whole, "each": each, "wakes": wakes, "cpu": (b - a) / (t[1] - t[0])}


if __name__ == "__main__":
    print(f"{'ms':22s} cycles late |  whole p50   p99  p99.9 worst |  " + "  ".join(f"{k:>12s}" for k in ("front", "heavy", "clean", "harmony", "bus")) + "  (p50/worst) | wakes p50/worst | CPU %")
    for d in map(Path, sys.argv[1:]):
        m = read(d)
        w = m["whole"]
        print(f"{d.name:22s} {m['cycles']:6d} {m['late']:4d} |     {of(w, .5):5.2f} {of(w, .99):5.2f} {of(w, .999):5.2f} {max(w):5.2f} |  "
              + "  ".join(f"{of(m['each'][k], .5):5.2f} /{max(m['each'][k]):5.2f}" for k in ("front", "heavy", "clean", "harmony", "bus"))
              + f"               |   {of(m['wakes'], .5):4.2f} / {max(m['wakes']):4.2f}   | {m['cpu']:.0f}")
