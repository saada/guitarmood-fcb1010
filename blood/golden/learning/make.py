"""Golden data for blood/learning: the answers of live_judge.py, pass_marks.py and weak_spots.py on made-up passes.

    PYTHONPATH=. python blood/golden/learning/make.py          write cases.json
    PYTHONPATH=. python blood/golden/learning/make.py --check  exit 1 if the Python no longer gives these answers

Every number compares exactly, floats too: they're all rounded by the code itself, or plain arithmetic.
"""
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
import live_judge as lj  # noqa: E402
import pass_marks as pm  # noqa: E402
import weak_spots as ws  # noqa: E402


def tab_of(r, n):
    out, t = [], r.uniform(5, 60)
    for k in range(n):
        for c in range(r.choice((1, 1, 1, 2, 3))):
            x = {"id": f"n{len(out)}", "t": t + c * r.uniform(0, 0.012)}
            if r.random() < 0.95:
                x["midi"] = r.randint(33, 80)
            if r.random() < 0.3:
                x["di"] = x.get("midi", 50) + r.choice((0, 0, 1, -2))
            if r.random() < 0.9:
                x["string"], x["fret"] = r.randint(1, 7), r.randint(0, 22)
            out.append(x)
        t += r.choice((0.05, 0.08, 0.125, 0.2, 0.25, 0.4, 0.031))
    return out


def onsets_of(r, tab, shift):
    out = []
    for a in lj.attacks_of(tab, shift=shift):
        if r.random() < 0.12:
            continue
        n = r.choice(a["notes"])
        true = n.get("di", n.get("midi", 50) - shift)
        for _ in range(r.choice((1, 1, 1, 2))):
            m = None if r.random() < 0.1 else true + r.gauss(0, 0.15) + r.choice((0, 0, 0, 0, 0, 12, 1, -3))
            out.append((a["t"] + r.gauss(0, 0.025) + r.choice((0, 0, 0, 0.05)), m))
        if r.random() < 0.15:
            out.append((a["t"] + r.uniform(0, 0.2), r.uniform(20, 95)))
    return sorted(out, key=lambda o: o[0])


def event(e):
    kind, d = e
    return {"kind": kind, **d}


def judge_case(seed):
    r = random.Random(seed)
    tab, shift = tab_of(r, r.randint(0, 22)), r.choice((0, 0, 1, -2))
    ons = onsets_of(r, tab, shift)
    r.shuffle(tab)
    ts = [x["t"] for x in tab] or [1.0]
    lo, hi = (min(ts), max(ts) + 1) if r.random() < 0.7 else (min(ts) + 0.3, max(ts))
    wait, pitch = r.random() < 0.3, r.choice(("tab", "tab", "tab", "off"))
    tuning = r.choice((None, None, [40, 45, 50, 55, 59, 64], [34, 39, 44, 49, 54, 58, 63]))
    j = lj.Judge(tab, lo, hi, wait=wait, shift=shift, pitch=pitch, tuning=tuning)
    steps = []

    def step(op, events, **kw):
        steps.append({"op": op, **kw, "events": [event(e) for e in events],
                      "next": j.next_attack(kw.get("song_t") if len(steps) % 2 else None)})
    for song_t, midi in ons:
        at = 1000 + song_t * 1.25 + 0.07
        if not (wait and j.waiting is not None):
            step("advance", j.advance(song_t - 0.01, at - 0.001), song_t=song_t - 0.01, at=at - 0.001)
        if wait and j.waiting is None and r.random() < 0.6 and (k := j.next_attack()) is not None:
            j.waiting, j.wait_from = k, r.choice((None, at - 0.02))
            step("wait", [], waiting=k, wait_from=j.wait_from)
        pluck, level = r.choice((None, at - r.uniform(0, 0.05))), r.choice((None, round(r.uniform(-40, -5), 1)))
        step("onset", j.onset(song_t, midi, at, level, pluck), song_t=song_t, midi=midi, at=at, pluck=pluck, level_db=level)
    if r.random() < 0.85:
        step("finish", j.finish(2000.12345), at=2000.12345)
    st = j.stats()
    st.pop("pitch")
    return {"tab": tab, "lo": lo, "hi": hi, "wait": wait, "shift": shift, "judge_pitch": pitch == "tab", "tuning": tuning or [],
            "steps": steps, "stats": st, "complete": j.complete()}


