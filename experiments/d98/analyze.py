import json, sys, statistics as st
for p in sys.argv[1:]:
    d = json.load(open(p))
    t = d.get("trace") or []
    out = []
    for i, x in enumerate(t):
        if x[0] != "write":
            continue
        # the first flush that took an event of this press, then the first frame after that flush ended
        j = i + 1
        while j < len(t) and t[j][0] != "ev" and t[j][0] != "write":
            j += 1
        if j >= len(t) or t[j][0] != "ev":
            continue
        k = j
        while k < len(t) and t[k][0] != "flush_end":
            k += 1
        m = k
        while m < len(t) and t[m][0] != "frame":
            m += 1
        if m < len(t):
            out.append((t[m][1] - x[1]) * 1000)
    q = sorted(out)
    nf = sorted(x for x in d.get("presses", []) if x is not None)
    f = lambda q: f"median {st.median(q):.1f} p90 {q[int(len(q)*0.9)]:.1f} max {q[-1]:.1f} n={len(q)}" if q else "-"
    print(p.split("/")[-1], "change-frame:", f(q), "| next-frame:", f(nf), "| idle cpu", d.get("idle_cpu_pct"), "wakeups", d.get("idle_wakeups_main_per_s"))
