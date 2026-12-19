"""D98: a press's time split into stages from probe.py's trace (GM_TRACE=1):
write -> ev (the line reaches the Bridge: cat, the engine's reader thread, the queued signal),
ev -> flush (the refresh loop: a 33 ms tick before, armed at once after), flush (the board's snapshot and
QML's bindings), flush end -> frame (the render). Prints medians/p90 and writes one CSV row per press."""
import csv, json, statistics as st, sys
rows = []
for p in sys.argv[2:]:
    t = json.load(open(p)).get("trace") or []
    for i, x in enumerate(t):
        if x[0] != "write":
            continue
        nxt = [y for y in t[i + 1:]]
        ev = next((y for y in nxt if y[0] == "ev"), None)
        if ev is None:
            continue
        after = [y for y in nxt if y[1] >= ev[1]]
        fl = next((y for y in after if y[0] == "flush"), None)
        fe = next((y for y in after if y[0] == "flush_end" and fl and y[1] >= fl[1]), None)
        fr = next((y for y in after if y[0] == "frame" and fe and y[1] >= fe[1]), None)
        if not (fl and fe and fr):
            continue
        ms = lambda a, b: round((b - a) * 1000, 2)
        rows.append({"run": p.split("/")[-1].rsplit(".", 1)[0], "write_to_event_ms": ms(x[1], ev[1]), "event_to_flush_ms": ms(ev[1], fl[1]),
                     "flush_ms": ms(fl[1], fe[1]), "flush_to_frame_ms": ms(fe[1], fr[1]), "press_to_frame_ms": ms(x[1], fr[1])})
w = csv.DictWriter(open(sys.argv[1], "w", newline=""), fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
for code in sorted({r["run"].rsplit("-", 1)[0] for r in rows}):
    rs = [r for r in rows if r["run"].rsplit("-", 1)[0] == code]
    out = []
    for k in list(rows[0])[1:]:
        q = sorted(r[k] for r in rs)
        out.append(f"{k} {st.median(q):.1f}/{q[int(len(q) * 0.9)]:.1f}")
    print(code, f"n={len(rs)}", " | ".join(out))