def latency_case(seed):
    r = random.Random(1000 + seed)
    tab, shift = tab_of(r, r.choice((1, 3, 25, 60, 160))), r.choice((0, 2))
    ons = [(t - 0.05, m) for t, m in onsets_of(r, tab, shift)]
    att = lj.attacks_of(tab, shift=shift)
    return {"tab": tab, "shift": shift, "onsets": [{"t": t, "midi": m} for t, m in ons],
            "at": [{"latency": x, "fit": lj.latency_fit(att, ons, x, shift=shift), "centre": lj.centre(att, ons, x, shift)}
                   for x in (0.0, 0.05, 0.043, 0.2)]}


def clock_case(seed):
    r = random.Random(2000 + seed)
    speed, keep = r.choice((1.0, 0.75, 0.5)), r.choice((400, 5))
    c, s = lj.SongClock(speed, keep), lj.SampleClock(48000, 2.0)
    at, pos, steps = 100.0, 10.0, []
    for _ in range(r.choice((25, 120))):
        dt = r.uniform(0.01, 0.4)
        at += dt
        pos += 0 if c.paused else dt * c.speed
        op, new, x = r.choices(("poll", "none", "seek", "speed", "pause", "resume"), (12, 1, 2, 1, 1, 2))[0], None, None
        if op == "poll":
            x = pos + r.gauss(0, 0.004)
            new = c.poll(at, x)
        elif op == "none":
            new = c.poll(at, None)
        elif op == "seek":
            pos = x = r.uniform(5, 50)
            new = c.poll(at, x)
        elif op == "speed":
            x = r.choice((1.0, 0.6, 0.85))
            c.set_speed(x, at)
        elif op == "pause":
            x = pos
            c.pause(x, at)
        else:
            c.resume(at)
        ask, idx = at - r.uniform(0, 2), int((at - 100) * 48000)
        arr = at + r.expovariate(100)
        s.add(arr, idx)
        steps.append({"op": op, "at": at, "x": x, "new": new, "ask": ask, "position": c.position(ask),
                      "stretch": c.stretch_of(ask) if c.stretches else None, "arrival": arr, "index": idx, "time": s.time_of(idx - 500)})
    return {"speed": speed, "keep": keep, "steps": steps}


def record_of(r, times, starts, beats, end, late=None):
    rec = {k: [] for k in ("t", "bar", "beat", "midi", "ms", "ok", "played")}
    miss, worst = r.uniform(0, 0.4), r.randrange(4)
    for t in times:
        t = round(t + r.uniform(-0.004, 0.004), 3)
        b = ws.bar_of(t, starts, end)
        ms = None if r.random() < (miss + (0.4 if b == worst else 0)) else round(r.gauss(late or 0, 18), 1)
        midi = r.choice((None, r.randint(33, 80), r.randint(33, 80)))
        rec["t"].append(t)
        rec["bar"].append(b)
        rec["beat"].append(ws.beat_of(t, beats, starts[b]) if b is not None else None)
        rec["midi"].append(midi)
        rec["ms"].append(ms)
        rec["ok"].append(None if ms is None else r.choice((True, True, True, None, False)))
        rec["played"].append(None if ms is None else r.randint(33, 80))
    rec.update(score=round(r.uniform(20, 100), 1), clean=r.random() < 0.3, speed=r.choice((None, 0.5, 0.65, 0.8, 0.85, 1.0)),
               pitch_ok=r.choice((None, 0.9, 0.7, 0.62, 0.3, 0.125, 0.5)))
    rec["pass"] = f"p{r.randrange(10 ** 6)}"
    return rec


