"""endure.sh's events, and its verdict: endure.py events CYCLES | endure.py judge OUT EVENTS."""
import json
import os
import sys
from pathlib import Path

FRAMES = int(os.environ["FRAMES"])
SECOND = 48000 / FRAMES


def events(cycles):
    every = lambda s, start: range(int(start * SECOND), cycles - int(4 * SECOND), int(s * SECOND))  # noqa: E731
    out = [(k, f"C{i % 3:X}{(i * 5 + i // 7) % 7:02X}") for i, k in enumerate(every(3, 2))]
    # Wah, Octaver, Chorus, Vibe and Harmony, the heavy amp's other input (81) and the tuner's mute (29): on, and off 4 s later.
    # The absolute ones: 105 wah, 106 octaver, 107 vibe, 116 harmony (qtractor_rig.EFFECT_STATE), 31 chorus.
    for i, cc in enumerate((105, 106, 107, 116, 31, 81, 29)):
        for j, k in enumerate(every(8, 3.1 + i * 1.1)):
            out.append((k, f"B0{cc:02X}{0 if j % 2 else 127:02X}"))
    # rigd's effects section, each block's switch and the lead scene
    import fx
    for i, cc in enumerate([p["cc"] for p in fx.params().values() if p["kind"] == "switch"] + [fx.CC_LEAD]):
        for j, k in enumerate(every(7, 3.6 + i * 0.9)):
            out.append((k, f"B{fx.CHANNEL:X}{cc:02X}{0 if j % 2 else 127:02X}"))
    out += [(int(k * SECOND), f"B01B{int(64 + 60 * (k % 3 - 1)):02X}") for k in range(5, int(cycles / SECOND) - 5, 2)]  # the wah's sweep
    mmc = lambda s, what: (int(s * SECOND), f"F07F7F06{what}F7")  # noqa: E731
    out += [mmc(12, "06"), mmc(12.1, "02"), mmc(32, "01"), mmc(200, "06"), mmc(200.1, "02"), mmc(225, "01")]
    out += [(int(100 * SECOND), "F07D013EF7"), (int(150 * SECOND), "F07D0140F7")]  # two half steps down, and back
    return sorted(e for e in out if e[0] < cycles - int(2 * SECOND))


def judge(d, sent):
    import quiet
    m = quiet.measure(d)
    held = [tuple(map(int, line.split())) for line in (d / "held").read_text().splitlines()] if (d / "held").exists() else []
    begin, end = (float(x) for x in (d / "span").read_text().split())
    minutes = [[b for t, b in held if begin + 60 * i <= t < min(begin + 60 * (i + 1), end)] for i in range(int((end - begin) // 60))]
    takes = sorted(d.glob("*.wav"))
    code = (d / "code").read_text().strip() if (d / "code").exists() else "none"
    print(f"{m['cycles']} cycles, {len(sent)} messages, {sum(e[1][0] == 'C' for e in sent)} preset changes, {len(takes)} take files, exit {code}")
    print(f"late {m['late']}; worst ms " + ", ".join(f"{k[5:]} {v:.2f}" for k, v in sorted(m["worst"].items())) + f"; whole cycle {m['whole']:.2f} of {1000 / SECOND:.2f}; CPU {m['cpu']:.1f}% of a core")
    print("held by rigd itself, the least of each minute:", ", ".join(str(min(x)) for x in minutes if x), f"; heap calls in cycles {m['ours']} ours, {m['theirs']} the plugins'")
    grow = min(minutes[-1]) - min(minutes[1]) if len(minutes) > 2 and all(minutes) else None
    limit = {k: int(os.environ[k]) for k in ("LATE", "WORST", "WHOLE", "HEAP", "GROW", "CYCLES")}
    checks = [("cycles measured", m["cycles"] >= 0.98 * limit["CYCLES"]), ("no late cycle", m["late"] <= limit["LATE"]), (f"no callback over {limit['WORST']} ms", max(m["worst"].values(), default=99) <= limit["WORST"]), (f"no whole cycle over {limit['WHOLE']} ms", m["whole"] <= limit["WHOLE"]), ("ended when asked", code == "0")]
    if held:
        checks += [("no heap call of ours in a cycle", m["ours"] is not None and m["ours"] <= limit["HEAP"]), (f"our heap didn't grow ({grow} bytes)", grow is not None and grow <= limit["GROW"])]
    for what, ok in checks:
        print("ok  " if ok else "OVER", what)
    print("PASS" if all(ok for _, ok in checks) else "FAIL")
    return not all(ok for _, ok in checks)


if __name__ == "__main__":
    sys.path.append(str(Path(__file__).resolve().parents[3]))  # after this folder: the repo has a quiet.py too
    if sys.argv[1] == "events":
        print("\n".join(f"{k}:{m}" for k, m in events(int(sys.argv[2]))))
    else:
        sys.exit(judge(Path(sys.argv[2]), [tuple(x.split(":")) for x in Path(sys.argv[3]).read_text().split()]))