def marks_case(seed):
    r = random.Random(3000 + seed)
    beats = [2 + 0.5 * k for k in range(17)]
    starts, end = beats[:-1:4], beats[-1]
    times = [r.uniform(1.8, 10.1) for _ in range(r.choice((0, 1, 4, 12, 40)))]
    if r.random() < 0.7:
        times.sort()
    rec = record_of(r, times, starts, beats, end, r.choice((0, 0, 35, -40)))
    kind = r.randrange(6)
    if kind == 0:
        rec["bar"], rec["beat"] = [], []
    if kind == 1:
        rec["ms"], rec["ok"] = [r.uniform(-9, 9) for _ in times], [True for _ in times]
    if kind == 2:
        rec["ok"], rec["played"], rec["beat"] = rec["ok"][:3], rec["played"][:3], []
    if kind == 3:
        rec["bar"], rec["ok"] = [None for _ in times], []
    tab = [{"t": t + r.choice((0, 0.05, -0.05, 0.02, 0.051)) + r.uniform(-0.01, 0.01), "midi": r.choice((None, r.randint(33, 80)))}
           for t in times if r.random() < 0.9]
    s = pm.summary(rec)
    return {"record": rec, "tab": tab, "marks": pm.marks(rec), "tab_marks": pm.tab_marks(tab, rec),
            "bars": [{"bar": b, **v} for b, v in pm.bars(rec).items()], "feedback": pm.feedback(rec, tab),
            "feedback_no_tab": pm.feedback(rec), "counts": s["counts"], "right": s["right"], "abs_ms": s["abs_ms"]}


def spots_case(seed):
    r = random.Random(4000 + seed)
    beat = r.uniform(0.3, 0.7)
    beats = [3 + beat * k for k in range(17)]
    starts, end = beats[:-1:4], beats[-1]
    times = sorted(r.uniform(2.9, end + 0.1) for _ in range(r.choice((3, 9, 16))))
    recs = [record_of(r, times if r.random() < 0.7 else times[:len(times) // 2], starts, beats, end) for _ in range(r.choice((0, 2, 5, 9, 20)))]
    now = r.random() < 0.6
    args = (starts, end, beats) if now else (None, None, None)
    agg = ws.aggregate(recs, *args)
    agg["skipped"] = [{"pass": p, "why": w} for p, w in agg["skipped"]]
    d = ws.drill(recs, agg, *args[:2])
    return {"records": recs, "starts": starts if now else [], "end": end if now else None, "beats": beats if now else [],
            **agg, "top": [b["bar"] for b in ws.ranked(agg)], "levels": [ws.level(b["miss"]) for b in agg["bars"]],
            "drill": d and {"first": d["loop"][0], "last": d["loop"][1], **{k: d[k] for k in ("speed", "clean_at", "played_at")}},
            "marked": [n["t"] for n in agg["notes"] if n["passes"] >= ws.MIN_PASSES and n["miss"] >= ws.MARK_MISS]}


def rounds():
    r = random.Random(5)
    xs = [0.5, 1.5, 2.5, -0.5, 2.675, 1.005, 0.125, 0.375, 0.0005, 1e-9, -2.5, 0.0, 12345.67885]
    xs += [r.randint(-4000, 4000) / 16 for _ in range(60)] + [round(r.uniform(-50, 50), 4) + 0.00005 for _ in range(120)] + [r.randint(0, 999) / 1000 + 0.0005 for _ in range(80)]
    return [{"x": x, "to": [round(x, d) for d in range(5)], "int": round(x), "fixed": f"{x:.1f}"} for x in xs]


def build():
    return {"judge": [judge_case(k) for k in range(48)], "latency": [latency_case(k) for k in range(12)],
            "clocks": [clock_case(k) for k in range(12)], "marks": [marks_case(k) for k in range(64)],
            "spots": [spots_case(k) for k in range(24)], "rounds": rounds()}


if __name__ == "__main__":
    out = HERE / "cases.json"
    new = "{" + ",\n".join(f"{json.dumps(k)}:[\n" + ",\n".join(json.dumps(x, separators=(",", ":"), allow_nan=False) for x in v) + "\n]"
                           for k, v in build().items()) + "}\n"
    if "--check" in sys.argv:
        same = out.read_text() == new
        print("cases.json matches the Python" if same else "cases.json differs from the Python")
        sys.exit(0 if same else 1)
    out.write_text(new)
    print(f"{out}: {len(new)} bytes")
